# 15a. Decision log for doc 15

This is the history of how [doc 15](15-serverless-public-site.md)'s decisions were made: the rounds of questions and answers with the maintainer, from 2026-11-30 onwards. **It's history only: you don't need it to build anything.** Every round has been checked into the plan (2026-12-05): doc 15 (the design), [doc 18](18-part-a-issues-draft.md) and [doc 20](20-nsw-implementation-plan.md) (the plan and every issue), [doc 19](19-aws-account-setup.md) (account setup) and [the inputs file](15-inputs-to-collect.md). Doc 15 §16 maps each topic to its rounds and where it's covered. Where this log and those docs differ, the docs win. Within this log, later rounds override earlier ones.

The log was moved out of doc 15 (where it was §15) on 2026-12-05, verbatim. The only change: two blocks that had become detached at the end of the old file were put back under the rounds they belong to (the managed-database price table under round 95, the next-election dates under round 94).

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
  - **Federal:** a House and half-Senate election can be held from **7 August 2027**, and no later than **20 May 2028**; a House-only election is possible until 23 September 2028 (Parliamentary Library, August 2025).
  - **NT:** 26 August 2028.
  - **ACT:** 21 October 2028.
  - **Queensland:** 28 October 2028.
  - **WA:** 10 March 2029.
  - **Tasmania:** due by mid-2029 (not fixed).

  So the next deadline is most likely the **federal election, possibly only about 5 months after NSW**, and it's the biggest load.

- **Round 95:** between NSW and a federal election (possibly from August 2027), **part C (serverless writes) and the managed election database must land**. Retiring the VM can wait. The Pi move still happens right after NSW, as a rehearsal, and the database moves back for the federal election. Managed database prices for a ~3-month federal period (about 2,190 hours), from third-party price lists, to verify on the vendors' pages:

  | Option | Per month | ~3 months |
  |---|---|---|
  | RDS `db.t4g.small` (2 GB), single-AZ, Sydney, plus 20 GB gp3 | ~$37-40 | ~$115-120 |
  | RDS `db.t4g.medium` (4 GB), single-AZ, Sydney | ~$76-78 | ~$230 |
  | DigitalOcean Managed PostgreSQL, 2 GB single node | ~$30 | ~$91 |
  | DigitalOcean Managed PostgreSQL, 4 GB single node | ~$61 | ~$183 |

    Both bill by the hour, so a state election (about 2 months) costs about two-thirds of that. DigitalOcean is about 20% cheaper. RDS sits in the same account and region as the Lambdas (IPv6 from the no-NAT VPC, Terraform, IAM), while DigitalOcean is reached across the internet with an allowlist and TLS. DigitalOcean's Sydney pricing and PostGIS support are unconfirmed. The size depends on the current database's RAM use.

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
- **Round 153:**
  - **A16 (compat copies and stats) moves before the switchover,** into the week of 4 January, along with part B's stats page and embeds on the new files. The switchover then has no Django read dependency (CloudFront has no Django origin, and `backend.` allows only write routes). A17's `--diff` runs before the switchover too.
  - **If A16 slips:** a temporary CloudFront behaviour sends those GET routes to `backend.`, whose nginx block allows them until A16 lands. Then both are removed.
- **Round 154:** **stall permalinks for NSW:** Django's stall emails link to the booth's URL instead of `/{election}/stalls/{id}`, and no stall lookup is published. Old stall links go to not-found (accepted). Edit links are unaffected: the edit page loads the stall with a token-checked `GET /api/0.1/stalls/{id}/` through `backend.`, so the `backend.` nginx block allows that `GET` as well as the submit and update routes. ULIDs (A8) stay after NSW. New issue A22. **The stall link part is reversed by round 165.**
- **Round 155:**
  - **Polling-day alerts use the current Discord channel,** which is also the phone push. There's no separate paging channel.
  - **If part C goes ahead for NSW, A2 (Django to Python 3.12) comes back with it,** so there's one Python version everywhere.
  - **No new alarms for NSW:** the publish-lag alarm, a Sentry 5xx alert rule, a budget-to-Discord forwarder, and part C's function, dead-letter and backlog alarms all wait until after NSW. Kept: the Cronitor checks (with `elections.json` added), the map image's three-failures alarm (round 65), and the AWS budget and anomaly emails. Publish lag is watched with the runbook command on polling day.
- **Round 156:** **the Privacy Act small-business exemption applies** (maintainer confirmed). The privacy policy still says plainly what's kept, including access logs with IP addresses kept indefinitely (round 145).
- **Round 157: the maintainer's answers on doc 20 and its review (2026-12-05).**
  - **Map images get their own issue, A24, in the holiday block.** The screenshot job writes the PNG through the sink to the data bucket at stable keys: one per election, and a "current" copy for `current_map_image/` and `map_image/`, which the publisher rewrites when the primary election changes (`is_primary`, `get_default_election()`). A24 also writes the Pillow branded fallback card when an election is created, and raises the Discord alarm after three failed renders in a row. The CloudFront Function rewrites `map_image/`, `map_image/{id}/` and `current_map_image/` to those keys. A13 keeps only moving the screenshot and loader jobs to their own queue.
  - **The Pi's Cloudflare Tunnel:** the maintainer isn't sure whether it's managed remotely (dashboard) or locally (config file on the Pi). It's an inputs-file item. D6 handles both: Terraform adds the `staging-backend.` route if it's remotely managed, otherwise it's a manual runbook step.
  - **Preview hostname:** `preview.democracysausage.org`, behind Access, pointing at production CloudFront, removed after the switchover.
  - **The week of 11 January is a buffer,** with the final go/no-go by Friday 15 January.
  - **No release from `staging` to `production` until the switchover.** Consequences:
    - every part A fix, security fixes included, reaches production only at the switchover, unless it's hotfixed;
    - the production stack (D8), the production backfill (A17), the publisher setting flip, `republish_all --force` (current elections first) and the preview go/no-go checks all happen inside the switchover window;
    - urgent fixes before then are cherry-picked from `staging` onto a branch off `production` and merged by PR (doc 20 §7);
    - doc 15 §5.2's "local and staging only" rule for production storage holds until the switchover weekend.
  - **The holiday block keeps its load** (no rebalancing), with its dependency order fixed: A17 is split (plain backfill in the holiday block; its `--diff` becomes A27, after A16), and A14 creates the shared module of storage keys that A16, A24 and D5 use.
  - **No CORS headers on the compat copies,** matching today's nginx-served responses. Round 137's edge CORS is dropped.
  - **Old opt-out links break at the switchover** (accepted). A23 sets `PUBLIC_API_BASE_URL` to `https://backend.democracysausage.org/api` (and the staging equivalent), so new opt-out links go to `backend.`, whose nginx block allows `/api/0.1/mail/opt_out/`.
- **Round 158: fixes from the review of doc 20 (2026-12-05).**
  - **OIDC subject for the Cloudflare apply job:** a job that names a GitHub Environment gets the subject `repo:keithamoss/demsausage:environment:cloudflare-apply`, not the branch ref. `apply-staging`'s trust policy also accepts that subject; the environment's "`staging` only" branch rule keeps the branch restriction.
  - **Every Cloudflare record lives in the shared `infra/cloudflare` root,** ACM validation included. The ACM certificates move there too, because of a circular dependency: CloudFront can only take an alias once its certificate is issued, issuing needs validation records in the shared root, and the production root applies only from `production`, which isn't released until the switchover. With the certificates, validation records and `aws_acm_certificate_validation` in one root, one apply issues a certificate, and the production certificate is ready weeks before the window. Env roots read certificate ARNs, and the shared root reads CloudFront domains, through `terraform_remote_state`. **Apply order on a push to `staging`:** `infra/account` → `infra/cloudflare` → `infra/envs/staging`. A record that needs an env output (`staging.`, `preview.`, the apex) is added in a PR after that env has applied. The Cloudflare tokens are created in the week of 14 December.
  - **Version folders get a unique part:** `v{n}-{yyyymmddHHMMSS}` (UTC), for example `/data/58/v143-20270116093012/`, and `elections.json` names the full folder. A staging refresh from production copies production's version numbers, so a plain `v{n}` could be reused for different content under a one-year immutable cache. The runbook runs `republish_all --force` after each staging refresh.
  - **A12's migration sets `data_version = 1` on existing rows,** so each election publishes once. `republish_all` and the backfill take `--force`.
  - **The DNS flip is its own D6 PR** (apex and `www` records, the redirect, and the cache and secret-header rules widened to the apex), merged in the switchover window. Hand-made records (`staging.`, the apex, `www`) are imported with `import` blocks, or deleted just before the apply; rehearsed on `staging.`.
  - **Site deploys** delete only keys that are not in the current build and are older than 30 days. Unhashed files from `public/` (`robots.txt`, `manifest.json`, `logo/`, `app-icon/`, `media/`, the verification files) and `404.html` get the short-cache class. B1 creates `404.html`.
  - **The `plan` role is denied `s3:GetObject`** on the access-log and CloudTrail buckets.
  - **Owners for loose ends:** the publish-lag runbook command is in A14 (`publish_status`); Django's side of the one "open" rule is a new issue, A26, with test vectors shared with B2; the Mailgun webhook crash on a missing signature is fixed in A7; the privacy wording is a new part B issue, B13; a real-device check through a device cloud is on the go/no-go list.
  - **Selenium on staging gets through Access** with a service token (D6, A24): the job fetches a `CF_Authorization` cookie with the token's headers and adds it to the browser session. Cloudflare's docs say the cookie isn't returned when "strict service token authentication" is on, so that setting stays off. Fallback: an Access bypass for the Pi's egress address, if it's stable.
  - **Rate-limit rule, checked in Cloudflare's docs (2026-12-05):** on Free, a rate-limit rule's expression can use only **Path** and **Verified Bot**, not the hostname; counting is by IP, over 10 seconds, with a 10-second mitigation timeout; one rule per zone. So the rule matches `/api/0.1/stalls` and `/api/0.1/mail/opt_out/` paths **on every hostname**, including the admin host, whose admin-redesign calls `/api/0.1/stalls/...`, and it can't be rolled out by hostname. Proposed threshold: 30 requests per 10 seconds per IP, then block for 10 seconds (doc 20 question).
  - **Dropped:** the disabled "pause submissions" rule (post-NSW, doc 15 §13); writing `elections.json` to a temporary key first (a single S3 PUT replaces an object atomically); D2's conditional budget (doc 19 step 4 creates it by hand).
  - **Smaller fixes:** the data bucket has an empty prefix, with keys `data/...` and `api/0.1/...`; the access-log bucket moves to `infra/account`, with a bucket policy letting Cloudflare Logpush write (Access Analyzer flags it, as intended). A switchover Django PR, A25, removes memcached and the public-only read views and puts the kept lookups behind login. B11 removes Session Replay from `sentry.ts`. A1 adds a `public-redesign` CI job and `makemigrations --check`; A0 deletes `browserslist.yml`. D5 matches known routes before passing through file extensions, since map URLs contain dots.
- **Round 159: the maintainer's answers to doc 20 §10 questions 1-7 (2026-12-05).**
  - **Security hotfixes before the switchover: none.** A4+A5, A6 and A19 reach production only in the switchover release. The details move to private draft GitHub security advisories, with a fourth advisory for the VM's unconfirmed network settings (origin lock-down, SSH, Docker ports).
  - **The switchover window starts Saturday 16 January after lunch,** with Sunday spare.
  - **The VM's certificate for `backend.`:** the maintainer isn't sure, so checking it, and issuing one if needed, goes on the week-of-4-January list.
  - **Rate-limit rule:** Free still allows only one rule, matching by path only, but admin triage uses different paths (`stalls/pending/`, `stalls/{id}/approve/`, `/decline/`, `/approve_and_add/`, `/match_to_polling_place/`, `pending_unofficial/`). So the rule matches only the public write paths: path equals `/api/0.1/stalls/`, contains `update_and_resubmit`, or equals `/api/0.1/mail/opt_out/`. **5 requests per 10 seconds per IP**, then a 10-second block, **on all year.** This replaces round 158's 30-per-10-seconds proposal.
  - **Real-device check: BrowserStack.**
  - **Production deploys:** confirmed as images pulled by hand on the VM; the window order stands.

## Round 160: the last two open questions (doc 20 §10, questions 8-9)

- **VM outage alerting: add a health check.** A third Cronitor check, every 5 minutes, on `GET /api/0.1/health/` through `backend.`. The route runs `SELECT 1` and returns 200, or 503 if the database is unreachable. It alerts the same Discord channel. Built in A23 (doc 18), configured in D13 (doc 20). Doc 15 §8, doc 21 §6.3 and doc 22 §1, §4.4 and §6 updated.
- **Status endpoint for the ops dashboard: not for NSW.** The laptop dashboard reads A12's publish columns from Postgres. Consider an endpoint after NSW, once it's settled where the dashboard lives.
- All nine questions in doc 20 §10 are now answered.

## Round 161: architect review decisions

Three findings from the architect reviews of docs 15-22 (2026-12-05) needed the maintainer:
- **If A16 slips:** switch over on 16-17 January without the compat copies (round 68's fallback); third-party `/api/0.1` reads fail until A16 lands. Round 153's fallback (sending those GETs to `backend.`) is dropped: A23's nginx block refuses them and A25 deletes the views.
- **Freshness:** CloudFront doesn't cache `data/elections.json` (a `CachingDisabled` behaviour, D4), so only Cloudflare's 5-second cache applies and the two caches' delays don't add up.
- **Hiding an election deletes its published files** (version folders, compat copies, map image), in A14.

The reviews' other findings were factual or clear-cut and were fixed directly: the tip-off serializer in A4, the `preview.` origin in A23, pruning measured from supersession, one `elections.json` writer, the version rule, the version bump after commit, `source` kept on approve, the approve row lock, Perth-time polling date in A26, A21 on the critical path, the deploy-repo maintainer tasks, the plan role's CloudFront log deny, and corrections to docs 16, 21 and 22.

## Round 162: no list of the site's pages in the CloudFront Function (2027-01-02)

- **Any address that isn't a file gets `index.html`.** The function used to match about 30 route shapes copied from `routes.tsx` (rounds 51 and 149), which had to be kept in step forever. AWS Amplify's hosting works the same way: pages get the site and a missing file is a 404.
- **A file** is a path ending in a dot, a letter, then letters or digits. AWS's sample function treats any dot as a file, which would break our map URLs.
- **The cost:** made-up addresses get a 200 rather than a 404, as they do from nginx today. The site's "not found" page carries a `noindex` tag, to keep them out of search results.

## Round 163: the maintainer's notes on the printed diagrams (2027-01-02)

**For NSW:**
- **The old API copies are dropped** (`map`, `elections/public`, `elections/upcoming`, `elections/{id}/stats`), reversing round 134. Four years of logs show no outside users. Map images stay, for link previews. A27, which only checked the copies, goes with them (#4744 closed).
- **Opt-out links stay on the main domain,** reversing round 157. CloudFront passes them to Django, as it does the old search (#4797). Links already sent keep working: #4675 had changed what links sign, which would have broken them, so that part is taken out. The separate link key still comes after NSW (doc 23 C3).
- **A failed load isn't run again automatically** (#4741). A person looks at why first.
- **Active elections are still refreshed when Django or the worker starts.** #4745 had removed this with memcached, without raising it with the maintainer; it's back. Elections already up to date are skipped.
- **A friendlier message when a stall can't be saved,** offering to email the details to help@democracysausage.org, now the only address on the public site (#4808).

**After NSW:**
- **Five functions, not four.** Long jobs (loads and migrations) get up to 30 minutes and no retries. Ordinary jobs stop after 1 minute, so stalls waiting after an outage appear in a few minutes, not 15.
- **Publishes go through a FIFO queue,** one at a time, with several changes to an election published together (doc 24 JB5).
- **A loads table** stops two loads of one election and records failures (doc 13 §4.6).
- **`backend.` goes completely,** and old-style edit and opt-out links with it, at least 30 days after the last election's emails. No redirect or "expired" page, reversing doc 23's Q9.
- **Alarms:** two for the stall queue, in Terraform; the ops dashboard shows them too. Email bounce and complaint alarms come later. Budget alerts are imported into Terraform.
- **No change** to what happens if AWS itself is down: the map relies on it being up.

**Names:** the AWS account is Democracy Sausage's existing one, not a new one. The live database is in a separate AWS account.

## Round 164: no stand-in card for map images (2027-01-02)

- **The fallback card is dropped** (#4738, #4740), reversing rounds 65 and 67, with Pillow and the copied logo. Images stay in S3 through restarts, so the card would show only between an election's first publish and its first screenshot. Facebook also [keeps an image by its address](https://developers.facebook.com/docs/sharing/webmasters/), so it could hold on to the card.
- **In that gap the image is a 404.** If the election is also the new primary, the home page keeps the last primary's image until then.
- **The switchover checks that every public election has an image** (#4749).
- **The switchover runbook's dates now match the plan:** 30-31 January, or 16-17 January only if the rehearsal is clean by 13 January.
- **A failed screenshot is retried three times,** after 10, 30 and 60 seconds, like a failed publish (#4738). After NSW it's Lambda's built-in two retries (doc 24 JB4).
- **Upcoming elections:** the maintainer confirmed round 130: the site applies the 12 weeks, and the file can list every future hidden election, as that's public information anyway. Unlike today, an election left hidden after its polling day no longer shows as upcoming.
- **Memcached goes** (#4745; maintainer confirmed in the code review): its data moves to S3 files. The hour-long cache of finished elections' admin stats moves to Django's own memory, one copy per process. The public Sausagelytics never used it.

## Round 165: stall links stay in emails (2027-01-02)

- **Emails keep linking to `/{election}/stalls/{id}`,** reversing round 154 (#4700 becomes empty). Each load gives every booth a new id, and names and premises sometimes change, so a booth link can break. NSW booths have no electoral commission id to use instead. The stall's id never changes. Links in past emails keep working too.
- **Each publish adds `stalls.json`** to the version folder: the booth id of every stall that was ever approved (#4734). A stall goes back to pending when its owner edits it, so its current status can't decide.
- **The site looks the stall up in that file and goes to the booth** (#4737). A stall that isn't in it gets "This link no longer works", as before.
- **`polling_places/nearby_bbox/` and `elections/{id}/stats/` are removed** (#4745). Only the old public site used them. The new site works out the map area itself and reads `stats.json`. `lookup/`, `stall_lookup/` and `nearby/` stay, with a login.

## Round 166: nearby search uses OpenLayers' distance (2027-01-02)

- **OpenLayers' `getDistance` replaces our own formula** (#4736), about 75 fewer lines to maintain. OpenLayers measures on a sphere; PostGIS, and our formula, use the Earth's slightly squashed shape, which is more exact. Distances differ by up to about 0.5%.
- **What changes for visitors:** over 3,000 test searches, 4 had a different nearest booth, 68 a different set of 15, and 486 the same 15 in a slightly different order. The booths that swap are almost the same distance away, and the distance is never shown.

## Round 167: production site deploys wait for approval (2027-01-02)

- **After a merge to `production`, the site builds, then waits for the maintainer to approve it in GitHub** (#4726). Otherwise a release changing both the site and Django would put the new site live before Django is updated by hand. Staging stays automatic.
- **It's a GitHub setting, not code:** the maintainer is a required reviewer on the `site-production` environment. The setup steps already had it; the switchover's go/no-go list now checks it (#4749).

## Round 168: two stall and search rules kept (2027-01-02)

- **A stall's polling place must belong to its election** (#4670), and **a polling place search takes at most 20 comma-separated terms** (#4799). Both were added without asking; the maintainer has now agreed to them.

## Round 169: run-out and "no stall here" tip-offs keep the 9:30am warning (2027-01-02)

- **No set opening time.** The two tip-offs are accepted all polling day, in the booth's own time zone. Before 9:30am on the visitor's phone, the form warns that it's early, as today. Blocking them until 11am was considered and turned down.

## Round 170: a stall is saved even if Mailgun is down (2027-01-02)

- **Save first, then try Mailgun once** (#4809), for submissions, edits and approvals. Until now a Mailgun failure undid the whole request, and no one could submit a stall until it came back.
- **No queue and no retries,** as Mailgun is being replaced after NSW. If the email fails, the error goes to Sentry and that person doesn't get that email or its edit link.

## Round 171: undoing a polling place load is removed (2027-01-02)

- **The undo feature goes** (`RollbackPollingPlaces` and its `polling_places_rollback` address, #4810). Nothing in admin used it, and it was risky: after a second load with stalls it marked the election as having no polling places loaded, and after a first load it deleted them all. If a load goes wrong, load a corrected file.
- **So does the Django admin page for elections** added in #4705: Django admin isn't switched on, so nobody could open it.

## Round 172: the public site's debug page is removed (2027-01-02)

- **The whole `/debug` page goes** (#4751), with its `?live=true` switch, including admin's leftover copy of it. The maintainer had forgotten it existed. The address now shows "Page Not Found".

## Round 173: a map that didn't load never becomes the map image (2027-01-02)

- **The screenshot job waits for the site to say its map has loaded** (#4738, #4742). Before, an error message on the page would have replaced the last good image, with no retry. Today's code has the same gap.
- **Its time limit is 90 seconds again,** as when it ran inside the publish job; it had become 40.
- **Accepted:** an image taken seconds after a publish can miss the newest stall, because `elections.json` can be cached for a few seconds. The next publish corrects it.
- **At the switchover the workers are paused from step 6 until just after the DNS flip** (#4749), so no image is taken from the old site.

## Round 174: stats during an open election (2027-01-02)

- **An election with no stats always says "No stats are available for this election."** (#4743). The page had promised them "after polling day", which was never agreed and isn't true: an open state election has stats from its first publish, and a federal one once its booths have vote estimates.
- **The old federal checklist's open question about wrong booth locations is kept** in the election runbook (#4746).

## Round 175: the uploaded polling place file goes in the loads table (2027-01-02)

- **After NSW, the file is saved in the load's database row,** and the load is started with just the row's id (doc 13 §4.6, doc 24 JB8). Redis does this job today. AWS limits a background call's message to [1 MB](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html); the federal 2025 file is about 3 MB.
- **The file is wiped when the load finishes,** so backups don't grow. Uploading in admin stays as it is.
- **No S3 bucket,** which would be one more thing to look after. Compressing the file into the message only just fits (0.84 MB).
- **The later redesign of loading,** probably with review and approval, will rethink all of this.

## Round 176: every load stage shows live after NSW (2027-01-02)

- **The load's last eight stages stay in one transaction,** so a failed load never leaves half an election. Today they're in two.
- **Each progress note is saved in its own transaction over a second database connection** (doc 13 §4.6), as anything written in the main one is hidden until it commits. Today progress goes to Redis, which is outside the transaction too. Tried on a throwaway database: admin sees each stage as it starts, never sees half-saved booths, and can see which stage a failed load had reached.
- **The second connection is called `load_progress` and is opened on the fly,** then closed after each note. Checked on a throwaway database: one connection open, two while a note saves (about 11 ms locally), then one again.
- **Considered and turned down:** one "Saving to the database" stage in place of the eight.

## Round 177: a "Republish all elections" button after NSW (2027-01-02)

- **Admin gets one button that republishes every election** (doc 24 JB16). Today that's a command on the server, which goes. It's for a release that changes what's in the published files, files lost from S3, or an election deleted in the database.
- **It asks to confirm first,** because publishes run one at a time and new stalls may wait behind it.

## Round 178: a failed publish after NSW (2027-01-02)

- **It steps out of the line, so other elections carry on,** and the every-minute check tries it again (doc 24 JB5).
- **Three retries, as today, then it stops** and sends one Discord message. The maintainer didn't want it retrying forever. The next change, or Republish, starts it again.
- **Accepted:** the first retry comes after about 2-3 minutes, not 10 seconds.
