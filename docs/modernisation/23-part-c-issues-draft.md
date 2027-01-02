# 23. Part C issues: the public site without the VM (draft for review)

Status: **draft, rewritten 2026-12-31** for the four-function design ([doc 24](24-post-nsw-hosting-plan.md) §9 Q12). For the maintainer to edit before any issues are created. Once agreed, each becomes a GitHub issue with the label **part-c**, under a milestone for the federal election.

**Scope.** Part C moves everything the public site needs off the VM and onto **one public function**: Django in Lambda, behind Cloudflare and CloudFront. It does four things:

| Request | What it uses | Works when the database is down? |
|---|---|---|
| Submit a new stall | Published files, then a queue | **Yes** |
| Old booth search (`polling_places/search/`), for external API users | Published files | **Yes** |
| Edit a stall | The database | No: "try later" |
| Opt out of emails | The database | No: "try later" |

**The rule** (maintainer, 2026-12-31): anyone can view anything or submit a stall without the database. Only editing a stall and opting out need it.

**When:** doc 24's step 2, after its small items. It must land before the next federal election (round 95). There's no date: NSW is expected to be the only election in 2027.

**Done when** no request from the public site, an embed or an external API user reaches the VM, and `backend.` is gone (C28).

**The order changed** (maintainer, 2026-12-31). The earlier draft built a small separate function for submits first, then an edit function in Django later. Building one Django function once is simpler, but it needs Django's Lambda image, the upgrade to Django 5.2 and the private network's IPv6 to come **before** part C, not after. [What this rewrite changes](#what-this-rewrite-changes) lists the effects.

**What still reaches the VM on `claude/nsw-trial`** (audited 2026-12-06, search added 2026-12-31):
- **Through `backend.`:** stall submit; the edit page's read and save; the health check; and, once their PR merges, `search/` and the opt-out links in emails, which CloudFront sends there.
- **Not the VM:** map images, embeds and every other read come from S3 (A16, A24, B10).
- **Indirectly:** the VM still publishes the files and renders map images. If it's down, the site keeps working on the last published data. Those move in doc 24's step 3c, not here.

**Sources:** doc 15 §6.0a-§6.6 (the first design), §7 (platform) and §14 (dropped ideas); doc 09; doc 06 (security findings). Where they differ from this doc, this doc's dated maintainer decisions win. Code references are to `claude/nsw-trial` as of December 2026; re-check them before editing.

**How to read this:** the same as [doc 18](18-part-a-issues-draft.md). Each issue is written to be picked up cold, and can start when its **Ready when** line holds. Estimates: **S** about a day of agent work and a short review, **M** two to three days, **L** a week or a long review.

---

## What this rewrite changes

| Before | Now | Why |
|---|---|---|
| A small submit-only function in `serverless/`, outside the private network | One Django function, inside it, for submits, edits, opt-outs and search | One codebase and one image to understand |
| A shared Python package so two codebases agree on the rules (C1), and a hand-written schema between them (C2) | Neither: both sides are Django, using the same serializer | Nothing left to keep in step |
| A temporary queue reader on the VM (C17), replaced later by a Lambda | The jobs function saves queued stalls from the start | Nothing built to be thrown away |
| Two stages: submits first, edits and opt-outs months later (C27) | **One stage** | The function exists from the start |
| New `/api/stalls/*` addresses | Today's `/api/0.1/stalls/` addresses, on the site's own hostname | Fewer changes to the site and Cloudflare |
| 20 issues | **15 issues** | |

**What it costs:**
- Doc 24's Lambda groundwork (A2, Django 5.2, AD1, AD2, JB10, JB14) moves ahead of part C, so the first visible result comes later.
- Submits now start a bigger program, so the first one after a quiet spell is slower. AD2 measures it. No copies are kept warm (maintainer, 2026-12-31).
- Submits depend on the private network's outbound IPv6, which doc 24's step 0 tests first (VP2).
- Until doc 24's step 3c, a release updates both the VM and the functions.

---

## Decided

**Shape**
- **One public function** from the shared Django image, with its own entry point, settings and permissions (doc 24 §9 Q12). It serves only the four requests above. Admin's routes aren't in its URL list at all.
- **In the VPC,** with no NAT gateway. It reaches SQS, SES, SSM, EventBridge, Turnstile and Sentry over IPv6 (all publish IPv6 addresses; DNS checked 23 and 31 December 2026), and S3 through the free gateway endpoint. AWS clients must use the **dual-stack endpoints**: the default ones have no IPv6 addresses.
- **Submit and search never open a database connection.** A test enforces it (C10, C29).
- **The jobs function saves queued stalls** (C15). It's doc 24's JB10, started by the queue.
- **Front door:** the function's URL, as extra path behaviours on the public site's own CloudFront distribution. Same-origin, so no CORS and no new hostname or certificate. The site's CloudFront Function isn't attached to them.
- **Secret header:** Cloudflare already adds one to every request to the site (round 150). The function rejects requests without it, which is also what makes `CF-Connecting-IP` trustworthy.
- **Rate limit:** today's Cloudflare rule, 5 writes per 10 s per IP, all year (round 159).
- **No warm copies, no provisioned concurrency, no SnapStart** (maintainer, 2026-12-31; doc 24 §9 Q13).
- **Not used:** DynamoDB, edit files in S3, a separate notifier, async invokes, idempotency keys, an in-function per-IP limit (§6.4, §14).

**Queue**
- SQS standard queue plus a dead-letter queue, both with 14 days' retention (round 31) and SQS-managed encryption. The message holds the whole submission, the ULID, the time and the visitor's IP (round 19), with a version number that must match (round 23).
- **`maxReceiveCount` goes from 5 to 1,000,** the most SQS allows. A stall that can't be saved because the database is down is retried about every 6 minutes, so 5 tries would send good stalls to the dead-letter queue after half an hour. At 1,000 they wait about 4 days. Bad messages don't loop: the code moves them to the dead-letter queue itself.
- After an outage, waiting stalls appear **within a few minutes**. The jobs function stops after 1 minute (round 163), and AWS recommends waiting six times that before trying a message again.

**Submissions**
- The function applies today's rules: the open-election rule (round 35), and run-out and red-cross tip-offs on polling day only (round 26). The stricter food rules that run at approval today apply at submit (round 32).
- **Turnstile** on submit and edit (rounds 7, 10), managed mode (round 18), fetched when Submit is pressed, with a retry message (round 35). A bad token is refused; if Cloudflare can't be reached, the request is accepted and flagged (doc 09 §10.3). Test keys in dev and CI (round 29).
- **The confirmation email is sent by submit itself,** after the stall is on the queue. An email failure goes to Sentry and never fails the request, so nobody retries and creates a duplicate. An SSM switch pauses it.
- **Saving a queued stall** (§6.3a): a booth that isn't active, or is in another election, goes to the dead-letter queue. The submitter keeps their success message and an edit link that never works. Rare, and accepted.
- Before a polling place reload, the queue is drained and its trigger paused.

**Editing and opting out**
- They go straight to the database in Django's own code (maintainer, 2026-12-24).
- **An edit link works once its stall is saved,** normally within seconds. Until then the page says it's still being processed.
- **Email can't be changed when editing.** Today it can.
- The visitor's IP reaches the history table, as today (round 19).
- **Opt-out** sets `mail_confirmed = False`, as today. No code reads it, but the Mailchimp exports do.

**Links**
- **ULIDs** (round 8, A8), in edit and opt-out links only.
- **Signed, with no separate token** (maintainer, 6 Dec 2026): HMAC-SHA256 over the ULID, election, state, `submitter_type` and a purpose (`edit` or `opt-out`). They sit on `/edit/{ulid}#...` and `/opt-out/{ulid}#...`, with everything after the `#` (round 65).
- Edit links stop when the election ends. Opt-out links never do.
- **One key, in SSM,** separate from `SECRET_KEY` (round 9). Changing it breaks every live link. Accepted.
- **Links in the old format stop working at C28** (maintainer, 2027-01-02), with no overlap, redirect or "expired" page. So C28 waits until at least **30 days after the last election's emails**, by-elections included.

**Old booth search** (doc 24 §9 Q14)
- `polling_places/search/` answers at the same address with the same layout, **from the published files, never the database**. No new file is published.
- Fields the card files leave out are sent empty: `extras`, `facility_type`, the booth's `opening_hours`, and the stall's `extra_info`, `favourited`, `first_report` and `latest_report`. Accepted.
- `lookup/`, `nearby/` and `stall_lookup/` stay retired (410). `export/` and short booth links are gone.

**Email and alerts**
- Email goes through SES, as Django's does by then (doc 24 EM1-EM4). Unofficial stalls keep today's emails.
- **Alarms:** the dead-letter queue isn't empty, and the oldest queued message is too old, both to Discord (doc 24 SM5). Function errors and Turnstile failing open are Sentry rules. No custom metric.
- **Discord:** one ping per batch of saved stalls, with the pending count (rounds 8, 39), through EventBridge (doc 24 JB14).

**Questions:** the original 14 are answered, and each answer still standing is above. The order change at the top is agreed too (maintainer, 2026-12-31).

---

## Diagrams (C4 style)

Redrawn 2026-12-31. Dashed lines are asynchronous. Doc 21 §7-§11 show the finished system; these show it **at the end of part C**, while admin and publishing are still on the VM.

**System context:**

```mermaid
flowchart LR
  sub(["Submitter<br/>member of the public"])
  api(["External API users"])
  adm(["Maintainer and admins"])
  ds["<b>Democracy Sausage</b><br/>public site, public function,<br/>admin and publishing"]
  cf["Cloudflare<br/>DNS, WAF, rate limit,<br/>Turnstile"]
  ses["Amazon SES<br/>email"]
  dc["Discord<br/>pings and alarms"]
  se["Sentry<br/>errors, no personal data"]
  sub -- "views the map, submits and edits stalls,<br/>opts out" --> cf
  api -- "search polling places by name" --> cf
  cf --> ds
  adm -- "triages stalls (admin host)" --> cf
  ds -- "confirmation, approval,<br/>edit received" --> ses --> sub
  ds -- "per-batch ping, alarms" --> dc --> adm
  ds -. "errors" .-> se
```

**Containers, at the end of part C:**

```mermaid
flowchart LR
  br(["Browser<br/>public site"])
  api(["External API users"])
  edge["Cloudflare<br/>rate limit, Turnstile,<br/>secret header"]
  cfd["CloudFront<br/>public site"]
  files[("Published files<br/>S3")]
  subgraph VPC["Private network, no NAT"]
    direction TB
    pf["<b>Public function</b><br/>Django in Lambda<br/>submit, search,<br/>edit, opt-out"]
    jf["<b>Jobs function</b><br/>Django in Lambda<br/>saves queued stalls"]
    lj["<b>Long jobs function</b><br/>Django in Lambda<br/>migrations"]
  end
  q[["Queue<br/>and dead-letter queue"]]
  pg[("Database<br/>RDS in elections, Pi between")]
  subgraph VM["VM, until doc 24's step 3c"]
    dj["Django<br/>admin, publishing, loads"]
  end

  br --> edge
  api --> edge
  edge --> cfd
  cfd -- "site, map data" --> files
  cfd -- "stalls, search" --> pf
  pf -- "submit and search read" --> files
  pf -. "queues new stalls" .-> q
  q -. "starts" .-> jf
  jf -- "saves stalls" --> pg
  lj -- "each release" --> pg
  pf -- "edits, opt-outs only" --> pg
  dj --> pg
  dj -. "publishes" .-> files
```

Left out to keep it readable: emails (SES, from the public function and Django), Discord pings and alarms (EventBridge), the secrets in SSM, the image in ECR, and Sentry. Doc 21 §10 and §11 draw them.

**Submit** (no database until the last step):

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant C as Cloudflare
  participant F as Public function
  participant Q as Queue
  participant M as SES
  participant J as Jobs function
  participant P as Database
  B->>C: POST /api/0.1/stalls/ with a Turnstile token
  C->>F: adds CF-Connecting-IP and the secret header
  F->>F: check the header, Turnstile, the fields and the<br/>election rules (published files), assign a ULID
  F->>Q: queue the stall, email and IP
  alt the queue write fails
    F-->>B: error
  end
  F->>M: confirmation email with a signed edit link
  Note over F,M: an email failure goes to Sentry and never fails the request
  F-->>B: 201
  Q->>J: starts with a batch
  J->>J: a booth that isn't active or is in another election<br/>goes to the dead-letter queue
  J->>P: save the stall as Pending, with the IP in its history
  J->>J: one Discord ping per batch
```

**Edit, including when the database is down:**

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser (/edit/{ulid})
  participant F as Public function
  participant P as Database
  participant S as SES
  B->>F: GET the stall (ULID, signed fields, signature)
  F->>F: check the signature (no database yet)
  alt bad signature
    F-->>B: refused
  else database down
    F-->>B: 503, "editing is unavailable right now, please try later"
  else stall not saved yet
    F->>P: read the stall
    F-->>B: 404, "still being processed, try again shortly"
  else election finished
    F->>P: read the stall and its election
    F-->>B: refused, "this election has finished"
  else
    F->>P: read the stall
    F-->>B: current details
    B->>F: send the edit with a Turnstile token
    F->>F: check Turnstile, the signature and today's edit rules
    F->>P: update the stall (back to Pending) and its history (IP)
    F->>S: "edit received" email
    F-->>B: 200
  end
```

**Opt-out:**

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser (/opt-out/{ulid})
  participant F as Public function
  participant P as Database
  B->>F: POST the ULID, signed fields and signature
  F->>F: check the signature (purpose opt-out, no expiry)
  alt bad signature
    F-->>B: refused
  else database down
    F-->>B: 503, "we can't do this right now, please try later"
  else
    F->>P: set mail_confirmed=False
    F-->>B: done
  end
```

**Old booth search** (never the database):

```mermaid
sequenceDiagram
  autonumber
  participant A as External API user
  participant C as Cloudflare and CloudFront
  participant F as Public function
  participant S as Published files
  A->>C: GET /api/0.1/polling_places/search/?election_id=…&polling_place_names=…
  C->>F: forwards, not cached
  F->>S: elections.json, then the election's points file
  F->>F: match the names, note each booth's card file
  F->>S: only the card files needed
  F-->>A: today's JSON layout, with the missing fields empty
```

---

## Direct edits and opt-outs (decision record, maintainer, 2026-12-24)

**Decided:** reading, editing and opting out of an existing stall go straight to the database through Django's own code. Only new stalls go on the queue. This replaced a plan to keep a copy of each stall in S3 so edits could work without the database.

**Why:** that plan needed an extra bucket, a clean-up job, a second kind of queue message and merge logic, for a rare case.

**What it costs (accepted; confirmed again 2026-12-31):** edits and opt-outs fail while the database is down. Between elections they depend on the Pi, and someone who hits an outage may not try again.

**Safeguards on the public function:**
- **The signature is checked before any database access.**
- **Its own database login, with few rights:** read elections and polling places, read and update stalls, add to the stalls history. Nothing on users, sessions or admin tables. Django may touch a little more; check in the PR.
- **Its own secrets.** It can't read admin's `SECRET_KEY` or sign-in keys.
- **Reserved concurrency** (about 20 to start; DR3 sets the real number) limits how many copies run, and so how many database connections edits can open. Over the limit, people see "try later". Submits, edits and searches share it, so a burst of searches could crowd out submits: DR3 tests that, and briefly caching search answers in CloudFront is the first fix to try.
- **The home Postgres is reachable from the private network between elections.** Already accepted for retiring the VM (doc 24 §4, "Reaching the Pi").

---

## Rules for every part C issue (on top of doc 18's and doc 20 §6's part D rules)

- All the code is in **`django/`**, and Terraform is in `infra/`. No second codebase and no shared package.
- **Changing the queue message:** bump its version, let the queue drain, then deploy. Both functions run the same image, so they're always released together.
- No personal data in logs, Sentry events, test fixtures or commits: no emails, IPs or signatures. Synthetic data only (round 139).
- Tests use pytest with moto and Turnstile's test keys (round 29), with no AWS access.
- Agents never apply Terraform or hold AWS, Cloudflare or SSM credentials. The maintainer sets secret values.
- **Each PR updates the runbook and `ARCHITECTURE.md`** where it changes how things run. Each issue lists what it adds.

---

## Dependencies

```mermaid
flowchart LR
  G["Doc 24 groundwork, in this order:<br/>A2 Python 3.12, A8 ULIDs, UP1 Django 5.2,<br/>AD1 settings, AD2 image,<br/>JB14 Discord, JB10 jobs function"]
  G --> C6[C6 queue and secrets]
  G --> C3[C3 signed links]
  C3 --> C4[C4 confirmation email]
  C6 --> C8[C8 public function on staging]
  C8 --> C9[C9 Cloudflare and new pages' addresses]
  C4 --> C10[C10 submit]
  C6 --> C10
  C10 --> C15[C15 save queued stalls]
  C3 --> C11[C11 new links, Turnstile on edits]
  C10 --> C11
  C8 --> C29[C29 search from files]
  C9 --> C18[C18 site: Turnstile, same-origin]
  C10 --> C18
  C11 --> C19[C19 site: edit and opt-out pages]
  C6 --> C20[C20 alarms]
  C15 --> C22[C22 staging switch]
  C18 --> C22
  C19 --> C22
  C29 --> C22
  C22 --> C25[C25 production go-live]
  C20 --> C25
  C25 --> C28["C28 remove backend.: done"]
  Z2[doc 24 Z2 health check] --> C28
```

**Numbers kept, so references don't shift.** Dropped or merged: C1 and C2 (no second codebase), C5 (into C4), C7 (doc 24 AD1-AD2), C12, C13 (into C11), C14 (into C10), C16, C17 (into C15), C21, C23, C24 (into every PR), C26 and C27 (into C28 and C8).

## Suggested order

Steps in the same row can run in parallel.

| Step | Issues |
|---|---|
| 0 | Doc 24's groundwork: A2, A8, UP1, AD1, AD2, JB14, JB10 |
| 1 | C6 (M), C3 (S) |
| 2 | C8 (M), C4 (M), C20 (S) |
| 3 | C9 (S), C10 (L), C29 (M) |
| 4 | C15 (M), C11 (M) |
| 5 | C18 (M), C19 (M) |
| 6 | C22 staging switch (S) |
| 7 | C25 production go-live (M) |
| 8 | C28 remove `backend.` (M): **done** |

**Total:** 15 issues (4 S, 10 M, 1 L), after 7 of doc 24's.

**Suggested:** do the go-live (C25) when no election is accepting submissions.

**If an election is called first,** the NSW setup (Django on the VM through `backend.`) still works.

---

## C3. Signed edit and opt-out links

**Goal:** new links that carry everything needed to check them, with their own key (doc 15 §6.4; maintainer, 6 Dec 2026).

**Where:** `make_confirmation_hash()`, `signatures_match()` and `create_stall_edit_url()` in `app/sausage/mailgun.py` (or wherever EM2 leaves them). Today's signature uses `SECRET_KEY` and a random token.

**Do:**
- Sign HMAC-SHA256 over the ULID, election id, state, `submitter_type` and a **purpose** (`edit` or `opt-out`), base64url. Compare with `hmac.compare_digest`.
- Build `/edit/{ulid}#...` and `/opt-out/{ulid}#...` on the public domain, with the signed fields and signature after the `#`.
- The key comes from settings: SSM in Lambda, the secrets env file on the VM.
- Expiry isn't in the link: reading and editing refuse a finished election. Opt-out links never expire.
- **Runbook:** where the key lives, and that changing it breaks every live link.

**Don't:** switch the emails to the new links yet (C22); remove today's helpers (C28).

**Acceptance:** changing any signed field fails the check; an edit signature fails as an opt-out, and the other way round.

**Ready when:** A8 merged.

**Suggested agent:** Copilot. **Estimate:** S.

**Refs:** doc 15 §6.4; rounds 9, 19, 20, 65; doc 09 §9.

---

## C4. The confirmation email without the database

**Goal:** submit can send today's confirmation email before the stall is saved (doc 15 §6.5; rounds 20, 41).

**Where:** `send_stall_submitted_email()` and its `stall_submitted_*` templates.

**Do:**
- Build the email from a plain dictionary instead of a saved `Stalls` row: the submission, the edit link, and the booth's name and address (or the stall's own `location_info` when there's no booth).
- **Wording:** clearer edit instructions for the new `/edit/` link. Claude drafts, the maintainer edits in the PR (round 41). No opt-out link, as today.
- Golden files for an owner, a tip-off, run-out, red-cross and an unofficial stall.

**Don't:** change the approval or "edit received" emails.

**Acceptance:** golden files match, with only the reworded lines changed; escaping tests for each field people type; the test makes no database queries.

**Ready when:** C3 merged.

**Suggested agent:** Claude. **Estimate:** M.

**Refs:** doc 15 §6.5; rounds 20, 41; doc 06 #2.

---

## C6. Terraform: the queue and its secrets

**Goal:** the queue and settings part C uses, per environment (doc 15 §6.3, §6.6, §7.4).

**Do:**
- **SQS** standard queue and **dead-letter queue**: 14 days' retention, SQS-managed encryption, `maxReceiveCount` 1,000, and a visibility timeout of 6 minutes (six times the jobs function's 1-minute limit).
- **SSM** parameters: the link key, the Turnstile secret, the secret header's value, and the email pause switch (plain, off by default). The maintainer sets the real values (round 40). Terraform uses the write-only `value_wo` argument, because with a plain `value` every refresh reads the real secret into its state, even with `ignore_changes`.
- **Runbook:** setting the values; visitors' IPs sit in the queues for up to 14 days.

**Acceptance:** `validate`, `fmt -check` and the PR plan are clean for staging.

**Ready when:** JB10 merged.

**Suggested agent:** Claude. **Estimate:** M.

**Refs:** doc 15 §6.3, §6.6; rounds 31, 40.

---

## C8. The public function and its place in CloudFront

**Goal:** the public function running on staging behind the site's own address.

**Do:**
- **An entry point** with its own settings and a short URL list: `POST /api/0.1/stalls/`, the read, edit and opt-out routes for one stall, and `GET /api/0.1/polling_places/search/`. Everything else is a 404. A small check rejects requests without the secret header, and the visitor's IP comes from `CF-Connecting-IP`.
- **One Lambda function** from AD2's image, in the VPC, with reserved concurrency (about 20) and its own role: send to the queue, send email from the site's SES identity, send Discord events, read its own SSM parameters, and read the data bucket.
- **Its own database login** ([safeguards](#direct-edits-and-opt-outs-decision-record-maintainer-2026-12-24)). Neither submit nor search opens a connection, so startup mustn't either.
- **A function URL**, as the origin for two behaviours on the site's distribution: `/api/0.1/stalls/*` and `/api/0.1/polling_places/search/` (the second replaces the January one that goes to `backend.`). Listed before `/api/0.1/*`. Never cached; all needed methods allowed; the query string, body, secret header and `CF-Connecting-IP` forwarded, but not `Host`, which a function URL would reject.
- No Origin Access Control: the header check does that job, and OAC needs a body hash on every POST.
- **Watch out:** the distribution replaces every 404's body with the site's 404 page. Our pages must go by the status code, not the body.

**Don't:** add WAF (§6.4) or put admin's routes in this function.

**Acceptance:** on staging, an unknown path and an admin path both 404; a request without the header is refused; the database login can't read the users table.

**Ready when:** C6 merged.

**Suggested agent:** Claude. **Estimate:** M.

**Refs:** doc 15 §6.0a, §6.6, §7.1; rounds 81, 150; doc 24 AD1-AD3.

---

## C9. Cloudflare changes and the new pages' addresses

**Goal:** Turnstile exists, and the new pages can be opened directly.

**Do:**
- Turnstile widgets for staging and production, managed mode (round 18), with the site keys as outputs.
- **Rate limit:** add the new opt-out address. Submit and edit keep today's addresses, so they're already covered. Keep it off admin's triage addresses (round 158).
- Copy the secret header's value to C6's SSM parameter.
- **CloudFront Function:** add `/edit/:` and `/opt-out/:` to the app's pages; keep `/edit-stall` until C28. Unit tests.

**Acceptance:** plan clean; function tests pass; after apply, a sixth write in 10 s from one IP is blocked.

**Ready when:** C8 merged.

**Suggested agent:** Claude. **Estimate:** S.

**Refs:** doc 15 §6.4, §7.1; rounds 18, 143, 150, 158-159.

---

## C10. Submit without the database

**Goal:** a submission is checked, stored safely on the queue and confirmed, with the database off (doc 15 §6.1-§6.2, §6.5).

**Where:** `StallsViewSet.create()` in `app/views/stall_views.py`; `StallsOwnerSubmissionSerializer` and `StallsTipOffSubmissionSerializer`, whose `election` and `polling_place` fields look up the database today; `app/sausage/elections.py`.

**Do:**
- **Check the fields** with the same serializers' rules, but with `election` and `polling_place` checked against the published files (`elections.json`, points and cards, kept in memory for a short time). Add the stricter food rules: `nothing` stands alone, and `run_out` needs another item.
- **Turnstile:** a helper that edits reuse (C11). Refuse a missing or bad token. If Cloudflare doesn't answer in about 2 s, accept, flag it and tell Sentry.
- Refuse a hidden or finished election, and polling-day-only tip-offs on other days.
- Assign a ULID, then **put the stall on the queue. If that fails, return an error.**
- **Then send the confirmation email** (C4) with C3's link, unless the pause switch is on. A failure goes to Sentry and the request still succeeds.
- Answer as today: 201 with an empty body, or 400 with the error.
- **Runbook:** the pause switch; what a submitter sees if saving later refuses the booth.

**Don't:** add a per-IP limit or idempotency keys (§6.4); ping Discord (C15 does).

**Acceptance:**
- **The whole flow passes in a test where any database query fails the test.**
- Tests for every form's current payload, unknown fields, status and triage fields, each tip-off rule, a finished election, each Turnstile outcome, and a queue failure (error, no email).
- An email failure still returns 201.

**Ready when:** C4 and C6 merged.

**Suggested agent:** Claude. **Estimate:** L.

**Refs:** doc 15 §6.1-§6.5; rounds 18, 26, 32, 35; doc 06 #1, #3; doc 09 §10.3.

---

## C11. Edits and opt-outs with the new links

**Goal:** a submitter opens the new link and edits their stall or opts out.

**Where:** `StallEditingPermissions`; `retrieve()`, `update_and_resubmit()` and `get_object()` in `app/views/stall_views.py`; `StallsOwnerUserEditSerializer`; `opt_out()` in `app/views/mail_management_views.py`.

**Do:**
- Accept C3's `edit` signature on the read and edit routes, **checked before any database access**. Old links keep working until C28.
- **Opt-out:** a POST on the stall (`/api/0.1/stalls/{ulid}/opt_out/`) that checks the `opt-out` signature. POST only, so a mail scanner opening the link can't opt someone out. No Turnstile. Say in the code that only the Mailchimp exports read the flag.
- A stall that isn't saved yet returns 404. A database that can't be reached returns 503 quickly, with a short connection timeout.
- Check Turnstile on edits only when its secret is set, so Django can be deployed before the site sends tokens.
- **Behaviour change:** the email can no longer be edited.
- Everything else stays: the finished-election and tip-off refusals, back to Pending, the "edit received" email, and the IP in the history.

**Don't:** check versions or handle conflicts (§14).

**Acceptance:** tests for a new link, an old link, a bad signature (no query made), each link used for the other purpose, an old election's opt-out link, a GET that opts nobody out, a stall not found, the database down, each Turnstile outcome, and an email in the request being ignored.

**Ready when:** C3 and C10 merged.

**Suggested agent:** Claude. **Estimate:** M.

**Refs:** doc 15 §6.2, §6.4; rounds 8, 26.

---

## C15. Save queued stalls

**Goal:** queued stalls reach the database and the admin queue within seconds (doc 15 §6.3, §6.3a).

**Where:** the jobs function (doc 24 JB10); a new `app/sausage/ingest.py`; the Discord ping and history IP in `app/signals.py`; `Stalls.ulid` (A8).

**Do:**
- The queue starts the jobs function with a batch. Only the messages that failed are retried, not the whole batch.
- Check each message again with the same serializers, this time against the database. Move a wrong version, a bad message, or a booth that isn't active or is in another election to the dead-letter queue, with the reason.
- Save the stall with the message's ULID, time and status Pending, and put the message's IP in its history row. The same message twice saves one stall.
- **Discord:** one ping per batch with the pending count, not one per stall.
- **Runbook:**
  - pausing the queue's trigger for a polling place reload or a database move, and turning it back on;
  - stalls in the dead-letter queue: find the reason, fix it, then **Start DLQ redrive** in the AWS console, within 14 days of the submission (maintainer, 2026-12-31: no command of our own);
  - after an outage, waiting stalls appear within a few minutes.

**Don't:** check "are polling places loaded" at this point (§6.3a); send the confirmation email.

**Acceptance:** tests for the same message twice, a wrong version, a refused booth, one bad message among good ones, the history IP, the times, and one Discord call per batch.

**Ready when:** C10 merged.

**Suggested agent:** Claude. **Estimate:** M.

**Refs:** doc 15 §6.3, §6.3a; rounds 8, 17, 19, 23, 26, 39.

---

## C18. Site: Turnstile, and writes on the site's own address

**Goal:** the forms post to the site's own hostname and send a Turnstile token.

**Where:** `public-redesign/src/app/services/api.ts` and `stalls.ts`, the four stall forms, and `VITE_API_BASE_URL` in `site_deploy.yml` (an absolute `backend.` address today).

**Do:**
- Load Turnstile in managed mode and fetch the token when Submit is pressed, on the add and edit forms. If it fails, say to try again, then to turn off ad blockers or switch networks. Report failures to Sentry.
- `VITE_API_BASE_URL` becomes the site's own `/api`, on staging at C22 and production at C25. The request addresses don't change.
- One line on the privacy page: Cloudflare checks the browser when a stall is submitted or edited.
- **Runbook:** what to tell people Turnstile keeps refusing.

**Don't:** add retries or saved drafts (§14).

**Acceptance:** unit tests for the payloads and the token step.

**Ready when:** C9 and C10 merged.

**Suggested agent:** Claude. **Estimate:** M.

**Refs:** doc 15 §6.0a, §6.2; rounds 18, 29, 35.

---

## C19. Site: the edit and opt-out pages

**Goal:** the new links open pages that read the signed fields from after the `#`.

**Where:** `public-redesign/src/app/routing/routes.tsx` (`/edit-stall/...` today) and the edit page under `src/features/`.

**Do:**
- **`/edit/{ulid}`:** fill the form with the stall's current details. Not found: say it's still being processed, try again shortly. Database down: say editing is unavailable right now, try later. The email address is no longer shown or edited.
- **`/opt-out/{ulid}`:** a button that sends the POST, then the result.
- Clear the part after the `#` from the address bar once read, and check Sentry and analytics don't carry it.
- Keep `/edit-stall/...` until C28.

**Acceptance:** tests for both pages: good link, bad link, finished election, not found yet, and unavailable.

**Ready when:** C11 merged.

**Suggested agent:** Claude. **Estimate:** M.

**Refs:** doc 15 §6.1, §6.4; rounds 19, 20, 65.

---

## C20. Alarms

**Goal:** failures reach the current Discord channel (doc 15 §8; round 155).

**Do:**
- Two CloudWatch alarms through doc 24's SM5: the dead-letter queue isn't empty, and the oldest queued message is older than about 20 minutes (longer than one retry).
- **Maintainer step:** Sentry rules for function errors and for Turnstile failing open.
- **Runbook:** what each means and the first step.

**Acceptance:** plan clean; after apply, a test message in staging's dead-letter queue posts to Discord.

**Ready when:** C6 merged and SM5 live.

**Suggested agent:** Claude. **Estimate:** S.

**Refs:** doc 15 §6.6, §8; rounds 21, 30, 155.

---

## C22. Staging switch

**Goal:** staging uses the public function for everything.

**Do:**
- Staging's site and search go to the function; Django's approval and "edit received" emails use C3's links. The maintainer sets the link key and the Turnstile secret first.
- Production mustn't get new links before its function is live: put them behind a per-environment setting that C25 turns on.
- **`ARCHITECTURE.md`:** the write path as it now runs.

**Acceptance:** on staging: submit, get the confirmation, edit, see it in admin, approve, opt out, and search by name. **Then with the database stopped:** a submit and a search still work, the edit and opt-out pages say to try later, and the queued stall appears once the database is back.

**Ready when:** C15, C18, C19 and C29 merged and applied on staging.

**Suggested agent:** Claude. **Estimate:** S.

**Refs:** doc 15 §6.0a, §6.4.

---

## C25. Production go-live

**Goal:** production uses the public function.

**Do:**
- The maintainer sets production's SSM values and link key, applies production's Terraform and releases.
- **Compare search first:** send the same searches to the VM and the function and explain every difference. Only the fields listed under C29 should differ.
- Check on production: a real submission, its email, its edit link, the stall in admin, an opt-out, a search, and the rate limit.

**Acceptance:** the checks above, recorded in the PR.

**Ready when:** C20 and C22 merged.

**Suggested agent:** Claude, with the maintainer applying and releasing. **Estimate:** M.

**Refs:** doc 15 §6.0a, §7.4.

---

## C28. Remove `backend.`

**Goal:** no public request reaches the VM: the definition of done.

**Do:**
- **Wait for 30 days** after the last election's emails, so few people still hold an old link.
- **Remove both names,** `backend.` and `staging-backend.`, from DNS and Terraform. No redirect.
- **Remove from Django:** the old link format and its helpers, the old `mail/opt_out/` view, the numeric lookup for old links, the old submit that saves straight to the database, and the unused `PUT`, `PATCH` and `DELETE` stall routes.
- **Remove the rest:** `backend_server.conf`, the `backend.` origin in CloudFront, its CORS settings, the old opt-out address in the rate limit, and `/edit-stall` on the site and in the CloudFront Function.
- **Runbook and `ARCHITECTURE.md`:** no mention of `backend.` remains.

**Don't:** keep a fallback route (§14: fix forward).

**Acceptance:** CI green; on staging the old routes no longer answer, and admin triage still works. Doc 24's Z3 is the final check.

**Ready when:** C25 has run in production for at least a week without a problem (suggested), and doc 24's Z2 has moved the health check.

**Suggested agent:** Claude. **Estimate:** M.

**Refs:** doc 15 §6.0a, §6.4, §14; rounds 22, 149, 157, 160.

---

## C29. Old booth search from the published files

**Goal:** `polling_places/search/` keeps working for external API users with the database down (doc 24 §9 Q14).

**Where:** `PollingPlacesSearchViewSet` and `PollingPlacesSearchFilter`, which query the database today; `build_points_and_cards()` in `app/sausage/publishing.py`, for the files' shapes.

**Do:**
- Find the election in `elections.json`, match names or ids in its points file, and read only the card files those booths are in. Keep parsed files in memory: a published version never changes.
- Answer in today's layout. Send these empty, because the card files don't hold them: `extras`, `facility_type`, the booth's `opening_hours`, and the stall's `extra_info`, `favourited`, `first_report` and `latest_report`.
- Match today's behaviour for names that match nothing, several booths with one name, `election_id=0` and a missing filter.
- Only `polling_place_names` works here, and only for public elections that aren't tests (maintainer, 2027-01-01; #4797 already does this on the VM). `ids` and `search_term` are for admin, through its own route.
- Accept long lists of names, up to CloudFront's 8,192-character limit for a URL.

**Don't:** publish a new file; read the database; revive the other lookups.

**Acceptance:**
- The same requests against the database version and the files version differ only in the fields listed above.
- The tests fail on any database query.
- A test with a very long list of names, and a time for the federal-sized fixture.

**Ready when:** C8 merged.

**Suggested agent:** Claude. **Estimate:** M.

**Refs:** doc 15 §4.3; doc 24 §9 Q14.
