#!/usr/bin/env python3
"""Summarise API and page traffic from production nginx access logs, by election period.

Answers the questions in docs/modernisation/15-serverless-public-site.md:
  - which /api/ routes external (third-party) consumers use, and how much;
  - how often the site's own multi-request flows run (by_ids searches and their id counts, nearby,
    lookups, map loads), to cost the CDN design;
  - all of the above split by election period and "between elections".

Standard library only (Python 3.8+). Reads plain or .gz logs, any number, in any order.
Prints a Markdown report. No IP addresses or full URLs are printed, only counts, domains and
truncated user agents, so the output is safe to paste back.

Usage
-----
1. Export the elections list (run against the production database):

     psql "$DATABASE_URL" -At -F, -c \
       "select id, short_name, election_day::date from demsausage.app_elections
        where not is_test order by election_day" > elections.csv

   Columns: id,name,election_day (YYYY-MM-DD). A header row is optional.

2. Run over the logs (rotated .gz files are fine):

     python3 serverless_api_usage.py --elections elections.csv /var/log/nginx/access.log* > report.md

Options
  --before-days N   days before election day that count as that election's period (default 42)
  --after-days N    days after election day that count as that election's period (default 3)
  --min-count N     hide table rows with fewer than N requests (default 5)

Expected log format (nginx-prod/nginx/nginx.conf "main"):
  $remote_addr - $remote_user [$time_local] "$request" $status $body_bytes_sent
  "$http_referer" "$http_user_agent" "$http_x_forwarded_for"
"""

import argparse
import collections
import csv
import datetime as dt
import gzip
import re
import sys
from urllib.parse import parse_qs, urlsplit

LINE = re.compile(
    r'(?P<ip>\S+) \S+ \S+ \[(?P<time>[^\]]+)\] "(?P<method>[A-Z]+) (?P<path>\S+)[^"]*" '
    r'(?P<status>\d{3}) (?P<bytes>\S+) "(?P<ref>[^"]*)" "(?P<ua>[^"]*)"'
)
FIRST_PARTY = re.compile(r"(^|\.)democracysausage\.org$|^localhost$")
BOT = re.compile(r"bot|crawl|spider|slurp|facebookexternalhit|preview|curl|wget|python|okhttp|java/|go-http|axios|node", re.I)
STATIC = re.compile(r"\.(js|css|map|png|jpe?g|gif|webp|svg|ico|woff2?|ttf|json|xml|txt|webmanifest)$", re.I)


def opener(path):
    return gzip.open(path, "rt", errors="replace") if path.endswith(".gz") else open(path, errors="replace")


def endpoint(path):
    p = urlsplit(path).path
    p = re.sub(r"/\d+(?=/|$)", "/{id}", p)
    return p if p.endswith("/") else p + "/"


def referenced_election(path, query):
    for key in ("election_id", "election"):
        if key in query and query[key][0].isdigit():
            return int(query[key][0])
    m = re.search(r"/(?:elections|map_image)/(\d+)/", path)
    return int(m.group(1)) if m else None


def referer_host(ref):
    """The Referer's hostname for the report: "" if missing or malformed, "(ip)" for an address."""
    try:
        host = urlsplit(ref).hostname or ""
    except ValueError:
        return ""
    return "(ip)" if ":" in host or re.fullmatch(r"[\d.]+", host) else host


def safe_user_agent(ua):
    """A user agent that's safe to paste: links, emails and long tokens removed, then shortened."""
    return re.sub(r"\S*(?:://|www\.|@)\S*|\b(?:\d{1,3}\.){3}\d{1,3}\b|[\w-]{24,}", "(removed)", ua)[:50]


def caller(ref, ua):
    host = referer_host(ref)
    if host and FIRST_PARTY.search(host):
        return "first-party", host
    if BOT.search(ua):
        return "bot/script", host or "-"
    if host:
        return "other-site", host
    return "no-referer", "-"


class Periods:
    def __init__(self, rows, before, after):
        self.windows = []  # (start, end, label, election_day)
        for r in rows:
            day = dt.date.fromisoformat(r["election_day"][:10])
            label = f"{r['name']} ({day.isoformat()}, id {r['id']})"
            self.windows.append((day - dt.timedelta(days=before), day + dt.timedelta(days=after), label, day))
        self.names = {int(r["id"]): r["name"] for r in rows}

    def label(self, day):
        hits = [w for w in self.windows if w[0] <= day <= w[1]]
        if not hits:
            return "between elections"
        return min(hits, key=lambda w: abs((w[3] - day).days))[2]


def read_elections(path):
    with open(path, newline="") as f:
        rows = [r for r in csv.reader(f) if r and r[0].strip()]
    if rows and not rows[0][0].strip().isdigit():
        rows = rows[1:]
    return [{"id": r[0].strip(), "name": r[1].strip(), "election_day": r[2].strip()} for r in rows]


def new_stats():
    return {
        "days": collections.Counter(),          # date -> HTML page loads
        "day_ips": collections.defaultdict(set),  # date -> unique client hashes (for visitor estimate)
        "api": collections.defaultdict(collections.Counter),     # (method, endpoint) -> caller class counts
        "api_hosts": collections.defaultdict(collections.Counter),  # (method, endpoint) -> other-site/bot hosts
        "api_uas": collections.defaultdict(collections.Counter),    # (method, endpoint) -> non-first-party UAs
        "ids_hist": collections.Counter(),       # number of ids per search?ids= call
        "ref_election": collections.Counter(),   # election referenced by API calls
        "status": collections.Counter(),
        "static": 0,
        "pages": 0,
        "embeds": 0,
        "lines": 0,
    }


def bucket(n):
    for edge in (1, 2, 5, 10, 15, 20, 30, 50):
        if n <= edge:
            return f"<= {edge}"
    return "> 50"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--elections", required=True)
    ap.add_argument("--before-days", type=int, default=42)
    ap.add_argument("--after-days", type=int, default=3)
    ap.add_argument("--min-count", type=int, default=5)
    a = ap.parse_args()

    periods = Periods(read_elections(a.elections), a.before_days, a.after_days)
    stats = collections.defaultdict(new_stats)
    unparsed = 0
    first = last = None

    for path in a.logs:
        with opener(path) as f:
            for line in f:
                m = LINE.match(line)
                if not m:
                    unparsed += 1
                    continue
                try:
                    when = dt.datetime.strptime(m["time"], "%d/%b/%Y:%H:%M:%S %z")
                    url = urlsplit(m["path"])
                except ValueError:
                    unparsed += 1
                    continue
                day = when.date()
                first = day if first is None or day < first else first
                last = day if last is None or day > last else last
                s = stats[periods.label(day)]
                s["lines"] += 1
                s["status"][m["status"][0] + "xx"] += 1
                who, host = caller(m["ref"], m["ua"])

                if url.path.startswith("/api/"):
                    key = (m["method"], endpoint(url.path))
                    s["api"][key][who] += 1
                    if who in ("other-site", "bot/script"):
                        s["api_hosts"][key][host] += 1
                    if who != "first-party":
                        s["api_uas"][key][safe_user_agent(m["ua"])] += 1
                    q = parse_qs(url.query)
                    if "ids" in q:
                        n = sum(len([x for x in v.split(",") if x]) for v in q["ids"])
                        s["ids_hist"][bucket(n)] += 1
                    e = referenced_election(url.path, q)
                    if e is not None:
                        s["ref_election"][periods.names.get(e, f"id {e}")] += 1
                elif STATIC.search(url.path):
                    s["static"] += 1
                elif m["method"] == "GET" and m["status"] in ("200", "304"):
                    s["pages"] += 1
                    s["days"][day] += 1
                    s["day_ips"][day].add(hash(m["ip"]))
                    if "embed" in url.query:
                        s["embeds"] += 1

    out = sys.stdout.write
    out("# nginx traffic by election period\n\n")
    out(f"Logs cover {first} to {last}. Unparsed lines: {unparsed}. ")
    out(f"Election period = {a.before_days} days before to {a.after_days} days after election day; "
        "overlapping periods go to the nearest election day.\n\n")
    out("Caller classes: **first-party** (Referer is democracysausage.org), **other-site** (Referer is another "
        "domain, e.g. a news site's embed or app), **bot/script** (crawler or HTTP library user agent), "
        "**no-referer** (anything else, often apps or server-side scripts).\n\n")
    out("Note: requests answered by Cloudflare's cache never reach nginx, so static asset and page counts here "
        "are origin counts, not visitor counts. Use Cloudflare analytics for those.\n\n")

    order = sorted(stats, key=lambda k: (k == "between elections", k))
    for label in order:
        s = stats[label]
        days = len(s["days"]) or 1
        peak = s["days"].most_common(1)
        out(f"## {label}\n\n")
        out(f"- Log lines: {s['lines']:,}; status classes: {dict(s['status'])}\n")
        out(f"- HTML page loads reaching origin: {s['pages']:,} over {len(s['days'])} days "
            f"(mean {s['pages'] // days:,}/day)")
        if peak:
            pd_, pv = peak[0]
            out(f"; peak {pd_} with {pv:,} loads from {len(s['day_ips'][pd_]):,} distinct clients")
        out(f"\n- Embed page loads (`?embed`): {s['embeds']:,}\n- Static asset requests reaching origin: {s['static']:,}\n\n")

        rows = sorted(s["api"].items(), key=lambda kv: -sum(kv[1].values()))
        rows = [r for r in rows if sum(r[1].values()) >= a.min_count]
        if rows:
            out("| Endpoint | Total | First-party | Other-site | Bot/script | No-referer | Top other domains | Top non-first-party UAs |\n")
            out("|---|---:|---:|---:|---:|---:|---|---|\n")
            for key, c in rows:
                doms = ", ".join(f"{d} ({n})" for d, n in s["api_hosts"][key].most_common(3))
                uas = ", ".join(f"`{u}` ({n})" for u, n in s["api_uas"][key].most_common(2))
                out(f"| {key[0]} {key[1]} | {sum(c.values()):,} | {c['first-party']:,} | {c['other-site']:,} | "
                    f"{c['bot/script']:,} | {c['no-referer']:,} | {doms} | {uas} |\n")
            out("\n")
        if s["ids_hist"]:
            out("Ids per `?ids=` request (the map-click / `by_ids` flow): ")
            keys = sorted(s["ids_hist"], key=lambda b: (b.startswith(">"), int(b.split()[-1])))
            out(", ".join(f"{k}: {s['ids_hist'][k]:,}" for k in keys) + "\n\n")
        if s["ref_election"]:
            out("Elections referenced by API calls: ")
            out(", ".join(f"{e} ({n:,})" for e, n in s["ref_election"].most_common(8)) + "\n\n")


if __name__ == "__main__":
    main()
