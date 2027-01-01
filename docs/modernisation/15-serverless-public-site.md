# 15. Serverless public site: architecture and implementation plan

Status: **current plan as of 2027-01-01**, covering every decision through round 161 and the maintainer's dated decisions since (marked "maintainer" with a date). A pass on 2026-12-05 checked every round through 158 against this doc, docs 18-20 and the inputs file; section 16 maps each topic to its rounds and where it's covered. **Building starts the week of 7 December 2026.** The platform is decided (Hybrid 1, round 56). How each decision was reached, including every reversal, is in [`15-decision-log.md`](15-decision-log.md); "round N" references point there.

This file is the single source of truth for the serverless public site. It **supersedes** the overlapping parts of [08](08-static-public-site.md) (read path), [09](09-serverless-public-write-path.md) (write path), [13](13-background-jobs-and-publishing.md) (publisher) and [14](14-map-image-rendering.md) (map images). Those files still hold the background research. Where they disagree with this file, this file wins. Section 12 lists the main things superseded. The part A issues are drafted in [doc 18](18-part-a-issues-draft.md), and the AWS account setup is in [doc 19](19-aws-account-setup.md).

## 1. Summary
- **NSW 2027 scope is reads first** (round 42). The NSW plan is the static read path: parts A, B and the read side of D (section 9). Django keeps handling stall submit and edit, with its endpoints fixed in part A. The serverless write path (part C) **stays a stretch goal** (round 139): built for NSW only if the work is ahead, otherwise before the federal election (round 95). The go/no-go on part C happens once parts A and B are merged (round 45).
- **During an NSW outage,** the map and every read keep working from cached files. Submissions and edits fail until Django is back. Admin is down. With part C, submit, edit, token read and opt-out would also survive.
- **Reads** come from versioned files in S3, served through Cloudflare and CloudFront. A short-cached `/data/elections.json` names each election's current version and is written last.
- **Writes for NSW:** the site posts straight to `backend.democracysausage.org`, proxied by Cloudflare to Django on the DigitalOcean VM (round 148). No CloudFront, Worker or rewrite in the write path.
- **Publishing stays in Django:** the existing RQ job calls a new `publish_election()` in one module, `app/sausage/publishing.py`, with local and S3 sinks (rounds 128, 136).
- **Platform: Hybrid 1.** Cloudflare Free stays in front. Behind it, CloudFront (with Origin Access Control) and S3 in the project's existing AWS account, in Sydney, all in Terraform (rounds 56, 76). Lambdas, DynamoDB and SQS arrive only with part C.
- **Dates:** switchover on the weekend of **30-31 January 2027** (16-17 January only if the rehearsal is clean by Wednesday 13 January; maintainer, 2026-12-31); NSW submissions open about **6-13 February**; polling-day dress rehearsal on staging **20-21 February**; code freeze from the **end of February**; polling day **27 March 2027** (rounds 102, 113).

## 2. Goals and constraints

| Topic | Decision |
|---|---|
| Survives an outage | **NSW baseline: every read** (round 42). Submit and edit need Django. Admin is down. While Django is down the map stays at its last published version. With part C, submissions also queue durably and the map catches up when Django returns. |
| Deadline | NSW state election, 27 March 2027. Switchover 30-31 January 2027, complete before NSW submissions open (hard deadline, round 38). |
| Budget | The original constraint: at most US$5 a month idle and US$30 in an election month (round 1). The AWS account has a **US$20 monthly budget plus a cost-anomaly alert** (round 112), and election-month costs are also checked by hand (round 123). |
| Database | Postgres only accepts allowlisted IPs. Nothing serverless may need an open database. |
| Data residency | Australia preferred (Sydney, `ap-southeast-2`), flexible where a service isn't offered there. |
| Freshness | Ideally 5-15 s from an approval to it being public; 30-60 s acceptable if much simpler or cheaper. Measured after NSW from the publish columns (round 123). |
| No cache misses | No user ever sees a missing or partial file. The previous version is served until the next is fully written. |
| External API users | Keep the fixed `/api/0.1` reads working with today's shapes (round 134). Query reads are retired with a 410 (round 58). No new documented open-data feed. |
| Data handling | Build agents get **synthetic data only**, never production data, even scrubbed (round 139). Staging and dev hold copies of production data (round 138). |

## 3. Architecture

**As built for NSW:**

```
Browser ── reads ──► democracysausage.org (Cloudflare Free zone)
                      │  cache rules follow the origin's Cache-Control (round 143)
                      │  transform rule adds the secret origin header (round 146)
                      │  Logpush: every request ──────────────► S3 log bucket (kept forever)
                      ▼
                     CloudFront (price class All, OAC, no Origin Shield)
                      │  one CloudFront Function (rounds 145, 149):
                      │    403 without the secret header
                      │    /api/0.1 compat query strings → file paths
                      │    known app routes (deep links) → index.html
                      │    410 for retired third-party GET routes
                      │  custom error response: branded 404.html (round 152)
                      ▼
                     S3 site bucket (app build)   S3 data bucket (/data/..., compat copies)

Browser ── writes ─► backend.democracysausage.org (Cloudflare, the one rate-limit rule)
                      ▼
                     nginx on the DigitalOcean VM (write routes only) ─► Django ─► Postgres

Admins ────────────► admin.democracysausage.org (Cloudflare) ─► VM ─► Django   (no AWS involved)

Django RQ job ─► publish_election() ─► S3 data bucket   (VM uses a scoped IAM user key)
Django RQ job (second queue) ─► map screenshot, loader
```

**Later (part C, a stretch for NSW):** the site's API base URL moves from `backend.` to the write functions:

```
Browser ─► write functions (Lambda) ─► DynamoDB + SQS ─► Django on the VM pulls from SQS ─► Postgres ─► admin triage
Notifier function ─► submitter confirmation email
Django after ingest ─► Discord ping with the pending count
```

## 4. Read path

### 4.1 Published layout
- **Version folders** are named by the published version number plus the publish time in UTC, `v{n}-{yyyymmddHHMMSS}`, for example `/data/58/v143-20270116093012/` (rounds 128, 158). `elections.json` names the full folder. The time part matters because a staging refresh copies production's version numbers, so a plain `v{n}` could be reused for different content under a one-year immutable cache. Each folder holds that election's points file, card chunk files and stats.
- **Bucket layout:** each environment's data bucket has an empty prefix, with keys `data/...` and `api/0.1/...`, so CloudFront's `/data/*` and `/api/0.1/*` behaviours map straight onto keys (round 158). Every key template lives in one Django module (`app/sausage/publish_keys.py`, A14); the CloudFront Function is built from a JSON copy of it.
- **`/data/elections.json` is the manifest.** It isn't called `manifest.json`, because `public-redesign/public/manifest.json` is the PWA web app manifest. Each election's entry carries its id and public details, its polling day and state (for the time zone), its current published version, `published_at`, its file URLs and its national map image URL.
  - **No submissions-open flag and no midnight rewrite** (round 129). The site works out whether an election is open from its polling day and state time zone, using the same rule as Django (5.3).
  - `published_at` is still published, but the site shows no "updated N minutes ago" text (round 122).
  - Built from Postgres on every publish and every election save, never from the old file. Output is deterministic (sorted keys, ordered by id).
- **The upcoming file** lists every **future hidden, non-test election** with its public details (id, name, date, jurisdiction). The site picks which to show, within 12 weeks (rounds 129-130). Hidden elections become visible in this file as soon as they exist with a future date. That's accepted: `is_hidden` means "set up, not live yet". To keep an election private while preparing it, leave it as `is_test`.
- **Hidden elections' booth data and every test election are never published** (rounds 10, 138). There's no setting to publish test elections anywhere. `elections/public/` includes non-hidden test elections today, so its compat copy drops them, a small shape change.
- **Points file:** today's property names (`id` at the feature level, `noms`, `name`, `premises`, `state`, `ec_id`) plus `cf`, the key of the booth's card file (round 127). Short keys are post-NSW speed work. Coordinates are rounded to 6 decimal places. Measured on the Federal 2025 fixture (6,966 booths, today's six properties, synthetic noms on 35% of booths; `experiments/points_coordinate_precision.py`):

  | Coordinates | Raw | gzip-6 | brotli-5 | brotli-11 |
  |---|---|---|---|---|
  | As stored (2 to 15 decimals in the source) | 1,901 KB | 267 KB | 232 KB | 194 KB |
  | 6 decimals | 1,851 KB | 235 KB | 205 KB | 165 KB |
  | 5 decimals | 1,841 KB | 228 KB | 199 KB | 158 KB |

- **Card files:** booths in **Hilbert-curve order, about 100 per file** (rounds 83, 131). Each file maps booth id to card. A card holds every field the UI reads:
  - `name`, `premises`, `state`, `geom`, `address`, `divisions`, `entrance_desc`, `booth_info`;
  - `wheelchair_access` and `wheelchair_access_description` (the card reads its `.length` and crashes without it, `pollingPlaceCard.tsx:422`; publish `""` when empty);
  - `chance_of_sausage`, and `has_approved_subs` (computed with one annotated `Exists`, not today's per-booth history query);
  - the stall's `noms`, `name`, `description`, `opening_hours` and `website`.
  
  Left out of site files: `extras`, `facility_type`, `stall.source`, `polling_place`, `deleted`, `favourited`, `extra_info`, `first_report`, `latest_report` and booth `opening_hours` (round 60). With `export` dropped, no published file has them. The maintainer confirmed leaving out `facility_type` and booth `opening_hours` on 2026-12-31.
- **For NSW, every version writes its card files in full.** Content-hashed files shared between versions are post-NSW (doc 18 triage), together with stable chunking (13).
- **Publishing order** (round 128): write every file of the new version, then write `elections.json` last, in a single PUT (S3 replaces an object atomically, so readers see the old file or the new one, round 158). If a storage write fails, the whole publish is retried, 3 times with backoff; a half-written version is never visible. After the retries, `last_publish_error` is recorded and shown by the publish-lag runbook command (no alarm for NSW, round 155).
- **Pruning** (round 134): after each publish, delete version folders superseded more than 24 hours ago (measured from the next folder's timestamp), never the current one. The 24 hours protect open tabs, which keep asking for their own version's card files. Rollback means republishing.
- **No versioning on the data bucket** (rounds 53, 82): everything in it can be republished from Postgres. Terraform's `prevent_destroy` stops the bucket itself being deleted by a bad plan (round 150).
- **Compression** (round 125): the site's points and card files are stored as **brotli-11 only**, with `Content-Encoding: br`. Cloudflare decompresses them for clients that don't send `br`. Any device that can run today's app can decode brotli: Vite 6's default target (Chrome 87, Firefox 78, Edge 88, Safari 14) is well past every engine's first brotli version. Two conditions: never set `Cache-Control: no-transform`, and keep Cloudflare's content-rewriting features (Rocket Loader, Email Obfuscation, Automatic HTTPS Rewrites and similar) off for `/data/*`. **The `/api/0.1` compat copies are stored uncompressed**, and Cloudflare compresses them to suit each client.
- **Cache headers, one per file class** (round 144). Both Cloudflare and CloudFront follow them:

  | Files | `Cache-Control` |
  |---|---|
  | Versioned data files, hashed JS and CSS | `public, max-age=31536000, immutable` |
  | `elections.json`, the upcoming file, compat copies, map images, `404.html`, and unhashed files from `public/` (`robots.txt`, `manifest.json`, `logo/`, `app-icon/`, `media/`, the verification files) | `public, max-age=5, stale-while-revalidate=30, stale-if-error=86400` (round 158) |
  | `index.html` | `public, max-age=0, stale-if-error=86400` (revalidated on every request, but a stale copy is served if the origin errors) |

  Never use `s-maxage`, `must-revalidate` or `no-cache` on anything that should survive an origin error: they switch off serving stale. No purge calls. CloudFront doesn't cache `data/elections.json` (a `CachingDisabled` behaviour, round 161), so only Cloudflare holds it and freshness is the build time (about 6 s for a federal election) plus up to 5 s.
- **Takedowns:** removing a stall publishes a new version. Older versions that still contain it age out under the normal rule, with no purge. They're reachable only by tabs already on them or by guessing URLs.
- **`stall.source` is never published** (round 54). It holds emails and URLs, and the site never shows it. It stays in Postgres and admin.
- **Public fields:** the compat copies carry exactly what today's public API returns, minus `stall.source`. The site's own files carry only what the UI reads.
- **Data attribution** for electoral commission data stays as today, as a note on the site.
- **No format version in the files** (round 124): the site and its data deploy together.

### 4.2 Client behaviour
- **Card loading is kept simple for NSW** (round 133), about 40-50 lines in the site, written by us rather than with OpenLayers' loading strategies (round 131):
  1. Load the points file and draw the map.
  2. After the first draw, fetch the card files covering the view (the measured "bg-view", 4.4.1).
  3. After a pan or zoom settles, fetch any newly visible card files.
  4. On a click, use the cached file, join its in-flight request, or fetch it. Retry twice with a short backoff, then show today's "hit a snag" card with a Try again button (round 70).

  There's no download queue, priority or concurrency limit: a view needs a handful of small files, and HTTP/2 fetches them in parallel. Margin prefetch, priority hints and cancelling background fetches are post-NSW, only if a measurement shows they help.
- **Card-file failures go to Sentry twice** (round 137): on the first failure, and again if it still fails after the retries. Each event carries the URL, status and attempt number.
- **Open tabs and embeds update only on reload** for NSW (round 52). If a tab's version has been pruned, the card asks the user to reload.
- **If `elections.json` can't be loaded,** the site uses today's error handling for a failed API call.
- **Same-origin data paths:** the site always fetches `/data/...` from its own host, and every environment serves it there (round 51). Locally, an nginx container in the dev compose stack serves the local sink's folder with production-like headers (round 127). It doesn't copy the CloudFront Function's routing: Vite serves deep links in dev, and the function has its own unit tests (round 152).
- **Deep links:** known app route shapes get `index.html`, from the CloudFront Function; the app shows its own "not found" for bad names. Any other unknown path gets the branded `404.html` with a real 404 status (round 152).
- **Writes** go to `backend.democracysausage.org` through the site's existing `VITE_API_BASE_URL` (round 148, 6.0).
- **Nearby search** is computed in the browser from the points file.
- **The click cap stays at 20** (`OpenLayersMap.tsx:360` takes `features.slice(0, 20)`) (round 70).
- **Polling-place permalinks** resolve in the browser by porting `find_by_lookup_terms` (`polling_places.py:41-64`: `ec_id` first, then name and state with `_` as space, premises optional, exactly one match).
- **Stall permalinks for NSW** (round 154): Django's stall emails link to the **booth's URL** (`/{election}/polling_places/{name}/{premises}/{state}/`), which the site resolves from the points file, instead of `/{election}/stalls/{id}`. No stall lookup is published. Old stall links (past emails, shared links) go to not-found. Unofficial stalls with no booth get no link, as today. A renamed booth breaks its link, which is rare. Stall ULIDs (A8) stay after NSW.
- **Booth ids** stay as today's numeric ids, with no redirects when the Booth/Venue model (doc 02) changes them.
- **Mapbox** stays the base map and the address search, called directly from the browser. OpenFreeMap as a fallback base map is post-NSW (doc 17).
- **Analytics stay as they are** (round 122): Google Analytics and Cloudflare Web Analytics in the static build. **Sentry browser performance and Web Vitals** are on, sampled at about 10-20% of page loads (round 109). **No Sentry Session Replay** (round 110): the add-stall form holds names and emails.
- **public-redesign keeps RTK Query,** with endpoints pointed at the published files. Part B switches outright, with no build flag for today's API (round 109).
- When a submit or edit fails, the form shows an error, as today. Offline support is post-NSW.

### 4.3 External API compatibility
- **Every fixed `/api/0.1` read stays for NSW** (round 134), published as compat copies in today's exact shapes (minus `stall.source`): `map`, `elections/public` (without test elections), `elections/upcoming` (public details only, with a lower date bound and no 12-week upper bound, which a copy rebuilt only on publish would apply stale; the site applies it, so not byte-identical), stats (today's `/elections/{id}/stats/` shape) and the map image routes (`map_image/`, `map_image/{id}/`, `current_map_image/`).
- **`export` is dropped** (maintainer, 2026-12-31), reversing round 134 for that one route: the publisher never writes it, and #4745 removes the live route (not merged yet; doc 24 §9 Q14).
- **The CloudFront Function maps their query strings to file paths,** since S3 ignores query strings (for example `/api/0.1/map/?election_id=58`). It ignores other parameters, such as the old site's `s=` cache-buster.
- **Reversed for `search/` only (maintainer, 2026-12-31): it keeps working,** served by Django on the VM after the switchover, then by the public function from the published files (PR #4797, not merged yet; doc 24 §9 Q14). The other three stay retired as the next bullet says.
- **Retired query reads** (`nearby`, `lookup`, `stall_lookup`) **return 410 Gone** with a short JSON body naming the replacement or saying the route is retired, and **help@democracysausage.org** (rounds 58, 59). That body is the only notice to outside users. They stay on the admin host behind login, for admin-redesign.
- **The old write URLs on the public hostname just 404** (round 149): the site posts to `backend.` now.
- **No CORS headers on the compat copies** (round 157), matching today's nginx-served responses. Round 137's edge CORS is dropped. Server-side callers aren't affected.
- **Embeds** use the same files and bundle as the main site. Anyone may embed the map (`?embed=1`); embedding sites are tracked through the referrer analysis, not blocked.
- **Log analysis results (2026-12-03),** from nginx logs covering 30 Dec 2022 to 29 Nov 2026 (`log_analysis/serverless_api_usage.py`; reports kept by the maintainer, not committed):
  - **No other website calls the data API.** Requests with another site's referrer only ever fetch map images. Embeds load the `?embed` page (69K page loads in Federal 2025) and then call the API as the site itself.
  - **The map image routes are used widely by link previews** (Facebook, Twitter, Slack, Teams, Yammer, SharePoint, Outlook, Google): `current_map_image/` (up to 43K a period), `map_image/` and `map_image/{id}/`. All three keep working (4.5).
  - **"Monibot" is the maintainer's Cronitor check** (confirmed round 58): every 5 minutes since early 2025 it calls `lookup/?election_id=42&format=json&name=Quilpie&premises=Quilpie_State_College&state=QLD` and `current_map_image/`. At the switchover the lookup check is replaced by the `elections.json` check (8) and the map image check stays.
  - **The script below is an external API user's integration** (identified by the maintainer's log analysis, 2026-12-31). `polling_place_names` was added in March 2019 for this kind of use, and it calls once per electorate. It was still calling on Victoria's election day, 28 November 2026. So `search/` must keep working with no gap (doc 24 §9 Q14).
  - **One unidentified script calls `polling_places/search/`** with no referrer: an empty user agent from 2023 to mid-2025 (60K in Federal 2025), then `node` from Tasmania 2025 (155K in Victoria 2026, 6K in SA 2026), from AWS Sydney addresses. It only ever sends `?polling_place_names=<every booth in one electorate>&election_id=`. It's the only sustained third-party use of a query route. **Kept working after all** (see above; round 58 had retired it); found with `log_analysis/identify_callers.sh`.
  - **`elections/upcoming/` has no outside callers** (583 calls in Federal 2025, all but 2 from the site), so its compatibility copy only needs the election details.
  - Requests with no referrer but normal browser user agents on `map/` and `elections/public/` (about 5% in Federal 2025) are the site's own visitors with referrers stripped, not outside callers.
  - **The map-click lookup often hits the 20-id cap:** in Federal 2025, 14,486 of 38,245 `?ids=` requests asked for 16-20 ids. Relevant to the card-file layout (4.4).
  - **Bot storms reach the origin today:** 29 May 2026 had 129,934 page loads from 390 clients. Once reads are static files, Cloudflare's cache absorbs these, so the one rate-limit rule stays on writes (round 59).
  - **Logs are kept forever** today: one uncompressed file per period, split by hand (11 May 2025).

### 4.4 Choosing the layout
The layout was decided by measured load time (round 83): first map plus first click, on a slow 4G mid-range phone profile (Lighthouse mobile defaults), Federal 2025 booths with synthetic stalls matching real distributions. The pass mark, fixed before running, was no slower than today: the median difference within 5% or 100 ms, whichever is larger, at 95% confidence.

**Real distributions** (Federal 2025, [`experiments/booth_stats_federal_2025.csv`](experiments/booth_stats_federal_2025.csv)). The synthetic-data generator (A21) must reflect them:
- 6,744 active booths; **3,628 (54%) have a stall record.** Every stall record has noms; most are noms-only (1,352 have a name, 1,370 a description). 792 stalls are "nothing" (a red cross).
- Noms keys per stall: mostly 1-3 (1,494 / 915 / 580), tailing off to 8. `bbq` 2,698, `cake` 1,542, `free_text` 1,119 (median 24 characters, p99 214).
- Stall description: median 82 characters, p99 603, max 910.
- Booth `extras` (about 135 characters of JSON each) and `entrance_desc` (median 59) are the biggest per-booth text, together roughly 1.3 MB raw per election, so they belong in card files.
- Booth `opening_hours` and `wheelchair_access_description` are always empty. 96% of booths have one division. `chance_of_sausage` is set on 4,568 booths (0-4, plus null).

#### 4.4.1 Measurement results (2026-12-03)
The harness and raw timings were deleted once the layout was decided (rounds 70, 98). They're in git history at commit `0fd881b2`, under `docs/modernisation/experiments/layout_measurement/`. In brief: the real `public-redesign` app with an overlay per layout, served over HTTP/2 and TLS with Lighthouse-like throttling (562.5 ms added latency, 1,475/675 kbps, 4x CPU) at 412×823, 15 interleaved rounds per layout and scenario. The points data was the public Federal 2025 map file; card text was synthetic. Today was reproduced as the live site serves it (341 KB gzip map file, uncached), with today's measured server time added.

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
- **Untested candidate that should pass both:** light points first, then load the cards in the background once the map is drawn (all cards, ~430 KB br-11, or the chunks covering the view). First map keeps the light layouts' win. A click after the background load finishes behaves like the fuller file (~0.3 s). A click before it finishes is no worse than the light layouts. It was then measured, below.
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
- **National map image per election** for NSW (A24, round 157), written through the sink to the data bucket at a stable key, one per election (`api/0.1/map_image/{id}.png`), plus a **"current" copy** (`api/0.1/current_map_image.png`) of the primary election's image. The publisher rewrites the current copy when the primary election changes (`is_primary`). The CloudFront Function rewrites `map_image/{id}/` and `map_image/?election_id=N` to the election's key, and `map_image/` and `current_map_image/` to the current copy. They're widely used by link previews (4.3). Map images take the short-cache class.
- **The screenshot leaves the publish job** and is queued after each publish (A24), then moved to the second queue with its own worker (A13; round 135, 5.2). Selenium stays for NSW. Doc 14's Pillow render is post-NSW.
- **If a render fails, the election's last good image stays.** Before an election's first successful render, its image URL serves a **branded fallback card** (the site's logo and the election name, drawn by Pillow), written when the election is created (round 65). At the backfill, every election without an image gets the fallback card (round 67).
- **Three failed renders in a row** for one election raise a Discord alarm (round 65); single failures go to Sentry.
- **The per-election share card** (a static `index.html` per election route with its title and map image) may slip to after NSW. Per-booth images and edge-rendered cards are dropped; per-electorate images are post-NSW.

### 4.6 OpenFreeMap evaluation (2026-12-03)
Rounds 74, 75 and 90; scripts and results in [`experiments/openfreemap/`](experiments/openfreemap/). NSW keeps Mapbox unchanged. OpenFreeMap is a candidate **post-NSW fallback base map** (round 100), written up in [doc 17](17-openfreemap-fallback-basemap.md).
- **Speed:** with the bg-view layout, points ready took 7,695 ms with OpenFreeMap against today's 8,180 ms, still a pass. Its base map finished at about 12.0 s. Today's Mapbox base map couldn't be timed, but its tile bytes per view are similar.
- **Bundle:** `ol-mapbox-style` adds about 36 KB brotli-11.
- **Look:** close in colour and roads after an approximate recolour. Mapbox has hill shading and more town labels at middle zooms.
- **Terms:** free, no request limits or keys, commercial use allowed; no SLA, and it may stop without notice; attribution "© OpenMapTiles" and "Data from OpenStreetMap" required; vector tiles only; open source and self-hostable.

## 5. Publishing

### 5.1 Approach for NSW: keep RQ
Outage survival doesn't depend on the publisher: when Django is down, nothing publishes whichever publisher is used, and the last version keeps being served. So for NSW the existing RQ job feeds the static site. After NSW the trigger moves to SQS on commit plus a 1-minute scheduled sweep (round 83), replacing doc 13's LISTEN/NOTIFY publisher.

Today (`django/demsausage/rq/jobs.py`, `signals.py`): `task_regenerate_cached_election_data` builds the GeoJSON and flat JSON, writes memcached, then takes the screenshot. It's queued from signals, the loader and a few views. The repo's own RQ deduplication (`CustomQueue.enqueue_call`, `_ensure_task_is_unique_in_scheduled_jobs`) keeps it to at most one running and one waiting job per election (round 135).

### 5.2 Changes for NSW

| Change | Decision and reason |
|---|---|
| `publish_election(election_id)` | **Build** (A14, A15). One module, `app/sausage/publishing.py` (round 136), behind a settings-selected `Sink` (`put`, `delete`, `list`). Two sinks: **local folder** (dev, tests, the Vite dev server) and **S3** (bucket and prefix from settings, boto3's default credential chain). **No memcached sink:** production keeps today's job body until the switchover and moves to the new publisher through one setting. `publish_election()` becomes the body of `task_regenerate_cached_election_data` (same job name and meta, so call sites and dedup are unchanged). It reuses the existing serializers and `get_active_polling_place_queryset()`, and skips when `published_version >= data_version`. |
| Publish order, retry and pruning | As in 4.1: files first, `elections.json` last, whole-publish retry 3 times with backoff, prune folders superseded more than 24 hours ago, never the current one (rounds 128, 134). |
| Logging | **One structured JSON log line per run** (round 127): election, version, booth count, files written, bytes, and timings per stage (query, build, upload, flip, prune). It feeds the freshness chart and the dashboard. |
| Tests | **Golden files** (round 124): a small synthetic fixture election is published to the local sink and every file is compared byte for byte with checked-in expected output, so any shape change shows in the PR diff. Part B's tests load the same files (round 127). The site's TypeScript types are hand-written for NSW. |
| Publish state in Postgres | **Add columns on `Elections`** (A12, following doc 13 §4.2): `data_version`, `data_changed_at`, `published_version`, `published_at`, `last_publish_error`, `map_image_key`, `map_image_failures`. The migration sets `data_version = 1` on existing rows, so each election publishes once (round 158). |
| Queue jobs only after commit | **Fix** (A11). One helper, `queue_election_publish(election_id)`, registers a `transaction.on_commit` callback that bumps `data_version` and calls `.delay()` (after commit, so the election row isn't locked for the caller's transaction) at every publish call site (`signals.py`, `loader.py`, `election_views.py:186`, `pollingplace_views.py:515`). The loader-start call (`election_views.py:139`) stays as is. Today `approve` (`stall_views.py:181-241`) can publish pre-approval data; add a regression test. |
| Second RQ queue and worker | **Add** (A13). Screenshots and the loader run on their own queue and worker, so a publish never waits behind Selenium or a long load. **No throttling code:** the existing dedup absorbs screenshot bursts (round 135). Whether back-to-back screenshots are too much load on polling day is checked in the sizing load test. |
| Screenshot in its own job | **Split, keep Selenium** (A24). Remove the duplicated screenshot code from the regeneration job and enqueue the existing `task_generate_election_map_screenshot` after the flip. It writes through the sink, sets `map_image_key`, and keeps the current copy up to date. On staging, Selenium passes Cloudflare Access with a service token (8). |
| Republish controls | Admin's "clear cache" action becomes a **"Republish" button** on the election, calling `queue_election_publish()`, plus a **`republish_all` management command** for the switchover and emergencies, queuing one job per election, current elections first (rounds 51, 136). It and the backfill take **`--force`**, which publishes even when `published_version >= data_version` (round 158). The runbook runs `republish_all --force` after every staging refresh. A `publish_status` command prints each election's versions, last publish and lag (A14). |
| `elections.json` | **Republished on every election save**, and whenever any election's data is published. |
| Stats | **Republished with every publish** (round 134), if A16 measures the query as fast; otherwise written after the `elections.json` flip in the same job, to a stable short-cache key outside the version folder (a live version folder is cached for a year and never changes). |
| Stale data | Watched with the runbook command (no alarm for NSW, round 155); republish by hand. No scheduled sweep for NSW. |
| Small fixes | `clear_elections_json` is registered for `post_delete`, which passes no `created`, so deleting an election raises `TypeError` (`signals.py:64-67`). `get_default_election()` uses `.get()` and raises instead of returning `None` (`elections.py:43-44`). Remove the dry-run regeneration hacks (`loader.py:2098-2102`, `election_views.py:184-186`), which `on_commit` makes unnecessary (A18). |
| Redis image | **Official `redis:6.2`**, replacing the unpullable `bitnami/redis:6.2-debian-10` (A18, early). The password config and data path change with it. |
| Hiding a published election | **Dropped from `elections.json`, and its files are deleted:** hiding an election or marking it a test deletes `data/{id}/`, its compat copies and its map image (round 161). Pruning alone never runs for it, because hidden elections aren't published. |
| Storage writes before the switchover | **Local and staging only, until the switchover weekend** (round 157). Production keeps memcached until then: nothing is released from `staging` to `production` before the switchover. |
| Backfill | **Every election published once** (A17) **inside the switchover window**, on production (round 157), so old permalinks, Sausagelytics and embeds keep working, with the branded fallback card for any election without a map image. It's timed on staging first (doc 20 §5, D12). The `--diff` check (A27: each compat file against Django's live response) runs on staging once A16 lands, before the switchover (round 153). |

**NSW polling places are probably loaded about 5 weeks before polling day** (around 20 February 2027), after the switchover (round 120). Before then, stalls arrive through the usual unofficial-stalls path: admin approval creates the polling place (`stall_unofficial_views.py:257`), and its post-save signal already queues a publish (round 121). The NSW load runs on staging first, then production, the same day, with the same file. The rehearsal includes a federal-size load on staging beforehand. Fixes to loading and publishing are exempt from the freeze (round 121). **No NSW-specific features:** the loader handles NSW like any other state election (round 121).

### 5.3 Election lifecycle
- **Active:** publishing on every change; submissions and edits accepted (run-out and red-cross tip-offs on polling day only).
- **One "open" rule** replaces today's four (`get_active_elections()`, `Elections.is_active()` on the UTC date, `is_it_election_day` and `is_election_active` on the Perth date): an election is **open until the end of polling day in its state's time zone**; federal uses each booth's state. Django, the site and (with part C) the functions all compute it from the election's date and state, pinned by shared test vectors. Nothing depends on a midnight job (round 129).
- **Finished:** submissions and edits are rejected. **Publishing stays live**, because admins apply a few corrections from email in the days afterwards.
- **Unofficial booths:** approved unofficial booths are published like official ones, as today. Pending unofficial stalls aren't public.
- **Past elections** are published once at the backfill and not touched again unless an admin changes them.

## 6. Write path

### 6.0 NSW baseline: Django through `backend.` (round 148)
- **The site posts writes straight to `backend.democracysausage.org`** (and `staging-backend.` for staging), proxied by Cloudflare to Django on the DigitalOcean VM. The site already reads its API base from `VITE_API_BASE_URL` (`public-redesign/src/app/services/api.ts`); production builds set it to `https://backend.democracysausage.org/api`. Reads come from same-origin `/data`, so only the write routes (`/api/0.1/stalls*` and the opt-out route) and anything not yet moved to published files use it.
- **CORS:** Django already uses `django-cors-headers` (`CORS_ALLOWED_ORIGINS` from `ALLOWED_HOSTS_AND_WHITELIST`). The public origin must be on that list and `backend.` in `ALLOWED_HOSTS`. Each JSON POST gets a preflight; set `CORS_PREFLIGHT_MAX_AGE` (browsers cap it, for example Chrome at 2 hours).
- **Cookies:** fetch's default `credentials: 'same-origin'` sends no cookies cross-origin, so public writes carry no session and DRF's CSRF check (session-authenticated users only) doesn't apply.
- **Client IP:** Cloudflare → nginx → Django, as today, so nginx's Cloudflare `set_real_ip_from` list and `CF-Connecting-IP` work unchanged. Part A's `get_client_ip()` (A3) makes the parsing robust to extra hops and a missing header.
- **nginx:** one server block for `backend.`, allowing only the public stall routes (`/api/0.1/stalls*`: submit, the token-checked `GET` that loads a stall for the edit page, and `update_and_resubmit`) and the opt-out route, and returning 404 for everything else (round 154). The switchover has no Django read dependency: A16 and part B's stats page and embeds land first (round 153).
- **Protections:** the part A fixes (mass assignment allow-list, email HTML escaping, `compare_digest` checks, resubmit status), plus **Cloudflare's one rate-limit rule on the public write paths** only (submit, edit and opt-out; admin triage paths aren't matched), **5 requests per 10 seconds per IP**, on all year (7.4; doc 20 questions 1 and 7, decided 2026-12-05). No Turnstile for NSW (round 43).
- **Links:** edit and opt-out emails keep today's link scheme, with the constant-time check from part A. **Opt-out links move to `backend.`** (round 157): A23 sets `PUBLIC_API_BASE_URL` to `https://backend.democracysausage.org/api` (staging: `https://staging-backend.democracysausage.org/api`), so links read `/api/0.1/mail/opt_out/?...` on `backend.`. Opt-out links in emails sent before the switchover break (accepted).
- **Mailgun webhook:** moves from the public hostname to the admin host before the switchover (round 63; runbook step). Part A fixes its crash on a call with no signature (`mail_management_views.py:44-56`).

### 6.0a Part C: serverless write path (stretch for NSW, required before the federal election)
> **Superseded where they differ (maintainer, 24 and 31 December 2026).** §6.0a-§6.6 describe the first design, with several small functions and copies of stalls outside the database. The plan is now one public function, Django in Lambda: [doc 23](23-part-c-issues-draft.md). The rules in §6.2, §6.3a and §6.4 still apply unless doc 23 says otherwise.

The rest of section 6 is the full design. It's built for NSW only if parts A and B finish early (round 139); otherwise between NSW and the federal election (round 95). When it lands, the site's `VITE_API_BASE_URL` moves to the functions (for example API Gateway on its own hostname, decided then), and Django's public stall endpoints are removed.

**Python:** if part C goes ahead for NSW, A2 (Django to Python 3.12) comes back into NSW scope with it, so the functions and Django share one version (round 155). Otherwise A2 stays after NSW.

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
- **ULID public stall id**, used in edit and opt-out links (ULID stall permalinks are out of scope: doc 23 Q13, maintainer, 6 Dec 2026). `stalls.id` stays internal. When part C lands, old numeric edit links, and edit links for stalls submitted before it, break. Those stalls are not backfilled into the store. (In the NSW baseline, today's links keep working.)
- **Links** are signed with a **separate HMAC key** (not Django's `SECRET_KEY`), shared by Django and the functions. Use `secrets` for tokens and `hmac.compare_digest` for checks. **Edit links expire when the election ends; opt-out links never expire.**
- **Edit link format: a new short path**, `/edit/{ulid}#t={token}&s={signature}` (the token and signature in the fragment, so they never reach a server log; round 65) (about 125 characters, against about 190 today). The token is `secrets.token_urlsafe(16)` (128 bits from a secure source). The signature is HMAC-SHA256 over the ULID, the token and the stall's election, in base64url. The ULID identifies the stall but grants nothing by itself; the signature does. Expiry needs no URL parameter: the function checks whether the signed election has finished, from the published election data. The edit page loads the election from the stall rather than from the path. Today's `/edit-stall/{election}/?stall_id&token&signature` route is retired.
- **Opt-out link format:** `/opt-out/{ulid}#t={token}&s={signature}` on the public domain, the same scheme as edit links (token in the fragment, round 65) but never expiring. Since the fragment never reaches the server, `/opt-out/` is a site page that reads it and sends it to the opt-out function in a POST, which also stops email link scanners from opting people out by prefetching the link. Today's `/api/0.1/mail/opt_out/` route is retired.
- **One hand-written JSON Schema** defines the submission, with an allow-list of fields, used by the form, the functions and Django's ingest, with contract tests in CI. This fixes the mass-assignment findings (doc 06) in the new path. Django's public stall endpoints are **fixed in place in part A** and **removed when part C lands**.
- **Protections with the write path (part C):** Turnstile on submit and edit; HTML escaping of every user field in emails (doc 06 #2); the CDN rate-limiting rule (on all year, §6.0). No in-function per-IP limit or idempotency keys in the first version. Turnstile fails closed on an invalid token and fails open with a flag if Cloudflare is unreachable (doc 09 §10.3).

### 6.5 Notifications and email
- **Submitter confirmation:** sent immediately by the notifier function.
- **Admin Discord ping:** sent by Django after ingest, with the pending count from Postgres. Nothing is posted during an outage, when nobody could approve anyway. Doc 09's counter in the store is dropped.
- **Approval and decline emails stay with Django**, which handles the admin action anyway, using the same provider and templates as the functions.
- **Email templates are refreshed** while porting (a Claude session drafts the wording, the maintainer edits it in the PR): rewritten wording, a plain-text version, clearer edit instructions, and every user field escaped.
- **Email event logs** (delivered, bounced, opened): for NSW, only the maintainer looks them up, in the provider's own tools. Mailgun has a per-message log in its console. SES has no message log console, so with SES the "basic log pipeline" (event publishing to CloudWatch Logs, queried with Logs Insights) is what plays that role. Showing events per stall in the admin site is on the post-NSW list.
- **Email provider: Mailgun for NSW**, for Django and the functions alike, so the existing `mailgun_webhook` and `MailgunEvents` log keep working. **The Mailgun webhook is kept as is** (round 63): all seven event types (clicked, complaints, delivered, opens, permanent and temporary failures, unsubscribes), stored in full, existing rows kept. Its URL is `https://democracysausage.org/api/0.1/mail/mailgun_webhook/` on the public hostname, so **it's repointed to the admin host before the switchover** (runbook step; Mailgun dashboard, Sending → Webhooks for `mail.democracysausage.org`). Part A fixes the view crashing with a 500 when a call has no signature (`mail_management_views.py:44-56`). **SES after NSW** (section 13). Declining a stall sends no email today (`stall_views.py:245-270`), and that stays.
- **Shared Python package.** The functions are **Python**, sharing one pure-Python package with Django: the schema, signed links, the open rule, tip-off and noms rules, and email rendering from a plain dict (the "edit received" email is rendered by both the notifier and Django). It's a top-level package, `shared/demsausage_core/`, with its own `pyproject.toml` (round 84), no Django imports and a test that imports it with Django unconfigured; the Lambda build copies it in. Django and the functions should run the same Python version: A2 (Python 3.12) is deferred to after NSW (round 116), so it lands before or with part C. One test-vector file for the open rule, tip-off rules and HMAC is used by both test suites. The site computes the same open rule (round 129), replacing its own date helpers (`electionHelpers.ts:7-27`).

### 6.6 Part C operations
- **Ingest speed:** Django picks up queued submissions within seconds when it's up (long-poll).
- **Dead letters:** a message that can't be ingested goes to a dead-letter queue, raises a Discord alarm, and is retried from the AWS console after the fix (SQS's own redrive; maintainer, 2026-12-31).
- **Queue retention: 14 days** for the main and dead-letter queues, so the design survives a Django or Postgres outage of up to 14 days.
- **Secrets** (HMAC key, Mailgun key, Turnstile secret) in **SSM Parameter Store**, read at cold start and cached.
- **Lambda functions ship as container images** (round 78), stored in ECR with a lifecycle rule keeping the last ~10 (round 79). No provisioned concurrency (maintainer, 2026-12-31), replacing round 80: it's added only if real-world performance is really poor (doc 24 §9 Q13).
- **Sentry in the functions** doesn't copy Django's `send_default_pii=True`, and strips `t` and `s` tokens from URLs before reporting.
- **Turnstile in local dev and CI** uses Cloudflare's published test keys.
- **Email-only pause switch:** a flag in a small config file in storage, read by the notifier (cached about 30 s) and flipped with a command. Submissions keep being accepted; only emails stop.
- **Tests:** contract tests (the same payloads accepted or rejected by the functions and by Django ingest), function tests with pytest and moto or straight against staging (decided when part C starts), and shadow mode in staging.

## 7. Platform

### 7.1 Platform: Hybrid 1 (decided, round 56)
**Architect review (blind), 2026-12-03:** [`experiments/platform-review.md`](experiments/platform-review.md), with vendor facts in [`experiments/platform-vendor-facts.md`](experiments/platform-vendor-facts.md). Scores out of 25, on code reuse, Postgres and security, solo ops, platform risk and cost: **Hybrid 1, Cloudflare in front of AWS, 22**; pure AWS 20; writes on the VM 20 but ruled out (writes fail with the VM); Cloudflare reads with AWS writes 17; pure Cloudflare 14. Older cost comparisons are in [`experiments/serverless-cost-comparison.md`](experiments/serverless-cost-comparison.md).
- **Hybrid 1:** Cloudflare Free stays in front (DNS, proxy, cache, the rate-limit rule, Logpush, Access, and Turnstile with part C). Behind it: CloudFront and S3 (separate site and data buckets) for NSW; Python Lambdas, DynamoDB and SQS with part C.
- **The project's existing AWS account** (maintainer, 2027-01-01), in Sydney, with staging and production in the same account as separate, prefixed stacks (rounds 47, 76). Account setup: [doc 19](19-aws-account-setup.md).
- **TLS:** Cloudflare SSL mode **Full (strict)** to CloudFront, with an ACM certificate for the hostname (issued in us-east-1).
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
  - **What this means for Hybrid 1:** Cloudflare serves the cacheable traffic at no cost; CloudFront sees about 2 requests per visit (short-cache files revalidating, plus cache misses), so about 0.4M for a state election and about 3.2M for a federal one, inside CloudFront's 10M free requests and 1 TB free transfer. NSW 2027 is a state election, comparable to Victoria. The figures **confirm the review's estimates** (under $3 a month even federal); pure AWS would be the option at risk, since it pays for all 17M federal requests and 440 GB.
  - **Costs rerun with these figures:** [`experiments/cost-with-real-traffic.md`](experiments/cost-with-real-traffic.md), excluding email (Mailgun, existing) and secrets (SSM, free). Per month, quiet / NSW / federal: **Hybrid 1 about $0.06 / $0.30 / $0.65**; pure AWS about $0.06 / $8.20 / $32 (over budget federal, mostly WAF and requests over 10M); pure Cloudflare about $5 / $5 / $5-8 (new spend); Hybrid 2 about $0.05 / $0.10 / $0.10. At double federal traffic Hybrid 1 is unchanged and pure AWS is about $69.
  - Not collected: today's cached share, a quiet month and the federal zone figures (not kept that long). None of them changes the conclusion: the quiet month only affects the idle cost, which is under a dollar either way.
- **Database host facts:** Postgres is on an AWS EC2 instance, separate from the DigitalOcean droplet, the same host Mapa allowlists. Its **IPv6 address persists across stop and start** (AWS docs, rechecked 2026-12-03), so resizing for elections doesn't break an IPv6 allowlist. It changes if the instance is terminated or rebuilt, so the runbook for a rebuild includes updating the allowlist. The public IPv4 changes on stop and start (no Elastic IP, maintainer's choice).
- **The admin side is meant to go serverless later** on Mapa's AWS pattern (13).

#### Why CloudFront stays (round 143)
On the Free plan, Cloudflare's Origin Rules can only override the destination port; Host header, SNI and DNS-record overrides are Enterprise-only (Cloudflare docs, checked 2026-12-05). So Cloudflare alone can't route paths on one hostname to different origins, or reach a private S3 bucket over HTTPS. The alternatives were worse:
- **Cloudflare straight to a public S3 bucket:** HTTP only to the website endpoint, a public bucket anyone can hit directly, paying S3 egress.
- **A Worker that signs requests to S3:** Workers run before the cache on every request, and the free 100k requests a day wouldn't last polling day.
- **R2 instead of S3:** free egress, but the data leaves the AWS account and decided work would be redone.

**CloudFront setup:**
- **Price class All** (round 143): only it includes Australia and New Zealand. With 100 or 200, Cloudflare's Sydney edge would fetch misses from overseas. CloudFront's always-free tier (1 TB and 10M requests a month) covers our traffic, since Cloudflare absorbs most of it.
- **No Origin Shield:** Cloudflare is the real cache.
- **Origin Access Control** keeps both buckets private. CloudFront's role also gets **`s3:ListBucket`**, so missing files are real 404s rather than 403s; error responses are cached for about 10 seconds (round 145). Listing is a side effect, but everything in the buckets is public.
- **One CloudFront Function** (rounds 145, 146, 149, 150): JavaScript in the lightweight `cloudfront-js-2.0` runtime (not Lambda; up to 10 KB, under a millisecond, no network access, no cold starts). It:
  1. returns 403 without the secret origin header, on every behaviour, so all traffic goes through Cloudflare's cache, rate limit and Logpush (the only alternative, AWS WAF, costs about US$5+ a month);
  2. maps compat query strings to file paths;
  3. sends known app routes to `index.html`;
  4. returns the 410s for retired third-party GET routes.
  
  It's unit-tested in CI and can be tested against AWS with `aws cloudfront test-function`. 2M invocations a month are free, then US$0.10 a million; federal scale is about 3.2M.
- **Custom error response:** origin 404s get the branded `404.html` with a 404 status (round 152). The function's own 403s and 410s aren't affected.
- **CloudFront standard logs** go to S3 and are kept 30 days, as an origin-debugging aid (round 145). They see only Cloudflare's cache misses. Their client IP is Cloudflare's edge, but the visitor's IP is in the `X-Forwarded-For` field, so they hold visitor IPs too.

**Cloudflare cache rules respect origin headers** (round 143), with "use Cache-Control if present, bypass if not", so a file missing its header goes uncached to CloudFront, which is safe. **Cloudflare honours `stale-if-error` and `stale-while-revalidate` on every plan** for origin 500, 502, 503 and 504 (round 144). Two things turn that off and are avoided: **Always Online** (Terraform turns it off explicitly) and the directives listed in 4.1. Whether stale serving also covers Cloudflare failing to connect at all (52x) isn't documented; the staging test in 10 settles it.

### 7.2 Reaching Postgres (part C)
**Decided: the VM pulls from the queue** (round 48): outbound only, no change to the allowlist. Documented fallbacks:
- **AWS, Mapa's approach:** an ingest Lambda in a dual-stack VPC with no NAT gateway connects over IPv6, with the database allowlisting the subnets' IPv6 `/64`s. A NAT gateway (~US$47 a month) is ruled out.
- **Cloudflare:** Hyperdrive through Cloudflare Tunnel, with `cloudflared` on the VM.

### 7.3 Domain layout
- **`democracysausage.org`** moves entirely to Cloudflare → CloudFront: the site, the published data, the compat rewrites and the 410s.
- **`www.democracysausage.org` redirects to the apex** with a Cloudflare redirect rule, set up at the switchover (round 67). No other hostname serves the public site.
- **`preview.democracysausage.org`** points at production CloudFront, behind Access, for the go/no-go checks inside the switchover window, and is removed after the switchover (round 157).
- **`backend.democracysausage.org`** (and `staging-backend.`): Cloudflare → nginx on the VM, public write routes only (round 148).
- **The admin host** (`admin.democracysausage.org`, plus `staging-admin.` and `admin.test.`) stays pointing at the VM through Cloudflare, untouched by AWS: the admin site, the admin API, Google and Azure AD login, and the Mailgun webhook (moved there before the switchover). Checked (round 64): admin-redesign's API base is the admin host and the OAuth callbacks are on the admin hosts only.
- **The lookups kept for admin require login** after the switchover (`lookup/`, `nearby/`, `stall_lookup/`, `nearby_bbox/`, `elections/{id}/stats/`; all `AllowAny` today). `search/` stays open to logged-out callers for searches by name only, in public elections (PR #4797).
- **Staging** keeps today's hostnames (round 53). Django runs on the Raspberry Pi through Cloudflare Tunnel; the cloud side is a second stack in the same AWS account. It goes behind **Cloudflare Access** with part D's Terraform (rounds 139, 141), since it holds real personal data.

### 7.4 Infrastructure and CI
- **Terraform for AWS and Cloudflare** (round 76), replacing CDK. Layout (round 125):
  - `infra/account`: account-wide settings (CloudTrail, region lock to Sydney plus us-east-1, account-level S3 Block Public Access, Access Analyzer, tags);
  - `infra/bootstrap`: the OIDC provider and roles, applied once from the maintainer's laptop (doc 19 step 6);
  - `infra/modules`: shared modules, including a reusable static-site module (public now, admin later) and the VM's IAM user in its own module (round 84);
  - `infra/envs/staging` and `infra/envs/production`: one root and state per environment, for the AWS side only;
  - **`infra/cloudflare`:** one shared root for the zone-wide settings, **every Cloudflare record**, and the ACM certificates with their validation (rounds 146, 158).
- **State:** a versioned, encrypted S3 bucket created by hand, with S3-native locking (round 77; doc 19 step 5). Before NSW, Terraform manages only what the project adds; the existing zone, VM and database are imported after NSW.
- **The shared Cloudflare root** owns the rulesets, Logpush, Access and every DNS record, because staging and production share one zone, and on Free a subdomain can't be its own zone (Enterprise only) and each zone has one ruleset per phase (rounds 146, 151). **It's applied from the `staging` branch.**
  - **Rules stay environment-neutral plumbing,** each naming its hostnames in its expression: one cache rule, the secret-header transform rule, the one rate-limit rule, the `www` redirect, Logpush and Access. Everything that varies by environment lives in that environment's own AWS root.
  - **The rate-limit rule can't name hostnames.** On Free its expression can use only the path and Verified Bot (Cloudflare docs, checked 2026-12-05), with one rule per zone, counting by IP over 10 seconds and a 10-second block. Admin triage uses different paths (`stalls/pending/`, `stalls/{id}/approve/`, `/decline/`, `/approve_and_add/`, `/match_to_polling_place/`, `pending_unofficial/`), so the rule matches only the public write paths: path equals `/api/0.1/stalls/` (submit), path contains `update_and_resubmit` (edit), or path equals `/api/0.1/mail/opt_out/`. **5 requests per 10 seconds per IP, then a 10-second block, on all year** (decided 2026-12-05). The token read of a stall (`GET /api/0.1/stalls/{id}/`) isn't covered. Changes to it apply to staging and production at once (round 158).
  - **Certificates** (round 158): the ACM certificates (in `us-east-1`), their validation records and `aws_acm_certificate_validation` are in this root, so one apply issues a certificate. Keeping them in the env roots would be circular: CloudFront takes an alias only once its certificate is issued, and the production root applies only from `production`, which isn't released before the switchover. Env roots read the certificate ARNs, and this root reads the CloudFront domains, through `terraform_remote_state`.
  - **Apply order on a push to `staging`:** `infra/account` → `infra/cloudflare` → `infra/envs/staging`. A record that needs an env output (`staging.`, `preview.`, the apex) is added in a PR after that env has applied.
  - **Hand-made records** (`staging.`, the apex, `www`) are brought under Terraform with `import` blocks, or deleted just before the apply that replaces them. Rehearsed on `staging.` first (round 158).
  - **Rule changes roll out by hostname in two PRs:** first a new version scoped to staging's hostname, then, once it works, widened to production's hostname with the old version removed. A widened change goes live when it merges to `staging`, so it mustn't depend on code not yet on production.
- **Plans run on every PR; applies run automatically on merge** for both staging and production (round 150). Review happens on the PR plan.
- **`prevent_destroy`** on the data bucket and the access-log bucket (round 150): a plan that would delete either fails instead.
- **GitHub OIDC, no long-lived keys for people or CI:** a read-only `plan` role that PRs and the `staging` and `production` refs can assume, and `apply-staging` and `apply-production` roles trusted only from the `terraform-staging` and `terraform-production` GitHub environments, each limited to its branch (round 59; doc 19). The `infra/cloudflare` apply job runs under `terraform-staging` with the other staging applies (round 158). The `plan` role is denied `s3:GetObject` and `s3:GetObjectVersion` on the access-log and CloudTrail buckets.
- **Two Cloudflare API tokens,** both scoped to the zone (round 152): a **read-only plan token** as a repository secret, and an **edit token** in the `terraform-staging` GitHub Environment, limited to the `staging` branch. Agent PRs can reach only the read-only token.
- **The secret origin header** is generated by Terraform (`random_password` in `infra/cloudflare`), written into the Cloudflare transform rule and baked into the CloudFront Function on apply. It lives only in the encrypted state. It guards against cache bypass and cost, not data, so there's no scheduled rotation; if it leaks, re-run apply (round 150).
- **The VM's IAM keys:** one per environment, each scoped to that environment's data bucket (and its queue, with part C). Terraform creates the IAM users; the maintainer creates each key by hand so it never sits in state, and stores it in the VM's secrets env file. Rotated after NSW and on any suspected leak (round 150).
- **Site deploys:** a **separate GitHub Actions workflow per branch** (round 145). On push to `staging` or `production`: build, upload the hashed assets (immutable for a year), then the unhashed files and `404.html` (short cache), then `index.html`, then delete keys that are **both** missing from the current build and older than 30 days, so open tabs never hit a missing chunk (round 158). Its OIDC role can write only that environment's site bucket. No cache purge. Terraform's workflow runs only on `infra/` changes.
- **Releases:** nothing is released from `staging` to `production` until the switchover (round 157). Until then, an urgent production fix is cherry-picked onto a branch off `production` and merged by PR (doc 20 §7). After the switchover, normal promotion resumes.
- **Rollback:** fix it on `staging` and promote through the usual workflows (round 150). Urgent fixes in the freeze and on polling day take the same path, fast (round 117).
- **Django deploys** stay as today's workflows (`staging_cicd.yml`, `prod_cicd.yml`), building and pushing images on merge.
- **CI from part A** (A1; rounds 78-79): Django tests with Postgres/PostGIS and Redis service containers, the frontend typecheck and build, lint (ruff and biome) and `makemigrations --check`, required on PRs to `staging` and `production`. A `copilot-setup-steps` workflow reuses the same services (round 119).
- **Dependabot:** points at `staging` (A0). **No Dependabot for Terraform providers until after NSW** (round 152): they're pinned by the committed `.terraform.lock.hcl`. Dependabot does keep GitHub Actions current (maintainer, 2026-12-06). Dependabot auto-merge is off (rounds 107, 114).
- **Budget:** US$20 a month with a cost-anomaly alert, set up by hand (doc 19 step 4).

### 7.5 Access logs (round 145)
Today's nginx access logs are kept forever. The equivalent after the switchover:
- **Cloudflare Logpush of the HTTP requests dataset, every field, to a dedicated S3 log bucket, kept forever** (rounds 145, 146). It covers every request at the edge with the real client IP, user agent, referrer, URI with query string, status, cache status and timing.
- **Confirmed on the Free plan** in Cloudflare's docs (2026-12-05): "Logpush is available with self-service, usage-based pricing on Free, Pro, and Business plans." The legacy Logpull API is still Enterprise-only.
- **Cost:** 25 GB a month per account is included, then US$0.10 per GB to S3. With every field (about 3.25 kB a record raw), Victoria-size months (about 2.2M requests) are about 7 GB; a federal month (about 17M) is about 55 GB, roughly US$3 over if billed on raw size. Stored gzipped, moved to Glacier Instant Retrieval after 90 days, never expired: cents a month.
- **Set up in Terraform** (`cloudflare_logpush_job`, with S3's ownership challenge) **before the switchover**, because Logpush doesn't backfill. The log bucket is in `infra/account`, with a bucket policy letting Cloudflare's Logpush principal write (Access Analyzer flags it, as intended; round 158). How to query the logs is decided later.
- **Fallback, only if the account check disagrees:** a pass-through logging Worker on Workers Paid (about US$5-9 a month) with Workers Trace Events Logpush to the same bucket.
- **Privacy:** keeping IPs forever reverses round 36's post-NSW item on IP retention. The privacy wording should say access logs, including IP addresses, are kept indefinitely.
- The write routes on `backend.` are also logged by nginx on the VM, as today.

## 8. Operations
- **Uptime: the existing Cronitor checks** ("Monibot", alerting Discord) gain `elections.json` reachable and valid JSON, which replaces the `lookup/` check at the switchover (that route returns 410). The `current_map_image/` check stays. A third check hits a health route on `backend.` that touches the database, because the other two are served from S3 and keep passing when the VM or Postgres is down (round 160). A freshness check would false-alarm when nothing changes, so publish lag is checked with the runbook command (no alarm for NSW, round 155).
- **Runbooks:** phone-friendly Markdown in `docs/runbooks/` (round 120): short numbered steps and copy-paste commands, readable on GitHub mobile. `FEDERAL_ELECTIONS.md` and `STATE_ELECTIONS.md` fold into one election runbook (before, polling day, after), with the one-page polling-day runbook beside it (both doc 20 D14; the switchover runbook is D12). Each PR updates `ARCHITECTURE.md` (a short current-state summary at the repo root, created in A0, round 72) and the runbook where behaviour changes (round 119).
- **Operational tasks are non-interactive management commands** with JSON output, run with `docker exec` for NSW (round 85); admin buttons for the common ones (the Republish button) call the same code (round 87).
- **Polling-day change freeze** from the Saturday before polling day to the Monday after (20-29 March 2027): urgent fixes only, through the normal PR path, fast (rounds 37, 117). It sits inside the wider code freeze from the end of February.
- **Polling day:** one person, the maintainer, on call (round 109), with a one-page runbook: alarms, republishing, the Cloudflare and AWS consoles, and Django or the database being down (what still works, what to tell admins, what to check when it's back). Problems are announced on social media only; no on-site banner (round 73).
- **Alerts for NSW go to the current Discord channel, which is also the phone push** (round 155). There's no separate paging channel or new alarm code. What alerts: the existing Cronitor checks (with `elections.json` and the `backend.` health check added), the map image's three-failures alarm (round 65), and the AWS budget and anomaly emails.
- **Deferred until after NSW** (round 155): the publish-lag alarm, a Sentry alert rule on write-route 5xx spikes, a budget-to-Discord forwarder, and with part C the dead-letter, queue-backlog, function-error and Turnstile fail-open alarms. Email bounce and complaint alarms are also post-NSW (round 65). On polling day, publish lag is watched with the runbook command and the dashboard.
- **No extra RQ worker monitoring** for NSW (round 80): a stuck worker shows as publish lag in `publish_status`. **The database EC2's existing backups are trusted for NSW,** with no restore test or extra dump (round 80).
- **Postgres TLS** (round 84): A18 adds a `DB_SSLMODE` setting; it's set to `require` on production and staging once the maintainer confirms `ssl = on` (inputs §13).
- **Monitoring:** Sentry, in Django's existing project (sponsored plan, so polling-day quota isn't a concern; round 73), tagged by component. For NSW, a runbook command prints last publish and publish lag; the admins-only status page is post-NSW.
- **Ops dashboard:** for election-day monitoring by the maintainer and one or two others; it must keep working when the admin or database is down, and it's the alert inbox, keeping history (rounds 96-97, 101). Today it's a laptop Python script generating static HTML from many sources. A hosted collector is nice to have for NSW, not essential; the laptop script is the fallback (round 123). Design open (10).
- **Billing:** the US$20 budget (alerts at 50%, 80% and 100% of actual and 100% of forecast) and a daily anomaly alert, both alert-only; nothing shuts down automatically. Election-month costs are also checked by hand (rounds 112, 123).
- **Access:** the maintainer only, with MFA, plus CI through GitHub OIDC (round 72; the bus-factor risk is accepted). **Build agents never get staging or production credentials** (round 119): anything touching real infrastructure goes through CI or the maintainer.
- **Staging:** Django, Postgres and the workers run on a **Raspberry Pi with an SSD**, through **Cloudflare Tunnel**. Its Postgres is refreshed from production with `db-pg/scripts/replace-staging-with-prod.sh`, so it holds **real submitter emails and IPs** (round 138). So:
  - staging's Django sends email **only to an allowlist** (A10), logging everything else;
  - staging goes behind **Cloudflare Access** with part D (round 141), with a service token for automated tests and for the Selenium screenshot job, which adds the `CF_Authorization` cookie the token earns to its browser session (round 158);
  - after NSW, the refresh script also scrubs emails.
- **Logs:** access logs as in 7.5. Function logs (part C) in CloudWatch with no expiry for NSW. IP addresses can be personal information. **Democracy Sausage is a volunteer-run group with no legal entity and no turnover** (round 57), and the small-business exemption is confirmed (round 156). The design still follows the APPs as good practice, revisited if the small-business exemption is removed or the project incorporates.
- **Privacy wording** on the site is updated at the switchover (round 82): analytics, Sentry for errors, what submitters' emails are used for, and access logs with IPs kept indefinitely.
- **Edit and opt-out tokens in logs:** today's links carry tokens in the query string. Accepted for NSW (round 65): they stop working when the election ends and only the maintainer can read the logs. Part C's links carry them in the URL fragment.
- **NSW success means all four** (round 122): no outage on polling day; freshness held (5-15 s); AWS cost within the US$20 budget; and less of the maintainer's time on polling day. **A post-NSW review** the week after, drafted by Claude from logs, alarms, Sentry and the maintainer's notes, measured against those four (rounds 122-123).

## 8a. Code, test data and testing
- **Code lives in this repo:** `infra/` for Terraform, the CloudFront Function with its tests, and (part C) `serverless/` for the functions and `shared/demsausage_core/` for the shared Python package (round 84).
- **Test data is synthetic and committed** (rounds 141-143). A21 patches migrations 0028 and 0052 so a fresh database migrates, and adds a seeded `generate_synthetic_data` command that refuses to run in production and uses reserved-range fake emails and IPs. It's run once at each size and the output committed as Django fixtures:
  - **small** (`--small`, made-up positions): tests, golden files and agents;
  - **federal-size** (gzipped `.json.gz`): dev and the load tests. It places booths at real public booth positions from the public Federal 2025 map file (supplied or downloaded at generation time); all names, text, stalls and people are fake. The map file itself is never committed.
  
  They're regenerated only when the schema or the generator changes.
- **Testing for NSW:**
  - publisher golden files (5.2) and the CloudFront Function's unit tests;
  - part B tested locally against the local sink (round 111), and by hand for NSW (round 112); Playwright automation after NSW;
  - a real-device check through a device cloud before the switchover: an older Android on Chrome, a recent and an older iPhone on Safari, and desktop Firefox (rounds 74-75);
  - **a basic load test on staging** (Locust): a read burst, and submissions through Django;
  - **a sizing load test** on a temporary production-sized clone in AWS (VM and database matching production), with the federal-size synthetic data, torn down afterwards (rounds 104, 140). It decides the NSW VM and database sizes (round 103).
  - part D staging checks: brotli served plain, gzip and br to clients asking for each (round 125); the stale-if-error test (10).
- **How agents work** (rounds 112, 117-119, 142): one issue per PR, opened as a draft and marked ready only after CI is green and an agent code review's findings are fixed; then the coordinating session messages the maintainer. At most 2-3 build sessions at once.
- **Switch to published files is a hard cut in code:** the new data layer replaces the API calls, with no runtime flag (round 109).

## 9. Delivery plan

### 9.1 Parts
The build is four parts, tracked as GitHub issues under an **NSW 2027** milestone with a label per part:
- **A. Django prep,** merged to `staging` as each piece is ready and released to production in the one release inside the switchover window (round 157, replacing round 48's "shipped as ready"; urgent fixes are cherry-picked, doc 20 §7). Drafted in [doc 18](18-part-a-issues-draft.md): automation to `staging` and `AGENTS.md` (A0), CI (A1), the client IP helper (A3), the stall endpoint fixes (A4-A7), hiding `stall.source` (A9), the staging email allowlist and timeouts (A10), the publishing chain (A11-A17), small fixes (A18), the Azure AD login fix (A19), the `browserslist` leftover (A20), synthetic data (A21), stall emails linking to booths (A22), the `backend.` hostname's Django and nginx side (A23), map images (A24), the switchover Django PR (A25), the one "open" rule (A26) and the backfill diff (A27). **Deferred to after NSW:** A2 (Python 3.12; Python 3.10 has been end-of-life since October 2026, accepted like Django 4.2) and A8 (stall ULIDs) (round 116).
- **B. Read path:** the site reading `elections.json`, the points and card files, client-side nearby, lookup and by-ids, permalinks, then embeds and the stats page.
- **C. Write path** (stretch): schema, functions, store, queue, ingest, ULID links, templates.
- **D. Infrastructure and switchover:** Terraform (7.4), staging, Logpush, load tests, the switchover.

**Django stays on 4.2 through NSW** (round 107) despite its known advisories; exposure narrows when public reads leave Django, and the rate-limit rule covers the write routes.

### 9.2 Schedule
**The cross-part implementation plan** (milestones, gates, critical path, week-by-week, and the part B and D issue drafts) is [doc 20](20-nsw-implementation-plan.md).

The triage and week-by-week schedule are in doc 18 (rounds 115-116, 142, 157). In outline:

| When | Work |
|---|---|
| Week of 7 Dec | A0; A1 with the Copilot setup and the Redis swap; A19; A7+A20. Terraform bootstrap and CI. |
| Week of 14 Dec | A4+A5; A9; A6+A10; A3+A21. Account baseline and the staging stack. The maintainer creates the Cloudflare tokens. |
| 21 Dec to 3 Jan | A26, A12+A11, A14, A15, A24, A17, A22, A23. Part B's core read path; the CloudFront Function, the shared Cloudflare root (staging hostnames, both certificates, Logpush) and site deploys. |
| Week of 4 Jan | A16, A27, A25 (on staging). Part B's stats page, embeds and privacy wording. The staging flip as the timed switchover rehearsal; staging checks; basic load test; the production root written (plan only). |
| Week of 11 Jan | Buffer for fixes from the rehearsal. Final go/no-go by Fri 29 Jan. |
| **30-31 Jan** | **Switchover:** the one release to production, the production stack, backfill, preview checks, the DNS flip (9.4). 16-17 January only if the rehearsal is clean by Wednesday 13 January. |
| 18 Jan to 6 Feb | A13, rest of A18. The `elections.json` Cronitor check, Web Vitals, sizing load test, the election and polling-day runbooks (D14). |
| ~6-13 Feb | NSW submissions open. |
| ~20 Feb | NSW polling places loaded (staging, then production). |
| 20-21 Feb | Polling-day dress rehearsal on staging, including a federal-size load. |
| End of Feb | Code freeze: fixes only; loading and publishing fixes exempt (rounds 102, 121). |
| 20-29 Mar | Polling-day change freeze: urgent fixes only (round 37). |
| 27 Mar | NSW polling day. |
| Week after | Post-NSW review. |

- **Issues are created in rolling batches,** about two weeks' worth at a time, once PR #4646 has merged (round 117).
- **Builders:** Claude cloud sessions and GitHub Copilot, started by the coordinating Claude session. Each issue names a suggested agent (docs 18 and 20): Copilot for small, self-contained issues with clear tests; Claude sessions for Terraform, Cloudflare, the publishing chain, the chunk loader, multi-system work and the runbook (rounds 118, 158). The maintainer reviews and merges, at about 3-5 small PRs a week, more over the Christmas block (round 112).
- **The delivery-architect agent** reviews each piece before it's built, and its expectations go into the issue.

### 9.3 Cut list
- **Already deferred:** content-hashed card files, shadow mode and the extended load-test scenarios, the per-election share card (doc 18 triage).
- **If the schedule slips** (round 68): the switchover ships with the map, cards and the site's own data only. The compat copies, stats and map images follow as soon as they're ready. Until then third-party `/api/0.1` reads fail: A23's nginx block refuses them and A25 deletes the views, so there's no Django fallback (round 161, replacing round 153). NSW opening isn't delayed for them.
- **Must stay for NSW:** the compat copies, stats published with each publish, and the national map image.
- **Publish speed:** if a federal-size publish can't meet the 5-15 s target, the maintainer is consulted before choosing a fallback.

### 9.4 Switchover (30-31 January 2027)
**Dress rehearsal first:** the switchover is rehearsed on staging, timed, and the runbook fixed from what breaks (round 71). The rehearsal is the staging flip itself: D6's PR that points `staging.` at staging CloudFront, with the backfill, `republish_all --force`, A25 and the checks run as they will be on production (round 158). Brief downtime is acceptable, with no maintenance page. Done quietly, with no announcement (round 75).

**Nothing reaches production before the window** (round 157). The window holds the one release from `staging` to `production`, which brings every part A fix, the production stack (D8), the site deploy and A25. The runbook is `docs/runbooks/switchover.md` (D12); doc 20 §5 has the step order and timings.

**Go/no-go, part 1, by Friday 29 January (on staging):**
- the rehearsal done and timed, the runbook fixed, and the production backfill's time estimated from staging;
- A27's diff clean, or each difference explained;
- the staging checks (D9) and the basic load test (D10) done;
- the production root's plan reviewed; the production certificate issued;
- Logpush delivering to the log bucket;
- admin working on its host, with the Mailgun webhook repointed there (round 63);
- a real-device check of the staging site through a device cloud (iOS Safari and an older Android at least);
- the privacy wording approved (B13);
- if part C has landed: the functions' sending path verified and a test email delivered.

**Go/no-go, part 2, inside the window (on `preview.`, before the DNS flip):**
- every past election published, and spot-checked by hand (map, cards, permalinks, stats, embeds for several elections);
- the site working against production storage through `preview.`;
- `backend.` serving the write routes, with CORS and the rate-limit rule checked;
- `publish_status` showing every current election published at its latest version.

Then point the public hostname at CloudFront. **No rollback to Django** for reads once the DNS has flipped; problems are fixed forward. Before the flip, a no-go means restarting the containers on the previous images: A12's migration only adds columns, so the old code runs on the new schema. **Removed the same day:**
- the memcached-backed public routes and the public-redesign build from the production nginx image (A25), and the public server blocks on the VM (maintained by hand, so a runbook step, done before the new nginx image starts, because those blocks include `django_memcached.conf`);
- Django's public-only read views (`map/`, `export/` (with no published copy, 2026-12-31), `elections/public/`, `elections/upcoming/`, `map_image/`, `current_map_image/`) (A25). **Kept, on the admin host, requiring login:** `polling_places/lookup/`, `nearby/`, `stall_lookup/`, `nearby_bbox/` and `elections/{id}/stats/`. `polling_places/search/` stays public for searches by name (PR #4797);
- **memcached** (A25): the remaining `cache.*` calls are deleted with the views and job code they belong to; the election stats cache (`serializers.py:348, 374`) moves to Django's local-memory cache;
- Django's public stall write endpoints **only if part C has landed**; in the NSW baseline they stay, fixed in part A.

`preview.` is removed in the week after. Tabs open across the switchover still run the old code and get errors until reloaded. Accepted (round 62): the switchover is before NSW opens, when traffic is low. No communications are needed: the log analysis found no contactable outside API users (round 59).

## 10. Open items and pending inputs

| Item | Waiting on |
|---|---|
| **Election-period database:** RDS or DigitalOcean Managed PostgreSQL, and its size (rounds 94-95, 102-103) | Federal 2025's CloudWatch figures (inputs §7); needed before the federal election, not NSW |
| **Ops dashboard design:** a collector plus a static page behind Access is recommended, not decided (rounds 96-97, 101, 123) | The maintainer pushing the dashboard branch for review |
| **Logpush on our account:** HTTP requests dataset, S3 destination, and whether a payment method is needed (round 145) | The maintainer's dashboard check (inputs §9) |
| **Stale serving when Cloudflare can't connect at all (52x), and `max-age=0` behaviour** (round 144) | The part D staging test: cache a file, make the origin return 503, check Cloudflare serves stale for `index.html` and a short-cache file, repeat with the origin unreachable, check `max-age=0` is cached and revalidated |
| **Brotli to gzip:** whether Cloudflare re-encodes br as gzip for gzip-only clients (round 126) | The part D staging check (either outcome is readable) |
| **Microsoft login:** keep and fix (`oid`/`tid`, pinned tenant) or remove (round 108) | `experiments/azure_login_usage.sql` counts; decides A19. Switching it off as a stopgap was skipped (round 109) |
| **Other inputs** (inputs file) | Mapbox token URL restriction (§6), GA browser and OS versions (§8), `loader_duration.sql` (federal loader run time, §12), Postgres `ssl = on` on production and the Pi (§13) |

### 10.1 D9 staging check results (to fill in)
The maintainer fills this in at the rehearsal (doc 20 D9), running `infra/staging-checks/` on the flipped staging; the raw `--json` output goes in the D9 issue (#4720). The two rows above stay open until these results are in and reviewed. If a result calls for a header change, it's raised as a question.

Run on: _date_, Cloudflare data centre: _the three letters at the end of a result's `cf-ray`_.

| Check | Path | Expected | Status, `cf-cache-status`, `Age` (check 4: `Content-Encoding`, bytes) | Result |
|---|---|---|---|---|
| 1. Origin returns 503 | `/_d9/index.html` (`max-age=0, stale-if-error=86400`) | 200 `STALE` | | |
| 1. Origin returns 503 | `/_d9/short.json` (short class) | 200 `STALE` | | |
| 2. Origin unreachable (52x) | a new uncached path (`/_d9/nope-...`), before the checks below | 521, 522 or 523; any other code means 52x can't be tested this way | | |
| 2. Origin unreachable (52x) | `/_d9/index.html` | Unknown: 200 `STALE`, or the 52x code | | |
| 2. Origin unreachable (52x) | `/_d9/short.json` | As above | | |
| 2. Origin unreachable (52x) | `/` and `/data/elections.json` | As above | | |
| 3. `max-age=0` | `/` and `/_d9/index.html`, 2nd and 3rd fetch | 200 `REVALIDATED` (or `EXPIRED`), not `BYPASS` or `DYNAMIC` | | |
| 4. Brotli, `Accept-Encoding: br` | a points file | 200, `Content-Encoding: br` | | |
| 4. Brotli, `Accept-Encoding: gzip` | a points file | 200, gzip or plain (either is readable) | | |
| 4. Brotli, no `Accept-Encoding` | a points file | 200, plain | | |

What it means for the plan: _for example, whether stale-if-error covers 52x, so an unreachable origin still serves the site_.

## 11. Trade-offs accepted
- Freshness has a floor of build time plus about 5 s; pending stalls are never public.
- Everything public is precomputed; anything that isn't needs a function.
- Publishing stops if Django is down; it's watched, not prevented (no publish-lag alarm for NSW, round 155).
- In the NSW baseline, submissions and edits fail during an outage. Admin is unavailable during an outage.
- Redis, the RQ worker and rq-dashboard stay through NSW. Memcached goes at the switchover.
- No rollback to Django for reads after the switchover.
- Django 4.2 and Python 3.10 stay through NSW despite being end-of-life (rounds 107, 116).
- Access logs, including IPs, are kept forever (round 145).
- Staging holds real personal data, protected by the email allowlist, Access and no agent credentials (round 138).
- Staging and production share one Cloudflare zone; Cloudflare rule changes are tested by hostname scoping, not a separate zone (round 151).
- The maintainer is the only person with AWS and Cloudflare access (round 72).

## 12. Superseded in earlier docs
- **Doc 08:** per-booth fan-out as the default (now light points plus Hilbert card chunks); `manifest.json` with a 30 s cache (now `elections.json` at about 5 s); `/by_ids/` cap of 50 (now 20).
- **Doc 09:** Discord pending counter in DynamoDB and its reconcile (now counted from Postgres after ingest); "Django as fallback origin" for rollback (now no rollback); Discord ping from the notifier function (now from Django); AWS assumed (now Hybrid 1); in-function per-IP limit and idempotency keys (not in the first version); writes forwarded through the CDN (now the site posts to `backend.` for NSW).
- **Doc 13:** publisher before the static site, and "memcached first" (now RQ plus `publish_election()` for NSW, with no memcached sink); scheduled sweep (now watched by hand for NSW, round 155); LISTEN/NOTIFY publisher (now SQS plus a sweep after NSW).
- **Doc 14:** Pillow render and zoomed-in views before NSW (now after; national image only for NSW).

## 13. Post-NSW list
Parked until after NSW 2027. Not in priority order. **Before the federal election** (possibly from August 2027): part C and the managed election database must land (round 95).

**Publishing and back end**
- **Serverless write path (part C),** if it didn't land for NSW: functions, store, queue, ingest, ULID links, removal of Django's public stall endpoints.
- **A2 Python 3.12 and A8 stall ULIDs** (deferred in round 116).
- **Publish trigger off RQ** (round 83): SQS on commit plus a 1-minute scheduled sweep; remove Redis, the RQ worker and rq-dashboard.
- **Import model (doc 13):** the loader becomes upload, process, review, approve, apply.
- **Pillow map images (doc 14):** remove Selenium, Firefox and geckodriver; apply to Mapbox's non-profit programme. The renderer reads the published points file, not Postgres, so it runs outside the VPC with Mapbox access (round 86).
- **Faster GeoJSON build,** if the ~6 s federal build is too slow.
- **Scheduled stale sweep** (NSW watches publish lag by hand).
- **Alarms** (round 155): publish lag, a Sentry alert rule on write-route 5xx spikes, a budget-to-Discord forwarder, and with part C the dead-letter, backlog, function-error and Turnstile fail-open alarms.
- **Django 5.2 LTS upgrade.**
- **Database hosting:** the managed election-period database (RDS or DigitalOcean), and Democracy Sausage's database on the maintainer's Raspberry Pi between elections, moved by a rehearsed `pg_dump`/restore runbook, reached over IPv6 with an allowlist and TLS (rounds 88-95). Mapa's app stays serverless; only the shared database moves to the Pi (round 120).

**Public site**
- **Make the map and points load as fast as possible** (round 99). About 8 s to points ready on a throttled phone isn't acceptable; the target is set when the work starts. It covers the JavaScript bundle (one 543 KB gzip vendor chunk today: route splitting, a smaller vendor bundle, brotli-11), the points file (preload, short keys, slimmer fields), the base map (don't wait for it, bundle the style, preconnect), round trips before the first draw, and a performance budget in CI. Measured with the layout harness from git history (`0fd881b2`) plus real-user Web Vitals.
- **Card-loading refinements** (round 133), each only if measured to help.
- **Content-hashed card files with stable chunks** (rounds 83, 131): only changed files written per publish; chunk by adaptive quadtree or fixed Hilbert cut points.
- **Generated file-shape contract** (round 127): Python models (for example pydantic) generating the site's TypeScript types.
- **How open tabs and embeds pick up new data**; reload-only for NSW.
- **"Pause submissions" switch** (round 110): a pre-made, disabled Cloudflare rule that blocks the write routes with a friendly message.
- **OpenFreeMap as a fallback base map** (round 100, doc 17).
- **Per-election share card,** if it slipped; **electorate map images and pages.**
- **Offline support:** a service worker caching the app shell and the last points file.
- **Playwright automation** for the read path (round 112); **accessibility check** (round 82).
- **Documented open-data feed.**

**Submissions and email**
- **Move email to SES,** with an event log replacing `MailgunEvents`.
- **Per-IP rate limit in the submit function; idempotency keys; bulk decline** in admin.
- **Email only verified addresses** (doc 06); **email events per stall** in admin; **bounce and complaint alarms** (round 65).
- **Re-check Cloudflare Email Service** once it leaves beta.

**Operations, hosting and security**
- **Security headers at the CDN** (Content-Security-Policy, starting report-only, allowing Google Analytics and Cloudflare Web Analytics; HSTS and the rest).
- **Fully serverless admin on Mapa's pattern,** then **retire the VM**.
- **Import existing infrastructure into Terraform** (round 77).
- **Scheduled commands** run by EventBridge through the jobs function (rounds 85, 87; doc 24 §9 Q12). The GitHub Actions "Run command" workflow is dropped (maintainer, 2026-12-31; doc 24 JB11).
- **IPv4-only services from a no-NAT VPC** (round 85): Mailgun, Discord and Mapbox have no IPv6. Email moves to SES (dual-stack); urgent alarms go CloudWatch → SNS → a non-VPC Lambda → Discord (round 87). No NAT gateway.
- **The ops dashboard's feed** from the new stack: an authenticated admin status endpoint, if the dashboard design wants one (rounds 88-89). Not for NSW: the laptop dashboard reads Postgres; decide once it's settled where the dashboard lives (round 160).
- **Dependabot for Terraform providers and GitHub Actions** (round 152); **Dependabot auto-merge** only with the safe `on: pull_request` pattern (round 114); **Dependabot triage** after deleting legacy folders.
- **Protect the `staging` branch** (round 119).
- **Delete legacy frontends and dead folders** (round 72).
- **Failure drill on staging** (round 103).
- **Log tiering** for CloudWatch function logs; **querying the Logpush logs** (round 146); **rotate and compress the VM's nginx log** (round 61).
- **Privacy:** IP retention in Postgres history, scrubbing emails on staging refresh, the analytics review.
- **Moderator roles** for approve and decline (doc 06).
- **Backup admin and a full runbook:** a second person with access.
- **Shadow mode and extended load tests,** if useful then.

## 14. Considered and dropped
Kept here with the reason, so they aren't re-proposed without new information.

| Idea | Why dropped |
|---|---|
| Fuller points file carrying every card field | Measured about 2 s slower to first map (4.4.1). |
| Loading every card in one background file (bg-all) | Never finished before the click; slower than no background loading (4.4.1). |
| Per-booth fan-out or spatial tiles as the card layout | Hilbert chunks with background loading of the view won (4.4.1). |
| Voronoi or size-constrained k-means chunking | Points already carry their chunk key; clusters reshuffle and need a solver in every publish (round 131). |
| Download queue, priorities or margin prefetch for NSW | Not needed for a handful of small files; post-NSW only if measured (round 133). |
| Content-hashed card files for NSW | Deferred to post-NSW with stable chunking (doc 18 triage). |
| "Last 5 versions" retention | 24 hours except the current version is enough; rollback means republishing (round 134). |
| A midnight job and a submissions-open flag in `elections.json` | The site computes the open rule itself (round 129). |
| A format version in the published files | The site and its data deploy together (round 124). |
| A memcached sink | Production keeps today's job until the switchover (round 136). |
| Cloudflare routing straight to S3, a signing Worker, or R2 | Free plan limits, cost or redone work; CloudFront stays (round 143). |
| Fixed edge TTLs in Cloudflare cache rules | TTLs would live in two places and could serve stale unversioned files (round 143). |
| CloudFront Origin Shield | Cloudflare is the real cache (round 143). |
| CloudFront or a Worker in the write path | The site posts straight to `backend.` (rounds 147-148). |
| A separate Cloudflare zone (domain) for staging | Not wanted; hostname-scoped rules instead (round 151). |
| 410s for the old write URLs | They just 404 (round 149). |
| Per-booth map images and edge-rendered share cards | Share cards are per election; electorate images later. |
| Live map updates (an open map polls `elections.json`) | New data on reload is enough. |
| Automatic form retry and saved draft | Showing an error, as today, is enough. |
| Immediate Discord ping from the submit function | Admins can't act until Django has ingested the stall. |
| Stall status on the edit form | Would need Django to push status to the store. |
| Public status page | Admin-only status plus Discord alarms are enough. |
| Booth id redirects when the Booth/Venue model lands | Old booth links may break at that migration. |
| Discord pending counter in the store (doc 09) | The count comes from Postgres after ingest. |
| Version check and conflict handling on edits | Admins never edit stall content; edits can't change location. |
| Rollback to Django's public stall endpoints after part C | Fix forward. |
| Backfilling pre-switchover stalls into the store | Pre-switchover edit links may break with part C. |
| Writing production storage before the switchover | Storage writes stay local and on staging until then. |
| Shadow mode in production | Shadow mode runs in staging, post-NSW. |
| Range requests over one NDJSON bundle | Offsets shift on every edit; versioned objects are simpler. |
| NAT gateway for a fixed egress IP | About US$47 a month; IPv6 or the VM pull avoid it. |
| Real production data for agents, even scrubbed | Synthetic only (round 139). |
| Cloudflare Zaraz usage events, and dropping Google Analytics (rounds 73-75) | Analytics stay as they are for NSW (round 122). |
| A backup geocoder | Doc 17's fallback covers the base map only; address search stays on Mapbox (round 102). |
| A separate paging channel for polling day | The current Discord channel is also the phone push (round 155). |
| A weekly progress note | Ready PRs and blockers are announced as they happen (round 113). |
| Playwright smoke tests after each staging deploy, for NSW | Part B is tested by hand for NSW; automation after (rounds 40, 112). |
| Notifying external API users by email or a site note | The 410 body is the only notice; none were contactable (rounds 25, 47, 59). |

## 15. Decision log

The rounds of questions and answers behind this plan, with every reversal, are in [`15-decision-log.md`](15-decision-log.md). "Round N" references in this file point there. This file is the current plan; where the two differ, this file wins.

## 16. Decision coverage

A last pass (2026-12-05) read every round of [`15-decision-log.md`](15-decision-log.md) and checked each live decision is in the plan: this doc, [doc 18](18-part-a-issues-draft.md) (part A issues), [doc 19](19-aws-account-setup.md) (AWS and Cloudflare setup), [doc 20](20-nsw-implementation-plan.md) (plan, part B and D issues) or [the inputs file](15-inputs-to-collect.md). Superseded decisions are covered by the round that replaced them. The map below lists every round under at least one topic, so the log is history only.

| Topic | Rounds | Where it's covered |
|---|---|---|
| Scope, goals, budget and deadlines | 1-5, 38, 42, 44, 68, 94-95 | §1, §2, §9.3, §13 (federal deadline) |
| Platform choice | 2, 4, 32, 46, 56, 143 | §7.1; [experiments/platform-review.md](experiments/platform-review.md) |
| AWS account, Terraform layout, OIDC and tokens | 47, 53, 59, 76-77, 84, 125, 146, 150-152, 158 | §7.4; doc 19; doc 20 D1-D4, D6 |
| Published layout, file shapes and pruning | 9-10, 17, 23-24, 52, 54-55, 60, 83, 124, 127-131, 134, 158 | §4.1; A14, A15, A9 |
| Layout measurement | 26-28, 47, 49, 60, 62, 68-70, 83, 98 | §4.4, §4.4.1 |
| Card loading and client behaviour | 52, 62, 69-70, 131-133, 137 | §4.2; B3, B4 |
| Compression and the browser floor | 11, 125-126 | §4.1; A20; inputs §8 |
| Cache headers and stale serving | 9, 24, 137, 143-144 | §4.1, §7.1, §10; D9 |
| `/api/0.1` compatibility, log analysis and 410s | 3, 13, 25, 51, 58-59, 134, 149, 153, 157 | §4.3; A16, A27; D5 |
| Map images, share cards and base maps | 1, 5-6, 65, 67, 73-75, 90, 100, 157 | §4.5, §4.6; A24, B10; doc 17 |
| Publishing: RQ, after-commit, data version, queues, republish | 5-6, 9-10, 17, 31, 48, 50, 83, 128, 134-136 | §5.1, §5.2; A11-A17 |
| Election lifecycle and the one "open" rule | 12, 18, 26, 35, 129-130 | §5.3; A26, B2 |
| Loading NSW and unofficial stalls | 14, 120-121 | §5.2; A11 |
| NSW writes through `backend.` | 43, 147-148, 154, 157 | §6.0; A22, A23, B8 |
| Part C design (stretch) | 7-9, 17-23, 26, 32, 35-36, 39-40, 78-81, 139, 155 | §6.0a-§6.6 |
| Ids, ULIDs and permalinks | 8, 16, 19-20, 65-66, 116, 154 | §4.2, §6.4; A8 (deferred), A22, B5, B7 |
| Django security fixes and known advisories | 26, 32-33, 54-55, 63, 83, 106-109 | §9.1, §11; A3-A7, A9, A19; doc 20 question 2 |
| Email, Mailgun and the staging allowlist | 2, 20, 29-30, 32, 41, 63-65 | §6.0, §6.5; A6, A7, A10 |
| Hostnames and DNS | 13-14, 53, 64, 67, 148, 157-158 | §7.3; A23; D6 |
| Access logs and privacy | 10, 25, 36, 57, 61, 82, 145-146, 156 | §7.5, §8; B13; D6; inputs §5, §9 |
| Rate limiting and spam | 4, 59, 81, 158 | §6.0, §7.4; D6; doc 20 questions 1, 7 |
| Operations, alerts and polling day | 5, 11, 21-22, 30, 35, 37-39, 48, 65, 71, 73, 80, 102, 109-110, 112, 117, 122-123, 155 | §8; D13, D14 |
| Ops dashboard | 87-89, 92, 96-97, 101, 123 | §8, §10, §13; inputs §14; doc 20 question 8 |
| Analytics and Sentry | 30, 73-75, 109-110, 122, 137 | §4.2, §8; B4, B11 |
| Runbooks, management commands and `ARCHITECTURE.md` | 35, 72, 85, 87, 119-120 | §8; A0, A14, D12, D14 |
| Testing, load tests and synthetic data | 17, 21, 27, 29, 40, 74-75, 81, 104, 111-112, 117, 124, 138-143 | §8a; A1, A21; D9-D11 |
| Staging | 29, 45, 53, 61, 111, 138-139, 141, 151, 158 | §7.3, §8; D4, D6; doc 19 §9 |
| Repository automation, Dependabot and CI | 34, 78-79, 106-108, 113-114, 119, 152 | §7.4; A0, A1 |
| Django and Python versions | 33-34, 80, 105, 107, 116, 155 | §6.0a, §9.1, §11; A2 (deferred) |
| Postgres hosting, sizing and TLS | 1-2, 32-33, 84-86, 91-95, 102-104 | §7.1, §8, §10, §13; A18; D11; inputs §7, §13 |
| Delivery: parts, triage, schedule and ways of working | 15-16, 26, 34, 41, 68, 102, 104-105, 112-113, 115-119, 142, 157 | §9; doc 18 triage; doc 20 §2-§4, §7 |
| Switchover and releases | 7, 22, 31, 37, 62, 71, 75, 113, 150, 153, 157-158 | §7.4, §9.4; doc 20 §5; D8, D12 |
| Post-NSW list | 15, 46, 50, 72, 86, 94-95, 99-100, 110, 122, 133 | §13 |
| Considered and dropped | 5, 9, 13, 16, 25, 40, 59, 73-75, 102, 113, 122, 131-134, 136, 143, 147, 149, 151, 155, 158 | §14 |

**Fixed in this pass:**
- **Contradiction:** §9.1 still said part A ships to production as each piece is ready (round 48); round 157 holds every release until the switchover. Corrected.
- **Missing, now added:** Postgres TLS and `sslmode=require` (round 84: A18, inputs §13); `ARCHITECTURE.md`'s creation (round 72: A0); the election and polling-day runbooks (rounds 71, 109, 120: new issue D14); the polling-day change freeze, 20-29 March (round 37: §8, §9.2, doc 20 M12a); no extra RQ worker monitoring and trusting the database's existing backups (round 80: §8); management-command conventions (round 85: §8, doc 18 rules); no NSW-specific loader features (round 121: §5.2); no weekly progress note (round 113: doc 20 §7); post-NSW items from rounds 85-87 (§13); dropped ideas from rounds 25, 40, 102, 113 and 155 (§14).
- **Inputs:** every maintainer input is now listed once in the inputs file (§1-§14) and pointed to from doc 20 §4.1.
- **New questions:** the rate-limit rule out of season, and a status endpoint for the ops dashboard (doc 20 §10, questions 7-8).
