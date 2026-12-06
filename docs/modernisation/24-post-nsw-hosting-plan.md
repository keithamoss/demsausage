# 24. Post-NSW back end and hosting plan

Status: **draft, 2026-12-06.** For the maintainer to review after the NSW review week. It plans doc 15 §13's back-end and hosting items from after NSW (polling day 27 March 2027) to a possible federal election from August 2027. Nothing here is built.

## 1. Purpose and how to use it

- **[Doc 15](15-serverless-public-site.md) is the design** and wins where this doc differs. Its §13 (post-NSW list) and §7 (platform) are the source for everything here; "round N" points to [the decision log](15-decision-log.md).
- **[Doc 16](16-retiring-the-vm-sketch.md) is an advisory sketch** of retiring the VM. It's partly superseded: where it and doc 15 differ, doc 15 wins. Its details are used here only where doc 15 hasn't decided otherwise, and they're marked as recommendations, not decisions.
- **Part C (the serverless write path) is planned in [doc 23](23-part-c-issues-draft.md)**, drafted separately. This doc treats it as a dependency and doesn't re-specify it.
- **This doc is the *how and when*** for the rest: database hosting, getting jobs and admin off the VM, and the post-NSW items that sequence with them. Each workstream lists issue-sized items (one line each, sized S, M or L) to expand later into issues in [doc 18](18-part-a-issues-draft.md)'s format.
- **Decisions still needed are in §9**, each with a recommendation and its trade-off.

## 2. Where things stand after NSW

From doc 15 and the merged NSW work (`claude/nsw-trial`):
- **Reads** come from S3 through Cloudflare and CloudFront. They don't depend on the VM.
- **The DigitalOcean VM** runs Django 4.2 on Python 3.10: admin, the public write routes on `backend.`, the health route, RQ with two queues and workers (publishing; screenshots and the loader, A13), Redis, rq-dashboard, Selenium and Firefox for the map image, and crond for the daily pending-stall reminder (`app/sausage/cron/`).
- **Postgres** is on the AWS EC2 instance shared with Mapa, reached over an IP allowlist. TLS is set by `DB_SSLMODE` (A18), `require` once both databases serve TLS (inputs §13).
- **Email** is Mailgun, with its webhook on the admin host.
- **Terraform** manages only what the project added (round 77): the account baseline, the static-site stacks, the CloudFront Function, the VM's IAM user and every Cloudflare record.
- **Staging** runs on the Raspberry Pi through Cloudflare Tunnel, behind Access.

## 3. Goal and deadline

- **Next deadline: the federal election,** which can be held from **7 August 2027** and no later than 20 May 2028 (round 94). It's the biggest load.
- **Must land before it (round 95): part C and the managed election-period database.** Retiring the VM can wait.
- **The call can come with only about five weeks' notice,** so everything needed for the federal election should be live by a **federal-ready gate at the end of June 2027** (§6), not planned back from a polling day.
- Doc 21 §8 draws the VM-retired target as after the federal election. This plan does the same unless the election is called late (§6, scenario B).

## 4. Decided and open

**Decided** (doc 15 §13 and the rounds cited):

| Topic | Decision |
|---|---|
| Election-period database | A managed Postgres service with PostGIS, billed by the hour so it runs only around each election: RDS or DigitalOcean (round 94). Costed at the 2 GB tier, resized only if load tests or the federal loader need it (round 102); sizing waits on Federal 2025's CloudWatch figures (round 103, inputs §7). |
| Between elections | Democracy Sausage's database lives on the maintainer's Raspberry Pi (rounds 89, 91). A Pi outage off-season is acceptable: reads come from static files and only admin work stops. The Pi's backups are already handled (round 91). |
| Moving the database | A timed, rehearsed `pg_dump`/restore runbook with writes paused (round 88). To the election host before the loader runs; back a few weeks after polling day once stats are final (round 91). The first move to the Pi is right after NSW, as a rehearsal (rounds 94-95). |
| Reaching the Pi | Over IPv6 with an allowlist and TLS: one router firewall rule plus `pg_hba.conf` limited to the VM's and (later) the VPC's IPv6 ranges, `sslmode=require`. No tunnel; the static home prefix means no DDNS (rounds 92-93). |
| Mapa | Mapa's app stays serverless; only the database it shares moves to the Pi (round 120). |
| Publish trigger | Off RQ: SQS on commit plus a 1-minute scheduled sweep, no always-on process; remove Redis, the RQ worker and rq-dashboard (round 83). Doc 13's LISTEN/NOTIFY publisher is skipped. |
| Map images | Doc 14's Pillow render on a cached Mapbox basemap replaces Selenium, Firefox and geckodriver. It reads the published points file, not Postgres, so it runs outside the VPC with Mapbox access (round 86). Apply to Mapbox's non-profit programme (doc 14 §4). |
| Loader | Lambda or Fargate, decided by a federal load's measured run time (round 84, inputs §12). The `Import` model (doc 13 §4.6) is on the post-NSW list. |
| Commands and schedules | Management commands underneath; a GitHub Actions "Run command" workflow as break-glass when admin is down; EventBridge through a management Lambda for scheduled ones (rounds 85, 87). |
| Egress | Mailgun, Discord and Mapbox are IPv4-only (doc 16 §3.1). No NAT gateway (§14). Email moves to SES (dual-stack); urgent alarms go CloudWatch → SNS → a non-VPC Lambda → Discord (rounds 85, 87). |
| Admin | Fully serverless on Mapa's pattern, then retire the VM (doc 15 §13). |
| Terraform | Import the existing infrastructure after NSW (round 77). |
| Python and Django | A2 (Python 3.12) lands before or with part C (round 155, doc 15 §6.5). Django 5.2 LTS after NSW (rounds 34, 80). |
| Alarms | After NSW (round 155): publish lag, a Sentry rule on write-route 5xx spikes, a budget-to-Discord forwarder, part C's alarms (doc 23), and email bounce and complaint alarms (round 65). |
| Also on the list | Security headers at the CDN, CSP report-only first; deleting the legacy frontends and dead folders (round 72); a failure drill on staging (round 103). |

**Open** (§9): RDS or DigitalOcean; the cut line between before and after the federal election; Lambda or Fargate for the loader; the admin Lambda's details; when to move to the Pi and which Pi; SES timing; Discord from VPC code; the Terraform import's scope.

## 5. Workstreams and dependencies

| # | Workstream | Needs | Before federal? |
|---|---|---|---|
| C | Part C, serverless writes (doc 23) | UP1 (A2) | **Must** (round 95) |
| DB | Database hosting and the move runbook | Sizing inputs; VPC first if RDS (§9 Q1) | **Must** (round 95) |
| UP | Python 3.12 and Django 5.2 | none | A2 must (with C); Django 5.2 recommended (Q6) |
| EA | Email (SES) and alarms | VPC-free; part C for its alarms | Alarms with C must; SES per Q5 |
| HY | Security headers and deleting legacy frontends | none | Recommended (small) |
| JB | Jobs off the VM: map images, publish trigger, loader, cron | VPC for in-VPC pieces; SES for cron emails from the VPC | Pillow recommended (Q2); the rest after |
| AD | Admin to Lambda, retire the VM, Terraform imports | C, JB, EA (SES), VPC | After (Q2) |
| DR | Rehearsals and drills (§8) | DB, C | **Must** |

```mermaid
flowchart LR
  UP1["UP1 Python 3.12 (A2)"] --> C["Part C (doc 23)"]
  UP2["UP2 Django 5.2 LTS"]
  DBin["DB1 sizing and TLS inputs"] --> DB["DB managed database + move runbook"]
  VPC["VP1 dual-stack VPC, no NAT"] -. if RDS .-> DB
  DB --> R1["DR rehearsal: EC2 to Pi"]
  DB --> R2["DR rehearsal: Pi to managed + sizing load test"]
  C --> FD["DR failure drill on staging"]
  C --> AL["EA part C alarms"]
  R2 --> GATE{{"Federal-ready gate, end of June"}}
  FD --> GATE
  AL --> GATE
  UP2 -.-> GATE
  IMG["JB Pillow map images"] -.-> GATE
  GATE --> FED(["Federal election"])
  SES["EA SES + event log"] --> AD
  VPC --> ML["JB management Lambda + Run command"]
  VPC --> PUB["JB publish trigger on SQS + sweep"]
  LM["JB7 measure a federal load"] --> LD["JB loader on Lambda or Fargate"]
  ML --> AD["AD admin in Lambda"]
  PUB --> RQX["JB remove Redis, RQ, rq-dashboard"]
  LD --> RQX
  IMG --> RQX
  C --> AD
  AD --> VMX["AD retire the VM, Terraform imports"]
  RQX --> VMX
  FED --> VMX
```

Solid arrows are hard dependencies; dotted ones are recommended before the gate but not required.

## 6. Timeline

Two scenarios: **A**, the federal election in August-September 2027 (planned for); **B**, called later, up to May 2028, which leaves room to retire the VM first.

| When (2027) | Work | Gate |
|---|---|---|
| **Mon 29 Mar - Fri 2 Apr** (review week) | Post-NSW review (doc 20 M14). The maintainer answers §9. First issue batch created. DB1 inputs sent. | P0 |
| **April** | UP1 (A2) first; part C starts (doc 23). DB2-DB4. HY1 (headers, report-only), HY3 (legacy frontends). JB3 Mapbox application, in time for the May review round. JB7 loader measurement. EA1 SES identity and production access request (if Q5 says before). | |
| **Late April - early May** | DB5: rehearsal 1, production EC2 → Pi, once NSW stats are final (round 91). The runbook fixed from what breaks. | P1 |
| **May** | Part C continues. UP2 Django 5.2 (if Q6). VP1 VPC (if RDS). DB6 managed database in Terraform. JB1-JB2 Pillow renderer. EA5 Discord alarm path; EA7-EA8. | |
| **June** | Part C on staging, then production (doc 23). DB7: rehearsal 2, Pi → a throwaway managed database, with DR3's sizing load test. DR2 failure drill on staging. JB4 Pillow live. EA part C alarms live. DR4 federal dress rehearsal on staging. | |
| **End of June** | **Federal-ready gate (P2):** the list below all ticked. | P2 |
| **July** | Buffer and fixes. From the day the election is called: code freeze (fixes only; loading and publishing fixes exempt, as round 121 did for NSW), DB8 move to the managed database before the loader runs. Scenario B: start JB5 and the AD chain here instead. | |
| **Polling day and after** | Polling-day change freeze, as for NSW (round 37). DB9 move back to the Pi a few weeks after polling day, once stats are final; destroy the managed database. Then the VM chain: JB5, JB8-JB13, AD1-AD11. | P3 |

**Federal-ready gate (P2), end of June:**
- part C live on production (doc 23's own go/no-go), with its alarms;
- A2 on staging and production;
- the move runbook rehearsed in both directions (DB5, DB7), and the managed database's size set from DR3;
- the failure drill (DR2) and the federal dress rehearsal (DR4) done on staging, and the runbooks fixed;
- the federal election runbook updated for the database move and part C;
- if Q6 says so, Django 5.2 on production at least four weeks before the gate.

## 7. Issue-sized items

One line each. Sizes: **S** under a day of agent work plus a short review; **M** a few days; **L** a week or more, or several PRs. "Maintainer" marks console or home-network steps that agents can't do (round 119).

### Part C (doc 23)
Planned in doc 23. Items here that touch it: UP1 before or with it; EA's part C alarms; DR2's failure drill after it reaches staging. When part C lands, `backend.` and Django's public stall endpoints are removed (doc 15 §6.0a), which shrinks what the VM serves to admin, ingest and jobs.

### DB. Database hosting
- **DB1 (S, maintainer):** send inputs §7 (Federal 2025 peak CPU, credits, connections, database size) and §13 (`ssl` on production and the Pi).
- **DB2 (S, maintainer):** prepare the Pi's Postgres: the same or newer Postgres and PostGIS major versions as production, `ssl = on`, the router firewall rule and `pg_hba.conf` allowing only the VM's IPv6 address (round 93), backups confirmed.
- **DB3 (M):** `docs/runbooks/database-move.md`, both directions: pause writes, dump, restore, check row counts and `publish_status`, switch `DB_HOST`, resume; timings recorded; the rollback is pointing `DB_HOST` back at the untouched source.
- **DB4 (S):** a way to pause writes for a move: before part C, the pre-made "pause submissions" Cloudflare rule (doc 15 §13, round 110) plus a note to admins; with part C, stop ingest and let SQS hold submissions (14-day retention, doc 15 §6.6).
- **DB5 (M, maintainer):** rehearsal 1, production EC2 → Pi after NSW, timed; fix the runbook.
- **DB6 (M):** the chosen managed database in Terraform (Q1): PostGIS, TLS enforced, the allowlist (VM, the Pi for moves, the VPC's `/64`s later), automated backups, created and destroyed by PR around each election.
- **DB7 (M, maintainer):** rehearsal 2, Pi → a throwaway managed database, timed; DR3 runs against it; then destroyed.
- **DB8 (S, maintainer):** the federal move, Pi → managed, before the federal loader runs.
- **DB9 (S, maintainer):** the move back a few weeks after polling day, once stats are final; destroy the managed database.
- **DB10 (S, maintainer):** switch off the shared database EC2 once Mapa's database has also moved (round 88, corrected in round 120). Coordinated with Mapa's own repo.

### UP. Python and Django
- **UP1 (M):** A2, Python 3.12, as drafted in doc 18 (minimal: the base image and only the bumps 3.12 needs, round 105). Before or with part C.
- **UP2 (L):** Django 5.2 LTS and the dependency bumps it needs; rename `filter_class` to `filterset_class` where touched (doc 15 §6.3a).
- **UP3 (S, maintainer):** rotate the VM's IAM keys (round 150).

### EA. Email and alarms
- **EA1 (S):** SES in Terraform: domain identity, DKIM, and the SPF and DMARC records in `infra/cloudflare`; the maintainer requests production access.
- **EA2 (M):** Django sends through SES behind the same `send()` function, keeping the staging allowlist and timeouts inside it (round 85). Part C's notifier follows doc 23.
- **EA3 (M):** SES event publishing to CloudWatch Logs as the email event log (doc 15 §6.5), replacing `MailgunEvents`; retire the Mailgun webhook.
- **EA4 (S):** bounce and complaint alarms (round 65).
- **EA5 (S):** the alarm path: CloudWatch → SNS → a non-VPC Lambda → the existing Discord channel (round 87).
- **EA6 (S):** budget-to-Discord forwarder on the same path (round 155).
- **EA7 (S):** publish-lag alarm (round 155; round 21 set "over 2 minutes"). The metric's source is decided in the issue, for example the publish job's JSON log line.
- **EA8 (S, maintainer):** a Sentry alert rule on write-route 5xx spikes (round 155).
- Part C's dead-letter, backlog, function-error and Turnstile fail-open alarms: in doc 23, on EA5's path.

### HY. Edge and repo hygiene
- **HY1 (M):** security headers at the CDN for the public site: Content-Security-Policy in report-only mode (allowing Google Analytics, Cloudflare Web Analytics, Mapbox, Sentry and the write API), HSTS and the rest (doc 15 §13). Recommended in the static-site module, so admin gets it later.
- **HY2 (S):** enforce the CSP after a clean report-only period.
- **HY3 (M):** delete `admin/`, `public/`, `admin-legacy/`, `public-legacy/` and other dead folders, with their CI and Dependabot entries (round 72).

### VP. VPC foundation (Mapa's pattern)
- **VP1 (M):** a dual-stack VPC with no NAT gateway, IPv6 subnets, and free gateway endpoints for S3 and DynamoDB, in Terraform (doc 15 §7.2). Needed first if RDS is chosen (an RDS instance lives in a VPC).
- **VP2 (S):** a pathfinder Lambda in the VPC that connects to the Pi's and the managed database over IPv6 with TLS, and to the AWS dual-stack endpoints, proving the path before anything depends on it (doc 16 §3.1 checked AAAA records, not working paths).

### JB. Jobs off the VM
- **JB1 (M):** port `getIconForNoms()` and `getDetailedIconsForNoms()` to Python, with a shared fixture test against the TypeScript (doc 14 §5).
- **JB2 (M):** the Pillow renderer: cached basemap, icons drawn from the published points file, a golden-image test (doc 14 §3, round 86).
- **JB3 (S, maintainer):** apply to Mapbox's non-profit programme (reviews in May and November; doc 14 §4). If refused, doc 14's fallbacks apply.
- **JB4 (M):** run the renderer as a non-VPC Lambda after each publish, writing through the same keys as A24; remove Selenium, Firefox, geckodriver, the screenshot job and the staging Access-cookie handling.
- **JB5 (L):** the publish trigger on SQS: `queue_election_publish()` sends on commit (only the enqueue line changes, doc 16 row 2); a 1-minute EventBridge sweep re-queues any election with `published_version < data_version`; a consumer runs `publish_election()` (round 83). Where the consumer runs is Q2.
- **JB6 (L):** the `Import` model (doc 13 §4.6): upload to S3 with a presigned URL, process, review, approve, apply, with progress in the row instead of RQ job meta.
- **JB7 (S, maintainer + agent):** measure a federal load: inputs §12's timings, plus a `synthetic_federal` load on staging.
- **JB8 (M):** the loader runner on Lambda or Fargate (Q3).
- **JB9 (S):** turn `cron.py` (heartbeat email and pending-stall reminder) into a non-interactive management command with `--json` (AGENTS.md rule).
- **JB10 (M):** the management Lambda: the Django image, an allowlist of commands, no URL, invoked only by EventBridge Scheduler and GitHub Actions through OIDC (doc 16 §2).
- **JB11 (S):** the "Run command" workflow: manual dispatch by the maintainer, choosing from the allowlist (rounds 85, 87).
- **JB12 (S):** EventBridge schedules for JB9's daily command and JB5's sweep; remove crond from the image.
- **JB13 (M):** remove Redis, the RQ workers, rq-dashboard, `django-rq`, their env vars, containers, CI services and entrypoint waits (doc 13 §5 step 6), once JB4, JB5 and JB8 are live.

### AD. Admin and retiring the VM
- **AD1 (M):** Django settings for Lambda: WhiteNoise for static files, logs to stdout, a read-only filesystem, host handling behind CloudFront (doc 16 §2, §5).
- **AD2 (M):** one Lambda image for Django, admin and management (GDAL/GEOS plus the Lambda Web Adapter, doc 16 row 14), built in CI and kept in ECR (round 79).
- **AD3 (M):** the admin Lambda in the VPC with reserved concurrency (about 10, doc 16), behind CloudFront with Origin Access Control on its function URL (Q4).
- **AD4 (M):** the admin SPA on S3 and CloudFront through the static-site module, with `/api/*` on the same host so cookies and CSRF are unchanged (doc 16 §2).
- **AD5 (S):** check the federal CSV export against Lambda's 6 MB response limit; stream it or redirect to a presigned URL if over.
- **AD6 (S):** migrations run through the management Lambda in the deploy workflow.
- **AD7 (S):** login callbacks (Google, and Microsoft if A19 kept it) on the new admin origin, checked on staging.
- **AD8 (M):** staging admin on Lambda against staging's database on the Pi; the timed admin-host flip rehearsed on staging (DR5).
- **AD9 (S):** flip the production admin host to CloudFront; the VM stays up a week as the fallback.
- **AD10 (M):** retire the VM: copy its nginx access logs to the log bucket first (they're kept forever, doc 15 §7.5); remove the VM's nginx config, deploy workflows and IAM user; destroy the droplet.
- **AD11 (M):** Terraform imports for what's left by hand (round 77; scope in Q8).

## 8. Risks, rehearsals and drills

| Risk | Signal | Fallback |
|---|---|---|
| The federal election is called for August | Announcement in early July | Everything federal is in by the end-of-June gate; the VM chain waits until after |
| Part C is late (doc 23) | Not on staging by early June | The NSW baseline (Django through `backend.`) still works; tell the maintainer early, since round 95 makes part C a must |
| A database move loses or corrupts data | Row counts or `publish_status` differ after restore | The source is left untouched until checks pass; point `DB_HOST` back |
| Postgres or PostGIS versions differ between the EC2, the Pi and the managed service | DB2's version check | Restore into the same or a newer major version; upgrade the Pi first |
| The managed database is too small | DR3's sizing test | Resize (both bill hourly); round 103 already questioned 2 GB |
| RDS costs exceed the AWS account's US$20 budget | About US$37-40 a month at 2 GB (round 95) against the budget in doc 15 §2 | Raise the budget for election months, or choose DigitalOcean (billed separately) |
| DigitalOcean's Sydney price or PostGIS support isn't as listed | The check in Q1 | Choose RDS |
| IPv6 from the VPC doesn't work end to end | VP2 fails | Fix before anything depends on it; the VM keeps those jobs |
| The home IPv6 prefix changes | The Pi unreachable from the VM | Update the allowlists and `DB_HOST`; off-season outages are acceptable (round 91) |
| Django 5.2 regressions | CI or staging failures | Land it by May so there's time; or defer it past the federal election (Q6) |
| The loader doesn't fit Lambda's 15-minute cap | JB7's timings | Fargate, or keep the loader on the VM until it's retired |
| SES production access is slow | No answer within a week | Keep Mailgun; request early in April |
| Mapbox's non-profit support isn't granted | The May or November review | Doc 14's self-hosted or hosted basemap fallbacks |
| Losing the VM's nginx logs at retirement | AD10's checklist | Copy them before the droplet is destroyed |

**Rehearsals and drills:**
- **DR1, database move rehearsals:** DB5 (EC2 → Pi, after NSW) and DB7 (Pi → managed, throwaway), each timed, with the runbook fixed after each. The federal move (DB8) is then the third run.
- **DR2, failure drill on staging (round 103):** with part C on staging, stop staging's Django and then its database: reads keep serving, submissions queue in SQS, the health check and part C's alarms fire in Discord, and everything catches up when it's back. Repeat with the Pi offline. Fix the polling-day runbook from what breaks.
- **DR3, sizing load test:** a federal-size load against a temporary production-sized clone with synthetic data (rounds 104, 140), on DB7's managed database. Sets its size.
- **DR4, federal dress rehearsal on staging:** as NSW's M11: a `synthetic_federal` load, publishing under load, the runbooks used and fixed.
- **DR5, admin flip rehearsal on staging** (after the federal election): staging's admin host moved to Lambda, timed, before production.

## 9. Questions for the maintainer

1. **RDS or DigitalOcean Managed PostgreSQL?** **Recommendation: RDS**, sized from inputs §7. It's in the same account and region as the Lambdas: reachable from the no-NAT VPC, in Terraform, with IAM, and it's what the VM-retired target needs. **Trade-off:** about 20% dearer (about US$115-120 against US$91 for a 3-month federal period at 2 GB, round 95), it needs the VPC (VP1) first, and at about US$37-40 a month it goes over the US$20 AWS budget in election months, so the budget is raised for those months. DigitalOcean is cheaper and needs no VPC, but is reached across the internet, and its Sydney pricing and PostGIS support are unconfirmed.
2. **Where's the cut line before the federal election?** **Recommendation:** before it, only part C, the database work, A2, the alarms and drills, plus the small low-risk items (security headers report-only, legacy deletion) and the Pillow map image (it removes Selenium's flakiness and the staging Access workaround). Keep RQ, the loader and admin on the VM for the federal election, and retire the VM after (scenario A). The publish consumer then moves straight to a VPC Lambda after the election, rather than to the VM first. **Trade-off:** the VM stays a single point of failure for admin and publishing during the federal election (reads and, with part C, submissions survive it), in exchange for no new moving parts in the hot path.
3. **Lambda or Fargate for the loader?** **Recommendation:** decide from JB7. Lambda if a federal load is well under its 15-minute cap; otherwise Fargate. **Trade-off:** Lambda reuses the Django image and needs no new service, but a growing load could hit the cap; Fargate has no cap but adds a task definition, a cluster and its networking. The run is one transaction either way (`loader.py:2091`).
4. **The admin Lambda's details** (doc 16's sketch). **Recommendations:** (a) a function URL with Origin Access Control behind CloudFront, not Mapa's open function URL and not API Gateway; (b) one image for admin and the management Lambda; (c) reserved concurrency of about 10, so admin can't exhaust database connections; (d) sessions stay database-backed, and OAuth callbacks stay on the admin hosts (round 64). **Trade-off:** a function URL caps requests and responses at 6 MB (hence AD5) and has none of API Gateway's throttling; one image is larger but means one build and one Python version.
5. **SES before or after the federal election?** **Recommendation:** before, only if doc 23 builds part C's notifier on SES; otherwise after, with AD, since Mailgun works from the VM and from non-VPC functions. **Trade-off:** switching providers before a big election adds risk; waiting means part C may first ship on Mailgun and change later.
6. **Django 5.2 before the federal election?** **Recommendation: yes, in May**, at least four weeks before the gate. 4.2 is past end of life (doc 13 §5; round 107), and admin stays public on the VM. **Trade-off:** an upgrade in the months before the biggest election, against running an unsupported Django through it.
7. **When to move to the Pi, and which Pi?** **Recommendation:** late April or early May, once NSW stats are final and the review is done, leaving May and June to rehearse the move back. A separate Postgres instance (or at least a separate database and roles) from staging's, so the staging refresh script can never touch production. **Trade-off:** moving later keeps the EC2 bill running and squeezes the rehearsals; moving earlier risks moving before NSW corrections are done.
8. **What does the Terraform import cover?** **Recommendation:** the Cloudflare zone's remaining settings, and the managed database built in Terraform from the start (DB6). Don't import the VM or the database EC2, since both are being retired. **Trade-off:** this narrows round 77 (which named the VM and the database): they stay hand-managed until they're switched off.
9. **Discord pings from code in the VPC** (part C's per-batch ingest ping, once ingest is a Lambda). **Recommendation:** VPC code writes to an SQS queue (its dual-stack endpoint was checked, doc 16 §3.1) that a non-VPC Lambda posts to Discord; CloudWatch alarms use SNS as decided. **Trade-off:** one more small queue and function, against relying on an SNS endpoint from the VPC whose IPv6 support hasn't been checked.

## 10. Not in this plan

Other doc 15 §13 items that don't sequence with the hosting work, planned separately: the public site's speed work, card refinements, content-hashed cards, the generated file-shape contract, OpenFreeMap (doc 17), offline support, Playwright, the open-data feed, the per-IP limit and idempotency keys, bulk decline, verified-email checks, per-stall email events, Dependabot for Terraform and Actions (round 152), protecting `staging` (round 119), log tiering and Logpush queries, the privacy items (including scrubbing emails on staging refresh), moderator roles, a backup admin, and shadow mode. The ops dashboard's status endpoint is decided once it's settled where the dashboard lives (round 160).
