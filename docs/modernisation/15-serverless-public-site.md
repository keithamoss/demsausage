# 15. Serverless public site: decisions

Status: decisions captured from a question-and-answer session with the maintainer on 2026-11-30 and 2026-12-01. This file records **what was decided**. The designs behind the decisions are in [08](08-static-public-site.md) (read path), [09](09-serverless-public-write-path.md) (write path), [13](13-background-jobs-and-publishing.md) (publisher) and [14](14-map-image-rendering.md) (map images). Where this file and those disagree, this file wins.

Nothing is built.

## 1. Scope

| # | Question | Decision |
|---|---|---|
| A1 | What survives Django and Postgres being down? | **Everything public**: the SPA's HTML and JS, all reads, and stall submit, edit, token read and opt-out. **Admin is down** during an outage. |
| A2 | Map frozen while Django is down? | **Acceptable.** Submissions queue durably. Publishing stays in Django, and the map catches up when it returns. |
| A3 | Deadline | **The next state election.** (Which one is to be confirmed.) |
| A4 | Budget | **≤ US$5/month idle, ≤ US$30/month during an election.** Running on a local Raspberry Pi between elections is an option, but means maintaining two pathways; decide once the real cost is known (follow-up 1). |
| — | Database access | **Postgres must only accept allowlisted IPs.** Nothing serverless may need an open database. |

## 2. Platform

| # | Question | Decision |
|---|---|---|
| B5 | Provider | **Open: compare AWS and Cloudflare costs first** against the A4 budget (follow-up 1). |
| B6 | Domain layout | **Open.** Must account for external API customers whose routes need to keep working when Django is down (see C13). |
| B7 | Data residency | **Australia preferred, flexible** where a service isn't offered there. |
| B8 | Infrastructure as code | **Terraform with CI deploys via GitHub OIDC preferred.** A provider-native tool (CDK, Wrangler) is acceptable. Mapa already uses CDK with an OIDC `TrustStack` (section 7). |

## 3. Read path

| # | Question | Decision |
|---|---|---|
| C9 | Fan-out (many small GETs) vs tiles | **Compare spatial tiles against a fatter points file.** A fatter points file needs much more than address and wheelchair access: stall names, descriptions and the other card fields. Measure both on Federal 2025 data. Plain per-booth fan-out is not the default. |
| C10 | Freshness (approval to public) | **Ideally 5-15 s; 30-60 s acceptable** if it is much simpler or cheaper. |
| C10 | Principle | **No user ever gets a cache miss.** Federal GeoJSON takes several seconds to build, so the previous version is served until the next is fully written (versioned objects, manifest flipped last). |
| C11 | Nearby search | **Client-side**, from the points file. |
| C12 | `/by_ids/` cap | **20**, matching the map click limit (`OpenLayersMap.tsx:360` takes `features.slice(0, 20)` of the pins within a 5 px hit tolerance; `/by_ids/` is what that click navigates to). |
| C12b | Stall permalink lookup | **Approved stalls only.** Unapproved stall ids are not published. |
| C13 | External API routes needed during an outage | **Unknown: check production nginx logs** (`project_cache/aws/analyse_api_usage.py`). |
| C13b | External API compatibility | **Keep `/api/0.1` URLs and shapes as they are, ideally.** Breaking them with notice to customers is acceptable if necessary. |
| C14 | Booth ids | **Today's numeric ids.** Add redirects or an old-to-new mapping when the Booth/Venue model (file 02) lands. |
| C15 | Versions | **Keep the last 5 versions** of an active election for rollback by flipping the manifest. Past elections are published once and frozen. |

## 4. Share cards and map images

| # | Question | Decision |
|---|---|---|
| D16 | Share-card granularity | **Per election and per booth.** Crawlers don't run JS, so this needs per-route HTML: an edge function that rewrites the SPA's meta tags, or pre-rendered HTML per booth. |
| D17 | Where map images live | **In storage at stable URLs** (for example `/data/{election}/og.png`), written by the publisher. The old `/api/0.1/map_image` routes are rewritten to them. |
| D17b | Zoomed-in images | **Per electorate and per booth**, as well as national. A federal election has about 6,600 booth images, re-rendered when that booth's noms change (file 14). |

## 5. Write path

| # | Question | Decision |
|---|---|---|
| E18 | Function language | **Chosen with the provider** (Workers favour TypeScript; Lambda suits Python, which reuses Django's validation and HMAC code). |
| E18b | Payload contract | **One schema (OpenAPI or JSON Schema)** for the stall submission, used by Django, the functions and the form, with contract tests in CI. |
| E19 | Queue to Postgres ingest | **Open.** The VM pulling from the queue (a loop in doc 13's `manage.py background`) works and keeps the allowlist. **Explore a serverless push first**, using Mapa's IPv6 approach (section 7). |
| E20 | Retention of stall data in the serverless store | **After ingest, strip PII (email, IP), keep the stall fields the edit form needs**, so editing works during an outage. See the sync design in section 6. |
| E21 | Email provider | **Single provider for Django and the functions**, only if it gives the same sent, delivered, failed and opened logging as Mailgun today. |
| E22 | Link expiry | **Edit links expire when the election is over. Opt-out links never expire.** |

## 6. Keeping Postgres and the serverless store in sync

Raised by E20. Proposed design, to be confirmed:

- **Ownership.** The serverless store owns a stall until it is ingested. After that, **Postgres is authoritative**, and the serverless copy is a cache of the non-PII fields the edit form needs.
- **Admin changes flow out.** Every admin change to a stall (approve, decline, edit, match, delete) bumps a `version` on the stall and calls a "stall changed" step. That step pushes the new state to the serverless store **outbound from Django**, the same way the publisher pushes data, so nothing needs inbound database access. This generalises file 09's "stall resolved" step, which also maintains the Discord pending counter.
- **Public edits flow in.** A public edit writes the new fields, plus the `version` it was based on, to the serverless store and the queue. On ingest:
  - versions match: apply it, bump the version, and the stall returns to Pending;
  - versions differ (an admin changed it meanwhile): apply nothing automatically, and flag it in the admin review queue as a conflict.
- **Reconcile.** A scheduled job compares the two (status, version, pending count) once the queue is empty, alerts on a difference, and repairs the serverless store from Postgres.
- **Expiry.** Items get a TTL at election end plus a margin. That matches E22 (edits stop when the election is over). Opt-out needs only the signed link and the stall id, not the stored item.

## 7. Mapa's approach to Lambdas reaching an allowlisted database

From `keithamoss/mapa` (`README.md`, `cdk/lib/mapa-infra-stack.ts`, `cdk/lib/mapa-app-stack.ts`):

- Django runs **inside Lambda** (Docker image from ECR, 2 GB, function URL behind CloudFront). A second Lambda runs cron.
- The Lambdas sit in a **dual-stack VPC with public subnets and no NAT gateway** (`natGateways: 0`). The VPC gets an Amazon-provided IPv6 `/56`; each subnet gets a `/64`, with a `::/0` route to the internet gateway.
- The Lambdas set `ipv6AllowedForDualStack: true`, and connect to Postgres (on EC2) **over IPv6**. The database's security group allows TCP 5432 from each subnet's IPv6 `/64` only. **That is the allowlist: the VPC's own IPv6 range, at no cost.** An Elastic IPv4 was rejected at about US$3.60/month; a NAT gateway at about US$40/month.
- Deployed with **AWS CDK** (TypeScript), with a `TrustStack` that sets up GitHub Actions OIDC. Secrets are in Secrets Manager.
- The README notes outbound internet "still works" with no NAT and no egress-only gateway, without an established reason.

What this means here:
- A serverless ingest Lambda could connect to Postgres the same way, **if the Democracy Sausage database host has IPv6** and its firewall can allow a `/64`.
- **Unverified and worth testing:** with no NAT, a Lambda in that VPC probably reaches the internet over IPv6 only. Every outbound call the functions make (SES or Mailgun, Discord, Turnstile `siteverify`, SQS, DynamoDB, Secrets Manager) would need an IPv6 or dual-stack endpoint, or a VPC endpoint. Gateway endpoints for S3 and DynamoDB are free; interface endpoints (SQS, Secrets Manager) cost about US$7-8/month each per AZ (unverified), which would break the idle budget. Mapa's "it still works" may be because its outbound targets happen to be IPv6-capable.
- A split avoids that: the public-facing functions run **outside** a VPC (full internet, no database), and only a small ingest function runs **inside** the IPv6 VPC (database only). An SQS event source mapping invokes the in-VPC function without the function itself calling SQS.
- Mapa runs all of Django in Lambda. That isn't the goal here (admin stays on the VM), but it is a proven route if the VM is ever retired.

## 8. Operations

| # | Question | Decision |
|---|---|---|
| F23 | Monitoring | **Sentry for the functions, alarms to Discord, and a status page** (last publish time, publish lag, queue depth). |
| F24 | Local development | **Leaning to both**: a local shortcut (frontend reads published files from disk, posts straight to Django) by default, plus an emulation profile. Needs evidence on how faithful the emulators are, and their cost (follow-up 4). A cloud staging stack exercising the real code paths is an acceptable substitute for emulation. |
| F25 | Staging | **Yes, a second stack in the same account.** |
| F26 | Cutover | **All at once.** |

## 9. Decisions, round 2 (after the cost comparison)

| Question | Decision |
|---|---|
| Traffic assumptions (1.5M page views, 30M CDN requests in an election month) | **Probably too high.** Re-estimate from real figures (see 9.1). |
| Provider | **Not yet: verify prices first.** Check every (unverified) figure against the vendor pages or the AWS Pricing Calculator before choosing. |
| Reaching Postgres from serverless | **All three remain options:** the database host **has IPv6** (Mapa's approach works); running **`cloudflared`** on the VM is acceptable; the **VM pulling** from the queue stays a live option. |
| Email | **SES with one basic log pipeline, or stay on Mailgun.** Re-evaluate Cloudflare Email Service once it is out of beta. |

### 9.1 What counts as a CDN request
Each HTTP request the browser sends to our CDN is one billable request. Mapbox tiles and Google Fonts go to their own servers and don't count. Per visit, under this design:

| Moment | Requests to our CDN | Notes |
|---|---|---|
| First visit | about 7-9 | `index.html`, the `index` and `vendor` JS bundles and CSS (`vite.config.ts` splits only `vendor`), favicons, `manifest.json` (PWA), `elections.json` (which is also the data manifest, see 10.10), the points file. Icons are inlined by svgr, so they cost nothing. |
| Repeat visit | about 4 | Hashed bundles come from the browser cache; HTML, the two manifests and the points file (if changed) are fetched. |
| Click a single pin, or open a permalink | 1 | One booth object (or one tile). |
| Click a cluster, or nearby search | up to 20 (per-booth) or 1-3 (tiles), or 0 (fatter points file) | Where the per-booth design multiplies requests. |
| In-app navigation | 0-1 | The SPA doesn't reload the page. |

So the real driver is **visits (sessions) × (about 8 + interactions × objects per interaction)**, not page views. With tiles or a fatter points file, an election month is roughly sessions × 10-12. The agent's 30M assumed about 20 per page view.

### 9.2 Decisions, round 3
- **Deadline: the NSW state election, March 2027** (A3).
- **Traffic figures** come from Cloudflare analytics (supplied by the maintainer). Per-flow detail (for example `?ids=` calls and how many ids each carries) comes from the raw nginx logs.
- **External API usage** is measured with a standalone script the maintainer runs on the production logs: [`log_analysis/serverless_api_usage.py`](../../log_analysis/serverless_api_usage.py). It splits traffic by election period (default 42 days before to 3 days after election day) and between elections, classifies callers as first-party, other-site, bot/script or no-referer, and prints only counts and domains.
- **Price verification**: the research sandbox's network allowlist is to be widened to the vendor pricing and docs hosts so the figures can be checked directly.

### 9.3 Decisions, round 4 (after price verification)
- **Provider: wait for the Cloudflare traffic data.** Under the realistic model both fit: AWS pay-as-you-go is about US$5.50 while an election month stays under CloudFront's 10M free requests; Cloudflare is about US$7.45 regardless of traffic. The traffic numbers decide whether an election month stays under 10M requests.
- **Abuse protection: a firewall in election months**, switched on by an infrastructure toggle, on top of Turnstile and the in-function per-IP limit. On Cloudflare that's a rate-limiting rule; on AWS, WAF (about US$10-14/month extra).
- **Email: decided with the provider.** SES with a basic event log if AWS; on Cloudflare, a Worker calls SES or Mailgun (Cloudflare Email Service has no open tracking).
- **Infrastructure tool: CDK if AWS**, reusing Mapa's CDK and OIDC `TrustStack` patterns; Wrangler or Terraform if Cloudflare.

### 9.4 Decisions, round 5
- **Admins never edit stall content**; they only approve, decline or match. So section 6's conflict handling is not needed. **Today's rule stands:** any public edit puts the stall back to Pending for re-review, even if an admin approved or declined the earlier version while the edit was queued. The version check in section 6 is dropped. Admin status changes still flow out to the serverless store.
- **Share cards: per election only** (replaces D16). Every link shows its election's card. No edge function and no per-booth HTML. Booth links still work; only their preview is generic. The maintainer's concern was that a rich card gives people the answer without clicking through.
- **Map images: national and per electorate** (replaces D17b). Per-booth images are dropped. Electorate images are for the embed builder and social sharing. The public site has no electorate pages today, so an electorate share card would need an electorate route (to be confirmed).
- **Past elections: all, published once** and frozen, so old permalinks, Sausagelytics and embeds keep working without Django.
- **Electorate images: later**, after NSW 2027. National image only for NSW.
- **No documented open-data feed.** Keep `/api/0.1` compatible for existing users and don't advertise anything new.
- **Load test: on staging, about a month before the election**, with a dry-run switchover.
- **Status page: admins only**, in the admin site, alongside the Discord alarms.
- **Election-day operations: the maintainer alone, with a one-page runbook** (roll back CDN rules, drain or replay the queue, re-run a publish, pause submissions).
- **Sequencing:** explore keeping RQ for now and having its regeneration job also write to storage (section 10).

## 10. Option: keep RQ and publish to storage from the existing job

Question: before doc 13 (Postgres publisher) is built, can the existing RQ job feed the static site, and does that weaken the goal of surviving the app and database servers being down?

### 10.1 Outage survival is unaffected
Whether the public site survives depends only on **where reads are served** (CDN plus object storage) and **where writes land** (functions plus queue). The publisher only decides **how fresh** the published data is while Django is up. When Django, Postgres, Redis or the worker are down, every option (RQ, doc 13's publisher, anything else) behaves the same: the last published version keeps being served, submissions queue, and nothing new is published. So option 3 gives the **same resilience** as building doc 13 first.

### 10.2 What exists today (`django/demsausage/rq/jobs.py`, `custom_classes.py`, `signals.py`)
- `task_regenerate_cached_election_data(election_id)` builds the GeoJSON and flat JSON from one queryset, writes them to memcached, then takes the Selenium screenshot in the same job. Timeout 90 s.
- It is enqueued from signals on noms and polling-place changes, the loader (4 sites), `pollingplace_views.py:515`, `election_views.py:186` and `sausage/elections.py:65`.
- It is deduplicated by name with `_ensure_task_is_unique_in_scheduled_jobs`: a new job is skipped only if one is already **queued**, not if one is **running**. So an edit during a rebuild queues exactly one more. **Coalescing already works.**

### 10.3 What has to change for option 3

| Change | Why | Size |
|---|---|---|
| A provider-agnostic `publish_election(election_id)`: build points, per-booth or tile objects, lookups and stalls; write them under a new version prefix; flip `manifest.json` last; prune to 5 versions | The real work, needed whatever the trigger | Medium |
| Call it from the RQ job, alongside the memcached writes (kept until cutover so nginx keeps working) | The trigger | Small |
| Move the screenshot out of the job into its own job (`task_generate_election_map_screenshot` already exists) | It holds fresh data back by 8-28 s, which breaks the 5-15 s target (doc 13 defect 5) | Small |
| Wrap every `.delay()` in `transaction.on_commit` | Jobs run before commit and can publish pre-commit data. With durable storage the wrong data would persist until the next change, not just until a cache eviction (doc 13 defect 1) | Small, about 10 call sites |
| Publish `elections.json` on every election save, instead of deleting the cache key | Doc 13 defect 2 | Small |
| A scheduled "republish if stale" job (RQ's `--with-scheduler` already runs), comparing a per-election change marker with what was published | Without it, a lost job, a crash mid-publish or a failed storage write leaves the site stale until the next edit. This is the piece that starts to reimplement doc 13's version columns | Small to medium |
| Replace `bitnami/redis:6.2-debian-10` with the official `redis` image | The image can no longer be pulled (doc 13). Needed anyway | Small |
| Storage credentials and outbound access from the VM to S3 or R2 | Publishing writes from the VM | Small |
| Backfill: a management command to publish every past election once | Section 9.4 | Small |

### 10.4 Trade-offs

For option 3:
- **Least work before NSW.** The publish function is the bulk of the work, and it carries over unchanged. When doc 13 lands, only the trigger changes (`.delay()` becomes `mark_election_changed()`).
- RQ keeps the hard timeout kill and the existing coalescing.
- Storage is durable, so doc 13's memcached-restart defect (3) does not apply to the static site.

Against:
- Redis, the RQ worker and rq-dashboard stay through the election (three containers), and the custom RQ classes stay.
- The tests still need a live Redis (doc 13 defect 4).
- Two systems of record for "published or not": the RQ job state and the change marker for the stale sweep. Doc 13 replaces both with version columns.
- Being stale is silent unless publish lag is alarmed. The Discord alarm (F23) needs the change marker anyway.

### 10.5 Recommendation (to confirm)
Take option 3 for NSW 2027, with the on-commit, screenshot-split, elections-list and stale-sweep fixes, which are all small. Build `publish_election()` independent of the trigger so doc 13 swaps only the trigger after the election.

### 10.7 Decisions on each change (round 6)
The maintainer accepted keeping RQ for NSW 2027 in principle, and decided each change separately:

| Change | Decision |
|---|---|
| `transaction.on_commit` around `.delay()` | **Fix.** Not observed in production, but the code shows the race: `approve` (`stall_views.py:180-239`, `@transaction.atomic`) saves noms (signal queues the job), then saves the stall and sends the Mailgun email before committing, so the worker can rebuild from pre-approval data. With durable storage, a missed approval would stay published until the next edit. Add a regression test. |
| Split the screenshot from the data job | **Split, keep Selenium for NSW.** A single edit isn't delayed (GeoJSON is written before the screenshot), but under a burst with one worker each cycle is rebuild plus 8-28 s of screenshot. Screenshot job at most once a minute per election. Doc 14's Pillow render comes after NSW. |
| Republish `elections.json` on every election save | **Yes.** |
| Stale sweep | **Alarm only.** No scheduled republish; alarm on publish lag and republish by hand (runbook). |
| Redis image | **Official `redis:6.2`**, like-for-like. |
| Write to memcached and storage until the switchover | **Storage only in staging.** Production keeps memcached only until the switchover. Publishing to production storage is tested at switchover. |

### 10.8 Switchover and write-path decisions (round 7)

| Topic | Decision |
|---|---|
| Filling production storage | **A one-off migration with brief downtime is acceptable**, at least two months before NSW polling day (27 March 2027), so by about **late January 2027**. Publish every election to production storage, check it, then flip the CDN rules. |
| Order | **The staging load test and shadow mode come before any change to production.** Order: build, then staging (shadow mode, load test, dry-run switchover), then the production migration and switchover by late January, then about two months live before polling day. This replaces the earlier "a month before the election" timing for the load test. |
| Rollback | **No rollback to Django.** The public Django stall endpoints are removed at the switchover; problems are fixed forward. This replaces doc 09 phase 6's "keep Django as a fallback origin". |
| Django security fixes (mass assignment on public create and edit) | **Only in the new functions.** The Django endpoints are removed at the switchover, so no fix there. The allow-list goes into the shared schema (E18b). |
| Write-path protections for NSW | **Turnstile on submit**, plus **HTML escaping of every user-supplied field in emails** (doc 06 #2). The per-IP limit in the function and idempotency keys are **not** in the first version. The election-month firewall rule (9.3) still applies. |
| Shadow mode | **In staging**: replay real-shaped payloads against Django and the functions, and compare accept or reject and the ingested rows. |

### 10.9 Ids, notifications and editing (round 8)

| Topic | Decision |
|---|---|
| Stall ids | **ULID public id** for new stalls, used in edit and opt-out links and permalinks. `stalls.id` stays internal. Old numeric links can break. |
| Stalls submitted before the switchover | **Their edit links break, and they are not backfilled** into the serverless store. Accepted, including for NSW stalls submitted before late January 2027. |
| Discord pending count | **Counted from Postgres.** The Discord message exists to send admins to the pending queue, and they can only act on stalls that are already in Postgres. Doc 09's atomic counter, its decrement path and its reconcile are dropped. |
| Admin notification | **Sent by Django after ingest**, not by a function. Nothing is posted during an outage, when nobody could approve anyway. |
| Submitter confirmation email | **Sent immediately by the notifier function**, with the edit link, whether or not Django is up. |
| Editing during an outage | **Works for every stall submitted after the switchover.** The edit link (ULID, token, HMAC signature) goes to a token-read function that checks the signature with a secret, then loads the stall from the serverless store. The store keeps the non-PII fields after ingest, until the election ends (E20). Saving updates the store and queues the edit; Django applies it on ingest and the stall returns to Pending. |

**What "match" is, and why it needs no sync.** A stall submitted before an election's official polling places are loaded is "unofficial": it has a free-text `location_info` and no booth. After loading, an admin either **matches** it to an official booth (`MatchUnofficialStallView`, `stall_unofficial_views.py`, which sets `stall.polling_place` and leaves it Pending), or approves it as a new booth (`ApproveUnofficialStallView`). Both happen only while the stall is Pending. The public edit serializer already makes `location_info` and `polling_place` read-only (`StallsUserEditSerializer`, `serializers.py:981-998`), so **edits never change a stall's location**. Ingest keeps that rule: it applies the text fields only and never touches `polling_place`. The one visible effect is that the edit form shows the submitter's original location rather than the matched booth's name.

**Consequence for section 6:** with admins unable to edit stalls, the count coming from Postgres and edits unable to touch location, **Django pushes nothing back to the serverless store**. Section 6's "admin changes flow out", the version check and the reconcile job are all dropped. The store holds what the submitter sent; Postgres owns status and booth.

### 10.10 Freshness, client behaviour and links (round 9)

| Topic | Decision |
|---|---|
| Data manifest | **`data/elections.json` is the manifest.** The elections list carries each election's current data version and file paths, so there is no separate manifest file. Not called `manifest.json`, because `public-redesign/public/manifest.json` is already the PWA web app manifest (`index.html:42`). Earlier mentions of `manifest.json` in docs 08, 09, 13 and this file mean this file. |
| How it works | Published data files are written under a new version folder on every publish and never change, so they are cached indefinitely. `elections.json` sits at a fixed URL and is fetched first, as the elections list already is today. A publish writes the full new version of an election's files, then rewrites `elections.json` last (written to a temporary key and then put in place), so nobody sees a partial set (the no-cache-miss rule). It is rewritten when any election's data is published and when any election's details change. |
| Cache time for `elections.json` | **About 5 s** at the CDN and in browsers. No purge calls. New data appears about 5 s after the flip, plus the build time (about 6 s for a federal election). |
| Why merged | It saves one round trip before the points file on every first load, and election details and data versions can't disagree. The cost (a slightly bigger file on the short cache, and one shared file every publish touches) is small. |
| External `/api/0.1/elections/public/` | Served from a **separate copy published in today's exact shape**, so the extra version fields don't reach existing external users. |
| Live updates to an open map | **No.** New data on reload only, as today. |
| Tiles vs fatter points file (C9) | **Decided by measured load time**: first map plus first click on a throttled mobile profile, on Federal 2025 data. |
| Offline (service worker caching the app shell and last points file) | **Wanted, but after NSW.** |
| Local development (F24) | **Decided with the provider** (Cloudflare's `wrangler dev` is close to production; AWS emulation is weaker). |
| Opt-out links | **Through the queue.** Recorded in the serverless store at once, so the notifier won't email that address again, and applied in Postgres on ingest. |
| Link signing secret | **A separate HMAC key**, shared by Django and the functions through the provider's secrets store and Django's environment, instead of Django's `SECRET_KEY`. |

### 10.11 Publishing scope, stats, captcha and logs (round 10)

| Topic | Decision |
|---|---|
| Hidden and test elections | **Never published** to storage. Admins preview them in the admin site through Django. |
| Sausagelytics stats for an active election | **Republished with each data publish**, so they are always in step with the map. The stats query adds to the build time (about 6 s for a federal election), so measure it; if it pushes freshness past the 5-15 s target, run it after the points flip in the same job. |
| Turnstile | **On edits as well as new submissions.** |
| Retention of function and CDN logs (which include IP addresses) | **Forever**, as the maintainer chose. Note for later: IP addresses are personal information under the Australian Privacy Principles (APP 11 says to destroy or de-identify data that is no longer needed). Small organisations may be exempt from the Privacy Act; check whether that applies. Storage cost at this volume is negligible. |

### 10.12 Compression, errors, access and billing (round 11)

| Topic | Decision |
|---|---|
| Compression of data files | **Measure first**, as part of the tiles vs points-file measurement. Compare on-the-fly CDN compression (brotli for browsers that ask, gzip or plain for everyone else) with pre-compressed brotli-11, by size and load time. Pre-compressed objects are served as stored, whatever the client asked for, so they'd need gzip and plain fallbacks chosen by `Accept-Encoding` at the edge. Clients without brotli: IE11, very old iOS and Android WebViews, and many non-browser clients (curl without `--compressed`, Python `requests` without the `brotli` package, older HTTP libraries), which matters for external API users. |
| Form behaviour when submit or edit fails | **Show an error only**, as today. No automatic retry or saved draft. |
| Cloud account access | **The maintainer only (with MFA), plus CI through GitHub OIDC.** No long-lived keys. |
| Billing alarms | **US$5, US$20 and US$30 a month**, to Discord and email. |

### 10.13 Public data, election end, search and tip-offs (round 12)

| Topic | Decision |
|---|---|
| Fields in the public per-booth files | **Exactly what today's public API returns.** No fields dropped or added. |
| When an election finishes | **The serverless store's stall copies expire** (TTL at election end), and **the functions reject submissions and edits** for finished elections (today's 400 and 418 rules). **Publishing stays live**: data and the map image keep republishing on change, because admins apply a few corrections that arrive by email in the days afterwards. No freeze at election end. "Published once and frozen" (C15) applies to past elections being backfilled, not to an election that has just finished. |
| Mapbox address search | **Kept as is**, called directly from the browser. |
| Election-day tip-offs (run out, red cross of shame) | **Same rules**, ported as they are: polling day only, `TIPOFF_RUN_OUT` forces `noms.run_out`, and no edits. |

### 10.6 Trade-offs of a fully static public site in general
Separate from the trigger question. This is what serving everything from storage costs, whichever publisher is used:
- **Freshness has a floor:** rebuild time (about 6 s for a federal election) plus the manifest cache time or a purge.
- **Everything dynamic must be precomputed:** lookups, stall-to-booth maps, stats. Anything not precomputed needs a function.
- **Pending stalls aren't visible publicly** (approved-only permalinks, C12b).
- **External query endpoints** (`nearby`, `lookup`, `search`) need a function if they must keep working (C13).
- **Silent staleness** if publishing stops. It must be alarmed.
- **Many objects per version** (per-booth or tiles times versions times elections), so pruning and backfill need care.
- **No admin from the public side during an outage**, which has been accepted (A1).

## 11. Follow-ups

1. **Cost comparison** of AWS vs Cloudflare against the A4 budget, including idle months and the Pi option. Drives B5, B6, B8 and E18. Done and price-checked against vendor sources (AWS bulk price list for ap-southeast-2, Cloudflare and Mailgun pages): [`experiments/serverless-cost-comparison.md`](experiments/serverless-cost-comparison.md). Election month, USD: with the realistic request model (sessions × 10, 500k publish writes), AWS pay-as-you-go is about $5.50-5.75 (about $15-20 with WAF), AWS CloudFront Pro flat-rate about $20, and Cloudflare about $7.45. With the original high guess (30M requests, 2.5M writes): AWS about $43, AWS Pro about $32, Cloudflare about $16-22. Idle: $0-5 on all. Postmark and Resend prices, and the Pi electricity rate, are still unverified.
2. **Mapa review.** Done (section 7). The database host has IPv6.
3. **Production nginx logs**, to find which external API routes are used (C13).
4. **Local emulator fidelity and cost** (LocalStack, MinIO, Miniflare) vs a shortcut plus staging (F24).
5. **Email**: decided as SES with a basic log pipeline, or Mailgun (section 9). Design the SES pipeline to show sent, delivered, failed and opened per stall.
8. **Verify prices** on the vendor pages for both providers, then re-cost with real traffic (section 9.1).
6. **Tiles vs a fatter points file**, measured on Federal 2025 data (C9).
7. **Deadline confirmed as NSW, March 2027** (A3). An all-at-once cutover (F26) close to an election is a risk; keeping Django as a fallback origin per path during the switch would allow a quick rollback.
