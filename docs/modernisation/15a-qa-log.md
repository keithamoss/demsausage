# 15a. Serverless public site: question-and-answer log

Every question asked while designing [doc 15](15-serverless-public-site.md), with the options offered and the maintainer's answer, extracted verbatim from the design session's transcript (30 November to 3 December 2026). Doc 15's decision log (section 15) summarises these by round; this file is the full record. Times are UTC.

## 1. 2026-11-30 23:46

**Q (Outage scope): Scope (A1): what must keep working when Django and Postgres are down?**

- All public, admin down (Recommended): The public site's HTML, JS, every read, and stall submit/edit/token-read/opt-out all go serverless. Admin is unavailable during an outage.
- Public reads only: The map and data come from S3/CDN. Stall submission still needs Django.
- Public + minimal admin: Everything public, plus some limited admin ability (e.g. viewing the pending queue) without Django.

**Answer:** All public, admin down (Recommended)

**Q (Frozen map): Scope (A2): while Django or Postgres is down, approvals can't publish, so the map stays at its last version. Is that acceptable?**

- Yes, acceptable (Recommended): Submissions queue durably; the map catches up when Django is back. Publishing stays in Django.
- No, needs a path: Some way to publish or approve without Django is needed (more scope: approval logic outside Django).

**Answer:** Yes, acceptable (Recommended)

**Q (Deadline): Scope (A3): is there a deadline this has to meet?**

- Next state election: It must be ready before an upcoming state election (tell me which, in Other notes if needed).
- Next federal election: Aim for the next federal election; state elections can run on the current stack.
- No hard deadline: Ship in phases whenever each piece is ready.

**Answer:** Next state election

**Q (Budget): Scope (A4): what monthly spend is acceptable for the serverless stack (CDN, Lambda, DynamoDB, SES, etc.)?**

- Near $0, alarm at ~$10: Free tiers where possible, plus a hard billing alarm at a low number.
- Up to ~$20/month: Some paid items (e.g. WAF during election months) are fine.
- Up to ~$50/month: Reliability matters more than cost.

**Answer:** $5 or less when no election, up to $30 when the site is live for an election. We could also revert to running it locally for no cost (Rasperry Pi) when the election is not active. This means maintaining both pathways. Consider if we do this when we find out the cost of the architecture. Also note allowlisting connections to our database by up address is important to me.

## 2. 2026-11-30 23:51

**Q (Provider): Platform (B5): which cloud should the serverless public site run on? (Turnstile, for spam protection, is already Cloudflare.)**

- AWS (as designed): CloudFront, S3, Lambda, API Gateway, SQS, DynamoDB, SES. Matches docs 08/09 and the existing Terraform prototype.
- Cloudflare: Pages, R2, Workers, Queues, D1/KV, rate limiting. Likely cheaper and one vendor with Turnstile, but means redesigning docs 08/09. Email would still need SES or Mailgun.
- Compare costs first: Cost both options against the $5 idle / $30 election budget before choosing.

**Answer:** Compare costs first

**Q (Domain): Platform (B6): should the whole domain sit behind the CDN, with the Django VM as a second origin for /api writes and admin?**

- One domain via CDN (Recommended): No CORS and no extra connection. The CDN routes /data and the SPA to storage, and /api and admin to the VM.
- Separate data domain: e.g. data.democracysausage.org for static files; the main domain stays on the VM.
- Admin on its own host: Public domain fully on the CDN; admin and API on a separate subdomain that points straight at the VM.

**Answer:** Consider options. Also note the API is used by external customers and some routes will need to remain operational when the database and Django are down. We can explore this.

**Q (Residency): Platform (B7): must submitter PII (emails, IPs) in the queue, key-value store and email service stay in Australia?**

- Yes, Australia only: Everything stateful in ap-southeast-2 (Sydney) or the equivalent.
- Prefer AU, flexible: Australia where offered; another region is fine for a service that isn't offered there.
- No constraint: Choose regions on cost and features.

**Answer:** Prefer AU, flexible

**Q (IaC): Platform (B8): how is infrastructure defined and deployed?**

- Terraform + CI via OIDC (Recommended): Terraform in the repo; GitHub Actions deploys with short-lived OIDC credentials, so no long-lived keys.
- Terraform, applied locally: Applied by hand from your machine.
- Provider-native tool: e.g. AWS CDK/SAM or Wrangler, depending on the provider.

**Answer:** Option 1 preferred. Option 3 considered.

## 3. 2026-11-30 23:53

**Q (External API): Read path (C13): which external API routes must keep working with Django and the DB down?**

- Map / GeoJSON: /api/0.1/map/?election_id=… (fixed shape, can be a static file plus a URL rewrite)
- Elections + stats: elections/public, upcoming, elections/{id}/stats (fixed shape, static)
- Booth queries: nearby, lookup, search?ids=, stall_lookup (need logic: a small function reading storage)
- Not sure: check logs: Run analyse_api_usage.py on production nginx logs before deciding.

**Answer:** Not sure: check logs

**Q (API compat): Read path (C13b): must the existing URLs and response shapes stay byte-compatible for external customers?**

- Keep /api/0.1 as-is: Same URLs and JSON shapes, served from static files or functions behind rewrites.
- Freeze 0.1, add new: Keep 0.1 working for now; publish a documented static /v1 and move customers over.
- Can break with notice: Tell customers, move them to the new static layout, retire the old routes.

**Answer:** Ideally option 1, bud open to option 3 if it’s required

**Q (Fan-out): Read path (C9): many small requests per click, or tiles?**

- Benchmark, then decide (Recommended): Start with per-booth objects (15-20 GETs per cluster click/nearby search); move to spatial tiles if real CDN timings are poor.
- Tiles now: Geohash/grid tiles with card fields for about 50-100 booths each: 1-3 GETs per action. More publisher work, less risk.
- Fatter points file: Put address and wheelchair_access in points.geojson so lists need no extra fetch; bigger first load.

**Answer:** Let’s compare options 2 and 3. Also I think option 3 needs far more detail than that (e.g. stall descriptions, names)

**Q (Freshness): Read path (C10): how fresh must the public map be on election night (time from an approval to it showing publicly)?**

- ~5-15 s: Short manifest cache time or a CDN purge on every publish.
- ~30-60 s: Manifest cache time ~30 s; simplest, cheapest.
- A few minutes: Fine to batch publishes.

**Answer:** Ideally option 1, but open to option 2 if it’s architecturally simpler or much cheaper. A principle should be that a user never has a cache miss, since the GeoJSON objects for a big Federal election take several seconds to generate

## 4. 2026-12-01 00:17

**Q (Nearby): Read path (C11): where should 'nearby' search run?**

- Client-side (Recommended): Computed in the browser from the points file already loaded for the map. No server needed; works offline from the CDN.
- Function over storage: A small serverless function returns the nearest booths. Also serves external API customers.
- Both: The site computes it client-side; a function serves the external /nearby route.

**Answer:** Client-side (Recommended)

**Q (Lookups): Read path (C12): /by_ids/ URLs and the public stall lookup.**

- Cap /by_ids/ at ~50: Hand-built URLs with more ids are truncated or rejected.
- Approved stalls only: The public stall-id lookup only resolves approved stalls (today it resolves any).

**Answer:** Is this used to power the “click the map and see what points are here” feature? Agree re a cap, what is the current cap the UI forces? Is it the 20 closest stalls? We could use that figure too.

**Q (Booth ids): Read path (C14): booth ids in the static layout and URLs. The Booth/Venue redesign (doc 02) will change ids.**

- Stable public ids now: Introduce stable public booth ids before or with the static layout, so permalinks survive the data-model work.
- Today's ids, redirect later: Use the current numeric ids; add an old-to-new mapping when the Booth/Venue model lands.
- Data model first: Do the Booth/Venue work before the static site.

**Answer:** Today's ids, redirect later

**Q (Versions): Read path (C15): version retention and past elections.**

- Keep last N, freeze past (Recommended): Keep the last ~10 versions of an active election for rollback (flip the manifest); past elections are published once and frozen.
- Keep everything: Every version kept (storage is cheap); prune by hand.
- Latest only: Overwrite in place; no rollback beyond republishing.

**Answer:** Option 1, but keep the last five for an active election

## 5. 2026-12-01 00:20

**Q (Stall lookup): Read path (C12b): the stall permalink (/stalls/{id}) looks up which booth a stall belongs to. In the static layout, should it resolve approved stalls only? Today it resolves a stall in any status, including pending and declined.**

- Approved only (Recommended): Unapproved stall ids aren't published to public storage. Permalinks to pending stalls show 'not found' until they're approved.
- Keep current behaviour: Publish a mapping for every stall (booth id only, no stall details), so permalinks resolve whatever the status.

**Answer:** Approved only (Recommended)

**Q (Share cards): Share cards (D16): crawlers (Facebook, X, Slack) mostly don't run JS, so they all see the same og:image and title. Do you want cards for each page?**

- Per election only: Publish a static index.html per election route with that election's title and map image. Cheap and no edge code.
- Per booth too: Booth and stall links get their own title and description (and image, if wanted). Needs an edge function to rewrite the HTML, or pre-rendered HTML for each booth.
- Site-wide card is fine: Keep today's single card for every page.

**Answer:** Per booth too

**Q (Map images): Share cards (D17): where should the server-rendered map images (doc 14) live in the serverless design?**

- In storage at stable URLs (Recommended): The publisher writes e.g. /data/{election}/og.png (plus the current-election alias). The old /api/0.1/map_image routes are rewritten to it.
- Memcached first, storage later: Follow doc 13's first step: keep memcached and nginx on the VM, and move images when the read path moves.

**Answer:** In storage at stable URLs (Recommended)

**Q (Image views): Share cards (D17b): should map images be made for zoomed-in views?**

- Per electorate: Useful for electorate embeds and share cards.
- Per booth: A share card for each booth link (about 6,600 for a federal election, re-rendered when noms change).
- National only for now: One image per election; add others later.

**Answer:** Per electorate, Per booth

## 6. 2026-12-01 00:40

**Q (Language): Write path (E18): which language should the serverless functions be written in?**

- Python: Reuses Django's validation logic and the HMAC token code. One language on the backend.
- TypeScript: Shares types with the frontend, starts faster, and runs natively if the cost comparison picks Cloudflare Workers.
- Decide with provider: Pick once the cost comparison settles AWS vs Cloudflare (Workers favour TS; Lambda is fine with either).

**Answer:** Decide with provider

**Q (Schema): Write path (E18b): should one schema define the stall submit payload, so Django, the functions and the form can't drift?**

- Yes, OpenAPI/JSON Schema (Recommended): Generated from or checked against Django's OpenAPI (doc 05 rec 1). Functions validate against it; CI contract tests both sides.
- Contract tests only: Separate validation code in each place, kept in step by shared pytest fixtures (doc 09 phase 2).

**Answer:** Yes, OpenAPI/JSON Schema (Recommended)

**Q (Ingest): Write path (E19): doc 13 removes the RQ worker container. Where should the process that pulls submissions from the queue into Postgres run?**

- In manage.py background (Recommended): A third loop alongside the publisher and the import runner, on the VM. Pulls from the queue outbound, so the database stays IP-allowlisted.
- Separate container: Its own management command under its own supervisord program or container.

**Answer:** Option 1 maybe, but also open to using serverless for this somehow

**Q (PII retention): Write path (E20): the serverless store (DynamoDB or equivalent) holds stall PII for token reads and edits. How long should it keep it?**

- Expire after election (Recommended): Items get a TTL some weeks after the election ends. Postgres is the only long-term copy.
- Keep indefinitely: Mirror Postgres permanently.
- Expire once ingested: Keep only until Postgres has the row. Token reads would then need another source.

**Answer:** Expire once ingested

## 7. 2026-12-01 00:43

**Q (Edit reads): Clarify E20: if stall data expires from the serverless store once ingested, the 'edit my stall' link has nowhere to load the stall from except Django. Edits would then fail while Django is down, unless they use a blind resubmit form. Which do you want?**

- Keep until election ends: Edits work during an outage; PII stays in the serverless store for weeks, not forever.
- Expire once ingested: Smallest PII footprint. Edit links load from Django, so editing is unavailable during an outage; new submissions still work.
- Keep non-PII only: After ingest, strip email and IP but keep the stall fields the edit form needs. Edits work during an outage.

**Answer:** Ah, good point. I think option 3 then, but then don’t we have a sync problem with PostgreSQL vs the severless store?

**Q (Ingest vs IP): Clarify E19: serverless ingest into Postgres conflicts with IP allowlisting. Functions have no fixed IP unless they run in a VPC with a NAT gateway (roughly US$30+/month, over the idle budget). Which matters more?**

- VM pulls, keep allowlist (Recommended): The VM pulls from the queue outbound; Postgres accepts only allowlisted IPs. No extra cost.
- Serverless push, explore: Investigate options (static-IP egress, a tunnel, a provider with fixed egress) as part of the cost comparison.

**Answer:** Open to VM pull, but explore serverless push. My Mapa repo found a way to do this using lambdas and a database, it’s on GitHub.

**Q (Email): Write path (E21): should all email move to the new provider (e.g. SES), including emails Django sends after admin actions?**

- All on one provider (Recommended): Django and the functions use the same provider: one set of DKIM records, one bounce path.
- Split: Serverless uses the new provider; Django keeps Mailgun.
- Stay on Mailgun: The functions call Mailgun too; no SES.

**Answer:** Option 1, but only if we retain the same level of logging and insights into sent/delivered/failed/open as we get from Mailgun

**Q (Link expiry): Write path (E22): edit and opt-out links currently never expire. Should new links expire?**

- At election end (Recommended): Edits are blocked after the election anyway (418); opt-out could stay valid longer.
- Fixed period: e.g. 30 days from issue.
- Never: Keep current behaviour.

**Answer:** Edit expires once the election is over. Opt out is permanent.

## 8. 2026-12-01 00:48

**Q (Alerting): Ops (F23): where should alerts and monitoring for the serverless parts go?**

- Sentry for functions: Same Sentry project setup as Django and the frontends.
- Alarms to Discord: Dead-letter queue depth, publish lag (data_version minus published_version), function errors, billing, posted to a Discord channel.
- Alarms to email: Same alarms by email.
- Status page: A simple public or private health page (last publish time, queue depth).

**Answer:** Sentry for functions, Alarms to Discord, Status page

**Q (Local dev): Ops (F24): how should local development handle the serverless parts?**

- Local emulation: Run local equivalents (e.g. MinIO, LocalStack or Wrangler/Miniflare) in the dev compose stack, so the real code paths run.
- Dev shortcut: The frontend reads published files from a local folder and posts straight to Django; the functions are tested separately.
- Both: The shortcut by default for speed; an emulation profile for end-to-end tests.

**Answer:** Probably 3, but I’d like to know more about the cost and how 1:1 those loc equivalents are. I’m not opposed to option 2, with a staging instance in the cloud being used for exercising real code paths

**Q (Staging): Ops (F25): do you want a separate staging copy of the serverless stack?**

- Yes, same account: A second stack with a stage prefix and its own domain; cheap when idle.
- Yes, separate account: Stronger isolation; a little more setup.
- No staging: Test locally, then production behind a CDN rule with fallback.

**Answer:** Yes, same account

**Q (Cutover): Ops (F26): how should the switchover happen?**

- Reads, then writes (Recommended): Move the read path behind the CDN first (Django as a fallback origin), then the write path after shadow mode. Each step rolls back by flipping a rule.
- All at once: One switchover once everything has been tested together.
- Writes first: Submission resilience first; reads stay on nginx and memcached for now.

**Answer:** All at once

## 9. 2026-12-01 01:21

**Q (Traffic): Costs (1): the comparison assumed ~1.5M page views and ~30M CDN requests in an election month (50k views when idle). Do those numbers look right for a big election? Request count is what drives the cost.**

- About right: Use these numbers for the decision.
- Too high: Real traffic is lower (put numbers in notes if you have them, e.g. from Google Analytics).
- Too low: Federal election nights are bigger than this.

**Answer:** Probably too high. What constitutes a CDN request under the model we’re imaging?

**Q (Provider): Costs (2): given the costs, which provider should we design for?**

- Cloudflare: ~$14-20 election month, $0-5 idle. R2 + Workers + Queues + KV; Postgres reached via Hyperdrive + Tunnel. Function code in TypeScript. Turnstile already Cloudflare.
- AWS, Mapa-style: Reuse Mapa's CDK/OIDC patterns and the IPv6 database route. Needs the CloudFront flat-rate plan plus fewer requests and writes to stay under $30.
- Need verified prices: Check the unverified figures on the vendor pages (or the AWS Pricing Calculator) before choosing.

**Answer:** Need verified prices

**Q (DB access): Costs (3): which ways of reaching Postgres from serverless are possible on your database host?**

- Host has IPv6: The Mapa approach works: allowlist the Lambda subnets' IPv6 /64s.
- cloudflared on VM is OK: Running Cloudflare Tunnel (outbound-only) on the VM or database host is acceptable.
- Neither: VM pulls: Keep the VM pulling from the queue; no serverless push.
- Not sure: Need to check the host/provider.

**Answer:** Host has IPv6, cloudflared on VM is OK, VM pull can also remain a live option

**Q (Email): Costs (4): which email option should we use? The requirement is Mailgun-level sent/delivered/failed/opened logs.**

- SES + own log pipeline: ~$1-2/month at 10k emails. Events go via EventBridge/SNS to a log you build and query (or into Postgres via ingest). Most work, cheapest, keeps logs as long as you like.
- Postmark: ~$15/month at 10k, built-in activity logs with ~45-day retention (unverified). Could be paid only in election months.
- Stay on Mailgun: Basic $15 keeps logs only 1 day; Foundation $35 keeps 5 days. Least change.
- Cloudflare Email: Included on Workers Paid (3k free then $0.35/1k), but in beta and its logging is unverified.

**Answer:** SES + one basic log pipeline or Mailgun. Re-evaluate CloudFlare workers once it’s out of beta.

## 10. 2026-12-01 06:43

**Q (Traffic data): Traffic: where should real numbers for an election month come from (sessions per month, peak day, cluster clicks/nearby searches per session)?**

- I'll paste GA figures: You pull sessions and the peak day for the last federal election (and a state one) from Google Analytics and paste them here.
- From nginx logs: Count visits and API calls from production access logs (this also answers the external-API question).
- Use a lower guess: Give me a rough figure in the notes and I'll re-cost with it.

**Answer:** I’ll give you numbers from CloudFlare, for more granular (like the number of API calls to by_id we’d need to analyse the raw server logs)

**Q (Verify prices): Price checks: this sandbox can't open the AWS or Cloudflare pricing pages. How should the (unverified) prices be checked?**

- Allow the pricing hosts: I propose adding aws.amazon.com, calculator.aws, docs.aws.amazon.com, developers.cloudflare.com and www.cloudflare.com to this environment's network allowlist (you approve it), then verify the prices myself.
- You check them: I give you a short checklist of line items to confirm in the AWS Pricing Calculator and the Cloudflare docs.
- Good enough: Use the search-quoted figures with a safety margin.

**Answer:** Allow the pricing hosts

**Q (Election): Deadline: which state election is the target, and when is it?**

- SA, March 2026: South Australia, 21 March 2026 (if it's still upcoming for you).
- VIC, Nov 2026: Victoria, 28 November 2026.
- NSW, March 2027: New South Wales, 27 March 2027.
- Other: Name it in the notes.

**Answer:** NSW, March 2027

**Q (nginx logs): External API usage: can you get production nginx access logs (a recent election period) for analyse_api_usage.py?**

- Yes, I'll upload: You copy the logs (or a sample) into the repo's scratch area or the session; I run the analysis without committing them.
- Run it yourself: I tidy up the script and give you the command to run on the VM; you paste the summary back.
- Not available: Logs aren't kept; assume all /api/0.1 routes must keep working.

**Answer:** Give me a standalone script to run and report back to you with. It’ll need to segment by individual election and between elections

## 11. 2026-12-01 08:05

**Q (Provider): Provider: both now fit the budget under the realistic model. Which way are you leaning, pending your Cloudflare traffic numbers?**

- Cloudflare: ~$7.45 election month regardless of traffic, free rate limiting, Turnstile already there. R2, Workers, Queues, KV; Tunnel or Hyperdrive for Postgres. TypeScript functions. New stack to learn.
- AWS (Mapa-style): ~$5.50 election month while CloudFront requests stay under 10M; reuses Mapa's CDK, OIDC and IPv6 patterns that you already run. Python Lambdas can share Django code. WAF is $10-14 extra if wanted.
- Wait for traffic data: Decide once the Cloudflare numbers show whether an election month stays under ~10M requests.

**Answer:** Wait for traffic data

**Q (WAF): Abuse protection: is free Turnstile plus an in-function per-IP rate limit enough, or do you want a managed firewall in election months?**

- Turnstile + in-code limit: Near $0. Add a firewall only if abuse appears (doc 09's earlier recommendation).
- Firewall in election months: Cloudflare rate-limiting rule (free) or AWS WAF (~$10-14/month), switched on by a Terraform/CDK toggle.

**Answer:** Firewall in election months

**Q (Email): Email: Cloudflare Email Service has no open tracking, so the choice is SES ($1.60 per 10k on Essentials, with deliverability dashboard) or Mailgun. Which?**

- SES + basic event log: Delivery, bounce, complaint and open events into a small log you can query (or Postgres via ingest). Cheapest; some build work.
- Mailgun: No build work; Basic $15 keeps logs 1 day, Foundation $35 keeps 5 days. Could run only in election months.
- Decide with provider: SES if AWS; on Cloudflare, call SES or Mailgun from a Worker.

**Answer:** Decide with provider

**Q (IaC): Infrastructure tool: Mapa already uses AWS CDK (TypeScript) with an OIDC TrustStack. Does that change the earlier Terraform preference?**

- CDK if AWS: Reuse Mapa's CDK and TrustStack patterns if we go AWS; Wrangler/Terraform if Cloudflare.
- Terraform either way: One tool regardless of provider (Terraform supports both AWS and Cloudflare).

**Answer:** CDK if AWS

## 12. 2026-12-01 10:00

**Q (Edit conflict): Sync (doc 15 §6): a public edit arrives while an admin has changed the same stall. My proposal: the edit isn't applied automatically, it shows in the admin queue as a conflict. OK?**

- Flag as conflict (Recommended): An admin sees both versions and picks. Nothing is lost silently.
- Public edit wins: Apply the edit and reset to Pending, as today's update_and_resubmit does. Simpler, but can undo an admin's fix.
- Admin change wins: Drop the public edit and email the submitter that it wasn't applied.

**Answer:** An admin can’t edit a stall.

**Q (Booth cards): Share cards per booth: how should crawlers get per-booth HTML (title, description, image)?**

- Edge function rewrite (Recommended): A tiny edge function serves index.html with the booth's meta tags filled in from the booth's JSON. One code path, always current.
- Pre-rendered HTML: The publisher writes an HTML file per booth (~6,600 for a federal election). No edge code, but many more writes per publish.
- Only for crawlers: Rewrite only when the user agent is a known crawler; everyone else gets the plain SPA.

**Answer:** Edge function rewrite (Recommended)

**Q (Card content): Share card content: what should a booth's card show beyond the map image?**

- Booth name + premises: e.g. 'Lindisfarne Primary School' as the title.
- What's on offer: Sausage, cake, coffee, vego etc. in the description (or as icons on the image).
- Election name: e.g. 'NSW 2027' on the card.
- Stall name: The approved stall's name, when there is one.

**Answer:** Hmm maybe we shouldn’t have them per booth…it means people don’t come to our site

**Q (History): Past elections: how many should the static site carry?**

- All, published once: Backfill every past election as frozen files, so old permalinks, Sausagelytics and embeds keep working without Django.
- Recent only: e.g. the last federal election and current-cycle state elections; older ones come from Django or are dropped.
- Active elections only: Past elections stay on Django until the data-model work.

**Answer:** All, published once

## 13. 2026-12-01 10:21

**Q (Edit rule): Admins can't edit stalls, only approve, decline or match them. So the only clash is a public edit arriving after an admin approved or declined the older version. Should it follow today's rule?**

- Today's rule (Recommended): Any public edit puts the stall back to Pending for re-review, even if an admin approved or declined it meanwhile. No conflict handling or version check needed.
- Something else: Describe in the notes.

**Answer:** Today's rule (Recommended)

**Q (Booth cards): Per-booth share cards: a card is only a link preview, and clicking it still opens our site. Which of these do you want?**

- Per election only: Every link shows the election's card (name and national map). Booth links still work; the preview just isn't booth-specific. No edge function needed.
- Booth teaser: Booth name and a zoomed map, but not what's on offer, so people click through for details.
- Full booth card: Name, what's on offer and a zoomed map.

**Answer:** Per election only

## 14. 2026-12-01 10:23

**Q (Zoom images): Since share cards are per election only, are the per-electorate and per-booth map images still wanted for anything (e.g. the embed builder)?**

- Drop them: National image per election only. Saves ~6,600 renders per federal election.
- Per electorate only: Keep electorate images for embeds; drop per-booth.
- Keep both: As decided earlier.

**Answer:** Electorate only, ditto for social share embed thing

**Q (Sequencing): Order of work for the March 2027 NSW deadline: doc 13 (Postgres publisher replacing Redis/RQ) and doc 14 (Pillow map images) feed the static site. How should they be sequenced?**

- Publisher writes S3/R2 directly (Recommended): Skip doc 13's 'memcached first' step: build the publisher to write versioned objects to storage from the start. Fewer intermediate states before NSW.
- Doc 13 as written: Publisher to memcached first, then storage. Lower risk per step, more total work.
- Static site first: Keep RQ for now; hook the existing regeneration job to also write to storage. Doc 13 later.

**Answer:** Explore option 3 further and see if that’s actually viable and what the trade offs are for having a fully static site that survives the application server and database server being down

**Q (Status page): Status page (last publish, publish lag, queue depth): who should see it?**

- Admins only: Part of the admin site (down when Django is down) plus Discord alarms.
- Public, static: A small static JSON/HTML on the CDN, updated by the publisher and a scheduled function. Works during an outage.
- Both: Public summary, detailed view in admin.

**Answer:** Admins only

**Q (On-call): Election day operations: who responds if something breaks, and how much runbook do you want?**

- Just me, short runbook: One page: how to roll back the CDN rules, drain the queue, re-run a publish, and pause submissions.
- Small team, full runbook: Several people; documented procedures, alarm ownership and access for each.
- No runbook: Handle issues ad hoc.

**Answer:** Just me, short runbook

## 15. 2026-12-01 10:27

**Q (Keep RQ): Keeping RQ (doc 15 §10): outage survival is the same either way, because the publisher only affects freshness while Django is up. Do you accept the recommendation: keep RQ for NSW 2027, build a trigger-agnostic publish_election(), and add the small fixes (on-commit, separate screenshot job, elections.json, stale sweep, Redis image)?**

- Yes, RQ for NSW: Doc 13 publisher swaps only the trigger after the election.
- Yes, minus stale sweep: Skip the scheduled republish; rely on the next edit plus a publish-lag alarm.
- No, doc 13 first: Build the Postgres publisher before NSW.

**Answer:** Probably yes, but I want to make a call on each of the other bits of change and functionality we’re considering

**Q (Electorate): Electorate images and share cards: the public site has no electorate pages today. What should an electorate image attach to?**

- Embed builder only: Electorate images used as the static fallback for electorate embeds; no new public route.
- New electorate route: Add /{election}/electorate/{name}/ with its own share card (needs per-route HTML for crawlers, ~150 federal electorates).
- Later: National image only for NSW 2027; electorates after.

**Answer:** Later

**Q (Open data): Data published for third parties: should the static files be documented as a supported open-data feed (and carry a licence/attribution)?**

- Yes, documented feed: Publish a short page describing the URLs, shapes and licence; external users move to it over time.
- Undocumented: Keep /api/0.1 compatible for existing users; don't advertise anything new.
- Decide after logs: Wait for the log analysis to see who uses the API.

**Answer:** Undocumented

**Q (Load test): Load test before NSW (doc 09 phase 7: ~200 submissions/min with Postgres stopped, then check the backlog drains once). When should it run, and against what?**

- Staging, a month before: Run against the staging stack about a month before the election, with a dry-run cutover.
- Staging + prod rehearsal: Staging test, then a short production rehearsal off-peak before switching.
- Skip: Rely on unit and contract tests.

**Answer:** Staging, a month before

## 16. 2026-12-01 10:33

**Q (On-commit): Fix 1 (on-commit): today, regeneration jobs are queued inside the database transaction. A job can therefore publish data from before the commit, and once it's in storage it stays wrong until the next change. Should every .delay() be wrapped in transaction.on_commit (about 10 call sites)?**

- Yes, for NSW: Small change, prevents stale published data.
- Later: Accept the risk for NSW.

**Answer:** I’d need to understand this more

**Q (Screenshot): Fix 2 (screenshot split): today the Selenium map screenshot runs inside the same job as the data rebuild, so fresh data waits 8-28 s, which breaks the 5-15 s target. Should it move to its own job?**

- Split, keep Selenium: Separate job with its own timeout; Selenium stays for NSW.
- Split + Pillow (doc 14): Also replace Selenium with the cached-basemap and Pillow render before NSW.
- Leave as is: Accept ~15-35 s freshness.

**Answer:** But doesn’t the GeoJSON get written first, so the data used by the public map isn’t going to be and less stale than it would if Seelenium was separated

**Q (Elections list): Fix 3 (elections.json): today saving an election deletes the elections-list cache key, and it's rebuilt only on the next request. With static files, should the elections list be republished on every election save?**

- Yes: Required for the static site; there is no Django to fall back to.
- Manual publish: An admin button or command republishes it.

**Answer:** Yes

**Q (Stale sweep): Fix 4 (stale sweep): if a job is lost, crashes or a storage write fails, the site stays stale until the next edit. Should a scheduled job (e.g. every minute) republish any election whose data changed since it was last published?**

- Yes, sweep + alarm: Adds a per-election change marker and published marker; also feeds the publish-lag alarm.
- Alarm only: Alarm on lag; republish by hand.
- Neither: Rely on the next edit.

**Answer:** Alarm only

## 17. 2026-12-01 10:39

**Q (On-commit): Fix 1 explained. In `approve` (stall_views.py:180-239, wrapped in @transaction.atomic), `noms.save()` fires a signal that queues the rebuild job in Redis straight away. The view then keeps going: it saves the stall and sends the approval email through Mailgun, which takes hundreds of ms. Only after that does the transaction commit. Meanwhile the worker picks up the job within milliseconds and reads the database before the commit, so it rebuilds the map without the approval. The map then stays stale until some other change triggers another rebuild. Have you seen approved stalls missing from the map for a while?**

- Yes, seen that: That's this bug. Wrap the .delay() calls in transaction.on_commit so the job is only queued once the data is committed.
- Not noticed: On a busy night the next change hides it. Still fix it: with storage, a missed approval stays published until the next edit.
- Fix it either way: Small change, about 10 call sites.

**Answer:** Not noticed

**Q (Screenshot): Fix 2: you're right that the GeoJSON is written before the screenshot, so a single edit isn't held up. The delay shows up during bursts. With one worker, an edit made while a job is screenshotting waits for the 8-28 s screenshot to finish before its rebuild starts. On election night, publishes would then come every ~14-34 s instead of ~6 s. Other elections' rebuilds queue behind screenshots too. Split it?**

- Split, keep Selenium: Screenshot becomes its own job, at most once a minute per election. Data publishes every ~6 s under load.
- Split + Pillow: Also do doc 14's render before NSW.
- Leave as is: Accept ~14-34 s freshness during bursts.

**Answer:** Split, keep Selenium

**Q (Redis image): Fix 5 (Redis image): bitnami/redis:6.2-debian-10 can no longer be pulled, so a fresh build or new host can't start Redis. Switch to the official redis image?**

- Yes, official 7.x: Current supported version.
- Yes, official 6.2: Like-for-like.
- Already handled: Production has a cached image or another fix.

**Answer:** Yes, official 6.2

**Q (Dual write): Until the switchover, should the publish job write to both memcached (so today's nginx keeps working) and storage (to test the static site in staging and production)?**

- Yes, both: Storage writes run in production well before the switchover, so problems surface early.
- Storage only in staging: Production keeps memcached only until the switchover.

**Answer:** Storage only in staging

## 18. 2026-12-01 10:43

**Q (First publish): With storage writes only in staging, production storage starts empty. At the switchover, should a 'publish everything' command fill production storage (all past elections plus the active one) before the CDN rules flip?**

- Yes, publish then flip: Run the backfill, check the manifest and spot-check pages, then switch the CDN rules.
- Write to prod storage a week early: Turn on production storage writes about a week before the switchover, so it's warm and checked.

**Answer:** I can accept the brief downtime from a once off migration if we do it at least two months out from the election

**Q (Protections): Write path: which of doc 09's protections should be in the first version for NSW?**

- Turnstile on submit: Fails closed on an invalid token; fails open (flagged) if Cloudflare is unreachable.
- Per-IP limit in function: e.g. 20 submissions per 5 min per IP, in the key-value store.
- Idempotency key: Stops double posts from retries or double-clicks.
- Escape HTML in emails: Fixes the email HTML injection finding (doc 06 #2).

**Answer:** Turnstile on submit

**Q (Django fixes): Security fixes in Django's existing public stall endpoints (anonymous create can set status/triaged_by; edit can self-approve). These endpoints are retired at the switchover. Fix them in Django now too?**

- Fix now (Recommended): They're live until the switchover, and the fallback route keeps them reachable. Same allow-list goes into the new schema.
- Only in new functions: Accept the risk until the switchover.

**Answer:** Only in new functions. Also, what fallback route???

**Q (Shadow mode): Shadow mode before the switchover (doc 09 phase 4): submissions go to both Django and the new functions, and the results are compared. Do it?**

- Yes, in staging: Replay real-shaped payloads against both in staging; compare accept/reject and the ingested rows.
- Yes, in production: Mirror real submissions to the functions for a while (writes discarded or tagged).
- No: Contract tests are enough.

**Answer:** Yes, in staging

## 19. 2026-12-01 10:47

**Q (Rollback): 'Fallback route' means: at the switchover, the CDN rule for /api/0.1/stalls* points at the new functions instead of Django. Rolling back means flipping that rule back to Django (manual, not automatic failover). If we keep that rollback option, the old Django endpoints, including the unfixed mass-assignment bugs, would be live again whenever we roll back. Which do you want?**

- Keep rollback, fix Django: Rollback stays possible and safe. Small fix in Django's public serializers.
- Keep rollback, unfixed: Accept the risk only during a rollback window.
- No rollback to Django: Remove the public Django stall endpoints at the switchover; fix forward only.

**Answer:** No rollback to Django

**Q (Escaping): Email HTML escaping (doc 06 #2): submitters control text that goes unescaped into HTML emails sent from our domain, which can be used for phishing. It's a small fix in the new email code. Include it for NSW, even though you only ticked Turnstile?**

- Yes, include it: Escape every user-supplied field in email templates.
- No: Leave it for later.

**Answer:** Yes, include it

**Q (Timeline): Switchover date: you'd accept brief downtime for a one-off migration at least two months before NSW (27 March 2027), so by about late January 2027. With the staging load test 'a month before the election' and shadow mode in staging, does this order work: shadow mode and load test in staging, then the switchover by late January, then a month of production running before polling day?**

- Yes: Staging validation, then switchover by ~late January 2027, then ~2 months live before polling day.
- Adjust: Say how in the notes.

**Answer:** Staging load test should be before we migrate production or change it at all

## 20. 2026-12-01 10:49

**Q (Stall ids): Stall ids: a submission needs an id before Postgres sees it. Doc 09 proposed a ULID as the public id (used in edit and opt-out links and permalinks), with stalls.id kept internal. Stall permalinks today use the numeric id (/stalls/{id}). OK?**

- ULID public id: New links use the ULID; old numeric permalinks for approved stalls are mapped to it in the published lookup.
- Numeric from a counter: Allocate numeric ids from a counter in the serverless store (and offset Postgres's sequence). Keeps short URLs; more coupling.

**Answer:** ULID, old links can break

**Q (Pending count): Discord 'N waiting in the queue' count: doc 09 decided on an atomic counter in the serverless store, kept in step by submit, admin approve/decline, and a reconcile. Keep it for NSW?**

- Keep counter: As decided in doc 09, with the reconcile and alarm.
- Drop the number: Discord message just says a new stall arrived. Removes the sync work.
- Count from Postgres: Django posts the count when it ingests (delayed while Django is down).

**Answer:** Count from posrgesql is fine because the Discord notification is there to alert admins to go and action the pending stalls, which they can’t do.m if they’re not in PostgreSQL yet

**Q (Notify): Admin notifications: should admins still be told about new submissions while Django is down?**

- Yes, from the function: The notifier function posts to Discord straight away, Django up or not.
- Only after ingest: Django posts when it ingests. Nothing arrives during an outage, but nobody can approve then anyway.

**Answer:** Only after ingest

**Q (Confirm email): Submitter confirmation email: should it go immediately from the function, or after Django ingests?**

- Immediately (Recommended): Works during an outage; contains the edit link.
- After ingest: Simpler, one sender, but delayed during an outage.

**Answer:** Would they be able to edit it via the edit stall form while Django is down? How?

## 21. 2026-12-01 10:53

**Q (Confirm email): Now that editing is confirmed to work during an outage, should the submitter's confirmation email (with the edit link) go immediately from the function?**

- Immediately (Recommended): The submitter can edit at once, even with Django down.
- After ingest: One sender (Django); delayed during an outage.

**Answer:** But how does the edit form get the data from the stall to populate the form while Django or the database is down?

**Q (Status sync): With the Discord count from Postgres and admins unable to edit stalls, does Django need to push stall status back to the serverless store at all? The edit form only needs the stall's own fields; the 'reset to Pending' rule runs in Django at ingest; finished-election blocking uses the published elections list. Without the status sync, the edit form wouldn't show whether a stall is currently approved.**

- Drop it (Recommended): No outbound sync from Django. The serverless store holds what the submitter sent; Postgres owns status. Removes the reconcile job too.
- Keep it: The edit form shows current status ('Approved', 'Pending review'). Needs the push from Django and a reconcile.

**Answer:** How would a user edit a stall that was approved days ago when Django or the database is down!

## 22. 2026-12-01 10:56

**Q (Old stalls): Gap 1: stalls submitted before the late-January switchover (some NSW stalls will be) aren't in the store, and their old edit links break. What should happen to them?**

- Backfill + re-send links: At migration, copy active-election stalls into the store with ULIDs and email each submitter a new edit link.
- Backfill, no email: Copy them in; submitters who need to edit contact you.
- Accept it: Pre-switchover NSW stalls can't be edited via link; few are expected that early.

**Answer:** They can all break. Once an election is over, no one can edit stalls.

**Q (Matched booth): Gap 2: an admin 'match' can attach a stall to a different booth. The store copy wouldn't know, so a later edit could carry the old booth. How should that be handled?**

- Ingest ignores booth on edits (Recommended): Edits change only the stall's text fields; Django keeps the booth an admin set. No sync needed.
- Push booth changes out: Django sends the new booth id to the store on match. A small outbound sync.

**Answer:** What is an admin match??

**Q (Confirm email): Given the store keeps every stall for editing, should the confirmation email (with the edit link) go immediately from the function?**

- Immediately (Recommended): Submitter can edit straight away, Django up or down.
- After ingest: Sent by Django; delayed during an outage.

**Answer:** Immediately (Recommended)

## 23. 2026-12-01 11:00

**Q (Freshness): Freshness mechanism: the target is 5-15 s from approval to public. How should browsers find out about a new version?**

- Short manifest cache (Recommended): manifest.json cached ~5 s at the CDN and in browsers; everything else immutable. No purge calls, works the same on AWS and Cloudflare.
- Purge on publish: Longer manifest cache plus a CDN purge after each publish. Fewer origin hits, but purges are rate-limited (Cloudflare Free: 5 tag/prefix purges per minute).

**Answer:** Explain better

**Q (Live updates): Should an open map pick up new data without a reload (e.g. on election day, someone leaves the map open)?**

- Poll the manifest: The app checks manifest.json every ~30-60 s while visible and refreshes the points in place.
- On focus only: Re-check when the tab regains focus.
- No: New data on reload only (today's behaviour).

**Answer:** No

**Q (Decide by): Tiles vs fatter points file (C9): what should decide it once measured on Federal 2025 data?**

- Points file size cap: Fatter file if gzip stays under a cap (say 500 KB); otherwise tiles.
- Measured load time: Whichever gives the faster first map plus first click on a throttled mobile profile.
- Simplest to build: Fatter points file unless it's clearly too slow.

**Answer:** Measured load time

**Q (Offline): Offline / poor signal: polling-place queues often have weak mobile signal. Should the site work offline once loaded?**

- Basic service worker: Cache the app shell and the last points file, so a reopened tab works offline with the last data.
- No: Rely on the HTTP cache only.

**Answer:** Basic service worker,  but post MVP for NSW

## 24. 2026-12-01 11:18

**Q (Freshness): With that explanation: how should the CDN treat manifest.json?**

- Short cache, ~5 s (Recommended): No purge calls; new data visible within ~5 s of publish (plus ~6 s build).
- Purge on publish: Long cache plus a purge API call after each publish.
- Both: Short cache as the safety net, plus a purge for instant updates.

**Answer:** How does manifest.json relate to the GeoJSON data and election list day????

**Q (Local dev): Local development (F24): you were open to a local shortcut plus cloud staging, but wanted to know how faithful emulators are. Pending provider choice, which default?**

- Shortcut + staging (Recommended): Locally: the publisher writes to a folder that the Vite dev server serves; submissions go to a small local stand-in for the functions. Real cloud behaviour is tested in staging.
- Full emulation: MinIO/LocalStack (AWS) or Miniflare/wrangler dev (Cloudflare) in the dev Compose stack. Closer to production, more moving parts.
- Decide with provider: Cloudflare's local tooling (wrangler dev) is close to production; AWS emulation is weaker.

**Answer:** Decide with provider

**Q (Opt-out): Opt-out links ('stop emailing me'): should opt-out go through the queue like other writes, taking effect when Django ingests it?**

- Via queue (Recommended): Recorded in the store immediately (so the function won't email them), applied in Postgres on ingest.
- Django only: Opt-out needs Django up; the link shows an error during an outage.

**Answer:** Via queue (Recommended)

**Q (Link secret): Signing secret for edit and opt-out links: today it's Django's SECRET_KEY. Use a separate key shared by Django and the functions?**

- Separate key (Recommended): A dedicated HMAC key in the provider's secrets store and Django's env. Rotating it doesn't affect sessions.
- Keep SECRET_KEY: Copy Django's key into the functions.

**Answer:** Separate key (Recommended)

## 25. 2026-12-01 12:37

**Q (Freshness): Now that the manifest's role is clear: how long should the CDN and browsers reuse a cached copy of it?**

- Short cache, ~5 s (Recommended): No purge calls. New data appears within ~5 s of the flip (plus the ~6 s build).
- Purge on publish: Longer cache plus a purge API call after each publish.
- Both: Short cache as a safety net, plus a purge for instant updates.

**Answer:** Short cache, ~5 s (Recommended)

**Q (Merge files): Should the elections list itself be the manifest (each election's entry carries its current data version and file paths), instead of a separate manifest.json?**

- Merge (Recommended): One small file fetched first. It's republished whenever any election's data or an election's details change.
- Keep separate: elections.json for election details, manifest.json for versions.

**Answer:** What are the pros and cons

## 26. 2026-12-01 12:41

**Q (Merge files): Merge the elections list and the manifest into one file?**

- Merge (Recommended): One file fetched first; a separate old-shape copy is published for /api/0.1/elections/public/.
- Keep separate: A tiny manifest.json plus elections.json.

**Answer:** Don’t.

## 27. 2026-12-01 12:45

**Q (Hidden/test): Hidden and test elections (is_hidden, is_test): should they be published to storage?**

- Never publish (Recommended): Only public elections go to storage. Admins preview hidden elections in the admin site through Django.
- Publish hidden, unlisted: Written to storage but left out of elections.json, so a direct link works (e.g. for checking before launch).
- Staging only: Publish test and hidden elections to the staging stack only.

**Answer:** Never publish (Recommended)

**Q (Stats): Sausagelytics stats for an active election: how often should they be republished?**

- With each data publish: Always in step with the map; adds the stats query to every publish.
- Every ~10-15 min: A scheduled job; cheap and good enough for aggregate charts.
- Once after the election: Stats only matter afterwards; publish once when the election is finished.

**Answer:** With each data publish

**Q (Edit captcha): Turnstile on edits too, or only on new submissions?**

- Submissions only (Recommended): Edits already need a valid signed link, which limits abuse.
- Both: Same check on edit and resubmit.

**Answer:** Both

**Q (Log retention): Function and CDN logs will contain IP addresses. How long should they be kept?**

- 30 days: Enough to investigate abuse after an election day.
- 90 days: Covers a full campaign period.
- 7 days: Minimal personal data footprint.

**Answer:** Forever

## 28. 2026-12-01 12:47

**Q (Compression): Points file compression: pre-compress it with brotli at publish (~186 KB vs ~290 KB gzip) or let the CDN compress on the fly?**

- CDN on the fly (Recommended): Simplest, and works for every client including external API users. Both CDNs do brotli or gzip automatically.
- Pre-compressed brotli: Smallest download, but clients without brotli support break unless a gzip copy is also kept.

**Answer:** Which clients don’t support brotli?

**Q (Form errors): When a submit or edit fails (function down, Turnstile unreachable, validation error), what should the form do?**

- Retry, then keep the draft: Automatic retry with backoff; on final failure keep the form contents in the browser and ask the user to try again.
- Show error only: As today.

**Answer:** Show error only

**Q (Access): Who should have access to the cloud account, and how?**

- Just me + CI: Your account with MFA; GitHub Actions deploys through OIDC; no long-lived keys.
- Me + a backup admin: A second person with MFA in case you're unavailable on election day.

**Answer:** Just me + CI

**Q (Billing): Billing alarms: at what monthly amounts should you be alerted (Discord and email)?**

- $5 and $30: Your idle and election budgets.
- $5, $20, $30: An early warning before the election budget.
- $10 and $50: Looser, fewer false alarms.

**Answer:** $5, $20, $30

## 29. 2026-12-01 12:54

**Q (Compression): Given that, compression for the points file and other data files?**

- CDN on the fly (Recommended): Browsers get brotli, everyone else gets gzip or plain. Nothing extra to build.
- Pre-compressed + fallbacks: Store br, gzip and plain copies and pick by Accept-Encoding at the edge; saves ~20-40 KB per load.
- Measure first: Compare sizes and load time in the tiles/points measurement, then decide.

**Answer:** Measure first

## 30. 2026-12-01 12:59

**Q (Booth fields): Per-booth data published publicly: today's API returns the booth, its noms, and approved stall details (name, description, opening hours, website). Anything that should NOT be in the public files?**

- Same as today's API: Publish exactly what the public API returns now.
- Drop internal ids: Leave out ids such as meta polling place, noms id and stall ids, keeping only booth id and the stall ULID.
- Drop stall website: Avoid publishing links that could be spam until reviewed (they are reviewed on approval anyway).

**Answer:** Same as today's API

**Q (After election): When an election finishes (the day after polling day), what should change?**

- Freeze its data: A final publish, then no more versions; prune to the final one.
- Remove serverless store items: TTL expiry of stall copies (decided: at election end).
- Close submit and edit: Functions reject submissions for finished elections (today's 400/418 rules).
- Final map image: Render one last national image and stop re-rendering.

**Answer:** Remove serverless store items, Close submit and edit, Technically we could have a few edits trickle in over email in the few days after, so just keep those paths for data and the map image live so admin can edit behind the scenes and things will change.

**Q (Search): Mapbox address search on the public site: keep calling Mapbox directly from the browser?**

- Keep as is: Third party, unaffected by Django being down; token is URL-restricted.
- Review token limits: Keep it, and check the token's URL restrictions and quota before NSW.

**Answer:** Keep as is

**Q (Tip-offs): Election-day tip-offs ('sausages have run out', 'red cross of shame'): today they're only allowed on polling day and count as stalls. Any change in the new design?**

- Same rules: Port as they are.
- Fast-track: Tip-offs are urgent on the day; consider separate Discord pings or a dedicated admin view.

**Answer:** Same rules

## 31. 2026-12-02 01:21

**Q (Old permalinks): Old numeric stall permalinks (/stalls/{id}) for past elections: keep them working by publishing a numeric-id lookup when the past elections are first published?**

- Keep them: Small extra lookup per past election; old shared links keep resolving to their booth.
- Let them break: Only new ULID permalinks resolve.

**Answer:** Let them break

**Q (Hostnames): Where do admin and the public site live today, and should that change?**

- Separate admin host: e.g. admin.democracysausage.org on the VM directly; the public domain moves entirely to the CDN.
- Same host today: Admin and public share a domain; the CDN routes admin paths to the VM.
- Not sure: I'll check nginx and DNS.

**Answer:** Same host today, they admin site can stay there and the public site moves

**Q (CORS): Cross-origin access: should the published data files allow requests from any website's JavaScript (CORS Access-Control-Allow-Origin: *), as external users may need?**

- Allow any origin: Read-only public data; simplest for external users.
- Match today: Copy whatever CORS policy Django sends now.
- Our domains only: External browser-based users would break.

**Answer:** Our domains only

**Q (Embeds): Embeds: other sites put the map in an iframe (?embed=1). Should anyone be allowed to embed it?**

- Anyone (as today): No frame-ancestors restriction on the site.
- Track, don't restrict: Allow all, and keep the referrer analysis in the logs.

**Answer:** Track, don't restrict

## 32. 2026-12-02 01:23

**Q (Cloudflare): The site already sits behind Cloudflare (nginx has cloudflare_real_ip.conf, and you have Cloudflare analytics). If we pick AWS, what happens to Cloudflare?**

- DNS only on Cloudflare: Cloudflare stays the DNS provider; the public domain points at CloudFront (no Cloudflare proxy), like Mapa does.
- Cloudflare in front of CloudFront: Keep the Cloudflare proxy too. Two CDNs stacked: more caching layers to reason about.
- Factor into the choice: Being on Cloudflare already counts in its favour when choosing the provider.

**Answer:** Factor into the choice

**Q (Admin host): With admin staying on the VM and the public site moving to the CDN, how should admin be reached?**

- Own subdomain: e.g. admin.democracysausage.org pointing straight at the VM, including the admin /api calls. Public domain is fully CDN.
- CDN routes admin paths: Keep one domain; the CDN sends admin paths and the admin API to the VM. Admin then depends on the CDN too.

**Answer:** Own subdomain

**Q (Django API): Django's own non-public API routes (admin API, login via Azure AD, mail webhooks): should they move with admin to its own host?**

- Move with admin: Everything Django serves lives on the admin host; the public domain only serves static files, functions and rewrites of /api/0.1 public reads.
- Stay under public /api: The CDN keeps forwarding those /api paths to the VM.

**Answer:** Move with admin

**Q (NSW): NSW loads official polling places late in the campaign. Until then, stalls are 'unofficial' and matched later. Anything special for NSW in the static design?**

- Nothing special: Unofficial stalls are pending until matched; the map shows only official booths, as today.
- Show unofficial booths: Publish approved unofficial booths (created via ApproveUnofficialStallView) like official ones, as today.
- Check with me later: Depends on the NSW timetable.

**Answer:** Show unofficial booths

## 33. 2026-12-02 22:01

**Q (Back end): Post-NSW list, publishing and back end: which go on it?**

- Postgres publisher (doc 13): LISTEN/NOTIFY and version columns replace RQ; Redis, the RQ worker and rq-dashboard go, and the tests stop needing a live Redis.
- Import model (doc 13): The loader becomes upload, process, review, approve, apply, with a diff an admin approves before applying.
- Pillow map images (doc 14): Cached Mapbox basemap plus Pillow-drawn icons; Selenium and Firefox leave the Django image. Includes applying to Mapbox's non-profit programme.
- Faster GeoJSON build: Build in SQL (json_agg/ST_AsGeoJSON) or patch only changed booths, if the ~6 s federal build is too slow.

**Answer:** Postgres publisher (doc 13), Import model (doc 13), Pillow map images (doc 14), Faster GeoJSON build

**Q (Features): Post-NSW list, public site features: which go on it?**

- Electorate images + pages: Per-electorate map images for embeds and sharing, and electorate routes with their own share cards.
- Offline support: Service worker caching the app shell and the last points file.
- Live map updates: An open map polls elections.json and refreshes the points in place (declined for NSW).
- Per-booth share cards: Edge function filling in booth meta tags (declined: it gives the answer without a click-through).

**Answer:** Electorate images + pages, Offline support, Per-booth share cards

**Q (Submissions): Post-NSW list, submissions and email: which go on it?**

- Per-IP limit in function: A cheap per-IP rate limit inside the submit function, on top of Turnstile and the firewall rule.
- Idempotency keys: Stop double posts from retries or double-clicks.
- Form retry + saved draft: Retry failed submits automatically and keep the form contents if it still fails.
- Email verified addresses only: Only email addresses the submitter has confirmed (doc 06 open question), to stop the form being used to email strangers.

**Answer:** Per-IP limit in function, Idempotency keys, Email verified addresses only

**Q (Operations): Post-NSW list, operations: which go on it?**

- Scheduled stale sweep: Republish automatically when an election's data changed but didn't publish (NSW has an alarm only).
- Backup admin + full runbook: A second person with access, and documented procedures.
- Retire the VM (Django in Lambda): Mapa's approach: run Django itself serverless, and the database elsewhere.
- Privacy review of logs: Check whether keeping IP logs forever is acceptable, and set a retention period if not.

**Answer:** Scheduled stale sweep, Backup admin + full runbook, Retire the VM (Django in Lambda), Privacy review of logs

## 34. 2026-12-02 22:04

**Q (Links & data): Post-NSW list, links and data: which go on it?**

- Booth id redirects: Old-to-new booth id mapping when the Booth/Venue data model (doc 02) lands, so permalinks and /by_ids/ URLs keep working.
- Old numeric stall permalinks: Publish a numeric-id lookup so old /stalls/{id} links resolve again.
- Documented open-data feed: A page describing the published files, their shapes and a licence, for external users.
- Brotli fallbacks: If the measurement says pre-compressed brotli is worth it but it can't be done for NSW: store br, gzip and plain copies and choose at the edge.

**Answer:** Documented open-data feed, Brotli fallbacks

**Q (Notify): Post-NSW list, notifications and tip-offs: which go on it?**

- Immediate Discord ping: Ping admins from the function at submit time, even while Django is down (dropped for NSW: they can't act until ingest).
- Fast-track tip-offs: Separate Discord pings or a dedicated admin view for polling-day tip-offs (run out, red cross).
- Cloudflare Email re-check: Re-evaluate Cloudflare Email Service once it leaves beta and if it gains open tracking.
- Stall status on edit form: Show 'Approved' or 'Pending review' on the edit form, which needs Django to push status to the store.

**Answer:** Cloudflare Email re-check

**Q (Hosting): Post-NSW list, hosting and cost: which go on it?**

- Raspberry Pi idle hosting: Run between elections on a Pi (dropped: idle cloud cost is $0-5).
- Local emulation profile: A full emulation profile in the dev stack (if the provider choice leaves it out for NSW).
- Public status page: A small public status file or page that works during an outage (NSW: admins only).
- Moderator roles: Doc 06 question: should approve and decline need a stronger role than any allowlisted user?

**Answer:** Raspberry Pi idle hosting, Local emulation profile, Moderator roles

**Q (Azure AD): Security findings outside this design (doc 06/07): the Azure AD login claim issue (likely critical, depends on the Entra setting) isn't part of the serverless work. Where should it go?**

- Before NSW: Check the Entra registration and fix the uid claim soon; it affects the admin site, which stays.
- Post-NSW list: Park it with the rest.
- Separate track: Handle the doc 06/07 security fixes as their own work item, not on either list.

**Answer:** Post-NSW list

## 35. 2026-12-02 22:07

**Q (Booth ids): You left 'Booth id redirects' unticked, but earlier (C14) you chose 'today's ids, redirect later' for when the Booth/Venue data model lands. Without redirects, booth permalinks and shared /by_ids/ links break at that migration. Which do you want?**

- Post-NSW list: Keep the redirect plan with the Booth/Venue work.
- Drop it: Old booth links can break when the data model changes.

**Answer:** Drop it

**Q (Repo layout): Where should the serverless code and infrastructure live?**

- This repo, new folder: e.g. serverless/ (functions) and infra/ (CDK or Wrangler/Terraform), alongside django/ and public-redesign/. One PR can change schema, Django ingest and functions together.
- Separate repo: Own release cycle; the schema is shared as a package.

**Answer:** This repo, new folder

**Q (Schema): The shared submission schema: where does it come from?**

- Hand-written JSON Schema: One schema file in the repo; Django, the functions and the form all validate against it; Django's OpenAPI references it.
- Generated from Django: Annotate DRF with drf-spectacular and export OpenAPI; the functions and form use the generated schema.
- Generated from TypeScript: Defined in TS (e.g. zod) and exported as JSON Schema for Django.

**Answer:** Generated from Django

**Q (Deploys): How should deploys work?**

- Staging on merge, prod manual: Merges to main deploy staging automatically; production deploys by a manual GitHub Actions run (with tests, lint and typecheck gates).
- Both automatic: Staging on merge, production on a tag or release.
- Both manual: You run each deploy.

**Answer:** Both automatically on merge, like it is now

## 36. 2026-12-02 22:11

**Q (Tests): Tests for NSW: which should be in place before the switchover?**

- Function unit tests: Validation, signature checks, election-day and finished-election rules.
- Contract tests vs Django: The same payloads give the same accept or reject result in the functions and in Django ingest.
- Playwright smoke tests: Public map loads, cluster click, permalink, submit and edit, against staging.
- Publish golden test: publish_election() on a fixture election produces the expected files.

**Answer:** Contract tests vs Django, Playwright smoke tests, Then more and other types of tests post-NSW

**Q (Ingest speed): How quickly should Django pick up queued submissions when it's up?**

- Within seconds: Long-poll or a push function; admins see new stalls almost at once.
- Within a minute: Poll every ~30-60 s; simpler and cheaper.

**Answer:** Within seconds

**Q (Dead letters): When a submission can't be ingested (bad data, a bug), it lands in a dead-letter queue. What then?**

- Alarm + manual replay: Discord alarm; you inspect and replay with a command after fixing.
- Alarm + auto retry: Retry a few times with backoff, then alarm.

**Answer:** Alarm + manual replay

**Q (Pruning): Old published versions beyond the 5 kept: when should they be deleted?**

- After a delay (Recommended): Delete versions older than the 5th only once they're over ~1 hour old, so a slow client mid-load never loses a file.
- Immediately: Delete as soon as a 6th version exists.
- Storage lifecycle rule: Let a bucket rule expire old version folders after N days.

**Answer:** Tell me more about this slow client risk

## 37. 2026-12-02 22:14

**Q (Pruning): How should we protect open tabs from deleted versions (only matters if cards need a second file, i.e. tiles)?**

- Keep by age (24 h) + last 5: Delete a version only when it's over 24 hours old and not among the last 5.
- Content-hashed files: Files named by content hash and shared between versions; a publish writes only changed tiles. Cuts writes and cost.
- Recover on 404: On a missing file, the app refetches elections.json and retries with the current version.
- Decide after measurement: If the fuller points file wins, none of this is needed.

**Answer:** Aren’t we pretty sure cards need a second file, tiles or no tiles?

## 38. 2026-12-02 22:19

**Q (Pruning): Planning on a second file for cards: how should open tabs be protected from deleted versions?**

- Keep by age (24 h) + last 5: Delete a version only once it's over 24 hours old and not among the last 5.
- Content-hashed files: Files named by content hash and shared across versions; a publish writes only changed tiles or booths. Also cuts writes and cost a lot.
- Recover on 404: On a missing file, refetch elections.json and retry with the current version.

**Answer:** Keep by age (24 h) + last 5, Content-hashed files

**Q (Measure): Should the measurement still include the fuller points file?**

- Yes, measure all: Light points + tiles, light points + per-booth, and fuller points; confirm with numbers.
- Drop fuller file: Measure tiles vs per-booth only.

**Answer:** Yes, measure all

## 39. 2026-12-02 22:23

**Q (Points file): Points file: should the site's own points file be the exact same file external users get at /api/0.1/map/, or can the site's version be optimised separately?**

- Separate files: The site gets an optimised file (e.g. shorter keys, rounded coordinates, a content-hash reference to card files); external users get today's exact shape from a copy.
- One shared file: Keep today's shape for both; simpler, fewer writes, no optimisation.

**Answer:** Separate files

**Q (Pause switch): Pausing submissions in an emergency (runbook): how should it work?**

- Flag in config file: A small config file in storage the functions read (cached ~30 s), plus a banner in the site. Flip it by hand or with a command; works with Django down.
- Provider console: Disable the routes or functions in the AWS/Cloudflare console; the form shows a generic error.
- Per-election flag: A 'submissions open' field per election in elections.json, set from Django admin (needs Django up).

**Answer:** Why would we need to pause?

**Q (Time zone): 'Polling day only' for tip-offs: in which time zone? (Matters for WA, SA and NT state elections.)**

- Election's own state: The election's jurisdiction time zone (Sydney for NSW, Perth for WA); federal uses each booth's state.
- Match today's code: Port whatever Django does now exactly, then improve later.
- Sydney time always: One rule for everything.

**Answer:** Election's own state

**Q (Turnstile UX): Turnstile widget style on the stall form?**

- Managed (Recommended): Usually invisible; shows a checkbox only when Cloudflare is unsure.
- Invisible: Never shows anything; failures surface as a form error.
- Always a checkbox: Visible every time.

**Answer:** Managed (Recommended)

## 40. 2026-12-02 22:27

**Q (Pause switch): Given those cases, do you want a pause switch for submissions and edits?**

- Config flag + banner: A small config file in storage the functions read (cached ~30 s). Flip it with a command; the form shows 'submissions paused'. Works with Django down.
- Email-only pause: Keep accepting submissions but stop sending emails (protects the sender's reputation).
- Both switches: Separate flags for 'pause submissions' and 'pause emails'.
- No switch: Use the provider console in an emergency.

**Answer:** Email-only pause

## 41. 2026-12-02 22:28

**Q (Upcoming): elections.json is fetched first on every load. Today the site also calls elections/upcoming/. Should upcoming elections be folded into elections.json?**

- Fold in: One file; the site derives 'upcoming' from election_day. A separate compat copy serves /api/0.1/elections/upcoming/.
- Keep separate: A second small file, as today.

**Answer:** I don’t think it does do that

**Q (Edit links): Edit link URL format for new stalls?**

- Keep today's path: Same public route, with the ULID in place of the numeric id plus token and signature.
- New short path: e.g. /edit/{ulid}?t=..&s=.. (shorter, easier to read in emails).

**Answer:** How does ULID replace token and signature and maintain the same or better security?

**Q (Messages): Queue messages: what should each carry?**

- Full payload + schema version: Type (submit/edit/opt-out), ULID, schema version, the validated fields, IP and timestamp. Ingest needs nothing else.
- Reference only: Type and ULID; ingest reads the details from the key-value store.

**Answer:** What are the pros and cons?

**Q (IP storage): The submitter's IP: store it where?**

- Postgres only (Recommended): In the queue message and Postgres history, as today; dropped from the key-value store at ingest.
- Not at all: Stop recording submitter IPs (CDN logs still have them).

**Answer:** Postgres only (Recommended)

## 42. 2026-12-02 22:31

**Q (Upcoming): Upcoming elections are hidden elections due within 12 weeks. Publish an upcoming file with just their public details (name, date, jurisdiction), no booth data?**

- Yes, details only: A small upcoming file plus a compat copy at /api/0.1/elections/upcoming/. Booth data for hidden elections stays unpublished.
- Drop the feature: No upcoming-elections panel on the static site.

**Answer:** Yes, details only

**Q (Edit links): Edit links: the same id + token + signature scheme, with the ULID as the id and the expiry inside the signed part. URL path?**

- Keep today's path: Today's route with the ULID in place of the numeric id.
- New short path: e.g. /edit/{ulid}?t=..&s=..

**Answer:** Show me side by side

**Q (Messages): Queue message contents?**

- Full payload (Recommended): Self-contained, safe replays, full edit history; personal data in the queue until consumed.
- Reference only: Personal data only in the store; ingest needs store access; intermediate edits lost.

**Answer:** Full payload (Recommended)

## 43. 2026-12-02 22:33

**Q (Edit links): Which edit link format?**

- A. Today's path, ULID: /edit-stall/{election}/?stall_id={ulid}&token=..&signature=..; only the values change.
- B. New short path: /edit/{ulid}?t=..&s=..; shorter, new route, the election comes from the stall.

**Answer:** B. New short path

## 44. 2026-12-02 22:36

**Q (Opt-out link): Opt-out links (never expire): use a matching short path?**

- /opt-out/{ulid}?t=..&s=..: Same scheme as edit links, signed over the ULID and token, on the public domain.
- Keep today's API path: /api/0.1/mail/opt_out/?stall_id=..&token=..&signature=.. with the ULID.

**Answer:** /opt-out/{ulid}?t=..&s=..

**Q (Emails): Email content (confirmation, approval, decline): change anything while porting?**

- Same wording: Port today's templates as they are, with escaping and the new links.
- Refresh: Use the port to rewrite them (plain-text version, clearer edit instructions).

**Answer:** Refresh

**Q (Admin emails): Approval and decline emails are sent by Django today. Keep them there?**

- Django sends them: They follow an admin action, which needs Django anyway. Same provider and templates as the functions.
- Via the notifier: Django queues an 'approved/declined' event and the notifier function sends it: one sender for all mail.

**Answer:** Django sends them

**Q (Email logs): Who should be able to see the email event logs (delivered, bounced, opened)?**

- Admins, per stall: Shown in the admin site next to each stall, like Mailgun events today.
- Just you, in the provider: Look them up in the provider's console when needed.

**Answer:** Option 2 now, option 1 post-NSW. We don’t show Mailgun in the admin site yet.

## 45. 2026-12-02 22:39

**Q (Lag alarm): Publish-lag alarm: how long can an election's published data lag behind its latest change before Discord is pinged?**

- 2 minutes: Catches a stuck worker quickly on election night; may ping during a long loader run.
- 5 minutes: Fewer false alarms; still well inside an election-night response window.
- 15 minutes: Quiet; relies on you noticing other signs first.

**Answer:** 2 minutes

**Q (Alarms): Other alarms to Discord: which do you want? (DLQ = submissions that couldn't be ingested, already decided.)**

- Queue backlog: Submissions waiting longer than ~2 min while Django should be up (ingest stuck).
- Function errors: Submit/edit error rate above a threshold (e.g. 5% over 5 min).
- Turnstile failing open: Cloudflare siteverify unreachable, so submissions are being accepted flagged.
- Email bounces/complaints: Bounce or complaint rate rising toward the provider's suspension threshold.

**Answer:** Queue backlog, Function errors, Turnstile failing open, Email bounces/complaints, Any function errors at all, maybe option 3 - depending on how much code we need

**Q (Quiet hours): Alarm noise: should alarms behave differently outside election periods?**

- Always on: Same alarms year-round.
- Election periods only: Most alarms active only while an election is active; billing and DLQ always on.

**Answer:** Always on

**Q (Load test): Staging load test: besides ~200 submissions/minute with Postgres stopped and a check that the backlog drains once, what else should it cover?**

- Read traffic burst: Simulate an election-morning spike on the map and card files to check caching and cost.
- Publish under load: Rapid approvals while reads are high, checking freshness stays within 5-15 s.
- Edit during outage: Edits and opt-outs with Django and Postgres down, then replayed.
- Dead-letter replay: Inject bad messages and practise the manual replay.

**Answer:** Read traffic burst, Publish under load, Edit during outage, Dead-letter replay

## 46. 2026-12-02 22:41

**Q (Runbook): One-page runbook: which procedures should it cover? (Republish an election, roll back via elections.json, replay dead letters and pause email are already in.)**

- Django/DB down: What still works, what to tell admins, how to confirm the queue is holding, and what to check when it's back.
- Spam run: Pause email, tighten the firewall rule, bulk-decline spam in admin.
- Bad publish: Spot a broken version, roll back elections.json, find and fix the cause.
- Secret rotation: Rotate the HMAC key or provider keys (old edit links stop working).

**Answer:** Django/DB down

**Q (Go/no-go): Switchover day checklist: what must be true before the CDN rules flip?**

- All elections published: Backfill done and spot-checked: map, cards, permalinks, stats, embeds for several elections.
- Smoke tests green: Playwright smoke tests pass against production storage via a preview hostname.
- DNS and admin host ready: Admin subdomain live, login callbacks and Azure registration updated, cookies and CSRF working.
- Email verified: Sending domain verified (DKIM, SPF, DMARC), provider out of any sandbox, a test email delivered.

**Answer:** All elections published, Smoke tests green, DNS and admin host ready, Email verified

**Q (Downtime): Downtime during the switchover: what should visitors see?**

- Maintenance page: A static 'back soon' page from the CDN for the few minutes it takes.
- Nothing special: Accept a few minutes of errors; it's two months before polling day.

**Answer:** Nothing special

**Q (Clean-up): After the switchover, when can the old pieces (memcached map endpoints, nginx public routes, Django public stall endpoints, the public-redesign build in the nginx image) be removed?**

- Same day: Remove them at the switchover (no rollback anyway).
- After a week: Leave them unused for a week, then remove.
- After NSW: Remove in the post-NSW clean-up.

**Answer:** Same day, but don’t we need some of them around to be able to serve and simulate a similar shape in local dev?

## 47. 2026-12-02 22:45

**Q (Clean-up): Clean-up at the switchover: which pieces are removed the same day?**

- Prod nginx public routes: The memcached-backed public routes and the public-redesign build in the production nginx image.
- Django stall write endpoints: Anonymous create, update_and_resubmit, token read and opt-out (the mass-assignment risk).
- Django public read views: map, elections/public, polling_places lookups. (Recommended to KEEP for admin preview, local dev fallback and contract tests; tick only to remove.)
- Memcached container: Only if nothing else uses it once nginx stops reading it.

**Answer:** Prod nginx public routes, Django stall write endpoints, Django public read views, Memcached container

## 48. 2026-12-02 22:46

**Q (Read views): Given admin uses polling_places search, lookup, nearby and stall_lookup: what happens to Django's public read views at the switchover?**

- Keep what admin uses: Keep those four (moved to the admin host with the rest of Django) and remove only the public-only ones (map/, export/, elections/public/, upcoming/, map_image/).
- Keep all of them: Remove none; they live on the admin host, harmless and useful for local dev and contract tests.
- Move admin to admin-only endpoints: Create authenticated admin copies and remove the public ones. More work before NSW.

**Answer:** Keep what admin uses

**Q (Memcached): Memcached is Django's whole cache backend. Removing the container means switching CACHES and reviewing ~20 cache calls. When?**

- Post-NSW list: Keep memcached as Django's cache for now; nginx just stops reading it. Remove it with the doc 13 work.
- At the switchover: Switch to the database or local-memory cache and review every cache call before NSW.

**Answer:** So how would the public site replace all 20 calls?

## 49. 2026-12-02 22:50

**Q (Memcached): With that breakdown, when should memcached go?**

- At the switchover: Delete the nginx-feeding calls, turn 'clear cache' into 'republish', move the stats cache to the database or local memory, remove the container.
- Post-NSW list: Leave memcached running as Django's cache for now; nginx just stops reading it.

**Answer:** At the switchover

**Q (Stats cache): The stats cache (the one real Django-side use): which backend?**

- Database cache: Django's database cache table; shared across processes, survives restarts.
- Local memory: Per-process; simplest, recomputed after a restart.
- No cache: Compute stats on demand in admin; the publisher computes them for the public anyway.

**Answer:** Local memory

## 50. 2026-12-02 22:54

**Q (Commit agent): Commit and push .claude/agents/delivery-architect.md to the working branch?**

- Commit and push: Push to claude/magical-johnson-9w2hp8 with the docs.
- Leave uncommitted: You'll review the file first.

**Answer:** Commit and push

**Q (elections.json): elections.json (also the data manifest): what should each election entry carry beyond today's public fields?**

- Data version + paths: Current version id and the URLs of its points file, card index and stats.
- Map image URL: The current national image URL (content-hashed), so the site never guesses.
- Submissions open flag: Derived from election_day, so the form can say 'closed' without calling a function.
- Published-at time: When the data was last published, so the site can show 'updated 2 min ago'.

**Answer:** Data version + paths, Map image URL, Submissions open flag, Published-at time

**Q (Card files): Card files (if per-booth wins the measurement): how should they be addressed?**

- Index in points file: Each point carries its card file's content hash; the browser fetches /cards/{hash}.json directly.
- Separate card index: A small booth-id to hash index per version; one extra fetch.
- Decide after measuring: Settle the addressing with the tiles vs per-booth decision.

**Answer:** Index in points file

**Q (Msg versions): Queue message schema versioning: how should ingest handle a message from an older function version during a deploy?**

- Accept N and N-1: Ingest supports the current and previous schema version; older goes to the dead-letter queue.
- Exact match only: Mismatched versions go to the dead-letter queue for manual replay.

**Answer:** Exact match only

## 51. 2026-12-02 22:56

**Q (Coordinates): Points file for the site: how should coordinates be stored?**

- Round to 5 decimals: ~1 m precision; noticeably smaller file, no visible difference on the map.
- Round to 6 decimals: ~10 cm precision; a little bigger.
- As stored: Full precision, as today.

**Answer:** Measure all three and show me results

**Q (Embeds): Embeds on other sites (?embed=1): should embeds fetch the same files as the main site?**

- Same files: Embeds share the cache with the main site; simplest.
- Embed-specific bundle: A smaller JS bundle for embeds (map only), which loads faster inside news sites.

**Answer:** Same files

**Q (Stats shape): Sausagelytics stats for past elections are published once. Should the published stats be the exact same shape as today's /elections/{id}/stats/ response?**

- Same shape: Works for the current charts and any external users unchanged.
- Optimised: A site-specific shape plus a compat copy, like the points file.

**Answer:** Same shape

**Q (Stale fallback): Election day traffic: should the CDN serve a stale copy of elections.json if storage is briefly unreachable?**

- Yes, serve stale: stale-if-error / stale-while-revalidate so a storage blip never breaks the site.
- No: Errors pass through.

**Answer:** Yes, serve stale

## 52. 2026-12-02 22:59

**Q (Coordinates): Given those numbers, which coordinate precision for the site's points file?**

- 6 decimals: ~10 cm; gets most of the saving (as stored to 6 dp is ~12-15%).
- 5 decimals: ~1 m; about 3% smaller again. Still far more precise than a map pin needs.
- As stored: No rounding.

**Answer:** 6 decimals

## 53. 2026-12-02 23:14

**Q (API users): External API users: the URLs stay, but they move behind a new CDN and some routes may change. Should known users be told before the switchover?**

- Notify known users: Once the log analysis identifies them, email or post a short notice a few weeks before the late-January switchover.
- No notice: URLs and shapes are kept; only notify if something actually breaks.

**Answer:** Notify known users

**Q (Privacy text): Privacy: submissions will be stored and processed by a cloud provider (possibly outside Australia for some services), with IP logs kept forever. Update the site's privacy wording?**

- Update before switchover: Say what's collected (email, IP), where it's processed, how long it's kept, and how to opt out.
- Post-NSW: Add it to the post-NSW list.
- Not needed: Leave as is.

**Answer:** Post-NSW

**Q (Admins): Admin users (the other moderators): what do they need before the switchover?**

- New admin address: Tell them the new admin subdomain and update bookmarks.
- Outage note: A short note: during an outage the public site keeps working, submissions queue, and approvals resume when admin is back.
- Re-login check: Each admin logs in on the new host before polling day to confirm Azure AD works for them.

**Answer:** New admin address

**Q (Analytics): Analytics: Google Analytics stays as is on the static site?**

- Keep GA as is: No change; Cloudflare/CDN analytics add request-level numbers.
- Review later: Put a privacy-friendlier analytics option on the post-NSW list.

**Answer:** Review later

## 54. 2026-12-02 23:15

**Q (First piece): Building order before NSW: which first piece should go first, once the architect's review is folded in?**

- on_commit + screenshot split: Small, fixes real defects in production today, no new infrastructure.
- publish_election() locally: The core of the read path; writes to a local folder, testable without any cloud account.
- Shared schema: drf-spectacular annotation of the stall endpoints and OpenAPI export; unblocks the functions.
- Measurement: Tiles vs per-booth vs fuller points file, plus compression, to settle the file layout first.

**Answer:** 4 then 1

**Q (Tracking): How should the work be tracked?**

- GitHub issues: One issue per piece in keithamoss/demsausage, linked from doc 15, with a milestone for NSW 2027.
- Doc 15 checklist: A checklist section in doc 15, updated as pieces land.
- Both: Issues for the work, with doc 15 linking to them.

**Answer:** GitHub issues

**Q (PR size): Pull requests: how big?**

- One per piece: Small PRs to main (e.g. on_commit, screenshot split, publisher, schema), each reviewable on its own.
- Feature branch: A long-lived serverless branch merged at the end.

**Answer:** One per piece

**Q (Reviews): Should the delivery-architect review each piece before it's built?**

- Yes, every piece: Run it on each issue before work starts, and fold its expectations into the issue.
- Bigger pieces only: Skip it for small fixes like on_commit.
- Ad hoc: Only when asked.

**Answer:** Yes, every piece

## 55. 2026-12-02 23:20

**Q (Tip-offs): Tip-off rules: doc 15 says all tip-offs are polling-day only and uneditable, but the code only restricts run-out and red-cross tip-offs (plain tip-offs can be sent any day and edited). Which is right?**

- Keep code (Recommended): Fix the doc to match today's behaviour; matches the earlier 'tip-off rules unchanged' decision.
- Tighten to doc: All tip-offs polling-day only and uneditable; plain tip-offs before polling day are lost.

**Answer:** Keep code (Recommended)

**Q (Email kept): The edit form shows and edits the submitter's email, and the 'edit received' email needs it. Doc 15 drops email from the serverless store once Django ingests the stall. What should happen?**

- Keep until election end (Recommended): Email (not IP) stays in the store until the election ends, so edits and confirmations work while Django is down. Personal data held a few weeks longer.
- Drop after ingest: Edit form can't show/change email for ingested stalls; edit confirmations for them only come from Django when it's up.

**Answer:** Drop being able to edit the email address

**Q (Opt-out): Opt-out is never enforced today (the flag is set but nothing reads it). What should it cover?**

- Per stall (Recommended): Django's approval email and the notifier check that stall's flag. Small change.
- Per email address: Suppress the address across all stalls and elections; needs a suppression table in Postgres and the store.

**Answer:** No change, this is for Mailchimp

**Q (Open rule): There are four different 'is this election still open' rules in code (UTC date, election day minus one day, Perth date). What should submit and edit use?**

- One rule (Recommended): Open until the end of polling day in the election's state time zone; federal uses each booth's state.
- Keep today's mix: Create allowed until about a day after, edit until the UTC date.

**Answer:** One rule (Recommended)

## 56. 2026-12-02 23:24

**Q (Kept routes): After the switchover, some lookups stay on Django for admin (search, lookup, nearby, stall_lookup, elections/{id}/stats, nearby_bbox). They're open to anyone today, and on the admin host they'd hit the VM and database directly with no CDN. What should they be?**

- Require login (Recommended): Only admin uses them after switchover; external users get published files or the read function.
- Keep anonymous: External users can still hit the VM and database directly, unprotected by the CDN.

**Answer:** Require login (Recommended)

**Q (Prod hosts): Doc 15 assumes admin and the public site share one production host today, but dev and the env templates already use a separate admin host (admin.…). Which is true in production?**

- Already separate: Admin has its own host; the domain-move work in §7.3 shrinks.
- One shared host: As doc 15 says; admin moves to its own host at switchover.

**Answer:** Already separate

**Q (RQ workers): With one RQ worker, a publish waits behind a running loader (up to 15 min) or a screenshot (8–28 s), so the 2-minute publish-lag alarm will fire during NSW reloads. What should we do?**

- Second queue (Recommended): Screenshots and the loader run on their own queue and worker, so publishing never waits behind them.
- One worker: Only throttle screenshots; accept lag alarms during reloads.

**Answer:** But we’re not using RQ in production once we do the work ahead of NSW, right?

**Q (Hide election): When a published election is set to hidden, what happens to its files?**

- Drop from list (Recommended): Remove it from elections.json; its files expire through normal pruning, so open tabs keep working.
- Delete at once: Also delete its files immediately: more code, and it breaks open tabs.

**Answer:** Drop from list (Recommended)

## 57. 2026-12-02 23:28

**Q (RQ workers): RQ stays in production through NSW 2027 (it runs publish_election()). With one worker, a publish can wait behind a 15-minute loader run or a screenshot, so the 2-minute lag alarm will fire during reloads. Should screenshots and the loader get their own queue and worker?**

- Second queue (Recommended): One supervisord entry and a queue name on two jobs; publishing never waits behind Selenium or the loader.
- One worker: Only throttle screenshots; accept lag alarms during reloads.
- Move Postgres publisher pre-NSW: Bring doc 13's publisher forward and drop RQ for publishing before NSW. More work before March 2027.

**Answer:** Second queue (Recommended)

**Q (Issues): Should I create the GitHub issues in keithamoss/demsausage now (one per piece, from doc 15 and the architect's notes)?**

- Draft first: I write the issue texts into a file for you to review, then create them once you approve.
- Create now: Create them straight away via the GitHub API.
- Later: Not yet; finish the design questions first.

**Answer:** Later

**Q (Grouping): Group the issues under what?**

- NSW 2027 milestone: One milestone with a due date (e.g. staging ready a month before), plus labels for the four parts (Django prep, read path, write path, infra/switchover).
- Labels only: No milestone; labels for the four parts.
- Parent issue: One tracking issue with a task list linking the others.

**Answer:** NSW 2027 milestone

**Q (Measure data): The first piece is measurement (tiles vs per-booth files vs fuller points file, plus compression). What data should it use?**

- Federal 2025 fixture: The 6,966-booth data used for the coordinate measurement; a large, realistic case.
- Federal + a state election: Also measure a past NSW election, closer to the March 2027 size.
- Synthetic worst case: Every booth has a stall with long descriptions, to size the upper bound.

**Answer:** Option 1. How will you get the data?

## 58. 2026-12-02 23:31

**Q (Stall data): The Federal 2025 fixture has real booths but no stalls, and stall text drives the card file size. How should the measurement get realistic stall content?**

- You run a stats query: I give you a psql query that returns only counts and text-length distributions for Federal 2025 approved stalls (no text, no emails). I generate synthetic stalls matching it.
- Public API export: Pull Federal 2025's public data from the live /api/0.1/ routes (map, and lookups per booth). Real public text, but thousands of requests to production.
- Synthetic only: Assume lengths (e.g. 35% of booths with a stall, descriptions ~200 chars). Fastest, least accurate.

**Answer:** Gimme a script or SQL to dump what you need to get real prod data matching only what we need and I’ll feed it to you

**Q (stall.source): Does stall.source (published in today's public API) ever hold personal names or other private notes?**

- No, it's safe: Keep publishing it as today.
- Sometimes: Drop it from the published files (a small compat change).
- Not sure: Add it to the stats query: a count of non-empty values and a sample check by you.

**Answer:** Not sure

**Q (nginx prod): Where do the production nginx server blocks (that include django_memcached.conf) live? They aren't in this repo.**

- On the VM only: Hand-maintained on the server; I'll write the switchover removals as runbook steps.
- Another repo: Tell me which and I'll attach it read-only.
- Baked into the image: Built by CI from somewhere I've missed; I'll look again.

**Answer:** On the VM only

**Q (Load test): For the load-time comparison (first map plus first click on a throttled phone), what should the test run against?**

- Local static server (Recommended): Playwright with network throttling against files served locally; repeatable and free.
- Real CDN: Upload test files to a CDN bucket for real-world latency; needs an account set up first.

**Answer:** Option 1, and let’s test current state and then the actual future state

## 59. 2026-12-02 23:36

**Q (Profile): For the load-time test, what network and device profile should count as the benchmark?**

- Slow 4G, mid-range phone (Recommended): Lighthouse's mobile defaults (~1.6 Mbps, 150 ms RTT, 4x CPU slowdown). A realistic polling-day queue on mobile data.
- Fast 3G, low-end phone: Harsher; favours the smallest first download.
- Both: Report both; decide on slow 4G, sanity-check on fast 3G.

**Answer:** Slow 4G, mid-range phone (Recommended)

**Q (Target): What load time should a layout have to beat to be acceptable?**

- Beat today: No hard number: the future layout must be no slower than today's setup on first map and first click.
- Fixed budget: e.g. map with points under 3 s and first card under 1 s on the benchmark profile.
- Both: Must beat today and meet a fixed budget.

**Answer:** Beat today

**Q (Card groups): Which card-file groupings should the measurement compare (alongside the fuller points file and tiles)?**

- Per booth: One small file per booth; many files, smallest per click.
- Per electorate: One file per division; a click loads its electorate's cards.
- Fixed-size chunks: Booths grouped spatially into chunks of about N (e.g. 100); even sizes.
- Per state: Few big files; one download per state.

**Answer:** Per booth, Fixed-size chunks

**Q (Today): How should 'today's setup' be reproduced for the comparison?**

- Recorded responses (Recommended): Generate today's /map/ GeoJSON and per-click lookup responses from the same synthetic data and serve them statically with today's response sizes. Like-for-like and simple.
- Local Django stack: Run the real docker stack with the synthetic data loaded. Includes server time, but local timings don't match production.

**Answer:** Recorded responses (Recommended)

## 60. 2026-12-02 23:39

**Q (Staging data): What data should the serverless staging stack run on for shadow mode and the load test?**

- Copy of prod, scrubbed (Recommended): Restore a production dump into staging Postgres with emails and IPs replaced. Real booth/stall shapes, no personal data.
- Today's staging DB: Whatever staging has now; may be stale or sparse.
- Fixtures + synthetic: Federal 2025 fixture plus synthetic stalls; no production data at all.

**Answer:** I’ll replace staging with prod using my existing pg-db/ scripts

**Q (Staging access): Should the public staging site be open to anyone, or protected?**

- Protected (Recommended): Behind Cloudflare Access or basic auth, so search engines and the public don't find it and submissions there aren't mistaken for real ones.
- Open, noindex: Public URL with robots noindex; simpler for sharing with testers.

**Answer:** Protected (Recommended)

**Q (Turnstile dev): How should Turnstile behave in local dev and automated tests?**

- Cloudflare test keys (Recommended): Use Cloudflare's published always-pass / always-fail test site keys locally and in CI, so the real code path runs and failure is testable.
- Bypass flag: Skip the check entirely when a dev setting is on; simpler, but the check itself isn't exercised.

**Answer:** Cloudflare test keys (Recommended)

**Q (Benchmark): Where should the measurement harness live once it's run?**

- Keep as a CI benchmark: In the repo, runnable on demand (and optionally in CI) to catch file-size or load-time regressions later.
- One-off in experiments/: Script and results in docs/modernisation/experiments/, like the precision script; not maintained.

**Answer:** One-off in experiments/

## 61. 2026-12-02 23:41

**Q (Staging mail): Staging will hold real submitter emails (copied from prod). Is an email allowlist in staging the right safeguard?**

- Allowlist (Recommended): Staging sends only to your addresses; everything else is logged, not sent.
- Scrub on refresh: Add a step to replace-staging-with-prod.sh that rewrites emails (e.g. to user+id@example.com) after restore.
- Both: Scrub on refresh and allowlist, belt and braces.

**Answer:** 1 for NSW, 2 post-NSW

**Q (Mailgun now): Does today's staging already send real emails via Mailgun?**

- Yes, real sends: Then the same risk exists today and the safeguard fixes it too.
- Sandbox domain: Staging uses a Mailgun sandbox that only delivers to authorised recipients.
- Not sure: I'll check the staging env template and settings.

**Answer:** Yes, real sends

**Q (Sentry): Which Sentry setup should the functions report to?**

- Existing project: The project Django already uses (if any), tagged by component.
- New project: A separate Sentry project for the serverless functions, so alert rules (any error → Discord) don't fire on Django noise.
- No Sentry yet: Django doesn't use Sentry today; set up a free account for the functions.

**Answer:** Existing project

**Q (Alarms to): Who should get the Discord alarms?**

- Existing admin channel: The channel that already gets pending-stall pings.
- New ops channel (Recommended): A separate channel for alarms, so they aren't lost among stall pings and admins aren't alarmed by ops noise.

**Answer:** Existing admin channel

## 62. 2026-12-02 23:45

**Q (Old assets): When a new public site build deploys, open tabs still reference the old build's JS chunks. How long should old build assets stay in storage?**

- Keep 30 days (Recommended): index.html is no-cache; hashed assets are immutable and kept 30 days after replacement, so open tabs and the cached app shell never hit missing chunks.
- Keep forever: Never delete old assets; storage cost is tiny but grows.
- Last 3 builds: Prune by count, like data versions; a burst of deploys could break old tabs.

**Answer:** Keep 30 days (Recommended)

**Q (Switch): How should the public site switch from calling Django to reading published files?**

- Hard cut in code (Recommended): The new data layer replaces the API calls on a branch; staging runs it first; production gets it with the CDN flip. No dual code paths to maintain.
- Runtime flag: Both paths in the build, chosen by a config value; allows instant flip back but contradicts 'no rollback to Django' and doubles testing.

**Answer:** Hard cut in code (Recommended)

**Q (Max outage): If Django or Postgres stays down longer than the queue keeps messages, submissions are lost. What's the longest outage the design must survive?**

- 14 days (Recommended): Set queue retention to the maximum (14 days on SQS; Cloudflare Queues also allows up to 14). Covers any realistic outage through an election.
- 4 days: Cloudflare Queues' default; enough for a long weekend outage.
- Until election end: Also mirror messages to storage so nothing is lost however long the outage lasts; more code.

**Answer:** 14 days (Recommended)

**Q (Backfill check): How should the backfill of every past election be checked before the switchover?**

- Automated diff (Recommended): A command compares each published compat file with Django's live API response for every election and reports differences; plus your manual spot checks.
- Manual spot checks: As in the go/no-go list: map, cards, permalinks, stats, embeds for several elections.

**Answer:** Automated diff (Recommended)

## 63. 2026-12-02 23:48

**Q (Reviewer): The delivery-architect agent can only read the repo (no web access), and it's defined as lightweight (no deep design docs). A provider comparison depends on current vendor facts (limits, retention, Hyperdrive, Workers Python support). Who should do the review?**

- Architect + web researcher (Recommended): A web-enabled agent verifies current vendor facts first; the delivery-architect then reviews fit against the codebase using those verified facts.
- Delivery-architect only: Codebase fit only (language reuse, ingest, Django coupling); vendor facts taken from the existing cost doc.
- One general agent: A single web-enabled agent does both; less anchored on the repo's structure.

**Answer:** Architect + web researcher (Recommended)

**Q (Independence): Should the reviewer see my analysis and leaning, or work blind?**

- Blind (Recommended): Given doc 15's requirements and constraints but not the comparison table or any leaning, so it isn't anchored on my read.
- Full context: Given everything including the cost doc and §7.1 table; faster, but more likely to confirm it.

**Answer:** Blind (Recommended)

**Q (Dimensions): Which dimensions should the review cover?**

- Code reuse & duplication: Python vs TypeScript: how much Django validation, HMAC, email and 'open election' logic gets duplicated, and how drift is prevented.
- Reaching Postgres & security: IPv6 VPC Lambda vs Hyperdrive/Tunnel vs VM pull; credentials on the VM; allowlisting; blast radius.
- Ops & solo maintainability: Local dev, deploys, debugging during an outage, monitoring, vendor lock-in, how much one person has to know.
- Platform risk & limits: Free-tier cliffs, beta services, queue retention, KV consistency, cold starts, outage history.

**Answer:** Code reuse & duplication, Reaching Postgres & security, Ops & solo maintainability, Platform risk & limits

**Q (Output): What should the review produce?**

- Recommendation + risks: A clear pick with reasons, the risks of that pick, and what would change its mind; added to doc 15 §7.1 after I verify it.
- Scored comparison: Each dimension scored for both, no overall pick; you decide.
- Both: Scored comparison plus a recommendation.

**Answer:** Both

## 64. 2026-12-02 23:49

**Q (Weighting): Which dimension matters most if they disagree?**

- Solo maintainability: What one person can run, debug on election day and come back to after two years idle.
- Reaching Postgres & security: Keeping the database allowlisted and credentials minimal.
- Code reuse: Avoiding a second copy of the rules.
- Equal weight: No priority; the reviewer explains trade-offs.

**Answer:** Equal weight

**Q (Hybrids): Should hybrids be in scope, e.g. Cloudflare in front for CDN/firewall with AWS functions behind, or Cloudflare static plus a VM-hosted write path?**

- Yes, consider hybrids: Evaluate at least one hybrid alongside pure AWS and pure Cloudflare.
- No, pure only: Pick one platform; hybrids add moving parts.

**Answer:** Yes, consider hybrids

**Q (Cost): Cost is already verified and both fit the budget. How should the review treat it?**

- Budget gate only (Recommended): Confirm both stay within $5 idle / $30 election; don't weigh small differences.
- Full dimension: Re-derive costs independently as a fifth dimension.

**Answer:** Full dimension

**Q (Blind inputs): To keep it blind, the reviewer gets doc 15 without §7.1's comparison tables and without the cost doc. OK?**

- Yes: I'll give it a copy of doc 15 with §7.1 reduced to the requirement and budget, plus the repo.
- Also hide Mapa: Don't point it at your Mapa repo's AWS patterns either.

**Answer:** Yes

## 65. 2026-12-03 00:13

**Q (Language): What language should the serverless functions be written in? (The architect's recommendation of Hybrid 1 assumes Python.)**

- Python (Recommended): One shared pure-Python package for schema, signed links, rules and email rendering, used by Django and the Lambdas, so they can't drift. Must work on Python 3.10 until Django's image is upgraded.
- TypeScript: Closer to the frontend and Workers, but templates, rules and HMAC exist twice and rely on shared test vectors to stay in step.

**Answer:** Python (Recommended)

**Q (Email): Which email provider for the functions and Django?**

- SES in Sydney (Recommended): About $1/month in elections. Needs SES production access (lead time) and an event log (CloudWatch). The existing MailgunEvents table and webhook are retired.
- Keep Mailgun: Per-message logs and open tracking; the existing webhook keeps working. Fine if you already pay for it; new spend at $15/month would break the idle budget.

**Answer:** Mailgun for NSW, move to SES after

**Q (VM to AWS): How should Django on the VM authenticate to AWS (to publish to the data bucket and pull from the queue)?**

- Scoped IAM user key (Recommended): Simple. Rights limited to one queue and the data bucket (the site bucket stays CI-only); rotation in the runbook.
- IAM Roles Anywhere: No long-lived key, but you run your own CA and rotate certificates on the VM.

**Answer:** Scoped IAM user key (Recommended)

**Q (Fallback): If the write path isn't ready by late January 2027, what happens?**

- Allow an interim (Recommended): Switch reads to static files on time, keep Django's stall endpoints (fixed, not removed) until the functions land. Reverses 'no rollback' only for writes.
- Hold everything: Delay the whole switchover until reads and writes are both ready.

**Answer:** Allow an interim (Recommended)

## 66. 2026-12-03 00:20

**Q (AWS account): Which AWS account should the serverless stack live in?**

- Mapa's account (Recommended): Reuses the OIDC provider (one per account) and the DB security group, and avoids new-account concurrency limits. Free tiers are shared with Mapa.
- New account: Isolation, but new-account Lambda limits and setup from scratch.

**Answer:** New account

**Q (Budget): Is the $5 idle / $30 election budget on top of what you already pay for the droplets and the database EC2?**

- Yes, incremental: The budget covers only the new serverless pieces.
- No, total cap: Everything (droplets, EC2, new services) must fit in $5/$30, which changes the picture.

**Answer:** Yes, incremental

**Q (DB host): Is demsausage's database on the same EC2 instance Mapa allowlists through security group sg-08651a2d801c9164f, and does it have a stable IPv6 address?**

- Same host, stable IPv6: Mapa's IPv6 VPC Lambda pattern is a ready fallback for ingest.
- Same host, no stable IPv6: The IPv6 fallback needs work first; VM pull is the only ingest path.
- Different host: The security group inference is wrong; the allowlist lives elsewhere.

**Answer:** Same host, but I think AWS rotates the IPv6 when I stop the database to resize it for elections at the moment or when it restarts to upgrade the OS? Verify but assume we would stop and start it at some point for some reason

**Q (Workers Paid): Do you already pay for Cloudflare Workers Paid on any project?**

- No: Pure Cloudflare would be new $5/month spend.
- Yes: The architect says pure Cloudflare would rise to ~17/25 if this, a Python Workers + Sentry spike and D1 all pan out; still below Hybrid 1.

**Answer:** No

## 67. 2026-12-03 00:23

**Q (Platform): Your answers (Python functions, an IAM key on the VM, a new AWS account) fit the architect's pick. Shall I record the platform as decided: Hybrid 1, with Cloudflare in front as today (DNS, proxy, Turnstile, rate limit, caching) and AWS behind (CloudFront, S3, Python Lambdas, DynamoDB, SQS), Mailgun for NSW and SES after?**

- Yes, decide Hybrid 1: Close §7.1, apply the architect's section 4 changes to doc 15. Traffic figures become a budget check, not the decider.
- Wait for traffic data: Record Hybrid 1 as the leading option; decide once the Cloudflare figures are in.
- Pure AWS instead: CloudFront serves everything directly; Cloudflare becomes DNS only (Turnstile still Cloudflare).

**Answer:** Wait for traffic data

**Q (Schema): The architect says drf-spectacular can't express the stall cross-field rules (and the stall views opt out of the schema), so the shared schema should be a hand-written JSON Schema that Django, the functions and the form all load. This reverses round 16's 'generated from Django'. Accept?**

- Hand-written JSON Schema (Recommended): One JSON Schema file, next to the existing app/schemas.py, as the single source; Django validates with it too.
- Keep generated: drf-spectacular output, with the cross-field rules re-implemented by hand in each place.

**Answer:** Hand-written JSON Schema (Recommended)

**Q (Noms rules): Today, submitting a stall only checks that some food option is ticked; the stricter noms rules ('nothing' exclusive, 'run out' needs another item) run when an admin approves. Should submit enforce the stricter rules?**

- Keep today's: Submit checks non-empty only; approve stays stricter.
- Tighten submit: Express the stricter rules in the schema so bad combinations are rejected at submit.

**Answer:** Tighten submit

## 68. 2026-12-03 00:30

**Q (Python): Django's image runs Python 3.10, which reached end of life in October 2026, and the shared package must run on whatever Django runs. Upgrade before NSW?**

- Upgrade to 3.12 first (Recommended): Part of the Django prep (part A). Lambda's supported runtimes start at 3.12, so Django and the functions then run the same version and the shared package targets one.
- Stay on 3.10 for NSW: Shared package written to 3.10; functions run 3.12+. Upgrade after NSW.

**Answer:** Upgrade to 3.12 first (Recommended)

**Q (Package): Where should the shared pure-Python package live?**

- Inside django/ (Recommended): e.g. django/demsausage/core/, no Django imports; the Lambda build copies it in. Simplest for Django, and one test suite.
- Top-level uv project: e.g. shared/ with its own pyproject, installed by both Django and the functions, like linkage/ and diff/. Cleaner boundary, more packaging.

**Answer:** Inside django/ (Recommended)

**Q (Elastic IP): The database EC2's public IPv4 changes on every stop/start (the README's repointing step). Attach an Elastic IP?**

- Yes, now: AWS now charges for every public IPv4 whether elastic or not, so it costs no more than today's address, and ends repointing before NSW resizes.
- No: Keep repointing by hand; IPv6 is stable anyway.

**Answer:** No

**Q (Fix now?): Django's public stall endpoints have known security holes (mass assignment, email HTML injection, `==` signature check). They're removed at switchover, or fixed in place only if the write path is late. Fix them now regardless?**

- Fix now: Small, ships in part A, protects production until switchover and makes the interim fallback ready.
- Only if needed: Leave them until switchover; fix only if the interim fallback is triggered.

**Answer:** Fix now

## 69. 2026-12-03 00:43

**Q (Django): Django is pinned to 4.2, whose LTS support ended in April 2026. Upgrade alongside Python 3.12?**

- Upgrade to 5.2 LTS (Recommended): Supported to April 2028; do it with the Python 3.12 upgrade in part A, before any new code is built on top. Needs the dependency set (DRF, django-filter, simple-history, social-django) checked.
- Stay on 4.2 for NSW: Less churn before March 2027, but no security fixes during the election.

**Answer:** Stay on 4.2 for NSW

**Q (CI tests): CI only builds images today. When should tests start running in CI?**

- Now, first piece of part A (Recommended): Add the Django fast suite (and frontend lint/typecheck) to both workflows before the upgrades, so the upgrades and every later piece are checked.
- With the serverless stack: Only when the functions arrive, as doc 15 currently says.

**Answer:** With the serverless stack

**Q (Dependabot): GitHub reports 182 Dependabot alerts on the default branch (6 critical). How should these be handled before NSW?**

- Triage criticals and highs in part A: Go through the critical/high alerts with the upgrades, fix what's reachable in the running apps, dismiss legacy-folder ones.
- Delete legacy folders first: Many alerts likely come from public/, admin/, public-legacy/, admin-legacy/; remove them, then triage what's left.
- Later: Not part of the NSW plan.

**Answer:** Later

**Q (Order): With the upgrades and endpoint fixes added to part A, what order should the first pieces run in?**

- Measure, CI, upgrades, fixes: Measurement first (as agreed), then CI tests, then Python/Django upgrades, then endpoint fixes, then on-commit and screenshot split.
- CI, upgrades, then measure: Get the base solid first, then measure and build.
- Measure and CI in parallel: Measurement doesn't touch Django, so run it alongside the CI/upgrade work.

**Answer:** Measure, CI, upgrades, fixes

## 70. 2026-12-03 00:44

**Q (CI timing): You chose the order 'Measure, CI, upgrades, fixes', but also 'CI tests with the serverless stack'. Which do you mean for CI?**

- CI tests early after all: Order is measure → CI tests → Python 3.12 → endpoint fixes → on-commit/screenshot.
- CI tests with serverless: Order is measure → Python 3.12 → endpoint fixes → on-commit/screenshot; tests run locally until the serverless stack adds them to CI.

**Answer:** CI tests with serverless

## 71. 2026-12-03 00:46

**Q (Open check): The submissions-open flag in elections.json flips at local midnight after polling day. If Django or the RQ scheduler is down at midnight, the flag never flips. How should 'is this election open' be decided at submit/edit time?**

- Functions compute it (Recommended): The functions apply the shared open rule to the election's date and state time zone from elections.json; the flag is only a hint for the UI. Nothing depends on a midnight job.
- Trust the flag: A scheduled job republishes elections.json at midnight; the functions read the flag. Simpler, but stays open if the job doesn't run.

**Answer:** Functions compute it (Recommended)

**Q (Status page): The admins-only status page (last publish, publish lag, queue depth): build it for NSW or after?**

- Post-NSW: For NSW, the Discord alarms plus a runbook command that prints the same numbers are enough.
- Minimal for NSW: One read-only admin panel showing each election's published_at, last error and queue depth.

**Answer:** Post-NSW

**Q (Turnstile UX): If Turnstile rejects a submission (or can't load, e.g. an ad blocker), what should the submitter see?**

- Retry + contact (Recommended): A clear message to retry, and an email address to send the stall details to instead, so no stall is lost.
- Generic error: Show the form's existing error style; no special path.

**Answer:** How likely is this? What causes it? I don’t want to add lots of manual submissions that have to email us

**Q (Runbook): Where should the election-day runbook live?**

- In the repo (Recommended): docs/runbooks/election-day.md, versioned with the code it describes; printed or offline copy for polling day.
- Outside the repo: A private note or doc elsewhere.

**Answer:** In the repo (Recommended)

## 72. 2026-12-03 00:57

**Q (Turnstile UX): Given that, how should a Turnstile failure be handled? (No email fallback.)**

- Fresh token + retry message (Recommended): Get the token when Submit is pressed, so it never expires mid-form. On failure: 'Couldn't verify, please try again; if it keeps failing, try turning off ad blockers or switching networks.' Failures counted in Sentry so we know the real rate.
- Retry message only: Render the widget with the form (default) and rely on auto-refresh; same retry message.

**Answer:** Fresh token + retry message (Recommended)

## 73. 2026-12-03 04:23

**Q (Spam flood): If a spam run gets past Turnstile, hundreds of junk stalls land in the pending queue. Admin today declines them one at a time. What's the plan?**

- Bulk decline for NSW: Add a select-many decline in admin-redesign's pending stalls list (part A). Small, and the email pause switch stops the junk emails.
- Post-NSW: Rely on Turnstile, the rate-limit rule and the email pause switch; decline one by one if it happens.

**Answer:** Post-NSW

**Q (Backups): Should the DynamoDB store have point-in-time recovery (continuous backups)?**

- No (Recommended): The store is temporary: every submission and edit is also in the queue (14 days) and then Postgres. Losing the table loses only edit-form prefill for un-ingested stalls.
- Yes: Small cost (per GB stored, tiny here); restores the table to any second in the last 35 days.

**Answer:** Option 1. We’re doing edit form pre fill??

**Q (IP retention): Submitter IP addresses are kept in Postgres history forever today. Change that?**

- Post-NSW privacy item: Decide a retention period (e.g. clear IPs a year after the election) with the privacy wording work.
- Keep forever: No change; IPs help spot repeat spammers across elections.
- Clear after election: A command clears IPs from history some weeks after each election, starting with NSW.

**Answer:** Post-NSW privacy item

**Q (TLS mode): TLS between Cloudflare and CloudFront (if Hybrid 1): which Cloudflare SSL mode?**

- Full (strict) (Recommended): Cloudflare verifies CloudFront's certificate (ACM certificate for the hostname, issued in us-east-1). Encrypted and authenticated end to end.
- Whatever today uses: Match the current zone setting; check it first.

**Answer:** Full (strict) (Recommended)

## 74. 2026-12-03 04:27

**Q (Freeze): Should there be a change freeze around NSW polling day (27 March 2027)?**

- Freeze the week before (Recommended): No deploys from the Saturday before polling day until the Monday after, except fixes for live breakage.
- Freeze two weeks before: Wider window; early voting starts about 12 days out.
- No freeze: Deploy as needed, as today.

**Answer:** Freeze the week before (Recommended)

**Q (Backup person): If you're unreachable on polling day, can anyone else act (republish, pause email, replay dead letters)?**

- Just me, accepted: The site keeps serving and accepting submissions on its own; problems wait for you.
- Break-glass for one person: Give a trusted admin a sealed break-glass login (AWS IAM user with MFA, limited to runbook actions) and the runbook.

**Answer:** I’ll always be available

**Q (Over budget): If a billing alarm fires (e.g. over $30 in a month), what should happen automatically?**

- Alert only (Recommended): Discord and email; you decide. Automatic shutdowns on a polling day would do more harm than a few dollars.
- Auto-throttle writes: Lower API Gateway throttling automatically above a threshold; reads untouched.

**Answer:** Alert only (Recommended)

**Q (NSW opens): When should NSW 2027 submissions open (the election made visible, accepting unofficial booth stalls before NSWEC's polling places are loaded)?**

- As usual: Same timing you normally use for a state election; the switchover (late January) is well before.
- Only after switchover: Keep the NSW election hidden until the new site is live, so NSW stalls only ever flow through the new path.

**Answer:** As usual

## 75. 2026-12-03 04:29

**Q (Old NSW links): NSW stalls submitted before the switchover lose their edit links. Should the switchover copy current-election stalls into the new store and email those submitters a fresh edit link?**

- No, let them break: As decided; a handful of emails to admins at most, since the switchover is ~2 months before polling day and few stalls exist yet.
- Backfill + re-send: A switchover command copies current-election stalls (with email) into the store, assigns ULIDs and emails new edit links. More code and an email blast.
- Backfill, no email: Copy them into the store so admins can resend a link on request.

**Answer:** Can we get the switch over done before we go live? We’ll open for subs 6 to 7 weeks before the election

**Q (Uptime): Should there be an external uptime check (outside AWS and Cloudflare) on the public site?**

- Yes, free checker (Recommended): A free external monitor (e.g. UptimeRobot) hits the site and elections.json every few minutes and alerts Discord; catches Cloudflare/CDN outages the internal alarms can't see.
- No: Rely on Sentry, CloudWatch alarms and user reports.

**Answer:** I already have a service tied in that pings Discord. It’s using Cronitor.

**Q (Mapbox): The map tiles and geocoding come from Mapbox, which has its own free-tier limits and per-request pricing. Is Mapbox cost/limits in scope for this plan?**

- Out of scope: Unchanged by the serverless move; handled as today.
- Check it: Verify Mapbox's current free tiers against polling-day traffic and add it to the budget check.

**Answer:** Out of scope

**Q (Backlog ping): After an outage, ingest drains a backlog of possibly thousands of queued stalls. What should Discord get?**

- One summary (Recommended): A single 'Ingested N stalls after an outage; P pending' message, then normal per-batch pings.
- Per batch as normal: One ping per ingest batch, same as steady state.

**Answer:** What is a batch in this context?

## 76. 2026-12-03 06:09

**Q (Discord ping): A 'batch' here is one queue read: SQS returns up to 10 messages per receive, so per-batch pinging means up to one Discord message per 10 stalls. A 3,000-stall backlog would be ~300 pings and hit Discord's rate limits. Which ping rule?**

- At most one a minute (Recommended): Ingest posts 'N new pending stalls (P pending total)' at most once a minute, whatever the volume: steady state looks like today, a backlog drain is a few messages.
- One per stall, as today: Same as today's per-stall ping; a backlog drain would be throttled by Discord.
- Summary after outage only: Per-stall in steady state, one summary when draining a backlog.

**Answer:** (no answer recorded: skipped)

**Q (Deadline): NSW subs open 6–7 weeks before 27 March 2027 (about 6–13 February). Make 'switchover complete before NSW opens' a hard deadline, so every NSW stall goes through the new path?**

- Yes, hard deadline: Switchover by the end of January 2027; if it slips, NSW opening waits or the interim (reads static, Django writes) applies.
- Target, not hard: Aim for late January; if it slips, NSW opens on Django and the few early stalls lose edit links at switchover.

**Answer:** Yes, hard deadline

**Q (Cronitor): Cronitor already pings Discord. Add checks for the new pieces?**

- Add elections.json + a function: Monitor elections.json freshness (published_at within N minutes during an election) and a health route on the write API.
- Keep as is: Whatever it checks today is enough.

**Answer:** Add elections.json + a function

## 77. 2026-12-03 06:50

**Q (Secrets): Where should the functions' secrets (HMAC key, Mailgun key, Turnstile secret) live?**

- SSM Parameter Store (Recommended): SecureString parameters; standard tier is free. Read at cold start and cached.
- Secrets Manager: ~$0.40 per secret per month (~$1.20 total); built-in rotation, which these keys don't need.

**Answer:** SSM Parameter Store (Recommended)

**Q (Load tool): Which tool for the staging load test (200 submissions a minute, read bursts)?**

- Locust (Recommended): Python, so test payloads come from the shared package and schema; runs from your machine or a small VM.
- k6: JavaScript scripts, good reporting; a second language for the tests.
- Artillery: YAML/JS; can run from AWS Lambda for distributed load.

**Answer:** Locust (Recommended)

**Q (Smoke tests): The Playwright smoke tests (map load, cluster click, permalink, submit, edit): when do they run, given tests only join CI with the serverless stack?**

- After each staging deploy: The serverless stack's staging workflow runs them against staging once it's deployed.
- Manually: You run them before promoting to production and at the go/no-go.

**Answer:** After each staging deploy

**Q (Log storage): Logs are kept forever. Where?**

- CloudWatch never-expire: Simplest; searchable with Logs Insights; storage ~$0.03/GB-month, tiny at this volume.
- CloudWatch 90 days, then S3: Recent logs searchable; older exported to S3 (Glacier) for cheap permanent keeping.

**Answer:** Option 1, but plan for option 2 later

## 78. 2026-12-03 06:53

**Q (Capacity): Roughly how much time can go into this between now and the end of January 2027 (about 8 weeks, including the holidays)?**

- A few hours a week: Then the plan needs trimming or the interim fallback becomes likely; worth knowing now.
- About a day a week: Tight but plausible if Claude sessions do most of the building.
- Several days a week: Comfortable for parts A-D with staging validation.

**Answer:** About a day a week

**Q (Builders): Who does the building?**

- Mostly Claude sessions: One session per GitHub issue opens a PR; you review and merge; the architect reviews each piece first.
- Mix: You build some pieces (e.g. infra, account setup), Claude sessions the rest.
- Mostly you: Claude sessions assist on request.

**Answer:** Option 1 - mix of Claude and GitHub Copilot

**Q (Email copy): Email templates get refreshed wording while porting. Who writes the copy?**

- I draft, you edit: A Claude session drafts plain, friendly wording for each template; you review it in the PR.
- You write it: You supply the wording; the build just wires it in.
- Keep today's wording: Only escaping and the new links change; no copy refresh for NSW.

**Answer:** I draft, you edit

**Q (Data layer): public-redesign fetches data through RTK Query services today. How should it read the published files?**

- Keep RTK Query (Recommended): Same hooks and caching; endpoints point at the static files, with transforms for the short-key points file. Least change to components.
- Plain fetch module: A small hand-written loader for elections.json, points and card files, dropping RTK Query for these reads.

**Answer:** Keep RTK Query (Recommended)

## 79. 2026-12-03 06:57

**Q (Baseline): Should we plan for the smaller scope from the start: the read path for NSW, with Django keeping writes (endpoints fixed in part A), and the serverless write path after NSW unless the work is ahead of schedule?**

- Reads-first baseline: Parts A, B and the infra for reads are the NSW plan. During an outage the map and reads keep working but submissions and edits fail. The write path (part C) is a stretch goal.
- Full scope, trim if late: Keep the whole design as the plan; cut items from the list below only if January gets tight.
- Writes-first: Prioritise outage-proof submissions over the static read path.

**Answer:** Reads-first baseline

**Q (Cut first): If January gets tight, which items move to after NSW first? (Pick any.)**

- Layout measurement: Skip tiles vs chunks vs per-booth; ship the simplest layout (light points file + per-booth or chunked card files) and measure after NSW.
- Shadow mode + extended load test: Keep a basic load test (submissions with Postgres stopped, read burst); drop shadow mode and the extra scenarios.
- Full backfill: Publish only recent elections (e.g. last 4 years) at switchover; older ones later. Old permalinks/embeds for older elections break until then.
- Content-hashed card files: Write each version's files in full instead of sharing unchanged files by hash; simpler pruning, more writes.

**Answer:** Shadow mode + extended load test, Content-hashed card files, Do layout measurements asap to decide

**Q (Must keep): And which must stay for NSW no matter what?**

- /api/0.1 compat for external users: Rewrites of the fixed public reads to published files.
- Stats/Sausagelytics publishing: Per-election stats file with each publish.
- Map image / share card: Screenshot job writing to storage.
- Cronitor additions: elections.json and write-API checks.

**Answer:** /api/0.1 compat for external users, Stats/Sausagelytics publishing, Map image only, share card should slip. Cronitor for elections.json only

## 80. 2026-12-03 07:02

**Q (Write route): In the reads-first baseline the public site still submits and edits stalls through Django. With the public domain moved to the CDN, how should the browser reach Django's stall endpoints?**

- CDN routes to the VM (Recommended): The CDN forwards /api/0.1/stalls* (and the opt-out/edit routes) to the VM on the same public hostname: no CORS changes, and the frontend keeps today's URLs. Swapped to the functions later.
- Call the admin host: The public site posts to admin.…/api/0.1/stalls cross-origin; needs CORS for the public domain and puts public traffic on the admin host.

**Answer:** CDN routes to the VM (Recommended)

**Q (Turnstile): Should Turnstile go on Django's stall submit and edit endpoints for NSW (it was planned for the functions)?**

- Yes, in part A: Django verifies the token server-side; same widget and UX as decided. Spam protection doesn't wait for the write path.
- No, as today: Rely on the CDN rate-limit rule; add Turnstile with the write path.

**Answer:** No, as today

**Q (Edit links): With writes on Django, which link scheme do NSW edit and opt-out emails use?**

- Today's links, fixed (Recommended): Keep /edit-stall/{election}/?stall_id&token&signature with the constant-time check; the ULID scheme arrives with the write path.
- New scheme now: Add ULIDs and the new HMAC key in Django now so links don't change again later; more work in part A.

**Answer:** Today's links, fixed (Recommended)

## 81. 2026-12-03 07:09

**Q (Write go/no-go): When should the go/no-go on bringing the write path back into NSW scope happen?**

- When A and B are done: Decide once the Django prep and read path are merged, whatever the date.
- Fixed date, early January: e.g. 5 January 2027: if A and B are on track, start C; otherwise it's post-NSW.
- Mid-December: Decide early so C can start over the holidays.

**Answer:** When A and B are done

**Q (Traffic data): The read-side infrastructure (account, CDN, buckets) is needed for staging by early-to-mid January, so the platform decision is needed before then. When can you get the Cloudflare traffic figures?**

- This week: Decide the platform in the next round.
- Within two weeks: Decide by mid-December.
- Decide without them: Make the call on the review's non-cost grounds; use the figures as a budget check when they arrive.

**Answer:** This week

**Q (Issues): Builders (Claude sessions, Copilot) need ready-to-build issues. Create the first issues now?**

- Draft part A + measurement now: I draft issue texts (with the architect's expectations) into a file for you to review; created once approved.
- Create them now: Create the measurement and part A issues straight away under an NSW 2027 milestone.
- Still later: Keep going with the design first.

**Answer:** Still later

**Q (Staging size): Staging runs on a $4/month 512 MB droplet. Publishing, Selenium screenshots and a second RQ worker likely won't fit. Resize staging for the testing period?**

- Resize Jan–Mar: Bump it to match production while testing, then back down.
- Keep as is: Test what fits; heavy tests go elsewhere.
- Check first: Measure memory use of the new jobs locally before deciding.

**Answer:** Staging runs on theatres

## 82. 2026-12-03 09:56

**Q (Staging host): I didn't catch your staging answer ("Staging runs on theatres"). ENVIRONMENTS.md says staging is a $4/month 512 MB droplet. Where does staging actually run?**

- That droplet: The 512 MB DigitalOcean droplet in ENVIRONMENTS.md; then the resize question stands.
- Same droplet as prod: Staging shares the production droplet (digitalocean-stack), so its resources are production's.
- Local machine / Pi: Staging runs at home, not in the cloud.

**Answer:** Staging runs on the latest Raspberry Pi with an SSD

## 83. 2026-12-03 09:57

**Q (Pi access): The staging CDN needs to forward write routes (and the admin host) to the Pi at home. How is the Pi reachable from the internet today?**

- Cloudflare Tunnel: cloudflared on the Pi; no open ports. The staging CDN can use the tunnel hostname as its origin.
- Port forward + DNS: Router forwards 443 to the Pi, with dynamic DNS or a fixed IP.
- Not reachable: Staging is only on the home network today.

**Answer:** Cloudflare Tunnel

**Q (Docs): ENVIRONMENTS.md still describes staging as a $4 droplet. Update it to say the Pi?**

- Yes, fix it now: A one-line correction on this branch.
- Leave it: Not part of this work.

**Answer:** Yes, fix it now

