#!/usr/bin/env python3
"""Election ops dashboard: poll every service and render a local dashboard.

MVP vertical slice: fetches headline stats from DigitalOcean, AWS CloudWatch,
the production Postgres/Redis, Cloudflare, Mailgun, Sentry and the provider
status feeds, saves the raw responses as a timestamped JSON snapshot (the
archival record), and renders dashboard.html styled with Tabler
(https://tabler.io, loaded from the jsDelivr CDN — viewing the page needs
internet access; the data itself is baked in at generation time).

Usage (from the repository root, with the secrets file filled in):

    (set -a; source ops_dashboard/secrets/ops-dashboard.env; set +a; python ops_dashboard/generate_dashboard.py)

Outputs (both git-ignored):

- ops_dashboard/snapshots/<UTC timestamp>.json — raw per-service data
- ops_dashboard/dashboard.html — open directly in a browser; no server needed

Services with missing credentials render as "not configured" cards rather
than failing the run, so partial setups still produce a dashboard. Credential
and scope requirements are documented in ops-dashboard.env.template.
"""

import html
import json
import os
import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from spike_probe import STATUS_FEEDS, require_env

TIMEOUT = 30  # seconds, per HTTP request

OUTPUT_DIR = Path(__file__).resolve().parent


def display_timezone():
    """Resolve the timezone used for every timestamp shown on the dashboard.

    Reads the DASHBOARD_TZ environment variable (an IANA name such as
    'Australia/Perth') and falls back to AWST, then UTC if the zone database
    is unavailable. All API data arrives in UTC; this is purely presentation.

    Returns:
        A tzinfo object for formatting timestamps.
    """
    try:
        return ZoneInfo(os.environ.get("DASHBOARD_TZ", "Australia/Perth"))
    except Exception:
        return timezone.utc


# ---------------------------------------------------------------------------
# Fetchers: one per service, each returning a plain dict for the snapshot.
# Every fetcher catches its own errors and reports them under an "error" key
# so a single broken service never takes down the whole dashboard.
# ---------------------------------------------------------------------------


def fetch_digitalocean():
    """Fetch per-droplet CPU, memory and disk timeseries from DigitalOcean.

    Discovers all droplets, then reads 24 hours of metrics for each and
    derives percentage series suitable for sparklines:

    - CPU %: computed from the cumulative per-mode counters the API returns
      (busy share = 1 - delta(idle) / delta(all modes) between samples).
    - Memory %: 1 - available/total (needs do-agent, confirmed installed).
    - Disk %: 1 - free/size for the root filesystem.

    Metrics are fetched in twelve-hour chunks because the API resamples longer
    windows to coarser steps (a single 24h request returns ~216s buckets,
    which averages away short CPU spikes); chunking keeps the native ~120s
    resolution so the dashboard matches what DigitalOcean Insights shows.

    Returns:
        A dict with {'droplets': [{id, name, status, cpu_pct, memory_pct,
        disk_pct, cpu_series, memory_series, disk_series, insights_url}, ...]}
        where *_pct is the latest value and *_series is a 24h list of
        [epoch, percent] pairs, or {'error'/'skipped': <reason>}.
    """
    env = require_env("DO_API_TOKEN")
    if env is None:
        return {"skipped": "DO_API_TOKEN not set"}
    (token,) = env
    headers = {"Authorization": f"Bearer {token}"}

    try:
        listing = requests.get(
            "https://api.digitalocean.com/v2/droplets",
            headers=headers,
            params={"per_page": 200},
            timeout=TIMEOUT,
        )
        listing.raise_for_status()

        end = int(time.time())
        start = end - 24 * 3600
        droplets = []
        for droplet in listing.json().get("droplets", []):
            host_id = str(droplet["id"])

            cpu_series = _do_cpu_percent_series(headers, host_id, start, end)
            memory_series = _do_ratio_series(headers, host_id, start, end, "memory_available", "memory_total")
            disk_series = _do_ratio_series(
                headers, host_id, start, end, "filesystem_free", "filesystem_size", mountpoint="/"
            )

            droplets.append(
                {
                    "id": droplet["id"],
                    "name": droplet["name"],
                    "status": droplet["status"],
                    "cpu_pct": cpu_series[-1][1] if cpu_series else None,
                    "memory_pct": memory_series[-1][1] if memory_series else None,
                    "disk_pct": disk_series[-1][1] if disk_series else None,
                    "cpu_series": cpu_series,
                    "memory_series": memory_series,
                    "disk_series": disk_series,
                    "insights_url": f"https://cloud.digitalocean.com/droplets/{droplet['id']}/insights",
                }
            )
        return {"droplets": droplets}
    except Exception as error:
        return {"error": str(error)[:200]}


def _do_series(headers, metric, params):
    """Fetch the raw Prometheus-style result list for one droplet metric.

    Parameters:
        headers: Authorization headers for the DigitalOcean API.
        metric: Metric path segment, for example 'cpu' or 'memory_total'.
        params: Query parameters carrying host_id, start and end.

    Returns:
        The list of result entries (each with 'metric' labels and 'values'
        [timestamp, value] pairs), or an empty list on any non-200 response.
    """
    response = requests.get(
        f"https://api.digitalocean.com/v2/monitoring/metrics/droplet/{metric}",
        headers=headers,
        params=params,
        timeout=TIMEOUT,
    )
    if response.status_code != 200:
        return []
    return response.json().get("data", {}).get("result", [])


def _do_series_native(headers, metric, host_id, start, end, chunk=12 * 3600):
    """Fetch a droplet metric at native resolution by chunking the window.

    The Monitoring API resamples long windows (a 24h request comes back at
    ~216s steps instead of the native ~120s), which averages away short
    spikes. Probing showed windows up to 12 hours stay at native resolution,
    so the window is requested in twelve-hour chunks and stitched back
    together per series, deduplicating any boundary timestamps.

    Parameters:
        headers: Authorization headers for the DigitalOcean API.
        metric: Metric path segment, for example 'cpu' or 'memory_total'.
        host_id: The droplet id, as a string.
        start: Window start as a unix epoch.
        end: Window end as a unix epoch.
        chunk: Chunk length in seconds (twelve hours stays at native steps).

    Returns:
        A merged result list in the same shape as _do_series(): one entry per
        label set, each with its 'metric' labels and chronologically ordered
        'values' pairs.
    """
    merged = {}
    cursor = start
    while cursor < end:
        cursor_end = min(cursor + chunk, end)
        params = {"host_id": host_id, "start": cursor, "end": cursor_end}
        for entry in _do_series(headers, metric, params):
            key = tuple(sorted(entry.get("metric", {}).items()))
            bucket = merged.setdefault(key, {"metric": entry.get("metric", {}), "values": []})
            for timestamp, value in entry.get("values", []):
                # Chunks share boundary samples; keep strictly increasing time.
                if not bucket["values"] or int(timestamp) > int(bucket["values"][-1][0]):
                    bucket["values"].append([timestamp, value])
        cursor = cursor_end
    return list(merged.values())


def _do_cpu_percent_series(headers, host_id, start, end):
    """Derive a CPU-busy percentage series from DigitalOcean's cpu metric.

    The API returns one cumulative seconds counter per CPU mode (idle, user,
    system...). For each pair of consecutive samples the busy share is
    1 - delta(idle) / delta(all modes combined).

    Parameters:
        headers: Authorization headers for the DigitalOcean API.
        host_id: The droplet id, as a string.
        start: Window start as a unix epoch.
        end: Window end as a unix epoch.

    Returns:
        A list of [epoch, percent] pairs (percent 0-100), one per sample
        interval, oldest first. Empty when the metric is unavailable.
    """
    timestamps = []
    modes = {}
    for entry in _do_series_native(headers, "cpu", host_id, start, end):
        mode = entry.get("metric", {}).get("mode", "?")
        modes[mode] = [float(value) for _, value in entry.get("values", [])]
        if not timestamps:
            timestamps = [int(ts) for ts, _ in entry.get("values", [])]
    idle = modes.get("idle")
    if not idle or len(idle) < 2:
        return []

    # Sum all modes per sample to get the total CPU-seconds counter.
    length = min(len(series) for series in modes.values())
    totals = [sum(series[index] for series in modes.values()) for index in range(length)]

    percents = []
    for index in range(1, length):
        delta_total = totals[index] - totals[index - 1]
        delta_idle = idle[index] - idle[index - 1]
        if delta_total <= 0:
            continue
        percents.append([timestamps[index], round(100.0 * (1 - delta_idle / delta_total), 2)])
    return percents


def _do_ratio_series(headers, host_id, start, end, part_metric, whole_metric, mountpoint=None):
    """Derive a used-percentage series from a free/total metric pair.

    Parameters:
        headers: Authorization headers for the DigitalOcean API.
        host_id: The droplet id, as a string.
        start: Window start as a unix epoch.
        end: Window end as a unix epoch.
        part_metric: Metric holding the free/available amount.
        whole_metric: Metric holding the total/size amount.
        mountpoint: When set, select the filesystem series whose mountpoint
            label matches (for example '/'); otherwise the first series.

    Returns:
        A list of [epoch, percent] pairs (percent 0-100), oldest first,
        computed as 100 * (1 - part/whole) per sample. Empty when either
        metric is unavailable (for example when do-agent is not installed).
    """

    def pick(results):
        """Choose the matching series' timestamped values from a result list.

        Parameters:
            results: Raw result entries from _do_series_native().

        Returns:
            The chosen entry's list of (epoch, float) pairs, or an empty list.
        """
        if mountpoint is not None:
            for entry in results:
                if entry.get("metric", {}).get("mountpoint") == mountpoint:
                    return [(int(ts), float(value)) for ts, value in entry.get("values", [])]
        return [(int(ts), float(value)) for ts, value in results[0].get("values", [])] if results else []

    part = pick(_do_series_native(headers, part_metric, host_id, start, end))
    whole = pick(_do_series_native(headers, whole_metric, host_id, start, end))
    return [
        [ts, round(100.0 * (1 - free / total), 2)]
        for (ts, free), (_, total) in zip(part, whole)
        if total
    ]


def fetch_aws():
    """Fetch EC2 CPU, memory, disk and status-check metrics from CloudWatch.

    Discovers the region's instances, then pulls 24 hours of data per
    instance, mirroring the DigitalOcean card's resource trio:

    - CPU %: AWS/EC2 CPUUtilization (basic monitoring, 5-minute points).
    - Memory %: CWAgent mem_used_percent (the CloudWatch agent is installed
      on the database host and reports at 1-minute resolution).
    - Disk %: CWAgent disk_used_percent, 1-minute resolution.

    Agent metrics use the InstanceId-only dimension stream so they survive
    instance resizes and AMI changes; instances without the agent simply get
    empty memory/disk series ("no data" rows). StatusCheckFailed rounds out
    the health badge.

    Returns:
        A dict with either {'instances': [{id, name, state, cpu_latest,
        memory_latest, disk_latest, cpu_series, memory_series, disk_series
        (all [epoch, percent] pairs), status_check_failures, console_url},
        ...]} or {'error'/'skipped': <reason>}.
    """
    if require_env("AWS_ACCESS_KEY_ID") is None and require_env("AWS_PROFILE") is None:
        return {"skipped": "AWS credentials not set"}
    try:
        import boto3
    except ImportError:
        return {"skipped": "boto3 not installed"}

    region = os.environ.get("AWS_REGION", "ap-southeast-2")
    try:
        ec2 = boto3.client("ec2", region_name=region)
        cloudwatch = boto3.client("cloudwatch", region_name=region)
        now = datetime.now(timezone.utc)

        def metric_query(query_id, namespace, metric_name, stat, period):
            """Build one CloudWatch GetMetricData query for an EC2 metric.

            Parameters:
                query_id: Identifier for the query within the batch.
                namespace: Metric namespace, 'AWS/EC2' or 'CWAgent'.
                metric_name: CloudWatch metric name, e.g. 'CPUUtilization'.
                stat: Statistic to request, e.g. 'Average' or 'Maximum'.
                period: Datapoint period in seconds.

            Returns:
                A MetricDataQueries entry dict (dimensions are filled in per
                instance below via closure reassignment).
            """
            return {
                "Id": query_id,
                "MetricStat": {
                    "Metric": {"Namespace": namespace, "MetricName": metric_name, "Dimensions": dimensions},
                    "Period": period,
                    "Stat": stat,
                },
            }

        def pairs(entry):
            """Convert one GetMetricData result entry into [epoch, value] pairs.

            Parameters:
                entry: A MetricDataResults dict with Timestamps and Values.

            Returns:
                Chronological [epoch, rounded-percent] pairs.
            """
            return [
                [int(timestamp.timestamp()), round(value, 2)]
                for timestamp, value in zip(entry.get("Timestamps", []), entry.get("Values", []))
            ]

        instances = []
        for reservation in ec2.describe_instances()["Reservations"]:
            for instance in reservation["Instances"]:
                tags = {tag["Key"]: tag["Value"] for tag in instance.get("Tags", [])}
                dimensions = [{"Name": "InstanceId", "Value": instance["InstanceId"]}]
                data = cloudwatch.get_metric_data(
                    MetricDataQueries=[
                        metric_query("cpu", "AWS/EC2", "CPUUtilization", "Average", 300),
                        metric_query("statuscheck", "AWS/EC2", "StatusCheckFailed", "Maximum", 300),
                        metric_query("mem", "CWAgent", "mem_used_percent", "Average", 60),
                        metric_query("disk", "CWAgent", "disk_used_percent", "Average", 60),
                    ],
                    StartTime=now - timedelta(hours=24),
                    EndTime=now,
                    ScanBy="TimestampAscending",
                )
                entries = {entry["Id"]: entry for entry in data["MetricDataResults"]}

                cpu = pairs(entries.get("cpu", {}))
                memory = pairs(entries.get("mem", {}))
                disk = pairs(entries.get("disk", {}))
                instances.append(
                    {
                        "id": instance["InstanceId"],
                        "name": tags.get("Name", instance["InstanceId"]),
                        "state": instance["State"]["Name"],
                        "cpu_latest": cpu[-1][1] if cpu else None,
                        "memory_latest": memory[-1][1] if memory else None,
                        "disk_latest": disk[-1][1] if disk else None,
                        "cpu_series": cpu,
                        "memory_series": memory,
                        "disk_series": disk,
                        "status_check_failures": int(sum(entries.get("statuscheck", {}).get("Values", []))),
                        "console_url": (
                            f"https://{region}.console.aws.amazon.com/ec2/home?region={region}"
                            f"#InstanceDetails:instanceId={instance['InstanceId']}"
                        ),
                    }
                )
        return {"instances": instances}
    except Exception as error:
        return {"error": str(error)[:200]}


class RespClient:
    """A minimal Redis client speaking RESP over a raw socket.

    Supports just enough of the protocol (simple strings, errors, integers,
    bulk strings, arrays) to run the handful of commands the dashboard needs
    (AUTH, INFO, CONFIG GET, SMEMBERS, LLEN, ZCARD), avoiding a redis-py
    dependency.

    Example:
        client = RespClient("db.example.org", 6379, password="secret")
        info = client.command("INFO")
        depth = client.command("LLEN", "rq:queue:default")
        client.close()
    """

    def __init__(self, host, port, password=None, use_tls=False, timeout=TIMEOUT):
        """Open the connection and authenticate when a password is given.

        Parameters:
            host: Redis hostname or IP address.
            port: Redis TCP port.
            password: Optional AUTH password.
            use_tls: Wrap the connection in TLS when True.
            timeout: Socket timeout in seconds.

        Raises:
            OSError: On connection failures or timeouts.
            RuntimeError: When AUTH is rejected.
        """
        import socket
        import ssl

        raw = socket.create_connection((host, port), timeout=timeout)
        self._sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host) if use_tls else raw
        self._buffer = b""
        if password:
            self.command("AUTH", password)

    def command(self, *args):
        """Send one command and return its parsed reply.

        Parameters:
            *args: Command name and arguments, as strings.

        Returns:
            The reply: str for simple/bulk strings, int for integers, list
            for arrays, or None for null bulk strings.

        Raises:
            RuntimeError: When the server replies with an error.
        """
        parts = [f"*{len(args)}\r\n".encode()]
        for arg in args:
            encoded = str(arg).encode()
            parts.append(b"$" + str(len(encoded)).encode() + b"\r\n" + encoded + b"\r\n")
        self._sock.sendall(b"".join(parts))
        return self._read_reply()

    def close(self):
        """Close the underlying socket.

        Returns:
            None.
        """
        self._sock.close()

    def _read_line(self):
        """Read one CRLF-terminated line from the socket buffer.

        Returns:
            The line's bytes, without the trailing CRLF.
        """
        while b"\r\n" not in self._buffer:
            self._buffer += self._sock.recv(4096)
        line, _, self._buffer = self._buffer.partition(b"\r\n")
        return line

    def _read_exact(self, length):
        """Read exactly length bytes (plus the trailing CRLF) from the socket.

        Parameters:
            length: Number of payload bytes to read.

        Returns:
            The payload bytes.
        """
        while len(self._buffer) < length + 2:
            self._buffer += self._sock.recv(4096)
        payload, self._buffer = self._buffer[:length], self._buffer[length + 2 :]
        return payload

    def _read_reply(self):
        """Parse one RESP reply from the stream.

        Returns:
            The parsed reply (see command()).

        Raises:
            RuntimeError: For RESP error replies or unknown reply types.
        """
        line = self._read_line()
        kind, body = line[:1], line[1:]
        if kind == b"+":
            return body.decode()
        if kind == b"-":
            raise RuntimeError(body.decode())
        if kind == b":":
            return int(body)
        if kind == b"$":
            length = int(body)
            return None if length == -1 else self._read_exact(length).decode(errors="replace")
        if kind == b"*":
            count = int(body)
            return None if count == -1 else [self._read_reply() for _ in range(count)]
        raise RuntimeError(f"unexpected RESP reply type: {line[:20]!r}")


def fetch_database():
    """Fetch Postgres and Redis internals directly from the database host.

    Postgres (one connection, pg_stat_database + pg_stat_activity +
    pg_settings): connections vs max_connections, idle-in-transaction count,
    queries blocked on locks, the longest-running active query (age and
    text), the oldest open transaction's age, cache hit ratio and database
    size. The poller's own backend is excluded from activity figures.

    Redis (raw RESP, no client library): clients vs maxclients, memory used
    vs maxmemory, and lifetime rejected-connection and evicted-key counters
    (both should stay 0 on a healthy broker).

    RQ (same Redis connection): per-queue job counts for every lifecycle
    state — queued, deferred, scheduled, started, finished, failed,
    cancelled — plus the registered worker count. Redis's main job here is
    backing the RQ workers, so queue health is the material signal.

    Returns:
        A dict with 'postgres', 'redis' and 'rq' sub-dicts, each carrying
        stats or an 'error'/'skipped' reason.
    """
    result = {}

    pg_env = require_env("DB_HOST", "DB_NAME", "DB_USERNAME", "DB_PASSWORD")
    if pg_env is None:
        result["postgres"] = {"skipped": "DB_* not set"}
    else:
        host, dbname, user, password = pg_env
        try:
            import psycopg2

            connection = psycopg2.connect(
                host=host,
                port=int(os.environ.get("DB_PORT", "5432")),
                dbname=dbname,
                user=user,
                password=password,
                connect_timeout=TIMEOUT,
            )
            with connection, connection.cursor() as cursor:
                # Headline database stats and the configured connection cap.
                cursor.execute(
                    """
                    SELECT numbackends,
                           round(100.0 * blks_hit / NULLIF(blks_hit + blks_read, 0), 1),
                           pg_size_pretty(pg_database_size(current_database())),
                           current_setting('max_connections')::int
                    FROM pg_stat_database WHERE datname = current_database()
                    """
                )
                backends, hit_ratio, size, max_connections = cursor.fetchone()

                # Activity health: stuck transactions, lock waits, and the
                # longest-running work, excluding this very connection.
                cursor.execute(
                    """
                    SELECT count(*) FILTER (WHERE state LIKE 'idle in transaction%'),
                           count(*) FILTER (WHERE wait_event_type = 'Lock'),
                           max(EXTRACT(EPOCH FROM (now() - query_start)))
                               FILTER (WHERE state = 'active'),
                           max(EXTRACT(EPOCH FROM (now() - xact_start)))
                               FILTER (WHERE xact_start IS NOT NULL)
                    FROM pg_stat_activity
                    WHERE datname = current_database() AND pid <> pg_backend_pid()
                    """
                )
                idle_in_tx, blocked, longest_query_s, oldest_tx_s = cursor.fetchone()

                # Text of the longest-running active query, for context.
                cursor.execute(
                    """
                    SELECT left(query, 200)
                    FROM pg_stat_activity
                    WHERE datname = current_database() AND pid <> pg_backend_pid()
                          AND state = 'active'
                    ORDER BY query_start ASC LIMIT 1
                    """
                )
                row = cursor.fetchone()
                longest_query_text = row[0] if row else None
            connection.close()
            result["postgres"] = {
                "connections": backends,
                "max_connections": max_connections,
                "idle_in_transaction": idle_in_tx,
                "blocked_on_locks": blocked,
                "longest_query_seconds": float(longest_query_s) if longest_query_s is not None else None,
                "longest_query_text": longest_query_text,
                "oldest_transaction_seconds": float(oldest_tx_s) if oldest_tx_s is not None else None,
                "cache_hit_pct": float(hit_ratio) if hit_ratio is not None else None,
                "size": size,
            }
        except ImportError:
            result["postgres"] = {"skipped": "psycopg2 not installed"}
        except Exception as error:
            result["postgres"] = {"error": str(error)[:200]}

    redis_env = require_env("REDIS_HOST")
    if redis_env is None:
        result["redis"] = {"skipped": "REDIS_HOST not set"}
    else:
        (redis_host,) = redis_env
        try:
            client = RespClient(
                redis_host,
                int(os.environ.get("REDIS_PORT", "6379")),
                os.environ.get("REDIS_PASSWORD") or None,
                os.environ.get("REDIS_TLS", "") == "1",
            )
            try:
                info = {
                    key: value
                    for line in client.command("INFO").splitlines()
                    if ":" in line and not line.startswith("#")
                    for key, _, value in [line.partition(":")]
                }

                # maxclients lives in CONFIG, which some setups disable.
                try:
                    config = client.command("CONFIG", "GET", "maxclients")
                    max_clients = int(config[1]) if config and len(config) > 1 else None
                except Exception:
                    max_clients = None

                result["redis"] = {
                    "clients": int(info.get("connected_clients", 0)),
                    "max_clients": max_clients,
                    "memory_used": info.get("used_memory_human"),
                    "memory_used_bytes": int(info.get("used_memory", 0)),
                    "max_memory_bytes": int(info.get("maxmemory", 0)),
                    "max_memory": info.get("maxmemory_human"),
                    "rejected_connections": int(info.get("rejected_connections", 0)),
                    "evicted_keys": int(info.get("evicted_keys", 0)),
                }

                # RQ job states live in per-queue registries: the queue list
                # itself plus one sorted set per lifecycle state.
                try:
                    queues = []
                    for queue_key in sorted(client.command("SMEMBERS", "rq:queues") or []):
                        name = queue_key.rsplit(":", 1)[-1]
                        queues.append(
                            {
                                "name": name,
                                "queued": client.command("LLEN", queue_key),
                                "deferred": client.command("ZCARD", f"rq:deferred:{name}"),
                                "scheduled": client.command("ZCARD", f"rq:scheduled:{name}"),
                                "started": client.command("ZCARD", f"rq:wip:{name}"),
                                "finished": client.command("ZCARD", f"rq:finished:{name}"),
                                "failed": client.command("ZCARD", f"rq:failed:{name}"),
                                "cancelled": client.command("ZCARD", f"rq:canceled:{name}"),
                            }
                        )
                    result["rq"] = {
                        "queues": queues,
                        "workers": client.command("SCARD", "rq:workers"),
                    }
                except Exception as error:
                    result["rq"] = {"error": str(error)[:200]}
            finally:
                client.close()
        except Exception as error:
            result["redis"] = {"error": str(error)[:200]}
            result["rq"] = {"error": str(error)[:200]}

    if "rq" not in result:
        result["rq"] = {"skipped": "REDIS_HOST not set"}
    return result


# Publishing normally takes seconds, so anything unfinished for this long is stuck.
PUBLISH_STUCK_SECONDS = 300


def fetch_publishing():
    """Fetch the elections whose public files aren't up to date.

    Reads the columns behind the `publish_status` runbook command straight
    from Postgres, so it still works when Django is down.

    Returns:
        A dict with 'total' (elections shown on the site), 'last_published_at'
        and 'unfinished': [{name, waiting_seconds, error}], one for each
        election with an unpublished change, a publish error or no publish at
        all ('waiting_seconds' can be None for that one). Or
        {'error'/'skipped': <reason>}.
    """
    env = require_env("DB_HOST", "DB_NAME", "DB_USERNAME", "DB_PASSWORD")
    if env is None:
        return {"skipped": "DB_* not set"}
    host, dbname, user, password = env
    try:
        import psycopg2
        import psycopg2.errors
    except ImportError:
        return {"skipped": "psycopg2 not installed"}

    try:
        connection = psycopg2.connect(
            host=host,
            port=int(os.environ.get("DB_PORT", "5432")),
            dbname=dbname,
            user=user,
            password=password,
            connect_timeout=TIMEOUT,
            # So a locked table can't hang the whole dashboard.
            options=f"-c statement_timeout={TIMEOUT * 1000}",
        )
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT name,
                           published_at IS NULL
                               OR data_version > published_version
                               OR last_publish_error <> '',
                           EXTRACT(EPOCH FROM now() - CASE
                               WHEN data_version > published_version THEN data_changed_at
                               ELSE published_at
                           END),
                           last_publish_error,
                           published_at
                    FROM demsausage.app_elections
                    WHERE NOT is_hidden
                    ORDER BY id DESC
                    """
                )
                rows = cursor.fetchall()
        finally:
            connection.close()
    except psycopg2.errors.UndefinedColumn:
        return {"skipped": "the new publishing isn't on this database yet"}
    except Exception as error:
        return {"error": str(error)[:200]}

    return {
        "total": len(rows),
        "last_published_at": max((row[4] for row in rows if row[4]), default=None),
        "unfinished": [
            {
                "name": name,
                "waiting_seconds": float(waiting) if waiting is not None else None,
                "error": error,
            }
            for name, unfinished, waiting, error, _ in rows
            if unfinished
        ],
    }


CLOUDFLARE_RANGES = (
    (300, "5m"),
    (900, "15m"),
    (1800, "30m"),
    (3600, "1h"),
    (21600, "6h"),
    (86400, "24h"),
    (259200, "3d"),
    (604800, "7d"),
)


def fetch_cloudflare():
    """Fetch zone traffic analytics from the Cloudflare GraphQL API.

    For each zone the token can see:

    - Timeseries (httpRequestsAdaptiveGroups) at two resolutions — 15-minute
      buckets over 7 days and 1-minute buckets over the last hour (used by
      the sub-hour range options): requests, visits, pageviews (HTML
      responses), bytes served (total and edge-cached), edge 5xx, origin
      connection failures (52x statuses) and average origin response time.
    - Mitigated requests and their security actions from
      firewallEventsAdaptive (raw events, bucketed here, since the aggregated
      firewall dataset isn't on the Free plan). The newest 10,000 events are
      fetched, so during heavy attack weeks the oldest buckets may undercount
      while recent windows stay accurate.
    - Per range-window top-5 paths, client IPs and countries, Australian
      traffic by serving PoP (coloCode — a state-level geography proxy, since
      the dataset has no client region field), plus cache-status and
      HTTP-status-code breakdowns, for the card's switchable panels.

    Returns:
        A dict with {'zones': [{name, dashboard_url, series: {'coarse':
        {metric: [[iso, value], ...]}, 'fine': {...}}, windows: {seconds:
        {'top_paths': [{path, count}], 'top_ips': [{ip, count}],
        'top_countries': [{country, count}], 'cache': [{status, count}],
        'status': [{code, count}], 'security': [{action, count}]}}}, ...]}
        or {'error'/'skipped': <reason>}.
    """
    env = require_env("CLOUDFLARE_API_TOKEN")
    if env is None:
        return {"skipped": "CLOUDFLARE_API_TOKEN not set"}
    (token,) = env
    headers = {"Authorization": f"Bearer {token}"}

    def graphql(query, variables):
        """Run one GraphQL query and return the zone payload.

        Parameters:
            query: The GraphQL document.
            variables: Query variables (zoneTag, since, until...).

        Returns:
            The first zone's data dict.

        Raises:
            RuntimeError: When the API reports GraphQL errors.
            requests.HTTPError: On transport errors.
        """
        response = requests.post(
            "https://api.cloudflare.com/client/v4/graphql",
            headers=headers,
            json={"query": query, "variables": variables},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("errors"):
            raise RuntimeError(str(payload["errors"])[:200])
        return payload["data"]["viewer"]["zones"][0]

    def timeseries_query(dimension, limit):
        """Build the aliased timeseries query for one bucket dimension.

        Parameters:
            dimension: Time dimension name, e.g. 'datetimeFifteenMinutes'.
            limit: Per-alias group limit.

        Returns:
            The GraphQL document string.
        """
        window = "filter: { datetime_geq: $since, datetime_lt: $until"
        return f"""
        query ($zoneTag: String!, $since: Time!, $until: Time!) {{
          viewer {{
            zones(filter: {{ zoneTag: $zoneTag }}) {{
              traffic: httpRequestsAdaptiveGroups(limit: {limit}, {window} }}) {{
                count
                sum {{ edgeResponseBytes visits }}
                avg {{ originResponseDurationMs }}
                dimensions {{ {dimension} }}
              }}
              pageviews: httpRequestsAdaptiveGroups(
                limit: {limit}, {window}, edgeResponseContentTypeName: "html" }}
              ) {{ count dimensions {{ {dimension} }} }}
              cached: httpRequestsAdaptiveGroups(
                limit: {limit}, {window}, cacheStatus_in: ["hit", "revalidated", "stale"] }}
              ) {{ count sum {{ edgeResponseBytes }} dimensions {{ {dimension} }} }}
              errors: httpRequestsAdaptiveGroups(
                limit: {limit}, {window}, edgeResponseStatus_geq: 500 }}
              ) {{ count dimensions {{ {dimension} }} }}
              originFailures: httpRequestsAdaptiveGroups(
                limit: {limit}, {window}, edgeResponseStatus_geq: 520, edgeResponseStatus_leq: 526 }}
              ) {{ count dimensions {{ {dimension} }} }}
            }}
          }}
        }}
        """

    def build_series(zone_data, dimension, mitigated_buckets, bucket_seconds):
        """Assemble aligned metric series from one timeseries response.

        Parameters:
            zone_data: The GraphQL zone payload.
            dimension: The time dimension used in the query.
            mitigated_buckets: Dict of floored epoch -> firewall event count.
            bucket_seconds: Bucket width, for flooring mitigated epochs.

        Returns:
            A dict of metric name -> [[iso_time, value], ...], aligned to the
            traffic buckets so sparse series carry explicit zeroes.
        """

        def buckets(alias, value):
            """Collect one alias's groups into a time-keyed dict.

            Parameters:
                alias: Alias name in the GraphQL response.
                value: Function extracting the numeric value from a group.

            Returns:
                A dict mapping the bucket's ISO time to its value.
            """
            return {group["dimensions"][dimension]: value(group) for group in zone_data[alias]}

        totals = buckets("traffic", lambda group: group["count"])
        visits = buckets("traffic", lambda group: group["sum"]["visits"])
        bytes_served = buckets("traffic", lambda group: group["sum"]["edgeResponseBytes"])
        origin_ms = buckets("traffic", lambda group: group["avg"]["originResponseDurationMs"] or 0)
        pageviews = buckets("pageviews", lambda group: group["count"])
        cached = buckets("cached", lambda group: group["count"])
        cached_bytes = buckets("cached", lambda group: group["sum"]["edgeResponseBytes"])
        errors = buckets("errors", lambda group: group["count"])
        origin_fail = buckets("originFailures", lambda group: group["count"])

        times = sorted(totals)
        return {
            "requests": [[time, totals[time]] for time in times],
            "visits": [[time, visits[time]] for time in times],
            "pageviews": [[time, pageviews.get(time, 0)] for time in times],
            "bandwidth": [[time, round(bytes_served[time] / 1024 / 1024, 1)] for time in times],
            "cached_bandwidth": [[time, round(cached_bytes.get(time, 0) / 1024 / 1024, 1)] for time in times],
            "cache_hit": [
                [time, round(100.0 * cached.get(time, 0) / totals[time], 1)] for time in times if totals[time]
            ],
            "origin_ms": [[time, round(origin_ms[time], 1)] for time in times],
            "errors": [[time, errors.get(time, 0)] for time in times],
            "origin_failures": [[time, origin_fail.get(time, 0)] for time in times],
            "mitigated": [
                [time, mitigated_buckets.get(to_epoch(time) // bucket_seconds * bucket_seconds, 0)]
                for time in times
            ],
        }

    try:
        # Resolve zones: explicit pin, otherwise discover (the listing also
        # carries the account id, used for dashboard deep-links).
        configured = os.environ.get("CLOUDFLARE_ZONE_ID", "").strip()
        if configured:
            zones = [(configured, "zone", None)]
        else:
            listing = requests.get(
                "https://api.cloudflare.com/client/v4/zones",
                headers=headers,
                params={"per_page": 50},
                timeout=TIMEOUT,
            )
            listing.raise_for_status()
            zones = [
                (zone["id"], zone["name"], (zone.get("account") or {}).get("id"))
                for zone in listing.json()["result"]
            ]

        now = datetime.now(timezone.utc)
        iso = lambda moment: moment.strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731

        results = []
        for zone_id, zone_name, account_id in zones:
            try:
                week = {"zoneTag": zone_id, "since": iso(now - timedelta(days=7)), "until": iso(now)}
                hour = {"zoneTag": zone_id, "since": iso(now - timedelta(hours=1)), "until": iso(now)}

                # Mitigated requests: raw firewall events (with their security
                # action), bucketed locally.
                firewall = graphql(
                    """
                    query ($zoneTag: String!, $since: Time!, $until: Time!) {
                      viewer {
                        zones(filter: { zoneTag: $zoneTag }) {
                          events: firewallEventsAdaptive(
                            limit: 10000, orderBy: [datetime_DESC],
                            filter: { datetime_geq: $since, datetime_lt: $until }
                          ) { datetime action }
                        }
                      }
                    }
                    """,
                    week,
                )
                fw_events = [(to_epoch(event["datetime"]), event["action"]) for event in firewall["events"]]
                mitigated_15m = {}
                mitigated_1m = {}
                for epoch, _ in fw_events:
                    mitigated_15m[epoch // 900 * 900] = mitigated_15m.get(epoch // 900 * 900, 0) + 1
                    mitigated_1m[epoch // 60 * 60] = mitigated_1m.get(epoch // 60 * 60, 0) + 1

                coarse_data = graphql(timeseries_query("datetimeFifteenMinutes", 700), week)
                fine_data = graphql(timeseries_query("datetimeMinute", 70), hour)

                # Per-window panel data: top paths/IPs/countries, cache and
                # status-code breakdowns; security actions come from the raw
                # firewall events fetched above.
                windows = {}
                panel_query = """
                query ($zoneTag: String!, $since: Time!, $until: Time!) {
                  viewer {
                    zones(filter: { zoneTag: $zoneTag }) {
                      topPaths: httpRequestsAdaptiveGroups(
                        limit: 5, orderBy: [count_DESC],
                        filter: { datetime_geq: $since, datetime_lt: $until }
                      ) { count dimensions { clientRequestPath } }
                      topIPs: httpRequestsAdaptiveGroups(
                        limit: 5, orderBy: [count_DESC],
                        filter: { datetime_geq: $since, datetime_lt: $until }
                      ) { count dimensions { clientIP } }
                      topCountries: httpRequestsAdaptiveGroups(
                        limit: 5, orderBy: [count_DESC],
                        filter: { datetime_geq: $since, datetime_lt: $until }
                      ) { count dimensions { clientCountryName } }
                      auColos: httpRequestsAdaptiveGroups(
                        limit: 8, orderBy: [count_DESC],
                        filter: { datetime_geq: $since, datetime_lt: $until, clientCountryName: "AU" }
                      ) { count dimensions { coloCode } }
                      cacheBreakdown: httpRequestsAdaptiveGroups(
                        limit: 15, orderBy: [count_DESC],
                        filter: { datetime_geq: $since, datetime_lt: $until }
                      ) { count dimensions { cacheStatus } }
                      statusBreakdown: httpRequestsAdaptiveGroups(
                        limit: 15, orderBy: [count_DESC],
                        filter: { datetime_geq: $since, datetime_lt: $until }
                      ) { count dimensions { edgeResponseStatus } }
                    }
                  }
                }
                """
                now_epoch = int(now.timestamp())
                for seconds, _ in CLOUDFLARE_RANGES:
                    window_vars = {
                        "zoneTag": zone_id,
                        "since": iso(now - timedelta(seconds=seconds)),
                        "until": iso(now),
                    }
                    panel = graphql(panel_query, window_vars)

                    # Security actions for this window, from the raw events.
                    action_counts = {}
                    for epoch, action in fw_events:
                        if epoch >= now_epoch - seconds:
                            action_counts[action] = action_counts.get(action, 0) + 1

                    windows[seconds] = {
                        "top_paths": [
                            {"path": group["dimensions"]["clientRequestPath"], "count": group["count"]}
                            for group in panel["topPaths"]
                        ],
                        "top_ips": [
                            {"ip": group["dimensions"]["clientIP"], "count": group["count"]}
                            for group in panel["topIPs"]
                        ],
                        "top_countries": [
                            {"country": group["dimensions"]["clientCountryName"], "count": group["count"]}
                            for group in panel["topCountries"]
                        ],
                        "au_colos": [
                            {"colo": group["dimensions"]["coloCode"], "count": group["count"]}
                            for group in panel["auColos"]
                        ],
                        "cache": [
                            {"status": group["dimensions"]["cacheStatus"], "count": group["count"]}
                            for group in panel["cacheBreakdown"]
                        ],
                        "status": [
                            {"code": group["dimensions"]["edgeResponseStatus"], "count": group["count"]}
                            for group in panel["statusBreakdown"]
                        ],
                        "security": sorted(
                            ({"action": action, "count": count} for action, count in action_counts.items()),
                            key=lambda entry: -entry["count"],
                        ),
                    }

                results.append(
                    {
                        "name": zone_name,
                        "series": {
                            "coarse": build_series(coarse_data, "datetimeFifteenMinutes", mitigated_15m, 900),
                            "fine": build_series(fine_data, "datetimeMinute", mitigated_1m, 60),
                        },
                        "windows": windows,
                        "dashboard_url": f"https://dash.cloudflare.com/?to=/:account/{zone_name}/analytics/traffic",
                        "dashboards_url": (
                            f"https://dash.cloudflare.com/{account_id}/{zone_name}/dashboards" if account_id else None
                        ),
                    }
                )
            except Exception as error:
                results.append({"name": zone_name, "error": str(error)[:200]})
        return {"zones": results}
    except Exception as error:
        return {"error": str(error)[:200]}


def fetch_mailgun():
    """Fetch hourly delivery timeseries and recent failures from Mailgun.

    Uses the Metrics API for seven days of hourly sent/delivered/failed/
    opened counts ('sent' is Mailgun's accepted_count: messages accepted into
    its sending queue), powering range-controlled sparklines like the
    DigitalOcean/AWS cards. The Logs API supplies recent failure events with
    recipients and reasons; its retention is plan-limited (five days on this
    account), so failures may cover less history than the metrics.

    Returns:
        A dict with 'series' ({sent, delivered, failed, opened} lists of
        [epoch, count] pairs, hourly) and a 'failures' list of {epoch, time,
        recipient, severity, reason} dicts newest first (or
        {'failures_error': <reason>} when the Logs API call fails), or
        {'error'/'skipped': <reason>}.
    """
    env = require_env("MAILGUN_API_KEY")
    if env is None:
        return {"skipped": "MAILGUN_API_KEY not set"}
    (api_key,) = env
    base = os.environ.get("MAILGUN_API_BASE", "https://api.mailgun.net").rstrip("/")

    def hourly_series(days=7):
        """Fetch hourly counts for the four headline metrics.

        Parameters:
            days: How many days of history to request.

        Returns:
            A dict mapping sent/delivered/failed/opened to chronological
            [epoch, count] pair lists.
        """
        now = datetime.now(timezone.utc)
        body = {
            "start": format_datetime(now - timedelta(days=days)),
            "end": format_datetime(now),
            "resolution": "hour",
            "metrics": ["accepted_count", "delivered_count", "failed_count", "opened_count"],
            "dimensions": ["time"],
        }
        response = requests.post(f"{base}/v1/analytics/metrics", auth=("api", api_key), json=body, timeout=TIMEOUT)
        response.raise_for_status()

        # One item per hour bucket; the time dimension is an RFC 2822 string.
        buckets = []
        for item in response.json().get("items", []):
            time_value = next(
                (dim["value"] for dim in item.get("dimensions", []) if dim.get("dimension") == "time"), None
            )
            if time_value is None:
                continue
            epoch = int(parsedate_to_datetime(time_value).timestamp())
            buckets.append((epoch, item.get("metrics", {})))
        buckets.sort()

        keys = {
            "sent": "accepted_count",
            "delivered": "delivered_count",
            "failed": "failed_count",
            "opened": "opened_count",
        }
        return {
            name: [[epoch, metrics.get(metric_key, 0)] for epoch, metrics in buckets]
            for name, metric_key in keys.items()
        }

    def recent_failures(limit=100):
        """Fetch recent failed-delivery events from the Logs API.

        Log retention is plan-limited (currently 5 days on this account) and
        the API rejects windows that reach past it, so the request is retried
        with progressively shorter windows until one is accepted. The API
        caps page size at 100 items.

        Parameters:
            limit: Maximum number of failure rows to return.

        Returns:
            A list of {epoch, time, recipient, severity, reason} dicts,
            newest first. Field extraction is defensive because the Logs API
            item shape varies between event types and plans.

        Raises:
            requests.HTTPError: When every window is rejected.
        """
        now = datetime.now(timezone.utc)
        response = None
        for days in (7, 4, 2, 1):
            body = {
                "start": format_datetime(now - timedelta(days=days)),
                "end": format_datetime(now),
                "filter": {
                    "AND": [
                        {"attribute": "event", "comparator": "=", "values": [{"label": "failed", "value": "failed"}]}
                    ]
                },
                "pagination": {"sort": "timestamp:desc", "limit": limit},
            }
            response = requests.post(f"{base}/v1/analytics/logs", auth=("api", api_key), json=body, timeout=TIMEOUT)
            if response.status_code == 400 and "retention" in response.text:
                continue
            break
        response.raise_for_status()

        failures = []
        for item in response.json().get("items", []):
            delivery = item.get("delivery-status") or item.get("delivery_status") or {}
            reason = (
                delivery.get("description")
                or delivery.get("message")
                or item.get("reason")
                or "?"
            )
            code = delivery.get("code")
            if code:
                reason = f"[{code}] {reason}"
            timestamp = item.get("@timestamp") or item.get("timestamp")
            epoch = None
            if timestamp:
                epoch = int(datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).timestamp())
            failures.append(
                {
                    "epoch": epoch,
                    "time": timestamp,
                    "recipient": item.get("recipient", "?"),
                    "severity": item.get("severity", "?"),
                    "reason": str(reason)[:160],
                }
            )
        return failures

    try:
        result = {"series": hourly_series()}
        try:
            result["failures"] = recent_failures()
        except Exception as error:
            result["failures_error"] = str(error)[:160]
        return result
    except Exception as error:
        return {"error": str(error)[:200]}


def fetch_sentry():
    """Fetch error volume, issue and feedback counts from Sentry.

    Uses stats_v2 (7 days, hourly) for the accepted-error timeseries that
    powers the card's sparkline. The issues endpoint is queried once per
    range-control window (1h/6h/24h/3d/7d) for the unresolved-issue count,
    the top five by frequency, and the user-feedback count
    (issue.category:feedback), so the static page can switch all of them
    client-side alongside the sparkline.

    Returns:
        A dict with {'org', 'issues_url', 'events_series': [[iso_time,
        count], ...], 'windows': {seconds: {'issues': int or None (capped at
        100), 'top': [{title, count}, ...], 'feedback': int or None}}} or
        {'error'/'skipped': <reason>}.
    """
    env = require_env("SENTRY_API_TOKEN")
    if env is None:
        return {"skipped": "SENTRY_API_TOKEN not set"}
    (token,) = env
    headers = {"Authorization": f"Bearer {token}"}

    try:
        slug = os.environ.get("SENTRY_ORG_SLUG", "").strip()
        if not slug:
            listing = requests.get("https://sentry.io/api/0/organizations/", headers=headers, timeout=TIMEOUT)
            listing.raise_for_status()
            slug = listing.json()[0]["slug"]

        # Accepted-error timeseries for the sparkline.
        stats = requests.get(
            f"https://sentry.io/api/0/organizations/{slug}/stats_v2/",
            headers=headers,
            params={
                "statsPeriod": "7d",
                "interval": "1h",
                "groupBy": "outcome",
                "field": "sum(quantity)",
                "category": "error",
            },
            timeout=TIMEOUT,
        )
        stats.raise_for_status()
        payload = stats.json()
        intervals = payload.get("intervals", [])
        accepted = next(
            (group for group in payload.get("groups", []) if group["by"]["outcome"] == "accepted"), None
        )
        counts = accepted.get("series", {}).get("sum(quantity)", []) if accepted else []
        events_series = [[interval, count] for interval, count in zip(intervals, counts)]

        # Issue and feedback counts per range-control window, so the static
        # page can switch them client-side along with the sparkline.
        windows = {}
        for seconds, period in ((3600, "1h"), (21600, "6h"), (86400, "24h"), (259200, "3d"), (604800, "7d")):
            window = {"issues": None, "top": [], "feedback": None}
            try:
                issues = requests.get(
                    f"https://sentry.io/api/0/organizations/{slug}/issues/",
                    headers=headers,
                    params={"query": "is:unresolved", "statsPeriod": period, "sort": "freq", "limit": 100},
                    timeout=TIMEOUT,
                )
                issues.raise_for_status()
                issue_list = issues.json()
                window["issues"] = len(issue_list)
                window["top"] = [
                    {"title": issue["title"][:120], "count": issue.get("count")} for issue in issue_list[:5]
                ]
            except Exception:
                pass
            try:
                feedback = requests.get(
                    f"https://sentry.io/api/0/organizations/{slug}/issues/",
                    headers=headers,
                    params={"query": "issue.category:feedback", "statsPeriod": period, "limit": 100},
                    timeout=TIMEOUT,
                )
                feedback.raise_for_status()
                window["feedback"] = len(feedback.json())
            except Exception:
                pass
            windows[seconds] = window

        return {
            "org": slug,
            "issues_url": f"https://sentry.io/organizations/{slug}/issues/",
            "events_series": events_series,
            "windows": windows,
        }
    except Exception as error:
        return {"error": str(error)[:200]}


def fetch_status_feeds():
    """Poll the provider status feeds for an "is the provider down" row.

    Returns:
        A dict mapping provider name to its Statuspage indicator ('none',
        'minor', 'major', 'critical'), 'ok' for the AWS RSS feed, or an error
        string.
    """
    indicators = {}
    for name, url in STATUS_FEEDS.items():
        try:
            response = requests.get(url, timeout=TIMEOUT)
            if response.status_code != 200:
                indicators[name] = f"HTTP {response.status_code}"
            elif url.endswith(".json"):
                indicators[name] = response.json().get("status", {}).get("indicator", "?")
            else:
                indicators[name] = "ok"
        except Exception as error:
            indicators[name] = str(error)[:60]
    return indicators


# ---------------------------------------------------------------------------
# Rendering: one self-contained HTML page from the snapshot dict.
# ---------------------------------------------------------------------------


def esc(value):
    """HTML-escape a value for safe interpolation into the page.

    Parameters:
        value: Any value; converted with str() first.

    Returns:
        The escaped string, or an em-dash placeholder for None.
    """
    return html.escape(str(value)) if value is not None else "—"


def num(value):
    """Format a number with thousands separators for display.

    Parameters:
        value: The value to format; non-numeric values pass through unchanged.

    Returns:
        A string like '10,000' for numbers, or the original value otherwise.

    Example:
        num(6040504) returns '6,040,504'.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    return f"{value:,}"


def fmt_mb(megabytes):
    """Format a megabyte quantity with an auto-scaled unit.

    Parameters:
        megabytes: Amount in MB, or None.

    Returns:
        A human string like '870 KB', '19.2 GB' or '1.1 TB' (two significant
        styles: one decimal under 100, whole numbers above), or an em-dash
        for None.

    Example:
        fmt_mb(19612.3) returns '19.2 GB'.
    """
    if megabytes is None:
        return "—"
    value = megabytes * 1024 * 1024
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            break
        value /= 1024
    return f"{value:,.0f} {unit}" if value >= 100 else f"{value:,.1f} {unit}"


def fmt_duration(seconds):
    """Format a duration in seconds as a short human-readable string.

    Parameters:
        seconds: Duration in seconds, or None.

    Returns:
        A string like '42s', '3m 10s' or '2h 05m', or an em-dash for None.

    Example:
        fmt_duration(3723) returns '1h 02m'.
    """
    if seconds is None:
        return "—"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60:02d}s"
    return f"{seconds // 3600}h {(seconds % 3600) // 60:02d}m"


def to_epoch(timestamp):
    """Convert a series timestamp to a unix epoch integer.

    Parameters:
        timestamp: A unix epoch number or an ISO-8601 string (both occur in
            snapshot series).

    Returns:
        The unix epoch as an int.
    """
    if isinstance(timestamp, (int, float)):
        return int(timestamp)
    return int(datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).timestamp())


def series_points(pairs):
    """Split a timestamped series into sparkline values and tooltip labels.

    Parameters:
        pairs: Sequence of [timestamp, value] pairs where the timestamp is a
            unix epoch number or an ISO-8601 string (both occur in snapshots).

    Returns:
        A (values, labels) tuple: numeric values in order, and matching
        human-readable labels like '28 Nov 14:32' in the dashboard timezone
        (DASHBOARD_TZ, default Australia/Perth).
    """
    local_tz = display_timezone()
    values, labels = [], []
    for timestamp, value in pairs:
        values.append(value)
        if isinstance(timestamp, (int, float)):
            moment = datetime.fromtimestamp(timestamp, tz=timezone.utc)
        else:
            moment = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
        labels.append(moment.astimezone(local_tz).strftime("%d %b %H:%M"))
    return values, labels


def sparkline(values, labels=None, unit="", height=40, epochs=None, group=None, agg="avg", fine=None):
    """Emit a placeholder that the page script turns into an ApexCharts sparkline.

    Tabler itself ships no charting library; its dashboards pair with
    ApexCharts, which the page loads from the jsDelivr CDN. Each placeholder
    carries its data in a data-spark attribute; a script at the end of the
    page instantiates an area sparkline with hover tooltips (timestamp +
    value) for every placeholder.

    Parameters:
        values: Sequence of numeric values, oldest first.
        labels: Optional per-point tooltip labels (timestamps); same length
            as values.
        unit: Suffix shown after the value in the tooltip, for example '%'.
        height: Chart height in pixels.
        epochs: Optional per-point unix timestamps enabling client-side
            time-range filtering; same length as values.
        group: Optional range-group name; a matching [data-range-controls]
            button group on the page re-slices every chart in the group.
        agg: How the paired stat summarises the selected window: 'avg' for
            gauges (CPU %) or 'sum' for counts (emails sent).
        fine: Optional higher-resolution dataset dict with keys values,
            labels, epochs and threshold (seconds); ranges at or below the
            threshold use it instead of the main dataset.

    Returns:
        The placeholder div's HTML string, or an empty string when there are
        fewer than two datapoints to chart.
    """
    if not values or len(values) < 2:
        return ""
    payload = html.escape(
        json.dumps(
            {
                "values": values,
                "labels": labels,
                "unit": unit,
                "height": height,
                "epochs": epochs,
                "group": group,
                "agg": agg,
                "fine": fine,
            }
        )
    )
    return f'<div class="spark" data-spark="{payload}"></div>'


def card(title, body, columns="col-sm-6 col-lg-4", actions="", footer=""):
    """Wrap a block of HTML in a Tabler card inside a grid column.

    Parameters:
        title: Card heading text.
        body: Pre-escaped HTML for the card body.
        columns: Bootstrap/Tabler column classes controlling the card's width.
        actions: Optional pre-escaped HTML placed in the header's card-actions
            slot (for example a time-range button group).
        footer: Optional pre-escaped HTML for a card footer (for example
            vendor deep-links).

    Returns:
        The card's HTML string, ready to drop into a row of cards.
    """
    actions_html = f'<div class="card-actions">{actions}</div>' if actions else ""
    footer_html = f'<div class="card-footer">{footer}</div>' if footer else ""
    return (
        f'<div class="{columns}"><div class="card">'
        f'<div class="card-header"><h3 class="card-title">{esc(title)}</h3>{actions_html}</div>'
        f'<div class="card-body">{body}</div>{footer_html}'
        f"</div></div>"
    )


def datagrid(items):
    """Render key/value pairs as a Tabler datagrid.

    Parameters:
        items: Sequence of (title, content_html) pairs; content is NOT escaped
            so callers can embed badges or markup, and must escape plain text.

    Returns:
        The datagrid's HTML string.
    """
    cells = "".join(
        f'<div class="datagrid-item"><div class="datagrid-title">{esc(title)}</div>'
        f'<div class="datagrid-content">{content}</div></div>'
        for title, content in items
    )
    return f'<div class="datagrid">{cells}</div>'


def progress_bar(percent, color="green"):
    """Render a slim Tabler progress bar for a percentage value.

    Parameters:
        percent: Percentage 0-100, or None for no bar.
        color: Tabler color name for the filled portion.

    Returns:
        The progress bar's HTML string, or an empty string for None.
    """
    if percent is None:
        return ""
    return (
        f'<div class="progress progress-sm mt-1"><div class="progress-bar bg-{color}" '
        f'style="width: {min(max(percent, 0), 100)}%" role="progressbar" '
        f'aria-valuenow="{percent}" aria-valuemin="0" aria-valuemax="100"></div></div>'
    )


def stat_or_problem(data, render):
    """Render a service's card body, or its skip/error state.

    Parameters:
        data: The service's snapshot dict.
        render: Zero-argument callable producing the happy-path body HTML.

    Returns:
        The body HTML: a muted note for skipped services, a highlighted error
        for failures, otherwise the output of render().
    """
    if "skipped" in data:
        return f'<p class="text-secondary mb-0">Not configured: {esc(data["skipped"])}</p>'
    if "error" in data:
        return f'<p class="text-danger mb-0">Error: {esc(data["error"])}</p>'
    return render()


DEFAULT_RANGE_OPTIONS = ((3600, "1h"), (21600, "6h"), (86400, "24h"))


def range_control(group, options=DEFAULT_RANGE_OPTIONS, active=None):
    """Build the segmented time-range control for a range group of charts.

    Parameters:
        group: Range-group name matching the sparklines' group parameter.
        options: Sequence of (seconds, label) pairs.
        active: Seconds value of the initially active option (the page script
            applies it on load); defaults to the first option.

    Returns:
        The button group's HTML string.
    """
    active_seconds = active if active is not None else options[0][0]
    buttons = "".join(
        f'<button type="button" class="btn btn-outline-secondary{" active" if seconds == active_seconds else ""}" '
        f'data-range="{seconds}">{esc(label)}</button>'
        for seconds, label in options
    )
    return (
        f'<div class="btn-group btn-group-sm" role="group" aria-label="Time range" '
        f'data-range-controls="{esc(group)}">{buttons}</div>'
    )


def fine_payload(series, threshold=3600):
    """Build the high-resolution dataset payload for a dual-resolution chart.

    Parameters:
        series: [timestamp, value] pairs at the finer resolution.
        threshold: Largest range (seconds) that should use this dataset.

    Returns:
        A dict with values, labels, epochs and threshold for sparkline()'s
        fine parameter, or None for an empty series.
    """
    if not series:
        return None
    values, labels = series_points(series)
    return {
        "values": values,
        "labels": labels,
        "epochs": [to_epoch(point[0]) for point in series],
        "threshold": threshold,
    }


def resource_rows(metrics, group, agg="avg"):
    """Render labelled stat rows with range-grouped sparklines.

    Used by the DigitalOcean, AWS, Mailgun, Sentry and Cloudflare cards so
    all follow the same layout: each metric gets a subheader row (label left,
    window stat right) with its sparkline below, wired into the card's
    time-range group.

    Parameters:
        metrics: Sequence of (label, latest_value, series, unit) tuples —
            series is a list of [timestamp, value] pairs — optionally with a
            fifth element: a finer-resolution series used for sub-threshold
            ranges (see fine_payload()).
        group: Range-group name shared with the card's range_control().
        agg: Window statistic shown beside each label: 'avg' for gauges or
            'sum' for counts (gauges get an '(avg)' label suffix).

    Returns:
        The rows' HTML string.
    """
    # Gauges are labelled '(avg)'; counts read naturally without a suffix.
    suffix = " (avg)" if agg == "avg" else ""
    rows = []
    for item in metrics:
        label, latest, series, unit = item[:4]
        fine = fine_payload(item[4]) if len(item) > 4 else None
        values, labels = series_points(series)
        # The range-slicing script does numeric arithmetic on these, so ISO
        # timestamps (e.g. Sentry's) must become epoch ints here.
        epochs = [to_epoch(point[0]) for point in series]
        spark = sparkline(
            values, labels, unit=unit, height=28, epochs=epochs, group=group, agg=agg, fine=fine
        ) or '<div class="text-secondary">no data</div>'
        # The 'bytesMB' sentinel means values are megabytes that should be
        # displayed with an auto-scaled unit (KB/MB/GB/TB).
        stat = fmt_mb(latest) if unit == "bytesMB" else f"{num(latest)}{unit}"
        rows.append(
            f'<div class="d-flex justify-content-between align-items-baseline mt-2">'
            f'<span class="subheader">{esc(label)}{esc(suffix)}</span>'
            f"<strong>{esc(stat)}</strong></div>"
            f"{spark}"
        )
    return "".join(rows)


def stacked_breakdown(entries, color_for, info=None):
    """Render a stacked 100% bar plus legend for a categorical breakdown.

    Parameters:
        entries: Sequence of (label, count) pairs, largest first.
        color_for: Function mapping a label to a Tabler colour name.
        info: Optional dict mapping a label to explanatory tooltip text,
            shown as a small info icon beside that label in the legend.

    Returns:
        The HTML string: one segmented progress bar (segments carry rich
        tooltips) and one legend row per label with its count and share, or
        a muted note when there is nothing to show.
    """
    total = sum(count for _, count in entries)
    if not total:
        return '<p class="text-secondary mb-0">nothing in window</p>'
    segments = []
    legend = []
    for label, count in entries:
        color = color_for(label)
        pct = round(100.0 * count / total, 1)
        segments.append(
            f'<div class="progress-bar bg-{color}" style="width: {pct}%" '
            f'data-bs-toggle="tooltip" title="{esc(label)}: {esc(num(count))} ({pct}%)"></div>'
        )
        info_icon = ""
        if info and label in info:
            info_icon = (
                f'<span class="ms-1 text-secondary" style="cursor: help" '
                f'data-bs-toggle="tooltip" title="{esc(info[label])}">ⓘ</span>'
            )
        legend.append(
            f'<div class="d-flex align-items-center">'
            f'<span class="badge bg-{color} me-2" style="width: .6rem; height: .6rem; padding: 0"></span>'
            f"{esc(label)}{info_icon}"
            f'<strong class="ms-auto">{esc(num(count))}</strong>'
            f'<span class="text-secondary ms-1" style="min-width: 3.5rem; text-align: right">{pct}%</span>'
            f"</div>"
        )
    return f'<div class="progress mb-2" style="height: .75rem">{"".join(segments)}</div>{"".join(legend)}'


def render_html(snapshot):
    """Build the full dashboard page from a snapshot.

    Parameters:
        snapshot: The dict produced by build_snapshot(), keyed by service.

    Returns:
        A complete HTML document string styled with Tabler (loaded from the
        jsDelivr CDN, so viewing the page requires internet access).
    """
    cards = []

    # --- Cloudflare: traffic is the headline card -------------------------
    cloudflare = snapshot["cloudflare"]

    def cloudflare_body():
        rows = []
        for zone in cloudflare.get("zones", []):
            if "error" in zone:
                rows.append(f'<p class="text-danger">{esc(zone["name"])}: {esc(zone["error"])}</p>')
                continue

            coarse = zone.get("series", {}).get("coarse", {})
            fine = zone.get("series", {}).get("fine", {})

            def window_sum(name, points=96):
                """Sum a coarse series' most recent buckets for the initial stat.

                Parameters:
                    name: Metric name within the coarse series dict.
                    points: Trailing buckets to sum (96 ≈ 24h of 15-minute
                        buckets).

                Returns:
                    The sum, or None for an empty series.
                """
                series = coarse.get(name, [])
                return sum(value for _, value in series[-points:]) if series else None

            def window_avg(name, points=96):
                """Average a coarse series' most recent buckets.

                Parameters:
                    name: Metric name within the coarse series dict.
                    points: Trailing buckets to average.

                Returns:
                    The rounded average, or None for an empty series.
                """
                series = coarse.get(name, [])[-points:]
                return round(sum(value for _, value in series) / len(series), 1) if series else None

            if len(cloudflare.get("zones", [])) > 1:
                rows.append(f'<div class="subheader mb-2">{esc(zone["name"])}</div>')

            def section(label, extra=""):
                """Render a bordered section header for one card column.

                Parameters:
                    label: Section heading text.
                    extra: Optional pre-escaped HTML appended inside the
                        header (for example an info icon).

                Returns:
                    The header's HTML string.
                """
                return f'<div class="subheader border-bottom pb-1 mb-2">{esc(label)}{extra}</div>'

            def count_table(entries, key):
                """Render a two-column top-N table for one panel section.

                Uses a fixed table layout so long values (paths, IPv6
                addresses) truncate with an ellipsis instead of forcing a
                horizontal scroll; the full value is in the cell's tooltip.

                Parameters:
                    entries: Dicts carrying the dimension value and a count.
                    key: Dict key of the dimension value ('path' or 'ip').

                Returns:
                    The table's HTML string, or a muted note when empty.
                """
                if not entries:
                    return '<p class="text-secondary mb-0">no requests in window</p>'
                body_rows = "".join(
                    f'<tr><td class="text-truncate" data-bs-toggle="tooltip" title="{esc(entry[key])}">{esc(entry[key])}</td>'
                    f'<td class="text-end" style="width: 4.5rem">{esc(num(entry["count"]))}</td></tr>'
                    for entry in entries
                )
                return (
                    '<table class="table table-sm mb-0" style="table-layout: fixed; width: 100%">'
                    f"<tbody>{body_rows}</tbody></table>"
                )

            def panel_container(panels):
                """Wrap per-window panels in a range-switched container.

                Parameters:
                    panels: Dict of window seconds -> panel body HTML.

                Returns:
                    The container's HTML string; the panel matching the
                    default range (1h) starts visible.
                """
                parts = []
                for seconds, body in sorted(panels.items()):
                    display = "" if seconds == 3600 else "display: none"
                    parts.append(f'<div data-range-panel="{seconds}" style="{display}">{body}</div>')
                return f'<div data-range-panels="cloudflare">{"".join(parts)}</div>'

            # Cache-status palette: greens for edge-served, warm colours for
            # origin-bound, muted for uncacheable.
            cache_colors = {
                "hit": "green",
                "revalidated": "teal",
                "stale": "lime",
                "miss": "yellow",
                "expired": "orange",
                "updating": "cyan",
                "bypass": "purple",
                "dynamic": "azure",
                "none": "secondary",
            }
            status_class_colors = {2: "green", 3: "azure", 4: "yellow", 5: "red"}
            security_colors = {
                "block": "red",
                "challenge": "orange",
                "jschallenge": "orange",
                "managed_challenge": "orange",
                "link_maze_injected": "purple",
                "link_maze_visited": "purple",
                "log": "azure",
                "skip": "secondary",
                "allow": "green",
            }
            labyrinth_info = {
                "link_maze_injected": (
                    "Cloudflare's AI Labyrinth: suspected AI crawlers are served an endless "
                    "maze of AI-generated decoy pages instead of real content, wasting their "
                    "resources and confirming they're bots. These requests never reach our "
                    "server, but the decoy pages are HTML so they inflate the Pageviews count."
                ),
                "link_maze_visited": (
                    "A bot followed a link inside Cloudflare's AI Labyrinth decoy maze — "
                    "strong confirmation it's an automated crawler, not a person."
                ),
            }
            au_pop_names = {
                "SYD": "SYD — Sydney (NSW)",
                "MEL": "MEL — Melbourne (VIC)",
                "BNE": "BNE — Brisbane (QLD)",
                "PER": "PER — Perth (WA)",
                "ADL": "ADL — Adelaide (SA)",
                "CBR": "CBR — Canberra (ACT)",
                "HBA": "HBA — Hobart (TAS)",
            }
            au_pop_info = (
                "Which Cloudflare data centre served Australian visitors. Anycast routing "
                "sends users to the nearest PoP, so this approximates traffic by state "
                "(the HTTP API has no state-level geography). Offshore PoPs like SIN or HKG "
                "appear when a local data centre is busy or under maintenance, so treat "
                "shares as indicative."
            )

            # Build the per-window panel bodies for each switchable section.
            cache_panels = {}
            security_panels = {}
            paths_panels = {}
            ips_panels = {}
            geo_panels = {}
            status_panels = {}
            for seconds, window in sorted(zone.get("windows", {}).items()):
                cache_panels[seconds] = stacked_breakdown(
                    [(entry["status"] or "unknown", entry["count"]) for entry in window.get("cache", [])],
                    lambda status: cache_colors.get(status, "dark"),
                )
                security_panels[seconds] = stacked_breakdown(
                    [(entry["action"], entry["count"]) for entry in window.get("security", [])],
                    lambda action: security_colors.get(action, "dark"),
                    info=labyrinth_info,
                )

                # Status codes: full detail in the bar, legend capped at the
                # top six codes plus an aggregated remainder.
                status_entries = [(str(entry["code"]), entry["count"]) for entry in window.get("status", [])]
                if len(status_entries) > 7:
                    other = sum(count for _, count in status_entries[6:])
                    status_entries = status_entries[:6] + [("other", other)]
                status_panels[seconds] = stacked_breakdown(
                    status_entries,
                    lambda code: status_class_colors.get(int(code) // 100, "secondary") if code.isdigit() else "secondary",
                )

                paths_panels[seconds] = count_table(window.get("top_paths", []), "path")
                ips_panels[seconds] = count_table(window.get("top_ips", []), "ip")
                au_colos = [
                    {"colo": au_pop_names.get(entry["colo"], f'{entry["colo"]} — offshore PoP'), "count": entry["count"]}
                    for entry in window.get("au_colos", [])
                ]
                geo_panels[seconds] = (
                    count_table(window.get("top_countries", []), "country")
                    + '<div class="subheader mt-3 mb-2">AU traffic by PoP '
                    + f'<span class="text-secondary" style="cursor: help; text-transform: none" '
                    + f'data-bs-toggle="tooltip" title="{esc(au_pop_info)}">ⓘ</span></div>'
                    + count_table(au_colos, "colo")
                )

            # Row 1: timeseries, grouped by concern and height-balanced.
            traffic_col = section("Traffic") + resource_rows(
                [
                    ("Requests", window_sum("requests"), coarse.get("requests", []), "", fine.get("requests")),
                    ("Visits", window_sum("visits"), coarse.get("visits", []), "", fine.get("visits")),
                    ("Pageviews", window_sum("pageviews"), coarse.get("pageviews", []), "", fine.get("pageviews")),
                    ("Data served", window_sum("bandwidth"), coarse.get("bandwidth", []), "bytesMB", fine.get("bandwidth")),
                ],
                group="cloudflare",
                agg="sum",
            )
            origin_col = (
                section("Origin & errors")
                + resource_rows(
                    [
                        ("Edge 5xx", window_sum("errors"), coarse.get("errors", []), "", fine.get("errors")),
                        (
                            "Origin failures (52x)",
                            window_sum("origin_failures"),
                            coarse.get("origin_failures", []),
                            "",
                            fine.get("origin_failures"),
                        ),
                    ],
                    group="cloudflare",
                    agg="sum",
                )
                + resource_rows(
                    [("Origin response", window_avg("origin_ms"), coarse.get("origin_ms", []), " ms", fine.get("origin_ms"))],
                    group="cloudflare",
                    agg="avg",
                )
            )
            caching_col = (
                section("Caching")
                + resource_rows(
                    [("Cache hit", window_avg("cache_hit"), coarse.get("cache_hit", []), "%", fine.get("cache_hit"))],
                    group="cloudflare",
                    agg="avg",
                )
                + resource_rows(
                    [
                        (
                            "Cached data",
                            window_sum("cached_bandwidth"),
                            coarse.get("cached_bandwidth", []),
                            "bytesMB",
                            fine.get("cached_bandwidth"),
                        )
                    ],
                    group="cloudflare",
                    agg="sum",
                )
                + panel_container(cache_panels)
            )
            security_col = (
                section("Security")
                + resource_rows(
                    [("Mitigated requests", window_sum("mitigated"), coarse.get("mitigated", []), "", fine.get("mitigated"))],
                    group="cloudflare",
                    agg="sum",
                )
                + '<div class="mt-3"></div>'
                + panel_container(security_panels)
            )

            rows.append(
                '<div class="row g-4">'
                f'<div class="col-md-6 col-xl-3">{traffic_col}</div>'
                f'<div class="col-md-6 col-xl-3">{origin_col}</div>'
                f'<div class="col-md-6 col-xl-3">{caching_col}</div>'
                f'<div class="col-md-6 col-xl-3">{security_col}</div>'
                "</div>"
            )

            # Row 2: who/what tables and the status-code mix.
            rows.append(
                '<div class="row g-4 mt-1">'
                f'<div class="col-md-6 col-xl-3">{section("Top paths")}{panel_container(paths_panels)}</div>'
                f'<div class="col-md-6 col-xl-3">{section("Top client IPs")}{panel_container(ips_panels)}</div>'
                f'<div class="col-md-6 col-xl-3">{section("Geography")}{panel_container(geo_panels)}</div>'
                f'<div class="col-md-6 col-xl-3">{section("Status codes")}{panel_container(status_panels)}</div>'
                "</div>"
            )
        return "".join(rows)

    footer_links = []
    for zone in cloudflare.get("zones", []):
        if zone.get("dashboard_url"):
            footer_links.append(
                f'<a href="{esc(zone["dashboard_url"])}" target="_blank" rel="noopener" '
                f'class="btn btn-sm btn-outline-secondary">Open Cloudflare analytics ({esc(zone["name"])}) →</a>'
            )
        if zone.get("dashboards_url"):
            footer_links.append(
                f'<a href="{esc(zone["dashboards_url"])}" target="_blank" rel="noopener" '
                f'class="btn btn-sm btn-outline-secondary">Open Cloudflare dashboards ({esc(zone["name"])}) →</a>'
            )
    cloudflare_footer = " ".join(footer_links)

    cards.append(
        card(
            "Cloudflare — traffic",
            stat_or_problem(cloudflare, cloudflare_body),
            columns="col-12",
            actions=range_control("cloudflare", options=CLOUDFLARE_RANGES, active=3600),
            footer=cloudflare_footer,
        )
    )

    # --- DigitalOcean: app server health ----------------------------------
    digitalocean = snapshot["digitalocean"]

    def digitalocean_body():
        rows = []
        for droplet in digitalocean.get("droplets", []):
            dot = "status-green" if droplet["status"] == "active" else "status-red"
            rows.append(
                f'<div class="subheader mb-2"><span class="status-dot {dot} me-1"></span>'
                f'{esc(droplet["name"])} ({esc(droplet["status"])})</div>'
            )
            rows.append(
                resource_rows(
                    [
                        ("CPU", droplet.get("cpu_pct"), droplet.get("cpu_series", []), "%"),
                        ("Memory", droplet.get("memory_pct"), droplet.get("memory_series", []), "%"),
                        ("Disk", droplet.get("disk_pct"), droplet.get("disk_series", []), "%"),
                    ],
                    group="digitalocean",
                )
            )
            rows.append(
                f'<a href="{esc(droplet["insights_url"])}" target="_blank" rel="noopener" '
                f'class="btn btn-sm btn-outline-secondary mt-3">Open DigitalOcean Insights →</a>'
            )
        return "".join(rows)

    cards.append(
        card(
            "DigitalOcean — app server",
            stat_or_problem(digitalocean, digitalocean_body),
            actions=range_control("digitalocean"),
        )
    )

    # --- AWS: database host ------------------------------------------------
    aws = snapshot["aws"]

    def aws_body():
        rows = []
        for instance in aws.get("instances", []):
            dot = "status-green" if instance["state"] == "running" else "status-red"
            failures = instance["status_check_failures"]
            badge = (
                '<span class="badge bg-green-lt">status checks OK</span>'
                if failures == 0
                else f'<span class="badge bg-red-lt">{failures} status-check failures</span>'
            )
            rows.append(
                f'<div class="subheader mb-2"><span class="status-dot {dot} me-1"></span>'
                f'{esc(instance["name"])} ({esc(instance["state"])}) {badge}</div>'
            )
            rows.append(
                resource_rows(
                    [
                        ("CPU", instance.get("cpu_latest"), instance.get("cpu_series", []), "%"),
                        ("Memory", instance.get("memory_latest"), instance.get("memory_series", []), "%"),
                        ("Disk", instance.get("disk_latest"), instance.get("disk_series", []), "%"),
                    ],
                    group="aws",
                )
            )
            rows.append(
                f'<a href="{esc(instance["console_url"])}" target="_blank" rel="noopener" '
                f'class="btn btn-sm btn-outline-secondary mt-3">Open AWS Console →</a>'
            )
        return "".join(rows)

    cards.append(
        card(
            "AWS — database host",
            stat_or_problem(aws, aws_body),
            actions=range_control("aws"),
        )
    )

    # --- Database internals -------------------------------------------------
    database = snapshot["database"]
    postgres = database.get("postgres", {})
    redis = database.get("redis", {})

    def count_badge(count, ok_color="bg-green-lt", bad_color="bg-red-lt"):
        """Render a count as a green badge when zero, highlighted otherwise.

        Parameters:
            count: The count to display (None renders as an em-dash).
            ok_color: Badge class used when the count is zero.
            bad_color: Badge class used when the count is non-zero.

        Returns:
            The badge's HTML string.
        """
        color = ok_color if not count else bad_color
        return f'<span class="badge {color}">{esc(num(count))}</span>'

    def ratio_cell(used, maximum, used_label=None, max_label=None):
        """Render a 'used / max' value with a utilisation progress bar.

        Parameters:
            used: Numeric amount used (drives the bar).
            maximum: Numeric capacity; None or 0 renders as 'no limit'.
            used_label: Display text for the used amount (defaults to used).
            max_label: Display text for the capacity (defaults to maximum).

        Returns:
            The cell's HTML string.
        """
        used_text = esc(used_label if used_label is not None else num(used))
        if not maximum:
            return f"<strong>{used_text}</strong> <span class='text-secondary'>/ no limit</span>"
        pct = round(100.0 * used / maximum, 1)
        color = "green" if pct < 70 else ("yellow" if pct < 90 else "red")
        max_text = esc(max_label if max_label is not None else num(maximum))
        return (
            f"<strong>{used_text}</strong> <span class='text-secondary'>/ {max_text}</span>"
            + progress_bar(pct, color=color)
        )

    def pg_internals_body():
        longest_query = fmt_duration(postgres.get("longest_query_seconds"))
        query_text = postgres.get("longest_query_text")
        if query_text:
            longest_query += f'<div class="text-secondary text-truncate" style="max-width: 100%">{esc(query_text)}</div>'
        return datagrid(
            [
                ("Connections", ratio_cell(postgres.get("connections", 0), postgres.get("max_connections"))),
                ("Idle in transaction", count_badge(postgres.get("idle_in_transaction"), bad_color="bg-yellow-lt")),
                ("Blocked on locks", count_badge(postgres.get("blocked_on_locks"))),
                ("Longest query", longest_query),
                ("Oldest transaction", esc(fmt_duration(postgres.get("oldest_transaction_seconds")))),
                (
                    "Cache hit",
                    f"<strong>{esc(postgres.get('cache_hit_pct'))}%</strong>"
                    + progress_bar(postgres.get("cache_hit_pct")),
                ),
                ("Size", f"<strong>{esc(postgres.get('size'))}</strong>"),
            ]
        )

    def redis_internals_body():
        healthy = not redis.get("rejected_connections") and not redis.get("evicted_keys")
        health_html = (
            '<span class="badge bg-green-lt">no rejected connections or evictions</span>'
            if healthy
            else (
                f'{count_badge(redis.get("rejected_connections"))} rejected connections · '
                f'{count_badge(redis.get("evicted_keys"))} evicted keys'
            )
        )

        return datagrid(
            [
                ("Clients", ratio_cell(redis.get("clients", 0), redis.get("max_clients"))),
                (
                    "Memory",
                    ratio_cell(
                        redis.get("memory_used_bytes", 0),
                        redis.get("max_memory_bytes"),
                        used_label=redis.get("memory_used"),
                        max_label=redis.get("max_memory"),
                    ),
                ),
                ("Lifetime health", health_html),
            ]
        )

    rq = database.get("rq", {})

    def rq_body():
        queues = rq.get("queues", [])
        if not queues:
            return '<p class="text-secondary mb-0">No RQ queues registered</p>'

        states = ("queued", "deferred", "scheduled", "started", "finished", "failed", "cancelled")

        def state_cell(queue, state):
            """Render one job-state count, highlighting the states that matter.

            Parameters:
                queue: The queue's stats dict.
                state: Job state name, e.g. 'failed'.

            Returns:
                The cell's HTML string: red badge for non-zero failed, azure
                for jobs currently queued/started, plain number otherwise.
            """
            count = queue.get(state, 0)
            if state == "failed":
                return count_badge(count)
            if state in ("queued", "started") and count:
                return f'<span class="badge bg-azure-lt">{esc(num(count))}</span>'
            return f"<strong>{esc(num(count))}</strong>"

        parts = []
        for queue in queues:
            # Only label queues when there's more than one to tell apart.
            if len(queues) > 1:
                parts.append(f'<div class="subheader mb-2">{esc(queue["name"])}</div>')
            parts.append(datagrid([(state.capitalize(), state_cell(queue, state)) for state in states]))

        workers = rq.get("workers", 0)
        worker_badge = (
            f'<span class="badge bg-green-lt">{workers} worker{"s" if workers != 1 else ""} registered</span>'
            if workers
            else '<span class="badge bg-red-lt">no workers registered</span>'
        )
        parts.append(f'<div class="mt-3">{worker_badge}</div>')

        rq_dashboard_url = os.environ.get("RQ_DASHBOARD_URL", "https://rq.democracysausage.org/")
        parts.append(
            f'<a href="{esc(rq_dashboard_url)}" target="_blank" rel="noopener" '
            f'class="btn btn-sm btn-outline-secondary mt-3">Open RQ dashboard →</a>'
        )
        return "".join(parts)

    cards.append(card("PostgreSQL", stat_or_problem(postgres, pg_internals_body)))
    cards.append(card("Redis", stat_or_problem(redis, redis_internals_body)))
    cards.append(card("RQ — background jobs", stat_or_problem(rq, rq_body)))

    # --- Publishing ---------------------------------------------------------
    publishing = snapshot["publishing"]

    def publishing_body():
        unfinished = publishing["unfinished"]
        if not unfinished:
            parts = [f'<span class="badge bg-green-lt">all {publishing["total"]} elections up to date</span>']
        else:
            parts = []
            for election in unfinished:
                waiting = election["waiting_seconds"]
                stuck = waiting is None or waiting >= PUBLISH_STUCK_SECONDS
                label = "never published" if waiting is None else f"unfinished for {fmt_duration(waiting)}"
                parts.append(
                    f'<div class="mb-2"><strong>{esc(election["name"])}</strong> '
                    f'<span class="badge {"bg-red-lt" if stuck else "bg-yellow-lt"}">'
                    f"{esc(label)}</span>"
                    f'<div class="text-danger">{esc(election["error"])}</div></div>'
                )
        last_published = publishing["last_published_at"]
        if last_published:
            local_time = last_published.astimezone(display_timezone()).strftime("%-d %b %H:%M:%S %Z")
            parts.append(f'<div class="text-secondary mt-3">Last publish: {esc(local_time)}</div>')
        return "".join(parts)

    cards.append(card("Publishing", stat_or_problem(publishing, publishing_body)))

    # --- Mailgun ------------------------------------------------------------
    mailgun = snapshot["mailgun"]

    def mailgun_body():
        series = mailgun.get("series", {})

        def total(name):
            """Sum a metric's full series for the initial (pre-JS) stat.

            Parameters:
                name: Series key, e.g. 'sent'.

            Returns:
                The series total, or None when the series is empty.
            """
            points = series.get(name, [])
            return sum(count for _, count in points) if points else None

        rows = resource_rows(
            [
                ("Sent", total("sent"), series.get("sent", []), ""),
                ("Delivered", total("delivered"), series.get("delivered", []), ""),
                ("Failed", total("failed"), series.get("failed", []), ""),
                ("Opened", total("opened"), series.get("opened", []), ""),
            ],
            group="mailgun",
            agg="sum",
        )

        # Failures table: every retained failure is rendered with its epoch;
        # the page script filters rows to the selected range and shows the
        # first 10 unless expanded.
        failures = mailgun.get("failures")
        if mailgun.get("failures_error"):
            failures_html = f'<p class="text-danger mb-0">Failures lookup failed: {esc(mailgun["failures_error"])}</p>'
        elif not failures:
            failures_html = '<p class="text-secondary mb-0">No failures in the retained logs 🎉</p>'
        else:
            failure_rows = []
            for failure in failures:
                epoch = failure.get("epoch") or 0
                _, labels = series_points([[epoch, 0]])
                severity_color = "bg-red-lt" if failure.get("severity") == "permanent" else "bg-yellow-lt"
                failure_rows.append(
                    f'<tr data-epoch="{epoch}"><td class="text-nowrap">{esc(labels[0])}</td>'
                    f"<td>{esc(failure['recipient'])}<br>"
                    f'<span class="badge {severity_color}">{esc(failure["severity"])}</span> '
                    f'<span class="text-secondary">{esc(failure["reason"])}</span></td></tr>'
                )
            failures_html = (
                '<div class="table-responsive"><table class="table table-sm mb-0">'
                '<thead><tr><th>When</th><th>Recipient / reason</th></tr></thead>'
                f'<tbody data-failure-rows="mailgun">{"".join(failure_rows)}</tbody></table></div>'
                '<button type="button" class="btn btn-sm btn-outline-secondary mt-2 d-none" '
                'data-failures-toggle="mailgun"></button>'
                '<p class="text-secondary mt-2 mb-0">Failure logs are retained for ~5 days on the '
                "current Mailgun plan, so longer ranges may show fewer failures than the charts count.</p>"
            )

        return (
            f'{rows}<div class="subheader mt-3 mb-2">Recent failures</div>{failures_html}'
            '<a href="https://app.mailgun.com/mg/reporting/metrics" target="_blank" rel="noopener" '
            'class="btn btn-sm btn-outline-secondary mt-3">Open Mailgun reporting →</a>'
        )

    cards.append(
        card(
            "Mailgun — email",
            stat_or_problem(mailgun, mailgun_body),
            actions=range_control(
                "mailgun",
                options=((3600, "1h"), (21600, "6h"), (86400, "24h"), (259200, "3d"), (604800, "7d")),
                active=3600,
            ),
        )
    )

    # --- Sentry -------------------------------------------------------------
    sentry = snapshot["sentry"]

    def sentry_body():
        # One sparkline: accepted error events over time.
        series = sentry.get("events_series", [])
        rows = resource_rows(
            [("Errors", sum(count for _, count in series[-24:]), series, "")],
            group="sentry",
            agg="sum",
        )

        # One hidden panel per range window; the page script reveals the one
        # matching the active range (3600 = the render-time default shown
        # before scripts run). The range control already names the window, so
        # labels inside the panels don't repeat it.
        panels = []
        for seconds, window in sorted(sentry.get("windows", {}).items()):
            issues_count = window.get("issues")
            if issues_count is None:
                issues_badge = "—"
            else:
                issues_text = "100+" if issues_count == 100 else num(issues_count)
                issues_color = "bg-green-lt" if not issues_count else "bg-yellow-lt"
                issues_badge = f'<span class="badge {issues_color}">{esc(issues_text)}</span>'
            feedback_count = window.get("feedback")
            feedback_badge = (
                f'<span class="badge bg-azure-lt">{esc(num(feedback_count))}</span>'
                if feedback_count is not None
                else "—"
            )
            counts_html = datagrid(
                [
                    ("Unresolved issues", issues_badge),
                    ("User feedback", feedback_badge),
                ]
            )

            issues = "".join(
                f'<div class="list-group-item px-0">'
                f'<div class="text-truncate">{esc(issue["title"])}</div>'
                f'<span class="badge bg-red-lt mt-1">{esc(num(issue["count"]))} events</span></div>'
                for issue in window.get("top", [])
            )
            issues_html = (
                f'<div class="list-group list-group-flush mt-2">{issues}</div>'
                if issues
                else '<p class="text-secondary mt-2">No unresolved issues 🎉</p>'
            )
            display = "" if seconds == 3600 else "display: none"
            panels.append(
                f'<div data-range-panel="{seconds}" style="{display}">'
                f'<div class="mt-3">{counts_html}</div>'
                f'<div class="subheader mt-3">Top unresolved issues</div>{issues_html}</div>'
            )

        link = (
            f'<a href="{esc(sentry.get("issues_url", "https://sentry.io"))}" target="_blank" rel="noopener" '
            f'class="btn btn-sm btn-outline-secondary mt-3">Open Sentry issues →</a>'
        )
        return f'{rows}<div data-range-panels="sentry">{"".join(panels)}</div>{link}'

    cards.append(
        card(
            "Sentry — errors",
            stat_or_problem(sentry, sentry_body),
            actions=range_control(
                "sentry",
                options=((3600, "1h"), (21600, "6h"), (86400, "24h"), (259200, "3d"), (604800, "7d")),
                active=3600,
            ),
        )
    )

    # --- Provider status row ------------------------------------------------
    indicator_colors = {"none": "green", "ok": "green", "minor": "yellow", "major": "orange", "critical": "red"}
    chips = " ".join(
        f'<span class="badge bg-{indicator_colors.get(indicator, "secondary")}-lt">'
        f"{esc(name)}: {esc(indicator)}</span>"
        for name, indicator in snapshot["status_feeds"].items()
    )
    cards.append(
        card(
            "Provider status",
            f'<div class="d-flex flex-wrap gap-2">{chips}</div>'
            '<p class="text-secondary mt-2 mb-0">Raw Statuspage indicators — expect background noise; '
            "our own metrics above are the signal.</p>",
            columns="col-12",
        )
    )

    generated = esc(snapshot["fetched_at"])
    generated_epoch = snapshot.get("fetched_at_epoch", 0)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Democracy Sausage — election ops dashboard</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@tabler/core@1/dist/css/tabler.min.css">
<style>
  /* Breathing room between failure-log rows */
  [data-failure-rows] td {{ padding-top: 0.55rem; padding-bottom: 0.55rem; }}
  /* Sticky header: keep the title, freshness badge and global range control
     available while scrolling the (long) page. */
  .page-header.sticky-top {{
    background: var(--tblr-body-bg, #f5f7fb);
    z-index: 1030;
    margin-bottom: 0;
    padding: 0.65rem 0;
    border-bottom: 1px solid var(--tblr-border-color, #e6e7e9);
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
  }}
</style>
</head>
<body>
<div class="page">
  <div class="page-wrapper">
    <div class="page-header sticky-top">
      <div class="container-xl">
        <div class="row g-3 align-items-center">
          <div class="col">
            <div class="page-pretitle">Democracy Sausage</div>
            <h2 class="page-title">🌭 Election ops dashboard</h2>
          </div>
          <div class="col-auto">
            <span class="badge bg-secondary-lt" id="freshness" data-generated-epoch="{generated_epoch}"
              style="cursor: help" data-bs-toggle="tooltip"
              title="Generated {generated}. Re-run generate_dashboard.py and refresh this page for fresh data.">
              Data: …
            </span>
          </div>
          <div class="col-auto d-flex align-items-center">
            <span class="text-secondary me-2" style="cursor: help" data-bs-toggle="tooltip"
              title="Sets every card to the closest range it supports (e.g. the host cards cap at 24h).">Time range ⓘ</span>
            <div class="btn-group btn-group-sm" role="group" aria-label="Global time range" data-global-range>
              <button type="button" class="btn btn-outline-secondary" data-range="300">5m</button>
              <button type="button" class="btn btn-outline-secondary" data-range="900">15m</button>
              <button type="button" class="btn btn-outline-secondary" data-range="1800">30m</button>
              <button type="button" class="btn btn-outline-secondary" data-range="3600">1h</button>
              <button type="button" class="btn btn-outline-secondary" data-range="21600">6h</button>
              <button type="button" class="btn btn-outline-secondary" data-range="86400">24h</button>
              <button type="button" class="btn btn-outline-secondary" data-range="259200">3d</button>
              <button type="button" class="btn btn-outline-secondary" data-range="604800">7d</button>
            </div>
          </div>
        </div>
      </div>
    </div>
    <div class="page-body">
      <div class="container-xl">
        <div class="row row-deck row-cards">
{''.join(cards)}
        </div>
      </div>
    </div>
  </div>
</div>
<script src="https://cdn.jsdelivr.net/npm/apexcharts@4/dist/apexcharts.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5/dist/js/bootstrap.bundle.min.js"></script>
<script>
// Rich tooltips for truncated values and breakdown-bar segments.
if (window.bootstrap && bootstrap.Tooltip) {{
  document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (el) {{
    new bootstrap.Tooltip(el);
  }});
}}

// Freshness badge: shows the snapshot's age and goes yellow/red as it goes
// stale, so an out-of-date dashboard can't masquerade as live.
function updateFreshness() {{
  var el = document.getElementById('freshness');
  if (!el || !el.dataset.generatedEpoch) return;
  var minutes = Math.floor((Date.now() / 1000 - parseInt(el.dataset.generatedEpoch, 10)) / 60);
  var text = minutes < 1 ? 'just now' : minutes < 60 ? minutes + ' min old'
    : Math.floor(minutes / 60) + ' h ' + (minutes % 60) + ' min old';
  el.textContent = 'Data: ' + text;
  el.className = 'badge ' + (minutes < 15 ? 'bg-green-lt' : minutes < 60 ? 'bg-yellow-lt' : 'bg-red-lt');
}}
updateFreshness();
setInterval(updateFreshness, 30000);
</script>
<script>
// Turn every .spark placeholder into an ApexCharts area sparkline with
// hover tooltips (timestamp + value), matching Tabler's own chart styling.
//
// Rendering is deferred until after the window load event and spread one
// chart per timer tick. Rendering all ~21 SVG charts synchronously during
// parsing held the load event hostage for seconds (minutes in a throttled
// background tab), so the tab spinner never stopped. Deferring lets the
// page finish loading immediately while charts pop in progressively; the
// queue also pauses while the tab is hidden so background throttling can't
// stall it mid-render, and resumes at full speed on tab focus.
var sparkCharts = [];
var sparkQueue = Array.prototype.slice.call(document.querySelectorAll('.spark'));

function makeSparkChart(el) {{
  var spec = JSON.parse(el.dataset.spark);
  // Honour any range already selected for this group (the controls
  // initialise before the charts exist), so late-rendered charts match.
  var selected = spec.group ? currentRange[spec.group] : null;
  var initial;
  if (selected && spec.epochs) {{
    initial = windowData(spec, selected);
  }} else {{
    initial = {{
      values: spec.values,
      labels: spec.labels || spec.values.map(function (_, i) {{ return String(i); }})
    }};
  }}
  var display = decimate(initial.values, initial.labels, spec.agg);
  var chart = new ApexCharts(el, {{
    chart: {{ type: 'area', height: spec.height, sparkline: {{ enabled: true }}, animations: {{ enabled: false }} }},
    series: [{{ name: '', data: display.values }}],
    labels: display.labels,
    yaxis: {{ min: 0 }},
    stroke: {{ width: 2, curve: 'straight' }},
    colors: ['#2f6f4f'],
    fill: {{ opacity: 0.16, type: 'solid' }},
    tooltip: {{
      x: {{ show: Boolean(spec.labels) }},
      y: {{ formatter: function (v) {{
        if (spec.unit === 'bytesMB') return humanBytes(v);
        return v.toLocaleString() + (spec.unit || '');
      }} }},
      marker: {{ show: false }}
    }}
  }});
  chart.render();
  // Range-grouped charts pair with the <strong> stat in the row above them,
  // so range changes can recompute it as the window average.
  var valueEl = null;
  if (spec.group && el.previousElementSibling) {{
    valueEl = el.previousElementSibling.querySelector('strong');
  }}
  if (valueEl && selected && spec.epochs) {{
    valueEl.textContent = formatStat(initial.values, spec.agg, spec.unit);
  }}
  sparkCharts.push({{ chart: chart, spec: spec, valueEl: valueEl }});
}}

// Yield the main thread between charts so user input and rendering stay
// responsive: scheduler.yield() where supported, setTimeout(0) otherwise.
function yieldToBrowser() {{
  if ('scheduler' in window && 'yield' in window.scheduler) return scheduler.yield();
  return new Promise(function (resolve) {{ setTimeout(resolve, 0); }});
}}

async function drainSparkQueue() {{
  // Render in 50ms budgets: several small charts share one task, yielding
  // only when the budget is spent. This keeps input responsive while
  // avoiding a (possibly clamped) yield after every single chart.
  var deadline = performance.now() + 50;
  while (sparkQueue.length) {{
    if (document.hidden) return; // paused; visibilitychange resumes the drain
    makeSparkChart(sparkQueue.shift());
    if (performance.now() >= deadline) {{
      await yieldToBrowser();
      deadline = performance.now() + 50;
    }}
  }}
}}
document.addEventListener('visibilitychange', drainSparkQueue);
// Start as soon as the DOM is parsed (this script runs after the chart
// library's synchronous script tag). The yielded tasks don't hold up the
// load event, so the tab spinner still stops as soon as assets arrive.
setTimeout(drainSparkQueue, 0);

// Time-range controls: re-slice every chart in the control's group to the
// last N seconds of its own data (the newest point anchors the window),
// update the paired stat (window average or total, per the chart's agg),
// and filter any matching failure table to the same window.
var failuresExpanded = {{}};
var currentRange = {{}};

// Mirrors Python's fmt_mb: values are megabytes, displayed auto-scaled.
function humanBytes(megabytes) {{
  var value = megabytes * 1024 * 1024;
  var units = ['B', 'KB', 'MB', 'GB', 'TB'];
  var index = 0;
  while (value >= 1024 && index < units.length - 1) {{ value /= 1024; index++; }}
  return (value >= 100 ? Math.round(value).toLocaleString() : value.toFixed(1)) + ' ' + units[index];
}}

function formatStat(values, agg, unit) {{
  if (!values.length) return '—';
  var total = values.reduce(function (sum, value) {{ return sum + value; }}, 0);
  var result = (agg === 'sum') ? total : total / values.length;
  if (unit === 'bytesMB') return humanBytes(result);
  if (agg === 'sum') return result.toLocaleString() + (unit || '');
  return result.toFixed(2) + (unit || '');
}}

function updateFailureRows(group, seconds, newest) {{
  var tbody = document.querySelector('[data-failure-rows="' + group + '"]');
  if (!tbody) return;
  var toggle = document.querySelector('[data-failures-toggle="' + group + '"]');
  var expanded = failuresExpanded[group] || false;
  var inWindow = [];
  tbody.querySelectorAll('tr').forEach(function (row) {{
    var epoch = parseInt(row.dataset.epoch, 10) || 0;
    if (epoch >= newest - seconds) inWindow.push(row); else row.style.display = 'none';
  }});
  inWindow.forEach(function (row, index) {{
    row.style.display = (expanded || index < 10) ? '' : 'none';
  }});
  if (toggle) {{
    if (inWindow.length > 10) {{
      toggle.classList.remove('d-none');
      toggle.textContent = expanded ? 'Show first 10 only' : 'Show all ' + inWindow.length + ' failures';
    }} else {{
      toggle.classList.add('d-none');
    }}
  }}
}}

// Slice a chart spec to the trailing window of `seconds`, anchored to the
// newest data point. Dual-resolution charts switch to their finer dataset
// for short ranges. Returns {{values, labels, newest}}.
function windowData(spec, seconds) {{
  var src = (spec.fine && seconds <= spec.fine.threshold) ? spec.fine : spec;
  var newest = src.epochs[src.epochs.length - 1];
  var values = [], labels = [];
  src.epochs.forEach(function (epoch, index) {{
    if (epoch >= newest - seconds) {{
      values.push(src.values[index]);
      labels.push(src.labels ? src.labels[index] : String(index));
    }}
  }});
  return {{ values: values, labels: labels, newest: newest }};
}}

// Cap what ApexCharts has to draw: a sparkline can't usefully show more
// than a few hundred points, but redrawing 1,400+ SVG points costs ~700ms
// per chart. Buckets beyond the cap are merged (summed for 'sum' series,
// averaged otherwise), keeping the shape while slashing redraw cost. Stats
// are always computed from the raw values before decimation, so totals and
// averages stay exact.
function decimate(values, labels, agg) {{
  var MAX_POINTS = 360;
  if (values.length <= MAX_POINTS) return {{ values: values, labels: labels }};
  var bucket = Math.ceil(values.length / MAX_POINTS);
  var outValues = [], outLabels = [];
  for (var i = 0; i < values.length; i += bucket) {{
    var sum = 0, count = 0;
    for (var j = i; j < Math.min(i + bucket, values.length); j++) {{ sum += values[j]; count++; }}
    outValues.push(agg === 'sum' ? sum : sum / count);
    outLabels.push(labels[i]);
  }}
  return {{ values: outValues, labels: outLabels }};
}}

// Monotonic token per group: a newer range selection aborts any still-running
// chart redraw loop from an older one, so the latest click always wins.
var rangeToken = {{}};

function applySparkRange(group, seconds) {{
  currentRange[group] = seconds;
  var token = (rangeToken[group] || 0) + 1;
  rangeToken[group] = token;

  // Phase 1 (synchronous, cheap): recompute the paired stats from raw
  // values and collect the chart updates, so numbers change instantly.
  var newest = 0;
  var updates = [];
  sparkCharts.forEach(function (entry) {{
    var spec = entry.spec;
    if (spec.group !== group || !spec.epochs) return;
    var data = windowData(spec, seconds);
    newest = Math.max(newest, data.newest);
    if (entry.valueEl) entry.valueEl.textContent = formatStat(data.values, spec.agg, spec.unit);
    updates.push({{ entry: entry, data: data }});
  }});
  updateFailureRows(group, seconds, newest || Math.floor(Date.now() / 1000));
  // Reveal the pre-rendered panel matching the selected range, if the card
  // has per-window panels (e.g. Sentry's issue/feedback counts and lists).
  document.querySelectorAll('[data-range-panels="' + group + '"]').forEach(function (container) {{
    container.querySelectorAll('[data-range-panel]').forEach(function (panel) {{
      panel.style.display = panel.dataset.rangePanel === String(seconds) ? '' : 'none';
    }});
  }});

  // Phase 2 (asynchronous): redraw the charts one per task, yielding the
  // main thread between each so the page never freezes mid-switch. A newer
  // selection for this group bumps the token and this loop bails out.
  (async function () {{
    for (var i = 0; i < updates.length; i++) {{
      // Yield before each redraw (including the first) so none of this
      // work runs inside the click handler's task.
      await yieldToBrowser();
      if (rangeToken[group] !== token) return;
      var display = decimate(updates[i].data.values, updates[i].data.labels, updates[i].entry.spec.agg);
      updates[i].entry.chart.updateOptions(
        {{ series: [{{ name: '', data: display.values }}], labels: display.labels }}, true, false
      );
    }}
  }})();
}}
document.querySelectorAll('[data-failures-toggle]').forEach(function (toggle) {{
  var group = toggle.dataset.failuresToggle;
  toggle.addEventListener('click', function () {{
    failuresExpanded[group] = !failuresExpanded[group];
    applySparkRange(group, currentRange[group]);
  }});
}});
document.querySelectorAll('[data-range-controls]').forEach(function (control) {{
  var group = control.dataset.rangeControls;
  control.querySelectorAll('button[data-range]').forEach(function (button) {{
    button.addEventListener('click', function (event) {{
      control.querySelectorAll('button').forEach(function (other) {{ other.classList.remove('active'); }});
      button.classList.add('active');
      // A direct per-card choice breaks away from any global selection.
      if (event.isTrusted) {{
        document.querySelectorAll('[data-global-range] button').forEach(function (b) {{ b.classList.remove('active'); }});
      }}
      applySparkRange(group, parseInt(button.dataset.range, 10));
    }});
  }});
  var initial = control.querySelector('button.active');
  if (initial) applySparkRange(group, parseInt(initial.dataset.range, 10));
}});

// The global control broadcasts to every card, choosing each card's closest
// available range (e.g. a 5m global pick maps to 1h on hourly-data cards).
document.querySelectorAll('[data-global-range] button').forEach(function (globalButton) {{
  globalButton.addEventListener('click', function () {{
    var target = parseInt(globalButton.dataset.range, 10);
    document.querySelectorAll('[data-range-controls]').forEach(function (control) {{
      var buttons = Array.prototype.slice.call(control.querySelectorAll('button[data-range]'));
      var best = buttons.reduce(function (a, b) {{
        return Math.abs(parseInt(b.dataset.range, 10) - target) < Math.abs(parseInt(a.dataset.range, 10) - target) ? b : a;
      }});
      best.click();
    }});
    document.querySelectorAll('[data-global-range] button').forEach(function (b) {{ b.classList.remove('active'); }});
    globalButton.classList.add('active');
  }});
}});
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_snapshot():
    """Fetch every service and assemble the snapshot dict.

    Returns:
        A dict keyed by service name plus a 'fetched_at' UTC timestamp,
        ready to be saved as JSON and passed to render_html().
    """
    return {
        "fetched_at": datetime.now(display_timezone()).strftime("%Y-%m-%d %H:%M:%S %Z"),
        "fetched_at_epoch": int(time.time()),
        "cloudflare": fetch_cloudflare(),
        "digitalocean": fetch_digitalocean(),
        "aws": fetch_aws(),
        "database": fetch_database(),
        "publishing": fetch_publishing(),
        "mailgun": fetch_mailgun(),
        "sentry": fetch_sentry(),
        "status_feeds": fetch_status_feeds(),
    }


def main():
    """Poll all services, save the snapshot, and write dashboard.html.

    Returns:
        None. Prints the output paths; raises nothing fatal for individual
        service failures (they render as error cards instead).
    """
    snapshot = build_snapshot()

    # Keep the raw data: most of these APIs can't backfill, so snapshots are
    # the archival record that previously lived in screenshots.
    snapshots_dir = OUTPUT_DIR / "snapshots"
    snapshots_dir.mkdir(exist_ok=True)
    snapshot_path = snapshots_dir / f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"
    snapshot_path.write_text(json.dumps(snapshot, indent=2, default=str))

    dashboard_path = OUTPUT_DIR / "dashboard.html"
    dashboard_path.write_text(render_html(snapshot))

    print(f"Snapshot: {snapshot_path}")
    print(f"Dashboard: {dashboard_path}")


if __name__ == "__main__":
    main()
