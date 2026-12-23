# 23. Part C issues: the serverless write path (draft for review)

Status: **draft, 2026-12-06.** For the maintainer to edit before any issues are created. Once agreed, each becomes a GitHub issue with the label **part-c**, under a milestone for the federal election (the NSW 2027 milestone only if part C is pulled into NSW).

**Scope.** Part C replaces Django's public stall endpoints with **one Python function** on AWS behind Cloudflare and CloudFront, with routes for submit (which also sends the confirmation email), read, edit and opt-out, writing each stall's current details to a private S3 bucket of edit files and its messages to an SQS queue that Django on the VM pulls into Postgres (doc 15 §6.0a-§6.6, §7.2). It's a **stretch for NSW** (built for NSW only if parts A and B finish early, rounds 45, 139) and **must land before the next federal election** (round 95). **There's no date:** NSW is expected to be the only election in 2027 (maintainer, 2026-12-06), which replaces doc 15 §13's "possibly from August 2027". The managed election-period database, which must also land before the federal election, is not part C and isn't covered here.

**Priority and definition of done (maintainer, 2026-12-06):** after NSW, the small block comes first ([doc 24](24-post-nsw-hosting-plan.md) step 1), then part C as the **first major item** (doc 24 step 2). It's done when **the public site has no direct reliance on the VM**: no request from the public site or an embed reaches Django or the VM. In practice that's C25 (the site writes to the functions in production) followed by C26 (`backend.` and Django's public stall endpoints removed). The order below is the shortest path to that. [Doc 24](24-post-nsw-hosting-plan.md)'s plan, written alongside this one, uses the same milestone; keep the two consistent.

**What still reaches the VM on `claude/nsw-trial`** (audited 2026-12-06):
- **Through `backend.`:** stall submit, the token-checked stall read for the edit page, edit (`update_and_resubmit`), all via `VITE_API_BASE_URL` in `public-redesign/src/app/services/api.ts` and `stalls.ts`; and the opt-out link in Django's emails (`/api/0.1/mail/opt_out/` on `backend.`, A23). Part C replaces all four (C10, C11, C13, C18, C19), then C26 takes `backend.` off the VM (it stays only as a Cloudflare redirect for old opt-out links).
- **Not the VM:** map images and the og:image (`/api/0.1/map_image/{id}/`, `current_map_image/`) are on the public domain and served from S3 through the CloudFront Function's rewrite (A24, D5). Embeds read the same published files (B10). Every other read comes from `/data/...` or the compat copies (part B, A16). No extra issue is needed.
- **Indirect, not a request:** the VM still writes the published files (the RQ publish chain) and renders map images (Selenium). If the VM is down, the site keeps working on the last published data. Moving those off the VM is doc 15 §13 work (publish trigger off RQ, Pillow map images), not part C.

**Sources:** doc 15 §6.0a-§6.6 (the design), §7 (platform, reaching Postgres), §13 (post-NSW list) and §14 (dropped ideas); doc 09 (the first write-path plan; superseded where doc 15 differs, §12); doc 16 (advisory, partly superseded); doc 06 (the security findings). Doc 15 wins wherever these differ. Code references are to `claude/nsw-trial` (every NSW branch merged) as of 2026-12-06; re-check them before editing.

**How to read this:** the same as [doc 18](18-part-a-issues-draft.md). Each issue is written to be picked up cold. An issue is ready to start when its **Ready when** line holds. Estimates: **S** about a day of agent work and a short review, **M** two to three days, **L** a week or a long review.

---

## Decided

From doc 15 (with rounds) and the maintainer's answers (6 Dec 2026, including the architect review's decisions). Where they differ, the maintainer's newer answer wins and the round it replaces is named.

**Shape**
- **One function** (maintainer, 6 Dec 2026, replacing doc 15 §6.1's five functions). It routes on method and path: submit, read, edit and opt-out, plus a daily "sweep" event that deletes closed elections' edit files, with the confirmation email sent inline from submit. One container image in ECR, keeping the last ~10 (rounds 78-79). Provisioned concurrency of 1 around polling day is a Terraform variable flipped by PR (rounds 79-80), without load-test sizing. There's **no separate notifier**, no async invoke, and no failure destination.
- **Front door:** one Lambda function URL as one **path behaviour on the public site's own CloudFront distribution** (for example `/api/stalls/*`). It's same-origin, so there's no CORS, no extra hostname and no certificate. This reverses §14's "CloudFront or a Worker in the write path" (rounds 147-148) for part C. **The CloudFront Function isn't attached** to that behaviour.
- **Secret header:** Cloudflare adds a secret header on the write paths (round 150's pattern), and the function rejects requests without it. The secret is in SSM. The visitor's IP comes from `CF-Connecting-IP`, which the header makes trustworthy. Cloudflare's rate-limit rule covers the write paths, 5 per 10 s per IP, all year (round 159).
- **No DynamoDB: edit files in S3** (see the decision record below).
- **Queue:** SQS standard queue plus a dead-letter queue. Both have 14 days' retention (round 31), `maxReceiveCount` 5 and SQS-managed encryption. Messages carry the full payload (round 19) with an exact schema-version match; anything else goes to the dead-letter queue (round 23). The submitter's IP sits in the queues, the dead-letter queue included, for up to 14 days.
- **Django on the VM pulls from the queue** (round 48), long-polling, within seconds (round 17).
- **Python 3.12** for Django and the function: A2 lands before or with part C (rounds 78, 116, 155). Shared package `shared/demsausage_core/` (round 84).

**Rules**
- One **hand-written JSON Schema** with a field allow-list (round 32). Submit is tightened to the stricter noms rules (round 32).
- The function computes the open rule itself (round 35). Run-out and red-cross tip-offs are polling-day only and can't be edited (round 26).
- **Turnstile** on submit and edit (rounds 7, 10), in managed mode (round 18). The token is fetched on Submit, with a retry message and no email fallback (round 35). It fails closed on a bad token and fails open if Cloudflare is unreachable (doc 09 §10.3). Test keys are used in dev and CI (round 29). There's **no in-function per-IP limit and no idempotency keys** (§6.4). The privacy page gets one line about Turnstile.
- **Ingest rules** (confirming §6.3a):
  - ingest rejects a booth that isn't ACTIVE or is in another election; archived booth ids go to the dead-letter queue;
  - an email failure doesn't roll back the stall;
  - before a polling-place reload, the queue is drained and ingest paused.
- **Accepted:** a booth rejected at ingest leaves the submitter with a 201, a confirmation email and a working edit link for a stall that never reaches Postgres. It's rare, and admins see it in the dead-letter queue.
- **Email can't be changed when editing.** This is a behaviour change: today `email` is in `StallsOwnerUserEditSerializer`. The edit message never carries the booth, location, election or email.
- **The submitter's IP reaches Postgres history** for submits and edits, through the queue message, never through the edit file (round 19).

**Links**
- **ULID public ids** (round 8). The ULID is used only in edit and opt-out links: ULID stall permalinks are out of scope.
- **Signed links with no separate token** (maintainer, 6 Dec 2026, replacing doc 15 §6.4's `token_urlsafe(16)`). An HMAC-SHA256 over the ULID, election id, state, `submitter_type` and a **purpose** (`edit` or `opt-out`), so a link for one purpose can't be used for the other.
- The links go on `/edit/{ulid}#...` and `/opt-out/{ulid}#...` (rounds 19, 20), with everything in the fragment (round 65). Edit links stop working when the election ends; opt-out links never do.
- **One key, in SSM**, separate from `SECRET_KEY` (round 9). Rotating it breaks every live link, opt-out links included. That's accepted and goes in the runbook; there's no dual-key support.
- **Old opt-out links** on `backend.` redirect to a site page saying the link has expired and how to opt out instead.
- Old edit links, and edit links for stalls submitted before part C, break (rounds 8, 37). There's no rollback to Django's public endpoints (§14).
- **Opt-out stays as designed:** it sets `mail_confirmed = False` on the stall, as today. No code reads the flag, but it's used downstream in the Mailchimp exports (maintainer confirmed).

**Email and alerts**
- **The confirmation email is sent inline by submit** (maintainer, 6 Dec 2026). Failures go to Sentry, and the request never fails after the queue send has succeeded, so a user's retry can't create a duplicate stall. It uses SES, as Django does by then: email moves from Mailgun to SES at the start of doc 24's step 1, before part C (doc 24 Q8-Q9, maintainer, 2026-12-20). **Unofficial stalls keep today's emails:** the submitter's own `location_info` name and address, and a link to the election's map page.
- **Django sends the "edit received" email at ingest**, plus approval emails as today (round 20).
- **The email pause switch** is an SSM parameter the function reads (round 18's switch; maintainer, 6 Dec 2026).
- **Alarms:**
  - two CloudWatch alarms to the current Discord channel, through doc 24's SM5 path: the dead-letter queue isn't empty, and the oldest message on the ingest queue is too old;
  - function errors and Turnstile failing open are Sentry alert rules, set up by the maintainer;
  - there's no custom metric (maintainer, 6 Dec 2026, narrowing rounds 21 and 81).
- **Discord:** one ping per ingest batch, with the pending count from Postgres (rounds 8, 39).

**Testing, secrets and the rest**
- Function tests use pytest with moto in CI (settling round 78). Shadow mode and the load test are dropped (replacing rounds 7 and 21).
- Secrets are in SSM (round 40). Function logs go to CloudWatch with no expiry (rounds 40, 81). Sentry runs without default PII and strips link fragments (§6.6).
- There's no rebuild command: the edit bucket's versioning is the backup.
- **Each PR updates the runbook and `ARCHITECTURE.md`** where it changes how things run (AGENTS.md), so there's no separate runbook issue.

**Questions:** all 14 are answered (6 Dec 2026), and each answer is above. Question 5 (cleaning the store) is moot with no store. Question 6 (how the notifier is triggered) is superseded by the inline email.

---

## Diagrams (C4 style)

The decisions above as diagrams, updated 2026-12-23 for doc 24's answers: email through SES (doc 24 Q8-Q9, from the start of step 1, so before part C) and alarms through EventBridge to Discord (doc 24 SM5). Dashed lines are asynchronous. Doc 21 §7 shows the same stage among the rest of the system.

**System context:**

```mermaid
flowchart LR
  sub(["Submitter<br/>member of the public"])
  adm(["Maintainer and admins"])
  ds["<b>Democracy Sausage</b><br/>public site, write API,<br/>Django admin and publishing"]
  cf["Cloudflare<br/>DNS, WAF, rate limit,<br/>Turnstile"]
  ses["Amazon SES<br/>email"]
  dc["Discord<br/>pings and alarms"]
  se["Sentry<br/>errors, no personal data"]
  sub -- "views the map, submits and edits stalls,<br/>opts out" --> cf --> ds
  adm -- "triages stalls (admin host)" --> ds
  ds -- "confirmation, approval,<br/>decline, edit received" --> ses --> sub
  ds -- "per-batch ping, alarms" --> dc --> adm
  ds -. "errors" .-> se
```

**Containers:** one stalls function handles submit, read, edit and opt-out, routing on path, and sends the confirmation email itself. The site and the write API share one hostname, so the site never reaches the VM.

```mermaid
flowchart LR
  br(["Browser<br/>public-redesign SPA"])
  edge["Cloudflare edge<br/>rate limit, WAF, Turnstile,<br/>adds the secret header"]
  cfd["CloudFront<br/>site distribution"]
  site[("Site bucket<br/>SPA and published data")]
  fn["Stalls function<br/>submit, read, edit, opt-out,<br/>confirmation email, daily sweep"]
  eb[("Edit bucket, private<br/>{election_id}/{ulid}.json, no email or IP<br/>swept 7 days after the election closes")]
  q[["SQS ingest queue<br/>and dead-letter queue<br/>5 receives, encrypted"]]
  ebr["EventBridge<br/>daily sweep schedule, alarm rule<br/>to Discord, SES events to Django"]
  subgraph VM["VM, until retired (doc 24 step 3c)"]
    direction TB
    ing["Django ingest<br/>long-polls SQS"]
    dj["Django admin<br/>and publishing"]
  end
  pg[("Postgres<br/>RDS in elections, Pi between")]
  ses["Amazon SES"]
  dc["Discord"]

  br --> edge --> cfd
  cfd -- "/ and /data" --> site
  cfd -- "/api/stalls/*" --> fn
  fn -- "read and write" --> eb
  fn -- "send" --> q
  fn -- "confirmation" --> ses
  fn -. "booth snapshot" .-> site
  ebr -. "sweep event" .-> fn
  q -- "pull" --> ing --> pg
  dj --> pg
  dj -- "publish" --> site
  dj -- "approve, decline,<br/>edit received" --> ses
  dj -- "batch ping" --> dc
  q -. "dead letters, backlog<br/>(CloudWatch alarms)" .-> ebr
  ebr -. "API destination" .-> dc
  ses -. "email events" .-> ebr
  ebr -. "SES events (webhook)" .-> dj
```

- **SSM Parameter Store** holds the link key, the secret header, the Turnstile secret and the email pause switch. SES needs no key: the function's role may send from the site's identity.
- **ECR** holds the function image. The CloudFront Function isn't attached to `/api/stalls/*`.
- **Alarms:** two CloudWatch alarms (the dead-letter queue isn't empty, the oldest ingest message is too old) reach Discord through SM5's EventBridge rule and API destination, with no Lambda. Function errors and Turnstile failing open are Sentry alert rules.
- Cloudflare redirects **old opt-out links** on `backend.` to a "link expired" page.

**Submit:**

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant C as Cloudflare
  participant F as Stalls function
  participant E as Edit bucket
  participant Q as SQS
  participant M as SES
  participant D as Django ingest
  participant P as Postgres
  B->>C: POST /api/stalls/ with a Turnstile token
  C->>F: adds CF-Connecting-IP and the secret header
  F->>F: check the secret header, pause switch, Turnstile,<br/>schema, open rule and tip-off rules, assign a ULID
  F->>E: PutObject {election_id}/{ulid}.json (details and booth snapshot)
  F->>Q: SendMessage (stall, email, IP)
  alt the queue write fails
    F-->>B: error (the orphan file is harmless)
  end
  F->>M: confirmation email (the submission and a signed edit link)
  Note over F,M: an email failure goes to Sentry and never fails the request
  F-->>B: 201
  D->>Q: long-poll
  D->>D: a non-ACTIVE or other-election booth goes to the DLQ<br/>(the submitter keeps their 201, accepted)
  D->>P: insert the stall (Pending), the history row gets the IP
  D->>D: one Discord ping per batch
```

**Edit:**

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser (/edit/{ulid})
  participant F as Stalls function
  participant E as Edit bucket
  participant Q as SQS
  participant D as Django ingest
  participant P as Postgres
  B->>F: GET with the ULID, signed fields and signature
  F->>F: verify the HMAC (ULID, election, state, type, purpose edit)
  F->>E: GetObject {election_id}/{ulid}.json
  F-->>B: latest details and "where you submitted it"
  B->>F: POST the editable fields only, with a Turnstile token
  F->>F: verify the signature and Turnstile,<br/>refuse a finished election, run-out or red-cross
  F->>E: GetObject, merge the editable fields, PutObject
  F->>Q: SendMessage (ULID, editable fields, timestamp, IP)
  F-->>B: 200
  D->>Q: long-poll
  D->>P: update text fields only (never booth, location,<br/>status or email), back to Pending, history gets the IP
  D-->>B: "edit received" email through SES (Django has the address)
```

**Opt-out:**

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser (/opt-out/{ulid})
  participant F as Stalls function
  participant Q as SQS
  participant D as Django ingest
  participant P as Postgres
  B->>F: POST the ULID, signed fields and signature
  F->>F: verify the HMAC (purpose opt-out, no expiry)
  F->>Q: SendMessage (opt-out)
  F-->>B: done
  D->>Q: long-poll
  D->>D: stall not ingested yet? fail the message and retry later
  D->>P: set mail_confirmed=False on the stall (used by the Mailchimp exports)
  Note over B,P: old NSW-era opt-out links on backend. redirect to a "link expired" page
```

## Edit files in S3 (decision record, maintainer, 6 Dec 2026)

Doc 15's DynamoDB store and stateless links pre-filled from the published card were compared. The maintainer chose **edit files in S3**:
- **Submit** writes `{election_id}/{ulid}.json` to a **separate private S3 bucket**, then queues. The file holds the stall's details as sent, with no email or IP, plus a display snapshot of the booth's name and address. If queueing fails, the request fails (an orphan file is harmless).
- **Edit** checks its rules up front, reads the file, merges in only the editable fields, writes it back, then queues. The read-only fields (election, polling place, `location_info`, `submitter_type`) can't change in the file, even by the link holder. Last write wins.
- **Read** checks the signature and returns the file. An edit link always shows the latest details the submitter sent; old links show the current file too.
- **Django never writes or syncs the file.** On `claude/nsw-trial`, the edit serializer makes `polling_place`, `election`, `location_info` and `submitter_type` read-only, and `update_and_resubmit` refuses only run-out and red-cross tip-offs. So the function's up-front checks cover every edit rejection, and ingest has no edit-rejection path.
- **The bucket:**
  - versioning, which is the backup;
  - **deletion by a daily sweep** (maintainer, 6 Dec 2026, replacing "N days after the last write", which could delete a file someone submitted months earlier and comes back to edit):
    - keys are `{election_id}/{ulid}.json`;
    - a daily EventBridge schedule invokes the same function with a "sweep" event. The sweep reads the published `elections.json`, and for each election that closed for submissions more than a grace period ago (suggested 7 days), it deletes that election's prefix;
    - it uses the election-level open rule from the shared package, not state by state: the 3-hour spread is covered by the grace period;
  - **lifecycle rules:** noncurrent versions expire 30 days after they're replaced or deleted, and expired delete markers are cleaned up. One backstop rule deletes current versions 2 years after the last write, in case the sweep stops;
  - private, with no CloudFront access;
  - the function's role has `GetObject`, `PutObject`, `DeleteObject` and `ListBucket` on it (the last two for the sweep).
- **Booth snapshot:** Postgres can move a stall to another booth without touching the file, in three ways: an admin matching an unofficial stall (`MatchUnofficialStallView`), the loader's `migrate_unofficial_pending_stalls`, and a reload remapping stalls (`loader.py`). The edit page shows the snapshot as "where you submitted it". That staleness is accepted: the snapshot is display only.
- **Accepted gap:** changes an admin makes to stall details aren't reflected in the file. admin-redesign has no stall-detail edit today. A "resync edit files for active elections" admin button is a possible later item, not an issue here.
- **This changes:**
  - round 8: editing during an outage now works from the file;
  - round 26: the step that drops email and IP from the store after ingest is moot;
  - round 36 and the earlier PITR decision: replaced by versioning;
  - doc 15 §6.1, §6.3 and §7.1;
  - doc 21 §7.

---

## Alternative: direct edits through a database-connected Lambda (for decision at implementation)

**Status:** an alternative to the decided edit-file design, written up for the maintainer to choose between at implementation time (maintainer, 6 Dec 2026). Nothing above changes unless it's chosen.

**The idea:** read and edit go to a Lambda that reads and writes Postgres directly: Django's own code, running in Lambda. If the database is down, edits fail with a friendly "editing is unavailable right now, please try later" page. Once everything is on Lambdas the database is the only point of failure, and the maintainer accepts that risk for edits. Submits stay on the queue, so they keep working when the database is down.

**Flow:**
- `GET /api/stalls/{ulid}` and edit `POST`s go to the database-connected Lambda. CloudFront picks an origin per path pattern, so this is a second, more specific behaviour under `/api/stalls/` (for example `/api/stalls/*/edit`). The rate-limit rule and secret-header transform still cover it.
- The Lambda **checks the HMAC before any database access** (C3, purpose `edit`), then reads the **current** stall from Postgres. That's always accurate: admin changes and booth moves show, so no snapshot is needed.
- It updates the stall in one transaction, reusing today's `update_and_resubmit` rules and serializer: text fields only, back to Pending, run-out and red-cross refused, finished elections refused. History gets the IP from `CF-Connecting-IP`.
- The "edit received" email is sent straight to SES over its dual-stack endpoint, which a no-NAT VPC can reach (doc 24 Q8).

**What it removes:**
- the edit bucket, the sweep and the lifecycle rules (C6, C8, C11);
- the booth snapshot (C10, C19);
- the edit message type (C2);
- edit ingest (C16) and the merge logic (C11);
- the stale-display caveat.

**What it keeps:** submit through the queue and its ingest (C15), Turnstile, the secret header, and the signed links. Submit no longer writes a file.

**Opt-out:** going direct would be simpler, one less message type, but it would fail while the database is down. **Recommendation: keep it queued.** An opt-out link is clicked whenever someone reads an old email, and a privacy request that fails may never be retried. C13 and C15 already handle it.

**What it needs from doc 24:**
- **The VPC (VP1)**, with its IPv6 pathfinder (VP2).
- **A database the Lambda can reach:** the managed election database (DB6), and the Pi between elections. The Pi is reached over IPv6 with TLS, its `pg_hba.conf` and router rule allowing the VPC's IPv6 ranges (doc 24 §2).
- **Django in Lambda (AD1-AD3)**, so it's Django's own code, not a port.
- **Database credentials:** a password in SSM. IAM database auth works only for RDS, not for the Pi or DigitalOcean.
- **A least-privilege database role:**
  - `SELECT` on elections and polling places;
  - `SELECT` and `UPDATE` on stalls;
  - `INSERT` on the stalls history table;
  - nothing on users, sessions or admin tables.

  Django's ORM may touch a little more; check in the PR.
- **Reserved concurrency** (about 5) to cap connections: each Lambda container holds at most one connection, so connections never exceed the concurrency.
- **RDS Proxy:** not needed at this volume. Edits are a fraction of a peak of about 100 submissions a minute (doc 09 §8), a cap of about 5 connections is far below Postgres's default limit even with the admin Lambda's ~10, and a proxy adds cost and wouldn't front the Pi.
- **Cold starts:** the Django image with GDAL/GEOS is large, so expect a cold start of a few seconds on the edit page. Measure it in AD2. If it's too slow, a slim image or a little provisioned concurrency around polling day helps.

**Risks:**
- ⚠️ **The home database would face the internet between elections.** Between elections the database is on the Pi, so its Postgres would have to accept connections from outside the home network: over IPv6 from the VPC's range, through the router firewall rule and `pg_hba.conf`.
  - **This is new.** Today nothing outside reaches the Pi's Postgres. Doc 24's plan already opens it to the VM's single IPv6 address (rounds 92-93); this would widen that to the VPC's range.
  - The VPC's Amazon-provided IPv6 range is unique to us, so the rule can be tight. But it's still the home database exposed to the internet, and Postgres becomes an internet-facing service on the home network: patching, TLS and brute-force exposure.
  - During elections the managed database, inside AWS, avoids this.
  - **Mitigations:**
    - allow only the VPC's IPv6 `/56`;
    - TLS required;
    - `scram-sha-256` passwords;
    - the least-privilege role;
    - keep Postgres patched.
  - **Accepted (maintainer, 2026-12-23) for the VM's retirement anyway** (doc 24 Q2, §4 "Reaching the Pi"): admin, ingest and the other jobs in the VPC need the same rule, so this alternative adds no new exposure, only a public-facing caller of it.
- **Database credentials in a public-facing Lambda: no worse than today.** Today Django on the VM faces the internet through `backend.` with the app's full database credentials, serving public routes alongside admin and sessions. The alternative exposes only the read and edit routes, under a narrower role, with no server to patch. The signature check before any query is the same as today's `StallEditingPermissions`. The blast radius is larger only compared with the decided S3 design, where public code holds no database credentials at all.
- **A flood reaching the database:** limited by Cloudflare's rate-limit rule (5 per 10 s per IP) and the reserved concurrency. Requests over the cap get a 429, which the page shows as "try later".
- **Edits fail during a database outage:** accepted. Submits still queue.

**Sequencing:** only possible after doc 24's VPC (VP1-VP2), database hosting (DB) and AD steps.
- **(i) Ship part C with the edit files, switch to direct edits later.**
  - The definition of done is reached as planned, before the federal election.
  - The switch costs about two M issues: the direct read and edit routes in the Django Lambda, with the second behaviour; then deleting the edit bucket, the sweep, edit ingest and the snapshot.
  - Thrown away: C11's read, edit and sweep code, C16, the edit-bucket parts of C6 and C8, the snapshot in C10 and C19, and the edit message in C2. That's about three M issues of work.
- **(ii) Ship submit and opt-out first, move edits only once AD lands.**
  - Edits stay on Django through `backend.` until then. AD is the last of doc 24's long chain (step 3c, about 12-16 weeks). Doc 24 Q2 now requires it before the federal election, so this no longer risks the federal election, but **the definition of done waits for all of step 3, and `backend.` stays until then.**
  - Issue list: C11 shrinks to the opt-out route, and C16 disappears. C6 and C8 lose the edit bucket and sweep, C10 loses the file and snapshot, C19 loses the snapshot, and C2 loses the edit message.
  - C26 splits: submit and opt-out endpoints are removed now, while the token-checked `retrieve`, `update_and_resubmit` and `backend.` stay until a new "direct edits" issue after AD.

**Recommendation: (i).** It reaches part C's definition of done in step 2, months before AD, and removes `backend.` then rather than at the end of step 3. The work thrown away later is about three M issues. The Pi's Postgres facing the VPC between elections is already accepted for the VM's retirement (doc 24 §4). Choose (ii) to avoid the throwaway work, accepting that `backend.` and Django's public edit routes stay until AD.

**Container diagram (the alternative, once AD has landed):**

```mermaid
flowchart TB
  PUB(["Member of the public"])
  subgraph AWS[Democracy Sausage on AWS, behind Cloudflare]
    CF["CloudFront: site distribution"]
    FN["Stalls function (no VPC)<br/>submit, opt-out"]
    ED["Edit Lambda (Django, in the VPC)<br/>read, edit"]
    SQS[("SQS + dead-letter queue")]
    ING["Ingest (Django)"]
    DB[("Postgres: managed in elections, Pi between")]
  end
  MG["SES"]
  PUB -->|"same-origin HTTPS via Cloudflare<br/>rate limit, secret header"| CF
  CF -->|"/api/stalls/* (submit, opt-out)"| FN
  CF -->|"/api/stalls/*/edit and read"| ED
  FN -->|"queues submits, opt-outs"| SQS
  FN -->|"confirmation email"| MG
  SQS --> ING
  ING -->|"SQL"| DB
  ED -->|"SQL over IPv6, TLS<br/>least-privilege role"| DB
  ED -->|"edit-received email over IPv6"| MG
```

**Edit sequence, including the database-down path:**

```mermaid
sequenceDiagram
  participant B as Browser (/edit/{ulid})
  participant C as Cloudflare + CloudFront
  participant E as Edit Lambda (Django)
  participant D as Postgres
  participant S as SES
  B->>C: GET /api/stalls/{ulid} (signed fields)
  C->>E: forward with secret header
  E->>E: check secret header and HMAC (no DB yet)
  alt bad signature or finished election
    E-->>B: 403 or 418
  else database reachable
    E->>D: SELECT current stall
    D-->>E: stall
    E-->>B: current details
    B->>C: POST edit + Turnstile token
    C->>E: forward
    E->>E: check Turnstile, HMAC, rules
    E->>D: one transaction: UPDATE stall (text fields, Pending), INSERT history (IP)
    E->>S: "edit received" email over IPv6
    E-->>B: 200
  else database down
    E-->>B: 503: "editing is unavailable right now, please try later"
  end
```

---

## Rules for every part C issue (on top of doc 18's and doc 20 §6's part D rules)

- **Python 3.12** for Django and the function (A2 before C1 in this order). Django stays on 4.2 until its own upgrade (§13).
- The function lives in **`serverless/`**, the shared package in **`shared/demsausage_core/`**, Terraform in `infra/` (§8a; round 84). The package has no Django imports.
- **One schema version at a time:** a schema change means draining the queue, then deploying the function and Django's ingest together (§6.3).
- No personal data in logs, Sentry events, test fixtures or commits: no emails, IPs or signatures. Synthetic data only (round 139).
- Tests use pytest with moto in CI and Turnstile's test keys (round 29), with no AWS access.
- Agents never apply Terraform or hold AWS, Cloudflare or SSM credentials. The maintainer sets secret values.
- **Runbook and `ARCHITECTURE.md`:** each PR updates them where it changes how things run. Each issue lists what it adds.
- **Reuse, don't copy:** helpers that move into the shared package are moved, and Django imports them from there.

---

## Dependencies

```mermaid
flowchart LR
  A2[A2 Python 3.12] --> C1
  A8[A8 stall ULIDs] --> C1
  C1[C1 shared package] --> C2[C2 schema]
  C1 --> C3[C3 signed links]
  C1 --> C4[C4 confirmation email]
  C6[C6 TF edit bucket and queues] --> C8[C8 TF function and behaviour]
  C7[C7 function skeleton and build] --> C8
  C8 --> C9[C9 Cloudflare and edge]
  C2 --> C10[C10 submit and email]
  C3 --> C10
  C4 --> C10
  C7 --> C10
  C10 --> C11[C11 read, edit, sweep]
  C3 --> C13[C13 opt-out]
  C7 --> C13
  C2 --> C15[C15 ingest: submits, opt-outs]
  C15 --> C16[C16 ingest: edits]
  C15 --> C17[C17 ingest runner, DLQ replay]
  C6 --> C17
  C9 --> C18[C18 site: Turnstile, write API]
  C10 --> C18
  C11 --> C19[C19 site: edit and opt-out pages]
  C13 --> C19
  C6 --> C20[C20 alarms]
  C16 --> C22[C22 staging switch]
  C17 --> C22
  C18 --> C22
  C19 --> C22
  C20 --> C25[C25 production go-live]
  C22 --> C25
  C25 --> C26[C26 remove backend. and Django public endpoints: done]
```

**In words:** A2 and A8 come first. The shared package (C1) unlocks the schema, links and confirmation email. Terraform (C6, C8, C9) runs in parallel with the function's code (C7, C10, C11, C13) and ingest (C15-C17). The site (C18, C19) needs the function on staging. Then come the staging switch, production, and removing `backend.` and Django's public endpoints, which is the definition of done.

**Merged or dropped, numbers kept** so references don't shift: C5 merged into C4, C12 into C11, C14 into C10, and C24 folded into every PR; C21 and C23 dropped.

---

## Suggested order

Shortest path to the definition of done (no public request reaches the VM), starting with doc 24 step 2, with A2 and A8 merged first. Steps in the same row can run in parallel.

| Step | Issues |
|---|---|
| 1 | A2, A8 (if not already merged); C1 (M); C6 (M) |
| 2 | C2 (M), C3 (S), C4 (M); C7 (M) |
| 3 | C8 (M), then C9 (M); C10 (L) |
| 4 | C11 (M, with the sweep), C13 (S); C15 (L) |
| 5 | C16 (M), C17 (M); C20 (S) |
| 6 | C18 (M), C19 (M) |
| 7 | C22 staging switch (S) |
| 8 | C25 production go-live (M) |
| 9 | C26 remove `backend.` and Django's public endpoints (M): **done** |

**Total:** 20 issues, all on the path: 4 S, 14 M, 2 L.

**Evidence for go-live:** the contract tests (C2), the staging switch's end-to-end check (C22) and the alarms (C20).

**Suggested:** do the production go-live (C25) when no election is accepting submissions, so no live edit links break (§6.4 accepts that they will).

**If part C is pulled into NSW** (only once parts A and B have merged, rounds 45, 139): A2 comes back into NSW scope with it (round 155), and everything above must fit before submissions open, which is unlikely. The NSW baseline through `backend.` stays the fallback (round 32).

---

## C1. Shared package `shared/demsausage_core/`

**Goal:** one pure-Python package that Django and the function both install, holding the rules they must agree on (doc 15 §6.5; round 84).

**Where:**
- Not on `claude/nsw-trial` yet: only `shared/test-vectors/` exists (with A26's `election_open.json`).
- To **move** (not copy):
  - from `django/demsausage/app/sausage/elections.py`: `is_election_open()`, `is_it_election_day()`, `get_stall_state()`, `get_polling_date()`, `get_local_date()` and `STATE_TIME_ZONES`;
  - the tip-off checks in `StallsViewSet.create()` and `update_and_resubmit()` (`app/views/stall_views.py`, about lines 102-123 and 175-181);
  - `new_ulid()` and `is_ulid()` from `app/sausage/ulids.py` (A8, on `claude/nsw-a8`).

**Do:**
- Create the package with its own `pyproject.toml`, Python 3.12, standard library only where possible.
- Move the rules above in as plain functions over plain values (dates, state codes, `submitter_type` strings, dicts), not models. Django's callers import them from the package; any model-taking wrapper left in Django is a line or two.
- Install the package into the Django image (`django/Dockerfile`, `pyproject.toml`).
- A test that imports the package with Django unconfigured.
- Run `shared/test-vectors/election_open.json` in the package's tests, and add tip-off rule vectors beside it.
- A CI job for the package (A1's workflow).

**Don't:** leave copies of the moved functions in Django; change any rule's behaviour.

**Acceptance:** Django's suite passes unchanged; the package's tests pass with Django absent; the shared vectors pass in the package, Django and the site's Vitest.

**Ready when:** A8 merged, and A2 (which may land with part C, §6.5; first is simpler).

**Suggested agent:** Claude (packaging across two images).

**Estimate:** M.

**Refs:** doc 15 §6.5, §8a; rounds 78, 84, 116, 155; doc 16 row 4.

---

## C2. The submission JSON Schema and contract fixtures

**Goal:** one hand-written schema defines what a submission, an edit and an opt-out may contain, with an allow-list of fields, so mass assignment can't come back in the new path (doc 15 §6.4; doc 06 #1, #3).

**Where:**
- Today's rules:
  - `StallsOwnerSubmissionSerializer`, `StallsTipOffSubmissionSerializer` and the user-edit serializers in `app/serializers.py` (after A4-A5);
  - `noms_schema` and `stall_location_info_schema` in `app/schemas.py`;
  - the stricter noms rules, which run at approve today (doc 15 §6.2 cites `serializers.py:460-477`; re-check).
- The site's forms: `stallOwnerForm.tsx`, `stallTipOffForm.tsx`, `stallTipOffFormRunOut.tsx`, `stallTipOffRedCrossOfShameForm.tsx`, and the edit form.

**Do:**
- Write the schemas in the package (JSON Schema, hand-written; round 32), with `additionalProperties: false`:
  - **submit**, selected by `submitter_type` (owner or tip-off);
  - **edit:** the text fields only, never email, status, triage fields, booth, location or election;
  - **opt-out:** the ULID only.
- Express the stricter noms rules: `nothing` is exclusive; `run_out` needs another item.
- **Queue messages:**
  - the envelope: type, schema version, ULID, timestamp and the visitor's IP;
  - submit adds the validated fields and the email;
  - edit adds only the editable fields;
  - opt-out adds nothing.
- **Contract fixtures:** payloads marked accept or reject, run by C10, C11, C13, C15 and C16. A small validation helper in the package that both sides call.

**Don't:** generate the schema from Django (round 32); add fields the forms don't send.

**Acceptance:**
- Every current form payload shape is in the fixtures and accepted.
- The fixtures reject:
  - unknown fields;
  - status or triage fields;
  - an email, booth, location or election in an edit;
  - the noms rule breaches.

**Ready when:** C1 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.2, §6.3, §6.4; rounds 19, 23, 32; doc 06 #1, #3.

---

## C3. Signed edit and opt-out links

**Goal:** Django and the function make and check the same links, with their own key (doc 15 §6.4; maintainer, 6 Dec 2026).

**Where:** `make_confirmation_hash()` and `signatures_match()` in `app/sausage/mailgun.py` (today `HMAC-SHA256(SECRET_KEY, f"{stall_id}{token}")` with a random token); `create_stall_edit_url()`.

**Do:**
- In the package: sign HMAC-SHA256 over the ULID, election id, state, `submitter_type` and a **purpose** (`edit` or `opt-out`), base64url; check with `hmac.compare_digest`. **No separate token.**
- Build `/edit/{ulid}#...` and `/opt-out/{ulid}#...` on the public domain. The election id, state, `submitter_type` and signature go in the fragment (short names chosen in the PR); the purpose is implied by the path.
- The caller passes the key: from SSM in the function, from Django's secrets env file in Django. A test-vector file in `shared/test-vectors/` pins signatures.
- Expiry isn't in the link: read and edit refuse a finished election. Opt-out links never expire.
- **Runbook:** where the key lives, and that rotating it breaks every live edit and opt-out link (accepted; one key, no dual-key support).

**Don't:** switch Django's emails to the new links yet (C22); remove today's helpers (C26).

**Acceptance:** vectors pass; changing any signed field fails the check; an edit link's signature fails as an opt-out and the other way round.

**Ready when:** C1 merged.

**Suggested agent:** Copilot (small, clear vectors).

**Estimate:** S.

**Refs:** doc 15 §6.4; rounds 9, 19, 20, 65; doc 09 §9.

---

## C4. The confirmation email in the shared package

**Goal:** submit renders the same confirmation email Django sends today, from the package, with refreshed wording for the new links (doc 15 §6.5; rounds 20, 41).

**Where:** `app/sausage/mailgun.py`: `send_stall_submitted_email()` (about lines 146-238), `get_mail_template()` (escapes with Django's `conditional_escape`), `get_linkable_website()`; `getFoodDescription()` in `app/sausage/polling_places.py`; the four `stall_submitted_*.html` templates. Today's submitted emails have **no opt-out link**.

**Do:**
- Move into the package, keeping it small:
  - the template filler, with `html.escape` instead of `conditional_escape`;
  - `get_linkable_website()`;
  - the noms description;
  - the four `stall_submitted_*` templates.
- One `render_submitted_email(details) -> (subject, html)`, taking a plain dict:
  - the full submission (name, description, opening hours, website, noms, tip-off source);
  - the booth snapshot, or the stall's own `location_info` for a stall without a booth;
  - the edit link.
- Django's `send_stall_submitted_email()` calls it until C26 removes it.
- **Wording:** Claude drafts clearer edit instructions for the new `/edit/` link, and the maintainer edits them in the PR (round 41). No opt-out link, matching today.
- Golden files for an owner, a tip-off, run-out and red-cross, and an unofficial stall.

**Don't:** move the edited or approval emails, or sending, into the package (they stay in Django).

**Acceptance:** golden files match, with only the reworded lines changed; escaping tests for each user field.

**Ready when:** C1 merged.

**Suggested agent:** Claude, with the maintainer editing the wording.

**Estimate:** M.

**Refs:** doc 15 §6.5; rounds 20, 41; doc 06 #2.

---

## C5. ~~Refreshed email wording~~: merged into C4

---

## C6. Terraform: edit bucket, queues, ECR, SSM and the VM's queue access

**Goal:** the storage part C writes to, per environment (doc 15 §6.3, §6.6, §7.4).

**Where:** `infra/envs/staging`, `infra/envs/production`, `infra/modules/vm_publisher_user`.

**Do:**
- A module used by both env roots:
  - **the edit bucket:** private, Block Public Access, no CloudFront access, versioning, keys `{election_id}/{ulid}.json`, and lifecycle rules (maintainer, 6 Dec 2026):
    - noncurrent versions expire 30 days after they're replaced or deleted;
    - expired delete markers are cleaned up;
    - a backstop deletes current versions 2 years after the last write, in case the sweep (C11) stops;
  - **SQS** standard queue and **dead-letter queue**: 14 days' retention, a redrive policy with `maxReceiveCount` 5, SQS-managed encryption on both;
  - **ECR** repository keeping the last ~10 images (round 79);
  - **SSM** parameters (SecureString) for:
    - the link key;
    - the Turnstile secret;
    - the secret header (written by C9);
    - the email pause switch (a plain String, default off).

    Placeholder values, which Terraform ignores afterwards. The maintainer sets the real ones (round 40).
- Extend the VM's IAM user: receive and delete on its queue, and what C17's replay needs on the dead-letter queue. Nothing else.
- **Runbook:**
  - restoring an edit file from its versions;
  - the IP sitting in the dead-letter queue for up to 14 days;
  - setting the SSM values.

**Don't:** create the function (C8); store a secret value in state.

**Acceptance:** `validate`, `fmt -check` and the PR plan are clean for staging; the VM policy is shown in the PR.

**Ready when:** part D's staging stack is live (D4).

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.3, §6.6, §7.2, §7.4; rounds 31, 40, 48, 79.

---

## C7. Function skeleton, router and image build

**Goal:** one function with a router, one image, and a CI workflow that pushes it to ECR (doc 15 §6.6; maintainer, 6 Dec 2026).

**Do:**
- `serverless/` with one Dockerfile (Python 3.12; choose and justify the base image in the PR, doc 16 row 14) that copies in the package.
- A handler that **routes on method and path** to submit, read, edit and opt-out, plus the scheduled "sweep" event (C11), returning 404 or 405 otherwise. Each route is its own module, so later PRs stay small.
- Shared helpers:
  - reject requests without the secret header (read from SSM);
  - the visitor's IP from `CF-Connecting-IP`;
  - SSM reads, cached;
  - Sentry in Django's existing project, tagged `part-c`, with no default PII, stripping link fragments;
  - read the published election data (`data/elections.json`, points and cards) from the data bucket, cached briefly.
- A workflow:
  - on `serverless/` or `shared/` changes, run the tests;
  - on push to `staging` or `production`, build and push to that environment's ECR repository with its own OIDC role, which the maintainer applies in `infra/bootstrap` as for D1.

**Don't:** write the routes' logic (C10, C11, C13).

**Acceptance:** the image builds on a PR; the router has tests for each route, an unknown path, a wrong method, and a missing secret header; Sentry scrubbing has a test.

**Ready when:** C1 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.5, §6.6, §7.4; rounds 30, 78-79.

---

## C8. Terraform: the function and its CloudFront behaviour

**Goal:** the function running on staging behind the site's CloudFront distribution (maintainer, 6 Dec 2026).

**Do:**
- **One Lambda function** from C7's image, with **one role**:
  - `GetObject`, `PutObject`, `DeleteObject` and `ListBucket` on the edit bucket (the last two for C11's sweep);
  - `SendMessage` on the queue;
  - `ses:SendEmail` from the site's SES identity, with its configuration set (no key to store);
  - read on its SSM parameters;
  - `GetObject` on the data bucket, for the published election data and booth snapshots.
- **One function URL**, the origin of **one path behaviour** (for example `/api/stalls/*`) on the site's own CloudFront distribution, in the staging and production env roots.
  - No Origin Access Control: the function checks the secret header, which also avoids OAC's body-hash requirement for POSTs.
  - **No CloudFront Function on this behaviour.**
  - It forwards the body, the secret header, `CF-Connecting-IP` and the Turnstile token, and never caches.
- **A daily EventBridge schedule** that invokes the function with a "sweep" event (C11), with permission to invoke it.
- Provisioned concurrency as a variable, default 0 (rounds 79-80). CloudWatch logs with no expiry (round 81).
- **Runbook:** flipping provisioned concurrency the week before polling day and off the day after (round 80).

**Don't:** add WAF (§6.4), a VPC (§7.2) or Cloudflare records (C9).

**Acceptance:** PR plan clean; the IAM policy is shown in the PR; after apply, each route answers on staging.

**Ready when:** C6 and C7 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.0a, §6.6, §7.1, §7.2; rounds 56, 78-81, 150.

---

## C9. Cloudflare and edge changes

**Goal:** the write paths go through Cloudflare with the secret header, Turnstile and the rate-limit rule, and the site's new pages are deep-linkable (doc 15 §7.1, §7.4).

**Where:** `infra/cloudflare/main.tf` (the rate-limit rule, the transform rule); `infra/cloudfront-function/index.js` (`APP_SHAPES`, which has `/edit-stall` routes today).

**Do:**
- No new record or certificate: the write paths are on the site's own hostname.
- Turnstile widgets for the staging and production hostnames (managed mode, round 18), with the site keys as outputs. The maintainer puts the secrets in SSM.
- **Secret header:** the transform rule adds it on the write paths, generated as round 150's is, with its value written to SSM.
- **Rate-limit rule:** add the write paths (for example `/api/stalls/`), keeping today's `backend.` paths until C26. Choose paths that don't match admin triage paths (round 158). 5 per 10 s per IP (round 159).
- **CloudFront Function:** add `/edit/:` and `/opt-out/:` to the app routes; keep `/edit-stall` until C26. Unit tests.

**Don't:** remove `backend.` (C26); attach the CloudFront Function to the write behaviour.

**Acceptance:** plan clean; function tests pass; after apply, a request without the header is refused, and a sixth request in 10 s from one IP is blocked.

**Ready when:** C8 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.4, §7.1, §7.4; rounds 18, 143, 150, 158-159.

---

## C10. Submit route and the confirmation email

**Goal:** a submission is checked, stored durably and confirmed without Django (doc 15 §6.1-§6.2, §6.5).

**Do:**
- **Turnstile:** verify with `siteverify`. Reject a missing or invalid token. If Cloudflare is unreachable or times out (about 2 s), accept, flag it, and report to Sentry (doc 09 §10.3). Put this in a helper the edit route reuses.
- Validate against C2's submit schema. Reject a hidden or finished election (the open rule, C1, on the published data), and run-out or red-cross tip-offs outside polling day. `TIPOFF_RUN_OUT` forces `noms.run_out`.
- Assign a ULID. Fetch the booth snapshot (name and address) from the published data once.
- Write `{election_id}/{ulid}.json` to the edit bucket: the details, plus the booth snapshot next to the `polling_place` id. No email or IP.
- Send the queue message: the details, the email and the visitor's IP. **If that fails, return an error** (the orphan file is harmless).
- **Then send the confirmation email inline**, in a `try`/`except`:
  - render it with C4 from the submission and the booth snapshot already fetched (or the stall's own `location_info`), with C3's edit link;
  - send it through SES with a timeout, only to A10's allowlist on staging;
  - skip it when the SSM pause switch is on (cached about 30 s);
  - **failures go to Sentry and never fail the request:** the stall is already queued, so a retry would duplicate it.
- Return today's shapes: 201 with an empty body; 400 with the error.
- **Runbook:** the email pause switch; what a submitter sees if ingest later rejects the booth (accepted: a 201, an email and a working edit link for a stall that's only in the dead-letter queue).

**Don't:** add a per-IP limit or idempotency keys (§6.4); ping Discord (§14).

**Acceptance:**
- Every submit contract fixture gets the expected result.
- Tests for each tip-off rule, a finished election, each Turnstile outcome, and a queue failure (error, no email).
- An email failure still returns 201. The pause switch works.
- The file holds no email or IP.
- Golden email bodies for an owner and an unofficial stall.

**Ready when:** C2, C3, C4 and C7 merged.

**Suggested agent:** Claude.

**Estimate:** L.

**Refs:** doc 15 §6.1, §6.2, §6.3, §6.4, §6.5, §6.6; rounds 18, 26, 32, 35; doc 09 §3, §10.3.

---

## C11. Read and edit routes, and the edit-file sweep

**Goal:** a submitter sees their stall's current details and edits them, during an outage too (doc 15 §6.1; round 8; maintainer, 6 Dec 2026).

**Do:**
- **Both routes:**
  - check the `edit` signature (C3);
  - refuse a finished election from the signed election and state, with today's message and status (418 today).
- **Read:** return `{election_id}/{ulid}.json` (the election id is signed into the link) (the latest details sent; old links get it too). A missing file returns a clear not-found.
- **Edit:**
  - check Turnstile (C10's helper);
  - refuse run-out and red-cross tip-offs from the signed `submitter_type`;
  - validate against C2's edit schema. **Behaviour change:** the email can no longer be edited;
  - read the file, merge in only the editable fields, write it back (last write wins);
  - then queue **exactly** the envelope, the ULID, the editable fields, the edit timestamp (which becomes `owner_edit_timestamp`) and the visitor's IP. Never the booth, location, election or email; the IP never goes in the file;
  - send no email: Django sends "edit received" at ingest (C16).

- **Sweep** (the daily scheduled event; maintainer, 6 Dec 2026):
  - read the published `elections.json`;
  - for each election that closed for submissions more than 7 days ago (the grace period; say the final value in the PR), delete its `{election_id}/` prefix;
  - use the election-level open rule from the shared package (no state: for a federal election that's Perth, the latest time zone), not state by state;
  - log a count per election, with no stall details.
- **Runbook:** the sweep, the grace period, and the 2-year backstop.

**Don't:** check versions or handle conflicts (§14).

**Acceptance:**
- Tests for a good link, a bad signature, an opt-out link used to read or edit, a finished election, a missing file, and each tip-off refusal.
- A read-only field in the request is rejected, and the file's read-only fields stay unchanged.
- The edit message's exact shape.
- The sweep deletes a closed election's prefix only after the grace period, leaves open elections alone, and is safe to run twice.

**Ready when:** C10 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.1, §6.2, §6.3; rounds 8, 26.

---

## C12. ~~Edit function~~: merged into C11

---

## C13. Opt-out route

**Goal:** the opt-out link works without Django (doc 15 §6.1, §6.4).

**Do:**
- Accept a POST with the ULID and the signed fields. The site page reads them from the fragment (C19), so link scanners can't opt people out by prefetching.
- Check the `opt-out` signature (it never expires) and queue an opt-out message (C2).
- No Turnstile.
- Note in the code why it exists: Django sets `mail_confirmed = False`, which no code reads but the Mailchimp exports use (maintainer confirmed).

**Acceptance:** tests for a good link, a bad signature, an edit link used to opt out, an old election's link still working, and a GET doing nothing.

**Ready when:** C3 and C7 merged.

**Suggested agent:** Copilot.

**Estimate:** S.

**Refs:** doc 15 §6.1, §6.4; rounds 9, 20, 26.

---

## C14. ~~Notifier function~~: merged into C10

The confirmation email is sent inline by submit, and the pause switch is an SSM parameter (maintainer, 6 Dec 2026).

---

## C15. Django ingest: submits and opt-outs

**Goal:** queued stalls and opt-outs reach Postgres and the admin queue (doc 15 §6.3, §6.3a).

**Where:**
- new `app/sausage/ingest.py`;
- the Discord ping in `post_save_stall_status_changed_to_pending` and the history IP in `pre_create_historical_record_callback` (`app/signals.py`);
- the opt-out today in `mail_management_views.py` (about lines 77-82);
- `Stalls.ulid` (A8).

**Do:**
- Core function shaped `process_batch(messages) -> failed_message_ids` (doc 16 row 8).
- Re-validate every message, and reject any other schema version (to the dead-letter queue). Idempotent on the ULID and message.
- **Submits:**
  - create the stall with the message's ULID, `reported_timestamp` and status Pending;
  - set the history record's `ip_address` from the message, because ingest has no request;
  - **booth checks:** the polling place must be ACTIVE and in the stall's election, otherwise the message goes to the dead-letter queue with the reason.
- **Opt-outs:**
  - set `mail_confirmed = False` on the stall, as today. It's used in the Mailchimp exports;
  - **if the stall isn't there yet, fail the message so it's retried** (a standard queue doesn't keep order).
- **Discord:** one ping per batch with the pending count, with a timeout; suppress the per-row signal ping during ingest.
- Email failures don't roll back.
- **Runbook:** what ingest rejects and where to see it.

**Don't:** re-apply the "polling places loaded" check using ingest-time state (§6.3a); send the confirmation email (submit's).

**Acceptance:** every C2 fixture gets the same result as the function. Tests for:
- idempotency and an unknown schema version;
- the submit's history row getting the message's IP;
- the timestamps;
- a rejected booth;
- an opt-out before its stall (retried), then after (flag set);
- one Discord call per batch.

**Ready when:** C2 merged.

**Suggested agent:** Claude.

**Estimate:** L.

**Refs:** doc 15 §6.3, §6.3a, §6.5; rounds 8, 19, 23, 26, 39; doc 16 row 8.

---

## C16. Django ingest: edits

**Goal:** queued edits update the stall in Postgres the way today's resubmit does (doc 15 §6.2, §6.3a).

**Do:**
- If the stall isn't there yet, fail the message so it's retried. Ignore an edit older than the stored `owner_edit_timestamp` (§6.3a).
- Set `owner_edit_timestamp` from the message.
- Write only the text fields: never status, triage fields, `polling_place`, `location_info` or email. The message never carries the last four (C11).
- Reset an Approved or Declined stall to Pending (today's rule). An admin's match is never undone.
- **Never change the email** (behaviour change).
- Send the "edit received" email for every ingested edit: Django has the address.
- History records the edit, with `ip_address` from the message.

**Acceptance:** tests for:
- out-of-order edits and a missing stall;
- a forbidden field;
- reset to Pending from each status;
- the edit's history row getting the message's IP;
- the email unchanged.

**Ready when:** C15 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.2, §6.3, §6.3a.

---

## C17. Ingest runner on the VM and dead-letter replay

**Goal:** Django pulls from the queue within seconds, and dead letters can be replayed after a fix (doc 15 §6.6, §7.2).

**Do:**
- A management command that long-polls the queue, calls `process_batch()`, deletes the messages that succeeded, and logs a JSON line per batch with no personal data. It runs as its own long-lived process on the VM; the maintainer adds it to the VM's deploy config.
- A `--json` command that moves dead-letter messages back to the main queue, with a count and a dry run.
- A way to pause and resume ingest for a polling-place reload (stopping the runner may be enough; say which in the PR).
- **Runbook:**
  - dead letters: find the reason, fix, replay;
  - before a reload, drain the queue and pause ingest, then resume;
  - what still works when Django or Postgres is down (submits and edits queue for up to 14 days).

**Acceptance:** tests with a fake queue: success deletes, failure leaves the message, a stop signal finishes the batch.

**Ready when:** C6 and C15 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.3, §6.6, §7.2; rounds 17, 48, 85.

---

## C18. Site: Turnstile and the write API

**Goal:** the add-stall and edit forms post to the function, same-origin, with a Turnstile token (doc 15 §6.0a, §6.2).

**Where:** `public-redesign/src/app/services/stalls.ts` (`addStall`, `updateStallWithCredentials`, `getStall`), the forms in C2's list; `site_deploy.yml` sets `VITE_API_BASE_URL` per branch (an absolute `backend.` URL today).

**Do:**
- Load Turnstile in managed mode and fetch the token when Submit is pressed (`execution: execute`), on the add and edit forms.
- On failure, say to try again, and if it keeps failing, to turn off ad blockers or switch networks. Report failures to Sentry.
- Send C2's payloads to the same-origin write paths. The edit form sends only the editable fields.
- One line on the privacy page about Turnstile: Cloudflare checks the browser when a stall is submitted or edited.
- **Runbook:** what to tell users whom Turnstile keeps refusing.

**Don't:** change production's `VITE_API_BASE_URL` (C25); add retries or saved drafts (§14).

**Acceptance:** unit tests for the payloads and the token step; on staging (after C22), a submit works end to end.

**Ready when:** C9 and C10 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.0a, §6.2; rounds 18, 29, 35.

---

## C19. Site: `/edit/{ulid}` and `/opt-out/{ulid}` pages

**Goal:** the new links open pages that read the signed fields from the fragment (doc 15 §6.4).

**Where:** `public-redesign/src/app/routing/routes.tsx` (`/edit-stall/...` today) and the edit page under `src/features/`.

**Do:**
- **`/edit/{ulid}`:**
  - read the fragment;
  - pre-fill the form from the read route;
  - show the booth snapshot as "where you submitted it", and never fail if that booth has gone from the published data;
  - take the election from the signed fields, not the path;
  - submit edits through C18.

  The form no longer shows or edits the email address (a behaviour change).
- **`/opt-out/{ulid}`:** read the fragment, POST it to the opt-out route, show the result.
- An "opt-out link expired" page, which C26's redirect sends old links to.
- Clear the fragment from the address bar after reading it. Check that Sentry events and analytics page views don't carry it.
- Keep `/edit-stall/...` until C26.

**Acceptance:** tests for both pages with fixture responses: good link, bad link, finished election, missing file, missing snapshot booth.

**Ready when:** C11 and C13 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.1, §6.4; rounds 19, 20, 65.

---

## C20. Part C alarms

**Goal:** part C's failures reach the current Discord channel (doc 15 §8, §13; round 155; maintainer, 6 Dec 2026).

**Do:**
- Two CloudWatch alarms, through doc 24's SM5 path to Discord:
  - the dead-letter queue isn't empty;
  - the oldest message on the ingest queue is older than a threshold that means ingest has stopped (say the value in the PR).
- **Maintainer step:** Sentry alert rules for function errors and for Turnstile failing open (the `part-c` tag and C10's flag). No custom metric.
- **Runbook:** what each alarm means and the first step.

**Acceptance:** plan clean; after apply, a test message in the staging dead-letter queue posts to Discord.

**Ready when:** C6 merged and SM5 live.

**Suggested agent:** Claude.

**Estimate:** S.

**Refs:** doc 15 §6.6, §8, §13; rounds 21, 30, 81, 87, 155.

---

## C21. ~~Staging shadow mode~~: dropped

---

## C22. Staging switch

**Goal:** staging's site and Django use part C end to end (doc 15 §6.0a).

**Do:**
- `site_deploy.yml`: staging's `VITE_API_BASE_URL` points at the same-origin write paths. Production keeps `backend.` until C25.
- Django's emails (approval and "edit received") use C3's new links, with the key from Django's secrets env file. The maintainer sets the key on staging first.
- Production mustn't get the new link format before its function is live. Either release nothing from `staging` to `production` between C22 and C25, or put the format behind a per-environment setting that C25 turns on. The maintainer chooses; say which in the PR.
- **`ARCHITECTURE.md`:** the write path as it now runs.

**Acceptance:** on staging, the whole flow works: submit, get the confirmation, open the edit link, edit, see the stall in admin, approve, opt out.

**Ready when:** C16-C19 merged and applied on staging.

**Suggested agent:** Claude.

**Estimate:** S.

**Refs:** doc 15 §6.0a, §6.4, §6.5.

---

## C23. ~~Write load test on staging~~: dropped

---

## C24. ~~Part C runbook and `ARCHITECTURE.md`~~: folded into each PR

Each issue's **Runbook** line says what it adds (AGENTS.md).

---

## C25. Production go-live

**Goal:** the public site writes to the function in production (doc 15 §6.0a).

**Do:**
- Production values: `VITE_API_BASE_URL` in `site_deploy.yml`, production's Turnstile site key, and the env root applied with the production image.
- The maintainer sets production's SSM values and Django's link key, then releases `staging` to `production`.
- Check on production: a real submission, its email, its edit link, ingest into admin, an opt-out, and the rate-limit rule on the new paths.

**Acceptance:** the checks above, recorded in the PR.

**Ready when:** C20 and C22 merged.

**Suggested agent:** Claude, with the maintainer applying and releasing.

**Estimate:** M.

**Refs:** doc 15 §6.0a, §7.4.

---

## C26. Remove Django's public stall endpoints and `backend.`

**Goal:** the old public write path is gone once part C carries the traffic (doc 15 §6.0a, §6.4; round 22).

**Do:**
- **Remove from Django:**
  - anonymous `create`, the token-checked `retrieve` and `update_and_resubmit` from `StallsViewSet`;
  - the **default `update`, `partial_update` and `destroy` routes** (`PUT`, `PATCH`, `DELETE /stalls/{id}/`). It's a full `ModelViewSet`, so any logged-in user can reach them, though nothing calls them; doc 24's small block may take this first;
  - `StallEditingPermissions`' public branches, and the public submission and user-edit serializers;
  - the public `mail/opt_out/` view;
  - `send_stall_submitted_email()`.
- **Delete these helpers:**
  - `make_confirmation_hash()`;
  - `create_stall_edit_url()`'s old format;
  - A8's ULID-or-numeric lookup for old links.

  Delete `signatures_match()` only if nothing else uses it: `verify_webhook()` uses it for the Mailgun webhook today, so it likely stays.
- **Redirect old opt-out links:** a Cloudflare redirect rule (in `infra/cloudflare`) sends `/api/0.1/mail/opt_out/` on `backend.` and `staging-backend.` to C19's expired page. Cloudflare runs rules only on proxied records, so those two records stay proxied with no VM origin; say how in the PR.
- **Remove the rest:**
  - `nginx-prod/nginx/backend_server.conf` and the VM origin behind `backend.`;
  - the old paths in the rate-limit rule;
  - `/edit-stall` in the CloudFront Function, and the site's old route.
- The health check moves off `backend.` first (doc 24 Z2).
- Rename `filter_class` to `filterset_class` in the views touched (§6.3a).
- Delete the tests for what's removed; keep the lasting security tests that still apply to ingest.
- **Runbook and `ARCHITECTURE.md`:** `backend.` is gone; only the redirect remains.

**Don't:** keep a fallback route (§14: fix forward).

**Acceptance:** CI green; on staging the old routes 404 (and `PUT`/`PATCH`/`DELETE /stalls/{id}/` too); admin triage still works; an old opt-out link reaches the expired page.

**Ready when:** C25 has run in production for at least a week without a write-path problem (suggested); doc 24's Z2 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.0a, §6.4, §9.4, §14; rounds 22, 149, 157, 160.
