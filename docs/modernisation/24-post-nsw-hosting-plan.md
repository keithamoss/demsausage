# 24. Post-NSW plan: back end, hosting and the rest of the post-NSW list

Status: **draft, 2026-12-06.** For the maintainer to review after the NSW review week. It plans doc 15 §13's post-NSW list from after NSW (polling day 27 March 2027) to the next federal election and beyond, as a sequence with relative sizes rather than calendar dates. Nothing here is built.

## 1. Purpose and how to use it

- **[Doc 15](15-serverless-public-site.md) is the design** and wins where this doc differs. Its §13 (post-NSW list) and §7 (platform) are the source for everything here; "round N" points to [the decision log](15-decision-log.md).
- **[Doc 16](16-retiring-the-vm-sketch.md) is an advisory sketch** of retiring the VM, partly superseded; doc 15 wins where they differ. Its details are used here only as **recommendations**, marked as such.
- **Part C (the serverless write path) is planned in [doc 23](23-part-c-issues-draft.md).** This doc treats it as a dependency and doesn't re-specify it.
- **This doc is the *how and when*:** the order of the post-NSW work, the workstreams and their dependencies, issue-sized items (one line each, sized S, M or L) to expand later into issues in [doc 18](18-part-a-issues-draft.md)'s format, the risks and drills, and the decisions still needed (§9).

## 2. Where things stand after NSW

From doc 15 and the merged NSW work (`claude/nsw-trial`):
- **Reads** come from S3 through Cloudflare and CloudFront, including the compat copies, stats, embeds and the map images (the CloudFront Function maps `/api/0.1/map_image/…` and `current_map_image/` to S3 keys, A24).
- **The DigitalOcean VM** runs Django 4.2 on Python 3.10: admin, the public write routes and the health route on `backend.` (A23), RQ with two queues and workers (publishing; screenshots and the loader, A13), Redis, rq-dashboard, Selenium and Firefox for the map image, and crond for the daily heartbeat and pending-stall emails (`app/sausage/cron/`).
- **Postgres** is on the AWS EC2 instance shared with Mapa, behind an IP allowlist. TLS is set by `DB_SSLMODE` (A18), `require` once both databases serve TLS (inputs §13).
- **Email** is Mailgun; its webhook is on the admin host and stores events in `MailgunEvents`.
- **Alerts** are the Cronitor checks (`elections.json`, `current_map_image/`, and the health route through `backend.`, round 160), the map image's three-failures alarm, and the AWS budget emails, all to the Discord channel (round 155).
- **Terraform** manages only what the project added (round 77). **Staging** runs on the Raspberry Pi through Cloudflare Tunnel, behind Access.

## 3. Order and scope

**The maintainer's order** (relayed by the coordinating session, 2026-12-06; not yet in the decision log):
1. **The small post-NSW items first,** as one block, smallest and most useful first, finished before the next step starts.
2. **Major item 1: the public site has zero direct reliance on the VM.** No request from the public site, an embed or a link in a public email reaches Django or the VM. Part C (doc 23) is most of it (§7.2).
3. **The other major items:** database hosting, Django 5.2, then retiring the VM.
4. **At the very end:** map and points load speed (round 99), and the question of moving off Mailgun.

**No dated deadline.** NSW is expected to be the only election in 2027 (the maintainer, 2026-12-06). Doc 15 §13 and round 95 assumed a possible federal election from August 2027; that date no longer drives the plan. What stays is a dependency: **part C and the managed election database must land before the next federal election** (round 95). Retiring the VM can wait.

## 4. Decided and open

**Decided** (doc 15 §13 and the rounds cited):

| Topic | Decision |
|---|---|
| Election-period database | A managed Postgres service with PostGIS, billed by the hour so it runs only around each election (round 94): **RDS, `db.t4g.small` to start, sized from DB1's inputs** (maintainer, 2026-12-06; Q1). Costed at the 2 GB tier, resized only if load tests or the federal loader need it (round 102); sizing waits on Federal 2025's CloudWatch figures (round 103, inputs §7). |
| Between elections | Democracy Sausage's database lives on the maintainer's Raspberry Pi (rounds 89, 91). A Pi outage off-season is acceptable; the Pi's backups are already handled (round 91). |
| Moving the database | A timed, rehearsed `pg_dump`/restore runbook with writes paused (round 88). To the election host before the loader runs; back a few weeks after polling day once stats are final (round 91). The first move to the Pi is after NSW, as a rehearsal (rounds 94-95). |
| Reaching the Pi | IPv6 with an allowlist and TLS: one router firewall rule plus `pg_hba.conf` limited to the VM's and (later) the VPC's IPv6 ranges, `sslmode=require`. No tunnel; the static home prefix means no DDNS (rounds 92-93). **Opening it to the VPC makes the home Postgres an internet-facing service** (patching, TLS, brute-force exposure); see doc 23's direct-edits alternative, first risk. |
| Mapa | Mapa's app stays serverless; only the database it shares moves to the Pi (round 120). |
| Publish trigger | Off RQ: SQS on commit plus a 1-minute scheduled sweep, no always-on process; remove Redis, the RQ worker and rq-dashboard (round 83). |
| Map images | Doc 14's Pillow render replaces Selenium, reading the published points file, outside the VPC with Mapbox access (round 86). Apply to Mapbox's non-profit programme (doc 14 §4). |
| Loader | Lambda or Fargate, decided by a federal load's measured run time (round 84, inputs §12). The `Import` model (doc 13 §4.6) is on the post-NSW list. |
| Commands and schedules | Management commands underneath; a GitHub Actions "Run command" workflow as break-glass when admin is down; EventBridge through a management Lambda for scheduled ones (rounds 85, 87). |
| Egress | Mailgun, Discord and Mapbox are IPv4-only (doc 16 §3.1). No NAT gateway (§14). Email was to move to SES (round 85), now reopened as a question (§7.9). Urgent alarms go CloudWatch → SNS → a non-VPC Lambda → Discord (round 87). |
| Admin | Fully serverless on Mapa's pattern, then retire the VM (doc 15 §13). |
| Terraform | Import the existing infrastructure after NSW (round 77). |
| Python and Django | A2 (Python 3.12) and A8 (ULIDs) deferred to after NSW (round 116); A2 lands before or with part C (doc 15 §6.5). Django 5.2 LTS after NSW (rounds 34, 80). |
| Alarms | After NSW (round 155): publish lag, a Sentry rule on write-route 5xx spikes, a budget-to-Discord forwarder, part C's alarms (doc 23 C20), and email bounce and complaint alarms (round 65). |
| Small items | Doc 15 §13 lists each item in §7.1, with its round. |

**Open (§9):** whether the VM is retired before the next federal election; Lambda or Fargate for the loader; the admin Lambda's details; Django 5.2 timing; when to move to the Pi and which Pi; the Terraform import's scope; email and Discord from the VPC; the health check's new home; the freeze; and, last, moving off Mailgun.

## 5. Workstreams and dependencies

| # | Workstream | Needs | Before the next federal election? |
|---|---|---|---|
| SM | Small post-NSW items (§7.1) | none (SM24 waits for the Pillow renderer) | Not required; done first by agreement |
| Z | Zero direct public reliance on the VM: A2, A8, part C (doc 23), Z items | SM finished | **Must** (round 95) |
| DB | Database hosting and the move runbook | Inputs; VP1 before DB6 | **Must** (round 95) |
| UP | Django 5.2; a faster GeoJSON build if needed | none | Recommended (Q5) |
| VP | VPC foundation and the IPv6 pathfinder | none | VP1 **must** (RDS lives in it) |
| JB | Jobs off the VM: map images, publish trigger, ingest, loader, cron, outbox | VP; Z (ingest) | Not required (Q2) |
| AD | Admin to Lambda, retire the VM, Terraform imports | Z, JB, VP | Not required (Q2) |
| LS | Map and points load speed (round 99) | SM's Playwright and contract help | No; last |
| EM | Moving off Mailgun (question) | none; the JB outbox is the stopgap | No; last |
| DR | Rehearsals and drills (§8) | DB, Z | DR1-DR4, **must** |

```mermaid
flowchart LR
  SM["SM small items"] --> Z["Z zero public reliance:<br/>A2, A8, part C (doc 23), Z1-Z3"]
  DB1["DB1-DB4 inputs, Pi, runbook"] --> DB5["DB5 rehearsal: EC2 to Pi"]
  DB5 --> DB7["DB7 rehearsal: Pi to managed"]
  VP1["VP1 dual-stack VPC, no NAT"] --> DB6["DB6 managed database"]
  DB6 --> DB7
  DR3["DR3 sizing load test"] --> DB6
  Z --> DR2["DR2 failure drill with part C"]
  Z --> DR4["DR4 federal dress rehearsal"]
  DB7 --> GATE{{"Ready for the next federal election"}}
  DR3 --> GATE
  DR2 --> GATE
  DR4 --> GATE
  Z --> GATE
  VP1 --> VP2["VP2 IPv6 pathfinder"]
  VP2 --> JB10["JB10-JB12 management Lambda,<br/>Run command, schedules"]
  VP2 --> JB5["JB5 publish trigger on SQS + sweep"]
  VP2 --> JB14["JB14 email and Discord outbox"]
  Z --> JB15["JB15 ingest Lambda"]
  VP2 --> JB15
  JB1["JB1-JB2 Pillow renderer"] --> JB4["JB4 Pillow live, Selenium gone"]
  JB1 --> SM24["SM24 share card, electorate images"]
  JB7["JB7 measure a federal load"] --> JB8["JB8 loader on Lambda or Fargate"]
  JB6["JB6 Import model"] --> JB8
  JB4 --> JB13["JB13 remove Redis, RQ, rq-dashboard"]
  JB5 --> JB13
  JB8 --> JB13
  JB10 --> AD["AD1-AD9 admin in Lambda"]
  JB14 --> AD
  AD --> AD10["AD10-AD11 retire the VM, imports"]
  JB13 --> AD10
  JB15 --> AD10
  AD10 -. order .-> LS["LS load speed"]
  LS -. order .-> EM["EM moving off Mailgun?"]
```

Solid arrows are hard dependencies. Dotted ones are the maintainer's order (§3), not a dependency.

## 6. Sequence

Relative sizes, at about 3-5 reviews a week (round 112). Each step starts when the one before it is done.

| Step | Work | Rough size |
|---|---|---|
| **0. NSW review week** (the week after polling day) | Post-NSW review (doc 20 M14). The maintainer answers §9. First issue batch created. DB1 inputs sent. | 1 week |
| **1. Small block (§7.1)** | In its order: guardrails and alarms, clean-up, tests and contracts, site features. SM24 waits for the Pillow renderer (JB2) and moves to step 3. JB3 (the Mapbox application) goes in at the next May or November review round. | About 9 weeks (about 2 + 1 + 3 + 3) |
| **2. Zero public reliance (§7.2)** | A2 and A8, then part C in doc 23's order; Z2 before doc 23's C26; then Z3. Doc 23 suggests going live when no election is accepting submissions. | About 6-9 weeks (doc 23's 24 issues plus A2 and A8, about 26 PRs) |
| **3a. Database hosting (§7.3)** | DB2-DB4, DB5 (EC2 → Pi; Q6 on doing this earlier), DR3 (sets the size), VP1, DB6, DB7; UP2 if NSW's timings need it. Then DR2 and DR4 on staging. | About 3-4 weeks of reviews, plus the maintainer's rehearsal time |
| **Gate: ready for the next federal election** | The list below. | |
| **3b. Django 5.2 (§7.4)** | UP1. | About 2-3 weeks |
| **3c. Retire the VM (§7.5-§7.7)** | VP, then JB (Pillow first, then the publish trigger, ingest, the loader, commands and the outbox), then AD; SM24 once JB2 is in. | About 12-16 weeks |
| **4. Last** | LS load speed (§7.8); then the EM question (§7.9). | About 4 weeks, then the decision |

**When the next federal election is called:** a code freeze (Q10), DB8 (the move to the managed database before the loader runs), and the polling-day change freeze as for NSW (round 37). After it: DB9 (back to the Pi once stats are final; destroy the managed database). If it's called before the gate, the NSW baseline (Django through `backend.`) still works, and Z and DB jump the queue.

**Gate: ready for the next federal election:**
- zero public reliance done: part C live on production per doc 23's go-live, with its alarms, and Z3's check passed;
- A2 on staging and production;
- the move runbook rehearsed in both directions (DB5, DB7) and the managed database sized from DR3;
- the failure drill (DR2) and the federal dress rehearsal (DR4) done on staging, and the runbooks fixed;
- the election runbook updated for the database move and part C.

## 7. Issue-sized items

One line each. Sizes: **S** under a day of agent work plus a short review; **M** a few days; **L** a week or more, or several PRs. "Maintainer" marks console, home-network or account steps agents can't do (round 119).

### 7.1 SM. Small post-NSW items (first block, smallest and most useful first)

**Guardrails and alarms**
- **SM1 (S, maintainer):** protect the `staging` branch (round 119).
- **SM2 (S, maintainer):** a Sentry alert rule on write-route 5xx spikes (round 155).
- **SM3 (S, maintainer):** rotate the VM's IAM keys (round 150).
- **SM4 (S):** the "pause submissions" switch: a pre-made, disabled Cloudflare rule in `infra/cloudflare` that blocks the write routes with a friendly message (round 110). Also used to pause writes for a database move (DB4); part C's same-origin write paths are added with doc 23's C9.
- **SM5 (S):** the alarm path CloudWatch → SNS → a non-VPC Lambda → Discord (round 87), with the budget-to-Discord forwarder on it (round 155). Doc 23's C20 then reuses it for part C's alarms.
- **SM6 (S):** the scheduled stale sweep with a publish-lag alert (rounds 21, 155): a VM cron command every minute re-queues any election whose `published_version` has lagged `data_version` for over 2 minutes and posts to Discord. Recommended as the interim; JB5's EventBridge sweep replaces it.
- **SM7 (S):** bounce and complaint alarms (round 65), counted from `MailgunEvents` by a scheduled command (recommended; mechanism in the issue).
- **SM8 (S):** rotate and compress the VM's nginx logs (round 61), copying rotated files to the log bucket (they're kept forever, doc 15 §7.5).
- **SM9 (S):** security headers at the CDN for the public site: Content-Security-Policy report-only (allowing Google Analytics, Cloudflare Web Analytics, Mapbox and Sentry; part C's writes are same-origin, doc 23), HSTS and the rest (doc 15 §13). Recommended in the static-site module, so admin gets it later.
- **SM10 (M):** the failure drill on staging (round 103) on the NSW baseline: stop staging's Django, then its database, then the Pi; check reads and embeds keep working, the health check alerts, and the polling-day runbook's "Django or the database down" steps work. Repeated with part C as DR2.

**Clean-up**
- **SM11 (M):** delete `admin/`, `public/`, `admin-legacy/`, `public-legacy/` and other dead folders, with their CI and Dependabot entries (round 72).
- **SM12 (S):** Dependabot triage once the legacy folders are gone (doc 15 §13).
- **SM13 (S):** Dependabot auto-merge only with the safe `on: pull_request` pattern, if wanted (round 114). Dependabot already keeps GitHub Actions current, and there's no Dependabot for Terraform (maintainer, 2026-12-06, superseding round 152; doc 20).
- **SM14 (S):** enforce the CSP after a clean report-only period (SM9).

**Tests and contracts**
- **SM15 (M):** Playwright automation for the read path (round 112), run against staging after each deploy.
- **SM16 (M):** the accessibility check (round 82), with fixes as separate small PRs.
- **SM17 (M):** the generated file-shape contract (round 127): Python models (for example pydantic) generating the site's TypeScript types for the published files.
- **SM18 (M):** email events per stall in admin (doc 15 §13), from `MailgunEvents`. Rebuilt if the provider changes (EM).

**Site features**
- **SM19 (M):** the documented open-data feed (doc 15 §13): document the published files and the compat routes as a supported feed.
- **SM20 (M):** how open tabs and embeds pick up new data (reload-only for NSW; doc 15 §13), for example re-reading `elections.json` on focus.
- **SM21 (M):** OpenFreeMap as a fallback base map (round 100, doc 17).
- **SM22 (M):** offline support: a service worker caching the app shell and the last points file (doc 15 §13).
- **SM23 (L):** content-hashed card files with stable chunks (rounds 83, 131).
- **SM24 (M, then L):** the per-election share card, then electorate map images. Both need the Pillow renderer (JB1-JB2); electorate images also need current boundaries (doc 11). The one small item not in the block: it moves to step 3c, after JB2.

### 7.2 Z. Zero direct public reliance on the VM

**Definition of done:** no request from the public site, an embed or a link in a public email reaches Django or the VM. Checked by Z3.

**Audit of `claude/nsw-trial`: what still reaches the VM after NSW**

| Public request | After NSW | Removed by |
|---|---|---|
| Stall submit, `POST /api/0.1/stalls/` | `backend.` → Django | Part C's submit function (doc 23 C10, C18) |
| The edit page loading a stall, `GET /api/0.1/stalls/{id}/` | `backend.` → Django | Read function (C11, C19) |
| Edit, `…/update_and_resubmit/` | `backend.` → Django | Edit function and the site's call (C12, C18, C19) |
| Opt-out links in emails, `backend.`'s `/api/0.1/mail/opt_out/` | Straight to Django | Opt-out function and the `/opt-out/{ulid}` page (C13, C19). Links already sent stop working (doc 23 Q10) |
| Edit links already emailed | The site's edit page, then the `GET` above | They break when part C lands (doc 15 §6.4, accepted) |
| Map images and `og:image` (`/api/0.1/map_image/…`, `current_map_image/`) | S3, through the CloudFront Function's keys (A24) | Nothing to do: no request reaches the VM |
| Compat copies, stats, election lists, the embed (an iframe of the site) | S3 | Nothing to do |
| The health check, `backend.`'s `/api/0.1/health/` | Cronitor, not the public; but it uses `backend.` | Moved before `backend.` goes (Z2) |
| The Mailgun webhook | Mailgun → the admin host, not public | Not in scope (email) |

**Still on the VM indirectly, and acceptable for this milestone:** publishing and its freshness (RQ), map image rendering (Selenium), ingest from SQS, approval and decline emails, the Discord pending pings, the daily cron emails, and admin. If the VM is down, the public site keeps working, submissions queue, and the map catches up when it's back.

**Items:**
- **Z1:** A2 (Python 3.12, M) and A8 (stall ULIDs), then part C, all in doc 23's order (C1-C26).
- **Z2 (S):** move the health check off `backend.` before doc 23's C26 removes it: serve `/api/0.1/health/` on the admin host and repoint the Cronitor check (Q11).
- **Z3 (S):** the zero-reliance check: the production build references no `backend.` URL; a staging run with the VM stopped passes every public flow (map, cards, permalinks, embed, submit, edit, opt-out); a week of the VM's nginx logs shows no public-site requests.

### 7.3 DB. Database hosting
- **DB1 (S, maintainer):** send inputs §7 (Federal 2025 peak CPU, credits, connections, database size) and §13 (`ssl` on production and the Pi); confirm the VM has a stable IPv6 address (round 93 assumes it).
- **DB2 (S, maintainer):** prepare the Pi's Postgres: the same or newer Postgres and PostGIS major versions as production, `ssl = on`, the router rule and `pg_hba.conf` allowing only the VM's IPv6 address and the laptop ops dashboard (which reads Postgres, round 160), backups confirmed. Any later rule for the VPC's range (VP2, or doc 23's direct-edits alternative) exposes the home Postgres to the internet: allow only the VPC's IPv6 `/56`, TLS required, `scram-sha-256`, least-privilege roles, Postgres kept patched.
- **DB3 (M):** `docs/runbooks/database-move.md`, both directions: pause writes, dump, restore, check row counts and `publish_status`, switch `DB_HOST`, resume; timings recorded; the rollback is pointing `DB_HOST` back at the untouched source.
- **DB4 (S):** pausing writes for a move: SM4's rule plus a note to admins; with part C, stop ingest and let SQS hold submissions (14-day retention, doc 15 §6.6).
- **DB5 (M, maintainer):** rehearsal 1, production EC2 → Pi, timed; fix the runbook.
- **DB6 (M):** the RDS instance in Terraform (`db.t4g.small` to start; Q1): PostGIS, TLS enforced, an allowlist (the VM, the Pi for moves, the ops dashboard, later the VPC's `/64`s), automated backups, created and destroyed by PR around each election.
- **DB7 (M, maintainer):** rehearsal 2, Pi → the managed database, timed, then destroyed.
- **DB8 (S, maintainer):** the federal move, Pi → managed, before the federal loader runs.
- **DB9 (S, maintainer):** the move back a few weeks after polling day, once stats are final; destroy the managed database.
- **DB10 (S, maintainer):** switch off the shared database EC2 once Mapa's database has also moved (round 88, corrected in round 120), coordinated with Mapa's repo.

### 7.4 UP. Upgrades and publishing speed
- **UP1 (L):** Django 5.2 LTS and the bumps it needs; rename `filter_class` to `filterset_class` where touched (doc 15 §6.3a). Before the VM chain (Q5).
- **UP2 (M, only if needed):** a faster GeoJSON build (doc 15 §13), if NSW's publish timings project a federal build over the 5-15 s target (doc 13 §6: SQL or incremental). Before the next federal election if needed.

### 7.5 VP. VPC foundation (Mapa's pattern)
- **VP1 (M):** a dual-stack VPC with no NAT gateway, IPv6 subnets and a free gateway endpoint for S3, in Terraform (doc 15 §7.2). Required before DB6: the RDS instance lives in it (Q1).
- **VP2 (S):** a pathfinder Lambda in the VPC that reaches the Pi's and the managed database over IPv6 with TLS, and the AWS dual-stack endpoints, before anything depends on it (doc 16 §3.1 checked AAAA records, not working paths). If [doc 23's alternative of direct edits through a database-connected Lambda](23-part-c-issues-draft.md#alternative-direct-edits-through-a-database-connected-lambda-for-decision-at-implementation) is chosen, it depends on this.

### 7.6 JB. Jobs off the VM
- **JB1 (M):** port `getIconForNoms()` and `getDetailedIconsForNoms()` to Python, with a shared fixture test against the TypeScript (doc 14 §5).
- **JB2 (M):** the Pillow renderer: a cached basemap, icons from the published points file, a golden-image test (doc 14 §3, round 86).
- **JB3 (S, maintainer):** apply to Mapbox's non-profit programme (reviews in May and November; doc 14 §4); doc 14's fallbacks if refused.
- **JB4 (M):** the renderer as a non-VPC Lambda after each publish, writing A24's keys; remove Selenium, Firefox, geckodriver, the screenshot job and the staging Access-cookie handling.
- **JB5 (L):** the publish trigger on SQS: `queue_election_publish()` sends on commit (only the enqueue line changes, doc 16 row 2); a 1-minute EventBridge sweep replaces SM6; a VPC Lambda runs `publish_election()` (round 83).
- **JB6 (L):** the `Import` model (doc 13 §4.6): presigned S3 upload, process, review, approve, apply, with progress in the row.
- **JB7 (S, maintainer and agent):** measure a federal load: inputs §12's timings plus a `synthetic_federal` load on staging.
- **JB8 (M):** the loader runner on Lambda or Fargate (Q3).
- **JB9 (S):** turn `cron.py` into a non-interactive management command with `--json` (AGENTS.md).
- **JB10 (M):** the management Lambda, invoked by EventBridge Scheduler and GitHub Actions through OIDC. Recommended (doc 16 §2): the Django image, an allowlist of commands, no URL.
- **JB11 (S):** the "Run command" workflow: manual dispatch by the maintainer from the allowlist (rounds 85, 87).
- **JB12 (S):** EventBridge schedules for JB9's command and JB5's sweep; remove crond and SM6's cron entry.
- **JB13 (M):** remove Redis, the RQ workers, rq-dashboard, `django-rq`, their env vars, containers, CI services and entrypoint waits (doc 13 §5 step 6), once JB4, JB5 and JB8 are live.
- **JB14 (M):** the email and Discord outbox (Q8): VPC code queues messages on SQS; a non-VPC Lambda sends them through Mailgun or posts to Discord. The stopgap that lets the VM retire while Mailgun stays (doc 16 §3 option a). [doc 23's alternative of direct edits through a database-connected Lambda](23-part-c-issues-draft.md#alternative-direct-edits-through-a-database-connected-lambda-for-decision-at-implementation) would depend on it for email and Discord.
- **JB15 (M):** ingest as a VPC Lambda on an SQS event source (doc 16 §2 and row 8: the same `process_batch` core), replacing the VM's long-poll from doc 23's C17.

### 7.7 AD. Admin and retiring the VM
- **AD1 (M):** Django settings for Lambda: WhiteNoise for static files, logs to stdout, a read-only filesystem, host handling behind CloudFront (doc 16 §2, §5).
- **AD2 (M):** the Lambda image for Django, built in CI and kept in ECR (round 79). Recommended: one image for admin and the management Lambda, with GDAL/GEOS and the Lambda Web Adapter (doc 16 row 14).
- **AD3 (M):** the admin Lambda in the VPC with reserved concurrency (about 10, doc 16), behind CloudFront (Q4). [doc 23's alternative of direct edits through a database-connected Lambda](23-part-c-issues-draft.md#alternative-direct-edits-through-a-database-connected-lambda-for-decision-at-implementation) would depend on this pattern (the VPC, IPv6 to the database).
- **AD4 (M):** the admin SPA on S3 and CloudFront through the static-site module, with `/api/*` on the same host so cookies and CSRF are unchanged (doc 16 §2).
- **AD5 (S):** check the federal CSV export against Lambda's 6 MB response limit; stream it or redirect to a presigned URL if over.
- **AD6 (S):** migrations through the management Lambda in the deploy workflow.
- **AD7 (S):** login callbacks (Google, and Microsoft if A19 kept it) and the Mailgun webhook on the new admin origin, checked on staging.
- **AD8 (M):** staging admin on Lambda against staging's database on the Pi; the admin-host flip rehearsed and timed on staging (DR5).
- **AD9 (S):** flip the production admin host; the VM stays up a week as the fallback.
- **AD10 (M):** retire the VM: copy its remaining nginx logs to the log bucket; remove its nginx config, deploy workflows and IAM user; destroy the droplet.
- **AD11 (M):** Terraform imports for what's left by hand (round 77; scope in Q7).

### 7.8 LS. Map and points load speed (round 99, last)
- **LS1 (M):** set the target and the measurement: the layout harness from git history (`0fd881b2`) plus real-user Web Vitals.
- **LS2 (M):** the JavaScript bundle: route splitting, a smaller vendor chunk, brotli-11.
- **LS3 (M):** the points file: preload, short keys, slimmer fields.
- **LS4 (S):** the base map: don't wait for it, bundle the style, preconnect.
- **LS5 (S):** fewer round trips before the first draw.
- **LS6 (S):** a performance budget in CI.
- Card-loading refinements only if measured to help (round 133).

### 7.9 EM. Consider moving off Mailgun (question, last)
Not a decision: §9 Q9. This reopens doc 15 §6.5 and §13 and round 85, which planned SES after NSW; the maintainer asked (via the coordinating session, 2026-12-06) for it to be a question. Until a round records it, doc 15 still says SES. What depends on it:
- **The VM's retirement:** Mailgun is IPv4-only, so VPC code can't reach it. JB14's outbox is the stopgap if Mailgun stays; moving to a dual-stack provider (SES) would remove the need for the email half of the outbox.
- **The `MailgunEvents` replacement:** the webhook, SM7's alarms and SM18's per-stall events are built on it and would be rebuilt (SES publishes events to CloudWatch Logs, doc 15 §6.5).
- **Part C's notifier:** Django and the functions use one provider (doc 15 §6.5; doc 23 Q11).

Items if the answer is to move: **EM1 (S)** the provider's identity, DKIM, SPF and DMARC records in Terraform; **EM2 (M)** sending through the one `send()` function (keeping the staging allowlist and timeouts, round 85) and the notifier; **EM3 (M)** the event log, replacing `MailgunEvents`, with SM7 and SM18 moved onto it; **EM4 (S)** retire the Mailgun webhook. Re-check Cloudflare Email Service when deciding (doc 15 §13).

## 8. Risks, rehearsals and drills

| Risk | Signal | Fallback |
|---|---|---|
| An election is called before the gate | An announcement while steps 1-3a are under way | The NSW baseline (Django through `backend.`) still works; Z and DB jump the queue (§6) |
| A database move loses or corrupts data | Row counts or `publish_status` differ after restore | The source is untouched until checks pass; point `DB_HOST` back |
| Postgres or PostGIS versions differ between the EC2, the Pi and the managed service | DB2's version check | Restore into the same or a newer major version; upgrade the Pi first |
| The managed database is too small | DR3 | Resize (hourly billing); round 103 already questioned 2 GB |
| RDS goes over the AWS account's US$20 budget | About US$40 a month at 2 GB (Q1) against doc 15 §2's budget | Raise the budget for election months |
| IPv6 from the VPC doesn't work end to end | VP2 fails | Fix before anything depends on it; the VM keeps those jobs |
| The home IPv6 prefix changes | The Pi unreachable from the VM | Update `DB_HOST` and allowlists; off-season outages are acceptable (round 91) |
| Django 5.2 regressions | CI or staging failures | It lands well away from any election, with staging checks first |
| The loader doesn't fit Lambda's 15-minute cap | JB7 | Fargate, or keep the loader on the VM until it's retired |
| Mapbox's non-profit support isn't granted | The May or November review | Doc 14's self-hosted or hosted basemap fallbacks |
| Losing the VM's nginx logs | AD10's checklist | SM8 copies them as they rotate |

**Rehearsals and drills:**
- **DR1, database moves:** DB5 (EC2 → Pi) and DB7 (Pi → managed), each timed, the runbook fixed after each. The federal move (DB8) is the third run.
- **DR2, failure drill with part C on staging** (round 103, after SM10): stop staging's Django, then its database: reads keep serving, submissions queue in SQS, part C's alarms and the health check fire in Discord, and everything catches up when it's back. Repeat with the Pi offline.
- **DR3, sizing load test:** a federal-size load on a temporary production-sized clone with synthetic data (rounds 104, 140), in its own throwaway managed database of the chosen tier. Sets DB6's size.
- **DR4, federal dress rehearsal on staging:** as NSW's M11: a `synthetic_federal` load, publishing under load, the runbooks used and fixed.
- **DR5, admin flip rehearsal on staging** (with AD8), before production.

## 9. Questions for the maintainer

1. **RDS or DigitalOcean Managed PostgreSQL?** **Answered (maintainer, 2026-12-06): RDS, `db.t4g.small` to start, sized from DB1's inputs.** The reasoning as put: RDS, because it's the only one the no-NAT VPC Lambdas can reach once the VM is retired. DigitalOcean managed databases can't take IPv6 trusted-source rules (["You currently cannot add IPv6 rules to a database cluster's trusted sources"](https://docs.digitalocean.com/products/databases/postgresql/details/limits/), checked 18 Nov 2026; also [the securing guide](https://docs.digitalocean.com/products/databases/postgresql/how-to/secure/); the same for all their engines). The Lambdas egress over IPv6 only, so with DigitalOcean the options would be a NAT gateway (about US$47 a month, ruled out in doc 15 §14), Lambdas outside the VPC with the database open to `0.0.0.0/0` (password and TLS only), or a relay Droplet (a VM again). While the VM exists, DigitalOcean works fine: allowlist the Droplet. Both have official Terraform providers, both support PostGIS, and DigitalOcean has Sydney (SYD1); IAM database auth is RDS-only but minor, since passwords live in SSM. **Trade-off: price.** RDS Sydney, single-AZ PostgreSQL (AWS Price List, 2 Dec 2026): `db.t4g.small` US$0.051/hr (US$37.23 a month), plus gp3 at US$0.138/GB-month with a 20 GB minimum (US$2.76), backups free up to the provisioned size (then US$0.095/GB-month), and t4g CPU credits at US$0.075/vCPU-hour above baseline in unlimited mode: about US$40 a month, about US$120 for 3 months (`db.t4g.micro` is US$0.025/hr, `db.t4g.medium` US$0.102/hr). DigitalOcean Basic, 2 GiB / 1 vCPU with 30 GiB included: US$30.45 a month, about US$91 for 3 months (extra storage US$0.215/GiB-month). The difference is about US$29 per federal period. RDS also needs the VPC (VP1) first and goes over the US$20 AWS budget in election months, so the budget is raised for those months.
2. **Retire the VM before the next federal election?** Round 95 says it can wait. **Recommendation:** retire it in sequence (step 3c), which is likely to finish before the next federal election now there's no 2027 deadline. If an election is called mid-chain, finish the item in hand and pause; don't flip the admin host during a campaign. **Trade-off:** retiring it first removes the last single point of failure (admin and publishing) before the biggest election, but means more new moving parts in the year before it.
3. **Lambda or Fargate for the loader?** **Recommendation:** decide from JB7: Lambda if a federal load is well under the 15-minute cap, otherwise Fargate. **Trade-off:** Lambda reuses the Django image and adds no new service, but a growing load could hit the cap; Fargate has no cap but adds a task definition, a cluster and its networking. The run is one transaction either way (`loader.py:2089` on `claude/nsw-trial`).
4. **The admin Lambda's details** (doc 16's sketch). **Recommendations:** (a) a function URL with Origin Access Control behind CloudFront, not Mapa's open function URL (and the same front-door style as doc 23 Q3, where possible); (b) one image for admin and the management Lambda; (c) reserved concurrency of about 10; (d) sessions stay database-backed and OAuth callbacks stay on the admin hosts (round 64). **Trade-off:** a function URL caps requests and responses at 6 MB (hence AD5) and has none of API Gateway's throttling; one image is larger but means one build and one Python version.
5. **When does Django 5.2 land?** 4.2 is past end of life (doc 13 §5; round 107). **Recommendation:** step 3b, before the VM chain, so the Lambda image starts on 5.2. **Trade-off:** 4.2 stays on the public admin through steps 1 and 2 (roughly six months); pulling it into step 1 shortens that but delays part C by about 2-3 weeks.
6. **When to move to the Pi, and which Pi?** Rounds 91 and 94-95 put the first move right after NSW, once stats are final, as a rehearsal; the agreed order puts database hosting in step 3. **Recommendation:** keep the order, unless the EC2's cost matters: DB2, DB3 and DB5 are mostly the maintainer's console time plus one runbook PR, so they could run right after NSW without crowding the review queue. Either way, use a separate Postgres instance (or at least a separate database and roles) from staging's, so the staging refresh script can never touch production. **Trade-off:** moving early saves the EC2 bill and rehearses sooner, but mixes console work into the small block. **Ruled out (maintainer, 2026-12-06): Aurora Serverless v2.** Mapa and the maintainer's other projects will run off the same database all year, so it would never pause at 0 ACU between elections; awake it costs at least about US$73 a month (0.5 ACU), against the Pi. The Pi stays the off-season host, and this question is only about timing and which Pi. The write-up, kept for the record: replace the Pi with **Aurora Serverless v2 all year, with auto-pause** (minimum 0 ACU; [AWS docs](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html)). Sydney prices (AWS Price List, 2 Dec 2026): US$0.20 per ACU-hour (1 ACU is about 2 GiB), with a 0.5 ACU minimum when awake, so about US$73 a month if it never pauses; storage US$0.11/GB-month, I/O US$0.22 a million; no instance charge while paused. It pauses after a configurable idle time with no user connections and resumes in roughly 15 s (longer after a long pause). Provisioned Aurora's smallest PostgreSQL size is `db.t4g.medium` at US$0.113/hr (RDS `db.t4g.small` is US$0.051/hr). **For:** no Pi, no home Postgres open to the internet, no twice-per-election move (DB5, DB7, DB8, DB9 and their rehearsals), the same database in the VPC all year. **Against:** election periods cost about twice RDS (about US$220-330 for 3 months against about US$120); anything that connects routinely (the health check, crons, SM6's stale sweep, the ops dashboard) keeps it awake, so those must stop touching the database off-season or the saving disappears; and admin waits for a cold resume off-season. A hybrid (RDS in elections, a paused Aurora off-season) isn't worth it: two engines and still a move. So the real choice is **RDS plus the Pi with moves** against **Aurora Serverless v2 all year**.
7. **What does the Terraform import cover?** **Recommendation:** the Cloudflare zone's remaining settings, with the managed database built in Terraform from the start (DB6). Don't import the VM or the database EC2, since both are being retired. **Trade-off:** this narrows round 77 (which named both); they stay hand-managed until switched off.
8. **Email and Discord from code in the VPC** (ingest's per-batch ping, cron emails, admin emails once in Lambda). **Recommendation:** JB14's outbox: VPC code writes to SQS (its dual-stack endpoint was checked, doc 16 §3.1) and a non-VPC Lambda sends. CloudWatch alarms use SNS as decided. **Trade-off:** one more small queue and function, against relying on an SNS endpoint from the VPC whose IPv6 hasn't been checked, or a NAT (ruled out).
9. **Consider moving off Mailgun?** (last, §7.9) **No recommendation yet:** decide after the VM work, when JB14's outbox shows what the stopgap costs to run. **Trade-off:** staying on Mailgun keeps `MailgunEvents`, the webhook and SM7/SM18 as built, but keeps the outbox for email; moving (for example to SES) removes the email outbox and gives a dual-stack provider, but rebuilds the event log and changes the notifier.
10. **The federal freeze.** **Recommendation:** fixes only from the day the next federal election is called, with loading and publishing fixes exempt (as round 121 did for NSW), plus the polling-day change freeze (round 37). NSW froze 4 weeks before polling day (round 102), but a federal election can be called with only about five weeks' notice. **Trade-off:** a longer freeze if the campaign is long.
11. **Where does the health check go when `backend.` is removed?** **Recommendation:** the admin host (Z2), behind the same nginx and Cloudflare. **Trade-off:** it still checks only the VM and database, which is what it's for; once admin is a Lambda (AD), it moves again.

## 10. Not in this plan

Other doc 15 §13 items, planned with their own work: card-loading refinements beyond LS (round 133), the per-IP limit and idempotency keys in the submit function and bulk decline (part C follow-ups), emailing only verified addresses, log tiering and querying the Logpush logs (round 146), the privacy items (IP retention, scrubbing emails on staging refresh, the analytics review), moderator roles, a backup admin and a full runbook, shadow mode and extended load tests, and the ops dashboard's status endpoint (round 160).
