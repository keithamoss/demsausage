# 24. Post-NSW plan: back end, hosting and the rest of the post-NSW list

Status: **draft, 2026-12-06; rewritten 2026-12-31 for the four-function design (§4).** For the maintainer to review after the NSW review week. It plans doc 15 §13's post-NSW list from after NSW (polling day 27 March 2027) to the next federal election and beyond, as a sequence with relative sizes rather than calendar dates. Nothing here is built.

**The order in §6 changed** (maintainer, 2026-12-31). The public function is now built once, in Django, so the Lambda groundwork (Django 5.2, the image, the jobs function) comes before part C instead of after it. In return, part C happens in one stage, and nothing temporary is built.

## 1. Purpose and how to use it

- **[Doc 15](15-serverless-public-site.md) is the design** and wins where this doc differs. Its §13 (post-NSW list) and §7 (platform) are the source for everything here; "round N" points to [the decision log](15-decision-log.md).
- **[Doc 16](16-retiring-the-vm-sketch.md) is an advisory sketch** of retiring the VM, partly superseded; doc 15 wins where they differ. Its details are used here only as **recommendations**, marked as such.
- **Part C (the serverless write path) is planned in [doc 23](23-part-c-issues-draft.md).** This doc treats it as a dependency and doesn't re-specify it.
- **This doc is the *how and when*:** the order of the post-NSW work, the workstreams and their dependencies, issue-sized items (one line each, sized S, M or L) to expand later into issues in [doc 18](18-part-a-issues-draft.md)'s format, the risks and drills, and the decisions still needed (§9).

## 2. Where things stand after NSW

From doc 15 and the merged NSW work (`claude/nsw-trial`):
- **Reads** come from S3 through Cloudflare and CloudFront, including stats, embeds and the map images (the CloudFront Function maps `/api/0.1/map_image/…` and `current_map_image/` to S3 keys, A24).
- **The old booth search** (`polling_places/search/`) goes from CloudFront to Django on the VM, for external API users (§9 Q14).
- **The DigitalOcean VM** runs Django 4.2 on Python 3.10: admin, the public write routes, the old booth search and the health route on `backend.` (A23), RQ with two queues and workers (publishing; screenshots and the loader, A13), Redis, rq-dashboard, Selenium and Firefox for the map image, and crond for the daily heartbeat and pending-stall emails (`app/sausage/cron/`).
- **Postgres** is on the AWS EC2 instance shared with Mapa, behind an IP allowlist. TLS is set by `DB_SSLMODE` (A18), `require` once both databases serve TLS (inputs §13).
- **Email** is Mailgun; its webhook is on the admin host and stores events in `MailgunEvents`.
- **Alerts** are the Cronitor checks (`elections.json`, `current_map_image/`, and the health route through `backend.`, round 160), the map image's three-failures alarm, all to the Discord channel, and the AWS budget emails (round 155; the budget stays email only after NSW, SM5).
- **Terraform** manages only what the project added (round 77). **Staging** runs on the Raspberry Pi through Cloudflare Tunnel, behind Access.

## 3. Order and scope

**The maintainer's order** (relayed by the coordinating session, 2026-12-06; not yet in the decision log):
1. **The small post-NSW items first,** as one block, smallest and most useful first, finished before the next step starts.
2. **Major item 1: the public site has zero direct reliance on the VM.** No request from the public site, an embed or a link in a public email reaches Django or the VM. Part C (doc 23) is most of it (§7.2). **Done in one stage, in step 2,** by building the Lambda groundwork first (maintainer, 2026-12-31; it replaces 2026-12-24's two stages).
3. **The other major items:** database hosting, then retiring the VM. Django 5.2 moves into step 2, so the Lambda image starts on it.
4. **At the very end:** map and points load speed (round 99).

**No dated deadline.** NSW is expected to be the only election in 2027 (the maintainer, 2026-12-06). Doc 15 §13 and round 95 assumed a possible federal election from August 2027; that date no longer drives the plan. What stays is a dependency: **part C, the managed election database and retiring the VM must all land before the next federal election** (round 95 for the first two; the VM (maintainer, 2026-12-06; Q2), reversing round 95's "can wait"). The admin host never moves during a campaign.

## 4. Decided and open

### The five functions

**One Django image, five functions** (maintainer, 2026-12-31, Q12; long jobs split off 2027-01-02, round 163), each with its own entry point and permissions:

| Function | What it does | Needs the database? | Started by |
|---|---|---|---|
| **Public** (doc 23) | New stalls, edits, opt-outs, the old booth search | Only edits and opt-outs | Visitors, through Cloudflare and CloudFront |
| **Admin** | Everything the admin site does | Yes | Admins, the same way |
| **Jobs** | Saves queued stalls, publishes, sends reminder emails. **Stops after 1 minute** (30 seconds if the load test shows it's safe) | Yes | The two queues or a schedule |
| **Long jobs** | Loads polling places, runs migrations. Up to 30 minutes, **never retried automatically** | Yes | Admin (loads) or the release (migrations) |
| **Map images** | Draws the map images; replaces Selenium | No | The jobs function, after a publish |

- All but map images are in the private network. It's outside because Mapbox has no IPv6 addresses.
- **The jobs function** gets an event naming the job, from a fixed list. It has no public address.
- **Migrations:** the release starts them through the long jobs function and waits. If they fail, the release fails.
- **Nothing is kept warm:** no provisioned concurrency, no SnapStart (Q13).

### Decisions

**Decided** (doc 15 §13 and the rounds cited):

| Topic | Decision |
|---|---|
| Election-period database | A managed Postgres service with PostGIS, billed by the hour so it runs only around each election (round 94): **RDS, `db.t4g.small` to start, sized from DB1's inputs** (maintainer, 2026-12-06; Q1). Costed at the 2 GB tier, resized only if load tests or the federal loader need it (round 102); sizing waits on Federal 2025's CloudWatch figures (round 103, inputs §7). |
| Between elections | Democracy Sausage's database lives on the maintainer's Raspberry Pi (rounds 89, 91). A Pi outage off-season is acceptable; the Pi's backups are already handled (round 91). |
| Moving the database | A timed, rehearsed `pg_dump`/restore runbook with writes paused (round 88). To the election host before the loader runs; back a few weeks after polling day once stats are final (round 91). The first move to the Pi is **right after NSW, once stats are final** (DB2, DB3, DB5), as the first rehearsal (rounds 94-95; (maintainer, 2026-12-06; Q6)). Production's Postgres on the Pi is separate from staging's; which Pi is the maintainer's detail. |
| Reaching the Pi | IPv6 with an allowlist and TLS: one router firewall rule plus `pg_hba.conf` limited to the VM's and (later) the VPC's IPv6 ranges, `sslmode=require`. No tunnel; the static home prefix means no DDNS (rounds 92-93). **Opening it to the VPC makes the home Postgres an internet-facing service** (patching, TLS, brute-force exposure). **Accepted (maintainer, 2026-12-23):** retiring the VM (Q2) needs it, since the public, admin and jobs functions reach the Pi between elections. Only the VPC's IPv6 `/56`, TLS required, `scram-sha-256`, least-privilege roles, Postgres kept patched (DB2). |
| Mapa | Mapa's app stays serverless; only the database it shares moves to the Pi (round 120). |
| Publish trigger | Off RQ: a message on a queue when a change is saved, plus a check every minute for anything missed; both start the jobs function. No always-on process; remove Redis, the RQ worker and rq-dashboard (round 83). |
| Map images | Doc 14's Pillow render replaces Selenium, reading the published points file, in the map images function: the same image, outside the VPC with Mapbox access (round 86; Q12). Apply to Mapbox's non-profit programme (doc 14 §4). |
| Loader | **The long jobs function** (round 163; Q3). JB7 still times a federal load; if it nears Lambda's 30-minute limit, the load is split. A loads table comes first, then the rest of the `Import` model (doc 13 §4.6). |
| Commands and schedules | Management commands underneath, run by the jobs function on EventBridge schedules (rounds 85, 87; Q12). **No "Run command" workflow** (maintainer, 2026-12-31, replacing rounds 85 and 87): the maintainer has never needed to run one. If one is ever needed, invoke the jobs function from the AWS console. |
| Egress | Mailgun, Discord and Mapbox are IPv4-only (doc 16 §3.1). No NAT gateway (§14). Email moves to SES at the start of step 1 (Q8-Q9, §7.9); Discord goes through EventBridge API destinations (Q8). Urgent alarms go CloudWatch → EventBridge → Discord, with no Lambda (SM5). |
| Admin | Fully serverless on Mapa's pattern, then retire the VM (doc 15 §13), **before the next federal election** (maintainer, 2026-12-06; Q2). The admin function (maintainer, 2026-12-06; Q4): a function URL behind CloudFront with the Cloudflare secret header and no OAC, the same front door as the public function (doc 23); the shared image; reserved concurrency about 10; database-backed sessions, OAuth callbacks on the admin hosts. |
| Terraform | Import only Cloudflare's remaining settings; the managed database is built in Terraform from the start; the VM and the database EC2 aren't imported (maintainer, 2026-12-06; Q7), narrowing round 77. |
| Python and Django | A2 (Python 3.12) and A8 (ULIDs) deferred to after NSW (round 116); A2 lands first in step 2. Django 5.2 LTS after NSW (rounds 34, 80), before the Lambda image (maintainer, 2026-12-06; Q5), which now puts it in step 2 rather than 3b. |
| Alarms | After NSW (round 155): publish lag, a Sentry rule on write-route 5xx spikes, the budget and cost-anomaly alerts by email only, managed by Terraform (SM5), and part C's alarms (doc 23 C20), including two for the stall queue. Email bounce and complaint alarms come later (SM7). |
| Small items | Doc 15 §13 lists each item in §7.1, with its round. |
| Old API routes | `polling_places/search/` keeps working, on the VM first, then from the published files. `lookup/`, `nearby/` and `stall_lookup/` stay retired, and `export/` goes (maintainer, 2026-12-31; Q14). |
| What needs the database | On the public side, only editing a stall and opting out. Anyone can view anything or submit a stall without it (maintainer, 2026-12-31). |

**All of §9 is answered** (Q8-Q9 on 2026-12-20: email to SES at the start of step 1, Discord through EventBridge; Q10-Q11 on 2026-12-23: the freeze from the day the election is called, and the health check on the admin host; Q12-Q14 on 2026-12-31). The new order in §6 is agreed (maintainer, 2026-12-31).

## 5. Workstreams and dependencies

| # | Workstream | Needs | Before the next federal election? |
|---|---|---|---|
| SM | Small post-NSW items (§7.1) | none | SM1-SM15 (except SM4) first, by agreement; SM4 and SM16-SM24 are nice-to-haves, considered last (maintainer, 2026-12-24 and 2026-12-31) |
| Z | Zero direct public reliance on the VM: A2, A8, part C (doc 23), Z items | Step 1's SM items; VP1-VP2; UP1; AD1-AD2; JB10, JB14 | **Must** (round 95) |
| DB | Database hosting and the move runbook | Inputs; VP1 before DB6 | **Must** (round 95) |
| UP | Django 5.2; a faster GeoJSON build if needed | A2 | **Must**, in step 2 before AD2 (Q5) |
| VP | VPC foundation and the IPv6 test | none | **Must**; first of all, in step 0 (maintainer, 2026-12-31) |
| JB | The jobs and map images functions: Discord, migrations and queued stalls in step 2; the publish trigger, reminder emails, loads and map images in step 3c | VP, AD2 | **Must** (Q2) |
| AD | The shared Lambda image (step 2); the admin function and retiring the VM, Terraform imports (step 3c) | VP; Z and JB for step 3c | **Must** (Q2) |
| LS | Map and points load speed (round 99) | SM15 (Playwright) and SM17 (contract) help | No; last |
| EM | Mailgun to SES (Q8-Q9) | none | Yes; first in step 1 |
| DR | Rehearsals and drills (§8) | DB, Z | DR1-DR4, **must** |

```mermaid
flowchart LR
  VP["Step 0: VP1 private network,<br/>VP2 IPv6 test"] --> SM["Step 1: EM1-EM4 SES,<br/>SM small items, SM5 alarms"]
  SM --> G["Step 2, groundwork:<br/>A2, A8, UP1 Django 5.2,<br/>AD1-AD2 image, JB14 Discord,<br/>JB10 jobs function"]
  G --> C["Step 2, part C (doc 23):<br/>public function, Z2, Z3"]
  DB1["Step 0b: DB1-DB3, DB5<br/>EC2 to the Pi"] --> C
  C -. order .-> DB6["Step 3a: DR3 sizing,<br/>DB6 managed database, DB7, DR2"]
  VP --> DB6
  DB1 --> DB6
  DB6 -. order .-> JB4["Step 3c: JB1, JB2, JB4<br/>map images"]
  G --> JB4
  JB4 --> JB5["JB5 publish trigger"]
  G --> JB8["JB6-JB8 loads"]
  G --> JB12["JB9, JB12<br/>reminder emails"]
  JB5 --> JB13["JB13 remove Redis and RQ"]
  JB8 --> JB13
  G --> AD["AD3-AD9 admin function"]
  JB5 --> AD
  JB8 --> AD
  C --> AD10["AD10-AD11 retire the VM"]
  AD --> AD10
  JB13 --> AD10
  JB12 --> AD10
  AD10 --> DR4["AD12 polling-day guide,<br/>DR4 federal dress rehearsal"]
  DR4 --> GATE{{"Ready for the next federal election"}}
  DB6 --> GATE
  GATE -. order .-> LATER["Step 4: SM4, SM16-SM24,<br/>then LS load speed"]
```

Solid arrows are hard dependencies. Dotted ones are the maintainer's order (§3), not a dependency.

## 6. Sequence

Relative sizes, at about 3-5 reviews a week (round 112). Each step starts when the one before it is done.

| Step | Work | Rough size |
|---|---|---|
| **0. NSW review week** (the week after polling day) | Post-NSW review (doc 20 M14). The maintainer answers §9. First issue batch created. DB1 inputs sent. **Then VP1 and VP2, the IPv6 test, before any other post-NSW work (maintainer, 2026-12-31):** if the Lambdas can't reach what they need, find out before building on it. | 1-2 weeks |
| **0b. First Pi move** (right after NSW, once stats are final; alongside step 1, mostly the maintainer's time) | DB2, DB3 (the runbook, one PR), DB5: production EC2 → Pi, timed, as the first rehearsal (Q6). | 1 PR plus the maintainer's console time |
| **1. Small block (§7.1)** | First EM1-EM4, Mailgun to SES (§7.9; production access requested in step 0). Then SM1-SM15 except SM4: guardrails and alarms, clean-up, and the Playwright tests. The nice-to-haves (SM4, SM16-SM24) wait for step 4, so they don't delay the must-dos. JB3 (the Mapbox application) goes in at the next May or November review round. | About 4 weeks (about 2 + 1 + 1) |
| **2. The public site without the VM (§7.2)** | **Groundwork first:** A2, A8, UP1 (Django 5.2), AD1 and AD2 (the Lambda image), JB14 (Discord) and JB10 (the jobs function, with migrations and AD6). **Then part C** in doc 23's order, with Z2 before `backend.` goes, and Z3 as the final check. Doc 23 suggests going live when no election is accepting submissions. | About 7-11 weeks (7 groundwork items, UP1 being 2-3 weeks on its own; doc 23's 15 issues; Z2 and Z3) |
| **3a. Database hosting (§7.3)** | DR3 (sets the size), DB6 (then VP2's check against it), DB7; UP2 if NSW's timings need it. Then DR2 on staging. | About 3-4 weeks of reviews, plus the maintainer's rehearsal time |
| **3b.** | Moved into step 2. | |
| **3c. Retire the VM (§7.6-§7.7)** | The rest of JB (map images, then the publish trigger, loads and reminder emails), then the admin function, then AD10. Last, AD12 (the polling-day guide) and DR4 (the federal dress rehearsal), on the setup that will run the election (maintainer, 2026-12-31). The admin host never moves during a campaign. | About 9-12 weeks |
| **Gate: ready for the next federal election** | The list below. | |
| **4. Last** | Nice-to-haves, each considered once everything above is done: SM4 and SM16-SM24 (§7.1), then LS load speed (§7.8). | About 11 weeks if all are done (about 7 + 4) |

**In all,** steps 1-3c are roughly 23-31 weeks of reviews after the review week (about 4 + 7-11 + 3-4 + 9-12), so about late September to November 2027. That's a few weeks less than the earlier plan (26-35), because nothing is built twice.

**While both run** (from step 2 until AD10), a release updates the VM and the functions from the same code. Migrations run first, through the long jobs function, and the VM's own `migrate` at start-up finds nothing to do.

**When the next federal election is called:** a code freeze from that day, fixes only, with loading and publishing fixes exempt (Q10), DB8 (the move to the managed database before the loader runs), and the polling-day change freeze as for NSW (round 37). After it: DB9 (back to the Pi once stats are final; destroy the managed database). If it's called before the gate, the NSW baseline (Django through `backend.`) still works, Z and DB jump the queue, and the VM chain pauses at a stable point: the admin host doesn't move during the campaign, so the VM serves that election.

**Gate: ready for the next federal election:**
- zero public reliance done: part C live on production (doc 23 C25 and C28), with its alarms, and Z3's check passed;
- A2 on staging and production;
- the move runbook rehearsed in both directions (DB5, DB7) and the managed database sized from DR3;
- the failure drill (DR2) and the federal dress rehearsal (DR4) done on staging, and the runbooks fixed;
- the VM retired (AD10), with admin, publishing, loads, map images and reminder emails running without it (Q2);
- the election runbook updated for the database move, part C and the serverless admin.

## 7. Issue-sized items

One line each. Sizes: **S** under a day of agent work plus a short review; **M** a few days; **L** a week or more, or several PRs. "Maintainer" marks console, home-network or account steps agents can't do (round 119).

### 7.1 SM. Small post-NSW items (SM4 and SM16-SM24 in step 4, the rest in step 1)

**Guardrails and alarms**
- **SM1 (S, maintainer):** protect the `staging` branch (round 119).
- **SM2 (S, maintainer):** a Sentry alert rule on write-route 5xx spikes (round 155).
- **SM3 (S, maintainer):** rotate the VM's IAM keys (round 150).
- **SM5 (S):** the alarm path to Discord, with **no Lambda** (maintainer, 2026-12-23; replaces round 87's SNS → Lambda). It builds the **Discord API destination** (an EventBridge connection whose dummy key EventBridge keeps in Secrets Manager; the webhook URL is the destination's endpoint, in plain text in its settings and in Terraform state, so the state is treated as secret) that JB14 later reuses (Q8). One destination posts to one URL: if the stall pings (`DISCORD_WEBHOOK_URL_PENDING_STALLS_BOT`) and the alarms use different channels, JB14 adds a second destination. **No dead-letter queue** (maintainer, 2026-12-23): EventBridge retries for up to 24 hours, and a queue nobody reads can't alert through the path that failed. Then:
  - **CloudWatch alarms:** an EventBridge rule matches "CloudWatch Alarm State Change" into `ALARM` and posts a short message through an input transformer (alarm name, reason, time). Doc 23's C20 alarms use it with no extra wiring.
  - **Two alarms for the stall queue** (maintainer, 2027-01-02): a stall in the dead-letter queue, and a stall waiting over about 20 minutes. About 40 lines of Terraform.
  - **The ops dashboard shows the same things,** so there's one place to look: stalls waiting, the age of the oldest, failed stalls, and any active alarm. It uses a read-only AWS login on the laptop. Built with the queue (doc 23 C3).
  - **The budget and cost alerts go into Terraform** by importing the ones already set up by hand. The email address is a private setting, because the repo is public.
  - **They stay email only** (maintainer, 2026-12-23; drops round 155's budget-to-Discord forwarder). AWS Budgets can't publish to EventBridge (only email and SNS; its only EventBridge events are CloudTrail API calls), and Cost Anomaly Detection's events arrive only in us-east-1, which would need a second-region provider, a forwarding rule and a role.
  Checked 2026-12-23 against the AWS docs ([Budgets events](https://docs.aws.amazon.com/eventbridge/latest/ref/events-ref-budgets.html), [Cost Anomaly Detection with EventBridge](https://docs.aws.amazon.com/cost-management/latest/userguide/cad-eventbridge.html)).
- **SM6 (S):** the scheduled stale sweep with a publish-lag alert (rounds 21, 155): a VM cron command every minute re-queues any election whose `published_version` has lagged `data_version` for over 2 minutes and posts to Discord. JB5 moves the same command to the jobs function.
- **SM7 (S), later, nice to have** (maintainer, 2027-01-02): bounce and complaint alarms (round 65): two CloudWatch alarms on SES's own account-level `Reputation.BounceRate` and `Reputation.ComplaintRate` metrics, posted to Discord by SM5's rule (maintainer, 2026-12-23). No code. After EM1.
- **SM8 (S):** rotate and compress the VM's nginx logs (round 61), copying rotated files to the log bucket (they're kept forever, doc 15 §7.5).
- **SM9 (S):** security headers at the CDN for the public site: Content-Security-Policy report-only (allowing Google Analytics, Cloudflare Web Analytics, Mapbox and Sentry; part C's writes are same-origin, doc 23), HSTS and the rest (doc 15 §13). Recommended in the static-site module, so admin gets it later.
- **SM10 (M):** the failure drill on staging (round 103) on the NSW baseline: stop staging's Django, then its database, then the Pi; check reads and embeds keep working, the health check alerts, and the polling-day runbook's "Django or the database down" steps work. Repeated with part C as DR2.

**Clean-up**
- **SM11 (M):** delete `admin/`, `public/`, `admin-legacy/`, `public-legacy/` and other dead folders, with their CI and Dependabot entries (round 72).
- **SM12 (S):** Dependabot triage once the legacy folders are gone (doc 15 §13).
- **SM13 (S):** Dependabot auto-merge only with the safe `on: pull_request` pattern, if wanted (round 114). Dependabot already keeps GitHub Actions current, and there's no Dependabot for Terraform (maintainer, 2026-12-06, superseding round 152; doc 20).
- **SM14 (S):** enforce the CSP after a clean report-only period (SM9).

**Tests**
- **SM15 (M):** Playwright automation for the read path (round 112), run against staging after each deploy.

**Nice-to-haves, considered in step 4 (maintainer, 2026-12-24 and 2026-12-31)**
- **SM4 (S):** the "pause submissions" switch: a pre-made, disabled Cloudflare rule in `infra/cloudflare` that blocks the write routes with a friendly message (round 110), for a spam flood or a bad bug. Until then, the maintainer makes the rule by hand if it's ever needed. Database moves don't use it (DB3).
- **SM16 (M):** the accessibility check (round 82), with fixes as separate small PRs.
- **SM17 (M):** the generated file-shape contract (round 127): Python models (for example pydantic) generating the site's TypeScript types for the published files.
- **SM18 (M):** email events per stall in admin (doc 15 §13), from EM3's SES event table.
- **SM19 (M):** the documented open-data feed (doc 15 §13): document the published files as a supported feed.
- **SM20 (M):** how open tabs and embeds pick up new data (reload-only for NSW; doc 15 §13), for example re-reading `elections.json` on focus.
- **SM21 (M):** OpenFreeMap as a fallback base map (round 100, doc 17).
- **SM22 (M):** offline support: a service worker caching the app shell and the last points file (doc 15 §13).
- **SM23 (L):** content-hashed card files with stable chunks (rounds 83, 131).
- **SM24 (M, then L):** the per-election share card, then electorate map images. Both need the Pillow renderer (JB1-JB2); electorate images also need current boundaries (doc 11). Last of these (maintainer, 2026-12-31).

### 7.2 Z. Zero direct public reliance on the VM

**Definition of done:** no request from the public site, an embed, a link in a public email or an external API user reaches Django on the VM. All of it is done in step 2, by the public function (doc 23; checked by Z3).

**Before step 2 is done,** submits, edits, opt-outs and the old booth search all fail if the VM or the database is down. **After it,** the VM doesn't matter to the public site, and if the database is down only edits and opt-outs fail (maintainer, 2026-12-31).

**Audit of `claude/nsw-trial`: what still reaches the VM after NSW**

| Public request | After NSW | Removed by |
|---|---|---|
| Stall submit, `POST /api/0.1/stalls/` | `backend.` → Django | The public function, without the database (doc 23 C10, C18) |
| The edit page loading a stall, `GET /api/0.1/stalls/{id}/` | `backend.` → Django | The public function (C8, C11, C19) |
| Edit, `…/update_and_resubmit/` | `backend.` → Django | The public function (C8, C11, C18) |
| Opt-out links in emails, `/api/0.1/mail/opt_out/` | CloudFront → `backend.` → Django (#4797) | The public function, with new links and an `/opt-out/{ulid}` page (C11, C19). Links already sent stop working at C28 |
| Edit links already emailed | The site's edit page, then the `GET` above | They break when `backend.` goes (C28; doc 15 §6.4, accepted) |
| The old booth search, `/api/0.1/polling_places/search/`, from external API users | CloudFront → `backend.` → Django (Q14) | The public function, from the published files (C29) |
| Map images and `og:image` (`/api/0.1/map_image/…`, `current_map_image/`) | S3, through the CloudFront Function's keys (A24) | Nothing to do: no request reaches the VM |
| Compat copies, stats, election lists, the embed (an iframe of the site) | S3 | Nothing to do |
| The health check, `backend.`'s `/api/0.1/health/` | Cronitor, not the public; but it uses `backend.` | Moved before `backend.` goes (Z2) |
| The Mailgun webhook | Mailgun → the admin host, not public | Not in scope (email) |

**Still on the VM indirectly, and acceptable for this milestone:** publishing and its freshness (RQ), map images (Selenium), loads, approval emails, the reminder emails, and admin. If the VM is down, the public site keeps working, new stalls are still saved, and the map catches up when it's back.

**Items:**
- **Z1:** A2 (Python 3.12, M) and A8 (stall ULIDs), then the groundwork (UP1, AD1, AD2, JB14, JB10), then part C in doc 23's order.
- **Z2 (S):** move the health check off `backend.` before doc 23's C28 removes it: serve `/api/0.1/health/` on the admin host and repoint the Cronitor check (Q11, decided).
- **Z3 (S):** the zero-reliance check, after doc 23's C28: the production build names no `backend.` URL; a staging run with the VM stopped passes every public flow (map, cards, permalinks, embed, submit, edit, opt out, search by name); a week of the VM's nginx logs shows no public requests.
- **Z4:** merged into Z3 (2026-12-31), now that part C has one stage.

### 7.3 DB. Database hosting
- **DB1 (S, maintainer):** send inputs §7 (Federal 2025 peak CPU, credits, connections, database size) and §13 (`ssl` on production and the Pi); confirm the VM has a stable IPv6 address (round 93 assumes it).
- **DB2 (S, maintainer):** prepare the Pi's Postgres: the same or newer Postgres and PostGIS major versions as production, `ssl = on`, the router rule and `pg_hba.conf` allowing only the VM's IPv6 address and the laptop ops dashboard (which reads Postgres, round 160), backups confirmed. **IPv6 through Docker:** Docker containers have no IPv6 by default and no compose file enables it, so turn on IPv6 for the VM's Django containers (or the VM can't reach the Pi); and on the Pi, **Postgres stays in Docker with host networking** (`network_mode: host`; maintainer, 2026-12-23). With a default IPv4-only bridge network, Docker maps the host's IPv6 ports to the container through its userland proxy, so Postgres would see the Docker gateway, not the caller, and `pg_hba.conf`'s allowlist would match nothing. Host networking has no NAT and no userland proxy, so Postgres sees real addresses. It also lets the Pi's own firewall (ufw or nftables) work as a second filter behind the router rule, because Docker-published ports bypass ufw and host networking publishes none. With it, `ports:` is ignored: set `listen_addresses` in `postgresql.conf` to the Pi's public IPv6 address and localhost, and anything else in the same compose file (backups) connects through localhost, not the service name. ([Docker: port publishing](https://github.com/docker/docs/blob/main/content/manuals/engine/network/port-publishing.md), [host network](https://github.com/docker/docs/blob/main/content/manuals/engine/network/drivers/host.md), [Docker and ufw](https://github.com/docker/docs/blob/main/content/manuals/engine/network/packet-filtering-firewalls.md), checked 2026-12-23.) **Test before DB5:** run Docker's `traefik/whoami` test container on the Pi with host networking on a spare port, open that port briefly in the router and the Pi's firewall, and connect to it from inside the VM's Django container and from one other outside IPv6 host; each must report its own IPv6 address, not a Docker gateway. Then close the port, and repeat the check against Postgres itself with `SELECT inet_client_addr();` from the VM's container. The later rule for the VPC's range (VP2; accepted by the maintainer, 2026-12-23) exposes the home Postgres to the internet: allow only the VPC's IPv6 `/56`, TLS required, `scram-sha-256`, least-privilege roles, Postgres kept patched.
- **DB3 (M):** `docs/runbooks/database-move.md`, both directions: stop writes (DB4), dump, restore, check row counts and `publish_status`, switch the database address, resume; timings recorded. The rollback is pointing the address back at the untouched source.
- **DB4:** merged into DB3 (maintainer, 2026-12-31). Writes stop by stopping what writes, not with a Cloudflare rule:
  - **On the VM:** stop Django and the RQ workers.
  - **Admin function:** set its reserved concurrency to 0. Admin is down for the move, so warn admins.
  - **Jobs function:** pause the queue's trigger and the schedules, then set its reserved concurrency to 0.
  - **Public function: leave it running,** so people can still submit and search. Stop its database login on the old database instead (one SQL command), so edits and opt-outs show "try later". New stalls wait on the queue (14 days' retention).

  The map stays up throughout. Before part C, new stalls fail during a move too, so move when no election is accepting them.
- **DB5 (M, maintainer):** rehearsal 1, production EC2 → Pi (after DB2's IPv6 checks pass from inside the VM's containers), right after NSW once stats are final (Q6), timed; fix the runbook.
- **DB6 (M):** the RDS instance in Terraform (`db.t4g.small` to start; Q1): PostGIS, TLS enforced, a security group allowing the VM, the Pi for moves and the ops dashboard by IPv6 address, and later the VPC Lambdas by their security group, automated backups, created and destroyed by PR around each election.
- **DB7 (M, maintainer):** rehearsal 2, Pi → the managed database, timed, then destroyed.
- **DB8 (S, maintainer):** the federal move, Pi → managed, before the federal loader runs.
- **DB9 (S, maintainer):** the move back a few weeks after polling day, once stats are final; destroy the managed database.
- **DB10 (S, maintainer):** switch off the shared database EC2 once Mapa's database has also moved (round 88, corrected in round 120), coordinated with Mapa's repo.

### 7.4 UP. Upgrades and publishing speed
- **UP1 (L):** Django 5.2 LTS and the bumps it needs; rename `filter_class` to `filterset_class` where touched (doc 15 §6.3a). In step 2, after A2 and before AD2 (Q5).
- **UP2 (M, only if needed):** a faster GeoJSON build (doc 15 §13), if NSW's publish timings project a federal build over the 5-15 s target (doc 13 §6: SQL or incremental). Before the next federal election if needed.

### 7.5 VP. VPC foundation (Mapa's pattern)
- **VP1 (M):** a dual-stack VPC with no NAT gateway, IPv6 subnets, an **egress-only internet gateway** (free; without it nothing in the VPC reaches SES, EventBridge or the Pi) with a `::/0` route, and a free gateway endpoint for S3, in Terraform (doc 15 §7.2). VPC Lambdas set **IPv6 outbound on** (`ipv6_allowed_for_dual_stack`). The database's access is a security group inside the VPC. Required before DB6: the RDS instance lives in it (Q1).
- **VP2 (S):** a pathfinder Lambda in the VPC that reaches Postgres on the Pi over IPv6 with TLS, and the AWS dual-stack endpoints, in step 0, before any other post-NSW work (maintainer, 2026-12-31) (doc 16 §3.1 checked AAAA records, not working paths). It tests with the real SDK clients and Django's timeouts (Python can try IPv4 addresses first and hang until a timeout), and also connects to **Sentry's ingest host (the exact one in the DSN), Google's login endpoints (AD7) and Google's geocoder (`maps.googleapis.com`, which the polling place loader can use)** over IPv6. DNS checked 2026-12-23: all have AAAA records (Sentry's `o<org>.ingest.sentry.io` and its `.us.`/`.de.` forms; Google's `accounts.google.com`, `oauth2.googleapis.com`, `www.googleapis.com`; and `maps.googleapis.com`, checked 2027-01-02), so names resolve, but no real connection has been made from a Lambda yet. With Turnstile (below), those are the VPC code's only outbound hosts besides AWS (checked in the Django code on `claude/nsw-trial`): logins use only Google (Microsoft login is removed in #4758), the Twitter and Facebook settings are unused, Mailgun and Discord are replaced by SES and EventBridge (Q8), and Selenium's `webdriver.py` goes with JB4. **The Pi part** uses an empty, throwaway Postgres container (no real data) with DB2's host networking, TLS and allowlist, opened only to the VPC's IPv6 range and closed again afterwards. The managed database is in the same VPC, so its check waits for DB6. **Pass:** every host above, SES, EventBridge, SQS, SSM and the Pi's Postgres answer over IPv6, from Django's own libraries and repeatedly, not once. **If one fails:** see the risk in §8 before starting anything else. Also test Turnstile's `challenges.cloudflare.com` (has AAAA records, checked 2026-12-24): the public function (doc 23 C10, C11) calls it from the VPC.

### 7.6 JB. The jobs and map images functions
JB14 and JB10 are in step 2; the rest are in step 3c.
- **JB1 (M):** port `getIconForNoms()` and `getDetailedIconsForNoms()` to Python, with a shared fixture test against the TypeScript (doc 14 §5).
- **JB2 (M):** the Pillow renderer: a cached basemap, icons from the published points file, a golden-image test (doc 14 §3, round 86).
- **JB3 (S, maintainer):** apply to Mapbox's non-profit programme (reviews in May and November; doc 14 §4); doc 14's fallbacks if refused.
- **JB4 (M):** the map images function: the shared image outside the VPC, started by the jobs function after each publish, writing A24's keys. Remove Selenium, Firefox, geckodriver, the screenshot job and the staging Access-cookie handling. Until JB5, the RQ publish on the VM starts it. **Retries:** keep Lambda's built-in two for background calls, about 1 and 2 minutes apart ([AWS](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html)), and set it in Terraform. Two is the most Lambda allows, so it's three tries in all, one fewer than NSW's (round 164).
- **JB5 (L):** the publish queue (maintainer, 2027-01-02, round 163). `queue_election_publish()` puts a message on an **SQS FIFO queue**, and the jobs function runs `publish_election()`. SM6's one-minute check moves to an EventBridge schedule, for anything missed. It replaces about 400 lines of Redis code that stop duplicate publishes:
  - **One publish at a time,** by giving every message the same group. Different elections wait for each other, as they do today.
  - **Up to 10 messages at once, each election published once.** So approving six stalls quickly means one or two publishes, not six. A publish with nothing new to write skips itself.
  - **Every message gets its own deduplication ID.** SQS's built-in version drops anything repeated within 5 minutes, which would lose real changes.
  - **A publish that fails steps out of the line** (maintainer, 2027-01-02, round 178). On a FIFO queue a failing message holds up everything behind it ([AWS](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-scaling.html)), so the code records the error, sends it to Sentry and finishes normally, and the next election publishes. SM6's check puts the failed one back in the line.
  - **It's tried three more times, as today, then stops,** with one Discord message saying which election. The next change to that election, or Republish in admin, starts again with a fresh count.
  - **The count is a column on the election,** added to when a try starts and cleared when one works, so a publish that AWS kills partway counts too. For those, the queue moves the message aside after two tries, into a dead-letter queue nobody needs to read.
- **JB16 (S), with JB5:** a **"Republish all elections" button in admin** (maintainer, 2027-01-02, round 177), replacing the `republish_all` command, which needs the VM. It calls `queue_election_publish()` for every election, current ones first. It asks to confirm, and warns that publishes run one at a time, so new stalls may wait behind it. SM6's check mustn't send a Discord alert for elections that are only waiting their turn.
- **JB6 (L):** the `Import` model (doc 13 §4.6): upload, process, review, approve, apply, with progress in the row. No S3 upload: the file goes in the row (round 175). **The maintainer will rethink this step** when loading is redesigned with review and approval. **Its first step, the loads table, is built before JB8** (round 163).
- **JB7 (S, maintainer and agent):** measure a federal load: inputs §12's timings plus a `synthetic_federal` load on staging.
- **JB8 (M):** loads in the long jobs function (Q3), started directly by admin, with the loads table and its safeguards (doc 13 §4.6). The uploaded file is in the load's row, and wiped when the load finishes (round 175). Each stage shows live, saved over a second database connection (round 176). AWS's automatic retries are set to 0. If JB7's federal load nears 30 minutes, split the load into parts.
- **JB9 (S):** turn `cron.py` into a non-interactive management command with `--json` (AGENTS.md).
- **JB10 (M), in step 2:** the jobs and long jobs functions (round 163): the shared image in the VPC, a fixed list of job names and no public address. Jobs has a 1-minute limit and reserved concurrency of about 5; long jobs has a 30-minute limit and no automatic retries. The first job is **migrations** (AD6), started by the release workflow through its OIDC role; the release waits and fails if they fail. Doc 23's C15 adds saving queued stalls.
- **JB11:** dropped (maintainer, 2026-12-31): the "Run command" workflow.
- **JB12 (S):** EventBridge schedules that start JB9's command and SM6's check in the jobs function; remove crond. **Turn off Lambda's automatic retries for reminder emails:** it runs a failed scheduled job twice more by default, so some people could get the same reminder again.
- **JB13 (M):** remove Redis, the RQ workers, rq-dashboard, `django-rq`, their env vars, containers, CI services and entrypoint waits (doc 13 §5 step 6), once JB4, JB5 and JB8 are live.
- **A queue page in admin (parked, maintainer, 2027-01-02; to design before JB13):** once rq-dashboard goes, nothing shows all the jobs in one place. The maintainer wants something like it in admin: what's waiting, running and recently failed, for publishes, polling place loads, map images, reminder emails and stalls. It isn't a job for the ops dashboard, which is for election day.
- **JB14 (S), in step 2:** Discord for code in the VPC (Q8), before the jobs function, which pings through it: Django's `discord.py` calls `PutEvents` over EventBridge's dual-stack endpoint, and a rule posts the event's `detail` unchanged through SM5's Discord API destination. Terraform plus a small change to the helper. Email needs nothing here: it already goes to SES (EM).
- **JB15:** merged into doc 23's C15 (2026-12-31): the jobs function saves queued stalls from the start.

### 7.7 AD. The shared image, admin, and retiring the VM
AD1, AD2 and AD6 are in step 2; the rest are in step 3c.
- **AD1 (M), in step 2:** Django settings for Lambda: logs to stdout, a read-only filesystem, host handling behind CloudFront, dual-stack AWS endpoints, and settings per function, so each reads only its own secrets (doc 16 §2, §5). WhiteNoise for admin's static files comes with AD3.
- **AD2 (M), in step 2:** the one Lambda image all five functions run, built in CI and kept in ECR (round 79), with GDAL/GEOS; the Lambda Web Adapter for the public and admin functions is recommended (doc 16 row 14). **Measure how long a first request takes** (maintainer, 2026-12-31). If it's slow, try the free fixes first: load less at start-up, a smaller image, more memory. The function's start-up must not need the database.
- **AD3 (M):** the admin function in the VPC with reserved concurrency of about 10, on a function URL behind CloudFront with the Cloudflare secret header and no OAC (Q4). It follows the public function's pattern (doc 23 C8).
- **AD4 (M):** the admin SPA on S3 and CloudFront through the static-site module, with `/api/*` on the same host so cookies and CSRF are unchanged (doc 16 §2).
- **AD5 (S):** check the federal CSV export against Lambda's limits (AWS Lambda quotas: 6 MB each for a buffered request and response, about 4.5 MB effective for base64 binaries; streamed responses up to 200 MB, the first 6 MB uncapped, then 2 MB/s); for big files, write to S3 and redirect to a signed link (Q4).
- **AD6:** merged into JB10: migrations run in the long jobs function, and the release waits for them.
- **AD7 (S):** login callbacks (Google) on the new admin origin, checked on staging.
- **AD8 (M):** staging admin on Lambda against staging's database on the Pi; the admin-host flip rehearsed and timed on staging (DR5).
- **AD9 (S):** flip the production admin host, never during a campaign (Q2); the VM stays up a week as the fallback.
- **AD10 (M):** retire the VM, after doc 23's C28, Z3 and a week of admin on Lambda (AD9): copy its remaining nginx logs to the log bucket; remove its nginx config, deploy workflows and IAM user; destroy the droplet.
- **AD11 (S):** import Cloudflare's remaining settings into Terraform (Q7). The VM and the database EC2 aren't imported.
- **AD12 (S):** rewrite the NSW guide, `docs/runbooks/polling-day.md`, for the setup without the VM (maintainer, 2026-12-31), as one short page: what you see (the map isn't updating, stalls aren't arriving, admin is down, the database is down), where to look (Sentry, then links straight to each function's CloudWatch logs), and what to do. **It's written for how the maintainer works:** read the logs, fix the bug and release it the normal way. No step needs a Django command; anything else is a button in admin or the AWS console. Before DR4.

### 7.8 LS. Map and points load speed (round 99, last)
- **LS1 (M):** set the target and the measurement: the layout harness from git history (`0fd881b2`) plus real-user Web Vitals.
- **LS2 (M):** the JavaScript bundle: route splitting, a smaller vendor chunk, brotli-11.
- **LS3 (M):** the points file: preload, short keys, slimmer fields.
- **LS4 (S):** the base map: don't wait for it, bundle the style, preconnect.
- **LS5 (S):** fewer round trips before the first draw.
- **LS6 (S):** a performance budget in CI.
- Card-loading refinements only if measured to help (round 133).

### 7.9 EM. Mailgun to SES (first in step 1)
**Decided (maintainer, 2026-12-20; §9 Q8-Q9):** email moves to SES at the start of step 1, so SM7, SM18 and part C are built on it and nothing is built twice. This restores doc 15 §6.5 and round 85's plan. SES is dual-stack, so VPC code calls it directly. Request SES production access in step 0 (the NSW review week), since approval takes a few days.
- **EM1 (S):** the SES identity, DKIM, SPF and DMARC records and a configuration set in Terraform, with **Virtual Deliverability Manager on** (per-message search over the last 30 days with each message's events and the receiving server's response; US$0.07 per 1,000 emails). It replaces Mailgun's log screen; it isn't a permanent record.
- **EM2 (M):** sending through the one `send()` function, with `ses:SendEmail` granted to the VM's IAM user (and staging's), keeping the staging allowlist and timeouts (round 85), and the notifier.
- **EM3 (M):** the event log replacing `MailgunEvents`: the configuration set publishes every event type (send, delivery, bounce, complaint, open, reject, delivery delay, subscription) to EventBridge, and they land in our own table, **kept forever, as `MailgunEvents` is today** (maintainer, 2026-12-20). **Click tracking is off** (maintainer, 2026-12-23): it would rewrite every link through SES's redirect, passing the edit and opt-out links' fragment secrets (round 65) through AWS, so clicks aren't published. **The route in** (maintainer, 2026-12-23): an EventBridge rule posts each SES event through an API destination to a Django webhook on the admin host, which checks the connection's secret header (a real key here, in SSM for Django). It replaces the Mailgun webhook, reuses SM5's pattern, and works unchanged after admin moves to Lambda. **The ops dashboard reads its SES numbers from this table** (maintainer, 2026-12-23), as it reads Postgres today, replacing its Mailgun pull. Old `MailgunEvents` rows stay. **No dead-letter queue** (maintainer, 2026-12-31): if Django or the database is down for more than 24 hours, EventBridge gives up and those events never reach our table. Accepted: almost no email is sent between elections, the health check reports the outage, the bounce and complaint alarms (SM7) don't use this route, and SES keeps its own copy for 30 days.
- **EM4 (S):** retire the Mailgun webhook and the Mailgun key, once EM2 has run through a submission cycle on staging.

## 8. Risks, rehearsals and drills

| Risk | Signal | Fallback |
|---|---|---|
| An election is called before the gate | An announcement while steps 1-3a are under way | The NSW baseline (Django through `backend.`) still works; Z and DB jump the queue (§6) |
| The first request to a function after a quiet spell is slow | AD2's measurement; DR4 | Free fixes first (AD2). Provisioned concurrency only if it's really poor (Q13) |
| A burst of searches uses up the public function's copies, so submits are refused | DR3; "too many requests" errors in Sentry | Raise its concurrency, or let CloudFront keep search answers for a few minutes |
| A database move loses or corrupts data | Row counts or `publish_status` differ after restore | The source is untouched until checks pass; point `DB_HOST` back |
| Postgres or PostGIS versions differ between the EC2, the Pi and the managed service | DB2's version check | Restore into the same or a newer major version; upgrade the Pi first |
| The managed database is too small | DR3 | Resize (hourly billing); round 103 already questioned 2 GB |
| RDS goes over the AWS account's US$20 budget | About US$40 a month at 2 GB (Q1) against doc 15 §2's budget | Raise the budget for election months |
| IPv6 from the VPC doesn't work end to end | VP2 fails, in step 0 | **No NAT gateway, not even for election periods** (about US$47 a month; maintainer, 2026-12-31). An HTTPS service that fails is reached the way Discord is, through something AWS runs outside the VPC: EventBridge for one-way messages, or a small relay Lambda outside the VPC when Django needs an answer (invoked over Lambda's dual-stack endpoint). If the Pi can't be reached, there's no simple relay: stop and rethink the off-season database before starting step 3c; the VM can still use the Pi meanwhile |
| The home IPv6 prefix changes | The Pi unreachable from the VM | Update `DB_HOST` and allowlists; off-season outages are acceptable (round 91) |
| The federal election is called during step 3c | An announcement before AD10 | Pause at a stable point; the admin host doesn't move during the campaign, so the VM serves that election (against Q2), then the chain resumes |
| Django 5.2 regressions | CI or staging failures | It lands well away from any election, with staging checks first |
| The loader doesn't fit Lambda's 30-minute cap | JB7 | Fargate, or keep the loader on the VM until it's retired |
| Mapbox's non-profit support isn't granted | The May or November review | Doc 14's self-hosted or hosted basemap fallbacks |
| Losing the VM's nginx logs | AD10's checklist | SM8 copies them as they rotate |

**Rehearsals and drills:**
- **DR1, database moves:** DB5 (EC2 → Pi) and DB7 (Pi → managed), each timed, the runbook fixed after each. The federal move (DB8) is the third run.
- **DR2, failure drill with part C on staging** (round 103, after SM10): stop staging's VM Django, then its database: reads and the old booth search keep serving, submissions queue, the edit and opt-out pages say to try later, the alarms and the health check fire in Discord, and everything catches up when it's back (waiting stalls within a few minutes). Repeat with the Pi offline.
- **DR3, sizing load test:** a federal-size load on a temporary production-sized clone with synthetic data (rounds 104, 140), in its own throwaway managed database of the chosen tier. Sets DB6's size and the public function's reserved concurrency, with searches and submits at once.
- **DR4, federal dress rehearsal on staging:** as NSW's M11: a `synthetic_federal` load, publishing under load, the runbooks used and fixed. **After the VM is retired (AD10) and with AD12's guide** (maintainer, 2026-12-31; it was in step 3a), so it tests the setup that will run the election. Break a few things on purpose (publishing, ingest, admin, the database) and fix each one using only the guide.
- **DR5, admin flip rehearsal on staging** (with AD8), before production.

## 9. Questions for the maintainer

1. **RDS or DigitalOcean Managed PostgreSQL?** **Answered (maintainer, 2026-12-06): RDS, `db.t4g.small` to start, sized from DB1's inputs.** The reasoning as put: RDS, because it's the only one the no-NAT VPC Lambdas can reach once the VM is retired. DigitalOcean managed databases can't take IPv6 trusted-source rules (["You currently cannot add IPv6 rules to a database cluster's trusted sources"](https://docs.digitalocean.com/products/databases/postgresql/details/limits/), checked 18 Nov 2026; also [the securing guide](https://docs.digitalocean.com/products/databases/postgresql/how-to/secure/); the same for all their engines). The Lambdas egress over IPv6 only, so with DigitalOcean the options would be a NAT gateway (about US$47 a month, ruled out in doc 15 §14), Lambdas outside the VPC with the database open to `0.0.0.0/0` (password and TLS only), or a relay Droplet (a VM again). While the VM exists, DigitalOcean works fine: allowlist the Droplet. Both have official Terraform providers, both support PostGIS, and DigitalOcean has Sydney (SYD1); IAM database auth is RDS-only but minor, since passwords live in SSM. **Trade-off: price.** RDS Sydney, single-AZ PostgreSQL (AWS Price List, 2 Dec 2026): `db.t4g.small` US$0.051/hr (US$37.23 a month), plus gp3 at US$0.138/GB-month with a 20 GB minimum (US$2.76), backups free up to the provisioned size (then US$0.095/GB-month), and t4g CPU credits at US$0.075/vCPU-hour above baseline in unlimited mode: about US$40 a month, about US$120 for 3 months (`db.t4g.micro` is US$0.025/hr, `db.t4g.medium` US$0.102/hr). DigitalOcean Basic, 2 GiB / 1 vCPU with 30 GiB included: US$30.45 a month, about US$91 for 3 months (extra storage US$0.215/GiB-month). The difference is about US$29 per federal period. RDS also needs the VPC (VP1) first and goes over the US$20 AWS budget in election months, so the budget is raised for those months.
2. **Retire the VM before the next federal election?** **Answered (maintainer, 2026-12-06):** **yes, it must be retired before the next federal election**, and it's in the gate (§6). The admin host never moves during a campaign. This reverses round 95's "retiring the VM can wait".
3. **Lambda or Fargate for the loader?** **Answered (maintainer, 2026-12-06):** **Lambda** (the long jobs function, round 163). JB7 still times a federal load; if it nears the 30-minute cap, split the load rather than switch to Fargate. The run is one transaction today (`loader.py:2089` on `claude/nsw-trial`), so splitting it is part of JB8 if needed.
4. **The admin function's details.** **Answered (maintainer, 2026-12-06):** as recommended, aligned with part C: (a) a function URL behind CloudFront with the Cloudflare secret header, **no OAC**, the same front door as doc 23; (b) one image, now shared by all five functions (Q12); (c) reserved concurrency of about 10; (d) database-backed sessions, with OAuth callbacks on the admin hosts (round 64). Confirmed limits (AWS Lambda quotas): 6 MB each for a buffered request and response (about 4.5 MB effective for base64 binaries) and streamed responses up to 200 MB (the first 6 MB uncapped, then 2 MB/s); AD5 keeps S3 signed links for big files.
5. **When does Django 5.2 land?** **Answered (maintainer, 2026-12-06):** **step 3b**, before the VM chain, so the Lambda image starts on 5.2. **The rewrite of 2026-12-31 keeps that reason and moves the step** (agreed by the maintainer the same day): the image is now built in step 2, so 5.2 comes just before it. 4.2 (past end of life, doc 13 §5; round 107) stays through step 1.
6. **When to move to the Pi, and which Pi?** **Answered (maintainer, 2026-12-06):** **right after NSW, once stats are final** (DB2, DB3 and DB5 then, step 0b), as the first rehearsal. Production's Postgres is separate from staging's. Which Pi is the maintainer's detail. **Ruled out (maintainer, 2026-12-06): Aurora Serverless v2.** Mapa and the maintainer's other projects will run off the same database all year, so it would never pause at 0 ACU between elections; awake it costs at least about US$73 a month (0.5 ACU), against the Pi. The Pi stays the off-season host. The write-up, kept for the record: replace the Pi with **Aurora Serverless v2 all year, with auto-pause** (minimum 0 ACU; [AWS docs](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html)). Sydney prices (AWS Price List, 2 Dec 2026): US$0.20 per ACU-hour (1 ACU is about 2 GiB), with a 0.5 ACU minimum when awake, so about US$73 a month if it never pauses; storage US$0.11/GB-month, I/O US$0.22 a million; no instance charge while paused. It pauses after a configurable idle time with no user connections and resumes in roughly 15 s (longer after a long pause). Provisioned Aurora's smallest PostgreSQL size is `db.t4g.medium` at US$0.113/hr (RDS `db.t4g.small` is US$0.051/hr). **For:** no Pi, no home Postgres open to the internet, no twice-per-election move (DB5, DB7, DB8, DB9 and their rehearsals), the same database in the VPC all year. **Against:** election periods cost about twice RDS (about US$220-330 for 3 months against about US$120); anything that connects routinely (the health check, crons, SM6's stale sweep, the ops dashboard) keeps it awake, so those must stop touching the database off-season or the saving disappears; and admin waits for a cold resume off-season. A hybrid (RDS in elections, a paused Aurora off-season) isn't worth it: two engines and still a move. So the real choice is **RDS plus the Pi with moves** against **Aurora Serverless v2 all year**. **Re-checked after the red-team review (maintainer, 2026-12-23): keep the Pi plan.** All-year cloud options were priced (Sydney, AWS Price List 1 and 18 Dec 2026; DigitalOcean pricing pages; 20 GB, a 3-month election period a year): EC2 `t4g.micro` with Postgres in Docker in the VPC, about US$9.66 a month off-season and US$17.40 as `t4g.small` in elections, about US$140 a year; RDS `db.t4g.micro` US$21.01 a month (US$0.025/hr plus gp3), US$39.99 as `small`, about US$310 a year on demand or about US$250 with a 1-year reserved micro; a stopped RDS instance restarts itself after 7 days, so it can't idle off-season with Mapa on it; Aurora Serverless v2 is about US$1 a month only while paused, but Mapa and the health check keep it awake at US$73 a month or more; a DigitalOcean Droplet (1 GB) US$6 a month, internet-facing and a second provider; DigitalOcean Managed Postgres (US$15) can't allow IPv6 sources. The Pi plan stays cheapest off-season (about US$120 a year, RDS in elections only), accepting the moves (DB5, DB7-DB9) and the home Postgres facing the VPC.
7. **What does the Terraform import cover?** **Answered (maintainer, 2026-12-06):** **Cloudflare's remaining settings only.** The managed database is built in Terraform from the start (DB6); the VM and the database EC2 aren't imported, since both are being retired. This narrows round 77.
8. **Email and Discord from code in the VPC** (the queued-stall ping, reminder emails, admin emails once in Lambda). **Answered (maintainer, 2026-12-20): F for email and C for Discord.** Email moves to SES (dual-stack, called directly from the VPC), which also answers Q9. Discord goes through EventBridge: `PutEvents` from the VPC, and a rule posts the event's `detail` unchanged (`InputPath: $.detail`) to the Discord webhook through an API destination, so Django builds the whole Discord payload and anything a webhook accepts works (markdown, embeds, mentions). It can't send attachments or read Discord's reply (no editing a posted message); neither is used today (`discord.py` posts plain `content`). EventBridge retries 429 and 5xx responses, has a 5-second timeout and a DLQ, and needs a connection with a dummy key; the webhook URL is the secret. Checked 2026-12-20: no Discord hostname has an AAAA record, Discord staff have said IPv6 isn't being worked on ([Add IPv6 support](https://support.discord.com/hc/en-us/community/posts/360047840052-Add-IPv6-support)), and EventBridge-to-Discord with no Lambda is a published pattern ([Classmethod, 2022](https://dev.classmethod.jp/articles/eventbridge_direct_post_discord_created_by_cdk/)). SES compared with Mailgun (AWS docs, 2026-12-20): SES publishes send, delivery, bounce, complaint, open, click, reject, delivery delay and subscription events to EventBridge or SNS, which covers what `MailgunEvents`, SM7 and SM18 use; SES has no log screen like Mailgun's unless Virtual Deliverability Manager is on (per-message search over 30 days, US$0.07 per 1,000 emails); sending is US$0.16 per 1,000 (Essentials). The options as written up: Only database-connected code was to be in the VPC, with part C's submit function and the senders outside (superseded by Q12: only map images is outside). Checked by DNS (2026-12-06): Mailgun (`api.mailgun.net`, `api.eu.mailgun.net`), Discord (`discord.com`), SendGrid, Postmark and Slack have **no AAAA records**; the dual-stack endpoints for SES (`email.ap-southeast-2.api.aws`), SQS, SNS, Lambda (`lambda.ap-southeast-2.api.aws`), EventBridge (`events.ap-southeast-2.api.aws`) and CloudWatch Logs **do**. The options:
   - **A. Async-invoke a small non-VPC sender Lambda** over Lambda's dual-stack endpoint (`InvocationType=Event`, `AWS_USE_DUALSTACK_ENDPOINT=true`). Two built-in retries and an on-failure destination; covers email and Discord; keeps Mailgun; no queue, no NAT. **The coordinator's recommendation.**
   - **B. An SQS outbox plus a non-VPC sender** (the earlier recommendation): one more piece than A.
   - **C. EventBridge API destinations:** `PutEvents` from the VPC and a rule posts straight to the Discord webhook, with no code for Discord. Mailgun's form-encoded API doesn't fit, so email still needs A or SES.
   - **D. CloudWatch Logs as the outbox:** a structured `NOTIFY` log line, a subscription filter and a non-VPC Lambda. Discord only: email addresses must never go in logs, which are kept forever.
   - **E. A Cloudflare Worker relay:** works over IPv6, but it's another platform and another secret. Not recommended.
   - **F. SES for email,** dual-stack and direct from the VPC: brings Q9 forward; Discord still needs A, C or D.
   - **G. A NAT gateway** (about US$47 a month): ruled out (doc 15 §14).
9. **Consider moving off Mailgun?** (last, §7.9) **Answered with Q8 (maintainer, 2026-12-20): yes, to SES, at the start of step 1 (EM1-EM4, §7.9),** with Virtual Deliverability Manager on and SES events kept forever in our own table. The earlier text, for the record: decide after the VM work, when JB14's sender shows what the stopgap costs to run. **Trade-off:** staying on Mailgun keeps `MailgunEvents`, the webhook and SM7/SM18 as built, but keeps JB14's sender for email; moving (for example to SES) removes the email half of it and gives a dual-stack provider, but rebuilds the event log and changes the notifier.
10. **The federal freeze.** **Answered (maintainer, 2026-12-23): as recommended.** fixes only from the day the next federal election is called, with loading and publishing fixes exempt (as round 121 did for NSW), plus the polling-day change freeze (round 37). NSW froze 4 weeks before polling day (round 102), but a federal election can be called with only about five weeks' notice. **Trade-off:** a longer freeze if the campaign is long.
11. **Where does the health check go when `backend.` is removed?** **Answered (maintainer, 2026-12-23): as recommended.** the admin host (Z2), behind the same nginx and Cloudflare. **Trade-off:** it still checks only the VM and database, which is what it's for; once admin is a Lambda (AD), it moves again.
12. **How many Lambda functions?** **Answered (maintainer, 2026-12-31): four.** One Django image and codebase, as Mapa does, with a different entry point and permissions per function (§4 has the table):
   - **Public:** new stalls, edits and opt-outs, plus the old `polling_places/search/` route (Q14). New stalls and searches don't touch the database.
   - **Admin:** the admin site's API.
   - **Jobs** (loads and migrations later moved to a fifth function, long jobs: round 163): polling place loads, scheduled emails, migrations, saving queued stalls and publishing. As in Mapa, a schedule or the release workflow sends it an event naming the job; unlike Mapa, the release waits for migrations and fails if they fail.
   - **Map images:** the same image, run outside the VPC because Mapbox has no IPv6 addresses (DNS checked 2026-12-31). Replaces the Selenium screenshots.
   - **No warm copies** (maintainer, 2026-12-31), before or between elections (Q13).
13. **How does Mapa keep its Lambda start-up fast?** **Answered (maintainer, 2026-12-31): it doesn't do anything special.** The maintainer checked and thinks they were remembering having considered SnapStart or provisioned concurrency; Mapa uses neither. **Democracy Sausage won't either:** provisioned concurrency isn't worth its cost (about US$22-28 a month per copy at 2 GB in Sydney) unless performance turns out really poor. AD2 and the federal dress rehearsal (DR4) measure start-up time, so that's known before an election. **SnapStart isn't recommended:** it now supports container images on Python 3.12 (AWS docs, checked 2026-12-31), but it can't be combined with provisioned concurrency, AWS says rarely called functions may gain less, and it charges for the saved snapshot all year (about US$8 a month per function version at 2 GB in Sydney).
14. **Do the old polling place lookups keep working?** **Answered (maintainer, 2026-12-31): only `polling_places/search/` does, with no gap.** External API users rely on it (doc 15 §4.3). `lookup/`, `nearby/` and `stall_lookup/` have no outside callers, so they stay retired with round 58's 410.
   - **From the January switchover:** Django on the VM answers `search/` from the database, as today, without `source`. Logged-out callers can only search by a list of names, and only in public elections (maintainer, 2027-01-01).
   - **Final state:** the public function answers it **from the published files, never the database**: `elections.json`, then the points file to match names to booths, then the card files. No new file is published. The response keeps today's layout; fields the card files leave out (`extras`, `facility_type`, booth `opening_hours`, and the stall's `extra_info`, `favourited`, `first_report` and `latest_report`) are sent empty, which the maintainer accepts.
   - **The rule:** in the final state, anyone can view anything or submit a stall without the database. Only editing a stall and opting out need it.
   
   **The NSW work:** one PR keeps `search/` working (#4797), and the switchover PR removes `export/` (#4745). **`/export/` goes** (maintainer, 2026-12-31): nothing internal uses it, and the request logs show no outside use. **Short booth links (`/{election}/polling_places/{ec_id}`) stay unsupported** (maintainer, 2026-12-31). The logs (January 2023 to November 2026) show almost no use of them, and only for a 2019 election.

## 10. Not in this plan

Other doc 15 §13 items, planned with their own work: card-loading refinements beyond LS (round 133), the per-IP limit and idempotency keys in the public function and bulk decline (part C follow-ups), emailing only verified addresses, log tiering and querying the Logpush logs (round 146), the privacy items (IP retention, scrubbing emails on staging refresh, the analytics review), moderator roles, a backup admin and a full runbook, shadow mode and extended load tests, and the ops dashboard's status endpoint (round 160).

**A paid Cloudflare plan around each election** (maintainer, 2027-01-01): a month or two of Cloudflare's full managed rules and its OWASP rules, which also cover stall submissions and admin. After NSW; NSW has the free managed rules only (inputs §15). **Instead of AWS WAF,** which sees only what goes through CloudFront, so never submissions or admin as built for NSW. To check first: the price, and whether Terraform can switch the plan. An unmerged AWS WAF version is on branch `claude/nsw-waf`.
