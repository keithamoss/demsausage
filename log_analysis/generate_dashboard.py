#!/usr/bin/env python3
"""Generate self-contained, local dashboards for election access logs."""

from __future__ import annotations

import argparse
import csv
import gzip
import html
import ipaddress
import json
import os
import re
import sys
import zlib
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from datetime import date, datetime, timedelta
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path
from urllib.parse import unquote_plus, urlsplit
from zoneinfo import ZoneInfo

LOGS_DIRECTORY = Path("logs/nginx")
ACCESS_LOG_NAME = "access.log"
ERROR_LOG_NAME = "error.log"
# Cloudflare Logpush files (gzipped NDJSON), copied from the S3 log bucket.
CLOUDFLARE_LOGS_DIRECTORY = Path("logs/cloudflare")
OUTPUT_NAME = "dashboard.html"
EXPORT_NAME = "dashboard-data.csv.gz"
DATA_CACHE_NAME = "dashboard-data.json"
ELECTION_METADATA_NAME = "election.json"
# Bumped whenever the cached data model changes shape, so --render-only can
# refuse to render a stale cache instead of producing a broken page.
DATA_MODEL_VERSION = 3
TEMPLATE_NAME = "dashboard_template.html"
TABLER_CSS_PATH = Path("vendor/tabler.min.css")
TABLER_LICENSES_PATH = Path("vendor/LICENSES.txt")
UA_PARSER_PATH = Path("vendor/ua-parser.min.js")
MAX_GROUPS_PER_DIMENSION = 1000
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@")
UNPARSED_REQUEST_TARGET = "[unparsed request]"

ACCESS_LOG_PATTERN = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<timestamp>[^]]+)\] '
    r'"(?P<request>(?:\\.|[^"\\])*)" (?P<status>\d{3}|-) '
    r'(?P<body_bytes>\d+|-) "(?P<referrer>(?:\\.|[^"\\])*)" '
    r'"(?P<user_agent>(?:\\.|[^"\\])*)" '
    r'"(?P<forwarded>(?:\\.|[^"\\])*)"$'
)
ERROR_LOG_PATTERN = re.compile(
    r"^(?P<day>\d{4}/\d{2}/\d{2}) \d{2}:\d{2}:\d{2} "
    r"\[(?P<level>[A-Za-z]+)\]\s+"
    r"(?:\d+#\d+:\s*)?(?:\*\d+\s*)?(?P<message>.*)$"
)
IPV4_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b")
IPV6_PATTERN = re.compile(r"(?<![\w])(?:[0-9a-f]{0,4}:){2,}[0-9a-f:]+", re.I)
# Election map pages for any election, e.g. /federal_election_2025 or
# /new_south_wales_election_2027, optionally followed by a sub-path.
ELECTION_PATH_PATTERN = re.compile(r"^/([a-z]+(?:_[a-z]+)*_election_\d{4})(?:/|$)")
DIMENSION_NAMES = (
    "request_urls",
    "request_categories",
    "referrer_domains",
    "referrer_urls",
    "client_ips",
    "client_networks",
    "status_codes",
    "user_agents",
    "embedded_referrer_domains",
    "error_levels",
    "error_messages",
)


_DAY_CACHE: dict[str, str | None] = {}


def _day_from_timestamp(
    timestamp: str, tz: ZoneInfo | None = None, tz_name: str = ""
) -> str | None:
    """Resolve an access-log timestamp to its ISO date, with caching.

    Without a timezone, the date is taken exactly as written in the log.
    With one, the full timestamp (including its UTC offset) is converted to
    that timezone first, so days are bucketed in election-local time rather
    than server time. Caching keeps this fast: logs only span a few hundred
    distinct days (or, when converting, distinct minutes).

    Args:
        timestamp: The raw bracketed timestamp field, such as
            ``28/Apr/2025:12:34:56 +0800``.
        tz: Optional target timezone for the day bucket.
        tz_name: The timezone's IANA name, used only to key the cache.
            When omitted, the name is taken from ``tz``.

    Returns:
        The ISO date (``2025-04-28``), or ``None`` if the timestamp is
        invalid.
    """
    if tz is None:
        prefix = timestamp.split(":", 1)[0]
        if prefix not in _DAY_CACHE:
            try:
                _DAY_CACHE[prefix] = (
                    datetime.strptime(prefix, "%d/%b/%Y").date().isoformat()
                )
            except ValueError:
                _DAY_CACHE[prefix] = None
        return _DAY_CACHE[prefix]

    # Seconds never change the local date, so cache at minute granularity:
    # "28/Apr/2025:12:34:56 +0800" keys as "28/Apr/2025:12:34 +0800".
    key = timestamp[:17] + timestamp[20:] + (tz_name or tz.key)
    if key not in _DAY_CACHE:
        try:
            moment = datetime.strptime(
                timestamp[:17] + ":00" + timestamp[20:], "%d/%b/%Y:%H:%M:%S %z"
            )
            _DAY_CACHE[key] = moment.astimezone(tz).date().isoformat()
        except ValueError:
            _DAY_CACHE[key] = None
    return _DAY_CACHE[key]


def parse_access_line(
    line: str, tz: ZoneInfo | None = None, tz_name: str = ""
) -> dict[str, str] | None:
    """Parse one Nginx combined access-log line.

    Args:
        line: A single line from an Nginx access log.
        tz: Optional timezone to bucket the request's date in; without it
            the date is taken as written in the log.
        tz_name: The timezone's IANA name (cache key for conversions);
            when omitted, the name is taken from ``tz``.

    Returns:
        Parsed fields, including the request date, or ``None`` if the line
        does not match the configured Nginx combined log format. A request
        without separable method and target fields uses
        ``UNPARSED_REQUEST_TARGET`` as its target.
    """
    match = ACCESS_LOG_PATTERN.fullmatch(line.rstrip("\r\n"))
    if match is None:
        return None

    fields = match.groupdict()
    request_parts = fields["request"].split(" ", 2)
    if len(request_parts) < 2:
        method = ""
        target = UNPARSED_REQUEST_TARGET
    else:
        method = request_parts[0]
        target = request_parts[1]

    request_day = _day_from_timestamp(fields["timestamp"], tz, tz_name)
    if request_day is None:
        return None

    return {
        "date": request_day,
        "ip": fields["ip"],
        "method": method,
        "target": target,
        "status": fields["status"],
        "referrer": fields["referrer"],
        "user_agent": fields["user_agent"],
    }


@lru_cache(maxsize=65536)
def request_category(target: str) -> str:
    """Assign a request target to a readable high-level category.

    The "Requests by category" panel in dashboard_template.html explains
    these rules inline on each category row; update both together.
    Results are memoized because the same URLs repeat millions of times
    across a full log.

    Args:
        target: The path and optional query string from the request line.

    Returns:
        A category label suitable for dashboard summaries. Unparseable
        request fields are grouped as ``Unparsed requests``.
    """
    if target == UNPARSED_REQUEST_TARGET:
        return "Unparsed requests"

    path = target.split("?", 1)[0]
    lower_path = path.lower()

    if has_embed_parameter(target):
        return "Embedded requests"
    if lower_path.startswith("/sausagelytics"):
        return "Sausagelytics"
    if lower_path.startswith("/about"):
        return "About pages"
    if re.search(r"\.(js|css)$", lower_path):
        return "JavaScript and CSS"
    if re.search(r"\.(png|jpe?g|gif|webp|svg|ico)$", lower_path):
        return "Images and icons"
    if "/api/0.1/" in lower_path:
        return "API requests"
    if lower_path.startswith("/data/"):
        return "Published data"
    election_match = ELECTION_PATH_PATTERN.match(lower_path)
    if election_match:
        # One category per election's map pages, titled from the path:
        # /victorian_election_2026/... becomes "Victorian Election 2026".
        return " ".join(
            part.capitalize() for part in election_match.group(1).split("_")
        )
    if path in {"/", "/index.html"}:
        return "Site root"
    if path.lstrip("/") in {"manifest.json", "robots.txt", "sitemap.xml"}:
        return "Infrastructure files"
    return "Other requests"


def has_embed_parameter(target: str) -> bool:
    """Check whether a request URL contains an ``embed`` query parameter.

    Args:
        target: The request path and optional query string.

    Returns:
        ``True`` when the query contains an embed parameter.
    """
    query = target.partition("?")[2].partition("#")[0]
    return any(
        unquote_plus(part.split("=", 1)[0]).casefold() == "embed"
        for part in query.split("&")
    )


def referrer_domain(referrer: str) -> str:
    """Return a normalized domain, or a label for missing/invalid referrers.

    Args:
        referrer: The raw referrer value from the access log.

    Returns:
        The lowercase host name, ``No referrer``, or ``Invalid referrer``.
    """
    if not referrer or referrer == "-":
        return "No referrer"
    try:
        hostname = urlsplit(referrer).hostname
    except ValueError:
        hostname = None
    return hostname.casefold() if hostname else "Invalid referrer"


# Domain-collapsing rules for the "Referrers by domain" breakdown. Common
# two-part public suffixes keep e.g. google.com.au from collapsing to com.au.
OWN_SITE_DOMAIN = "democracysausage.org"
TWO_PART_TLDS = {
    "com.au", "net.au", "org.au", "gov.au", "edu.au", "asn.au", "id.au",
    "co.uk", "org.uk", "gov.uk", "ac.uk", "me.uk",
    "co.nz", "org.nz", "net.nz", "govt.nz", "ac.nz",
    "com.br", "com.mx", "co.jp", "co.in", "co.za", "com.sg", "com.hk",
}
APP_ID_FIRST_LABELS = {"com", "org", "net", "io"}
IPV4_HOST_PATTERN = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")


def collapse_domain(domain: str) -> str:
    """Collapse a referrer host to one row per site for cleaner grouping.

    Subdomains reduce to the registrable domain (``m.facebook.com`` and
    ``l.facebook.com`` both become ``facebook.com``), while values that
    should stay exact pass through unchanged: Democracy Sausage's own
    subdomains (they are distinct apps), IP addresses, reverse-DNS mobile
    app identifiers such as ``com.reddit.frontpage``, and the
    ``No referrer`` / ``Invalid referrer`` sentinels.

    Args:
        domain: A lowercase host name or sentinel from referrer_domain().

    Returns:
        The collapsed domain, for example ``facebook.com`` or
        ``google.com.au``, or the original value when collapsing does not
        apply.
    """
    if domain in {"No referrer", "Invalid referrer"}:
        return domain
    if domain == OWN_SITE_DOMAIN or domain.endswith("." + OWN_SITE_DOMAIN):
        # Own subdomains are distinct apps and stay separate, but the bare
        # site and its www. alias are the same thing.
        return OWN_SITE_DOMAIN if domain == "www." + OWN_SITE_DOMAIN else domain
    if IPV4_HOST_PATTERN.fullmatch(domain) or ":" in domain:
        return domain

    labels = domain.split(".")
    if len(labels) <= 2:
        return domain
    if labels[0] in APP_ID_FIRST_LABELS:
        # Reverse-DNS app package, not a host: the "TLD" comes first.
        return domain
    if ".".join(labels[-2:]) in TWO_PART_TLDS:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


@lru_cache(maxsize=65536)
def collapsed_referrer_domain(referrer: str) -> str:
    """Resolve a raw referrer to its collapsed, dashboard-ready domain.

    Memoized: a handful of referrers (the site itself, "-", search engines)
    account for most lines, so repeat URL parsing is avoided.

    Args:
        referrer: The raw referrer value from the access log.

    Returns:
        The collapsed site domain, or a missing/invalid-referrer label.
    """
    return collapse_domain(referrer_domain(referrer))


def client_network(ip: str) -> str:
    """Map a client IP to its CIDR block for network-level grouping.

    Grouping nearby addresses together makes clusters of related traffic,
    such as data centres and crawler fleets, stand out even when each
    individual address only appears a few times.

    Args:
        ip: The logged client IP address.

    Returns:
        The containing network in CIDR form - /24 for IPv4 (for example
        ``203.0.113.0/24``) and /48 for IPv6 - or ``Invalid address`` when
        the value is not an IP address.

    Example:
        >>> client_network("203.0.113.57")
        '203.0.113.0/24'
    """
    # Fast path: a well-formed IPv4 address needs no ipaddress machinery,
    # which profiling showed dominating the per-line cost. Leading zeros are
    # rejected to match ipaddress.ip_address's behaviour.
    parts = ip.split(".")
    if len(parts) == 4 and all(
        part.isdigit()
        and (len(part) == 1 or part[0] != "0")
        and int(part) <= 255
        for part in parts
    ):
        return f"{parts[0]}.{parts[1]}.{parts[2]}.0/24"

    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return "Invalid address"
    prefix = 24 if address.version == 4 else 48
    return str(ipaddress.ip_network((ip, prefix), strict=False))


def error_signature(message: str) -> str:
    """Normalize an Nginx error message without retaining request details.

    Args:
        message: The message portion of an Nginx error-log entry.

    Returns:
        A compact signature with volatile addresses, paths, and quoted values
        removed so repeated error types can be counted together.
    """
    message = re.split(
        r", (?:client|server|request|upstream|host):", message, maxsplit=1
    )[0]
    message = re.sub(r'"(?:\\.|[^"\\])*"', '"<value>"', message)
    message = IPV4_PATTERN.sub("<address>", message)
    message = IPV6_PATTERN.sub("<address>", message)
    message = re.sub(r"/\S+", "<path>", message)
    message = re.sub(r"\b\d+\b", "#", message)
    message = " ".join(message.split())
    return message[:180] or "Unspecified Nginx error"


def parse_error_line(
    line: str, tz: ZoneInfo | None = None, tz_name: str = ""
) -> tuple[str, str, str] | None:
    """Parse and normalize one Nginx error-log line.

    Args:
        line: A single line from an Nginx error log.
        tz: Optional timezone to bucket the event's date in. Nginx error
            timestamps carry no UTC offset, so they are assumed to be UTC
            (the servers log in UTC) before conversion.
        tz_name: The timezone's IANA name (cache key for conversions);
            when omitted, the name is taken from ``tz``.

    Returns:
        The ISO date, severity, and normalized message, or ``None`` if the
        line does not match the expected Nginx error-log format.
    """
    match = ERROR_LOG_PATTERN.fullmatch(line.rstrip("\r\n"))
    if match is None:
        return None
    try:
        if tz is None:
            error_day = datetime.strptime(match["day"], "%Y/%m/%d").date()
        else:
            # Convert at minute granularity via the shared cache, treating
            # the offset-less timestamp as UTC.
            minute = line[:16]
            key = "error:" + minute + (tz_name or tz.key)
            if key not in _DAY_CACHE:
                moment = datetime.strptime(
                    minute + ":00 +0000", "%Y/%m/%d %H:%M:%S %z"
                )
                _DAY_CACHE[key] = moment.astimezone(tz).date().isoformat()
            cached = _DAY_CACHE[key]
            if cached is None:
                return None
            level = match["level"].casefold()
            return cached, level, error_signature(match["message"])
    except ValueError:
        return None

    level = match["level"].casefold()
    return error_day.isoformat(), level, error_signature(match["message"])


def _count_records(
    records: Iterable[dict[str, str] | None], window: tuple[str, str] | None
) -> dict:
    """Group parsed requests by day and dimension.

    Args:
        records: Parsed requests, with ``None`` for each malformed line.
        window: Optional inclusive ``(from, to)`` ISO date window; requests
            dated outside it are excluded and tallied separately.

    Returns:
        Partial daily totals, per-dimension counts, and parse statistics,
        ready to be merged by _merge_counts().
    """
    requests_by_day: Counter[str] = Counter()
    embedded_by_day: Counter[str] = Counter()
    dimension_counts: dict[str, Counter[tuple[str, str]]] = {
        name: Counter()
        for name in DIMENSION_NAMES
        if not name.startswith("error_")
    }
    parsed_lines = 0
    malformed_lines = 0
    out_of_window_lines = 0
    window_from, window_to = window if window else (None, None)

    # Hot loop: counters are hoisted to locals and the embed flag is derived
    # from the category (which tests it first) to avoid repeated work across
    # millions of lines.
    count_urls = dimension_counts["request_urls"]
    count_categories = dimension_counts["request_categories"]
    count_referrer_domains = dimension_counts["referrer_domains"]
    count_referrer_urls = dimension_counts["referrer_urls"]
    count_client_ips = dimension_counts["client_ips"]
    count_client_networks = dimension_counts["client_networks"]
    count_statuses = dimension_counts["status_codes"]
    count_user_agents = dimension_counts["user_agents"]
    count_embedded_domains = dimension_counts["embedded_referrer_domains"]

    for record in records:
        if record is None:
            malformed_lines += 1
            continue

        day = record["date"]
        if window_from is not None and not (window_from <= day <= window_to):
            out_of_window_lines += 1
            continue
        target = record["target"]
        domain = collapsed_referrer_domain(record["referrer"])
        category = request_category(target)
        embedded = category == "Embedded requests"
        requests_by_day[day] += 1
        parsed_lines += 1

        if embedded:
            embedded_by_day[day] += 1
            count_embedded_domains[(day, domain)] += 1

        count_urls[(day, target)] += 1
        count_categories[(day, category)] += 1
        count_referrer_domains[(day, domain)] += 1
        count_referrer_urls[(day, record["referrer"] or "No referrer")] += 1
        count_client_ips[(day, record["ip"])] += 1
        count_client_networks[(day, client_network(record["ip"]))] += 1
        count_statuses[(day, record["status"])] += 1
        user_agent = record["user_agent"]
        count_user_agents[
            (day, user_agent if user_agent != "-" else "No user agent")
        ] += 1

    return {
        "requests_by_day": requests_by_day,
        "embedded_by_day": embedded_by_day,
        "dimension_counts": dimension_counts,
        "parsed_lines": parsed_lines,
        "malformed_lines": malformed_lines,
        "out_of_window_lines": out_of_window_lines,
    }


def parse_cloudflare_line(
    line: str, tz: ZoneInfo | None = None
) -> dict[str, str] | None:
    """Parse one Cloudflare Logpush request (RFC 3339 timestamps).

    Args:
        line: One JSON object from the http_requests dataset.
        tz: Optional timezone to bucket the request's date in; without it
            the date is UTC, as logged.

    Returns:
        The same fields as :func:`parse_access_line` plus the request's
        ``host`` and ``source``, or ``None`` if the line isn't a valid
        request.
    """
    try:
        request = json.loads(line)
        # Python 3.10 can't read a trailing "Z".
        moment = datetime.fromisoformat(
            request["EdgeStartTimestamp"].replace("Z", "+00:00")
        )
        return {
            "date": (moment.astimezone(tz) if tz else moment).date().isoformat(),
            "ip": request["ClientIP"],
            "method": request["ClientRequestMethod"],
            "target": request["ClientRequestURI"] or UNPARSED_REQUEST_TARGET,
            "status": str(request["EdgeResponseStatus"]),
            "referrer": request["ClientRequestReferer"] or "-",
            "user_agent": request["ClientRequestUserAgent"] or "-",
            "host": request["ClientRequestHost"].casefold(),
            "source": request["ClientRequestSource"],
        }
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _read_cloudflare_file(
    args: tuple[str, tuple[str, str] | None, str | None],
) -> dict:
    """Count one Cloudflare Logpush file; the parallel worker body.

    Logpush covers every hostname in the zone, and a booth search appears
    twice: on the public site, then on ``backend.``. Only visitors' requests
    to the public site are counted, so each appears once.

    Args:
        args: The file path, the optional inclusive ``(from, to)`` ISO date
            window, and the optional IANA timezone name.

    Returns:
        Partial counts, as returned by :func:`_count_records`.
    """
    path_string, window, tz_name = args
    tz = ZoneInfo(tz_name) if tz_name else None

    def records() -> Iterator[dict[str, str] | None]:
        with gzip.open(path_string, "rt", encoding="utf-8", errors="replace") as log:
            for line in log:
                record = parse_cloudflare_line(line, tz)
                if record is None or (
                    record["source"] == "eyeball"
                    and record["host"] in {OWN_SITE_DOMAIN, "www." + OWN_SITE_DOMAIN}
                ):
                    yield record

    try:
        return _count_records(records(), window)
    except (EOFError, OSError, zlib.error) as error:
        raise ValueError(f"Could not read {path_string}: {error}") from error


def _read_access_chunk(
    args: tuple[str, int, int, tuple[str, str] | None, str | None],
) -> dict:
    """Count one byte range of an access log; the parallel worker body.

    A line belongs to the chunk containing its first byte: the worker skips
    a leading partial line (unless the range starts at a line boundary) and
    stops before any line that starts at or beyond the range's end, so every
    log line is counted exactly once across all chunks.

    Args:
        args: The log path (as a string, for pickling), the start and end
            byte offsets of this worker's range, an optional inclusive
            ``(from, to)`` ISO date window (dated lines outside it are
            excluded and tallied separately), and an optional IANA timezone
            name for election-local day bucketing.

    Returns:
        Partial daily totals, per-dimension counts, and parse statistics for
        the range, ready to be merged by _merge_counts().
    """
    path_string, start, end, window, tz_name = args
    tz = ZoneInfo(tz_name) if tz_name else None

    def records() -> Iterator[dict[str, str] | None]:
        with open(path_string, "rb") as access_log:
            if start > 0:
                # Skip the partial line owned by the previous chunk, unless the
                # range happens to begin exactly at a line start.
                access_log.seek(start - 1)
                if access_log.read(1) != b"\n":
                    access_log.readline()

            while True:
                line_start = access_log.tell()
                if line_start >= end:
                    break
                raw_line = access_log.readline()
                if not raw_line:
                    break

                yield parse_access_line(
                    raw_line.decode("utf-8", "replace"), tz, tz_name or ""
                )

    return _count_records(records(), window)


# Logs smaller than this are parsed in-process; the pool start-up and result
# pickling would cost more than the parallelism saves.
PARALLEL_PARSE_THRESHOLD = 8 * 1024 * 1024


def _merge_counts(partials: Iterable[dict]) -> dict:
    """Merge the workers' partial counts into one result.

    Args:
        partials: At least one result of :func:`_count_records`.

    Returns:
        The combined counts, in the same shape.
    """
    partials = iter(partials)
    result = next(partials)
    for partial in partials:
        result["requests_by_day"].update(partial["requests_by_day"])
        result["embedded_by_day"].update(partial["embedded_by_day"])
        for name, counts in partial["dimension_counts"].items():
            result["dimension_counts"][name].update(counts)
        result["parsed_lines"] += partial["parsed_lines"]
        result["malformed_lines"] += partial["malformed_lines"]
        result["out_of_window_lines"] += partial["out_of_window_lines"]
    return result


def read_cloudflare_logs(
    directory: Path,
    window: tuple[str, str] | None = None,
    tz_name: str | None = None,
) -> dict:
    """Count every Cloudflare Logpush file below a folder.

    Args:
        directory: The folder of ``.gz`` files, in any sub-folders.
        window: Optional inclusive ``(from, to)`` ISO date window.
        tz_name: Optional IANA timezone used to group and filter dates.

    Returns:
        The same counts as :func:`read_access_log`.
    """
    files = [(str(path), window, tz_name) for path in sorted(directory.rglob("*.gz"))]
    if not files:
        raise FileNotFoundError(f"No Cloudflare log files (.gz) found in {directory}")
    with Pool(min(os.cpu_count() or 1, 8, len(files))) as pool:
        result = _merge_counts(
            pool.imap_unordered(_read_cloudflare_file, files, chunksize=8)
        )
    if result["parsed_lines"] == 0:
        raise ValueError(f"No valid Cloudflare log entries found in {directory}")
    return result


def read_access_log(
    path: Path,
    window: tuple[str, str] | None = None,
    tz_name: str | None = None,
) -> dict:
    """Stream an access log into date-bucketed grouped counts.

    Large logs are split into byte ranges and parsed on all available CPU
    cores, then the per-chunk counters are merged; small logs are parsed
    in-process. The result is identical either way.

    Args:
        path: The election's Nginx access-log path.
        window: Optional inclusive ``(from, to)`` ISO date window; lines
            dated outside it are excluded and reported separately.
        tz_name: Optional IANA timezone used to group and filter dates.
            Without it, dates are kept as written in the log.

    Returns:
        Daily request totals, per-dimension counts, and parse statistics.
    """
    size = path.stat().st_size
    workers = min(os.cpu_count() or 1, 8)

    if size < PARALLEL_PARSE_THRESHOLD or workers < 2:
        result = _read_access_chunk((str(path), 0, size, window, tz_name))
    else:

        # Split into equal byte ranges; chunk boundaries are reconciled to
        # line starts inside each worker.
        step = size // workers
        offsets = [step * index for index in range(workers)] + [size]
        ranges = [
            (str(path), offsets[index], offsets[index + 1], window, tz_name)
            for index in range(workers)
        ]

        with Pool(workers) as pool:
            result = _merge_counts(pool.imap_unordered(_read_access_chunk, ranges))

    if result["parsed_lines"] == 0:
        raise ValueError(f"No valid access-log entries found in {path}")
    return result


def read_error_log(
    path: Path | None,
    window: tuple[str, str] | None = None,
    tz_name: str | None = None,
) -> dict:
    """Stream an optional error log into daily severity and message counts.

    Args:
        path: The election's Nginx error-log path, or ``None`` if absent.
        window: Optional inclusive ``(from, to)`` ISO date window; lines
            dated outside it are excluded and reported separately.
        tz_name: Optional IANA timezone used to group and filter dates.
            Error timestamps are assumed to be UTC before conversion.
            Without it, dates are kept as written in the log.

    Returns:
        Daily event totals, severity/message counts, and parse statistics.
    """
    event_counts: Counter[str] = Counter()
    dimension_counts = {
        "error_levels": Counter(),
        "error_messages": Counter(),
    }
    parsed_lines = 0
    malformed_lines = 0
    out_of_window_lines = 0
    window_from, window_to = window if window else (None, None)

    if path is None:
        return {
            "available": False,
            "event_counts": event_counts,
            "dimension_counts": dimension_counts,
            "parsed_lines": parsed_lines,
            "malformed_lines": malformed_lines,
            "out_of_window_lines": out_of_window_lines,
        }

    tz = ZoneInfo(tz_name) if tz_name is not None else None
    with path.open(encoding="utf-8", errors="replace") as error_log:
        for line in error_log:
            parsed = parse_error_line(line, tz, tz_name or "")
            if parsed is None:
                malformed_lines += 1
                continue
            day, level, signature = parsed
            if window_from is not None and not (window_from <= day <= window_to):
                out_of_window_lines += 1
                continue
            event_counts[day] += 1
            dimension_counts["error_levels"][(day, level)] += 1
            dimension_counts["error_messages"][
                (day, f"{level}: {signature}")
            ] += 1
            parsed_lines += 1

    return {
        "available": True,
        "event_counts": event_counts,
        "dimension_counts": dimension_counts,
        "parsed_lines": parsed_lines,
        "malformed_lines": malformed_lines,
        "out_of_window_lines": out_of_window_lines,
    }


def serialize_dimension(
    counts: Counter[tuple[str, str]], day_indices: dict[str, int]
) -> dict:
    """Convert a dimension into its top dashboard groups and coverage counts.

    Args:
        counts: Counts keyed by ``(ISO date, dimension value)``.
        day_indices: Map from ISO date to its position in the ordered date list.

    Returns:
        The top groups with sparse daily counts, plus total and included group
        counts. The complete grouped data is written to a separate CSV export.
    """
    totals: Counter[str] = Counter()
    for (day, value), count in counts.items():
        totals[value] += count

    top_values = sorted(
        totals,
        key=lambda value: (-totals[value], value.casefold(), value),
    )[:MAX_GROUPS_PER_DIMENSION]
    grouped: dict[str, list[list[int]]] = {
        value: [] for value in top_values
    }
    for (day, value), count in counts.items():
        if value in grouped:
            grouped[value].append([day_indices[day], count])

    rows = [
        {
            "value": value,
            "total": totals[value],
            "counts": sorted(grouped[value]),
        }
        for value in top_values
    ]
    return {
        "rows": rows,
        "total_groups": len(totals),
        "included_groups": len(rows),
    }


def serialize_client_activity(
    counts: Counter[tuple[str, str]], day_indices: dict[str, int]
) -> list[tuple[str, list[int]]]:
    """Keep compact per-client activity dates for exact filtered IP totals.

    Args:
        counts: Client-IP request counts keyed by ``(ISO date, IP address)``.
        day_indices: Map from ISO date to its position in the ordered date list.

    Returns:
        Pairs of client IP and active date indices for the selected-range metric.
    """
    days_by_ip: dict[str, list[int]] = defaultdict(list)
    for (day, ip) in counts:
        days_by_ip[ip].append(day_indices[day])
    return [
        (ip, sorted(active_days))
        for ip, active_days in sorted(
            days_by_ip.items(), key=lambda item: (item[0].casefold(), item[0])
        )
    ]


def spreadsheet_safe_value(value: str) -> str:
    """Prevent exported log values from being interpreted as spreadsheet formulas.

    Args:
        value: A grouped value originating from an Nginx log.

    Returns:
        The original value, or a text-prefixed value if it could start a formula.
    """
    if value.lstrip(" \t\r\n").startswith(CSV_FORMULA_PREFIXES):
        return "'" + value
    return value


def write_grouped_data_export(
    election_dir: Path, dimensions: dict[str, Counter[tuple[str, str]]]
) -> Path:
    """Write all date-bucketed dimension counts to a compressed CSV export.

    Args:
        election_dir: Folder where the election's dashboard is generated.
        dimensions: Complete counters keyed by dimension and ``(date, value)``.

    Returns:
        The path to the full grouped-data export.
    """
    output_path = election_dir / EXPORT_NAME
    temporary_path = output_path.with_name(output_path.name + ".tmp")

    try:
        with gzip.open(
            temporary_path,
            "wt",
            encoding="utf-8",
            newline="",
            # Level 6 compresses nearly as well as the default 9 but writes
            # the ~60 MB export several times faster.
            compresslevel=6,
        ) as export_file:
            writer = csv.writer(export_file)
            writer.writerow(("dimension", "value", "date", "count"))
            for name in DIMENSION_NAMES:
                for (day, value), count in dimensions[name].items():
                    writer.writerow(
                        (name, spreadsheet_safe_value(value), day, count)
                    )
        temporary_path.replace(output_path)
    except OSError:
        temporary_path.unlink(missing_ok=True)
        raise

    return output_path


def dashboard_data(
    election_name: str,
    access: dict,
    errors: dict,
    metadata: dict | None = None,
) -> dict:
    """Combine parsed access/error aggregates into the page data model.

    Args:
        election_name: Human-readable name for the election.
        access: Aggregates returned by :func:`read_access_log`.
        errors: Aggregates returned by :func:`read_error_log`.
        metadata: Optional election metadata from
            :func:`load_election_metadata` (election date, timezone, and
            log window).

    Returns:
        A compact JSON-ready object for embedding in the static dashboard,
        stamped with the data-model version so stale caches are detectable.
    """
    observed_days = set(access["requests_by_day"]) | set(errors["event_counts"])
    first_day = date.fromisoformat(min(observed_days))
    last_day = date.fromisoformat(max(observed_days))
    days = []
    current_day = first_day
    while current_day <= last_day:
        days.append(current_day.isoformat())
        current_day += timedelta(days=1)
    day_indices = {day: index for index, day in enumerate(days)}
    dimensions = dict(access["dimension_counts"])
    dimensions.update(errors["dimension_counts"])
    metadata = metadata or {}
    log_window = metadata.get("log_window")

    return {
        "version": DATA_MODEL_VERSION,
        "election": election_name,
        "election_date": metadata.get("election_date"),
        "timezone": metadata.get("timezone"),
        "log_window": list(log_window) if log_window else None,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "days": days,
        "daily": {
            "requests": [access["requests_by_day"].get(day, 0) for day in days],
            "embedded": [access["embedded_by_day"].get(day, 0) for day in days],
            "error_events": [errors["event_counts"].get(day, 0) for day in days],
        },
        "client_activity_days": serialize_client_activity(
            dimensions["client_ips"], day_indices
        ),
        "dimensions": {
            name: serialize_dimension(counts, day_indices)
            for name, counts in dimensions.items()
        },
        "logs": {
            "access_available": True,
            "access_parsed": access["parsed_lines"],
            "access_malformed": access["malformed_lines"],
            "access_out_of_window": access["out_of_window_lines"],
            "error_available": errors["available"],
            "error_parsed": errors["parsed_lines"],
            "error_malformed": errors["malformed_lines"],
            "error_out_of_window": errors["out_of_window_lines"],
        },
    }


def safe_json(data: dict) -> str:
    """Serialize dashboard data so log values cannot terminate its script tag.

    Args:
        data: JSON-compatible dashboard data.

    Returns:
        Compact JSON with HTML-sensitive characters escaped.
    """
    serialized = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return (
        serialized.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )


def write_data_cache(election_dir: Path, data: dict) -> Path:
    """Save the computed dashboard data so later runs can re-render quickly.

    The cache lets ``--render-only`` rebuild ``dashboard.html`` after a
    template change without re-parsing the raw Nginx logs, which is by far
    the slowest part of a full run. Like the dashboard and CSV export, the
    cache contains client IPs, so it lives in the same git-ignored election
    folder and must stay private.

    Args:
        election_dir: Folder where the election's dashboard is generated.
        data: JSON-ready dashboard data from :func:`dashboard_data`.

    Returns:
        The path to the written cache file.
    """
    output_path = election_dir / DATA_CACHE_NAME
    temporary_path = output_path.with_name(output_path.name + ".tmp")

    # Write-then-rename so an interrupted run never leaves a half-written
    # cache that a later --render-only run would trip over.
    try:
        with temporary_path.open("w", encoding="utf-8") as cache_file:
            json.dump(data, cache_file, ensure_ascii=False, separators=(",", ":"))
        temporary_path.replace(output_path)
    except OSError:
        temporary_path.unlink(missing_ok=True)
        raise

    return output_path


def render_dashboard(election_dir: Path, data: dict, template_path: Path) -> Path:
    """Write a self-contained HTML dashboard into its election folder.

    Args:
        election_dir: Folder containing the election's logs.
        data: JSON-ready dashboard data.
        template_path: Path to the tracked HTML template.

    Returns:
        The generated dashboard path.
    """
    title = html.escape(data["election"])
    generated_at = html.escape(data["generated_at"])
    template = template_path.read_text(encoding="utf-8")
    if "{{TABLER_CSS}}" not in template:
        raise ValueError(
            f"Dashboard template is missing its Tabler CSS marker: {template_path}"
        )
    tabler_css = (template_path.parent / TABLER_CSS_PATH).read_text(
        encoding="utf-8"
    ).removeprefix('@charset "UTF-8";')
    tabler_licenses = (template_path.parent / TABLER_LICENSES_PATH).read_text(
        encoding="utf-8"
    )
    ua_parser_js = (template_path.parent / UA_PARSER_PATH).read_text(
        encoding="utf-8"
    )
    if "{{UA_PARSER_JS}}" not in template:
        raise ValueError(
            f"Dashboard template is missing its UA parser marker: {template_path}"
        )
    if "{{TABLER_LICENSES}}" not in template:
        raise ValueError(
            "Dashboard template is missing its third-party license marker: "
            f"{template_path}"
        )
    output = (
        template.replace("{{TABLER_CSS}}", tabler_css)
        .replace("{{TABLER_LICENSES}}", tabler_licenses)
        .replace("{{UA_PARSER_JS}}", ua_parser_js)
        .replace("{{ELECTION_TITLE}}", title)
        .replace("{{GENERATED_AT}}", generated_at)
        .replace("{{DASHBOARD_DATA}}", safe_json(data))
    )
    output_path = election_dir / OUTPUT_NAME
    output_path.write_text(output, encoding="utf-8")
    return output_path


def election_title(slug: str) -> str:
    """Turn an election folder slug into a readable page title.

    Args:
        slug: The election folder name, such as ``federal-election-2025``.

    Returns:
        A title-cased election name.
    """
    return " ".join(part.capitalize() for part in slug.split("-"))


def load_election_metadata(election_dir: Path) -> dict | None:
    """Load an election folder's optional election.json metadata.

    The file supplies facts the logs cannot: the election date and the
    legitimate log window. Example:

        {
          "election_date": "2025-05-03",
          "timezone": "Australia/Perth",
          "log_window": { "from": "2025-01-01", "to": "2025-05-11" }
        }

    Args:
        election_dir: The election folder that may contain election.json.

    Returns:
        A dict with optional ``election_date`` (ISO date string),
        ``timezone`` (IANA name for grouping and filtering dates), and
        ``log_window`` (``(from, to)`` ISO date tuple, both inclusive), or
        ``None`` when the file is absent.

    Raises:
        ValueError: If the file contains invalid JSON, dates, or a timezone
            that is not available in the system timezone database.
    """
    path = election_dir / ELECTION_METADATA_NAME
    if not path.is_file():
        return None

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in {path}: {error}") from error

    metadata: dict = {"election_date": None, "timezone": None, "log_window": None}
    try:
        timezone_name = raw.get("timezone")
        if timezone_name is not None:
            ZoneInfo(timezone_name)
            metadata["timezone"] = timezone_name
        if raw.get("election_date") is not None:
            metadata["election_date"] = date.fromisoformat(
                raw["election_date"]
            ).isoformat()
        window = raw.get("log_window")
        if window is not None:
            window_from = date.fromisoformat(window["from"]).isoformat()
            window_to = date.fromisoformat(window["to"]).isoformat()
            if window_from > window_to:
                raise ValueError("log_window 'from' is after 'to'")
            metadata["log_window"] = (window_from, window_to)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Invalid election metadata in {path}: {error}") from error

    return metadata


def generate_election_dashboard(
    election_dir: Path, template_path: Path
) -> tuple[Path, Path, dict]:
    """Parse one election's logs and generate its local dashboard.

    The optional metadata timezone is applied before grouping dates and
    filtering the log window.

    Args:
        election_dir: The election folder containing ``logs/cloudflare``, or
            ``logs/nginx`` for elections before the site moved off Nginx.
        template_path: The tracked HTML template to use.

    Returns:
        The dashboard path, full grouped-data export path, and data used for
        the dashboard. The data is also cached beside the dashboard so
        ``--render-only`` runs can rebuild the HTML without the logs.
    """
    access_path = election_dir / LOGS_DIRECTORY / ACCESS_LOG_NAME
    error_path = election_dir / LOGS_DIRECTORY / ERROR_LOG_NAME
    cloudflare_dir = election_dir / CLOUDFLARE_LOGS_DIRECTORY
    if not cloudflare_dir.is_dir() and not access_path.is_file():
        raise FileNotFoundError(
            f"Missing access logs: expected {cloudflare_dir} or {access_path}"
        )

    metadata = load_election_metadata(election_dir)
    window = metadata["log_window"] if metadata else None
    tz_name = metadata["timezone"] if metadata else None
    if cloudflare_dir.is_dir():
        access = read_cloudflare_logs(cloudflare_dir, window, tz_name)
    else:
        access = read_access_log(access_path, window, tz_name)
    errors = read_error_log(
        error_path if error_path.is_file() else None, window, tz_name
    )
    dimensions = dict(access["dimension_counts"])
    dimensions.update(errors["dimension_counts"])
    export_path = write_grouped_data_export(election_dir, dimensions)
    data = dashboard_data(
        election_title(election_dir.name), access, errors, metadata
    )
    write_data_cache(election_dir, data)
    output_path = render_dashboard(election_dir, data, template_path)
    return output_path, export_path, data


def rerender_election_dashboard(
    election_dir: Path, template_path: Path
) -> tuple[Path, dict]:
    """Rebuild one election's dashboard from cached data, skipping log parsing.

    Use this after editing the HTML template: it reuses the data saved by the
    last full run, so the rebuild takes seconds instead of re-reading the raw
    logs. The cached ``generated_at`` timestamp is kept as-is because it
    describes when the data was parsed, which a re-render does not change.

    Args:
        election_dir: The election folder containing a previously written
            ``dashboard-data.json`` cache.
        template_path: The tracked HTML template to use.

    Returns:
        The dashboard path and the cached data used to render it.

    Raises:
        FileNotFoundError: If no cache exists yet; run a full generation
            first to create it.
        ValueError: If the cache exists but does not contain valid JSON.
    """
    cache_path = election_dir / DATA_CACHE_NAME
    if not cache_path.is_file():
        raise FileNotFoundError(
            f"No cached dashboard data at {cache_path}; run a full "
            "generation (without --render-only) first"
        )

    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Cached dashboard data is not valid JSON ({cache_path}): {error}"
        ) from error

    # Refuse to render a cache produced by an older data model: the template
    # would silently show wrong or missing values.
    cached_version = data.get("version")
    if cached_version != DATA_MODEL_VERSION:
        raise ValueError(
            f"Cached dashboard data at {cache_path} is data-model version "
            f"{cached_version!r} but this generator expects "
            f"{DATA_MODEL_VERSION}; run a full generation "
            "(without --render-only) first"
        )

    output_path = render_dashboard(election_dir, data, template_path)
    return output_path, data


def discover_elections(elections_dir: Path) -> list[Path]:
    """Find election folders with the agreed local-data layout.

    Args:
        elections_dir: Parent directory containing one folder per election.

    Returns:
        Election folders sorted by name.

    Raises:
        FileNotFoundError: If the election directory does not exist.
        ValueError: If no election folders are available.
    """
    if not elections_dir.is_dir():
        raise FileNotFoundError(f"Election data directory not found: {elections_dir}")
    election_dirs = sorted(
        child for child in elections_dir.iterdir() if child.is_dir()
    )
    if not election_dirs:
        raise ValueError(f"No election folders found in {elections_dir}")
    return election_dirs


def main() -> int:
    """Generate dashboards for every election folder.

    With ``--render-only``, dashboards are rebuilt from each election's
    cached data instead of re-parsing the raw logs.

    Returns:
        Zero after successful generation; errors are reported to stderr.
    """
    parser = argparse.ArgumentParser(
        description="Build self-contained dashboards from local election access logs."
    )
    parser.add_argument(
        "--elections-dir",
        type=Path,
        help="Override the default log_analysis/elections directory.",
    )
    parser.add_argument(
        "--election",
        help=(
            "Only process the election folder with this name (for example "
            "victorian-election-2026) instead of every folder."
        ),
    )
    parser.add_argument(
        "--render-only",
        action="store_true",
        help=(
            "Rebuild dashboard.html from each election's cached "
            "dashboard-data.json instead of re-parsing the raw logs. "
            "Fast path for template changes; requires a prior full run."
        ),
    )
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    elections_dir = args.elections_dir or base_dir / "elections"
    template_path = base_dir / TEMPLATE_NAME

    try:
        election_dirs = discover_elections(elections_dir)

        # An explicit --election narrows the run to one folder, so adding a
        # new election never forces a re-parse of every older one.
        if args.election:
            election_dirs = [
                election_dir
                for election_dir in election_dirs
                if election_dir.name == args.election
            ]
            if not election_dirs:
                raise ValueError(
                    f"No election folder named {args.election!r} in {elections_dir}"
                )

        for election_dir in election_dirs:

            # Fast path: re-render the HTML from cached data (template-only
            # changes); the slow path re-parses the raw logs from scratch.
            if args.render_only:
                if not (election_dir / DATA_CACHE_NAME).is_file():
                    # A freshly staged election folder has no cache yet; skip
                    # it rather than failing the re-render of the others.
                    print(
                        f"{election_dir.name}: no cached data yet; skipped "
                        "(run a full generation first)"
                    )
                    continue
                output_path, _ = rerender_election_dashboard(
                    election_dir, template_path
                )
                print(
                    f"{election_dir.name}: re-rendered from cached data; "
                    f"wrote {output_path}"
                )
                continue

            output_path, export_path, data = generate_election_dashboard(
                election_dir, template_path
            )
            logs = data["logs"]
            message = (
                f"{election_dir.name}: {logs['access_parsed']:,} access lines "
                f"parsed; {logs['access_malformed']:,} malformed"
            )
            out_of_window = (
                logs["access_out_of_window"] + logs["error_out_of_window"]
            )
            if out_of_window:
                message += f"; {out_of_window:,} outside the election window"
            if logs["error_available"]:
                message += (
                    f"; {logs['error_parsed']:,} error lines parsed; "
                    f"{logs['error_malformed']:,} malformed"
                )
            else:
                message += "; no error log found"
            print(f"{message}; wrote {output_path} and {export_path}")
    except (OSError, ValueError) as error:
        print(f"Dashboard generation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
