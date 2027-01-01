# Local election log dashboards

The election folders hold local-only source logs and generated reports. Keep
these files private: access logs, dashboards, and exports contain client IP
addresses and referrer URLs.

```text
log_analysis/
├── generate_dashboard.py
├── dashboard_template.html
├── vendor/
│   ├── tabler.min.css     (Tabler Core 1.7.5, embedded into reports)
│   └── LICENSES.txt
└── elections/
    └── <election-slug>/
        ├── election.json      (optional election date + log window, see below)
        ├── logs/
        │   ├── cloudflare/    (after the 2027 switchover)
        │   │   └── 20270327/*.log.gz
        │   └── nginx/         (elections before that)
        │       ├── access.log
        │       └── error.log  (optional)
        ├── legacy/            (preserved outputs from the old scripts)
        ├── dashboard.html      (generated, git-ignored)
        ├── dashboard-data.json (cached data model for --render-only, ignored)
        └── dashboard-data.csv.gz (full grouped counts, generated and ignored)
```

From the repository root, run:

```sh
python log_analysis/generate_dashboard.py
```

The command scans every election folder, parses its access logs, and writes a
self-contained `dashboard.html` and a compressed full-data CSV export into that
election folder. Open the HTML directly in a browser; no server or internet
connection is required.
Python's standard library is sufficient. Large logs are parsed on all CPU
cores; the federal-election-2025 log (6M lines) takes about five and a half
minutes on a four-core machine.

Each full run also caches the computed data model as `dashboard-data.json` in
the election folder. When you are only iterating on the HTML template, re-render
from that cache in seconds instead of re-parsing the logs:

```sh
python log_analysis/generate_dashboard.py --render-only
```

A full run is still needed whenever the logs or the parsing/aggregation logic
change; `--render-only` fails with a clear message if no cache exists yet. Like
the other generated files, the cache contains client IPs and must stay private
(everything under `elections/` is git-ignored).
The pinned Tabler stylesheet is stored locally and embedded into each report;
the generated HTML does not load CSS, fonts, or scripts from a CDN. The Tabler
and Bootstrap license notices are preserved in generated reports and in
`vendor/LICENSES.txt`.

The dashboard aggregates requests by day and dimension rather than embedding
raw request lines. It includes a date filter, request timeline, URL/category
and referrer breakdowns, logged client IPs, status codes, embedded traffic,
user agents, and Nginx error events. Referrer domains are collapsed to one row
per site (m.facebook.com and l.facebook.com both count as facebook.com), except
for Democracy Sausage's own subdomains, IP addresses, and mobile app
identifiers; the exact domains remain in the CSV export. “Likely automation”
is a user-agent
heuristic, not a definitive bot classification. If log lines do not match the
expected Nginx format, their counts are shown in the report rather than
silently treated as valid data. The timeline includes every calendar date
between the first and last log entries, so dates with no activity appear as
zeroes. To keep the HTML responsive, each table shows at most the top 1,000
groups by count and states how many are omitted. The linked
`dashboard-data.csv.gz` export contains every grouped value with its date and
count in `dimension,value,date,count` columns. Values that could be interpreted
as spreadsheet formulas are prefixed to keep the export safe to open.

The interface uses persistent section navigation in a sidebar on wide screens,
switching to a horizontally scrollable top bar on narrow screens. Tables start
expanded, and colors follow the operating system's light/dark preference.

Access records with an empty or single-token request field are retained as
`[unparsed request]` / `Unparsed requests`. Their other parsed fields still
contribute to totals, but their request text is not treated as a URL or
classified as embedded traffic.

Once the public site moved to CloudFront, its traffic no longer reaches Nginx,
so the dashboard reads the logs Cloudflare writes to S3 instead. An election
folder with `logs/cloudflare/` uses those; otherwise it needs
`logs/nginx/access.log`. `logs/nginx/error.log` is optional either way. Django
and Gunicorn service logs are not included.
All files under `elections/` are excluded from Git.

To add a new election (for example NSW 2027), copy the days you want (folders
are named by UTC date), then run the dashboard:

```sh
aws s3 sync s3://<log bucket>/http_requests/ \
  log_analysis/elections/nsw-election-2027/logs/cloudflare/ \
  --exclude "*" --include "202702*" --include "202703*"
python log_analysis/generate_dashboard.py --election nsw-election-2027
```

Cloudflare logs every hostname, so only visitors' requests to
`democracysausage.org` and `www.` are counted. They include requests answered
from Cloudflare's cache, which Nginx never saw, so request totals are not
comparable with elections before the switchover.

Each election gets its own `dashboard.html`, data cache, and CSV export in its
folder. `--election` limits a run to one folder so adding a new election never
re-parses the older ones; omit it to regenerate everything. Election map pages
categorise automatically from their path (`/victorian_election_2026/...`
becomes a "Victorian Election 2026" category).

Because the production access log is long-running, a download usually contains
traffic from well before the election. An optional `election.json` in the
election folder declares the election date and the legitimate log window;
lines dated outside the window are excluded (and the exclusion count is shown
in the report and the CLI output):

```json
{
  "election_date": "2025-05-03",
  "timezone": "Australia/Perth",
  "log_window": { "from": "2025-01-01", "to": "2025-05-11" }
}
```

Both window dates are inclusive. Without the file, every parsed line counts.
The optional `timezone` is an IANA name. Access timestamps are converted from
their logged UTC offset, while offset-less Nginx error timestamps are assumed
to be UTC, matching the production servers. Conversion happens before grouping
requests into days or applying the window. Without `timezone`, dates stay as
written in each log. Unknown timezone names stop generation with an error.
The Federal 2025 and Victorian 2026 reports both use `Australia/Perth` (AWST).
Changing the timezone or window requires a full regeneration; `--render-only`
uses the settings stored in the cache rather than reading the metadata again.

The cached `dashboard-data.json` carries a data-model version; after upgrading
the generator, `--render-only` refuses stale caches and asks for one full run.
