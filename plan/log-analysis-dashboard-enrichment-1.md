---
goal: Enrich the local election log dashboards with time-of-day insight, traffic classification, and multi-election navigation
version: 1.2
date_created: 2026-11-28
last_updated: 2026-12-03
owner: Democracy Sausage maintainers
status: In progress
tags: [log-analysis, dashboard, analytics]
---

# Introduction

![Status: In progress](https://img.shields.io/badge/status-In%20progress-yellow)

The `log_analysis/` dashboard generator currently produces a self-contained,
offline HTML report per election from raw Nginx logs: a request timeline,
daily counts, and grouped breakdowns (URLs, categories, collapsed referrer
domains with types, client IPs, CIDR networks, status codes with categories,
user agents with UAParser.js browser detection, embedded traffic, and error
events), all date-filterable with searchable tables, live totals, and
percentage shares when filtered.

This plan covers nine agreed enrichments, grouped into phases by their
regeneration cost and by dependency. Two cost tiers matter throughout:

- **Render-only** changes live in `dashboard_template.html` and rebuild via
  `python log_analysis/generate_dashboard.py --render-only` in ~3 seconds.
- **Full-regen** changes alter parsing or the data model and require a full
  run (~5½ minutes for the 6M-line federal-election-2025 log, parallelised
  across CPU cores).

The federal-election-2025 dataset has a known defect this plan fixes first:
the production access log is long-running (it begins on 30 Dec 2022, before
the site's logs were last rotated), so every timeline and date range spans
864 mostly-irrelevant days. The same will apply to any future download,
including the Victorian election 2026 logs.

# Decisions to confirm before implementation

1. **Election metadata file.** Phases 1, 3, and 4 need per-election facts the
   logs cannot supply: the election date and the legitimate log window.
   Proposal: an optional `election.json` in each election folder:

   ```json
   {
     "election_date": "2025-05-03",
     "log_window": { "from": "2025-01-01", "to": "2025-05-12" }
   }
   ```

   Lines outside `log_window` are dropped and counted in the parse warning.
   Absent file = no filtering, no presets, no marker (current behaviour).

2. **GeoIP licensing and dependency.** Phase 5 requires the MaxMind GeoLite2
   databases (free, account required, EULA forbids redistribution — the
   `.mmdb` files must be downloaded manually and git-ignored) and the
   `maxminddb` Python package, which breaks the current "stdlib is
   sufficient" property. Proposal: strictly optional enrichment — if the
   databases or package are missing, generation proceeds without GeoIP and
   says so. Confirm this trade-off is acceptable before Phase 5.

3. **Hourly data scope.** Hour-of-day counts for requests only (proposal),
   or also for embedded requests and errors? Requests-only keeps the cache
   growth negligible.

# Phase 1 — Data hygiene: drop stray dates (full regen) — COMPLETED 2026-11-28

Everything else reads better once the pre-campaign traffic is gone.

- [x] Add `election.json` loading to `generate_election_dashboard()`
      (missing file → `None`, no behaviour change).
- [x] In the parse workers, drop access/error lines outside `log_window`,
      counting them per chunk as `out_of_window_lines`; merge and surface in
      the dashboard's exclusion note and in the CLI summary line.
- [x] Pass `election_date` through to the data model (`dashboard-data.json`)
      for later phases.
- [x] Add a data-model `version` field (now 2) and make `--render-only` fail
      with a clear "full regen required" message on version mismatch.
- [x] Create `elections/federal-election-2025/election.json`
      (election 2025-05-03; window 2025-01-01 → 2025-05-11).
- [x] Tests: window filtering in/out/boundary; absent `election.json`
      preserves current totals; cache version mismatch raises.
- [x] Full regen; confirm the timeline spans the window, not 864 days.

Recovery checkpoint (3 December 2026): completed the interrupted timezone
change. Optional `timezone` metadata now controls access/error day buckets and
window filtering; both Federal 2025 and Victorian 2026 use `Australia/Perth`
(AWST). Reports without a timezone keep dates as written in the logs. Both
reports were fully regenerated with cache version 3. The 19-test suite includes
local-midnight boundaries in serial and parallel parsing, cache isolation
between timezones, invalid timezone errors, and cached re-rendering.
The Victorian source logs are newer than their November cache; an independent
full-log recount confirmed every regenerated daily request total.

# Phase 2 — Hour-of-day profile (full regen)

The shape of election-day traffic is the headline insight in this log.

- [ ] Keep the hour when parsing timestamps (extend the cached day-prefix
      parse to a `(day, hour)` cache; the cache stays small: days × 24).
- [ ] Add `hourly_requests` to the data model: per day, a 24-slot count
      array (sparse days omitted). Requests only, per Decision 3.
- [ ] New "Hourly profile" section after the timeline: a bar/line chart of
      requests by hour for the selected date range, with a one-click "show
      election day only" toggle when `election_date` is set.
- [ ] Nav entry + heading icon (reuse the existing inline-SVG pattern).
- [ ] Tests: hour extraction, hourly totals equal daily totals.
- [ ] Full regen (combine with Phase 1's regen if implemented together).

# Phase 3 — Render-only enrichment batch (~seconds per iteration)

Independent of each other; all consume data already in the cache.

- [ ] **Timeline series toggles.** Checkboxes to overlay embedded requests
      and error events on the request timeline (daily arrays already
      exist). Distinct colours, legend, accessible descriptions.
- [ ] **Automation share.** Overview metric "Likely automation %": sum the
      user-agent dimension's daily counts through the existing
      `userAgentClass()` heuristic, divided by total requests for the
      selected range. Tooltip/footnote states it is a heuristic.
- [ ] **Known-network labels.** Add a classify column to "Client IPs by
      network" with a curated map: Googlebot (66.249.64.0/19 blocks),
      Facebook crawler (2a03:2880::/32 blocks), plus data-centre ranges
      seen in the data (DigitalOcean, AWS, Cloudflare, Linode). Falls back
      to "Unlabelled". Uses the generic per-panel `classify` mechanism.
- [ ] **Share-of-total column.** Every count table gains a "%" column
      (count ÷ range total for that dimension), recomputed with the date
      range; keeps the existing filtered-total percentage behaviour.
- [ ] **Date presets + election-day marker.** Preset buttons (Full window /
      Election week / Election day) driven by `election_date` from Phase 1,
      and a labelled vertical marker on the timeline at election day.
- [ ] Verify each via `--render-only` + browser; extend the fixture test
      only where markup contracts change (e.g. preset buttons present when
      metadata exists, absent otherwise).

# Phase 4 — Elections index page (render-only + small generator work)

- [ ] Generate `elections/index.html` after per-election dashboards: a
      card per election (title, election date, log window, total requests,
      peak day, link to its dashboard), built from each election's
      `dashboard-data.json` + `election.json`.
- [ ] Same offline rules: embedded Tabler CSS, no external assets; privacy
      note (the index aggregates no IPs, but lives in the ignored folder).
- [ ] `--render-only` regenerates the index too.
- [ ] Test: index lists one card per election folder with a cache present.

# Phase 5 — GeoIP / ASN enrichment (full regen; optional dependency)

Blocked on Decision 2. Only needed for elections before the 2027
switchover: Cloudflare's logs already carry each client's country
(`ClientCountry`) and network number (`ClientASN`).

- [ ] Optional lookup layer: if `log_analysis/geoip/GeoLite2-ASN.mmdb` and
      `GeoLite2-Country.mmdb` exist and `maxminddb` imports, resolve each
      unique client IP once (LRU-cached) to ASN organisation + country.
- [ ] Surface as new columns on "Client IPs by network" (ASN org, country
      of the network's first IP) rather than new dimensions, keeping the
      data model small.
- [ ] Graceful degradation: missing DBs/package → columns absent, a note in
      the panel description explains how to enable it.
- [ ] Git-ignore `log_analysis/geoip/`; README section on obtaining
      GeoLite2 (account, EULA, no redistribution) and installing
      `maxminddb`.
- [ ] Tests: lookup wrapper with a stub reader; generation without DBs
      remains byte-identical to pre-GeoIP output.

# Risks and constraints

- **Cache compatibility.** Phases 1, 2, and 5 change the data model; the
  version field (Phase 1) prevents `--render-only` from silently rendering
  stale shapes.
- **Offline guarantee.** All phases must keep generated reports free of
  network requests; GeoIP resolution happens at generation time only.
- **Performance.** Hourly counting adds one counter update per line
  (~5–10% parse cost); GeoIP adds one cached lookup per unique IP (~600k).
  Neither threatens the ~5½-minute full-regen budget materially.
- **Privacy.** `election.json` and the index page contain no sensitive
  data, but everything under `elections/` stays git-ignored regardless.

# Validation

- Unit tests accompany each phase (window filtering, hourly totals, GeoIP
  stub, index generation); the current implemented suite stands at 19 tests.
- Data-equality checks: phases that should not change counts (3, 4) are
  verified by comparing `dashboard-data.json` before/after; phases that do
  (1, 2, 5) are verified against hand-computed expectations on fixture
  logs.
- Browser verification of each UI change via the local server + screenshot
  review, as done for all prior dashboard work.
