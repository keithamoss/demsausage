# 15. Serverless public site: consolidated design

Status: design agreed with the maintainer over many rounds of questions (2026-11-30 to 2026-12-03; decision log in section 15). Nothing is built. The platform is decided (Hybrid 1, round 56).

This file is the single source of truth for the serverless public site. It **supersedes** the overlapping parts of [08](08-static-public-site.md) (read path), [09](09-serverless-public-write-path.md) (write path), [13](13-background-jobs-and-publishing.md) (publisher) and [14](14-map-image-rendering.md) (map images). Those files still hold the background research. Where they disagree with this file, this file wins. Section 12 lists the main things superseded.

## 1. Summary
- **NSW 2027 scope is reads first (round 42).** Given about a day a week of maintainer time, the NSW plan is the static read path (parts A, B and the read-side infrastructure, section 9). Django keeps handling stall submit and edit, with its endpoints fixed in part A. The serverless write path (part C) is a **stretch goal**: built for NSW only if the work is ahead of schedule, otherwise first after NSW. So during an NSW outage the map and every read keep working, but submissions and edits fail until Django is back. The rest of this document describes the full design. **Bringing the write path back into NSW scope stays open**: the go/no-go happens **once parts A and B are merged**.
- During an election, the **whole public site keeps working with Django, Postgres, Redis and the RQ worker all down**: the site itself, every read, and stall submit, edit, token read and opt-out. Admin is down during an outage. Postgres stays closed to everything except an IP allowlist.
- **Reads** come from versioned, immutable files in object storage behind a CDN. A short-cached `data/elections.json` names each election's current version.
- **Writes** go to small serverless functions, which store the stall in a serverless key-value store and put it on a queue. Django ingests from the queue into Postgres when it is up. Admins triage in Postgres as today.
- **Publishing** stays in Django. For NSW 2027 the existing RQ job calls a new, trigger-agnostic `publish_election()`; doc 13's Postgres publisher replaces only the trigger afterwards.
- **Target:** live by late January 2027, about two months before NSW polling day (27 March 2027).
- **Platform: Hybrid 1** (round 56): Cloudflare stays in front; CloudFront, S3, Python Lambdas, API Gateway, DynamoDB and SQS on AWS behind it (section 7).

## 2. Goals and constraints

| Topic | Decision |
|---|---|
| Survives an outage | Full design: everything public. **NSW baseline: every read**; submit and edit need Django (round 42). Admin is down. While Django is down the map stays at its last published version; submissions queue durably and the map catches up when Django returns. |
| Deadline | NSW state election, 27 March 2027. Switchover by late January 2027. |
| Budget | At most US$5/month idle and US$30/month in an election month. A Raspberry Pi between elections is deferred to the post-NSW list (revisit if idle costs rise). |
| Database | Postgres only accepts allowlisted IPs. Nothing serverless may need an open database. |
| Data residency | Australia preferred, flexible where a service isn't offered there. |
| Freshness | Ideally 5-15 s from an approval to it being public; 30-60 s acceptable if much simpler or cheaper. |
| No cache misses | No user ever sees a missing or partial file. The previous version is served until the next is fully written. |
| External API users | Keep `/api/0.1` URLs and response shapes working, ideally. Breaking them with notice is acceptable if necessary. No new documented open-data feed. |

## 3. Architecture

```
Browser ─► CDN ─┬─ site (HTML, JS)        ─► object storage
                ├─ /data/*                 ─► object storage (versioned, immutable; elections.json ~5 s cache)
                ├─ /api/0.1/<fixed reads>  ─► rewritten to static files in storage
                ├─ /api/0.1/<query reads>  ─► read function over storage (only if logs show it's needed)
                ├─ /api/0.1/stalls*, opt-out ─► write functions ─► key-value store + queue
                └─ admin, other /api       ─► Django on the VM

Queue ─► Django ingest (pull from the VM, or a push function; section 7.2) ─► Postgres ─► admin triage
Django (RQ job) ─► publish_election() ─► object storage
Notifier function ─► submitter confirmation email
Django after ingest ─► Discord ping with the pending count
```

## 4. Read path

### 4.1 Published layout
- Per election, under a version folder: the points file, booth detail objects (per-booth or tiles, see 4.4), lookups, approved-stall lookups, stats, and the national map image.
- **`data/elections.json` is the manifest.** Each election's entry carries its current data version and file paths. It is fetched first, as the elections list already is today. It is not called `manifest.json` because `public-redesign/public/manifest.json` is the PWA web app manifest.
- **Publishing order:** write the full new version, then rewrite `elections.json` last (to a temporary key, then into place). Readers always get a complete set.
- **Each election entry in `elections.json` also carries:** its current data version and the URLs of its points file, card files and stats; the current national map image URL (content-hashed); a **submissions-open flag** derived from the election day; and the **published-at time** (so the site can show "updated 2 min ago"). The flag is advisory, for the form's wording: the functions enforce the rules themselves. Because it changes at a date boundary rather than on a data change, `elections.json` is also rewritten at local midnight on the relevant days.
- **Coordinates in the site's points file are rounded to 6 decimal places** (about 10 cm). Measured on the Federal 2025 fixture (6,966 booths, today's six properties, synthetic noms on 35% of booths; `experiments/points_coordinate_precision.py`):

  | Coordinates | Raw | gzip-6 | brotli-5 | brotli-11 |
  |---|---|---|---|---|
  | As stored (2 to 15 decimals in the source) | 1,901 KB | 267 KB | 232 KB | 194 KB |
  | 6 decimals | 1,851 KB | 235 KB | 205 KB | 165 KB |
  | 5 decimals | 1,841 KB | 228 KB | 199 KB | 158 KB |

  Six decimals gives most of the saving (about 12-15% compressed); five saves only about 3% more.
- **Card files are addressed from the points file:** each point carries its card file's content hash, and the browser fetches `/cards/{hash}.json` (or the equivalent tile) directly, with no separate index.
- **Caching:** versioned files are immutable and cached indefinitely. `elections.json` is cached about 5 s at the CDN and in browsers, and the CDN **serves a stale copy if storage is briefly unreachable** (`stale-if-error`, plus `stale-while-revalidate`), so a storage blip never breaks the site. No purge calls. Freshness is the build time (about 6 s for a federal election) plus up to 5 s.
- **Takedowns:** removing a stall publishes a new version; older versions that still contain it age out under the normal rule (no purge). Accepted: they're reachable only by tabs already on them or by guessing URLs.
- **No versioning or deletion protection on the data bucket:** everything in it can be republished from Postgres with "republish all".
- **Versions kept: by age and count.** A version is deleted only once it is **over 24 hours old and not among the last 5**. The last 5 allow rollback by pointing `elections.json` at an earlier one; the 24 hours protect open tabs. An open map doesn't refresh itself, so a tab opened at 10:00 on v42 still asks for v42's booth or tile files when someone clicks at 10:20, by which time election-night publishing may be at v150.
- **Content-hashed files.** Booth or tile files are named by a hash of their contents and shared between versions; each version is an index of the files it uses. A publish writes only the files that changed, which also cuts write costs a lot. A file is deleted only when no kept version refers to it.
- **`stall.source` is not published (round 54).** The maintainer's check (`experiments/source_summary.sql`, counts only) found 89 distinct values containing `@` (230 stalls) and 365 URLs or domains (479 stalls), alongside fixed labels. The public site never displays it. So it is left out of every published file, including the `/api/0.1` compatibility copies, and stays in Postgres and admin.
- **A second file for card details is expected.** Today's points file holds only `id`, `noms`, `name`, `premises`, `state` and `ec_id` (`serializers.py:777-783`, about 290 KB gzipped for 6,630 booths), while the card (`pollingPlaceCard.tsx`) also needs `address`, `booth_info`, `entrance_desc`, `divisions`, the wheelchair fields and the stall's name, description, opening hours and noms, several of them free text.
- **Data attribution** for electoral commission data stays as today, as a note on the site; the published files carry none.
- **Hidden and test elections are never published.** (There is no admin preview of hidden elections today; the public site only loads `elections/public/`.) Note `elections/public/` currently includes non-hidden *test* elections, so the compat copy drops them: a small shape change.
- **Card fields** must include everything the UI reads, not only the list above: also `chance_of_sausage` (`pollingPlaceCard.tsx:252`) and `has_approved_subs` (add-stall owner form, `stallOwnerForm.tsx:148`, today only from `lookup/`). The publisher computes `has_approved_subs` with one annotated `Exists`, not today's per-booth history query.
- **Upcoming elections:** today `elections/upcoming/` returns *hidden* elections due within 12 weeks (`election_views.py:91-102`), shown by the upcoming-elections panel (`upcomingElections.tsx`) and the add-stall "no live election" screen. Publish a small upcoming file with only their public details (id, name, date, jurisdiction; the panel uses `id`, `upcomingElections.tsx:74`), plus a compat copy at `/api/0.1/elections/upcoming/`. No booth data for hidden elections. Today's view has **no lower date bound** (`election_views.py:96-98`), so it also returns every past hidden election, and its full shape includes `geom`, `is_hidden` and `is_test`; the published version adds a lower bound and keeps details only, so the compat copy is not byte-identical (see section 10).
- **Public fields:** the `/api/0.1` compatibility copies carry exactly what today's public API returns (minus `stall.source`, round 54). The site's own files carry only what the UI reads, leaving out `extras`, `facility_type` and the other unread fields (round 60, 4.4).
- **The site's points file is separate from the external one.** The site gets an optimised file (for example shorter keys, rounded coordinates, references to the content-hashed card files); external users get today's exact `/api/0.1/map/` shape from a separate copy.

### 4.2 Client behaviour
- **Open tabs and embeds update only on reload** for NSW: no polling and no re-check on interaction (how tabs should refresh is decided after NSW).
- **If a file of the tab's version has been pruned** (a tab open across about a day while that booth changed), the card shows a message asking the user to reload the page. No automatic refetch.
- **If `elections.json` can't be loaded**, the site uses today's error handling for a failed API call.
- **Deep links:** known app route shapes get `index.html` (200), and the app shows its own "not found" for bad names; any other unknown path gets a real 404.
- **Same-origin data paths:** the site always fetches `/data/...` from its own host, and each environment (Vite dev server, staging CDN, production CDN) serves it there, so one build works everywhere with no per-environment data URL.
- Nearby search is computed in the browser from the points file.
- `/by_ids/` is capped at **20** ids today, matching the map click (`OpenLayersMap.tsx:360` takes `features.slice(0, 20)`, silently dropping the rest). **The cap stays at 20** (round 70, reversing round 62): a 50-booth click measured ~1.5 s when it comes before the cards have loaded, against today's ~1.15 s (4.4.1).
- Stall permalinks resolve **approved stalls only**, by ULID. **Old numeric stall permalinks break**, including for past elections; no numeric lookup is published.
- **ULIDs arrive in part A, not part C** (round 66): a ULID column on stalls, backfilled for existing stalls, Django's emails switched to ULID permalinks (`mailgun.py:185-301`), and an approved-stall ULID lookup published. Otherwise every NSW email in the reads-first baseline would carry a numeric permalink that the site can no longer resolve (`stall_lookup/` returns 410). Part C reuses the same ids.
- Booth ids stay as today's numeric ids. **No redirects** when the Booth/Venue model (doc 02) changes them: old booth permalinks and shared `/by_ids/` links may break then.
- No live updates: an open map gets new data on reload, as today.
- Mapbox address search stays a direct browser call.
- When a submit or edit fails, the form shows an error, as today.
- Offline support (a service worker caching the app shell and the last points file) is wanted **after NSW**.

### 4.3 External API compatibility
- **Retired `/api/0.1` routes** (neither rewritten to files nor forwarded to Django) return **410 Gone** with a short JSON body naming the replacement, or saying the route is retired, and the contact address **help@democracysausage.org** (round 59). **The 410 body is the only notice** to outside users (round 59, replacing round 47's emails and site note): the logs found no contactable outside callers.
- **Published stats keep today's exact `/elections/{id}/stats/` shape**, for the current charts and any external users.
- Fixed-shape reads (`map`, `export`, `elections/public`, `upcoming`, stats, map images) are published as static files at, or rewritten from, the existing URLs. `/api/0.1/elections/public/` is served from a copy in today's exact shape, without the version fields.
- **CORS: our own domains only**, matching today. Django allows only the origins in `ALLOWED_HOSTS_AND_WHITELIST` (`settings.py:42`), and the memcached-served responses send no CORS headers (`nginx-prod/nginx/django_memcached.conf`). Server-side callers aren't affected by CORS.
- **Embeds use the same files and bundle as the main site**, sharing its cache.
- **Embeds: anyone may embed** the map (`?embed=1`), as today. No `frame-ancestors` restriction; embedding sites are tracked through the referrer analysis, not blocked.
- **Query reads (`nearby`, `lookup`, `search`, `stall_lookup`) get no read function (round 58).** They return the 410 message to the public and stay on the admin host behind login. The one outside caller (below) is retired along with them.
- **Log analysis results (2026-12-03),** from nginx logs covering 30 Dec 2022 to 29 Nov 2026 (`log_analysis/serverless_api_usage.py`; reports kept by the maintainer, not committed):
  - **No other website calls the data API.** Requests with another site's referrer only ever fetch map images. Embeds load the `?embed` page (69K page loads in Federal 2025) and then call the API as the site itself.
  - **The map image routes are used widely by link previews** (Facebook, Twitter, Slack, Teams, Yammer, SharePoint, Outlook, Google): `current_map_image/` (up to 43K a period), `map_image/` and `map_image/{id}/`. All three keep working (4.5).
  - **"Monibot" is the maintainer's Cronitor check** (confirmed round 58): every 5 minutes since early 2025 it calls `lookup/?election_id=42&format=json&name=Quilpie&premises=Quilpie_State_College&state=QLD` and `current_map_image/`. At the switchover the lookup check is replaced by the `elections.json` check (8) and the map image check stays.
  - **One unidentified script calls `polling_places/search/`** with no referrer: an empty user agent from 2023 to mid-2025 (60K in Federal 2025), then `node` from Tasmania 2025 (155K in Victoria 2026, 6K in SA 2026), from AWS Sydney addresses. It only ever sends `?polling_place_names=<every booth in one electorate>&election_id=`, so it's probably a per-electorate site such as a how-to-vote guide. It's the only sustained third-party use of a query route. **Retired with the 410 message** (round 58); found with `log_analysis/identify_callers.sh`.
  - **`elections/upcoming/` has no outside callers** (583 calls in Federal 2025, all but 2 from the site), so its compatibility copy only needs the election details.
  - Requests with no referrer but normal browser user agents on `map/` and `elections/public/` (about 5% in Federal 2025) are the site's own visitors with referrers stripped, not outside callers.
  - **The map-click lookup often hits the 20-id cap:** in Federal 2025, 14,486 of 38,245 `?ids=` requests asked for 16-20 ids. Relevant to the card-file layout (4.4).
  - **Bot storms reach the origin today:** 29 May 2026 had 129,934 page loads from 390 clients. Once reads are static files, Cloudflare's cache absorbs these, so the one rate-limit rule stays on writes (round 59).
  - **Logs are kept forever** today: one uncompressed file per period, split by hand (11 May 2025).

### 4.4 Tiles vs a fuller points file
- Per-booth fan-out (up to 20 requests per cluster click or nearby search) is not the default.
- Measure all three: a light points file with **spatial tiles**, a light points file with **per-booth files**, and a **fuller points file** carrying every card field. A second file is expected to win (4.1), but the measurement confirms it.
- **Decided by measured load time:** first map plus first click, on Federal 2025 booths with synthetic stalls matching real distributions (`experiments/booth_stats.sql`).
- **Real distributions received (2026-12-03),** in [`experiments/booth_stats_federal_2025.csv`](experiments/booth_stats_federal_2025.csv). What the synthetic data must reflect:
  - 6,744 active booths; **3,628 (54%) have a stall record**, more than the 35% the precision test assumed. Every stall record has noms; most are noms-only (only 1,352 have a name and 1,370 a description), so most cards are small. 792 stalls are "nothing" (a red cross).
  - Noms keys per stall: mostly 1-3 (1,494 / 915 / 580), tailing off to 8. `bbq` 2,698, `cake` 1,542, `free_text` 1,119 (median 24 characters, p99 214).
  - Long tails are rare but real: stall description median 82 characters, p99 603, max 910.
  - Booth `extras` (six AEC fields on every booth, about 135 characters of JSON each, published today as `extras_*`) and `entrance_desc` (median 59) are the biggest per-booth text. Together they are roughly 1.3 MB raw across the election, so they belong in card files, not the points file.
  - Booth `opening_hours` and `wheelchair_access_description` are always empty. `opening_hours` can be left out of the files; `wheelchair_access_description` must stay (as `""`), because `pollingPlaceCard.tsx:422` reads its `.length` and the card crashes without it (found by the measurement, 2026-12-03). 96% of booths have one division.
  - `chance_of_sausage` is set on 4,568 booths (0-4, plus null). It's a candidate for the points file if the map styles by it.
- **Plan after the architect review** ([`experiments/layout-measurement-review.md`](experiments/layout-measurement-review.md), round 60):
  - **Harness: the real `public-redesign` app on a throwaway branch, never merged.** One build per layout; the RTK Query lookups in `src/app/services/pollingPlaces.ts` swapped for `queryFn`s returning today's `IPollingPlace` shape (layout 2 reads from the points data, layouts 3-5 share one adapter); components unchanged. Layout 1 is the unmodified build against a static server that maps today's query strings to recorded files. `performance.mark()`s for points ready, first map render, click and card rendered.
  - **Scenarios:** first map; a **single-booth click** (today's `lookup/` path); a **20-booth click in a city** (a fixed Sydney view) and **zoomed out** (a fixed state-wide view), plus a **50-booth zoomed-out click** on the new layouts to pick the raised cap (round 62); a **rural nearby search** (15 booths, today's 50 km then 1,000 km fallback, done client-side).
  - **Cut:** warm cache and repeat visits, embed mode, election-day CDN churn. Bundle size is one number from `vite build` (no route splitting).
  - **Site files leave out `extras` and `facility_type`** (never read by the public UI); they stay in the `/api/0.1` compatibility copies. Also left out: `stall.source`, `polling_place`, `deleted`, `favourited`, `extra_info`, `first_report`, `latest_report`, booth `opening_hours`. **Kept:** `wheelchair_access_description` (the card reads it; see above).
  - **Compression: both** worked out from byte sizes (gzip-6, brotli-5, brotli-11) **and** the full browser matrix for every layout.
  - **Method:** CDP network and 4x CPU throttling with Lighthouse's browser-side figures, nginx with HTTP/2 and TLS (reusing `project_cache/bench/`), fresh context per run, Mapbox, Sentry and GA blocked. 15+ runs per scenario per layout, interleaved in random order; median, IQR and a bootstrap CI on the difference from today. CDP's per-request latency flatters fan-out, so per-booth results are checked against a round-trip estimate.
  - **Pass mark, fixed before running:** the median difference from today is within **5% or 100 ms, whichever is larger**, at 95% confidence.
  - **Synthetic text** from word lists and sentence templates (content drives compression), lengths from the stats; noms drawn to match the real marginals. Nothing recorded from production or staging; generated data not committed.
- **The site's own JavaScript bundle is measured too** (size per route), since the shell drives first-load time and cost as much as the data files.
- **Layouts compared:** today's setup (reproduced as recorded responses: the `/map/` GeoJSON plus per-click lookup responses, generated from the same data and served statically); a fuller points file; a light points file with spatial tiles; with **per-booth** card files; and with **fixed-size spatial chunks** of about 100 booths.
- **Benchmark profile:** slow 4G on a mid-range phone (Lighthouse mobile defaults: about 1.6 Mbps, 150 ms round trip, 4x CPU slowdown), Playwright against a local static server.
- **Pass mark:** no slower than today's setup on first map and first click (tolerance in the plan above). No fixed time budget.
- **Compression** is measured in the same run: on-the-fly CDN compression vs pre-compressed brotli. Pre-compressed objects are served as stored, so non-brotli clients (IE11, old WebViews, curl without `--compressed`, Python `requests` without `brotli`, older libraries used by external API users) would need fallbacks.

#### 4.4.1 Measurement results (2026-12-03)
The harness and raw timings were deleted once the layout was decided (round 70). They're in git history at commit `0fd881b2`, under `docs/modernisation/experiments/layout_measurement/` (`results/main-summary.txt`, `results/enc-summary.txt`). 510 runs, no errors: 15 interleaved rounds of every layout × scenario, plus 15 rounds of first map under each encoding.

**What changed from the plan while building it:**
- **The points data is real**, at the maintainer's suggestion: the public Federal 2025 map file (`/api/0.1/map/?election_id=58`, no personal data, one read request). Ids, positions, names, premises, state and noms are real. Card text (addresses, entrance text, stall name, description, hours, website, free_text wording) stays synthetic. Neither file is committed.
- **Today is served as the live site serves it.** The live map file is **341 KB gzip**: never brotli, not cached by Cloudflare (`cf-cache-status: DYNAMIC`). The harness serves it as gzip level 1 (321 KB).
- **Today's server time is included.** It was measured on the live site with read-only requests, as each endpoint's TTFB minus the uncached map request's TTFB: lookup ~115 ms, 20-id search ~135 ms, nearby ~160 ms (rural fallback ~265 ms). The 50-id search uses the 20-id figure, which slightly favours today, as does a quiet-day sample.
- **Harness:** a throwaway copy of `public-redesign` with an overlay (`overlay/apply.mjs`), not a branch. A Node HTTP/2 TLS server (`server.mjs`) replaces nginx. Throttling is Lighthouse-like: 562.5 ms added latency per request, 1,475/675 kbps, 4x CPU. The viewport is 412×823. The city view is Sydney at zoom 10, because zoom 11 never puts 20 booths under one click.
- **Found on the way:** the booth card reads `wheelchair_access_description` (4.4, above).

**First map (points ready), median, vs today's 8.2–8.3 s:**

| Layout | Data on the wire | Difference | Pass? |
|---|---|---|---|
| Today (live gzip) | 314 KB | — | — |
| Fuller points file, br-11 | 620 KB | **+1.8 to +2.1 s** | fail |
| Light points + card files (tiles, per-booth, chunks), br-11 | 187–193 KB | **−0.6 to −0.75 s** | pass |

**Click to card shown, median, vs today:**

| Scenario | Today | Fuller | Tiles (z11) | Per-booth | Chunks (100) |
|---|---|---|---|---|---|
| Single booth | 818 ms | −584 pass | +59 fail* | **−10 pass** | +50 fail* |
| 20 booths, city | 928 ms | −625 pass | +233 fail | +242 fail | +161 fail |
| 20 booths, state-wide | 967 ms | −655 pass | +204 fail | +155 fail | +281 fail |
| 50 booths, state-wide (vs today at 50) | 1,154 ms | −663 pass | +364 fail | +450 fail | +342 fail |
| Rural nearby (1,000 km fallback) | 946 ms | −533 pass | +94 fail* | +108 fail | +158 fail |

\* The median is inside 100 ms, but the 95% interval's upper end isn't.

**Encodings (first map only):** relative to today's live 8.29 s, today's own file sent as br-11 would take 7.66 s, and as gzip-6 8.03 s. Light points as br-11 take 7.68 s, br-5 7.79 s, gzip-6 7.94 s. The fuller file takes 10.2 s at br-11 and 11.2 s at gzip-6. Brotli-11 is worth 0.1–0.25 s over br-5 or gzip on the light file.

**Reading it:**
- **No layout passes both tests.** The fuller file wins every click by about 0.6 s but loses about 2 s up front, for 430 KB of card text. The light layouts win first map by 0.6–0.75 s but lose 0.1–0.45 s on multi-booth clicks: a click costs one extra round trip plus card bytes, where today pays one round trip for a small response.
- **Among the light layouts**, per-booth is best for single clicks and worst at 50 (50 requests). Chunks and tiles are similar. None passes 20-booth clicks.
- **A cheap win that's independent of the layout:** the live map file is uncached gzip. Sending the same bytes as cached br-11 would make first map ~0.6 s faster today.
- **Untested candidate that should pass both:** light points first, then load the cards in the background once the map is drawn (all cards, ~430 KB br-11, or the chunks covering the view). First map keeps the light layouts' win. A click after the background load finishes behaves like the fuller file (~0.3 s). A click before it finishes is no worse than the light layouts. **Not measured yet: the maintainer decides whether to run it** (about an hour).
- **Raised cap:** at 50 booths, the fuller file (and so the background-load candidate, once loaded) is 0.5 s, against today's 1.15 s. The light layouts without background loading are 1.5–1.6 s.

**Background loading (225 more runs, 15 rounds, same method; `results/bg-summary.txt`).** Two variants of light points plus chunks: **bg-all** loads one file holding every card (530 KB br-11), and **bg-view** loads the chunks covering the visible map. Both start once the points are drawn. The test clicks about 1.5 s later, so it's close to a worst case.

| Click | Today | bg-all | bg-view |
|---|---|---|---|
| Single booth | 810 ms | +102, fail | **−585, pass** (loaded before the click 15/15) |
| 20 booths, city | 902 ms | +204, fail | **−596, pass** (loaded 15/15) |
| 20 booths, state-wide | 918 ms | +311, fail | **−521, pass** (37 chunks, 345 KB, still loading; the click shares the in-flight requests) |
| 50 booths, state-wide | 1,153 ms | +392, fail | **−572, pass** |
| Rural nearby | 916 ms | +250, fail | +78 (interval +40 to +109): **narrow fail** (the nearest booths are outside the view's chunks, so it fetches two more) |

First map is unchanged by either: about 7.45 s, against today's 8.2 s.

- **bg-all never finished before the click.** Its single 530 KB file hogs the connection, so clicks wait behind it. It's worse than no background loading.
- **bg-view passes every map click, and is 0.5–0.6 s faster than today even mid-load.** It also passes first map. Its only miss is rural nearby, by under 10 ms at the edge of the interval. Expected fix: also prefetch the chunks around the user's location, or the next ring of chunks.
- **Result: bg-view is the layout** (round 69: decided from the results). That is light points (`cf` key per booth), card files in Hilbert chunks of about 100 booths, the chunks in view loaded in the background once the map is drawn, and on-demand chunk fetches otherwise. The fuller points file and bg-all are dropped. The cap stays at 20 (round 70).

### 4.5 Map images and share cards
- **Share cards are per election only.** No per-booth or edge-rendered HTML. The maintainer's concern: a rich card answers the question without a click-through. **The per-election share card** is a static `index.html` per election route with that election's title and map image (no edge code); it **slips to after NSW** if time is short; the map image itself stays for NSW.
- **National map image per election** for NSW, written to storage at a stable URL. The old `/api/0.1/map_image/` and `current_map_image/` routes are rewritten to it.
- **Per-electorate images later** (after NSW), for the embed builder and social sharing. Per-booth images are dropped.
- **If a render fails, the election's last good image stays.** Before an election's first successful render (a new election), its image URL serves a **branded fallback card**: the site's logo and the election name (for example "NSW 2027") drawn by Pillow on a plain background, written when the election is created (round 65). This replaces today's fixed 2019 federal PNG (doc 13 defect 6).
- **Three failed renders in a row for one election raise a Discord alarm** (round 65); single failures only go to Sentry.
- Selenium stays for NSW, in its own job (5.2). Doc 14's Pillow render comes after NSW.

### 4.6 OpenFreeMap evaluation (2026-12-03)
Rounds 74, 75 and 90. Scripts, raw timings and the summary are in [`experiments/openfreemap/`](experiments/openfreemap/) (`results/summary.txt`). The timing runs used the layout measurement harness, which is now deleted; to rerun them, restore it from commit `0fd881b2`. **Not decided here:** the maintainer judges the look. **Follow-up:** OpenFreeMap as a post-NSW fallback base map alongside Mapbox, possibly with a toggle: [doc 17](17-openfreemap-fallback-basemap.md) (round 100).

**Method:**
- **Today's look:** 10 read-only page views of the live site (5 views × phone 412×823 and desktop 1280×800). GA, GTM and Sentry were blocked. The only non-GET requests were Cloudflare's challenge beacons. Views: Sydney CBD z15, Greater Sydney z10, Dubbo z13, NSW z6, Australia z4.
- **OFM build:** a copy of the harness app with OFM's Positron style, recoloured toward today's grey (`recolour.py`). The base map is drawn by `ol-mapbox-style` (`MapboxVectorLayer`, `apply.mjs`). `ol-mapbox-style@12.0.0` is the newest that types against ol 8.1. The OpenFreeMap / OpenMapTiles / OpenStreetMap attribution comes from the tile source.
- **Timing:** the §4.4.1 harness (same throttling, phone viewport, Sydney z11, `bgview` layout). `run.mjs` now takes `PORT`, `ALLOW` (hosts let through, here `tiles.openfreemap.org`) and `BASEMAP=1`. `BASEMAP=1` records the first OpenLayers `rendercomplete` after the base layer has loaded tiles. 10 interleaved rounds against the build with no base map, then 10 against the OFM build. 40 runs, no errors.

**Bundle:** the vendor chunk grows by **+43.9 KB gzip-6 / +36 KB br-11** (541 → 585 KB gzip). The index chunk is unchanged.

**Timings (median, vs today's points-ready of 8,180 ms with no base map; the pass mark is +409 ms):**

| Measure | Median | vs today | Pass? |
|---|---|---|---|
| bgview, no base map: points ready | 7,463 ms | −717 (−781 to −659) | pass |
| **bgview + OFM: points ready** | 7,695 ms | **−485 (−528 to −398)** | **pass** |
| today's layout + OFM: points ready | 8,662 ms | +482 (+413 to +560) | fail |
| **bgview + OFM: base map rendercomplete** | 12,034 ms | +3,854 (+3,779 to +3,931) | see below |

- **OFM costs bgview about 0.23 s of its points-ready win** (bundle size, and tiles sharing the throttled connection). bgview with OFM still beats today's points-ready by about 0.5 s.
- **The base map finishes about 4.3 s after the points.** A single-run timeline (`timeline.cjs`) shows a serial chain. The JS finishes at 4.4 s. Then come the style (5.6–6.2 s), the TileJSON and sprite (6.2–8.1 s), and the tiles (8.1–11.3 s). The tiles are six z10 tiles, about 440 KB, the largest 166 KB, sharing 1.47 Mbps with the points file and card chunks. A load moves about 1.37 MB with OFM, against 0.74 MB without a base map.
- **Today's Mapbox base map can't be timed in the harness.** There's no token, and production tiles mustn't be recorded. Instead, live Mapbox raster tiles per view (count and KB, phone / desktop): Sydney CBD 4 / 445 and 6 / 661; Greater Sydney 6 / 482 and 8 / 679; Dubbo 4 / 167 and 8 / 239; NSW 4 / 194 and 8 / 262; Australia 6 / 364 and 12 / 619. That's the same order of bytes as OFM's ~440 KB at the harness view. So today's base map plausibly also arrives seconds after the points under this throttling, but **that's an inference, not a measurement**.

**Verdict against round 74's mark:** **pass on first map (points ready)**, by about 0.5 s with bgview. **Base map included, there's no like-for-like comparison.** OFM's base map completes at about 12.0 s, while today's Mapbox time is unmeasured, with similar tile bytes.

**Screenshots** (side by side, today on the left, OFM on the right) were sent to the maintainer for judging. They aren't committed. Differences seen: Mapbox has hill shading and more town labels at z10. OFM shows state and local government boundaries and labels water bodies more. Colours and roads are close.

**Limits:**
- OFM tiles came over the real internet, through the session proxy from a US container, on top of the CDP throttling. That adds noise compared with Australian users.
- The recolour is approximate.
- **Fonts:** `ol-mapbox-style` fetches Noto Sans CSS from `cdn.jsdelivr.net`. The harness blocked it, so labels used a fallback font and the font download isn't in the timings. Before shipping, labels should use a self-hosted or system font (`webfonts` option), which would also avoid a new third-party origin.
- **Untested speed-ups:** bundling the style instead of fetching it, and a `preconnect` to `tiles.openfreemap.org`. Each could save about one round trip (~0.6 s throttled) off the base map.
- **Collapsed attribution:** the OFM build shows attribution behind OpenLayers' "i" button, whereas today shows "© Mapbox © OpenStreetMap contributors" expanded. The licence terms may want it expanded.

**Terms (read 2026-12-03 from openfreemap.org, its terms page and quick start):**
- **Usage:** free, with no limits on map views or requests, no keys and no registration. Commercial use is allowed. The only numeric limits are on offline downloads, which we don't do. Automated data collection is otherwise not allowed.
- **No guarantees:** provided as-is with no SLA; it "may discontinue it at any time without notice", with changes announced on X and Bluesky. It's run by one person's company (Hyperknot Software Kft., Hungary) and funded by donations.
- **Attribution:** "© OpenMapTiles" and "Data from OpenStreetMap" are required, each linked; "OpenFreeMap" is optional. The terms don't say whether a collapsed attribution is acceptable, so show it in full.
- **Vector only:** no image (raster) tiles. OpenLayers uses `ol-mapbox-style`, as the evaluation build did. A customised style must be hosted by us, which fits bundling the style into the app.
- **Fallback:** the code and full setup are open source, with weekly planet downloads (about 170 GB), so self-hosting or a switch back to a paid provider is possible if the public instance goes away.

## 5. Publishing

### 5.1 Approach for NSW: keep RQ
Outage survival doesn't depend on the publisher: when Django is down, nothing publishes whichever publisher is used, and the last version keeps being served. So for NSW the existing RQ job feeds the static site, and doc 13's Postgres publisher comes later, swapping only the trigger.

Today (`django/demsausage/rq/jobs.py`, `signals.py`): `task_regenerate_cached_election_data` builds the GeoJSON and flat JSON, writes memcached, then takes the screenshot. It's queued from signals, the loader, and a few views. Deduplication skips a new job only while one is queued, so an edit during a rebuild queues exactly one more: coalescing already works.

### 5.2 Changes for NSW

| Change | Decision and reason |
|---|---|
| `publish_election(election_id)` | **Build.** Provider-agnostic: build every published file for one election, write a new version, rewrite `elections.json` last, prune old versions (24 h and last 5, 4.1). Lives in `app/sausage/publishing.py` behind a settings-selected sink (local folder, memcached, object storage). It becomes the body of the existing `task_regenerate_cached_election_data` (same job name and meta, so call sites and dedup are unchanged); no parallel job. Reuses the existing serializers and `get_active_polling_place_queryset()`; output is deterministic (sorted keys, ordered by id); `elections.json` is built from Postgres, never from the old file. |
| Publish state in Postgres | **Add columns on `Elections`** (following doc 13 §4.2): `data_version`, `data_changed_at`, `published_version`, `published_at`, `last_publish_error`, `map_image_key`. The lag alarm and the status page read these, and doc 13's trigger swap later stays trigger-only. |
| Second RQ queue and worker | **Add.** Screenshots and the loader run on their own queue and worker, so a publish never waits behind Selenium or a 15-minute load. RQ stays in production through NSW. |
| Small fixes while touching this code | `clear_elections_json` is registered for `post_delete`, which passes no `created`, so deleting an election raises `TypeError` (`signals.py:64-67`). `get_default_election()` uses `.get()` and raises instead of returning `None` (`elections.py:43-44`). Remove the dry-run regeneration hacks (`loader.py:2098-2102`, `election_views.py:184-186`), which `on_commit` makes unnecessary. |
| Queue jobs only after commit | **Fix.** One helper (for example `queue_election_publish(election_id)`) wraps `.delay()` in `transaction.on_commit` at every publish call site (`signals.py`, `loader.py`, `election_views.py:186`, `pollingplace_views.py:515`). The loader-start call (`election_views.py:139`) stays as is: it returns the job id and isn't in a transaction. `approve` (`stall_views.py:181-241`) saves noms (the signal queues the job), then saves the stall and sends the email before committing, so the worker can publish pre-approval data. With durable storage that would persist until the next edit. Add a regression test. |
| Screenshot in its own job | **Split, keep Selenium.** The job already exists (`task_generate_election_map_screenshot`); remove the duplicated screenshot code from the regeneration job and enqueue the existing job after the flip, on the second queue. Bursts are absorbed by the existing RQ deduplication (at most one running and one waiting per election; round 135). It writes through the sink and sets `map_image_key`. |
| `elections.json` | **Republish on every election save**, and whenever any election's data is published. |
| Stats | **Republished with each data publish.** Measure the query; if it pushes freshness past the target, run it after the `elections.json` flip in the same job. |
| Stale data | **Alarm only.** Alarm on publish lag; republish by hand (runbook). No scheduled sweep. |
| Redis image | **Official `redis:6.2`**, replacing the unpullable `bitnami/redis:6.2-debian-10`. The password config (bitnami env vars) and data path (`/bitnami/redis/data`) change with it. |
| Hiding a published election | **Dropped from `elections.json`**; its files expire through normal pruning, so open tabs keep working. |
| Storage writes before switchover | **Staging only.** Production keeps memcached until the switchover. |
| Backfill | **Every past election published once** at migration, so old permalinks, Sausagelytics and embeds keep working. **Past elections get the branded fallback card** as their map image (round 67), not a Selenium render. |

### 5.3 Election lifecycle
- **Active:** publishing on every change; submissions and edits accepted (run-out and red-cross tip-offs on polling day only).
- **One "open" rule** replaces today's four (`get_active_elections()`, `Elections.is_active()` on the UTC date, `is_it_election_day` and `is_election_active` on the Perth date): an election is **open until the end of polling day in its state's time zone**; federal uses each booth's state. Django, the functions and the `elections.json` submissions-open flag all use it, pinned by shared test vectors. **The functions compute it themselves** from the election's date and state time zone in `elections.json`; the flag is only a hint for the UI, so nothing depends on a midnight job running.
- **Finished:** the functions reject submissions and edits, and stall copies in the key-value store expire. **Publishing stays live**, because admins apply a few corrections from email in the days afterwards.
- **Unofficial booths:** approved unofficial booths (created by `ApproveUnofficialStallView` before an election's official polling places are loaded, as for NSW) are published like official ones, as today. Pending unofficial stalls aren't public.
- **Past elections** are published once at migration and not touched again unless an admin changes them.

## 6. Write path

### 6.1 Functions

| Function | Does |
|---|---|
| Submit | Checks Turnstile, validates against the shared schema, assigns a ULID, writes the stall to the key-value store and the queue. Rejects finished elections, and run-out or red-cross tip-offs outside polling day. |
| Token read | Checks the edit link's HMAC signature (secret only, no database) and returns the stall from the key-value store, to fill the edit form. |
| Edit | Checks Turnstile and the signature, updates the key-value store and queues the edit. Rejects edits to run-out and red-cross tip-offs, and to finished elections. The edit form no longer shows or edits the email address. |
| Opt-out | Checks the signature and queues the opt-out for Postgres, which sets `mail_confirmed = False` as today. The flag is for the Mailchimp mailing list, not transactional email, so behaviour is unchanged: it doesn't stop confirmation, edit or approval emails. |
| Notifier | Sends the submitter's confirmation email, with the edit link, immediately. Booth name, address and state come from the **published data by booth id**, never from the request body, so an attacker can't control both recipient and content. |

### 6.2 Rules ported from Django
- `submitter_type` selects the schema (owner or tip-off). `TIPOFF_RUN_OUT` forces `noms.run_out`. **Run-out and red-cross tip-offs** are polling-day only and can't be edited (`stall_views.py:95-103, 155-161`); **plain tip-offs** can be sent any day and edited, as today. Noms rules: today submit checks only non-empty (`serializers.py:943-948`); the stricter rules (`nothing` exclusive, `run_out` needs another item, `serializers.py:460-477`) run at approve. **Submit is tightened to the stricter rules**, expressed in the JSON Schema.
- **"Polling day" uses the election's own state time zone** (Sydney for NSW, Perth for WA). Federal elections use each booth's state.
- **Turnstile runs in managed mode:** usually invisible, with a checkbox only when Cloudflare is unsure. The token is fetched **when Submit is pressed** (`execution: execute`), because tokens last 5 minutes and forms take longer. On failure the form says to try again, and if it keeps failing to turn off ad blockers or switch networks; there's **no email fallback** (the maintainer doesn't want manual submissions emailed to admins). Failures go to Sentry so the real rate is known. Causes per Cloudflare: ad-blocking extensions, JavaScript off, Internet Explorer, some VPNs or proxies, networks blocking `challenges.cloudflare.com`, a wrong device clock; Cloudflare publishes no failure rate.
- Any public edit puts the stall back to **Pending** for re-review, even if an admin approved or declined it while the edit was queued (today's rule).
- Edits change only the stall's text fields, never its location or booth (`StallsUserEditSerializer` already makes `location_info` and `polling_place` read-only). So an admin's **match** of an unofficial stall to an official booth is never undone by an edit (today's behaviour, kept).
- The submitter's IP is recorded from the request context, as history does today.

### 6.3 Ingest and data ownership
- The key-value store owns a stall until Django ingests it. After that, **Postgres owns status and booth**; the store keeps what the submitter sent.
- After ingest the store **drops email and IP** and keeps the non-PII fields the edit form needs, until the election ends. Email isn't editable, so the form doesn't need it. The "edit received" email for a stall already ingested is sent by Django when it ingests the edit (it has the address); before ingest the notifier still has it.
- **Django pushes nothing back** to the store: admins can't edit stall content, the pending count comes from Postgres, and edits can't change location.
- **Queue message versions must match exactly.** Ingest accepts only the current schema version; anything else goes to the dead-letter queue for a manual replay. So a schema change means draining the queue, then deploying the functions and Django ingest together.
- **Queue messages carry the full payload:** type (submit, edit or opt-out), ULID, schema version, the validated fields, the submitter's IP and a timestamp. Ingest needs nothing else, replays always work, and every edit is kept in Postgres history. Email and IP sit in the queue only until consumed.
- **The submitter's IP is stored in Postgres only** (history, as today), and dropped from the key-value store at ingest.
- Ingest is idempotent on the ULID and message. It reaches Postgres by **Django on the VM pulling from the queue** (7.2).
- **No backups of the store** (no point-in-time recovery): it's temporary, and every submission and edit is also in the queue and then Postgres. If it's lost, edit links open an empty form until it's rebuilt; a rebuild-from-Postgres runbook command is **proposed, not yet agreed**. Queued items reappear as they're ingested.

### 6.3a Ingest rules (from the architect's code review)
These came from the code review and haven't each been put to the maintainer; the ones that change behaviour (stricter booth checks, no rollback when email fails, draining the queue before a reload) need confirming when part C is built.
Core logic in `app/sausage/ingest.py`, with a thin command or view as the entry point. Contract fixtures shared with the functions' tests.
- **Re-validate every message** against the generated schema; queue credentials alone must not be able to write arbitrary rows.
- **Ordering isn't guaranteed** by SQS standard queues or Cloudflare Queues: retry an edit whose stall isn't there yet; ignore an edit older than the stored `owner_edit_timestamp`.
- **Timestamps from the message:** `reported_timestamp` (today `auto_now_add`, `models.py:379`) and `owner_edit_timestamp` (admin history and the pending diff depend on it).
- **IP passed explicitly** into history: today it comes from the request (`signals.py:82-97`), which ingest doesn't have.
- **Booth checks:** the polling place must be ACTIVE and in the same election (not checked today, `serializers.py:906-938`). Archived ids from a reload go to the dead-letter queue with a reason; the runbook says **drain the queue before a reload**. Don't re-apply "polling places loaded" validation using ingest-time state.
- **Edits never write** status, triage fields, `polling_place` or `location_info`, and reset an approved or declined stall to Pending.
- **Discord: one ping per ingest batch** (one queue read, up to 10 stalls), with a timeout, carrying the batch size and the pending count; the per-row signal ping (`signals.py:110-127`) is suppressed during ingest. Discord and Mailgun calls get HTTP timeouts.
- Submission no longer rolls back if email fails (today `send()` raises inside the atomic create): intended.
- Checked: `django-filter==21.1` still honours the old `filter_class` attribute (with a deprecation warning), so today's `election_id` filtering works; rename to `filterset_class` when touching those views.

### 6.4 Ids, links and security
- **ULID public stall id**, used in edit and opt-out links and new permalinks. `stalls.id` stays internal. When part C lands, old numeric edit links, and edit links for stalls submitted before it, break. Those stalls are not backfilled into the store. (In the NSW baseline, today's links keep working.)
- **Links** are signed with a **separate HMAC key** (not Django's `SECRET_KEY`), shared by Django and the functions. Use `secrets` for tokens and `hmac.compare_digest` for checks. **Edit links expire when the election ends; opt-out links never expire.**
- **Edit link format: a new short path**, `/edit/{ulid}#t={token}&s={signature}` (the token and signature in the fragment, so they never reach a server log; round 65) (about 125 characters, against about 190 today). The token is `secrets.token_urlsafe(16)` (128 bits from a secure source). The signature is HMAC-SHA256 over the ULID, the token and the stall's election, in base64url. The ULID identifies the stall but grants nothing by itself; the signature does. Expiry needs no URL parameter: the function checks whether the signed election has finished, from the published election data. The edit page loads the election from the stall rather than from the path. Today's `/edit-stall/{election}/?stall_id&token&signature` route is retired.
- **Opt-out link format:** `/opt-out/{ulid}#t={token}&s={signature}` on the public domain, the same scheme as edit links (token in the fragment, round 65) but never expiring. Since the fragment never reaches the server, `/opt-out/` is a site page that reads it and sends it to the opt-out function in a POST, which also stops email link scanners from opting people out by prefetching the link. Today's `/api/0.1/mail/opt_out/` route is retired.
- **One hand-written JSON Schema** defines the submission, with an allow-list of fields, used by the form, the functions and Django's ingest, with contract tests in CI. This fixes the mass-assignment findings (doc 06) in the new path. Django's public stall endpoints are **fixed in place in part A** and **removed when part C lands**.
- **NSW baseline protections:** HTML escaping and the other part A fixes, plus the CDN rate-limiting rule; no Turnstile (round 43). **Cloudflare Free's single rate-limit rule covers the write routes** (`/api/0.1/stalls*` and opt-out, forwarded to Django) (round 59); static reads are absorbed by Cloudflare's cache, so read bursts cost almost nothing.
- **Protections with the write path (part C):** Turnstile on submit and edit; HTML escaping of every user field in emails (doc 06 #2); a CDN firewall rate-limiting rule switched on in election months. No in-function per-IP limit or idempotency keys in the first version. Turnstile fails closed on an invalid token and fails open with a flag if Cloudflare is unreachable (doc 09 §10.3).

### 6.5 Notifications and email
- **Submitter confirmation:** sent immediately by the notifier function.
- **Admin Discord ping:** sent by Django after ingest, with the pending count from Postgres. Nothing is posted during an outage, when nobody could approve anyway. Doc 09's counter in the store is dropped.
- **Approval and decline emails stay with Django**, which handles the admin action anyway, using the same provider and templates as the functions.
- **Email templates are refreshed** while porting (a Claude session drafts the wording, the maintainer edits it in the PR): rewritten wording, a plain-text version, clearer edit instructions, and every user field escaped.
- **Email event logs** (delivered, bounced, opened): for NSW, only the maintainer looks them up, in the provider's own tools. Mailgun has a per-message log in its console. SES has no message log console, so with SES the "basic log pipeline" (event publishing to CloudWatch Logs, queried with Logs Insights) is what plays that role. Showing events per stall in the admin site is on the post-NSW list.
- **Email provider: Mailgun for NSW**, for Django and the functions alike, so the existing `mailgun_webhook` and `MailgunEvents` log keep working. **The Mailgun webhook is kept as is** (round 63): all seven event types (clicked, complaints, delivered, opens, permanent and temporary failures, unsubscribes), stored in full, existing rows kept. Its URL is `https://democracysausage.org/api/0.1/mail/mailgun_webhook/` on the public hostname, so **it's repointed to the admin host before the switchover** (runbook step; Mailgun dashboard, Sending → Webhooks for `mail.democracysausage.org`). Part A fixes the view crashing with a 500 when a call has no signature (`mail_management_views.py:44-56`). **SES after NSW** (section 13). Declining a stall sends no email today (`stall_views.py:245-270`), and that stays.
- **public-redesign keeps RTK Query:** the same hooks and caching, with endpoints pointed at the published files. For NSW the points file keeps today's property names plus `cf` (round 127); short keys are a post-NSW speed-work option.
- **Shared Python package.** The functions are **Python**, sharing one pure-Python package with Django: the schema, signed links, the open rule, tip-off and noms rules, and email rendering from a plain dict (the "edit received" email is rendered by both the notifier and Django). It lives **inside `django/`** (for example `shared/demsausage_core/`), with no Django imports and a test that imports it with Django unconfigured; the Lambda build copies it in. **Django moves to Python 3.12 first** (part A; `django/Dockerfile:1` is 3.10, end of life October 2026), so Django and the functions run the same version. One test-vector file for the open rule, tip-off rules and HMAC is used by both test suites. The frontend gates submissions on the `elections.json` flag, not its own date helpers (`electionHelpers.ts:7-27`).

## 7. Platform

### 7.1 Platform: Hybrid 1 (decided, round 56)
**Architect review (blind), 2026-12-03:** [`experiments/platform-review.md`](experiments/platform-review.md), with vendor facts in [`experiments/platform-vendor-facts.md`](experiments/platform-vendor-facts.md). Scores out of 25, on code reuse, Postgres and security, solo ops, platform risk and cost, weighted equally: **Hybrid 1, Cloudflare in front of AWS, 22**; pure AWS 20; writes on the VM 20 but ruled out (writes fail with the VM); Cloudflare reads with AWS writes 17; pure Cloudflare 14.
- **Hybrid 1:** Cloudflare stays in front as today (DNS, proxy, Turnstile, rate-limit rule, caching of immutable files); behind it CloudFront, S3 (separate site and data buckets), Python Lambdas behind API Gateway, DynamoDB with strong reads, SQS, and the VM long-polling SQS. Its estimated cost is about $0.46 quiet, $1.60 state, $2.62 federal, because Cloudflare absorbs most traffic.
- **TLS:** Cloudflare SSL mode **Full (strict)** to CloudFront, with an ACM certificate for the hostname (issued in us-east-1).
- **Its risks:** two cache layers (both follow the origin's Cache-Control and both serve stale on error; round 144 replaced the earlier plan of Cloudflare bypassing the short-cache files); direct calls to CloudFront skipping Cloudflare (a secret origin header checked in the Lambdas, and `CF-Connecting-IP` trusted only when it's valid); a long-lived IAM key on the VM.
- **Traffic figures received (2026-12-03):**

  | | Victoria 2026 state election (30 Oct to 29 Nov 2026) | Federal 2025 (27 Apr to 4 May 2025) |
  |---|---|---|
  | Web Analytics visits (browsers running the beacon; roughly the human audience) | 48.4K (16K on election day) | 367.8K |
  | Web Analytics page views (inflated: the map rewrites the URL on pan and zoom) | 528.6K (180K on election day) | 3.38M |
  | Zone analytics requests (everything at the edge) | 2.19M | not available |
  | Zone analytics visits / page views | 211.3K / 220.4K | not available |
  | Data transfer | 58.2 GB | not available |

  - **Ratios from Victoria:** zone visits are about 4.4x Web Analytics visits (bots, scripts, ad blockers); about 10 requests and about 275 KB per zone visit; a third of the month's visits came on election day.
  - **Federal, estimated** by scaling Victoria by Web Analytics visits (7.6x): about 1.6M zone visits, 17M requests and 440 GB served at the edge, in one week.
  - **What this means for Hybrid 1:** Cloudflare serves the cacheable traffic at no cost; CloudFront sees about 2 requests per visit (the bypassed `elections.json`, `index.html` and `/api/0.1/map/`), so about 0.4M for a state election and about 3.2M for a federal one, inside CloudFront's 10M free requests and 1 TB free transfer. NSW 2027 is a state election, comparable to Victoria. The figures **confirm the review's estimates** (under $3 a month even federal); pure AWS would be the option at risk, since it pays for all 17M federal requests and 440 GB.
  - **Costs rerun with these figures:** [`experiments/cost-with-real-traffic.md`](experiments/cost-with-real-traffic.md), excluding email (Mailgun, existing) and secrets (SSM, free). Per month, quiet / NSW / federal: **Hybrid 1 about $0.06 / $0.30 / $0.65**; pure AWS about $0.06 / $8.20 / $32 (over budget federal, mostly WAF and requests over 10M); pure Cloudflare about $5 / $5 / $5-8 (new spend); Hybrid 2 about $0.05 / $0.10 / $0.10. At double federal traffic Hybrid 1 is unchanged and pure AWS is about $69.
  - Not collected: today's cached share, a quiet month and the federal zone figures (not kept that long). None of them changes the conclusion: the quiet month only affects the idle cost, which is under a dollar either way.
- **Decided: Hybrid 1** (round 56, 2026-12-03), after the traffic figures and the cost rerun above. The read-side infrastructure is needed for staging by early-to-mid January.
- **The admin side is meant to go serverless later on Mapa's AWS pattern** (section 13), which counts toward the AWS-side options.
- **Judge the platform on the full design, write path included.** The reads-first baseline (round 42) is a schedule decision, and the maintainer may bring the write path back into NSW scope, so the platform must suit it either way.
- **Also decided:** Python functions; Mailgun for NSW; a **new AWS account** in **Sydney** (`ap-southeast-2`) and the VM authenticates with a **scoped IAM user key** (one queue, the data bucket only). The VM pulls from the queue (7.2). **The GitHub OIDC trust is scoped per environment** (round 59): the staging deploy role trusts only the `staging` branch and the production role only `production`, unlike Mapa's `repo:*`. (Dependabot auto-merge was removed in round 114.) The budget is incremental, on top of the droplets and the database EC2.
- **Database host facts:** Postgres is on an AWS EC2 instance, separate from the DigitalOcean droplet (`README.md`), the same host Mapa allowlists. Its **IPv6 address persists across stop and start** (AWS docs, rechecked 2026-12-03: "An IPv6 address persists when you stop and start, or hibernate and start, your instance, and is released when you terminate your instance"), so resizing for elections doesn't break an IPv6 allowlist. It does change if the address is unassigned or the instance is terminated or rebuilt as a new instance (for example a restore into a new instance), so the runbook for any such rebuild includes updating the allowlist; the auto-assigned public IPv4 does change (no Elastic IP: repointing by hand stays, maintainer's choice).

Earlier comparison, kept for reference:
Verified costs, USD per month ([`experiments/serverless-cost-comparison.md`](experiments/serverless-cost-comparison.md)):

| Scenario | AWS pay-as-you-go | AWS CloudFront Pro flat rate | Cloudflare |
|---|---|---|---|
| Idle | ~$0.55 | ~$0 | $0 (or $5 to keep Workers Paid, which the maintainer doesn't pay for today: new spend) |
| Election, 300k sessions | ~$5.45 (+~$10 firewall) | ~$19.90 | ~$7.45 |
| Election, 1M sessions | ~$5.75 (+~$14 firewall) | ~$20.20 | ~$7.45 |

- Requests per session: about 7-9 on a first visit, about 4 on a repeat, plus 1-3 per map interaction with tiles. Cost depends on sessions, not page views.
- AWS is cheapest while an election month stays under CloudFront's 10M free requests, then about $1.25 per extra million. Cloudflare is flat whatever the traffic.
- Originally to be decided by the Cloudflare traffic figures (section 10); superseded by Hybrid 1, which takes the AWS column for functions, store, queue and infrastructure and keeps Cloudflare's free rate-limit rule instead of AWS WAF:

| | If AWS | If Cloudflare |
|---|---|---|
| Functions | Lambda, probably Python (reuses Django validation and HMAC code) | Workers, TypeScript |
| Store and queue | DynamoDB, SQS (with dead-letter queue) | KV or D1, Queues |
| Infrastructure | **Terraform** for AWS and Cloudflare (round 76; was CDK, reusing Mapa's OIDC pattern) | Wrangler or Terraform |
| Firewall | WAF in election months (~$10-14) | Rate-limiting rule (free) |
| Email | SES | SES or Mailgun from a Worker |
| Local dev | Shortcut plus staging (emulation is weaker) | `wrangler dev` (close to production) |

### 7.2 Reaching Postgres
**Decided: the VM pulls from the queue** (round 48). The other two are kept as documented fallbacks:
- **The VM pulls from the queue** (outbound only; no change to the allowlist).
- **AWS, Mapa's approach:** an ingest Lambda in a dual-stack VPC with no NAT gateway connects over IPv6. The database allowlists the subnets' IPv6 `/64`s. The database host has IPv6. Only the ingest function goes in the VPC, because without NAT it can probably reach only IPv6-capable services. A NAT gateway (~$47/month) is ruled out.
- **Cloudflare:** Hyperdrive through Cloudflare Tunnel, with `cloudflared` on the VM (acceptable to the maintainer). Tunnel is free.

### 7.3 Domain layout
- **Admin is already on its own host** in production (as in dev and the env templates), behind Cloudflare. So the move is mostly the public domain; the admin host already exists.
- **The public domain moves entirely to the CDN.** It serves the site, the published data, rewrites of the fixed `/api/0.1` public reads, the 410s for retired routes, and the write routes (forwarded to Django for NSW, the write functions with part C).
- **Everything Django serves stays on the admin host**, pointing straight at the VM: the admin site, the admin API, Azure AD login, and the mail webhooks. Admin doesn't depend on the CDN. **Checked (round 64):** admin-redesign's API base URL is `https://admin.democracysausage.org/api`, and Google OAuth's registered callbacks are on the admin hosts only (production, `staging-admin.` and `admin.test.`). The one Django route found on the public hostname is the Mailgun webhook, repointed before the switchover (round 63).
- **The lookups kept for admin require login** after the switchover (`search/`, `lookup/`, `nearby/`, `stall_lookup/`, `nearby_bbox/`, `elections/{id}/stats/`; all `AllowAny` today). External users get the published files; there is no public read function (round 58).
- **Cloudflare stays as the proxy in front of CloudFront** (Hybrid 1, round 56).
- **`www.democracysausage.org` redirects to the apex** with a Cloudflare redirect rule (free), set up at the switchover (round 67). No other hostname serves the public site: `public.democracysausage.org` and the legacy public site aren't in use.

## 8. Operations
- **Uptime: the existing Cronitor checks** (which already alert Discord; today a `lookup/` call for one QLD 2024 booth and `current_map_image/`, both every 5 minutes, seen in the logs as "Monibot") gain `elections.json` reachable and valid JSON for NSW, which replaces the `lookup/` check at the switchover (that route returns 410); a health route on the write API is added when the write path lands. A freshness check on `published_at` would false-alarm when nothing changes, so publish lag stays with the internal alarm.
- **Runbook** lives in the repo at `docs/runbooks/election-day.md`, with an offline copy on polling day.
- **Monitoring:** Sentry for the functions, in **Django's existing Sentry project**, tagged by component (the "any function error" alert rule filters on that tag so Django noise doesn't fire it), For NSW, Discord alarms plus a runbook command that prints last publish, publish lag and queue depth; the admins-only status page comes after NSW (section 13).
- **Alarms to Discord, always on** (not only in election periods), posted to the **existing admin channel** that gets pending-stall pings:
  - **Publish lag over 2 minutes** for any election.
  - **Any message in the dead-letter queue.**
  - **Queue backlog:** submissions waiting more than about 2 minutes while Django should be up (ingest stuck).
  - **Any function error at all**, not a rate threshold.
  - **Turnstile failing open** (Cloudflare `siteverify` unreachable, so submissions are accepted with a flag), if it stays cheap to build: about one line, a Sentry event raised on the fail-open path, with a Sentry alert rule posting to Discord.
  - **Email bounce or complaint rates** rising towards the provider's suspension threshold: **after NSW** (round 65), counted from the stored Mailgun events.
  - **Three failed map renders in a row** for an election (round 65).
- **Billing alarms:** US$5, US$20 and US$30 a month, to Discord and email. **Alert only**; nothing shuts down or throttles automatically.
- **On call:** the maintainer, who will always be available on polling day; no break-glass access for anyone else.
- **Secrets** (HMAC key, Mailgun key, Turnstile secret) in **SSM Parameter Store** SecureString parameters, read at cold start and cached.
- **Access:** the maintainer only, with MFA, plus CI through GitHub OIDC. No long-lived keys for people or CI. **Django on the VM** gets a scoped key (one queue, the data bucket; the site bucket stays CI-only), rotated per the runbook. **Staging (the Pi) has its own IAM user**, scoped to the staging buckets and queue only.
- **Sentry in the functions** doesn't copy Django's `send_default_pii=True` (`settings.py:301-306`), and strips `t` and `s` tokens from URLs before reporting.
- **Edit and opt-out tokens in logs:** they travel in the query string and logs are kept forever. **Accepted for NSW** (round 65): the tokens stop working when the election ends and only the maintainer can read the logs. **Part C's links carry the token in the URL fragment** (`#…`), which browsers never send to a server, so it never reaches a log; the edit page reads it and sends it in the request body.
- **Logs:** function and CDN logs, which include IPs, kept **forever** (maintainer's choice), in CloudWatch with no expiry for NSW (export of older logs to S3 is on the post-NSW list). IP addresses can be personal information under the Australian Privacy Principles. **Democracy Sausage is a volunteer-run group with no legal entity and no turnover** (maintainer, round 57), so it most likely falls outside the Privacy Act: individuals acting outside a business aren't covered, and an unincorporated group with turnover of A$3 million or less is a small business operator unless it trades in personal information or provides health services, which it doesn't. Not legal advice. The design still follows the APPs as good practice (the post-NSW privacy items in section 13 stay), and should be revisited if the exemption is removed (proposed in the Privacy Act review's second tranche) or if the project incorporates or takes revenue.
- **Staging:** Django, Postgres and the workers run on a **Raspberry Pi with an SSD**, reached through **Cloudflare Tunnel** on **today's staging hostnames**, which is also the origin the staging CDN forwards write and admin routes to (images are already built for arm64). The cloud side is a second stack in the same account, **protected by Cloudflare Access** (round 61; free for up to 50 users) so the public and search engines can't reach it; the Playwright smoke tests and Locust send an Access service token. Its Postgres is refreshed from production with `db-pg/scripts/replace-staging-with-prod.sh`, so it holds **real submitter emails**: staging's Django and notifier must send email **only to an allowlist** (the maintainer's addresses) and log everything else. The load test and shadow mode must never email a real submitter. Today's staging already sends real Mailgun emails, so the allowlist ships early, with the Django prep (part A). After NSW, the refresh script also scrubs emails on restore (section 13).
- **Turnstile in local dev and CI** uses Cloudflare's published test keys (always pass, always fail), so the real verification path runs and the failure path is tested.
- **Election day:** the maintainer alone, with a one-page runbook covering: republish an election, point `elections.json` at an earlier version, replay dead letters, pause email, and **Django or the database down** (what still works, what to tell admins, how to confirm the queue is holding, what to check when it's back).
- **Email-only pause switch:** a flag in a small config file in storage, read by the notifier (cached about 30 s) and flipped with a command; works with Django down. Submissions and edits keep being accepted; only emails stop. It protects the sending account from suspension during a spam run (bounce and complaint rates). There's no switch for submissions themselves.

## 8a. Code, schema and deploys
- **Code lives in this repo**, in new top-level folders (for example `serverless/` for the functions and `infra/` for CDK, Wrangler or Terraform), so one PR can change the schema, Django ingest and the functions together.
- **The submission schema is a hand-written JSON Schema**, kept next to `app/schemas.py`, loaded by Django, the functions and the form (replacing the hand-written yup copy in `stallForm.ts`). drf-spectacular can't express the cross-field rules (`serializers.py:950-976`), and the stall views opt out of schema generation (`stall_views.py:55`).
- **Deploys are automatic on merge, as today:** a merge to `staging` deploys the staging stack (`staging_cicd.yml`), and a merged PR into `production` deploys production (`prod_cicd.yml`). The serverless stack is added to both workflows, deployed through GitHub OIDC, with test, lint and typecheck steps before deploy. Today those workflows only build and push images, so tests in CI are **new work**.

- **Tests before the switchover:** contract tests (the same payloads accepted or rejected by the functions and by Django ingest) and Playwright smoke tests against staging (map load, cluster click, permalink, submit, edit), **run by the staging workflow after each staging deploy**. The staging load test uses **Locust** (Python, reusing the shared package and schema for payloads). Other kinds of tests come after NSW.
- **Ingest speed:** Django picks up queued submissions **within seconds** when it is up (long-poll, or a push function).
- **Dead letters:** a submission that can't be ingested goes to a dead-letter queue, raises a **Discord alarm**, and is **replayed by hand** with a command after the fix.
- **Queue retention: 14 days** (the maximum on both SQS and Cloudflare Queues), for the main queue and the dead-letter queue. The design survives a Django or Postgres outage of up to 14 days without losing submissions.
- **Site deploys:** `index.html` is served `max-age=0, stale-if-error` (round 144), so it is revalidated on every request; hashed build assets are immutable and **kept 30 days after they're replaced**, so open tabs never hit a missing chunk.
- **Switch to published files is a hard cut in code:** the new data layer replaces the API calls (no runtime flag, no dual paths); staging runs it first and production gets it with the CDN flip.

## 9. Delivery plan
1. **Build:** `publish_election()` and the section 5.2 changes; the functions, store, queue, schema and ingest; the backfill command, with an **automated diff** that compares each published compat file with Django's live API response for every election and reports differences; staging infrastructure.
2. **Staging:** shadow mode (replay real-shaped payloads against Django and the functions and compare results); a load test covering about 200 submissions a minute with Postgres stopped and a check that the backlog drains once, a read-traffic burst like election morning (caching and cost), rapid approvals under high read load (freshness stays within 5-15 s), edits and opt-outs during an outage then replayed, and a practice dead-letter replay with injected bad messages; then a dry-run switchover. **The switchover doesn't happen before this passes.** Part A (ordinary Django improvements) ships to production as each piece is ready (round 48). **Dress rehearsal** a week or two before production: every past election published, the go/no-go checklist run and the CDN flip done on staging, timed, and the runbook fixed from what breaks (round 71).
3. **Production migration on the weekend of 16-17 January 2027** (round 113): brief downtime is acceptable, with no maintenance page. **Go/no-go checklist** before the CDN rules flip:
   - every election published, the automated backfill diff clean (or each difference explained), and spot-checked by hand (map, cards, permalinks, stats, embeds for several elections);
   - Playwright smoke tests green against production storage through a preview hostname;
   - admin working on its existing host (already separate; API and OAuth callbacks checked in round 64), with the Mailgun webhook repointed there (round 63);
   - if part C has landed: the functions' sending path verified (Mailgun domain for NSW; DKIM, SPF and DMARC when SES comes after NSW) and a test email delivered.

   Communications before the switchover: none needed. The log analysis found no contactable outside API users, so the 410 body is the only notice (round 59), and admins keep using the admin host they use today.

   **If the write path isn't ready by late January:** switch reads on time and keep Django's stall endpoints (already fixed in part A) until the functions land.

   Then flip the CDN rules. **No rollback to Django** for reads; problems are fixed forward. **Removed the same day:**
   - the memcached-backed public routes, and the public-redesign build, in the production nginx image. The server blocks that include `django_memcached.conf` are maintained by hand on the VM, so their removal is a runbook step;
   - Django's public stall write endpoints (anonymous create, `update_and_resubmit`, token read, opt-out), **only if the write path (part C) has landed**; in the NSW baseline they stay, fixed in part A;
   - Django's public-only read views (`map/`, `export/`, `elections/public/`, `elections/upcoming/`, `map_image/`, `current_map_image/`). **Kept, on the admin host:** `polling_places/search/`, `lookup/`, `nearby/` and `stall_lookup/`, which `admin-redesign` uses, plus `nearby_bbox/` and `elections/{id}/stats/`, all now requiring login. The admin "clear cache" action lives on the `map/` viewset, so it moves to `elections/{id}/republish/`, alongside a **republish all elections** control (for example after a template change), which queues one job per election on the publish queue, current elections first, with progress shown, with `admin-redesign/src/app/services/elections.ts` and `ElectionControls.tsx` updated in the same change;
   - **the `/api/0.1/map/` rewrite** must ignore the `s=` cache-buster the site appends (`OpenLayersMap.tsx:375`) in its CDN cache key, or every request misses;
   - **polling-place permalinks** resolve client-side by porting `find_by_lookup_terms` (`polling_places.py:41-64`: `ec_id` first, then name and state with `_` as space, premises optional, exactly one match);
   - **memcached.** Its 17 live `cache.*` calls mostly exist to feed nginx: the RQ job writes (`rq/jobs.py`) become `publish_election()` and the screenshot job writing to storage; the map, export and elections-list cache fills and deletes (`pollingplace_views.py`, `election_views.py`, `sausage/elections.py`) are deleted or become republishing; the admin "clear cache" action (`map/clear_cache/`) becomes "republish this election". The one real Django-side cache, election stats (`serializers.py:348, 374`), moves to Django's **local-memory** cache. `CACHES` changes accordingly and the container is removed.
   - Local dev keeps working: `publish_election()` writes to a local folder or storage emulator that the Vite dev server serves, and the serializers stay because the publisher uses them.
4. **About two months live** before NSW polling day. **Hard deadline: the switchover is complete before NSW submissions open** (6-7 weeks before polling day, about 6-13 February 2027), so NSW reads are on the new path from the start, and if the write path lands, every NSW stall goes through it. If it slips, NSW opening waits or the interim (static reads, Django writes) applies. **Change freeze** from the Saturday before polling day (20 March 2027) to the Monday after, except fixes for live breakage. **Polling day:** a one-page runbook (alarms, republishing, pausing stall submissions, the Cloudflare and AWS consoles) and the maintainer on call on Discord alerts. **Success** means no public outage on polling day, hosting cost under target, and a faster first map for real visitors in Cloudflare Web Analytics (round 71). Before then, a 2-3 page current-state `ARCHITECTURE.md` and the runbook go at the repo root (round 72).
5. **After NSW:** the post-NSW list (section 13).

**How the work runs.** The build is four parts, each shipped in small PRs (one per piece), tracked as GitHub issues under an **NSW 2027 milestone** with a label per part:
- **A. Django prep** (safe to ship to production early): Python 3.12 upgrade; fix Django's public stall endpoints in place now (doc 06 #1, #3; doc 07 #2-#4: mass assignment, email HTML escaping, `compare_digest`), and add the stall ULID column and ULID permalinks in emails (round 66); stop publishing `stall.source` publicly (admin keeps it; round 54) by making the base stall serializer leave it out and adding an admin subclass that adds it back, used by the admin viewset, the CSV download, the management serializers and the admin save path (`_update_or_create_stall`), with the public `by_ids` and search routes given public serializers (round 55), which protects production until the switchover and readies the interim fallback; staging email allowlist; on-commit helper, screenshot split, second queue, publish-state columns, `publish_election()` behind a sink setting, backfill command, tests.
- **B. Read path** against a local folder: `elections.json`, points and card files, client-side nearby, lookup and by-ids.
- **C. Write path:** schema, functions, store, queue, ingest, ULID edit and opt-out links (the ULID column itself comes in part A), link signing, templates.
- **D. Infrastructure and switchover.**

**NSW baseline (round 42):** parts A, B and the read-side of D are the plan; C (write path) is a stretch goal, otherwise after NSW.
- **Tabs open across the switchover** still run the old code, which calls retired routes and gets the 410 until the user reloads. Accepted (round 62): the switchover is before NSW opens, when traffic is low, and the 410 body says to reload.
- **Writes in the baseline** (round 148, replacing "same hostname, no CORS"): the site posts `/api/0.1/stalls*` and the opt-out route straight to `backend.democracysausage.org`, which is proxied by Cloudflare to Django on the VM, using the existing CORS setup. Part C changes the API base URL to the functions. Edit and opt-out emails keep **today's link scheme** (with the constant-time check from part A); ULID links arrive with part C. **No Turnstile for NSW**: the CDN rate-limit rule protects the forwarded routes, and Turnstile comes with the write path.
- **If January gets tight, these move to after NSW first:** shadow mode and the extended load-test scenarios (keep a basic load test: a read burst, and submissions through Django); content-hashed card files (write each version's files in full instead).
- **Must stay for NSW:** the `/api/0.1` compatibility rewrites for external users; stats (Sausagelytics) published with each publish; the national map image. The per-election share card may slip.
- **If the schedule slips, scope is cut first** (round 68, overriding the list above in that case): the switchover ships with the map, cards and the site's own data only, and the `/api/0.1` compatibility copies, stats and map images follow as soon as they're ready (until then those routes keep being served by Django through the CDN). NSW opening is not delayed for them.
- **Maintainer time:** about a day a week, **more over the Christmas holidays** (round 68). **Claude builds and runs the layout measurement now** in a cloud session, so part B isn't waiting on it (round 68).
- **The layout measurement runs as soon as possible**, since it decides the read-path file layout. Its real distributions from `booth_stats.sql` arrived 2026-12-03, and the plan was revised after the architect review (round 60).
- **Publish speed:** if a federal-size publish can't meet the 5-15 s freshness target, the maintainer is consulted before choosing a fallback (accept 30-60 s, or incremental publishing).

Order: **the measurement (4.4) first**, then the Python 3.12 upgrade, then the stall endpoint fixes, then the on-commit fix and screenshot split. Tests run locally until the serverless stack adds them to CI. **Django stays on 4.2 for NSW** (its LTS support ended April 2026; upgrading to 5.2 LTS is on the post-NSW list), and Dependabot alerts are handled after NSW. The delivery-architect agent reviews **every piece** before it's built, and its expectations go into the issue, so they reach whichever agent builds it. **Builders:** Claude Code sessions and GitHub Copilot, one issue per PR; the maintainer reviews and merges, with **about a day a week** until the end of January 2027 (roughly 8 days in total, holidays included). That's tight for parts A-D plus staging validation, so the interim fallback (section 9 step 3) is a realistic outcome; it needs parts A and B (Django prep and the read path) done, with C (write path) able to follow. Issues are created later, once the design questions settle.

## 10. Open items and pending inputs

| Item | Waiting on |
|---|---|
| ~~Tiles vs fuller points file; compression~~ | **Decided (round 83):** light points + chunks with background loading of the chunks in view, br-11. Results in 4.4.1. |

## 11. Trade-offs accepted
- Freshness has a floor of build time plus about 5 s; pending stalls are never public.
- Everything dynamic is precomputed; anything that isn't needs a function.
- Publishing stops silently if Django is down; it is alarmed, not prevented.
- Admin is unavailable during an outage.
- Redis, the RQ worker and rq-dashboard stay through NSW, and the tests still need a live Redis. Memcached goes at the switchover.
- Edit links from before the switchover break, and there is no rollback to Django.

## 12. Superseded in earlier docs
- **Doc 08:** per-booth fan-out as the default (now tiles or a fuller points file); `manifest.json` with a 30 s cache (now `elections.json` at about 5 s); `/by_ids/` cap of 50 (now 20).
- **Doc 09:** Discord pending counter in DynamoDB and its reconcile (now counted from Postgres after ingest); "Django as fallback origin" for rollback (now no rollback); Discord ping from the notifier function (now from Django); AWS assumed (now Hybrid 1: Cloudflare in front of AWS); in-function per-IP limit and idempotency keys (not in the first version).
- **Doc 13:** publisher before the static site, and "memcached first" (now RQ plus `publish_election()` for NSW, publisher after); scheduled sweep (now alarm only).
- **Doc 14:** Pillow render and zoomed-in views before NSW (now after; national image only for NSW).

## 13. Post-NSW list
- **How open tabs and embeds pick up new data** (re-check on interaction, or polling while visible); reload-only for NSW.
- **Security headers at the CDN** (Content-Security-Policy, starting report-only, plus HSTS, X-Content-Type-Options, Referrer-Policy).
- **Fully serverless admin, using Mapa's pattern** (a later piece of work, not this one): Django in a Lambda container image (`DockerImageFunction`) in a dual-stack VPC with no NAT, reaching Postgres over IPv6, as in `mapa/cdk/lib/mapa-app-stack.ts`. It needs the background jobs off RQ first: SQS plus a scheduled sweep for publishing (round 83; doc 13's long-lived publisher is skipped), doc 14's Pillow map render in place of Selenium, and the loader as a long-running task, since Mapa's Lambda has a 15 s timeout. The database's IPv6 address persists across stop and start (7.1), which this relies on.
- **Serverless write path (part C)**, if it didn't land for NSW: functions, store, queue, ingest, ULID links, removal of Django's public stall endpoints.
- **Per-election share card** (static `index.html` per election route), if it slipped.
- **Log tiering:** CloudWatch for about 90 days, older logs exported to S3 (Glacier) for permanent keeping.
- **Bulk decline** of pending stalls in admin, for spam runs that get past Turnstile.
- **IP retention:** decide how long submitter IPs stay in Postgres history (kept forever today), with the privacy wording.
- **Admins-only status page** in the admin site (last publish, publish lag, queue depth).
- **Django 5.2 LTS upgrade** (4.2 support ended April 2026).
- **Dependabot triage** of whatever remains after the legacy folders are deleted. (The "182 alerts, 6 critical" counted on 2026-12-03 were for `main`, the dead default branch, not the live code; see round 106 for the real audit.)
- **Accessibility check** of the read path (round 82): axe-core in Playwright, or a screen-reader pass.
- **Import existing infrastructure into Terraform** (round 77): the Cloudflare zone and DNS, the VM, the database EC2 and their security groups.
- **Delete legacy frontends and dead folders** (round 72), which clears most Dependabot alerts; they stay in git history.
- **Move email to SES** (Django and the functions), with an event log replacing `MailgunEvents`.
- **Cut the site's load time: split and shrink the JavaScript.** The JavaScript dominates first load: the `public-redesign` build is one vendor chunk (1,710 KB raw, 543 KB gzip) plus the app (770 KB, 176 KB gzip), about 720 KB gzip with no route splitting. That's around 3.5x the light points file (~190 KB br-11), and it's most of the ~7.6 s first map in the measurement (4.4.1). Look at: route-level code splitting (map first; stats, add-stall, about and embed on demand); splitting the vendor chunk instead of one `manualChunks` bucket; brotli-11 precompression of the bundle; trimming heavy dependencies (MUI icons, OpenLayers modules, Sentry); preloading the points file in parallel with the JavaScript; and a bundle-size budget in CI. Measure with the layout harness, recovered from git history (it is deleted after the layout decision, round 70). Raised 2026-12-03 (round 69).
- **Make the map and points load as fast as possible (round 99).** The ~7.5-8.2 s to points ready on a throttled phone (4.4.1, 4.6) isn't acceptable to the maintainer and needs cutting right down; the target is to be set at the start of this work. It covers the whole first-map path, with the JavaScript item above as one part:
  - **App shell and JavaScript:** code splitting, a smaller vendor bundle, brotli-11, and render the map before non-map UI.
  - **Points file:** preload it in parallel with the JavaScript, slim its fields further, consider a binary or quantised format, and cache it at the edge with long-lived versioned URLs.
  - **Base map:** draw points without waiting for it; bundle or inline the style; preconnect to the tile host; self-host fonts; or a lighter base map (4.6).
  - **Connection and requests:** cut round trips before the first draw (redirects, `elections.json` then points in series), early hints or preload headers, and check the HTTP/2 or HTTP/3 setup.
  - **Measure** each change with the layout harness, restored from git history (`0fd881b2`), plus real-user timings from the field once available. A performance budget in CI keeps the gains.
Good ideas parked until after NSW 2027, chosen by the maintainer on 2026-12-02. Not in priority order.

**Publishing and back end**
- **Publish trigger off RQ (round 83, replacing doc 13's LISTEN/NOTIFY publisher):** SQS enqueued on commit plus a 1-minute scheduled sweep, using the version columns; remove Redis, the RQ worker and rq-dashboard; tests stop needing a live Redis. Swaps only the trigger for `publish_election()`.
- **Import model (doc 13):** the loader becomes upload, process, review, approve, apply, with a diff an admin approves before it is applied.
- **Pillow map images (doc 14):** cached Mapbox basemap plus Pillow-drawn icons; remove Selenium, Firefox and geckodriver. Includes applying to Mapbox's non-profit programme.
- **Faster GeoJSON build:** build in SQL (`json_agg` / `ST_AsGeoJSON`) or patch only changed booths, if the ~6 s federal build is too slow.
- **Scheduled stale sweep:** republish automatically when an election's data changed but didn't publish (NSW has an alarm only).

- **Failure drill on staging** (round 103): deliberately block card files, stop the RQ worker and stop Django, and check the site and alerts behave.

**Public site**
- **Card-loading refinements** (round 133), each only if measured to help: margin prefetch outside the view, fetch priority hints, and pausing or cancelling background downloads on a click.
- **Content-hashed card files with stable chunks** (rounds 83 and 131): only changed files written per publish; chunk by adaptive quadtree (or fixed Hilbert cut points) so membership stays stable.
- **Generated file-shape contract** (round 127): Python models (for example pydantic) for the published files, generating the site's TypeScript types.
- **Short-key points file** (round 127), as part of the load-speed work.
- **"Pause submissions" switch** (round 110): a pre-made, disabled Cloudflare rule that blocks the write routes with a friendly message, enabled from a phone during spam floods.
- **OpenFreeMap as a fallback base map** alongside Mapbox, possibly built in with a toggle to flip it on the fly (round 100, [doc 17](17-openfreemap-fallback-basemap.md)).
- **Electorate map images and electorate pages,** with their own share cards, for embeds and sharing.
- **Offline support:** a service worker caching the app shell and the last points file.
- **Per-booth share cards** through an edge function. Declined for NSW because a rich card can answer the question without a click-through; revisit with that in mind.
- **Documented open-data feed:** describe the published files, their shapes and a licence for external users.
- **Brotli fallbacks:** if the measurement favours pre-compressed brotli but it can't be done for NSW, store br, gzip and plain copies and choose at the edge.

**Submissions and email**
- **Per-IP rate limit in the submit function,** on top of Turnstile and the firewall rule.
- **Idempotency keys** to stop double posts.
- **Email only verified addresses** (doc 06), so the form can't be used to email strangers.
- **Re-check Cloudflare Email Service** once it leaves beta, especially for open tracking.
- **Email events per stall in the admin site** (delivered, bounced, opened), which isn't shown today.

**Testing**
- **More test types after NSW:** function unit tests, a golden test of `publish_election()` output, and others, beyond the contract and smoke tests done for NSW.

**Operations, hosting and security**
- **Backup admin and a full runbook:** a second person with access, and documented procedures.
- **Retire the VM:** run Django serverless (Mapa's approach), with the database hosted elsewhere.
- **Raspberry Pi hosting between elections,** if cloud idle costs rise.
- **Local emulation profile** in the dev stack, if the provider choice leaves it out for NSW.
- **Rotate and compress the VM's nginx access log** (round 61): monthly `.gz` files, nothing deleted (today one uncompressed file, split by hand).
- **Privacy review of logs:** whether keeping IP logs forever is acceptable; set a retention period if not.
- **Scrub emails on staging refresh:** `replace-staging-with-prod.sh` rewrites submitter emails after restore, in addition to the staging email allowlist.
- **Privacy wording on the site:** what's collected (email, IP), where it's processed, how long it's kept, how to opt out.
- **Analytics review:** consider a privacy-friendlier option than Google Analytics (GA stays as is for NSW).
- **Moderator roles:** whether approve and decline should need a stronger role than any allowlisted user (doc 06).
- **Azure AD login claim (doc 06/07):** check the Entra registration and fix the social uid claim (likely critical, depends on the Entra setting).

## 14. Considered and dropped
Kept here with the reason, so they aren't re-proposed without new information.

| Idea | Why dropped |
|---|---|
| Per-booth map images | Share cards are per election; electorate images cover embeds. |
| Live map updates (an open map polls `elections.json`) | New data on reload is enough. |
| Automatic form retry and saved draft | Showing an error, as today, is enough. |
| Immediate Discord ping from the submit function | Admins can't act until Django has ingested the stall. |
| Fast-track tip-off pings or view | Tip-offs keep today's rules. |
| Stall status on the edit form | Would need Django to push status to the store, for little benefit. |
| A pause switch for submissions and edits | Only an email pause is wanted; submissions keep being accepted. |
| Public status page | Admin-only status plus Discord alarms are enough. |
| Old numeric stall permalinks | Allowed to break. |
| Booth id redirects when the Booth/Venue model lands | Old booth links may break at that migration (reverses C14's "redirect later"). |
| Discord pending counter in the store, and its reconcile (doc 09) | The count comes from Postgres after ingest. |
| Version check and conflict handling on edits | Admins never edit stall content; edits can't change location. |
| Rollback to Django's public stall endpoints after part C | Fix forward; the endpoints are removed when part C lands. |
| Backfilling pre-switchover stalls into the store, or re-sending their edit links | Pre-switchover edit links may break. |
| Writing production storage before the switchover | Storage writes stay in staging until the migration. |
| Shadow mode in production | Shadow mode runs in staging. |
| Range requests over one NDJSON bundle (doc 08 / `project_cache/PLAN.md`) | Offsets shift on every edit; versioned objects are simpler. |
| NAT gateway for a fixed egress IP | About US$47/month; IPv6, Tunnel or the VM pull avoid it. |
| Per-booth fan-out as the default | Tiles or a fuller points file instead, decided by measurement. |
| A separate data manifest file | `elections.json` is the manifest. |

## 15. Decision log
- **2026-11-30, round 1:** scope (all public survives, admin down), map may freeze during outage, deadline is the next state election, budget $5 idle and $30 election, database IP allowlist.
- **Round 1, continued:** provider to be costed; Australia preferred; Terraform or CDK with OIDC; tiles vs fuller points file; 5-15 s freshness and no cache misses; client-side nearby; `/by_ids/` cap 20; approved-only permalinks; today's booth ids; 5 versions kept; share cards and images per booth (later reversed); one schema; edit links expire at election end; monitoring, staging and all-at-once switchover.
- **2026-12-01, round 2:** traffic guesses too high; verify prices; the database host has IPv6, `cloudflared` acceptable, VM pull still an option; email is SES with logging or Mailgun.
- **Round 3:** deadline is NSW, March 2027; traffic from Cloudflare analytics; log script written and QA'd; pricing hosts allowed.
- **Round 4:** provider waits for traffic data; firewall in election months; email and infrastructure tool follow the provider.
- **Round 5:** admins never edit stalls (conflict handling dropped); share cards per election only; past elections all published; electorate images later; no open-data feed; status page admins only; maintainer on call with a short runbook; keep RQ for NSW explored.
- **Round 6:** on-commit fix, screenshot split with Selenium, `elections.json` on election save, alarm-only staleness, official `redis:6.2`, storage writes staging-only before switchover.
- **Round 7:** switchover by late January 2027 after staging validation; no rollback to Django; security fixes only in the new functions; Turnstile and email escaping; shadow mode in staging.
- **Round 8:** ULID ids, old links break; Discord count and ping from Postgres after ingest; confirmation email immediate; editing works during an outage from the store; no sync back from Django.
- **Round 9:** `elections.json` is the data manifest, about 5 s cache, no purges; no live updates; tiles decided by load time; offline after NSW; opt-out through the queue; separate HMAC key.
- **Round 10:** hidden and test elections never published; stats with each publish; Turnstile on edits; logs kept forever.
- **Round 11:** compression measured first; form errors as today; maintainer-only access; billing alarms at $5, $20 and $30.
- **Round 12:** public fields as today's API; publishing stays live after an election ends while submissions and edits close; Mapbox search as is; tip-off rules unchanged.
- **Round 13 (2026-12-02):** old numeric stall permalinks break; admin stays on the VM and the public site moves; CORS for our domains only (as today); anyone may embed, tracked not restricted.
- **Round 14:** being on Cloudflare already counts in its favour; admin gets its own subdomain on the VM, and everything Django serves moves with it; approved unofficial booths are published like official ones.
- **Round 15:** post-NSW list (section 13) and dropped ideas (section 14) agreed.
- **Round 16:** booth id redirects dropped; code in this repo; schema generated from Django; deploys automatic on merge to `staging` and `production`, as today.
- **Round 17:** contract and Playwright smoke tests before the switchover, more after; ingest within seconds; dead letters alarmed and replayed by hand; versions kept 24 h plus the last 5, with content-hashed files; a second file for cards expected, measurement covers all three layouts.
- **Round 18:** separate optimised points file for the site; email-only pause switch; tip-off polling day in the election's own time zone; Turnstile managed mode.
- **Round 19:** upcoming elections published as details only; edit links on a new short path `/edit/{ulid}`; full-payload queue messages; submitter IP in Postgres only.
- **Round 20:** opt-out on `/opt-out/{ulid}`; refreshed email templates; approval and decline emails stay in Django; email event logs in the provider for NSW, per stall in admin after.
- **Round 21:** alarms always on: publish lag over 2 min, any dead letter, queue backlog, any function error, Turnstile failing open (if cheap), email bounce and complaint rates; load test extended to read bursts, publishing under load, outage edits and dead-letter replay.
- **Round 22:** runbook adds Django/database down; go/no-go checklist; no maintenance page; same-day removal of nginx public routes, Django stall write endpoints, public-only read views (admin's four lookups kept) and memcached (stats cache to local memory).
- **Round 23:** `elections.json` entries carry version and paths, map image URL, a submissions-open flag and published-at time; card files addressed by content hash from the points file; queue message versions must match exactly.
- **Round 24:** coordinates at 6 decimals (measured); embeds use the same files; stats keep today's shape; CDN serves stale `elections.json` on storage errors.
- **Round 25:** notify known external API users before the switchover; tell admins the new admin address; privacy wording and an analytics review go on the post-NSW list.
- **Round 26 (delivery-architect review):** tip-off rules as in the code (only run-out and red-cross are polling-day only and uneditable); email no longer editable, dropped from the store after ingest; opt-out unchanged (the flag is for Mailchimp); one "open" rule in the state's time zone; kept admin lookups require login; admin is already on its own host; a second RQ queue for screenshots and the loader (RQ stays through NSW); hiding an election drops it from `elections.json`; ingest rules (6.3a); work in four parts, small PRs, GitHub issues under an NSW 2027 milestone (created later), architect review per piece; measurement first, on the Federal 2025 fixture.
- **Round 27:** measurement uses the Federal 2025 booth fixture with synthetic stalls matching real distributions (stats query run by the maintainer); `stall.source` checked by the maintainer; production nginx server blocks live only on the VM (runbook step); load time compared for today's setup and the future layouts, against a local static server.
- **Round 28:** measurement benchmark is slow 4G on a mid-range phone; a layout must be no slower than today; card groupings compared are per booth and fixed-size spatial chunks (plus the fuller points file and tiles); today's setup reproduced as recorded responses.
- **Round 29:** staging refreshed from production with the existing `db-pg` scripts, so staging email goes only to an allowlist; staging protected; Turnstile test keys in dev and CI; the measurement harness is a one-off in `experiments/`.
- **Round 30:** staging email allowlist for NSW (ships early, as today's staging sends real emails), scrubbing on refresh post-NSW; functions report to Django's existing Sentry project, tagged by component; alarms go to the existing admin Discord channel.
- **Round 31:** old build assets kept 30 days; hard cut to published files in code, no runtime flag; queue retention 14 days; backfill checked by an automated diff against Django plus spot checks.
- **Round 32 (platform review):** Hybrid 1 leads (22/25) but the decision waits for traffic data; Python functions with a shared package; Mailgun for NSW, SES after; scoped IAM key on the VM; new AWS account; interim fallback keeping fixed Django stall endpoints if the write path is late; budget is incremental; database IPv6 persists across stop/start; hand-written JSON Schema replaces generation from Django (reverses round 16); submit tightened to the stricter noms rules.
- **Round 33:** Django to Python 3.12 before NSW; shared package inside `django/`; no Elastic IP for the database; Django's public stall endpoints fixed now in part A.
- **Round 34:** Django stays on 4.2 for NSW (5.2 LTS after); tests join CI with the serverless stack; Dependabot alerts after NSW; first pieces in order: measurement, Python 3.12, stall endpoint fixes, on-commit and screenshot split.
- **Round 35:** functions compute the open rule themselves (the flag is a UI hint); status page after NSW, a runbook command for NSW; Turnstile token fetched on Submit with a retry message, no email fallback, failures counted in Sentry; runbook in the repo.
- **Round 36:** bulk decline post-NSW; no store backups, with a rebuild-from-Postgres runbook command; IP retention a post-NSW privacy item; Full (strict) TLS between Cloudflare and CloudFront if Hybrid 1.
- **Round 37:** change freeze from the Saturday before polling day to the Monday after; maintainer always available, no break-glass; billing alarms alert only; NSW opens as usual (pre-switchover stalls' edit links break at the switchover).
- **Round 38:** switchover complete before NSW submissions open is a hard deadline; Cronitor gains `elections.json` and write-API checks; Mapbox out of scope; Discord ping rate during ingest still open (round 39: per batch).
- **Round 39:** Discord gets one ping per ingest batch, kept simple; a post-outage backlog may be throttled by Discord, which is acceptable.
- **Round 40:** secrets in SSM Parameter Store; Locust for the load test; Playwright smoke tests after each staging deploy; logs in CloudWatch with no expiry for NSW, tiering to S3 after.
- **Round 41:** about a day a week of maintainer time to end of January; built by Claude sessions and GitHub Copilot with maintainer review; Claude drafts email copy, maintainer edits; public-redesign keeps RTK Query.
- **Round 42 (scope):** NSW baseline is reads first, with Django keeping writes and the serverless write path a stretch goal; if tight, defer shadow mode and extended load tests, and content-hashed card files; measurement as soon as possible; must keep `/api/0.1` compat, stats publishing and the map image; share card may slip; Cronitor checks `elections.json` only for NSW.
- **Round 43:** in the baseline the CDN forwards the stall write routes to Django on the same hostname; today's edit and opt-out links (fixed); no Turnstile until the write path.
- **Round 44:** bringing the write path back into NSW scope stays an open option; the platform is judged on the full design, not the reads-first baseline.
- **Round 45:** write-path go/no-go once A and B are merged; traffic figures due this week; issues still later; staging is a Raspberry Pi with an SSD behind Cloudflare Tunnel (ENVIRONMENTS.md corrected).
- **Round 46:** the admin side goes fully serverless later, on Mapa's pattern (post-NSW, separate work); this counts toward the AWS-side options.
- **Round 47:** AWS region Sydney; external API users emailed from log-identified contacts plus a site note; production migration on a weekend; the measurement includes the site's own bundle size. Audit against the full Q&A record: corrected the share card (static per election route, no edge code), Django endpoints (fixed in part A, removed with part C), NSW protections (no Turnstile), the status line and the Raspberry Pi row; marked as not yet agreed the VM pull, the OIDC branch scoping, the store rebuild command and the 6.3a ingest rules; recorded that Workers Paid would be new spend and the reason for no email fallback.
- **Round 48:** Cronitor checks `elections.json` is reachable and valid (no freshness check); part A ships to production as it's ready, and only the switchover waits for the staging load test; ingest is the VM pulling from the queue.
- **Round 49:** the measurement waits for real stats; all pending inputs (booth stats, `source` check, Cloudflare figures, log script, Privacy Act check) coming soon; a slow publish is raised with the maintainer before picking a fallback.
- **Round 50:** security headers after NSW; admin gets per-election and republish-all controls; data attribution stays a note on the site.
- **Round 51:** deep links get `index.html` for known app routes and a real 404 otherwise; retired `/api/0.1` routes return 410 with a message; same-origin `/data/` paths in every environment; republish-all queues one job per election, current elections first.
- **Round 52:** open tabs and embeds update only on reload for NSW (refresh behaviour decided after NSW); a pruned version shows a reload message; an `elections.json` load failure uses today's error handling; data retention stays 24 h and the last 5.
- **Round 53:** takedowns age out of old versions normally (no purge); no versioning on the data bucket; a separate IAM user for staging; staging keeps today's hostnames.
- **2026-12-03, input:** Federal 2025 booth stats received (summary in 4.4). The measurement can now be planned (architect review first); it no longer waits on stats.
- **Round 54:** `stall.source` is dropped from all published files (it holds emails and URLs; the site never shows it), and part A stops today's public `/api/0.1` responses publishing it to anyone not logged in; admin keeps it.
- **Round 55:** `source` is hidden by serializer, not by login check: the base stall serializer leaves it out and an admin subclass adds it, so new public endpoints are safe by default.
- **Round 56:** traffic figures received (Victoria 2026; Federal 2025 Web Analytics only) and costs rerun; **platform decided: Hybrid 1** (about $0.30 a month for NSW, $0.65 federal; pure AWS would be about $32 federal).
- **Round 57:** the Privacy Act most likely doesn't apply (a volunteer-run group with no legal entity or turnover); logs and IPs keep today's retention for NSW, the post-NSW privacy items stay as good practice, and this is revisited if the small-business exemption is removed or the project incorporates.
- **Round 58:** log analysis done. No query route gets a read function: the only outside query caller (an anonymous `polling_place_names` search script on AWS Sydney, likely a per-electorate site) is retired with the 410 message; "Monibot" is the maintainer's own Cronitor check, repointed from `lookup/` to `elections.json` at the switchover.
- **Round 59:** OIDC deploy trust scoped to the `staging` and `production` branches; Cloudflare's one rate-limit rule on the write routes; the 410 body is the only notice to outside API users (no emails or site note); 410 contact is help@democracysausage.org.
- **Round 60:** measurement plan revised after the architect review: real app on a throwaway branch; scenarios are first map, single-booth click, 20-booth click in a city and zoomed out, rural nearby; site files leave out `extras` and `facility_type`; compression both computed and fully browser-timed; pass mark within 5% or 100 ms at 95% confidence.
- **Round 61:** staging protected by Cloudflare Access (service token for automated tests); nginx log rotation on the VM after NSW; Mailgun webhook host being checked (the 24K webhook calls in Federal 2025 queried by the maintainer).
- **Round 62:** the 20-booth click cap is raised, the number picked from the measurement (a 50-booth click added); browser tabs open across the switchover fail on click until reloaded (accepted, matching round 52).
- **Round 63:** the Mailgun webhook keeps all seven event types and its existing rows; it moves from the public hostname to the admin host before the switchover; part A fixes its missing-signature crash.
- **Round 64:** checked that admin needs nothing from the public hostname: admin-redesign's API and the Google OAuth callbacks are on the admin hosts; only the Mailgun webhook needed moving.
- **Round 65:** the bounce and complaint alarm comes after NSW; edit-link tokens in logs accepted for NSW, with part C moving them into the URL fragment; a failed map render keeps the last good image, a new election gets a branded fallback card with its name, and three failures in a row alert Discord.
- **Round 66:** stall ULIDs move to part A (column, backfill, ULID permalinks in Django's emails, a published approved-stall ULID lookup), so NSW permalink emails work in the reads-first baseline.
- **Round 67:** past elections get the branded fallback card as their map image at backfill; `www` redirects to the apex with a Cloudflare rule; no other public hostnames.
- **Round 68:** more maintainer time over the holidays; Claude builds and runs the layout measurement now; if the schedule slips, scope is cut first (map, cards and site data ship; compat copies, stats and images follow, served by Django meanwhile) rather than delaying NSW.
- **Round 69:** today's uncached gzip map file is left as is before NSW (no Cloudflare cache rule; the static files fix it at the switchover). If background card loading is adopted, it starts as soon as the map's points are drawn, for every visitor and in embeds too. bg-all vs bg-view is decided from the measured results alone.
- **Round 70:** a failed card-file fetch retries twice with a short backoff, then shows today's "hit a snag" card with a Try again button. The click cap stays at 20 (reverses round 62). The measurement harness is deleted once the layout is decided, leaving the summary in 4.4.1 (it stays in git history). Chunks stay at about 100 booths; no size tuning before NSW.
- **Round 71:** a full dress rehearsal of the switchover on staging (all past elections published, the go/no-go checklist and the CDN flip, timed) a week or two before production, with the runbook fixed from what breaks. NSW polling day: a one-page runbook (alarms, republishing, pausing stall submissions, the Cloudflare and AWS consoles) and the maintainer on call watching Discord alerts. Success after NSW means no public outage on polling day, hosting cost under target, and a first map faster than today, measured on real visitors (Cloudflare Web Analytics), not just in the lab. GitHub issues are drafted after the measurement decides the layout.
- **Round 72:** the maintainer is the only person with AWS and Cloudflare access (the bus-factor risk is accepted for now). A short current-state `ARCHITECTURE.md` (2-3 pages, distilled from this doc) and the polling-day runbook go at the repo root; this doc stays as the decision history. Legacy frontends and dead folders are deleted after NSW (they stay in git history). After NSW, each next state election is the deadline, in smaller steps, rather than working toward Federal 2028 as one target.
- **Round 73:** Google Analytics is dropped; Cloudflare Web Analytics covers visits and real-user load times. Sentry stays as configured: the project has a sponsored Sentry plan, so polling-day quota isn't a concern. OpenFreeMap is evaluated now as a replacement for the Mapbox base map (look, labels, performance, licensing and attribution), before NSW. Polling-day problems are announced on social media only; no on-site banner.
- **Round 74:** OpenFreeMap replaces Mapbox's base map for NSW only if it looks as good (side-by-side screenshots of Sydney, regional NSW and the state view with the sausage icons, judged by the maintainer) and loads no slower (first map in the throttled harness, base map included). Address and place search stays on Mapbox's Search Box API. Usage events are wanted without GA: a handful of privacy-friendly, cookie-free events (searches, clicks, filters) via a tool such as Plausible or a small self-hosted counter, to be chosen. Real-device testing uses a device cloud (BrowserStack-style, open-source plans) before the switchover: map, card, search and stall submission.
- **Round 75:** usage events go through Cloudflare Zaraz (edge-side, free tier, no extra script origin). Claude builds the OpenFreeMap evaluation after the background-load run: a style as close to today's map as possible, side-by-side screenshots, and a harness run with the base map on; the maintainer judges the look. Device-cloud set: an older Android on Chrome, a recent and an older iPhone on Safari, and desktop Firefox. The switchover is done quietly, with no public announcement.
- **Round 76:** the new AWS account starts with an AWS Budgets alarm, a CloudTrail management-events trail and a region lock (Sydney, plus us-east-1 for CloudFront certificates). **Infrastructure is Terraform for both AWS and Cloudflare** (cache rules, rate limit, redirects, Access), replacing CDK; Mapa's OIDC pattern is reused in Terraform form. Staging shares the production AWS account in separate, prefixed stacks.
- **Round 77:** root MFA and no root keys are the maintainer's standard practice (not written into the plan). Terraform state lives in a versioned, encrypted S3 bucket in the new account with native S3 locking, bootstrapped once by hand. GitHub Actions posts the plan on each PR and applies on merge to `staging` or `production` through OIDC. Before NSW Terraform manages only what the project adds; the existing Cloudflare zone, the VM and its database are imported after NSW.
- **Round 78:** Lambda functions ship as **container images** (Python 3.12, so Django and the functions match; one Dockerfile covers Pillow and its fonts). Validation and HMAC code shared with Django lives in a small package in the repo (for example `shared/demsausage_core/`), installed into Django and the images, tested once. Function tests: pytest with moto in CI, or straight to staging; either is acceptable, decided when part C starts (no LocalStack). **GitHub Actions CI comes in part A** for the existing tests: Django with Postgres+PostGIS and Redis service containers, plus the frontend typecheck and build, required on PRs to `staging` and `production`.
- **Round 79:** images live in ECR in the new account, with a lifecycle rule keeping the last ~10. The stall-submit function gets provisioned concurrency (1 instance) around polling day, otherwise cold starts are accepted. Part A's CI blocks merges on Django tests, the frontend typecheck and build, lint (ruff and biome) and `makemigrations --check`. PRs are reviewed by Claude (`/code-review`) first, then the maintainer approves and merges.
- **Round 80:** provisioned concurrency is a Terraform variable, flipped by PR the week before polling day and off the day after. Django 5.2 stays after NSW. No extra RQ worker monitoring beyond the publish-lag alarm. The database EC2's current backup setup is trusted for NSW (no restore test or extra dump).
- **Round 81:** function logs in CloudWatch are kept forever until the post-NSW log tiering, with alarms on errors. Candidate Discord alerts: publish lag or a stale election, function errors, a non-empty dead-letter queue, and the budget alarm; **provisional**, as the maintainer will review the code and architecture complexity they add before confirming the scope. The load test keeps about 200 submissions a minute (generous). Spam: Turnstile plus the Cloudflare rate-limit rule on write routes is enough for NSW.
- **Round 82:** the privacy and about wording is updated at the switchover (no cookies, Cloudflare analytics and Zaraz events, Sentry for errors, what submitters' emails are used for). No S3 versioning on published files: republishing from Postgres is the recovery. Data attribution stays as today. An accessibility check goes on the post-NSW list.
- **Round 83:** **layout decided from the measurement** (4.4.1): light points, card files in chunks of about 100 booths, the chunks in view loaded in the background once the map is drawn. Rural nearby's under-10 ms miss is accepted. **Part A fixes client-IP extraction** (`signals.py:86-97`, which 500s on three `X-Forwarded-For` hops once CloudFront is in front) with one shared `get_client_ip()` helper: trust `CF-Connecting-IP` only with the secret origin header, with tests for 1-3 hops and a missing header (doc 16 row 1). **Publishing is made idempotent in the NSW work:** `queue_election_publish()` bumps `Elections.data_version` in the caller's transaction, and `publish_election()` skips when already published at that version (doc 16 row 2). **After NSW, doc 13's LISTEN/NOTIFY publisher is skipped:** RQ moves to SQS on commit plus a 1-minute scheduled sweep, with no always-on process.
- **Round 84:** the shared Python package is `shared/demsausage_core/`, a top-level package with its own `pyproject.toml` (6.5 updated). **Part A checks Postgres TLS** (production `ssl = on`) and sets `sslmode=require` in Django. The loader's federal-size run time is read from existing load logs (`experiments/loader_duration.sql`) before NSW, to judge Lambda vs Fargate later. **Terraform is laid out for the post-VM future now:** a reusable static-site module (public now, admin later), the Django origin as a variable, and the VM's IAM user in its own module (doc 16 row 6).
- **Round 85:** IPv6 checked (doc 16 §3.1): Mailgun, Discord and Mapbox are IPv4-only; the rest have IPv6. Post-NSW that's handled by SES (dual-stack) for email, and an outbox or CloudWatch→SNS for Discord, with no NAT. Operational and scheduled tasks are built as non-interactive management commands with JSON output, run today with `docker exec`, and later from a GitHub Actions "Run command" workflow or EventBridge through a management Lambda. The staging email allowlist and HTTP timeouts live inside `mailgun.send()` and the Discord sender. **Where Postgres lives after the VM is deferred**; options include the shared EC2, managed, or the maintainer's Raspberry Pi outside election periods.
- **Round 86:** the post-NSW Pillow map renderer reads the published points file, not Postgres, so it runs outside the VPC with Mapbox access (doc 14 to be updated; doc 16 row 11). **Postgres on the maintainer's Raspberry Pi outside election periods is a serious option.** Checked against the NSW plan: nothing in it blocks this. `DB_HOST` is already an environment setting (`settings.py:209`). Part A's `sslmode=require` makes a home-hosted database safer. The NSW ingest pulls from SQS, so it doesn't care where the database is. The new account's Terraform doesn't hard-code the database (doc 16 row 7, deferred). The real constraint is after NSW: no-NAT VPC Lambdas can only reach the Pi over public IPv6 with a firewall allowlist (a tunnel client doesn't fit Lambda), and the data has to move before and after each election. Still open: whether runbook tasks are admin buttons only, and how the planned election ops dashboard relates to alerts.
- **Round 87:** runbook tasks are management commands underneath, with admin buttons for the common ones (republish, status, replay) calling the same code, and a GitHub Actions "Run command" workflow as the break-glass path when the admin is down. Alerts feed the maintainer's existing election ops dashboard (it lives elsewhere; details to come), and urgent alarms still push to Discord through CloudWatch → SNS → a non-VPC Lambda. The Pi has public IPv6 at home, so a post-NSW serverless admin could reach it through a firewall allowlist of the Lambdas' IPv6 ranges.
- **Round 88:** the election ops dashboard is half-built in this repo, with hosting not decided. The new stack feeds it through an authenticated admin API endpoint (publish state, queue depth, recent errors), not a published file. If the Pi hosts Democracy Sausage's database off-season, data moves by a timed, rehearsed `pg_dump`/restore runbook with writes paused. **Mapa's database moves to the Pi permanently** (corrected in round 120: Mapa's app stays serverless; only the shared database moves), so the shared database EC2 would later serve only Democracy Sausage in election periods.
- **Round 89:** the ops dashboard is elsewhere (not the election-benchmark branch); for NSW it needs only a status endpoint (per-election publish version, lag and last error, plus queue depth and dead-letter count if part C lands). **Democracy Sausage's database also moves to the Pi outside elections**, so the database EC2 is only needed in election periods. Next build work: the OpenFreeMap evaluation.
- **Round 90:** OpenFreeMap evaluation. Today's look comes from screenshots of the live site (read-only page views, about 10 loads). A heavier bundle (vector rendering via `ol-mapbox-style`) is acceptable if first map still passes the no-slower-than-today mark. Positron is the starting style, recoloured toward the Mapbox Studio style. Views: Sydney CBD at zoom 15, Greater Sydney at zoom 10, a regional NSW town, the NSW state view at zoom 6, and the whole country.
- **Round 91:** for each election, Democracy Sausage's database moves from the Pi to the election-period host before the loader runs, and back a few weeks after polling day once stats are final. A Pi outage off-season is acceptable: the public site reads static files, so only admin work stops. Pi database backups are already handled. How the admin reaches the Pi (IPv6 allowlist vs a tunnel) is being compared.
- **Round 92:** the maintainer's home IPv6 prefix is static, so the Pi needs no DDNS. The ops dashboard's status endpoint sits behind Cloudflare Access, like staging. The NSW facts in the docs are right. How the admin reaches the Pi (IPv6 allowlist vs tunnel) is still open, with the comparison shown to the maintainer.
- **Round 93:** the admin reaches the Pi's Postgres over **IPv6 with an allowlist and TLS**: one router firewall rule plus `pg_hba.conf` limited to the VM's and (after NSW) the VPC's IPv6 ranges, with `sslmode=require`. No tunnel; the static prefix means no DDNS. It's the only option that also works for no-NAT Lambdas. Tailscale for the maintainer's own laptop is optional and separate.
- **Round 94:** the election-period database is a **managed Postgres service** rather than the EC2. Candidates: AWS RDS or DigitalOcean Managed PostgreSQL, both with PostGIS, billed hourly so it runs only around each election. Cloudflare has no managed Postgres (D1 is SQLite, and Hyperdrive only pools connections to a Postgres hosted elsewhere). Which one is to be decided. The first Pi move is after NSW, as a runbook rehearsal. Ops dashboard hosting is undecided. **Next deadline after NSW, researched:**
- **Round 95:** between NSW and a federal election (possibly from August 2027), **part C (serverless writes) and the managed election database must land**. Retiring the VM can wait. The Pi move still happens right after NSW, as a rehearsal, and the database moves back for the federal election. Managed database prices for a ~3-month federal period (about 2,190 hours), from third-party price lists, to verify on the vendors' pages:
- **Round 96:** the ops dashboard is for **election-day monitoring**, used by the maintainer and one or two of the team. It **must keep working when the admin or the database is down**, so it can't rely on the admin status endpoint alone (round 88). Its code is on a branch on the maintainer's laptop, to be pushed on a weekend. Hosting is still under discussion.
- **Round 97:** dashboard hosting is **Cloudflare Pages + Access or S3/CloudFront + Access**, chosen once the maintainer has described its architecture. It draws health data from **a real mix of sources**. It is the **alert inbox**, keeping alert history, not just showing current states (Discord still pushes). When its branch is pushed, Claude reviews it against this plan and folds it into doc 15.
- **Round 98:** the layout measurement harness is deleted (as round 70 planned). The results stay in 4.4.1, and the harness is in git history at `0fd881b2`.
- **Round 99:** a post-NSW piece of work to make the map and points load as fast as possible (13). About 8 s to points ready isn't acceptable; the target is to be set when the work starts. Not in NSW scope.
- **Round 100:** OpenFreeMap becomes a candidate **fallback base map** alongside Mapbox, for when we can't or don't want to use Mapbox. It's post-NSW, written up in doc 17, including whether to build it in with a toggle that flips the base map on the fly. NSW keeps Mapbox unchanged.
- **Round 101:** the ops dashboard today is a single Python script that generates a static HTML file. It pulls from every third-party and internal service it can: Sentry, Cloudflare, Postgres directly, the RQ API, Mailgun and others. Its job is election-day monitoring, and it must survive the infrastructure being down, so it can't run as part of admin. Running it locally is acceptable, but sharing it with one or two others is wanted. Because the script holds API keys, it needs either keys baked into the page (not recommended: anyone with the page has the keys) or a small backend that collects the stats and serves them to the page. Design in progress.
- **Round 102:**
  - **NSW code freeze 4 weeks before polling day** (end of February 2027): fixes only after that.
  - **Database sizing:** `FEDERAL_ELECTIONS.md` and `STATE_ELECTIONS.md` show the database EC2 at 1 vCPU / 2 GB (t2.small) normally, raised to 2 vCPU / 4 GB (t2.medium) for state elections and 4 vCPU / 16 GB (t2.xlarge) for federal. The maintainer thinks that's already overkill, and more so once public reads come from cached files, leaving Postgres with only admin, publishing and ingest. So the managed election database is costed at the **2 GB tier** (RDS t4g.small about US$115-120 or DigitalOcean 2 GB about US$91 for 3 months), with a resize up only if load tests or the federal loader need it.
  - **No backup geocoder:** doc 17's fallback covers the base map only.
  - Build work waits; keep designing.
- **Round 103:** NSW sizing for the backend VM and database is decided from the staging load test, not upsized by default. The Mapbox token's URL restriction is to be checked (inputs checklist §6). A deliberate failure drill on staging is post-NSW. The 2 GB managed DB tier is questioned as low; sizing waits on Federal 2025's real CloudWatch figures (inputs checklist §7).
- **Round 104:**
  - **Building starts the week of 7 December 2026**, beginning with part A. Remaining design questions run alongside.
  - **Who builds:** Claude in cloud sessions, one issue per session, as small PRs the maintainer reviews and merges. GitHub Copilot may also take some issues. The maintainer's time goes on review, console steps and decisions.
  - **Django tests get a GitHub Actions job in part A,** with Postgres/PostGIS and Redis service containers, to catch regressions from the Python 3.12 upgrade and the endpoint fixes.
  - **The sizing load test runs on a temporary production-sized clone in AWS** (VM and database matching production, loaded with synthetic data (round 140)), torn down afterwards. Staging stays on the Pi for functional checks.
- **Round 105:**
  - **A docs-only PR into `staging`** gets the design docs onto the working branch, so build sessions can read them. **`staging` is the working branch; `main` is dead** (the maintainer, 2026-12-04). Build sessions and PRs start from `staging`.
  - **Part A issues are drafted as a file first** (doc 18) for the maintainer to edit; then they're created in GitHub.
  - **Each issue is fully self-contained,** so Claude or Copilot can start cold.
  - **The Python 3.12 upgrade is minimal:** the base image and only the dependency bumps 3.12 needs. Django stays on 4.2.
- **Round 106: re-check against `main`, `staging` and `production` (2026-12-04).**
  - **The code analysed all along is the live code.** This branch is based on `staging` (0 commits behind). `production`'s tree equals `staging`'s apart from docs 13-14. `main` is `staging` as of September 2024 plus 920 Dependabot lockfile bumps and nothing else. No analysis read `main`, so no code finding or design decision changes.
  - **But repository automation points at `main`:** it's the GitHub default branch, and Dependabot (`dependabot.yml`), its auto-merge workflow, CodeQL (`codeql-analysis.yml`) and the push trigger of `linkage_diff_tests.yml` all target it. So **the live code has had no automated dependency updates or code scanning since September 2024.** `dependabot.yml` also names the old ecosystems (pip/poetry for `/django`, npm for the CRA `/admin`), while live code uses uv (`django/uv.lock`) and pnpm (`public-redesign`, `admin-redesign`). Copilot's coding agent and new cloud sessions start from the default branch, so they would build on dead code.
  - **Real audit of the live lockfiles** (pip-audit on `django/uv.lock`, `pnpm audit --prod` on the two redesign apps):
    - **Django side:** 21 advisories in 4 packages: Django 4.2.30 (9), DRF 3.17.2 (3), social-auth-core 4.9.1 (7) and social-auth-app-django 5.4.3 (2).
      - **Every fix needs Django 5.1 or later:** Django 4.2 is end-of-life, DRF 3.18.2 needs Django 5.2, and social-auth-app-django 5.6 needs Django 5.1. So "Django stays on 4.2 for NSW" means none of these can be patched before NSW.
      - **Checked against the code:**
        - the Django advisories mostly hit features not in use (cache middleware, signed cookies, `GDALRaster`, `DomainNameValidator`); the GeoDjango ones are low risk;
        - two DRF ones are unauthenticated denial of service (Accept-header parsing, and bypassing the upload memory limit) and apply to every Django route until the switchover, and to write and admin routes after it;
        - the social-auth ones mostly cover backends not in use (SAML, OIDC, VK, LINE).
    - **public-redesign:** 0 critical, 5 high (react-router open redirects, lodash `_.template`, js-cookie), 11 moderate.
    - **admin-redesign:** 1 critical, 16 high, 28 moderate, many of them in dev-server tooling (vite, esbuild, rollup) that `--prod` still lists.
  - **New finding, unrelated to branches: likely admin account takeover through Azure AD ("nOAuth").** `demsausage/app/auth.py` `social_uid` uses `response["email"]` as the Azure AD user id. `AzureADOAuth2` uses the multi-tenant `common` endpoint. And admin access is an email allowlist (`AllowedUsers`). In Azure AD the `email` claim can be set by the admin of *any* tenant and isn't proof of owning the address, so someone with their own tenant could set a user's email to an allowed admin's address and sign in as that admin. Admin can approve stalls and read submitters' emails and IPs. Microsoft has stopped issuing unverified email claims by default since mid-2023, but older app registrations may still get them. **Needs verifying** (the app registration's age and settings), and fixing in part A either way: use the immutable `oid` (plus `tid`) as the uid, pin the tenant if only one organisation's accounts are used, and require a verified email.
- **Round 107:** **Django stays on 4.2 through NSW** even with the 21 known advisories; the upgrade to 5.2 stays post-NSW. Exposure narrows at the switchover, when public reads leave Django, and Cloudflare's rate-limit rule covers the write routes. **Dependabot auto-merge is off until after NSW;** every Dependabot PR into `staging` is reviewed by hand.
- **Round 108:** whether to keep Microsoft (Azure AD) login depends on who uses it; the maintainer isn't sure. `experiments/azure_login_usage.sql` (read-only) gives counts by provider and latest sign-in. If nobody uses Microsoft, A19 becomes "remove the Azure AD backend"; otherwise fix with `oid`/`tid` and a pinned tenant. Once `staging` is the default branch, **`main` is tagged (for example `archive/main-2026-12`) and deleted.** The old Dependabot PRs and alerts on `main` are left alone.
- **Round 109:**
  - **Part B switches outright:** the read-path branch of `public-redesign` reads only the published files, with no build flag for today's API. It merges at the switchover.
  - **Sentry browser performance and Web Vitals are on for the public site for NSW,** sampled at about 10-20% of page loads, giving a real-world load-time baseline for the post-NSW speed work.
  - **One person (the maintainer) responds on polling day,** so the runbook and alerts are written for one person.
  - The question of switching Microsoft login off as a stopgap was skipped and stays open.
- **Round 110:**
  - **Phone pushes on polling day only for "site down or publishing stalled":** `elections.json` stale beyond about 2 minutes, points-file errors at the edge, the publish-lag alarm, and a 5xx spike on the write routes. Everything else goes to Discord and the dashboard inbox.
  - **Part B is tested on the Pi staging site** before the switchover, reading staging's published files.
  - **No Sentry Session Replay** (privacy: the add-stall form holds names and emails).
  - **A "pause submissions" switch is post-NSW.**
- **Round 111:**
  - **Part B is tested locally,** not on the Pi staging site (revising round 110): the Vite dev server reads a folder written by `publish_election()`'s local sink. Real-infrastructure testing comes with part D's staging stack and the dress rehearsal.
  - **The Pi hosting staging, Mapa's database and the Democracy Sausage database between elections is fine.**
  - Open, skipped: which channel phone pushes use. (What data Pi staging holds was answered in round 138: production copies.)
- **Round 112:**
  - **Review capacity:** about 3-5 small PRs a week now, and more over the Christmas block. Agents pace their work to that.
  - **Claude and Copilot are treated as interchangeable** for issues; the maintainer assigns either. Both need the same project instructions (`.github/copilot-instructions.md` and a `CLAUDE.md`).
  - **Part B's read path is tested by hand for NSW;** Playwright automation comes after.
  - **AWS budget:** US$20 a month, plus a cost-anomaly alert for daily spikes, on the new account.
- **Round 113:**
  - **Switchover on the weekend of 16-17 January 2027,** giving about three weeks' margin before NSW submissions open (6-13 February).
  - **Polling-day dress rehearsal on staging on the weekend of 20-21 February,** a week before the end-of-February freeze.
  - **Agent rules live in one `AGENTS.md`;** `CLAUDE.md` and `.github/copilot-instructions.md` point to it (added in the A0 PR).
  - No weekly progress note.
- **Round 114:** GitHub now blocks `pull_request_target` on public repositories by default, so `dependabot-auto-merge.yaml` failed to start on every PR. It's **deleted** (in PR #4646), which carries out round 107's "auto-merge off until after NSW". **The policy isn't loosened:** `pull_request_target` runs with write access, which is risky on a public repository. If auto-merge comes back after NSW, use GitHub's documented pattern instead: `on: pull_request` with `if: github.event.pull_request.user.login == 'dependabot[bot]'`, write permissions for that job, patch updates only, and CI required.
- **Round 115:**
  - **Triage requested:** the maintainer asked for a re-triage of every item against the 16-17 January switchover; the recommendation is in doc 18 ("Triage"), awaiting confirmation. It recommends deferring A2 (Python 3.12) and A8 (ULIDs) to after NSW, and moving to 30-31 January rather than cutting more if needed.
  - **Terraform (part D) starts next week,** in parallel with part A.
  - **The maintainer creates the AWS account this week,** following doc 19's checklist.
- **Round 116:** the triage is accepted, with the security fixes moved earlier. A4-A7, A9 and A10 land in the first two weeks, before the publishing chain, because they fix live problems and change serializers the publisher reuses. A4+A5 and A6+A10 ship as paired PRs. The publishing chain runs in the holiday block, and the week of 4 January is a buffer before the 16-17 January switchover. The schedule is in doc 18.
- **Round 117:**
  - **Issues are created in rolling batches,** about two weeks' worth at a time from doc 18's schedule, once #4646 is merged.
  - **Claude (this coordinating session) starts the build work** for each issue, as a mix of Claude cloud sessions and Copilot assignments. The maintainer reviews the PRs.
  - **Urgent fixes in the freeze and on polling day take the normal path, fast:** a PR to `staging`, a quick check on staging, then a PR from `staging` to `production`. No shortcuts.
  - **Part B's local fixture depends on where the work happens:** in cloud sessions, from a phone, it's the Federal 2025 public points file with synthetic card text (generated by a script, never committed). On the laptop in VS Code, it's a local publish from a dev database once A14/A15 exist.
- **Round 118:**
  - **Routing:** Copilot gets small isolated fixes (A7, the Redis swap, A9, A6+A10). Claude sessions get A0, A1, A3, A4+A5, A19, the publishing chain, part B and Terraform.
  - **At most 2-3 build sessions run at once.**
  - **Ready PRs are announced in the coordinating session,** with the PR link and what to check, plus GitHub's review request.
  - **Every agent PR gets an agent code review first,** and its findings are fixed before the maintainer reviews it.
- **Round 119:**
  - **Protecting the `staging` branch is decided after NSW.**
  - **A `copilot-setup-steps` workflow goes in the A1 PR,** reusing A1's Postgres/PostGIS and Redis services so Copilot can run the tests itself.
  - **Build agents never get staging or production credentials:** anything touching real infrastructure goes through CI or the maintainer.
  - **Each PR updates `ARCHITECTURE.md` and the runbook where behaviour changes;** doc 15 stays the design record.
- **Round 120:**
  - **The polling-day runbook is phone-friendly Markdown** in `docs/runbooks/`: short numbered steps and copy-paste commands, readable on GitHub mobile. `FEDERAL_ELECTIONS.md` and `STATE_ELECTIONS.md` fold into one election runbook (before, polling day, after), and the old files point to it.
  - **NSW polling places are probably loaded about 5 weeks before polling day** (around 20 February 2027). That's after the switchover and after submissions open. So **the first big real load goes through `publish_election()` on production,** in the same week as the dress rehearsal (20-21 February) and just before the end-of-February freeze. The rehearsal should include a federal-size load on staging, run before the real one.
  - **Correction: Mapa itself stays serverless;** only the database it shares with Democracy Sausage moves to the Pi.
- **Round 121:**
  - **Before the NSW load, stalls come in through the usual unofficial-stalls path:** admin approval creates the polling place (`stall_unofficial_views.py:257`). The `PollingPlaces` post-save signal already queues a publish (`signals.py`), so the new path publishes these early booths with no extra work. A11 includes a test for this path.
  - **The NSW load runs on staging first, then production, the same day,** with the same file, comparing published files and timings.
  - **Fixes to loading and publishing are exempt from the end-of-February freeze;** it blocks features, not those fixes.
  - **No NSW-specific features:** the loader handles it like other state elections.
- **Round 122:**
  - **Analytics stay as they are:** Google Analytics and Cloudflare Web Analytics in the static build. The post-NSW Content-Security-Policy must allow both.
  - **NSW success means all four:** no outage on polling day; freshness held (approved stalls visible within 5-15 s); AWS cost within the US$20 budget; and less of the maintainer's time on polling day (no firefighting, no manual resizing).
  - **A post-NSW review the week after,** drafted by Claude from logs, alarms, Sentry and the maintainer's notes, measured against those four. It feeds the federal plan.
  - **No "updated N minutes ago" text on the site** (the `published_at` field is still published).
- **Round 123:**
  - **The maintainer's polling-day time is judged afterwards,** with no log kept.
  - **Freshness is measured from the publish columns:** `data_changed_at` to `published_at` for every publish, plus the CDN cache time, charted in the post-NSW review.
  - **A hosted dashboard collector for NSW is nice to have, not essential:** the laptop script is the fallback. It goes after bucket 2 work, only if there's room in February.
  - **Election-month costs are checked by hand** by the maintainer, on top of the anomaly alert.
- **Round 124:** **no format version in the published files**: the site and its data path deploy together, so they can't drift apart. **The publisher is tested with golden files:** a small fixture election is published to the local sink, and every file is compared byte for byte with checked-in expected output, so any shape change shows in the PR diff. Brotli serving and the Terraform layout are being discussed.
- **Round 125: brotli serving and the Terraform layout.**
  - **Site files are stored as brotli-11 only** (`Content-Encoding: br`). **The `/api/0.1` compatibility copies are stored uncompressed,** and Cloudflare compresses them to whatever each client accepts. Checked on 2026-12-05:
    - **What the app needs:** `public-redesign` builds with Vite 6.1 (lockfile) and no `build.target` or legacy plugin. Vite 6's default `modules` target is `es2020, edge88, firefox78, chrome87, safari14` (from Vite 6.4.6's `ESBUILD_MODULES_TARGET`, unchanged across 6.x). So the app's JavaScript already needs at least Chrome 87, Firefox 78, Edge 88 or Safari 14 (iOS 14). The `browserslist` in `package.json` is left over from Create React App; Vite ignores it.
    - **When browsers got brotli** (caniuse data, `caniuse-lite` 1.0.30001830): Chrome 50, Firefox 44, Edge 15, Safari and iOS Safari 11, Samsung Internet 5. Android's old stock browser (4.4) and Opera Mini never got it, and can't run the app's JavaScript either. Every engine got brotli years before it could run the app, so **any device that can run today's site can decode brotli.**
    - **Older mobiles:**
      - iPhones stuck on iOS 12 (5s, 6) have brotli but are already below the app's Safari 14 floor, today, independent of this change.
      - Android Chrome and WebView update separately from the OS, and versions still installed on old devices (Android 7-9) are far past Chrome 50.
      - Samsung Internet 5+ has brotli.
    - **The rest** (proxies or antivirus that strip `Accept-Encoding`, scripts, very old clients) is covered by Cloudflare. Its content-compression docs (developers.cloudflare.com, "Content compression", updated 25 November 2026) say it "can receive content from your origin server with Brotli or Gzip compression and serve it to visitors uncompressed (or vice versa)", and keeps br end to end only when "the visitor browser (or client) supports the compression algorithm". So a client that doesn't send `br` gets the file decompressed at the edge.
    - **Two conditions to keep:** never set `Cache-Control: no-transform` on site files (it stops Cloudflare converting), and keep Cloudflare features that rewrite content (Rocket Loader, Email Obfuscation, Automatic HTTPS Rewrites and the others in that doc) off for `/data/*`.
    - **Staging check (part D):** `curl` a card file with no `Accept-Encoding`, with `gzip` only, and with `br`. Expect plain JSON, gzip and br respectively.
  - **Terraform: shared modules plus one root folder per environment** (`infra/modules/`, `infra/envs/staging`, `infra/envs/production`, `infra/bootstrap`, `infra/account`), each with its own state, following HashiCorp's guidance that workspaces don't suit environments with separate credentials.
- **Round 126:**
  - **The browser-stats check is in the inputs checklist** (§8): Google Analytics 4 browser and OS versions for Federal 2025 and SA 2026.
  - **The `browserslist` leftover is fixed early** (new issue A20, week of 7 December). It has no effect today: Vite reads `build.target`, not `browserslist`. The only reader in the lockfile, Babel's compilation-targets helper, comes through an unused `@vitejs/plugin-react` (both apps import the SWC plugin). Builds with and without the field are byte-identical. A20 sets `build.target` explicitly to today's floor, deletes the field, and removes the unused plugin.
  - **Brotli conversion:** Cloudflare's docs explicitly cover brotli to uncompressed. Whether it re-encodes brotli as gzip for gzip-only clients isn't stated outright, so the part D staging check tests it. Either outcome is readable.
- **Round 127:**
  - **The points file keeps today's property names plus `cf`** for NSW, as measured. Short keys move to the post-NSW speed work.
  - **The publisher and the site agree on file shapes through hand-written TypeScript types plus the golden files.** Part B's tests load the golden fixture files, so a shape change breaks both sides. After NSW: Python models (for example pydantic) generate the TypeScript types.
  - **Local dev serves published files from an nginx container** in the dev compose stack, with production-like headers (including `Content-Encoding: br` for the brotli files).
  - **`publish_election()` writes one structured JSON log line per run:** election, version, booth count, files written, bytes, and timings per stage (query, build, upload, flip, prune). It feeds the freshness chart and the dashboard.
- **Round 128:** **version folders are named by the published version number** (for example `/data/58/v143/`), matching `published_version`. **If a storage write fails, the whole publish is retried, 3 times with backoff.** `elections.json` flips only after every file is written, so a half-written version is never visible. After the retries, `last_publish_error` is recorded and the lag alarm fires.
- **Round 129: no midnight job.**
  - The site works out whether an election is open from its polling day and state time zone in `elections.json`, using the same rule as Django and the functions (5.3). Nothing is rewritten at midnight; the published flag is dropped.
  - **Upcoming elections:** the upcoming file lists every future hidden election, not test elections, with its public details (id, name, date, jurisdiction). The site picks which to show, within 12 weeks.
  - **Hidden future elections become visible in the file as soon as they exist with a future date.** That's accepted (round 130): `is_hidden` means "set up, not live yet", which is exactly what the upcoming panel shows, and real election dates are public anyway. To keep an election private while preparing it, leave it as `is_test`, which is never published.
- **Round 130:** the upcoming file publishes **every future hidden, non-test election**, and the site filters to 12 weeks. Accepted that this shows set-up elections earlier than today's 12-week API window. `is_test` is the way to keep an election private until it's ready. No new field.
- **Round 131: chunking.**
  - **For NSW, card chunks use Hilbert-curve order, about 100 booths per chunk,** as measured.
  - **The site's chunk loading is written by us,** about 60-90 lines (cache, retry, background loading). It doesn't use OpenLayers' loading strategies, since card files aren't map features.
  - **Voronoi and size-constrained k-means were considered and set aside:** every point already carries its chunk key, so no coordinate-to-chunk lookup is needed. Constrained k-means can cap sizes, but clusters reshuffle when booths change, need a seeded solver dependency inside every publish, and promise only a small, unmeasured cut in files per view.
  - **With content hashing (post-NSW), consider an adaptive quadtree** (split until a square holds 100 booths or fewer), or Hilbert with cut points fixed at first load. Then a booth change rewrites only its own chunk.
  - **Newly visible chunks load after a pan or zoom** (rounds 132-133), with no queue or concurrency limit.
- **Round 132:** (superseded by round 133) margin prefetch with priority rules.
- **Round 133: card loading kept simple for NSW,** about 40-50 lines in the site:
  1. Load the points file and draw the map.
  2. After the first draw, fetch the chunks covering the view (the measured bg-view).
  3. After a pan or zoom settles, fetch any newly visible chunks.
  4. On a click, use the cached chunk, or join its in-flight request, or fetch it. Retry twice, then show the "hit a snag" card (round 70).
  
  There's no download queue or concurrency limit: a view needs only a handful of small files, and HTTP/2 fetches them in parallel. **Moved to the post-NSW speed work, and added only if a measurement shows they help:** prefetching chunks just outside the view, fetch priority hints, and pausing or cancelling background downloads on a click.
- **Round 134:** **pruning is simplified:** after each publish, delete version folders older than 24 hours except the current one, with no "last 5" bookkeeping. Rollback means republishing. **All the `/api/0.1` compatibility routes in 4.3 stay for NSW.** **Stats are republished with every publish,** if A16 measures the query as fast. 
- **Round 135: A13 simplified.** The screenshot leaves the publish job and is queued after each publish. **No throttling code:** the repo's own RQ deduplication (`CustomQueue.enqueue_call`, `_ensure_task_is_unique_in_scheduled_jobs`) already keeps it to at most one running and one waiting per election. That corrects the earlier reading of `rq_utils.py:139`. Screenshots and the loader run on a **second queue with its own worker**, so a publish never waits behind them. Whether back-to-back screenshots are too much load on polling day is checked in the sizing load test.
- **Round 136:**
  - **No memcached sink:** production keeps today's job body until the switchover. The new publisher runs locally and on staging, with local and S3 sinks, and takes over in production at the switchover through one setting.
  - **The publishing code stays in one module,** `app/sausage/publishing.py`.
  - ~~Golden-file tests use a slice of real public data~~ (reversed in round 142: fully synthetic).
  - **Admin's "clear cache" action becomes a "Republish" button** on the election, calling `queue_election_publish()`. A "republish all" management command covers the backfill and emergencies.
- **Round 137:**
  - **Card-file fetch failures go to Sentry twice:** on the first failure, and again if the request still fails after the two retries (when the "hit a snag" card shows). Each event carries the URL, status and attempt number.
  - **The `/api/0.1` compatibility copies keep today's CORS behaviour:** only the origins Django allows today (`ALLOWED_HOSTS_AND_WHITELIST`), set at the edge. Loosen later if anyone asks.
  - **Site caching:** `index.html` with `no-cache`, so it's always revalidated and deploys show immediately. Hashed JS and CSS are immutable for a year.
- **Round 138:**
  - **Staging and dev always hold copies of production data with real elections,** so there's no setting to publish test elections; the publisher never publishes them anywhere.
  - **This also answers round 111's open item:** staging holds real personal data (submitter emails and IPs). Three earlier decisions matter more as a result:
    - the staging email allowlist (A10);
    - no staging credentials for agents (round 119);
    - the load-test clone using a synthetic or scrubbed dump (round 104).
- **Round 139:**
  - **Staging goes behind Cloudflare Access,** since it holds real personal data. It's free for a few users: a Terraform resource in part D, or set up by hand sooner.
  - **Part C stays a stretch goal for NSW.**
  - **Cloud agent sessions never see production data, even scrubbed:** synthetic data only. Real data stays on the maintainer's laptop, staging and production.
- **Round 140:** **the sizing load test uses synthetic data** from doc 10's generator, at federal-size volumes of booths and stalls, so no scrub command is built. Agents can build and run it end to end without real data. This replaces round 104's "synthetic or scrubbed dump".
- **Round 141:** **a minimal synthetic-data issue (A21) in the week of 14 December:** patch migrations 0028 (hard-coded schema) and 0052 (live model in a data migration) so a fresh database migrates, plus a `generate_synthetic_data` command. The command is federal-size by default with a `--small` flag, seeded, uses reserved-range fake emails and IPs, and refuses to run in production. The rest of doc 10 waits until after NSW. **Staging goes behind Cloudflare Access with part D's Terraform,** not by hand sooner.
- **Round 142:**
  - **"Synthetic only" covers everything agents touch, including the golden-file fixtures.** They're generated, not sliced from the public map file (reverses round 136).
  - **Pairing the small issues:** week of 7 December: A0, A1 (with the Copilot setup and the Redis swap), A19, A7+A20. Week of 14 December: A4+A5, A9, A6+A10, A3+A21. That's 4 reviews each week.
  - **Agents open PRs as drafts** and mark them ready only after CI is green and the review agent's findings are fixed. Then the coordinating session messages the maintainer.
  - **Confirmed:** the synthetic generator places booths at **real public booth locations** (positions from the public map file, fetched or supplied at generation time, not committed). All names, text, stalls and people are fake. Realistic density matters for chunking, nearby search and the load test.
- **Round 143:**
  - **Test data is a committed fixture.** The small synthetic set (`--small --seed`, made-up positions) is generated once and committed as a Django fixture. Tests, golden files and agents load it; it's regenerated only when the schema or the generator changes. **The federal-size set is committed too** (maintainer, 2026-12-05), as a gzipped Django fixture (`loaddata` reads `.json.gz`). It contains real public booth positions but no real names, text or people. The map file itself is still never committed.
  - **CloudFront price class: All** (checked on the AWS pay-as-you-go pricing page, 2026-12-05). Australia and New Zealand are only in Price Class All. Price Class 100 is North America and Europe only; 200 adds Asia, Japan and India but not Australia. With 100 or 200, AWS says viewers outside the class "may experience higher latency", so Cloudflare's Sydney edge would fetch misses from overseas. The cost difference is nil here: CloudFront's always-free tier is 1 TB and 10M requests a month, and Cloudflare absorbs most traffic (7.1).
  - **CloudFront stays** (answering "do we even need CloudFront?"). Checked on Cloudflare's docs, 2026-12-05: on the Free plan, Origin Rules can only override the destination port; Host header, SNI and DNS-record overrides are Enterprise-only. So Cloudflare Free alone can't:
    - send `/data/*` to S3 and the write routes to another origin on the same hostname;
    - reach a private S3 bucket over HTTPS (that needs the bucket's Host header plus request signing).
    The alternatives were all worse:
    - **Cloudflare straight to a public S3 bucket:** needs the website endpoint (HTTP only, so the Cloudflare-to-origin leg is unencrypted), a bucket named after the hostname, and a public bucket that anyone can hit directly, paying S3 egress.
    - **A Worker that signs requests to S3:** Workers run before the cache on every request, and the free plan allows 100k requests a day, which polling day exceeds. That means new spend and code.
    - **R2 instead of S3:** free egress and no second cache layer, but the data moves outside the AWS account. It also needs the write routes on a separate hostname (with CORS), and SPA fallback and the 410s done as rules. It undoes decided work for little gain.
    CloudFront with OAC gives a private bucket, HTTPS to the origin, path routing, and a CloudFront Function for the 410s and rewrites (round 145), inside the free tier. **No Origin Shield:** Cloudflare is the real cache.
  - **Cloudflare cache rules respect origin headers** with "use Cache-Control if present, bypass if not". The publisher sets one header per file class, and CloudFront and Cloudflare both follow it. A file with a missing header goes uncached to CloudFront, which is safe. The alternative, fixed edge TTLs in the rule, keeps TTLs visible in Terraform and immune to header bugs, but they live in two places and can serve stale unversioned files (`index.html`, the upcoming file) for the TTL. Respect origin headers is **agreed by the maintainer**.
- **Round 144: the `stale-if-error` gap, checked on Cloudflare's cache docs (2026-12-05):**
  - **Cloudflare does honour it, on every plan.** It applies when the origin returns 500, 502, 503 or 504. A 404 isn't an error: it replaces the stale copy. `stale-while-revalidate` is honoured too, and it revalidates in the background.
  - **Turned off by:**
    - **Always Online:** when it's on, Cloudflare ignores both directives. So Terraform turns Always Online off explicitly. It only helps when Cloudflare can't reach the origin at all, and serves Internet Archive copies of pages, which is no use for our data files.
    - **`no-cache`, `must-revalidate`, `proxy-revalidate` or `s-maxage`:** `no-cache` means "caches and always revalidates, does not serve stale".
  - **Still not documented:** whether it applies when Cloudflare can't connect at all (its 52x errors) rather than getting a 5xx back. Our origin is CloudFront: if S3 fails, CloudFront answers 5xx (or serves its own stale copy), which is the documented case. CloudFront itself being unreachable is the undocumented case.
  - **What changes:**
    - **`index.html` uses `public, max-age=0, stale-if-error=86400` instead of `no-cache`** (amends round 138). It's still revalidated on every request, so deploys show immediately, but a stale copy can be served if the origin errors. With `no-cache`, an origin error would break the whole site even though the data files are cached. Cloudflare's docs conflict slightly on `max-age=0` (one page says it isn't cached, the more specific page says it's cached and revalidated when Origin Cache Control is on, which is the Free default), so the test below settles it.
    - **Short-cache files** (the pointer and upcoming files, compat copies): `public, max-age=5, stale-while-revalidate=30, stale-if-error=86400`.
    - **Versioned files and hashed assets:** `public, max-age=31536000, immutable`, unchanged.
    - **Never `s-maxage`, `must-revalidate` or `no-cache`** on anything that should survive an origin error.
    - **Cloudflare no longer bypasses** the short-cache files: it follows their headers like everything else, so both layers serve stale on error. This replaces the bypass in 7.1's risks.
  - **Confirm by test on staging with part D (an acceptance check):**
    1. Load a file through Cloudflare so it's cached.
    2. Make the origin return 503, for example with a temporary CloudFront Function on a test path.
    3. Check Cloudflare serves the stale copy, for both `index.html` and a short-cache file.
    4. Repeat with the origin unreachable (a test hostname pointed at a dead origin) to see what 52x does.
    5. Check `max-age=0` gives a cached-and-revalidated response, not a bypass.
- **Round 145:**
  - **One CloudFront Function** handles the query-string rewrites for the `/api/0.1` compat copies (S3 ignores query strings, so `?election_id=58` must become a path), the deep-link fallback (known app routes get `index.html`; round 51), and the 410s for retired routes (kept, about 5 lines). It's unit-tested in CI and attached only to the behaviours that need it.
  - **Missing files are real 404s:** CloudFront's OAC role gets `s3:ListBucket` on the site and data buckets, so S3 answers 404 rather than 403. CloudFront caches error responses for about 10 seconds. Bucket listing is a side effect, but everything in the buckets is public.
  - **The site deploys with its own GitHub Actions workflow, one per branch,** separate from Terraform:
    1. On push to `staging` or `production`, build and upload the hashed assets (immutable for a year).
    2. Then upload `index.html` (round 144's header).
    3. Then delete assets older than 30 days.
    It uses an OIDC role per environment that can write only that environment's site bucket. No cache purge. Terraform's workflow runs only on `infra/` changes.
  - **Access logs equivalent to today's nginx logs, kept forever** (maintainer requirement):
    - **CloudFront's logs can't do it alone.** Behind Cloudflare they see only cache misses, and their client IP is Cloudflare's edge, not the visitor (standard logs don't record `CF-Connecting-IP`). They stay as an origin-debugging aid, kept 30 days.
    - **Turning off Cloudflare's cache** so everything reaches CloudFront has the same IP problem, and gives up the cache.
    - **Decided: Cloudflare Logpush of the HTTP requests dataset to an S3 log bucket.** It covers every request at the edge, with the real client IP, user agent, referrer, URI with query string, status, cache status and timing.
      - **Confirmed on the Free plan** in Cloudflare's docs (checked 2026-12-05):
        - the Logpush pricing page (modified 2026-10-12): "Logpush is available with self-service, usage-based pricing on Free, Pro, and Business plans";
        - the Logs FAQ (2026-09-30): "Logpush is available on Free, Pro, Business, and Enterprise plans".
        The HTTP requests dataset page lists no Free exclusions. Only the Bot Management fields need that product, and we don't need them. The legacy Logpull API is still Enterprise-only, which explains older claims that request logs need Enterprise.
      - **Cost:**
        - 25 GB a month per account is included. After that, US$0.10 per GB to external destinations such as S3, or US$0.03 to R2.
        - With a trimmed field list (about 10 fields), a federal month of about 17M requests stays near or under the allowance. With every field (about 3.25 kB per record) it would be about 55 GB, roughly US$3 over. Victoria 2026 (2.19M requests) is well inside it.
        - S3 storage is extra, at cents a month.
      - **Set up in Terraform** (`cloudflare_logpush_job`), with S3's ownership challenge.
      - **Not confirmed by the docs:** whether a payment method must be on file for usage-based billing. The dashboard check (inputs §9) settles that.
      - **Logpush doesn't backfill:** logs start when the job is created, so it's created before the switchover.
    - **Fallback, only if the dashboard disagrees:** a pass-through logging Worker on Workers Paid (about US$5-9 a month), sent with Workers Trace Events Logpush to the same bucket.
    - **Instant Logs** (Business and Enterprise only) and **Log Explorer** (paid add-on, 30-day retention) don't meet "forever".
    - **Storage either way:** a dedicated log bucket, gzipped, moved to Glacier Instant Retrieval after 90 days, never expired. Victoria 2026 was 2.19M requests, so a few GB a year even with a federal election: cents a month.
    - **Privacy:** keeping IPs forever goes against round 36's "IP retention as a post-NSW privacy item". The privacy policy should say access logs, including IP addresses, are kept indefinitely.
- **Round 146:**
  - **Zone-wide Cloudflare settings live in one shared Terraform root, `infra/cloudflare`.** Staging and production share the `democracysausage.org` zone, and on Free each zone has one ruleset per phase (cache, transform, the one rate-limit rule), so only one root can own them. It holds the rulesets, Logpush and Access, with staging rules scoped by hostname. It's planned on every PR and applied from the `staging` branch (round 151). The per-environment roots keep the AWS side and their own DNS records.
  - **CloudFront rejects direct hits:** the one CloudFront Function, attached to every behaviour, returns 403 without the secret origin header that Cloudflare adds. That keeps all traffic going through Cloudflare's cache, rate limit and Logpush. At federal scale it's about 3.2M runs, roughly US$0.12 over the free 2M.
  - **Logpush captures every field** of the HTTP requests dataset (maintainer). How to query the logs is decided later.
    - Size: about 3.25 kB a record raw. Victoria-size months (about 2.2M requests) come to about 7 GB, inside the free 25 GB. A federal month (about 17M) is about 55 GB, roughly US$3 over if Cloudflare bills on raw size.
    - Stored gzipped, it's a few GB per federal month. That's cents a month in S3 kept forever.
- **Round 147, superseded by round 148:** CloudFront was to forward the write paths to a `backend.` hostname, with a visitor-IP header for the double Cloudflare hop.
- **Round 148: the public site sends writes straight to `backend.democracysausage.org`** (maintainer), with `staging-backend.` for staging. It's proxied by Cloudflare and points at the DigitalOcean VM. No CloudFront, no Worker and no rewrites in the write path, and the admin site is untouched.
  - **Why it's small:**
    - The site already takes its API base from `VITE_API_BASE_URL` (`public-redesign/src/app/services/api.ts`), so it becomes `https://backend.democracysausage.org/api` in production builds. Reads come from same-origin `/data` files, so only writes use it.
    - Django already has `django-cors-headers` configured (`CORS_ALLOWED_ORIGINS` from `ALLOWED_HOSTS_AND_WHITELIST`). The public origin must be on that list, and `backend.` must be in `ALLOWED_HOSTS`.
  - **Cost:** it's cross-origin, so each JSON POST gets a CORS preflight. Set `CORS_PREFLIGHT_MAX_AGE` (browsers cap it, for example Chrome at 2 hours) so repeat writes skip it.
  - **Cookies:** fetch's default `credentials: 'same-origin'` sends no cookies cross-origin, so public writes carry no session and DRF's CSRF check (session-authenticated users only) doesn't apply. The `X-CSRFToken` header logic finds no cookie and does nothing.
  - **Client IP:** the path is Cloudflare → nginx → Django, as today, so `CF-Connecting-IP` and nginx's Cloudflare `set_real_ip_from` list work unchanged. No visitor-IP header is needed.
  - **nginx:** one server block for `backend.` that allows only the public write routes (`/api/0.1/stalls*` and the opt-out route) and 404s everything else.
  - **Cloudflare:** the one rate-limit rule moves to `backend.`'s write paths. The old write URLs on the public hostname just 404 (round 149). CloudFront has no write behaviours.
  - **Part C:** where the write functions live (for example API Gateway on its own hostname) is decided then. The site only changes `VITE_API_BASE_URL` again.
- **Round 149: what the CloudFront Function still does,** now that writes don't go through CloudFront:
  1. **Query-string rewrites for the compat GETs** (`/api/0.1/map/?election_id=58` → a file path; S3 ignores query strings).
  2. **Deep-link fallback:** known app routes get `index.html`. CloudFront's own error-page fallback would apply to the whole distribution and turn missing data files into `index.html`.
  3. **Rejecting direct hits** without the secret header (round 146). The only other way is AWS WAF, at about US$5+ a month.
  4. **410s, for retired third-party GET routes only.** The old write URLs on the public hostname don't get a 410 (maintainer): they fall through to a plain 404. The retired-GET 410s are kept (maintainer confirmed) because the function exists anyway for 1-3. The maintainer would have dropped them if they were its only job.
  - **What a CloudFront Function is:** not Lambda. It's a separate, lightweight CloudFront feature: small JavaScript (the `cloudfront-js-2.0` runtime, code up to 10 KB) running at every edge location on the request, in under a millisecond, with no network or file access and no cold starts. 2M invocations a month are free, then US$0.10 a million. Lambda@Edge is the heavier Lambda-based option (network access, more languages, slower and dearer), and isn't needed. It's unit-tested in CI and can be tested against AWS with `aws cloudfront test-function`.
- **Round 150:**
  - **The secret origin header is generated by Terraform** (`random_password` in the shared `infra/cloudflare` root). It's written into the Cloudflare transform rule and baked into the CloudFront Function code on apply, and lives only in the encrypted state bucket. It guards against cache bypass and cost, not data, so there's no scheduled rotation: if it leaks, re-run apply with a new value.
  - **Rolling back a bad site deploy:** fix it on `staging` and promote through the usual deploy workflow. There's no special rollback path. Hashed assets are kept 30 days, so open tabs keep working meanwhile.
  - **Terraform auto-applies on merge for both staging and production,** including the shared Cloudflare root (applied from `production`). Plans run on every PR, so review happens there.
  - **The VM's IAM keys:** one per environment, each scoped to that environment's data bucket and queue. Terraform creates the IAM users, and the maintainer creates each key by hand so it never sits in Terraform state. The key is stored in the VM's existing secrets env file, never in the repo. It's rotated after NSW and on any suspected leak (a runbook step).
  - **`prevent_destroy` on the data bucket and the access-log bucket** (maintainer). Production auto-applies, so a plan that would delete either one fails instead. Removing one on purpose means first editing the lifecycle setting in a reviewed PR.
- **Round 151: testing Cloudflare rule changes on staging within the one zone.** A subdomain can't be its own zone on Free (Enterprise only, Cloudflare docs checked 2026-12-05), and the maintainer doesn't want a second domain for staging.
  - **The shared Cloudflare rules stay environment-neutral plumbing.** Everything that varies by environment lives in each environment's own AWS root:
    - caching is set by origin headers;
    - rewrites, deep links and 410s are in the CloudFront Function;
    - writes go straight to `backend.`.
    The zone holds one cache rule, the secret-header transform rule, the one rate-limit rule (covering `backend.` and `staging-backend.`), the `www` redirect, the disabled "pause submissions" rule, Logpush and Access. Each rule names its hostnames in its expression.
  - **The shared `infra/cloudflare` root is applied from the `staging` branch** (changes round 146's "applied from `production`").
  - **Rule changes roll out by hostname, in two PRs:**
    1. Add the new version scoped to staging's hostname only; production keeps the old one.
    2. Once it works on staging, widen it to production's hostname and remove the old version.
  - **One rule to remember:** a widened Cloudflare change goes live when its PR merges to `staging`, so it mustn't depend on site or backend code that hasn't reached production yet.
- **Round 152:**
  - **Local dev doesn't copy the CloudFront Function's routing.** The dev nginx container serves `/data` only. Vite serves deep links in dev, the site never calls the compat routes, and the function's unit tests cover its routing table, so there's no second copy of the rules to drift.
  - **Unknown URLs get a small branded `404.html` with a real 404 status.** It's built with the site and served by a CloudFront custom error response for any origin 404. Data and compat fetches that 404 still get a 404 status (with an HTML body), which the site already treats as a failure. The function's own 403s and 410s aren't affected.
  - **No Dependabot for Terraform providers or GitHub Actions until after NSW.** Providers stay pinned by the committed `.terraform.lock.hcl`, and Actions by version.
  - **Two Cloudflare API tokens, both scoped to the `democracysausage.org` zone:**
    - **Plan token:** read-only (zone, DNS, rulesets, Logpush, Access), stored as a repository secret and used by `terraform plan` on every PR. Agent PRs can reach it, but it can't change anything.
    - **Apply token:** the same scope with edit rights, stored in a `cloudflare-apply` GitHub Environment limited to the `staging` branch, so only post-merge applies use it.
    This matches the AWS side (a read-only plan role for PRs, apply roles trusted per branch) and keeps "agents never hold anything that can change staging or production".


| Option | Per month | ~3 months |
|---|---|---|
| RDS `db.t4g.small` (2 GB), single-AZ, Sydney, plus 20 GB gp3 | ~$37-40 | ~$115-120 |
| RDS `db.t4g.medium` (4 GB), single-AZ, Sydney | ~$76-78 | ~$230 |
| DigitalOcean Managed PostgreSQL, 2 GB single node | ~$30 | ~$91 |
| DigitalOcean Managed PostgreSQL, 4 GB single node | ~$61 | ~$183 |

  Both bill by the hour, so a state election (about 2 months) costs about two-thirds of that. DigitalOcean is about 20% cheaper. RDS sits in the same account and region as the Lambdas (IPv6 from the no-NAT VPC, Terraform, IAM), while DigitalOcean is reached across the internet with an allowlist and TLS. DigitalOcean's Sydney pricing and PostGIS support are unconfirmed. The size depends on the current database's RAM use.
  - **Federal:** a House and half-Senate election can be held from **7 August 2027**, and no later than **20 May 2028**; a House-only election is possible until 23 September 2028 (Parliamentary Library, August 2025).
  - **NT:** 26 August 2028.
  - **ACT:** 21 October 2028.
  - **Queensland:** 28 October 2028.
  - **WA:** 10 March 2029.
  - **Tasmania:** due by mid-2029 (not fixed).

  So the next deadline is most likely the **federal election, possibly only about 5 months after NSW**, and it's the biggest load.
