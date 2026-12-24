# Architect review: file-layout measurement (2026-12-03)

Review of the measurement plan in doc 15 §4.4, before building it. Key code claims spot-checked by the main session (single-booth click uses `lookup/` in `pollingPlaceCardDrawer.tsx:84`; map URL adds `s=Date.now()` at `OpenLayersMap.tsx:375`; points round-tripped through `writeFeaturesObject` at `:270`; `hitTolerance: 5` at `:341`; `extras` only declared in `pollingPlacesInterfaces.ts:66`). Decisions taken on it are in doc 15 (round 60).

## Verdict
The plan is sound but has three gaps that could pick the wrong layout: it doesn't time the single-booth click, it doesn't say where the 20-id clicks happen, and it doesn't settle whether `extras` goes in the site's files. It can shrink by working out compression on paper and using one client adapter for layouts 3-5.

## Missing
- **Single-booth click** goes through `lookup/` by name, premises and state, not `?ids=`. Layout 1 needs recorded `lookup/` responses; "first click" becomes two scenarios.
- **20-id clicks:** the click takes everything within 5 px. Zoomed out, 20 ids can span many tiles; in a city, one. Time both.
- **Rural nearby search:** today 15 booths within 50 km, or 1,000 km if none (`filters.py:59-64`). Client-side, that's 15 card lookups over many tiles. Add one rural point; city nearby behaves like a cluster click.

## Can be cut
- Warm cache and repeat visits (today's map URL is never cached; the points file changes every few minutes on election day; the bundle is the same for every layout).
- Embed mode (same bundle and files).
- Election-day CDN churn (affects publish writes, not browser load time).
- "Bundle size per route" is one number: no route code-splitting (`vite.config.ts:24-29`). Take it from `vite build`, gzip and brotli.
- Most of the compression matrix: compute gzip-6, brotli-5 and brotli-11 bytes per file and convert to transfer time; one browser check run.

## Harness: the real app, on a throwaway branch
CPU time decides it: the app parses the points file into OpenLayers features, writes them back to GeoJSON and puts them in Redux (`OpenLayersMap.tsx:267-271`, `appSlice.ts:90`). Under 4x CPU slowdown that's a big part of layout 2's cost, which a stand-in page would miss.
- `src/app/services/pollingPlaces.ts`: replace `getPollingPlaceByIdsLookup`, `getPollingPlaceByUniqueDetailsLookup` and `getPollingPlaceByLatLonLookup` with `queryFn`s returning the same `IPollingPlace` shape. Layout 2 reads cards from the points data in the store; layouts 3-5 share one adapter (read each point's file key, fetch unique keys, pick the booths). Components unchanged.
- `OpenLayersMap.tsx:375`: point at the layout's points file (transform if short keys).
- One build per layout via `VITE_API_BASE_URL` (`src/app/utils.ts:28`).
- `performance.mark()`s: points data ready (`:261`), first map `rendercomplete`, `onClickMap` (`:325`), card list or drawer rendered. Expose the map on `window` so Playwright clicks a computed pixel.
- Layout 1: the unmodified build against a static server that maps query strings to files. Don't use Playwright `page.route` + `fulfill` for timed requests (skips throttling).
- The branch is never merged (§8a: no runtime flags or dual paths in the product). It doubles as a rough prototype of part B's data layer.

## Synthetic data
- Booths from the public AEC CSV, as `points_coordinate_precision.py` does. The fixture has 6,966 booths; the database had 6,744 active (114 overseas): match or explain.
- Content matters more than length for compression: build text from English word lists and sentence templates, lengths sampled between the percentiles in `booth_stats_federal_2025.csv`. Never use real submissions.
- Noms: 792 stalls are `{nothing}` alone; for the rest draw the key count from the per-stall distribution (single-key non-nothing = 702), pick keys without replacement weighted by remaining marginals, `run_out` only with 2+ keys. 1,119 `free_text`, 1,352 names, 1,370 descriptions, 1,336 opening hours, 502 websites.
- Not in the stats (stall share by state, key co-occurrence, link to `chance_of_sausage`): state the assumption.
- Site files must carry: points fields (`id`, `noms`, `name`, `premises`, `state`, `ec_id`), `address`, `divisions`, `entrance_desc`, `booth_info`, `wheelchair_access`, `chance_of_sausage`, `has_approved_subs`, and from the stall full `noms`, `name`, `description`, `opening_hours`, `website`. Needn't carry: `stall.source`, `stall.polling_place`, `stall.deleted`, `favourited`, `extra_info`, `first_report`, `latest_report`, booth `opening_hours`, `wheelchair_access_description`, `facility_type` (no reads found in `public-redesign/src/features`; UNVERIFIED that they're truly unused). `extras` is never read by the public UI.
- Layout 1 keeps today's exact shape.

## Method
- CDP `Network.emulateNetworkConditions` + `Emulation.setCPUThrottlingRate(4)`, with Lighthouse's browser-side figures (about 562.5 ms latency, 1,475 kbps down, 675 kbps up; UNVERIFIED from memory). CDP adds latency per request, not per round trip, and doesn't model slow start, so fan-out (layout 4) looks better than it is: say so, and check against a simple estimate (round trips × RTT + bytes ÷ throughput).
- Server: reuse `project_cache/bench/nginx-static.conf` (h2, TLS, gzip) plus query-string mapping; for stored brotli, something that serves `.br` files. Immutable cache headers, fresh browser context per run, block Mapbox, Sentry and GA.
- Record user-timing marks, Resource Timing per request (`transferSize`, `encodedBodySize`, `responseEnd`), long tasks, optionally heap for layout 2.
- Variance: doc 08 saw outliers up to 80 s and a reversed result between passes. 15+ runs per scenario per layout, interleaved in random order, median and IQR, bootstrap CI on the median difference from layout 1. Fix the tolerance before running.

## Risks
Per-request throttling bias; unrealistic text changing compression; the tile zoom or chunk ordering for layouts 3 and 5 (fix once with a reason; Hilbert-ordered chunks make 5 an adaptive 3); layout 1 recordings drifting from Django's real shape (diff one against a local-stack response); sandbox CPU vs a phone (only comparisons are meaningful); whether Cloudflare passes stored brotli-11 through unchanged (UNVERIFIED; a local server can't answer).

## Smallest version that still decides
Real app on a throwaway branch with one adapter. Scenarios: first map; 20-id click zoomed out; 20-id click in a city; single-booth click; optionally rural nearby. 15 interleaved runs each. Compression from byte sizes plus one browser check. JS size from the build output.

## Reuse and security
Start from `project_cache/bench/` (`browser_bench.mjs`, `generate_static.py`, `nginx-static.conf`) and `project_cache/aws/make_testdata.py`; the data generation is new. Generate everything synthetically and never record "today's" responses from production or staging (they contain `stall.source` emails and URLs). Don't commit generated data.
