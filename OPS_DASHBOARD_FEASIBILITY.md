# Election ops dashboard: feasibility investigation

*Investigated 28 November 2026. Vendor docs and live API probes are as of this date; several services changed their offerings during 2026, so re-verify the flagged items before building.*

## Goal

A **local** election ops dashboard that pulls key stats and monitoring from the six
services the stack depends on:

| Service | Role in our stack |
| --- | --- |
| DigitalOcean | Application servers (prod + staging droplets running the docker-compose stack: nginx, Django, redis, rq) |
| AWS | Database server — self-managed PostgreSQL + Redis in Docker on a plain EC2 instance (**not** RDS), reachable via `demsausage-prod.db.services.keithmoss.me` |
| Mailgun | Transactional email (stall confirmations, admin notifications) sent from Django (`django/demsausage/app/sausage/mailgun.py`) |
| Cloudflare | Protection, caching, web analytics and logs layer in front of everything (Free plan) |
| Mapbox | Search Box API + styled vector tiles in `public-redesign` |
| Sentry | Errors and metrics from Django and both frontends |

This would largely automate the manual election-archiving ritual documented in
`FEDERAL_ELECTIONS.md` / `STATE_ELECTIONS.md` ("Take screenshots of server usage
from AWS, DO, CloudFlare, and Mapbox").

## Verdict

**Feasible for all six services** — five via straightforward read-only APIs, and
Mapbox via a gated Statistics API that needs a support request first. The natural
shape is a small local Python poller that holds the tokens, snapshots each API to
JSON, and renders a self-contained HTML dashboard — the same offline-dashboard
idiom as `log_analysis/generate_dashboard.py`.

A pure static-HTML-plus-fetch design does **not** work: Cloudflare's API rejects
browser CORS preflights outright, and every other service would require putting a
privileged secret in browser JavaScript. A local poller/proxy is required anyway,
so build around it.

## Per-service findings

### 1. DigitalOcean — ✅ easy, free

- **What's available:** per-droplet CPU, bandwidth, and disk I/O out of the box;
  memory, load, and disk-usage metrics additionally require the `do-agent`
  metrics agent on the droplet. Droplet status via `GET /v2/droplets/{id}`.
  Uptime Checks (`/v2/uptime/checks`) cover latency, uptime, and SSL expiry
  (100 checks per team, 5 alerts per check, IPv4 only). Alert policies have full
  CRUD at `/v2/monitoring/alerts`.
- **API:** REST at `api.digitalocean.com`, Prometheus-style `matrix` responses,
  e.g. `GET /v2/monitoring/metrics/droplet/cpu?host_id=…&start=…&end=…`.
- **Auth:** personal access token with custom read-only scopes
  (`monitoring:read`, `uptime:read`, `droplet:read`).
- **Granularity/retention:** roughly 1–2 minute points; 30 days included
  retention; alert history 30 days.
- **Rate limits:** 5,000 requests/hour and 250/minute per token — a non-issue.
- **Cost:** metrics, dashboards and alerts are free.
- **Gotcha:** on 20 Nov 2026 Monitoring was folded into **DigitalOcean
  Insights** (GA). The legacy Monitoring API still works but is on a deprecation
  path — build against the Insights API, or at minimum isolate the DO client so
  it can be swapped.
- Sources: <https://docs.digitalocean.com/reference/api/reference/monitoring/>,
  <https://docs.digitalocean.com/products/insights/>,
  <https://docs.digitalocean.com/reference/api/reference/uptime/>

### 2. AWS (EC2) — ✅ moderate effort, ~$0.50/month

RDS metrics don't apply; CloudWatch only sees EC2-level data.

- **Free without an agent** (`AWS/EC2` namespace): `CPUUtilization`,
  `NetworkIn`/`NetworkOut`, EBS read/write ops, CPU credit metrics (T-class),
  and `StatusCheckFailed`/`_Instance`/`_System` (1-minute, free). Default
  granularity is 5 minutes; "detailed monitoring" buys 1-minute points but is
  billed at custom-metric rates (~$2–4/instance/month — AWS's own pricing
  examples conflict on the metric count, verify in the calculator).
- **Needs the CloudWatch agent** (`CWAgent` namespace, custom-metric pricing):
  memory (`mem_used_percent` etc.) and disk usage (`disk_used_percent` etc.).
  **Update (28 Nov 2026): the agent is already installed and reporting on the
  prod EC2 instance at 1-minute resolution**, so these are available at no
  new cost or setup — the dashboard uses them.
- **Not covered by CloudWatch at all:** Postgres and Redis internals. But the
  database host is publicly reachable, so the poller can query
  `pg_stat_activity` / `pg_stat_database` and Redis `INFO` directly — free, and
  more operationally relevant (connections, locks, cache hit ratio, slow
  queries) than host-level agent metrics. **Recommended over the agent.**
- **API:** CloudWatch `GetMetricData` (SigV4-signed; use boto3). Up to 500
  metrics per call. Retention: 60-second data 15 days, 5-minute data 63 days,
  1-hour data 455 days.
- **Auth:** a dedicated IAM user with read-only `cloudwatch:GetMetricData` and
  `ec2:DescribeInstanceStatus`/`DescribeInstances`. (IAM roles only help if the
  poller runs on AWS.)
- **Cost:** `GetMetricData` is always billed at $0.01 per 1,000 metrics
  requested, even on the free tier. Polling 5 metrics every 5 minutes ≈
  $0.43/month.
- Sources:
  <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/viewing_metrics_with_cloudwatch.html>,
  <https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_GetMetricData.html>,
  <https://aws.amazon.com/cloudwatch/pricing/>

### 3. Mailgun — ✅ easy, free

- **Metrics API** (current): `POST /v1/analytics/metrics` — accepted /
  delivered / failed / queued counts, opens, clicks, unsubscribes, permanent and
  temporary bounces, complaints, and computed rates, with flexible dimensions
  and filters. Resolution hour/day/month. Retention: hourly 60 days, daily
  1 year, monthly indefinite.
- **Recent failures:** the Events API (`GET /v3/{domain}/events`) is deprecated
  in favour of the **Logs API** (`POST /v1/analytics/logs`) — filter by event,
  severity, recipient, delivery status.
- **Legacy Stats API** (`/v3/{domain}/stats/total`) is deprecated; don't build
  on it.
- **Auth:** HTTP Basic with the primary account API key (domain sending keys
  can't read metrics) — another reason to keep secrets in the local poller.
- **Rate limits:** 500 requests per 10 seconds — a non-issue.
- **Gotchas:** log (not metric) retention is plan-limited — roughly 1 day on
  Free — so during election week, poll failure logs frequently or lose them.
  Aggregate metrics are safe at 60 days hourly. Dates must be RFC 2822.
- Sources:
  <https://documentation.mailgun.com/docs/mailgun/api-reference/send/mailgun/metrics>,
  Mailgun Logs API and authentication docs.

### 4. Cloudflare — ✅ good on the Free plan, with retention caveats

- **GraphQL Analytics** (`POST /client/v4/graphql`), available on Free:
  - `httpRequestsAdaptiveGroups` — requests, bandwidth, cache status (cache
    ratio is derivable), status codes, by host/path/country. **≥31 days
    retention on every plan** (adaptive/sampled datasets).
  - `firewallEventsAdaptive` — individual firewall/WAF events. (Per the limits
    page this is on Free; a second docs page contradicts it — test with the
    GraphQL `settings { … enabled }` discovery node.)
  - `firewallEventsAdaptiveGroups` (aggregated) is **not** on Free.
  - Aggregated rollups (`httpRequests1hGroups`/`1dGroups`) have per-plan
    retention that is only documented third-party (~3 days hourly on Free) —
    verify via the `settings` node (`notOlderThan`, `maxDuration`). The ≥31-day
    adaptive datasets cover an election week regardless.
- **Web Analytics (RUM):** beacon data is unsampled for 7 days then aggregated
  to ~10%; the GraphQL dataset names for RUM are unverified — needs a spike.
- **Log Explorer:** docs say it's a paid add-on with **no free version**
  ($1/GB ingested, 30-day retention). Our successful Free-plan query in
  `log_analysis/map_replay` was most likely answered by the free *sampled*
  analytics layer behind the new Logs UI (needs only "Zone Analytics Read").
  Check Billing → Subscriptions to settle whether the account has the add-on.
  Don't design around unsampled logs.
- **Auth:** scoped API token — Zone Analytics Read (and Account Analytics Read
  for account-level queries). We already operate zone-scoped tokens for
  `map_replay`.
- **Rate limits:** 300 GraphQL queries per 5 minutes per user; max 10 zones per
  request — a non-issue at dashboard cadence.
- **CORS:** the API returns no CORS headers at all (verified by live probe).
  **Browser calls are impossible; this alone forces the local-poller design.**
- Sources: <https://developers.cloudflare.com/analytics/graphql-api/limits/>,
  <https://developers.cloudflare.com/observability/logs/log-explorer/pricing/>,
  <https://developers.cloudflare.com/web-analytics/faq/>

### 5. Mapbox — ⚠️ feasible, pending a support request

The docs currently contradict themselves:

- The [Statistics guide](https://docs.mapbox.com/accounts/guides/statistics/)
  still says *"Mapbox usage data is not available through an API service"* —
  stale.
- The [Mapbox CLI `usage` docs](https://docs.mapbox.com/cli/reference/usage/)
  document `mapbox usage`, which *"calls the Statistics API"* — daily usage per
  product (e.g. "Search Box API - Requests", "Vector Tiles API"), account-wide
  or per-token.

The Statistics API is **double-gated**:

1. The account must be enabled for it **by Mapbox support** — this is the
   long-lead-time item, request it before any build (see `TODO.md`).
2. The token needs the `statistics:read` scope (`mapbox auth login` requests it
   by default).

Constraints: max **31-day query window**, **daily** granularity (no hourly), and
usage lands with up to **24-hour lag**. So this is an API-consumption/billing
tracker row, not a real-time election-day monitor — on election day you'd see
yesterday's numbers.

- **Integration path:** shell out to `mapbox usage -o json` from the poller, or
  hit the underlying endpoint once enabled (the CLI is the supported surface;
  the REST endpoint isn't publicly documented).
- **Fallback if enablement is refused:** count Search Box and tile requests
  ourselves client-side (they all originate from our frontends —
  `public-redesign/src/app/services/mapbox.ts` and the OpenLayers basemap
  layer), and keep the Statistics page as the one remaining manual screenshot
  with billing-alert emails as a safety net.
- **Live search-volume proxy for election day:** our own API endpoints that
  correlate with searches, via Cloudflare analytics — Cloudflare can't see
  calls to `api.mapbox.com`.

### 6. Sentry — ✅ easy, free

- **What's available:**
  - Event/outcome counts: `GET /organizations/{org}/stats_v2/` — accepted /
    filtered / rate-limited / dropped event counts by project and category.
    Minimum interval 1 hour. Scope `org:read`.
  - Issue lists: `GET /organizations/{org}/issues/` and per-project variant,
    with `statsPeriod`. Scope `event:read`.
  - Session health / crash-free rates: `GET /organizations/{org}/sessions/`
    (1h–1d intervals).
  - Metric alert rules: `GET /organizations/{org}/alert-rules/` (scopes
    unverified — the docs page 404'd during research).
- **Auth:** a token with `org:read` + `event:read` — either a **personal
  token** (User settings → Personal Tokens; simplest for a solo-maintainer
  org) or an org-bound **internal integration token**. Note the CI-oriented
  "Organization Auth Token" type has a fixed minimal permission set and cannot
  read stats or issues.
- **Rate limits:** unpublished, per-caller; Sentry explicitly warns that
  polling "is likely to quickly trigger rate limiting" and recommends webhooks.
  Keep polling intervals ≥5 minutes and respect the `X-Sentry-Rate-Limit-*`
  headers.
- **Plan note:** the free Developer plan has a 30-day lookback and drops events
  over quota (no pay-as-you-go) — the quota ceiling matters on election day if
  something goes wrong loudly. The Not-for-Profit programme application
  (`TODO.md`) would lift this.
- Sources: <https://docs.sentry.io/api/>,
  <https://docs.sentry.io/api/ratelimits/>, <https://sentry.io/pricing/>

### Optional extra: provider status pages — free, no auth, CORS-open

Not core to the dashboard — the core Cloudflare content is **our zone's**
analytics, firewall events, RUM and logs via the GraphQL API above, not
Cloudflare's own health. If a provider-health row is wanted at all, note that
raw overall indicators cry wolf (Cloudflare's aggregate status is "minor"
degraded most days because it rolls up hundreds of PoPs and every product);
filter to incidents affecting products we actually use and, for AWS, the
region the EC2 lives in.

All six vendors expose pollable status endpoints usable even from a static page:

- `https://status.digitalocean.com/api/v2/summary.json`
- `https://www.cloudflarestatus.com/api/v2/summary.json`
- `https://status.mapbox.com/api/v2/summary.json`
- `https://status.sentry.io/api/v2/summary.json`
- `https://status.mailgun.com/api/v2/summary.json`
- AWS: `https://status.aws.amazon.com/rss/all.rss` (RSS, CORS `*`)

A cheap "is the provider itself down" row for the dashboard.

## CORS summary (live preflight probes, Nov 2026)

| Service | Preflight result | Practical conclusion |
| --- | --- | --- |
| DigitalOcean | `Access-Control-Allow-Origin: *` | Browser-callable, but exposes the PAT |
| AWS | `*`, POST allowed | SigV4 secrets in the browser — never |
| Mailgun | `*`, POST allowed | Exposes the full-privilege account key |
| Cloudflare | **No CORS headers — blocked** | **Proxy/poller required** |
| Mapbox | Allows localhost origins | Only relevant to map calls |
| Sentry | Echoes the origin | Exposes the org token |

Conclusion: a local poller holding all secrets is mandatory, not optional.

## Recommended architecture

```text
┌──────────────────────────────────────────────────────┐
│ Local machine (never deployed, like log_analysis/)    │
│                                                       │
│  poller.py (cron/loop, tokens from env or .env file)  │
│    ├─ DigitalOcean Insights API                       │
│    ├─ AWS CloudWatch GetMetricData (boto3)            │
│    ├─ Postgres pg_stat_* + Redis INFO (direct)        │
│    ├─ Mailgun Metrics + Logs APIs                     │
│    ├─ Cloudflare GraphQL Analytics                    │
│    ├─ Mapbox CLI `usage -o json` (once enabled)       │
│    ├─ Sentry stats_v2 / issues / sessions             │
│    └─ 6× status-page summary.json                     │
│         ↓ snapshots/<timestamp>.json                  │
│  render step → dashboard.html (self-contained,        │
│  dashboard_template.html idiom, auto-refresh meta)    │
└──────────────────────────────────────────────────────┘
```

- **Polling cadence:** 5 minutes is comfortably inside every rate limit and
  matches the free CloudWatch granularity. Mailgun failure logs may warrant
  1-minute polling on election day given the ~1-day retention.
- **Tokens:** one dedicated, read-only, minimally-scoped credential per service,
  stored locally only (same handling as the `map_replay` Cloudflare token —
  export for the run, unset after).
- **Retention strategy:** keep the raw JSON snapshots — most of these APIs can't
  backfill beyond their windows (Mailgun logs ~1 day, CF hourly rollups ~3 days,
  Mapbox 31 days), so the snapshots become the archival record that currently
  lives in screenshots.
- **Privacy:** same rules as `log_analysis/` — outputs may contain operational
  data; keep everything under a git-ignored election folder.

## Open questions to settle before building

1. **Mapbox:** request Statistics API enablement from support (long lead time —
   start now). Tracked in `TODO.md`.
2. **Cloudflare:** verify Free-plan rollup retention and `firewallEventsAdaptive`
   availability via the GraphQL `settings` discovery node; check Billing →
   Subscriptions for a Log Explorer add-on; spike the Web Analytics/RUM dataset
   names.
3. **AWS:** ~~decide CloudWatch agent vs direct queries~~ Resolved: the
   CloudWatch agent is already installed on the EC2 instance and publishing
   `mem_used_percent`/`disk_used_percent` at 1-minute resolution, so the
   dashboard uses agent metrics for host memory/disk alongside direct
   Postgres/Redis queries for database internals.
4. **DigitalOcean:** confirm whether `do-agent` is already on the prod droplet
   (determines if memory/load metrics are available), and build against the new
   Insights API rather than the deprecating Monitoring API.
5. **Sentry:** confirm metric-alert-rule endpoint scopes; decide whether
   webhooks (rather than polling) are worth it for issue alerts.

## Proving viability: the ten gates

The findings above are docs plus unauthenticated probes. Viability is proven by
replacing them with live, authenticated calls that return the actual numbers the
dashboard would show. Concretely, "viable" means:

1. Every data row is fetchable with a scoped, **read-only** credential.
2. The data has the granularity and lookback election week needs.
3. Total cost stays ~$0 (plus ~$0.50/month for AWS `GetMetricData`).
4. One full poller cycle fits well inside every rate limit.

`ops_dashboard/spike_probe.py` runs one cheap authenticated call per claim and
prints a PASS/FAIL/SKIP table — the output table *is* the viability proof, and
the fetch code seeds the real poller. Gates with missing credentials are
skipped, not failed, so it can be run incrementally as tokens are created.

| # | Claim to prove | Test | Pass criteria |
| --- | --- | --- | --- |
| 1 | DO metrics accessible | List all droplets, then CPU timeseries per droplet with a `monitoring:read` + `droplet:read` PAT | Datapoints returned for every droplet; also reports per-droplet whether `do-agent` is installed (memory metrics present or not) |
| 2 | Cloudflare HTTP analytics on Free | GraphQL `httpRequestsAdaptiveGroups`, last 24h, by cache status | Non-zero counts matching reality |
| 3 | Cloudflare retention covers election week | GraphQL `settings` discovery node (`enabled`, `notOlderThan`) | ≥7-day lookback on the HTTP dataset; firewall dataset status reported |
| 4 | Mailgun metrics | `POST /v1/analytics/metrics`, hourly, 7 days | Aggregates match the Mailgun dashboard |
| 5 | Sentry stats | `stats_v2` by outcome with an `org:read` internal-integration token | Counts returned, no 429 |
| 6 | AWS EC2 metrics | `GetMetricData` for `CPUUtilization` + `StatusCheckFailed` with a read-only IAM user | 5-minute datapoints returned |
| 7 | DB internals without the CloudWatch agent | `pg_stat_database` + Redis `INFO` against the prod host | Connections / cache-hit / memory numbers returned |
| 8 | Mapbox Statistics API | `mapbox usage -o json` | Works → biggest unknown closed; gated error → send the support request (TODO #6) and fall back |
| 9 | Provider status feeds | Fetch all six `summary.json`/RSS endpoints | All 200 and parseable |
| 10 | Full-cycle headroom | Run gates 1–9 twice back-to-back | Each cycle < 60 s, zero 429s |

Any single red gate only kills a dashboard row, not the dashboard. The only
structural risk is gate 3 (Cloudflare retention), and the documented ≥31-day
adaptive-dataset retention makes a total failure there unlikely.

To run: create the five read-only credentials (DO PAT, Cloudflare token,
Mailgun key, Sentry internal integration, AWS IAM user), copy
`ops_dashboard/ops-dashboard.env.template` to the git-ignored
`ops_dashboard/secrets/ops-dashboard.env`, fill it in (`chmod 600`), and run:

```sh
(set -a; source ops_dashboard/secrets/ops-dashboard.env; set +a; python ops_dashboard/spike_probe.py)
```

### Probe results — 28 November 2026

First authenticated run: **9 PASS, 0 FAIL, 1 SKIP** (Mapbox CLI not yet
installed). Viability is confirmed. Notable verified findings:

- `do-agent` **is installed** on the prod droplet — memory/load metrics are
  already available (open question 4 resolved: no server changes needed).
- Cloudflare Free plan: `httpRequestsAdaptiveGroups` **and**
  `firewallEventsAdaptive` are enabled with a **31-day lookback**
  (`notOlderThan=2678400`) — the third-party ~3-day rollup concern doesn't
  affect the adaptive datasets we need (retention half of open question 2
  resolved; the RUM dataset names remain to be probed).
- Sentry outcomes showed `client_discard` ≈ 10× `accepted` — SDK sampling
  discards most events client-side; read election-day error counts with that
  in mind.
- Full probe cycle ≈ 10 s with zero 429s: enormous headroom at 5-minute
  polling cadence.

Remaining to verify: Mapbox gate 8 (install the CLI, `mapbox auth login`), and
a gate-7 run pointed at the production database host rather than the dev stack.

## Suggested build order

1. **Half-day spike:** one Python script polling the four easy wins
   (DigitalOcean, Cloudflare GraphQL, Mailgun Metrics, Sentry stats_v2) plus the
   six status feeds, dumping JSON snapshots.
2. **Second pass:** AWS (boto3/SigV4) and direct Postgres/Redis stats.
3. **Render:** fold snapshots into a `dashboard_template.html`-style
   self-contained page with an auto-refresh meta tag.
4. **Mapbox:** integrate `mapbox usage` when/if support enables the Statistics
   API; otherwise implement the client-side counting fallback.
