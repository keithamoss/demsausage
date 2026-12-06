# 23. Part C issues: the serverless write path (draft for review)

Status: **draft, 2026-12-06.** For the maintainer to edit before any issues are created. Once agreed, each becomes a GitHub issue with the label **part-c**, under a milestone for the federal election (the NSW 2027 milestone only if part C is pulled into NSW).

**Scope.** Part C replaces Django's public stall endpoints with Python functions on AWS behind Cloudflare: submit, read, edit, opt-out and a notifier, writing each stall's current details to a private S3 bucket of edit files and its messages to an SQS queue that Django on the VM pulls into Postgres (doc 15 §6.0a-§6.6, §7.2). It's a **stretch for NSW** (built for NSW only if parts A and B finish early, rounds 45, 139) and **must land before the next federal election** (round 95). **There's no date:** NSW is expected to be the only election in 2027 (maintainer, 2026-12-06), which replaces doc 15 §13's "possibly from August 2027". The managed election-period database, which must also land before the federal election, is not part C and isn't covered here.

**Priority and definition of done (maintainer, 2026-12-06):** after NSW, the small block comes first ([doc 24](24-post-nsw-hosting-plan.md) step 1), then part C as the **first major item** (doc 24 step 2). It's done when **the public site has no direct reliance on the VM**: no request from the public site or an embed reaches Django or the VM. In practice that's C25 (the site writes to the functions in production) followed by C26 (`backend.` and Django's public stall endpoints removed). The order below is the shortest path to that. [Doc 24](24-post-nsw-hosting-plan.md)'s plan, written alongside this one, uses the same milestone; keep the two consistent.

**What still reaches the VM on `claude/nsw-trial`** (audited 2026-12-06):
- **Through `backend.`:** stall submit, the token-checked stall read for the edit page, edit (`update_and_resubmit`), all via `VITE_API_BASE_URL` in `public-redesign/src/app/services/api.ts` and `stalls.ts`; and the opt-out link in Django's emails (`/api/0.1/mail/opt_out/` on `backend.`, A23). Part C replaces all four (C10-C13, C18, C19), then C26 takes `backend.` off the VM (it stays only as a Cloudflare redirect for old opt-out links).
- **Not the VM:** map images and the og:image (`/api/0.1/map_image/{id}/`, `current_map_image/`) are on the public domain and served from S3 through the CloudFront Function's rewrite (A24, D5). Embeds read the same published files (B10). Every other read comes from `/data/...` or the compat copies (part B, A16). No extra issue is needed.
- **Indirect, not a request:** the VM still writes the published files (the RQ publish chain) and renders map images (Selenium). If the VM is down, the site keeps working on the last published data. Moving those off the VM is doc 15 §13 work (publish trigger off RQ, Pillow map images), not part C.

**Sources:** doc 15 §6.0a-§6.6 (the design), §7 (platform, reaching Postgres), §13 (post-NSW list) and §14 (dropped ideas); doc 09 (the first write-path plan; superseded where doc 15 differs, §12); doc 16 (advisory, partly superseded); doc 06 (the security findings). Doc 15 wins wherever these differ. Code references are to `claude/nsw-trial` (every NSW branch merged) as of 2026-12-06; re-check them before editing.

**How to read this:** the same as [doc 18](18-part-a-issues-draft.md). Each issue is written to be picked up cold. An issue is ready to start when its **Ready when** line holds. Estimates: **S** about a day of agent work and a short review, **M** two to three days, **L** a week or a long review.

---

## Decided and open

**Decided (doc 15, with rounds):**
- Five Python functions: submit, read (doc 15's token read, now reading the edit file), edit, opt-out, notifier (§6.1; round 32). Container images in ECR, keeping the last ~10 (rounds 78-79). Provisioned concurrency of 1 on submit around polling day, a Terraform variable flipped by PR (rounds 79-80).
- **No DynamoDB: edit files in S3** (maintainer, 6 Dec 2026; see "Edit files in S3" below). SQS queue plus a dead-letter queue, 14 days' retention on both (round 31); full-payload messages (round 19); exact schema-version match, anything else to the dead-letter queue (round 23).
- **Django on the VM pulls from the queue** (round 48), long-polling, within seconds (round 17). Fallbacks only if that fails: an IPv6 Lambda in a no-NAT VPC, or Hyperdrive through Cloudflare Tunnel (§7.2).
- **Postgres owns status and booth after ingest;** Django never writes or syncs the edit files (round 8). The files never hold email or IP, so nothing needs dropping after ingest (round 26 moot). The submitter's IP is kept in Postgres history only (round 19).
- One **hand-written JSON Schema** with a field allow-list, used by the form, the functions and ingest, with contract tests (round 32). Submit is tightened to the stricter noms rules (round 32).
- **ULID public ids;** links signed with a **separate HMAC key**; `secrets.token_urlsafe(16)` tokens; `hmac.compare_digest` (rounds 8-9). Edit links on `/edit/{ulid}#t=...&s=...` (round 19), opt-out on `/opt-out/{ulid}#t=...&s=...` (round 20), tokens in the fragment (round 65). Edit links expire when the election ends; opt-out links never do.
- **Turnstile** on submit and edit (rounds 7, 10), managed mode (round 18), token fetched on Submit, a retry message and no email fallback, failures counted in Sentry (round 35). Fails closed on a bad token, open with a flag if Cloudflare is unreachable (doc 09 §10.3). Test keys in dev and CI (round 29). The Cloudflare rate-limit rule stays on all year (round 159). **No in-function per-IP limit or idempotency keys** in the first version (§6.4).
- Functions compute the open rule themselves (round 35), from the shared package; run-out and red-cross tip-offs are polling-day only and can't be edited (round 26).
- **Notifier** sends the confirmation email immediately (round 8), taking booth details from the published data by booth id. Approval and decline emails stay in Django (round 20). Email rendering lives in the shared package; templates refreshed, Claude drafting and the maintainer editing (rounds 20, 41). Email-only pause switch (round 18). Mailgun for NSW; SES is on the post-NSW list (round 32, §13).
- **Discord:** one ping per ingest batch from Django, with the pending count from Postgres (rounds 8, 39).
- Shared package `shared/demsausage_core/` with its own `pyproject.toml` and no Django imports (round 84). Django and the functions on one Python version: A2 lands before or with part C (rounds 78, 116, 155).
- Secrets in SSM Parameter Store (round 40). Function logs in CloudWatch, no expiry until post-NSW log tiering (rounds 40, 81). Sentry without default PII, stripping `t` and `s` (§6.6).
- Old edit links, and edit links for stalls submitted before part C, break; no edit files are backfilled (rounds 8, 37). No rollback to Django's public endpoints (§14).
- **Ingest rules** (maintainer, 6 Dec 2026, confirming §6.3a):
  - ingest rejects a booth that isn't ACTIVE or is in another election; archived booth ids go to the dead-letter queue;
  - no rollback when an email fails: the stall is kept, and the failure is logged and alerted;
  - before a polling-place reload, the queue is drained and ingest paused (a runbook step).
- **No rebuild command** (maintainer, 6 Dec 2026); the edit bucket's versioning is the backup.
- **Front door: Lambda function URLs behind CloudFront** (maintainer, 6 Dec 2026). This reverses §14's "CloudFront or a Worker in the write path" (rounds 147-148) for part C. The browser still talks only to Cloudflare, and Cloudflare to CloudFront with the secret header (round 150). **The write paths are behaviours on the public site's own CloudFront distribution** (for example `/api/stalls/*`), on the same origin: no CORS, no extra hostname or certificate. Cloudflare's rate-limit rule and the secret-header transform apply to those paths (maintainer, 6 Dec 2026).
- **Function tests: pytest with moto in CI** (maintainer, 6 Dec 2026), settling round 78.
- **The notifier is invoked asynchronously** by the submit and edit functions (maintainer, 6 Dec 2026).
- **Secret header on the write API** (maintainer, 6 Dec 2026): Cloudflare adds a secret header on the write paths (round 150's pattern), and the functions reject requests without it. The secret is in SSM. The functions take the visitor's IP from `CF-Connecting-IP`.
- **Old opt-out links redirect** (maintainer, 6 Dec 2026): a Cloudflare rule sends `backend.`'s old `/api/0.1/mail/opt_out/` path to a public-site page that says the link has expired and how to opt out instead.
- **Mailgun at launch** (maintainer, 6 Dec 2026), for the functions and Django alike.
- **Shadow mode and the write load test are dropped** (maintainer, 6 Dec 2026), replacing round 7's staging shadow mode and round 21's extended load test. Provisioned concurrency stays a variable, without load-test sizing.
- **All four part C alarms** (maintainer, 6 Dec 2026), settling rounds 21 and 81.
- **ULID stall permalinks are out of scope** (maintainer, 6 Dec 2026). The ULID is used only in edit and opt-out links.
- **Email can't be changed when editing** (maintainer, 6 Dec 2026). This is a behaviour change: today `email` is in `StallsOwnerUserEditSerializer`'s fields. The edit message carries no email, and Django keeps the address it has (C12, C16, C19).
- **The submitter's IP reaches Postgres history for submits and edits** (maintainer, 6 Dec 2026). Today `pre_create_historical_record_callback` (`signals.py`) takes it from the live request with `get_client_ip()`, and ingest has no request. So the submit and edit functions put the IP from `CF-Connecting-IP` (trusted because of the secret header) in the queue message, and ingest sets the history record's `ip_address` from it. The IP never goes in the S3 file.
- **Turnstile gets one line on the privacy page** (maintainer, 6 Dec 2026), in C18.
- **Unofficial stalls keep today's emails** (maintainer, 6 Dec 2026; `send_stall_submitted_email()`, `get_booth_permalink()` and `get_edited_stall_promotion_html()` in `mailgun.py`). A stall with no booth shows the submitter's own `location_info` name and address, links to the election's map page, and its "edit received" email has no stall promotion. This is a deliberate exception to §6.1's "never from the request body", for stalls without a booth only.
- Alarms that come with part C (post-NSW, round 155; §13): dead-letter, queue backlog, function errors and Turnstile failing open, to the current Discord channel (rounds 30, 155).

**Open: questions for the maintainer** (answers go into the issues before they're created):
1. ~~Ingest rules that change behaviour~~ **Answered** (maintainer, 6 Dec 2026): yes to all three; see "Decided".
2. ~~Store rebuild command~~ **Answered** (maintainer, 6 Dec 2026): no. With edit files in S3, the bucket's versioning is the backup.
3. ~~Front door~~ **Answered** (maintainer, 6 Dec 2026): Lambda function URLs, as path behaviours on the public site's own CloudFront distribution (same origin, no CORS).
4. ~~Function tests~~ **Answered** (maintainer, 6 Dec 2026): pytest with moto in CI.
5. ~~Who removes email and IP from the store~~ **Moot** (maintainer, 6 Dec 2026): there's no store, and the edit files never hold email or IP.
6. ~~Notifier trigger~~ **Answered** (maintainer, 6 Dec 2026): invoked asynchronously by the submit and edit functions.
7. ~~Unofficial stalls' emails~~ **Answered** (maintainer, 6 Dec 2026): today's behaviour; see "Decided".
8. ~~Client IP and direct access~~ **Answered** (maintainer, 6 Dec 2026): a secret header from Cloudflare, checked by the functions; see "Decided".
9. ~~Opt-out links already emailed~~ **Answered** (maintainer, 6 Dec 2026): redirect them to an "expired" page (C19, C26).
10. ~~Email provider at launch~~ **Answered** (maintainer, 6 Dec 2026): Mailgun.
11. ~~Shadow mode and the load test~~ **Answered** (maintainer, 6 Dec 2026): both dropped (C21, C23).
12. ~~Alarm scope~~ **Answered** (maintainer, 6 Dec 2026): all four.
13. ~~ULID stall permalinks~~ **Answered** (maintainer, 6 Dec 2026): out of scope.
14. ~~Privacy wording~~ **Answered** (maintainer, 6 Dec 2026): one line about Turnstile, in C18.

---

## Edit files in S3 (decided, maintainer, 6 Dec 2026)

Two options were compared: doc 15's DynamoDB store, and stateless links pre-filled from the published card. The maintainer chose a third, **edit files in S3**:
- **No DynamoDB.** The submit function writes `{ulid}.json` to a **separate private S3 bucket**: the stall's details as the submitter sent them, with no email or IP. Then it queues the message. The file is written first; if queueing fails, the request fails (an orphan file is harmless).
- **Edits:** the edit function checks its up-front rules, reads the file, merges in only the editable fields from the request, writes it back, then queues. So the read-only fields (election, polling place, `location_info`, `submitter_type`) can't be altered in the file, even by the link holder. Last write wins.
- **Rule:** an edit link always shows the stall's current details, meaning the latest the submitter sent. Old links show the current file too, because the link carries only the ULID.
- **A small read function** (replacing doc 15's token read) checks the HMAC signature and returns the file. **Django never writes or syncs the file**, and sends nothing back.
- **The bucket:**
  - versioning, which is the backup;
  - a lifecycle rule deleting files a few weeks after the election ends;
  - private, with no CloudFront access;
  - IAM limited to `PutObject` for submit, `GetObject` and `PutObject` for edit, and `GetObject` for read.
- **Signed into the link:** the ULID, election id, state and `submitter_type`, so the edit function refuses finished elections and run-out or red-cross tip-offs up front. On `claude/nsw-trial`, the edit serializer makes `polling_place`, `election`, `location_info` and `submitter_type` read-only, and `update_and_resubmit` refuses only those two cases. So ingest has no edit-rejection path.
- **Email:** the notifier gets the address in its async-invoke payload from submit. Edits carry no address (it isn't editable or in the file), so Django sends the "edit received" email when it ingests the edit.
- **Booth snapshot** (maintainer, 6 Dec 2026): the file keeps a display snapshot of the booth's name and address, taken from the published data at submit time, next to the `polling_place` id. Postgres can later change a stall's booth without touching the file, in three paths on `claude/nsw-trial`: an admin matching an unofficial stall (`MatchUnofficialStallView`), the loader's `migrate_unofficial_pending_stalls`, and a polling-place reload remapping stalls (`loader.py`). So the edit page shows the snapshot as "where you submitted it". **Accepted staleness:** the snapshot is display only, with no sync, and Django never writes the file.
- **Accepted gap:** changes an admin makes to stall details aren't reflected in the file. admin-redesign has no stall-detail edit today. A "resync edit files for active elections" admin button is a possible later item, not an issue here.

**Rounds and earlier decisions this changes:**
- Round 8: editing still works during an outage, now from the file.
- Round 26: the "drop email and IP after ingest" step is moot; the file never holds them.
- Round 36 and today's earlier PITR and `prevent_destroy` decision: replaced by bucket versioning.
- Doc 15 §6.1 (token read becomes the read function), §6.3 (the store owns a stall until ingest; the notifier's "edit received" email before ingest) and §7.1 (DynamoDB in Hybrid 1).
- Doc 21 §7's diagram.
- Question 5 is moot.

---

## Rules for every part C issue (on top of doc 18's and doc 20 §6's part D rules)

- **Python 3.12** for Django and the functions: A2 lands before or with part C (§6.5), and before C1 in this order. Django stays on 4.2 until its own upgrade (§13).
- Functions live in **`serverless/`**, the shared package in **`shared/demsausage_core/`**, Terraform in `infra/` (§8a; round 84). The package has no Django imports.
- **One schema version at a time.** A schema change means draining the queue, then deploying the functions and Django's ingest together (§6.3).
- No personal data in logs, Sentry events, test fixtures or commits: no emails, IPs, tokens or signatures. Synthetic data only (round 139).
- Turnstile uses Cloudflare's published test keys in dev and CI (round 29).
- Agents never apply Terraform or hold AWS, Cloudflare or SSM credentials. Secret values are set by the maintainer, never in Terraform state or the repo (round 150 pattern).
- Function tests use **pytest with moto in CI** (maintainer, 6 Dec 2026), with no AWS access.
- Where behaviour changes, update `ARCHITECTURE.md` and the runbook in the same PR.

---

## Dependencies

```mermaid
flowchart LR
  A2[A2 Python 3.12] --> C1
  A8[A8 stall ULIDs] --> C1
  C1[C1 shared package] --> C2[C2 schema]
  C1 --> C3[C3 signed links]
  C1 --> C4[C4 email rendering]
  C4 --> C5[C5 email wording]
  C6[C6 TF edit bucket and queues] --> C8[C8 TF functions and API]
  C7[C7 function skeleton and build] --> C8
  C8 --> C9[C9 Cloudflare and edge]
  C2 --> C10[C10 submit]
  C3 --> C10
  C7 --> C10
  C10 --> C11[C11 read function]
  C10 --> C12[C12 edit]
  C3 --> C13[C13 opt-out]
  C7 --> C13
  C4 --> C14[C14 notifier]
  C10 --> C14
  C2 --> C15[C15 ingest: submits, opt-outs]
  C15 --> C16[C16 ingest: edits]
  C15 --> C17[C17 ingest runner, DLQ replay]
  C6 --> C17
  C9 --> C18[C18 site: Turnstile, functions API]
  C10 --> C18
  C12 --> C19[C19 site: edit and opt-out pages]
  C13 --> C19
  C8 --> C20[C20 alarms]
  C14 --> C22[C22 staging switch]
  C16 --> C22
  C17 --> C22
  C18 --> C22
  C19 --> C22
  C22 --> C24[C24 runbook]
  C20 --> C25[C25 production go-live]
  C22 --> C25
  C24 --> C25
  C25 --> C26[C26 remove backend. and Django public endpoints: done]
  C5 -.-> C25
```

**In words:** A2 and A8 first. The shared package (C1) unlocks the schema, links and email rendering. Terraform (C6, C8, C9) runs in parallel with the function code. The functions (C10-C14) and ingest (C15-C17) can be built side by side once C1-C3 are in. The site (C18, C19) needs the functions on staging. Then the staging switch and runbook, production, and finally removing `backend.` and Django's public endpoints, which is the definition of done. The dotted line is off the shortest path: C5's wording. C21 (shadow mode) and C23 (load test) are dropped.

---

## Suggested order

Shortest path to the definition of done (no public request reaches the VM), starting after the post-NSW review, with A2 and A8 merged first. Steps in the same row can run in parallel. Estimates are per issue.

| Step | Issues | On the path? |
|---|---|---|
| 1 | A2, A8 (if not already merged); C1 (M); C6 (M) | Yes |
| 2 | C2 (M), C3 (S), C4 (M); C7 (M) | Yes |
| 3 | C8 (M), then C9 (M); C10 (L) | Yes |
| 4 | C11 (S), C12 (M), C13 (S), C14 (M); C15 (L) | Yes |
| 5 | C16 (M), C17 (M); C20 (M) | Yes |
| 6 | C18 (M), C19 (M) | Yes |
| 7 | C22 staging switch (S); C24 runbook (M) | Yes |
| 8 | C25 production go-live (M) | Yes |
| 9 | C26 remove `backend.` and Django's public endpoints (M) | Yes: **done** |
| Alongside | C5 email wording (S): best before C25, but doesn't block it | No |

**Total:** 24 issues (C21 and C23 dropped; the numbers are kept): 5 S, 17 M, 2 L. Taking C5 off the path leaves 23 on it.

**Evidence for go-live** (shadow mode and the load test are dropped): the contract tests (C2), the staging switch's end-to-end check (C22) and the alarms (C20).

**Suggested:** do the production go-live (C25) when no election is accepting submissions, so no live edit links break (§6.4 accepts that they will).

**If part C is pulled into NSW** (only once parts A and B have merged, rounds 45, 139): A2 comes back into NSW scope with it (round 155), and everything above must fit before submissions open, which is unlikely. The NSW baseline through `backend.` stays the fallback (round 32).

---

## C1. Shared package `shared/demsausage_core/`

**Goal:** one pure-Python package that Django and the functions both install, holding the rules they must agree on (doc 15 §6.5; round 84).

**Where:**
- Not on `claude/nsw-trial` yet: only `shared/test-vectors/` exists (with A26's `election_open.json`).
- The rules to move: `is_election_open()`, `get_polling_date()`, `get_local_date()`, `is_it_election_day()` and `STATE_TIME_ZONES` in `django/demsausage/app/sausage/elections.py`; the tip-off checks in `StallsViewSet.create()` and `update_and_resubmit()` (`app/views/stall_views.py`); the ULID generator `new_ulid()` and `is_ulid()` in `app/sausage/ulids.py` (A8, on `claude/nsw-a8`).

**Do:**
- Create `shared/demsausage_core/` with its own `pyproject.toml`, Python 3.12, no dependencies beyond the standard library where possible.
- Move into it, as plain functions over plain values (dates, state codes, `submitter_type` strings, not models):
  - the open rule and polling-day check;
  - the tip-off rules: run-out and red-cross only on polling day and never editable; `TIPOFF_RUN_OUT` forces `noms.run_out`;
  - the ULID generator and check.
- Django calls the package; its wrappers that take models stay thin. Install the package into the Django image (`django/Dockerfile`, `pyproject.toml`).
- Add a test that imports the package with Django unconfigured.
- Run `shared/test-vectors/election_open.json` from the package's own tests, and add tip-off rule vectors to the same folder.
- A CI job for the package's tests (A1's workflow).

**Don't:** move the schema, links or email rendering here (C2-C4); change any rule's behaviour.

**Acceptance:**
- Django's suite passes unchanged; the package's tests pass on their own, with Django absent.
- The shared vectors pass in the package's tests, Django's and the site's Vitest.

**Ready when:** A8 merged, and A2 (which may land with part C, §6.5; first is simpler).

**Suggested agent:** Claude (packaging across two images).

**Estimate:** M.

**Refs:** doc 15 §6.5, §8a; rounds 78, 84, 116, 155; doc 16 row 4.

---

## C2. The submission JSON Schema and contract fixtures

**Goal:** one hand-written schema defines what a submission and an edit may contain, with an allow-list of fields, so mass assignment can't come back in the new path (doc 15 §6.4; doc 06 #1, #3).

**Where:**
- Today's rules: `StallsOwnerSubmissionSerializer`, `StallsTipOffSubmissionSerializer` and the user-edit serializers in `app/serializers.py` (after A4-A5); `noms_schema` and `stall_location_info_schema` in `app/schemas.py`; the stricter noms rules run at approve today (doc 15 §6.2 cites `serializers.py:460-477`; re-check).
- The site's forms: `stallOwnerForm.tsx`, `stallTipOffForm.tsx`, `stallTipOffFormRunOut.tsx`, `stallTipOffRedCrossOfShameForm.tsx`, and the edit form.

**Do:**
- Write the schema in `shared/demsausage_core/` (JSON Schema, hand-written; round 32): one per message type (submit, edit, opt-out), selected by `submitter_type` for owners and tip-offs, with `additionalProperties: false`.
- Express the stricter noms rules in it: `nothing` is exclusive; `run_out` needs another item.
- Edits carry only the stall's text fields: never status, triage fields, `polling_place`, `location_info` or email.
- A `schema_version` value and the queue message envelope: type, ULID, schema version, validated fields, submitter IP, timestamp (§6.3).
- **Contract fixtures:** a folder of payloads, each marked accept or reject, which C10-C13 and C15-C16 all run.
- A small validation helper in the package that both sides call.

**Don't:** generate the schema from Django (round 32 reversed round 16); add fields the forms don't send.

**Acceptance:**
- Every current form payload shape is in the fixtures and accepted.
- Fixtures reject: unknown fields, status or triage fields, a booth change on edit, the noms rule breaches.

**Ready when:** C1 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.2, §6.3, §6.4; rounds 19, 23, 32; doc 06 #1, #3.

---

## C3. Signed edit and opt-out links

**Goal:** Django and the functions make and check the same links, with a key that isn't Django's `SECRET_KEY` (doc 15 §6.4).

**Where:** `make_confirmation_hash()` and `signatures_match()` in `app/sausage/mailgun.py` (today `HMAC-SHA256(SECRET_KEY, f"{stall_id}{token}")`); `create_stall_edit_url()` in the same file.

**Do:**
- In the package: make a token (`secrets.token_urlsafe(16)`), sign HMAC-SHA256 over the ULID, the token, the stall's election id, its state and its `submitter_type` (maintainer, 6 Dec 2026), base64url; check with `hmac.compare_digest`.
- Build the two URLs: `/edit/{ulid}#t={token}&s={signature}` and `/opt-out/{ulid}#t={token}&s={signature}` on the public domain. The election id, state and `submitter_type` travel in the fragment too (short names chosen in the PR), so the functions can check them without a lookup.
- The key is passed in by the caller (from SSM in the functions, from Django's secrets env file for Django). A test-vector file in `shared/test-vectors/` pins signatures for given inputs.
- Expiry isn't in the link: callers check whether the signed election has finished (C11, C12). Opt-out links never expire.

**Don't:** switch Django's emails to the new links yet (C22); remove today's helpers (C26).

**Acceptance:** vectors pass; a changed ULID, token or election fails the check; the check is constant-time.

**Ready when:** C1 merged.

**Suggested agent:** Copilot (small, clear vectors).

**Estimate:** S.

**Refs:** doc 15 §6.4; rounds 9, 19, 20, 65; doc 09 §9.

---

## C4. Email rendering in the shared package

**Goal:** the notifier and Django render the same stall emails from a plain dict (doc 15 §6.5).

**Where:** `app/sausage/mailgun.py` (`get_mail_template()`, `send_stall_submitted_email()`, `send_stall_edited_email()`, `send_stall_approved_email()`, `get_booth_permalink()`), and `app/sausage/mail_templates/` (13 templates). A6 already escapes user fields.

**Do:**
- Move the templates and rendering into the package: a function per email taking a dict (stall fields, booth name, address and state, the links) and returning subject, HTML and **a plain-text version** (new).
- Escape every user field in both versions (doc 06 #2, A6's rule).
- Django's `mailgun.py` builds the dict from the model and calls the package. Sending stays in Django (`send()`, with A10's allowlist and timeouts).
- Golden files for each email from a synthetic stall.

**Don't:** change the wording yet (C5); move sending into the package.

**Acceptance:** Django's emails render as before (HTML golden files match today's output except for the added plain-text part); escaping tests cover each user field.

**Ready when:** C1 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.5; rounds 20, 41; doc 06 #2.

---

## C5. Refreshed email wording

**Goal:** clearer stall emails for part C's links (doc 15 §6.5; round 20).

**Do:**
- Claude drafts new wording for each email: clearer edit instructions (the new `/edit/` and `/opt-out/` links), plain-text versions that read well on their own.
- The maintainer edits the wording in the PR (round 41).
- Update the golden files.

**Don't:** change which emails are sent or when. Declining still sends no email (§6.5).

**Acceptance:** the maintainer approves the wording in the PR.

**Ready when:** C4 merged.

**Suggested agent:** Claude, with the maintainer editing.

**Estimate:** S.

**Refs:** doc 15 §6.5; rounds 20, 41.

---

## C6. Terraform: edit bucket, queues, ECR and the VM's queue access

**Goal:** the storage part C writes to, per environment (doc 15 §6.3, §6.6, §7.4).

**Where:** `infra/envs/staging`, `infra/envs/production`, `infra/modules/vm_publisher_user` (the VM's IAM user, scoped to the data bucket today).

**Do:**
- A module used by both env roots:
  - **The edit bucket** (maintainer, 6 Dec 2026): a separate private S3 bucket for `{ulid}.json` files, with Block Public Access, no CloudFront access, versioning (the backup), and a lifecycle rule deleting files, old versions included, a few weeks after the election ends (say the mechanism in the PR, for example the election id as an object tag or key prefix).
  - **SQS** standard queue (§6.3a's ordering rules assume it) and a **dead-letter queue**, both with 14 days' retention (round 31), and a redrive policy.
  - An **ECR** repository with a lifecycle rule keeping the last ~10 images (round 79).
  - **SSM** parameter names (SecureString) for the HMAC key, the Mailgun key and the Turnstile secret, with placeholder values that Terraform ignores afterwards; the maintainer sets the real ones (round 40).
- Extend the VM's IAM user: receive and delete on its environment's queue, and what C17's replay needs on the dead-letter queue (§7.4). Nothing else.
- Tags as part D's rules.

**Don't:** create the functions or API (C8); store any secret value in state.

**Acceptance:** `terraform validate`, `fmt -check` and the PR plan are clean for staging; the VM policy is shown in the PR.

**Ready when:** part D's staging stack is live (D4). Doesn't need C1.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.3, §6.6, §7.2, §7.4; rounds 31, 36, 40, 48, 79.

---

## C7. Function skeleton and image build workflow

**Goal:** a common layout for the five functions, one image build, and a CI workflow that pushes images to ECR (doc 15 §6.6).

**Do:**
- `serverless/` with one Dockerfile (Python 3.12; the base image is open, so choose and justify it in the PR, doc 16 row 14) copying in `shared/demsausage_core/`, and one handler module per function.
- Shared helpers in `serverless/`:
  - read SSM parameters at cold start and cache them;
  - Sentry, in Django's existing project, tagged by component, **without** `send_default_pii`, stripping `t` and `s` from URLs (§6.6);
  - reject requests without the secret header (from SSM; maintainer, 6 Dec 2026), and take the visitor's IP from `CF-Connecting-IP`;
  - read the published election data (`data/elections.json`, points and cards) from the data bucket, cached briefly.
- A GitHub Actions workflow: on `serverless/` or `shared/` changes, test; on push to `staging` or `production`, build and push to that environment's ECR repository with its own OIDC role (written here, trusted only from its branch; the maintainer applies the role change in `infra/bootstrap` as for D1).
- Test setup: pytest with moto, in the CI workflow above.

**Don't:** write the functions' logic (C10-C14).

**Acceptance:** the workflow builds the image on a PR; a hello-world handler passes a local invoke test; Sentry scrubbing has a test.

**Ready when:** C1 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.5, §6.6, §7.4; rounds 30, 78-79.

---

## C8. Terraform: functions, function URLs behind CloudFront, and IAM

**Goal:** the functions running on staging as function URLs behind CloudFront (maintainer, 6 Dec 2026).

**Do:**
- Five Lambda functions from C7's images, each with its own least-privilege role:
  - submit: `PutObject` on the edit bucket; edit: `GetObject` and `PutObject` on it; both: send to the queue, read the data bucket, read their SSM parameters (the secret header's included);
  - read: `GetObject` on the edit bucket, read the HMAC key;
  - opt-out: send to the queue, read the HMAC key;
  - submit and edit also get `lambda:InvokeFunction` on the notifier only;
  - notifier: read the data bucket and the Mailgun key (Mailgun at launch). Its async invocations get a failure destination (an SQS queue or SNS topic) after Lambda's built-in retries, so a lost email is visible (C20's function-error alarm covers it).
- **Function URLs** for submit, read, edit and opt-out (not the notifier), as origins of **path behaviours on the public site's own CloudFront distribution** (for example `/api/stalls/*`; maintainer, 6 Dec 2026), added to the staging and production env roots. The functions check the secret header (C7), so Origin Access Control isn't needed, which avoids its body-hash requirement for POSTs. Same origin, so no CORS. The CloudFront Function's secret-header check runs on these behaviours too, and its rewrites must leave the write paths untouched. The behaviours forward the body, the secret header, `CF-Connecting-IP` and the Turnstile token, and never cache.
- Provisioned concurrency on submit as a variable, default 0 (rounds 79-80).
- Reserved concurrency only if it's needed to protect the email provider (say which in the PR).
- CloudWatch log groups with no expiry (round 81).

**Don't:** add WAF (§6.4, doc 09 §11); add a VPC (§7.2); put Cloudflare records here (C9; round 158).

**Acceptance:** PR plan clean; IAM policies shown in the PR; after the maintainer sets the secrets and the apply runs, each route answers on staging.

**Ready when:** C6 and C7 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.0a, §6.6, §7.1, §7.2; rounds 56, 78-81, 150; doc 16 §2 (OAC on the function URL).

---

## C9. Cloudflare and edge changes

**Goal:** the write API reachable through Cloudflare with Turnstile and the rate-limit rule, and the site's new pages deep-linkable (doc 15 §7.1, §7.4).

**Where:** `infra/cloudflare/main.tf` (the one rate-limit rule, every record, the certificates); `infra/cloudfront-function/index.js` (`APP_SHAPES`, which has `/edit-stall` routes today).

**Do:**
- In `infra/cloudflare`: no new record or certificate, because the write paths are on the site's own hostname (maintainer, 6 Dec 2026). Turnstile widgets for the staging and production hostnames (managed mode, round 18), the site keys as outputs, the secrets passed to SSM by the maintainer.
- **The rate-limit rule:** add the functions' submit, edit and opt-out paths under the write prefix (for example `/api/stalls/`), keeping today's `backend.` paths until C26. The rule can match only paths, not hostnames (round 158), so choose the functions' paths so they don't match admin triage paths. 5 per 10 s per IP stays (round 159).
- **Secret header:** the transform rule adds it on the write paths (the site's existing transform may already cover them; extend it if not), generated as round 150's is, with its value written to SSM for the functions (maintainer, 6 Dec 2026).
- **CloudFront Function:** add `/edit/:` and `/opt-out/:` to the app routes; keep `/edit-stall` until C26. Unit tests.
- Rule changes roll out by hostname where the rule allows (§7.4).

**Don't:** remove `backend.` (C26).

**Acceptance:** plan clean; CloudFront Function tests pass; after apply, the staging write API answers through Cloudflare and a sixth request in 10 s from one IP is blocked.

**Ready when:** C8 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.4, §7.1, §7.4; rounds 18, 143, 150, 158-159.

---

## C10. Submit function

**Goal:** a submission is checked and stored durably without Django (doc 15 §6.1-§6.2).

**Do:**
- Verify the Turnstile token with `siteverify`: reject a missing or invalid token; if Cloudflare is unreachable or times out (about 2 s), accept with a `captcha_unverified` flag and report to Sentry (doc 09 §10.3). Put this in a helper the edit function reuses.
- Validate against C2's schema.
- Reject a hidden or finished election (the open rule from C1, on the published election data), and run-out or red-cross tip-offs outside polling day in the state's time zone (§6.2). `TIPOFF_RUN_OUT` forces `noms.run_out`.
- Assign a ULID (C1). Write `{ulid}.json` to the edit bucket: the stall's details, no email or IP, plus a display snapshot of the booth's name and address from the published data next to the `polling_place` id (stalls without a booth already carry their own `location_info`) (maintainer, 6 Dec 2026). Then send the full message to the queue (§6.3), with the visitor's IP from `CF-Connecting-IP` for history (maintainer, 6 Dec 2026). If the queue write fails, the request fails; the orphan file is harmless (maintainer, 6 Dec 2026).
- Invoke the notifier asynchronously with what the email needs, address included (maintainer, 6 Dec 2026). A failed invoke call fails the request; a failed email doesn't.
- Return the same success and error shapes the site handles today (201 with an empty body; 400 with the error).

**Don't:** add a per-IP limit or idempotency keys (§6.4); ping Discord (§14).

**Acceptance:** every C2 contract fixture gets the expected result; tests for each tip-off rule, a finished election, each Turnstile outcome, a queue failure, and that the file holds no email or IP.

**Ready when:** C2, C3 and C7 merged.

**Suggested agent:** Claude.

**Estimate:** L.

**Refs:** doc 15 §6.1, §6.2, §6.3, §6.4; rounds 18, 26, 32, 35; doc 09 §3, §10.3.

---

## C11. Read function

**Goal:** the edit page shows the stall's current details from its edit file (maintainer, 6 Dec 2026).

**Do:**
- Check the signature (C3) with the secret only, no database.
- Refuse once the signed election has finished (the open rule on published data), with today's "election has finished" message and status (418 today, `StallsViewSet.retrieve()`).
- Return `{ulid}.json` from the edit bucket: the latest details the submitter sent. Old links get the current file too.
- A missing file (a stall submitted before part C, or an expired one) returns a clear not-found.

**Acceptance:** tests for a good link, a bad signature, a finished election, a missing file, and an old link getting the latest file.

**Ready when:** C10 merged.

**Suggested agent:** Copilot.

**Estimate:** S.

**Refs:** doc 15 §6.1, §6.4; maintainer, 6 Dec 2026 (edit files in S3).

---

## C12. Edit function

**Goal:** a submitter edits their stall during an outage (doc 15 §6.1; round 8).

**Do:**
- Check Turnstile (C10's helper) and the signature.
- Reject edits to run-out and red-cross tip-offs and to finished elections, from the signed `submitter_type`, election and state.
- Validate the edit against C2's edit schema: text fields only, never email, location or booth. **Behaviour change:** the email can no longer be edited (today `StallsOwnerUserEditSerializer` includes it; maintainer, 6 Dec 2026).
- Overwrite `{ulid}.json` with the edited details, then send the edit message (with its timestamp, which becomes `owner_edit_timestamp`) to the queue. Last write wins (maintainer, 6 Dec 2026). Read the file first and merge in only the editable fields, so the read-only fields (election, polling place, `location_info`, `submitter_type`) never change (maintainer, 6 Dec 2026). The request carries only the editable fields.
- **The edit message is exactly** the envelope (type and schema version), the ULID, the editable fields, the edit timestamp and the visitor's IP from `CF-Connecting-IP`. It never carries the booth, location, election or email (maintainer, 6 Dec 2026). The IP never goes in the file.
- No email here: edits carry no address, so Django sends the "edit received" email at ingest (C16).

**Don't:** check versions or handle conflicts (§14).

**Acceptance:** contract fixtures for edits pass, including one with an email field rejected; tests for each rejection; the message carries the IP and the file doesn't.

**Ready when:** C10 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.1, §6.2, §6.3; rounds 8, 26.

---

## C13. Opt-out function

**Goal:** the opt-out link works without Django (doc 15 §6.1, §6.4).

**Do:**
- Accept a POST with the ULID, token and signature (the site page reads them from the fragment, C19, so link scanners can't opt people out by prefetching).
- Check the signature (opt-out links never expire) and queue an opt-out message.
- No Turnstile (doc 15 names it on submit and edit only).

**Acceptance:** tests for a good link, a bad signature, an old election's link still working, and a GET doing nothing.

**Ready when:** C3 and C7 merged.

**Suggested agent:** Copilot.

**Estimate:** S.

**Refs:** doc 15 §6.1, §6.4; rounds 9, 20, 26.

---

## C14. Notifier function and the email-only pause switch

**Goal:** the submitter gets their confirmation email, with the edit link, straight away (doc 15 §6.1, §6.5).

**Do:**
- Invoked asynchronously by the submit and edit functions (maintainer, 6 Dec 2026); after Lambda's retries, failures go to C8's failure destination.
- Booth name, address and state from the **published data by booth id** (points file, then the card), never from the request body.
- **Stalls with no booth keep today's emails** (maintainer, 6 Dec 2026): the submitter's own `location_info` name and address, a link to the election's map page (as `get_booth_permalink()` does), and no stall promotion in the "edit received" email (as `get_edited_stall_promotion_html()`).
- Render with C4 (C5's wording once merged), make the edit link with C3, send with Mailgun (maintainer, 6 Dec 2026), with an HTTP timeout. On staging, send only to A10's allowlist.
- **Email-only pause switch** (§6.6): a flag in a small config file in storage, read with about 30 s caching; a Django management command (`--json`) flips it. Submissions keep being accepted.
- Failures go to Sentry, without the address.

**Don't:** send approval or decline emails (Django's, §6.5); ping Discord.

**Acceptance:** golden-file tests of the sent body for an owner and a tip-off; a test that request-body booth fields are ignored; pause switch tests.

**Ready when:** C4 and C10 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.1, §6.5, §6.6; rounds 8, 18, 20.

---

## C15. Django ingest: submits and opt-outs

**Goal:** queued stalls reach Postgres and the admin queue (doc 15 §6.3, §6.3a).

**Where:** new `app/sausage/ingest.py`; the Discord ping in `post_save_stall_status_changed_to_pending` (`app/signals.py`); history IP in `pre_create_historical_record_callback`; `Stalls.ulid` (A8), `reported_timestamp`.

**Do:**
- Core function shaped `process_batch(messages) -> failed_message_ids` (doc 16 row 8), so the VM command now and an SQS-triggered Lambda later can both wrap it.
- **Re-validate every message** against the schema and reject any other schema version (to the dead-letter queue, §6.3).
- Idempotent on the ULID and message: a repeated message creates nothing new.
- Create the stall with the message's ULID, `reported_timestamp` from the message and status Pending. Set the history record's `ip_address` from the message (maintainer, 6 Dec 2026): today `pre_create_historical_record_callback` reads it from the request, and ingest has none.
- **Booth checks** (maintainer, 6 Dec 2026): the polling place must be ACTIVE and in the stall's election; otherwise the message goes to the dead-letter queue with the reason.
- **Opt-outs** set `mail_confirmed = False`, as today.
- **Discord: one ping per batch** (up to 10 stalls) with the batch size and the pending count from Postgres, with a timeout; suppress the per-row signal ping during ingest.
- **Email failures don't roll back** (maintainer, 6 Dec 2026): keep the stall, log the failure and send it to Sentry so it alerts.

**Don't:** re-apply the "polling places loaded" check using ingest-time state (§6.3a); send the confirmation email (the notifier's).

**Acceptance:** every C2 fixture gets the same accept or reject result as the functions; tests for idempotency, an unknown schema version, the submit's history row getting the message's IP, the timestamps, one Discord call per batch.

**Ready when:** C2 merged.

**Suggested agent:** Claude.

**Estimate:** L.

**Refs:** doc 15 §6.3, §6.3a, §6.5; rounds 8, 19, 23, 26, 39; doc 16 row 8.

---

## C16. Django ingest: edits

**Goal:** queued edits update the stall in Postgres the way today's resubmit does (doc 15 §6.2, §6.3a).

**Do:**
- Retry (fail the message) when the stall isn't there yet; ignore an edit older than the stored `owner_edit_timestamp` (§6.3a).
- Set `owner_edit_timestamp` from the message.
- Write only the text fields: never status, triage fields, `polling_place` or `location_info`. Reset an Approved or Declined stall to Pending (today's rule), so an admin's match is never undone (§6.2).
- Send the "edit received" email for every ingested edit, through C4: Django has the address and the functions don't (maintainer, 6 Dec 2026).
- History records the edit, with `ip_address` set from the message (maintainer, 6 Dec 2026).
- The edit message never carries the booth, location, election or email (C12), and ingest ignores them anyway. Never change the stall's email: edits carry none, and Django keeps the address it has (a behaviour change; maintainer, 6 Dec 2026).

**Acceptance:** tests for out-of-order edits, a missing stall, a forbidden field, reset to Pending from each status, the edit's history row getting the message's IP, and the email unchanged.

**Ready when:** C15 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.2, §6.3, §6.3a.

---

## C17. Ingest runner on the VM and dead-letter replay

**Goal:** Django pulls from the queue within seconds, and dead letters can be replayed after a fix (doc 15 §6.6, §7.2).

**Do:**
- A management command that long-polls the queue, calls `process_batch()`, deletes the messages that succeeded, and logs a JSON line per batch (no personal data). Runs as its own long-lived process on the VM next to the RQ worker; the maintainer adds it to the VM's deploy config (runbook step).
- A `--json` management command that moves messages from the dead-letter queue back to the main queue, with a count and a dry run.
- A way to pause and resume ingest for a polling-place reload (stopping the runner's process may be enough; say which in the PR).
- Settings for the queue URLs; credentials from the VM's environment key (C6).

**Acceptance:** tests with a fake queue: success deletes, failure leaves the message for retry, a stop signal finishes the batch.

**Ready when:** C6 and C15 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.3, §6.6, §7.2; rounds 17, 48, 85.

---

## C18. Site: Turnstile and the functions' API

**Goal:** the add-stall and edit forms post to the functions with a Turnstile token (doc 15 §6.0a, §6.2).

**Where:** `public-redesign/src/app/services/stalls.ts` (`addStall`, `updateStallWithCredentials`, `getStall`), the forms in C2's list; `site_deploy.yml` sets `VITE_API_BASE_URL` per branch (an absolute `backend.` URL today).

**Do:**
- Load Turnstile in managed mode and fetch the token **when Submit is pressed** (`execution: execute`), on the add and edit forms.
- On failure, say to try again, and if it keeps failing, to turn off ad blockers or switch networks (§6.2). Report failures to Sentry.
- Send C2's payload shape to the functions' same-origin paths (for example `/api/stalls/...`; maintainer, 6 Dec 2026). No credentials or CORS handling is needed. The edit form sends only the editable fields.
- Turnstile test keys in dev and CI.
- Add one line to the privacy page about Turnstile: Cloudflare checks the browser when a stall is submitted or edited (maintainer, 6 Dec 2026).

**Don't:** change the production `VITE_API_BASE_URL` (C25); add retries or saved drafts (§14).

**Acceptance:** unit tests for the payload and the token step; on staging (after C22) a submit works end to end.

**Ready when:** C9 and C10 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.0a, §6.2; rounds 18, 29, 35.

---

## C19. Site: `/edit/{ulid}` and `/opt-out/{ulid}` pages

**Goal:** the new links open pages that read the token from the fragment (doc 15 §6.4).

**Where:** `public-redesign/src/app/routing/routes.tsx` (`/edit-stall/...` today) and the edit page under `src/features/`.

**Do:**
- `/edit/{ulid}`: read `t` and `s` from the fragment, pre-fill the form from the read function (the current edit file); show the booth snapshot as "where you submitted it", and never fail if that booth id has gone from the published data (maintainer, 6 Dec 2026); take the election from the signed fields (not the path), and submit edits through C18. The form no longer shows or edits the email address: a behaviour change, since today's edit form lets owners change it (maintainer, 6 Dec 2026).
- `/opt-out/{ulid}`: read the fragment and POST to the opt-out function; show the result.
- Clear the fragment from the address bar after reading it, and check the site's Sentry events and analytics page views don't carry `t` or `s`.
- `/opt-out/expired`, or a path of the PR's choosing: a page saying the opt-out link has expired, and how to opt out instead. C26's redirect sends old links here (maintainer, 6 Dec 2026).
- Keep `/edit-stall/...` until C26.

**Acceptance:** tests for both pages with fixture responses: good link, bad link, finished election, missing file.

**Ready when:** C12 and C13 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.1, §6.4; rounds 19, 20, 65.

---

## C20. Part C alarms

**Goal:** part C's failures reach the current Discord channel (doc 15 §8, §13; round 155).

**Do:**
- CloudWatch alarms: any message in the dead-letter queue; a queue backlog (oldest message age) that means ingest has stopped; any function error; Turnstile failing open (a metric the functions emit when they accept unverified).
- Route them CloudWatch → SNS → a small non-VPC function → Discord (round 87), with the webhook URL in SSM. Doc 24's SM5 builds this path in its small block; reuse it rather than building another.
- All four alarms (maintainer, 6 Dec 2026).

**Don't:** add the other post-NSW alarms (publish lag, the Sentry 5xx rule, the budget forwarder, bounce and complaint); they're separate post-NSW items.

**Acceptance:** plan clean; after apply, a test message in the staging dead-letter queue posts to Discord.

**Ready when:** C8 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.6, §8, §13; rounds 21, 30, 81, 87, 155.

---

## C21. ~~Staging shadow mode~~: dropped

Dropped by the maintainer (6 Dec 2026). The number is kept so the other issue numbers don't change.

---

## C22. Staging switch

**Goal:** staging's site and Django use part C end to end (doc 15 §6.0a).

**Do:**
- `site_deploy.yml`: staging's `VITE_API_BASE_URL` points at the same-origin write paths (the staging functions); production keeps `backend.` until C25.
- Django's emails (approval and Django-sent "edit received") link with C3's new `/edit/` and `/opt-out/` links, using the HMAC key from Django's secrets env file.
- Tell the maintainer to set the key on staging's Django before merging.
- Staging switches before production, and Django's code is shared, so production mustn't get the new link format before its functions are live. Either release nothing from `staging` to `production` between C22 and C25, or put the link format behind a per-environment setting that C25 turns on for production. The maintainer chooses; say which in the PR.

**Acceptance:** on staging: submit, receive the confirmation, open the edit link, edit, see the stall in admin, approve, opt out.

**Ready when:** C14 and C16-C19 merged and applied on staging.

**Suggested agent:** Claude.

**Estimate:** S.

**Refs:** doc 15 §6.0a, §6.4, §6.5.

---

## C23. ~~Write load test on staging~~: dropped

Dropped by the maintainer (6 Dec 2026). Provisioned concurrency on submit stays a Terraform variable (C8), without load-test sizing.

---

## C24. Part C runbook and `ARCHITECTURE.md`

**Goal:** the maintainer can run part C from a phone (doc 15 §8; round 120).

**Do:** add to the election and polling-day runbooks (D14), or a `docs/runbooks/part-c.md` linked from them:
- what still works when Django or Postgres is down (submits and edits queue for up to 14 days; nothing reaches admin);
- dead letters: find the reason, fix, replay (C17);
- before a polling-place reload, drain the queue and pause ingest, then resume (C17);
- the email-only pause switch;
- flipping provisioned concurrency the week before polling day and off the day after (round 80);
- Turnstile complaints from users;
- setting and rotating the SSM secrets;
- restoring an edit file from the bucket's versions if one is damaged.

Update `ARCHITECTURE.md`'s write path.

**Acceptance:** the maintainer walks through it on staging.

**Ready when:** C22 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.6, §8; rounds 80, 85, 120.

---

## C25. Production go-live

**Goal:** the public site writes to the functions in production (doc 15 §6.0a).

**Do:**
- Production values: `VITE_API_BASE_URL` for production in `site_deploy.yml`; production's Turnstile site key; the env root's functions applied with production images.
- The maintainer sets production's SSM secrets and Django's HMAC key, then releases `staging` to `production`.
- Check: a real submission, its email, its edit link, ingest into admin, an opt-out; the rate-limit rule on the new paths.

**Acceptance:** the checks above on production, recorded in the PR.

**Ready when:** C20, C22 and C24 merged.

**Suggested agent:** Claude, with the maintainer applying and releasing.

**Estimate:** M.

**Refs:** doc 15 §6.0a, §7.4.

---

## C26. Remove Django's public stall endpoints and `backend.`

**Goal:** the old public write path is gone once part C carries the traffic (doc 15 §6.0a, §6.4; round 22).

**Do:**
- Remove anonymous `create`, the token-checked `retrieve` and `update_and_resubmit` from `StallsViewSet`, `StallEditingPermissions`' public branches, the public submission and user-edit serializers, and the public `mail/opt_out/` view. Keep the admin actions.
- Remove `make_confirmation_hash()`'s `SECRET_KEY` signing, `create_stall_edit_url()`'s old format, and the ULID-or-numeric lookup A8 added for old links.
- **Redirect old opt-out links** (maintainer, 6 Dec 2026): a Cloudflare redirect rule (in `infra/cloudflare`) sends `/api/0.1/mail/opt_out/` on `backend.` and `staging-backend.` to C19's expired page. Cloudflare runs rules only on proxied records, so keep those two records proxied, pointing nowhere the VM serves; say how in the PR. Nothing reaches the VM.
- Remove `nginx-prod/nginx/backend_server.conf`, the VM origin behind the `backend.` and `staging-backend.` records, the old paths in the rate-limit rule, `/edit-stall` in the CloudFront Function and the site's old route.
- The health check moves off `backend.` first (doc 24 Z2, its question 11).
- Rename `filter_class` to `filterset_class` in the views touched (§6.3a).
- Remove the default `update`, `partial_update` and `destroy` routes on `StallsViewSet` (`PUT`, `PATCH` and `DELETE /stalls/{id}/`): it's a full `ModelViewSet`, so they're open to any logged-in user, though nothing calls them (maintainer, 6 Dec 2026; doc 24's small block may take this first).
- Delete the tests for what's removed; keep the lasting security tests that still apply to ingest.

**Don't:** keep a fallback route (§14: fix forward).

**Acceptance:** CI green; on staging the old routes 404; admin triage still works.

**Ready when:** C25 has run in production for at least a week without a write-path problem (suggested); doc 24's Z2 merged.

**Suggested agent:** Claude.

**Estimate:** M.

**Refs:** doc 15 §6.0a, §6.4, §9.4, §14; rounds 22, 149, 157, 160.
