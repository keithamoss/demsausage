#!/usr/bin/env python3
"""Proof-of-viability probe for the election ops dashboard.

Runs the ten go/no-go gates from OPS_DASHBOARD_FEASIBILITY.md: one cheap,
read-only, authenticated call per service, then prints a PASS/FAIL/SKIP table
with a one-line sample of each payload. A gate is SKIPped (not failed) when its
credentials or optional libraries are absent, so the script can be run with any
subset of tokens as they become available.

Usage (from the repository root):

    cp ops_dashboard/ops-dashboard.env.template ops_dashboard/secrets/ops-dashboard.env
    # fill in the credentials, then:
    (set -a; source ops_dashboard/secrets/ops-dashboard.env; set +a; python ops_dashboard/spike_probe.py)

Or export the variables directly for a one-off run:

    export DO_API_TOKEN=...   # droplets are auto-discovered; DO_DROPLET_ID optional
    export CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ZONE_ID=...
    export MAILGUN_API_KEY=...
    export SENTRY_API_TOKEN=... SENTRY_ORG_SLUG=...
    export AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... AWS_REGION=... EC2_INSTANCE_ID=...
    export DB_HOST=... DB_PORT=5432 DB_NAME=... DB_USERNAME=... DB_PASSWORD=...
    export REDIS_HOST=... REDIS_PORT=6379 REDIS_PASSWORD=...
    python ops_dashboard/spike_probe.py

Handle tokens like log_analysis/map_replay does: export them for the run and
`unset` them afterwards. All credentials must be read-only/minimally scoped:

- DO_API_TOKEN: custom-scoped PAT with monitoring:read + droplet:read
- CLOUDFLARE_API_TOKEN: zone-scoped token with Analytics Read
- MAILGUN_API_KEY: primary account key (domain sending keys cannot read metrics);
  set MAILGUN_API_BASE=https://api.eu.mailgun.net if the account is EU-hosted
- SENTRY_API_TOKEN: internal integration token with org:read
- AWS creds: IAM user limited to cloudwatch:GetMetricData + ec2:Describe*
- Mapbox: no env var; gate 8 shells out to `mapbox usage` (run `mapbox auth login`
  first), which fails cleanly if the account lacks Statistics API enablement

Optional Python dependencies: boto3 (gate 6), psycopg2 (gate 7a). Gate 7b talks
to Redis over a raw socket, so no redis library is needed.
"""

import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import requests

# Gates that poll unauthenticated provider status pages (gate 9).
STATUS_FEEDS = {
    "DigitalOcean": "https://status.digitalocean.com/api/v2/summary.json",
    "Cloudflare": "https://www.cloudflarestatus.com/api/v2/summary.json",
    "Mapbox": "https://status.mapbox.com/api/v2/summary.json",
    "Sentry": "https://status.sentry.io/api/v2/summary.json",
    "Mailgun": "https://status.mailgun.com/api/v2/summary.json",
    "AWS (RSS)": "https://status.aws.amazon.com/rss/all.rss",
}

TIMEOUT = 30  # seconds, per HTTP request

# Running tally of HTTP 429 responses seen anywhere, for gate 10.
RATE_LIMIT_HITS = 0


@dataclass
class GateResult:
    """Outcome of a single viability gate.

    Attributes:
        gate: Gate number as shown in OPS_DASHBOARD_FEASIBILITY.md (1-10).
        name: Short human-readable gate name.
        status: One of "PASS", "FAIL" or "SKIP".
        detail: One-line payload sample (PASS), error summary (FAIL), or the
            missing prerequisite (SKIP).
    """

    gate: int
    name: str
    status: str
    detail: str


def http_get(url, **kwargs):
    """GET a URL, recording any 429 response for the rate-limit tally.

    Parameters:
        url: Fully-qualified URL to fetch.
        **kwargs: Passed through to requests.get (headers, auth, params...).

    Returns:
        The requests.Response object.
    """
    global RATE_LIMIT_HITS
    response = requests.get(url, timeout=TIMEOUT, **kwargs)
    if response.status_code == 429:
        RATE_LIMIT_HITS += 1
    return response


def http_post(url, **kwargs):
    """POST to a URL, recording any 429 response for the rate-limit tally.

    Parameters:
        url: Fully-qualified URL to post to.
        **kwargs: Passed through to requests.post (headers, auth, json...).

    Returns:
        The requests.Response object.
    """
    global RATE_LIMIT_HITS
    response = requests.post(url, timeout=TIMEOUT, **kwargs)
    if response.status_code == 429:
        RATE_LIMIT_HITS += 1
    return response


def require_env(*names):
    """Return the values of environment variables, or None if any is missing.

    Parameters:
        *names: Environment variable names to look up.

    Returns:
        A list of values in the same order, or None when at least one variable
        is unset or empty (the caller should SKIP its gate).
    """
    values = [os.environ.get(name, "").strip() for name in names]
    if any(value == "" for value in values):
        return None
    return values


def gate_1_digitalocean():
    """Gate 1: DigitalOcean droplet metrics with a monitoring:read PAT.

    Enumerates every droplet on the account (droplet:read scope), then fetches
    an hour of CPU timeseries for each and probes the memory_available metric
    to learn whether do-agent is installed (memory and load metrics only exist
    when the agent runs on the droplet). Droplet IDs are discovered at run
    time, so rebuilt/replaced droplets need no config change; set the optional
    DO_DROPLET_ID to restrict the probe to one droplet.

    Returns:
        A GateResult describing the outcome, with one summary per droplet.
    """
    env = require_env("DO_API_TOKEN")
    if env is None:
        return GateResult(1, "DigitalOcean metrics", "SKIP", "set DO_API_TOKEN")
    (token,) = env
    only_droplet_id = os.environ.get("DO_DROPLET_ID", "").strip()

    headers = {"Authorization": f"Bearer {token}"}

    # Discover droplets instead of hard-coding IDs.
    listing = http_get(
        "https://api.digitalocean.com/v2/droplets",
        headers=headers,
        params={"per_page": 200},
    )
    if listing.status_code != 200:
        return GateResult(1, "DigitalOcean metrics", "FAIL", f"droplet list HTTP {listing.status_code}: {listing.text[:120]}")
    droplets = listing.json().get("droplets", [])
    if only_droplet_id:
        droplets = [droplet for droplet in droplets if str(droplet["id"]) == only_droplet_id]
    if not droplets:
        return GateResult(1, "DigitalOcean metrics", "FAIL", "no droplets visible to this token")

    # Probe CPU (basic metric) and memory (needs do-agent) per droplet.
    end = int(time.time())
    start = end - 3600
    summaries = []
    any_points = False
    for droplet in droplets:
        params = {"host_id": str(droplet["id"]), "start": start, "end": end}

        response = http_get(
            "https://api.digitalocean.com/v2/monitoring/metrics/droplet/cpu",
            headers=headers,
            params=params,
        )
        if response.status_code != 200:
            summaries.append(f"{droplet['name']}: HTTP {response.status_code}")
            continue
        series = response.json().get("data", {}).get("result", [])
        points = sum(len(entry.get("values", [])) for entry in series)
        any_points = any_points or points > 0

        mem_response = http_get(
            "https://api.digitalocean.com/v2/monitoring/metrics/droplet/memory_available",
            headers=headers,
            params=params,
        )
        mem_series = mem_response.json().get("data", {}).get("result", []) if mem_response.status_code == 200 else []
        agent = "agent" if mem_series else "no agent"
        summaries.append(f"{droplet['name']} ({droplet['status']}): {points} CPU pts, {agent}")

    detail = "; ".join(summaries)
    if not any_points:
        return GateResult(1, "DigitalOcean metrics", "FAIL", f"no CPU datapoints on any droplet - {detail}")
    return GateResult(1, "DigitalOcean metrics", "PASS", detail)


def resolve_cloudflare_zones():
    """Work out which Cloudflare zones gates 2 and 3 should query.

    Prefers the optional CLOUDFLARE_ZONE_ID variable; otherwise discovers
    every zone visible to the token via GET /client/v4/zones (which needs the
    token to carry Zone -> Zone -> Read in addition to Analytics Read).

    Returns:
        A (zones, problem) pair: zones is a list of (zone_id, zone_name)
        tuples, and problem is None on success or a human-readable explanation
        when no zone could be resolved (in which case zones is empty).
    """
    configured = os.environ.get("CLOUDFLARE_ZONE_ID", "").strip()
    if configured:
        return [(configured, "configured zone")], None

    token = os.environ["CLOUDFLARE_API_TOKEN"].strip()
    response = http_get(
        "https://api.cloudflare.com/client/v4/zones",
        headers={"Authorization": f"Bearer {token}"},
        params={"per_page": 50},
    )
    if response.status_code != 200:
        return [], (
            f"zone list HTTP {response.status_code} - add Zone Read to the token "
            "or set CLOUDFLARE_ZONE_ID"
        )
    zones = [(zone["id"], zone["name"]) for zone in response.json().get("result", [])]
    if not zones:
        return [], "token lists no zones - add Zone Read to the token or set CLOUDFLARE_ZONE_ID"
    return zones, None


def gate_2_cloudflare_http_analytics():
    """Gate 2: Cloudflare httpRequestsAdaptiveGroups on the Free plan.

    Queries request counts grouped by cache status for the last 24 hours, for
    every zone the token can see (or just CLOUDFLARE_ZONE_ID when set). A
    non-zero total proves the Free-plan GraphQL analytics path works with the
    zone-scoped token.

    Returns:
        A GateResult describing the outcome, with one summary per zone.
    """
    env = require_env("CLOUDFLARE_API_TOKEN")
    if env is None:
        return GateResult(2, "Cloudflare HTTP analytics", "SKIP", "set CLOUDFLARE_API_TOKEN")
    (token,) = env

    zones, problem = resolve_cloudflare_zones()
    if problem:
        return GateResult(2, "Cloudflare HTTP analytics", "FAIL", problem)

    now = datetime.now(timezone.utc)
    query = """
    query ($zoneTag: String!, $since: Time!, $until: Time!) {
      viewer {
        zones(filter: { zoneTag: $zoneTag }) {
          httpRequestsAdaptiveGroups(
            limit: 10
            filter: { datetime_geq: $since, datetime_lt: $until }
          ) {
            count
            dimensions { cacheStatus }
          }
        }
      }
    }
    """

    summaries = []
    grand_total = 0
    for zone_id, zone_name in zones:
        variables = {
            "zoneTag": zone_id,
            "since": (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "until": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        response = http_post(
            "https://api.cloudflare.com/client/v4/graphql",
            headers={"Authorization": f"Bearer {token}"},
            json={"query": query, "variables": variables},
        )
        if response.status_code != 200:
            summaries.append(f"{zone_name}: HTTP {response.status_code}")
            continue
        payload = response.json()
        if payload.get("errors"):
            summaries.append(f"{zone_name}: {str(payload['errors'])[:100]}")
            continue

        result_zones = payload["data"]["viewer"]["zones"]
        groups = result_zones[0]["httpRequestsAdaptiveGroups"] if result_zones else []
        total = sum(group["count"] for group in groups)
        statuses = sorted({group["dimensions"]["cacheStatus"] for group in groups})
        grand_total += total
        summaries.append(f"{zone_name}: {total} req/24h, cacheStatus={statuses}")

    detail = "; ".join(summaries)
    if grand_total == 0:
        return GateResult(2, "Cloudflare HTTP analytics", "FAIL", f"zero requests across all zones - {detail}")
    return GateResult(2, "Cloudflare HTTP analytics", "PASS", detail)


def gate_3_cloudflare_retention():
    """Gate 3: Cloudflare dataset retention via the GraphQL settings node.

    Reads enabled/notOlderThan/maxDuration for httpRequestsAdaptiveGroups and
    firewallEventsAdaptive on each resolved zone. Passes when at least one
    zone's HTTP dataset offers a seven-day-plus lookback, which is what
    election week requires.

    Returns:
        A GateResult describing the outcome, with one summary per zone.
    """
    env = require_env("CLOUDFLARE_API_TOKEN")
    if env is None:
        return GateResult(3, "Cloudflare retention", "SKIP", "set CLOUDFLARE_API_TOKEN")
    (token,) = env

    zones, problem = resolve_cloudflare_zones()
    if problem:
        return GateResult(3, "Cloudflare retention", "FAIL", problem)

    query = """
    query ($zoneTag: String!) {
      viewer {
        zones(filter: { zoneTag: $zoneTag }) {
          settings {
            httpRequestsAdaptiveGroups { enabled notOlderThan maxDuration }
            firewallEventsAdaptive { enabled notOlderThan maxDuration }
          }
        }
      }
    }
    """

    seven_days = 7 * 24 * 3600
    summaries = []
    any_sufficient = False
    for zone_id, zone_name in zones:
        response = http_post(
            "https://api.cloudflare.com/client/v4/graphql",
            headers={"Authorization": f"Bearer {token}"},
            json={"query": query, "variables": {"zoneTag": zone_id}},
        )
        if response.status_code != 200:
            summaries.append(f"{zone_name}: HTTP {response.status_code}")
            continue
        payload = response.json()
        if payload.get("errors"):
            summaries.append(f"{zone_name}: {str(payload['errors'])[:100]}")
            continue

        result_zones = payload["data"]["viewer"]["zones"]
        if not result_zones:
            summaries.append(f"{zone_name}: not visible to this token")
            continue
        settings = result_zones[0]["settings"]

        http_settings = settings.get("httpRequestsAdaptiveGroups") or {}
        firewall_settings = settings.get("firewallEventsAdaptive") or {}
        lookback = http_settings.get("notOlderThan")  # seconds
        if http_settings.get("enabled") and lookback is not None and lookback >= seven_days:
            any_sufficient = True
        summaries.append(
            f"{zone_name}: http enabled={http_settings.get('enabled')} lookback={lookback}s, "
            f"firewall enabled={firewall_settings.get('enabled')} lookback={firewall_settings.get('notOlderThan')}s"
        )

    detail = "; ".join(summaries)
    status = "PASS" if any_sufficient else "FAIL"
    return GateResult(3, "Cloudflare retention", status, detail)


def gate_4_mailgun_metrics():
    """Gate 4: Mailgun Metrics API, hourly delivered/failed over 7 days.

    Uses the current /v1/analytics/metrics endpoint (the v3 Stats API is
    deprecated). Compare the aggregate counts with the Mailgun dashboard to
    confirm correctness.

    Returns:
        A GateResult describing the outcome.
    """
    env = require_env("MAILGUN_API_KEY")
    if env is None:
        return GateResult(4, "Mailgun metrics", "SKIP", "set MAILGUN_API_KEY")
    (api_key,) = env
    base = os.environ.get("MAILGUN_API_BASE", "https://api.mailgun.net").rstrip("/")

    now = datetime.now(timezone.utc)
    body = {
        # The Metrics API requires RFC 2822 dates.
        "start": format_datetime(now - timedelta(days=7)),
        "end": format_datetime(now),
        "resolution": "hour",
        "metrics": ["accepted_count", "delivered_count", "failed_count"],
        "include_aggregates": True,
    }
    response = http_post(f"{base}/v1/analytics/metrics", auth=("api", api_key), json=body)
    if response.status_code != 200:
        return GateResult(4, "Mailgun metrics", "FAIL", f"HTTP {response.status_code}: {response.text[:120]}")

    payload = response.json()
    aggregates = payload.get("aggregates", {}).get("metrics", {})
    rows = len(payload.get("items", []))
    return GateResult(
        4,
        "Mailgun metrics",
        "PASS",
        f"{rows} hourly rows/7d; aggregates: delivered={aggregates.get('delivered_count')}, failed={aggregates.get('failed_count')}",
    )


def gate_5_sentry_stats():
    """Gate 5: Sentry stats_v2 event counts with an org:read token.

    Discovers the organization slug via GET /api/0/organizations/ unless the
    optional SENTRY_ORG_SLUG variable pins one, then fetches a day of hourly
    event quantities grouped by outcome (accepted, filtered, rate_limited...).
    Any 429 here at one-off cadence would be an immediate red flag for
    5-minute polling.

    Returns:
        A GateResult describing the outcome, with one summary per org.
    """
    env = require_env("SENTRY_API_TOKEN")
    if env is None:
        return GateResult(5, "Sentry stats_v2", "SKIP", "set SENTRY_API_TOKEN")
    (token,) = env
    headers = {"Authorization": f"Bearer {token}"}

    # Resolve org slugs: explicit override, otherwise ask the API.
    configured = os.environ.get("SENTRY_ORG_SLUG", "").strip()
    if configured:
        slugs = [configured]
    else:
        listing = http_get("https://sentry.io/api/0/organizations/", headers=headers)
        if listing.status_code != 200:
            return GateResult(
                5,
                "Sentry stats_v2",
                "FAIL",
                f"org list HTTP {listing.status_code} - set SENTRY_ORG_SLUG explicitly",
            )
        slugs = [org["slug"] for org in listing.json()]
        if not slugs:
            return GateResult(5, "Sentry stats_v2", "FAIL", "token lists no orgs - set SENTRY_ORG_SLUG explicitly")

    summaries = []
    any_success = False
    for slug in slugs:
        response = http_get(
            f"https://sentry.io/api/0/organizations/{slug}/stats_v2/",
            headers=headers,
            params={
                "statsPeriod": "1d",
                "interval": "1h",
                "groupBy": "outcome",
                "field": "sum(quantity)",
                "category": "error",
            },
        )
        if response.status_code != 200:
            summaries.append(f"{slug}: HTTP {response.status_code}")
            continue
        groups = response.json().get("groups", [])
        outcomes = {
            group["by"]["outcome"]: group["totals"].get("sum(quantity)") for group in groups
        }
        any_success = True
        summaries.append(f"{slug}: {outcomes or 'no events (quiet day)'}")

    detail = "; ".join(summaries)
    status = "PASS" if any_success else "FAIL"
    return GateResult(5, "Sentry stats_v2", status, detail)


def gate_6_aws_cloudwatch():
    """Gate 6: AWS CloudWatch GetMetricData for the EC2 database host.

    Discovers the account's EC2 instances via DescribeInstances (covered by
    the read-only IAM policy) unless the optional EC2_INSTANCE_ID variable
    pins one, then requests 24 hours of 5-minute CPUUtilization and
    StatusCheckFailed per instance using the standard boto3 credential chain.
    Costs a fraction of a cent.

    Returns:
        A GateResult describing the outcome, with one summary per instance.
    """
    if require_env("AWS_ACCESS_KEY_ID") is None and require_env("AWS_PROFILE") is None:
        return GateResult(6, "AWS CloudWatch", "SKIP", "set AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY (or AWS_PROFILE)")

    try:
        import boto3
    except ImportError:
        return GateResult(6, "AWS CloudWatch", "SKIP", "pip install boto3")

    region = os.environ.get("AWS_REGION", "ap-southeast-2")
    configured = os.environ.get("EC2_INSTANCE_ID", "").strip()

    try:
        # Resolve instances: explicit override, otherwise ask the API.
        ec2 = boto3.client("ec2", region_name=region)
        if configured:
            described = ec2.describe_instances(InstanceIds=[configured])
        else:
            described = ec2.describe_instances()
        instances = []
        for reservation in described["Reservations"]:
            for instance in reservation["Instances"]:
                tags = {tag["Key"]: tag["Value"] for tag in instance.get("Tags", [])}
                instances.append(
                    {
                        "id": instance["InstanceId"],
                        "name": tags.get("Name", instance["InstanceId"]),
                        "state": instance["State"]["Name"],
                    }
                )
        if not instances:
            return GateResult(6, "AWS CloudWatch", "FAIL", f"no EC2 instances visible in {region} - wrong region?")

        # Probe CPU and status-check metrics per instance.
        cloudwatch = boto3.client("cloudwatch", region_name=region)
        now = datetime.now(timezone.utc)
        summaries = []
        any_points = False
        for instance in instances:
            dimensions = [{"Name": "InstanceId", "Value": instance["id"]}]
            result = cloudwatch.get_metric_data(
                MetricDataQueries=[
                    {
                        "Id": "cpu",
                        "MetricStat": {
                            "Metric": {"Namespace": "AWS/EC2", "MetricName": "CPUUtilization", "Dimensions": dimensions},
                            "Period": 300,
                            "Stat": "Average",
                        },
                    },
                    {
                        "Id": "statuscheck",
                        "MetricStat": {
                            "Metric": {"Namespace": "AWS/EC2", "MetricName": "StatusCheckFailed", "Dimensions": dimensions},
                            "Period": 300,
                            "Stat": "Maximum",
                        },
                    },
                ],
                StartTime=now - timedelta(hours=24),
                EndTime=now,
            )
            counts = {entry["Id"]: len(entry["Values"]) for entry in result["MetricDataResults"]}
            any_points = any_points or counts.get("cpu", 0) > 0
            summaries.append(f"{instance['name']} ({instance['state']}): {counts}")
    except Exception as error:  # boto3 raises many client-specific classes
        return GateResult(6, "AWS CloudWatch", "FAIL", str(error)[:160])

    detail = "; ".join(summaries)
    if not any_points:
        return GateResult(6, "AWS CloudWatch", "FAIL", f"no CPU datapoints on any instance - {detail}")
    return GateResult(6, "AWS CloudWatch", "PASS", detail)


def gate_7_database_internals():
    """Gate 7: Postgres pg_stat_database and Redis INFO, queried directly.

    Proves that database internals are reachable from this machine without the
    CloudWatch agent. Postgres needs psycopg2; Redis is spoken to over a raw
    socket (RESP protocol) so no client library is required.

    Returns:
        A GateResult describing the outcome.
    """
    parts = []

    # --- Postgres: connection count and cache hit ratio -----------------
    pg_env = require_env("DB_HOST", "DB_NAME", "DB_USERNAME", "DB_PASSWORD")
    if pg_env is None:
        parts.append("pg: SKIP (set DB_HOST/DB_NAME/DB_USERNAME/DB_PASSWORD)")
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
                cursor.execute(
                    """
                    SELECT numbackends,
                           round(100.0 * blks_hit / NULLIF(blks_hit + blks_read, 0), 1)
                    FROM pg_stat_database WHERE datname = current_database()
                    """
                )
                backends, hit_ratio = cursor.fetchone()
            connection.close()
            parts.append(f"pg: OK ({backends} connections, {hit_ratio}% cache hit)")
        except ImportError:
            parts.append("pg: SKIP (pip install psycopg2-binary)")
        except Exception as error:
            parts.append(f"pg: FAIL ({str(error)[:80]})")

    # --- Redis: INFO over a raw socket -----------------------------------
    redis_env = require_env("REDIS_HOST")
    if redis_env is None:
        parts.append("redis: SKIP (set REDIS_HOST)")
    else:
        (redis_host,) = redis_env
        try:
            info = redis_info(
                redis_host,
                int(os.environ.get("REDIS_PORT", "6379")),
                os.environ.get("REDIS_PASSWORD") or None,
                os.environ.get("REDIS_TLS", "") == "1",
            )
            parts.append(
                f"redis: OK (clients={info.get('connected_clients')}, mem={info.get('used_memory_human')})"
            )
        except Exception as error:
            parts.append(f"redis: FAIL ({str(error)[:80]})")

    detail = "; ".join(parts)
    if any("FAIL" in part for part in parts):
        status = "FAIL"
    elif all("SKIP" in part for part in parts):
        status = "SKIP"
    else:
        status = "PASS"
    return GateResult(7, "DB internals (pg + redis)", status, detail)


def redis_info(host, port, password=None, use_tls=False):
    """Fetch and parse a Redis INFO reply over a raw socket.

    Speaks just enough of the RESP protocol to AUTH (when a password is given)
    and issue INFO, avoiding a redis-py dependency for a one-off probe.

    Parameters:
        host: Redis hostname or IP address.
        port: Redis TCP port.
        password: Optional AUTH password.
        use_tls: Wrap the connection in TLS when True.

    Returns:
        A dict of the INFO reply's key: value lines (all values as strings),
        for example {'connected_clients': '3', 'used_memory_human': '1.2M'}.

    Raises:
        RuntimeError: When AUTH is rejected or the INFO reply is malformed.
        OSError: On connection failures or timeouts.
    """
    raw = socket.create_connection((host, port), timeout=TIMEOUT)
    sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host) if use_tls else raw

    try:
        if password:
            sock.sendall(f"AUTH {password}\r\n".encode())
            if not sock.recv(1024).startswith(b"+OK"):
                raise RuntimeError("Redis AUTH rejected")

        sock.sendall(b"INFO\r\n")

        # INFO returns a bulk string: "$<length>\r\n<payload>\r\n".
        buffer = b""
        while b"\r\n" not in buffer:
            buffer += sock.recv(4096)
        header, _, remainder = buffer.partition(b"\r\n")
        if not header.startswith(b"$"):
            raise RuntimeError(f"unexpected INFO reply: {header[:40]!r}")
        length = int(header[1:])
        while len(remainder) < length:
            remainder += sock.recv(4096)
        payload = remainder[:length].decode(errors="replace")
    finally:
        sock.close()

    return {
        key: value
        for line in payload.splitlines()
        if ":" in line and not line.startswith("#")
        for key, _, value in [line.partition(":")]
    }


def gate_8_mapbox_usage():
    """Gate 8: Mapbox Statistics API via the `mapbox usage` CLI command.

    If the account has been enabled for the Statistics API this returns daily
    usage per product; if not, the CLI errors and the support request in
    TODO.md remains the action item. Run `mapbox auth login` beforehand.

    Returns:
        A GateResult describing the outcome.
    """
    if shutil.which("mapbox") is None:
        return GateResult(8, "Mapbox usage CLI", "SKIP", "mapbox CLI not installed (then run `mapbox auth login`)")

    try:
        completed = subprocess.run(
            ["mapbox", "usage", "-o", "json"],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        return GateResult(8, "Mapbox usage CLI", "FAIL", "mapbox usage timed out after 120s")

    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout).strip()[:160]
        return GateResult(8, "Mapbox usage CLI", "FAIL", f"not enabled yet? {message} -> send the support request (TODO #6)")

    try:
        payload = json.loads(completed.stdout)
        products = len(payload) if isinstance(payload, list) else len(payload.get("products", payload))
    except (json.JSONDecodeError, AttributeError, TypeError):
        products = "unparsed"
    return GateResult(8, "Mapbox usage CLI", "PASS", f"Statistics API enabled; {products} product rows returned")


def gate_9_status_feeds():
    """Gate 9: the six unauthenticated provider status feeds.

    Fetches each Statuspage summary.json (and AWS's RSS feed) and checks for a
    parseable 200 response. These need no credentials, so this gate should pass
    from any machine with internet access.

    Returns:
        A GateResult describing the outcome.
    """
    results = []
    for name, url in STATUS_FEEDS.items():
        try:
            response = http_get(url)
            if response.status_code != 200:
                results.append(f"{name}: HTTP {response.status_code}")
                continue
            if url.endswith(".json"):
                indicator = response.json().get("status", {}).get("indicator", "?")
                results.append(f"{name}: {indicator}")
            else:
                results.append(f"{name}: ok ({len(response.content)} bytes RSS)")
        except Exception as error:
            results.append(f"{name}: {str(error)[:60]}")

    failures = [entry for entry in results if "HTTP" in entry or "Error" in entry or "error" in entry]
    status = "FAIL" if failures else "PASS"
    return GateResult(9, "Provider status feeds", status, "; ".join(results))


def run_cycle():
    """Run gates 1-9 once and return their results.

    Returns:
        A list of GateResult objects, one per gate, in gate order.
    """
    return [
        gate_1_digitalocean(),
        gate_2_cloudflare_http_analytics(),
        gate_3_cloudflare_retention(),
        gate_4_mailgun_metrics(),
        gate_5_sentry_stats(),
        gate_6_aws_cloudwatch(),
        gate_7_database_internals(),
        gate_8_mapbox_usage(),
        gate_9_status_feeds(),
    ]


def main():
    """Run every gate twice, print the results table, and set the exit code.

    The double run is gate 10: a full polling cycle must finish well inside a
    minute with zero 429 responses to prove 5-minute-cadence headroom. The
    process exits 0 when no gate failed, 1 otherwise (SKIPs don't fail).

    Returns:
        None. Output goes to stdout; the result is conveyed via the exit code.
    """
    # First cycle: the one whose results we display per gate.
    started = time.monotonic()
    results = run_cycle()
    first_cycle = time.monotonic() - started

    # Second cycle (gate 10): repeat immediately to confirm rate-limit headroom.
    started = time.monotonic()
    run_cycle()
    second_cycle = time.monotonic() - started

    slowest = max(first_cycle, second_cycle)
    gate10_pass = slowest < 60 and RATE_LIMIT_HITS == 0
    results.append(
        GateResult(
            10,
            "Full-cycle headroom",
            "PASS" if gate10_pass else "FAIL",
            f"cycles {first_cycle:.1f}s / {second_cycle:.1f}s, {RATE_LIMIT_HITS} HTTP 429s",
        )
    )

    # Render the table.
    print()
    print(f"{'Gate':>4}  {'Check':<28} {'Result':<6} Detail")
    print(f"{'-' * 4}  {'-' * 28} {'-' * 6} {'-' * 60}")
    for result in results:
        print(f"{result.gate:>4}  {result.name:<28} {result.status:<6} {result.detail}")

    passed = sum(1 for result in results if result.status == "PASS")
    failed = sum(1 for result in results if result.status == "FAIL")
    skipped = sum(1 for result in results if result.status == "SKIP")
    print()
    print(f"{passed} passed, {failed} failed, {skipped} skipped (missing credentials/libraries)")
    if skipped:
        print("SKIPs don't disprove viability - re-run with the remaining tokens exported.")

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
