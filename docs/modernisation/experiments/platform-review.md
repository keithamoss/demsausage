> Delivery-architect review, 2026-12-03. Done blind: the reviewer saw doc 15 with §7.1 removed, the
> vendor facts in [`platform-vendor-facts.md`](platform-vendor-facts.md) (one fact corrected by the main
> session: D1 has an `oc` Oceania hint), the repo and the Mapa CDK stacks, but not the earlier cost
> comparison. Code claims spot-checked by the main session. Decisions taken on it are in doc 15 (round 32).

# Platform review for the serverless public site (blind to the earlier comparison)

**Pick: Hybrid 1.** Keep Cloudflare in front, as it is today, for DNS, the proxy, Turnstile, the rate-limit rule and caching of immutable files. Behind it put CloudFront, S3, Python Lambdas, DynamoDB, SQS and SES. Django on the VM pulls from SQS. It scores 22/25, ahead of pure AWS (20), Hybrid 3 (20, but it fails a hard goal), Hybrid 2 (17) and pure Cloudflare (14).

Sources: the blind doc 15, `vendor-facts.md`, docs 06, 07 §14.3 and 09 (headings only), the Mapa `cdk/` stacks, and the code cited below. I did not read the real doc 15 or anything under `experiments/`.

## 0. Infrastructure facts that change the picture
- **Postgres already runs on AWS EC2, separate from the Django VM.** `README.md:246-280` ("When the EC2 we're currently running the database in reboots, its public IP … change[s]"). Django runs on a DigitalOcean droplet (`README.md:135`, `ENVIRONMENTS.md:3`). Production Redis is on the DB host (`README.md:266`).
- **The database allowlist is probably an AWS security group.** Mapa adds its Lambda IPv6 `/64`s to `ProjectsDatabaseSecurityGroup` `sg-08651a2d801c9164f` (`mapa/cdk/lib/mapa-infra-stack.ts:82-86, 117-129`). That this is the same host as demsausage's database is an inference; please confirm.
- **CI never deploys and never runs tests.** `staging_cicd.yml` and `prod_cicd.yml` only build images and push them to Docker Hub. The "test, lint, typecheck before deploy" step in doc 15 §8a is new work on every platform.
- **Django runs Python 3.10** (`django/Dockerfile:1`), which reached end of life in October 2026. Lambda offers Python 3.12 and later (facts A.1), and Pyodide uses 3.14. Any shared Python package has to work on 3.10 until the image is upgraded.
- **Sentry is set to send personal data** (`send_default_pii=True`, `settings.py:301-306`).
- **Turnstile is Cloudflare in every option.** Even "pure AWS" depends on Cloudflare for writes.

## 1. Scores (1 = poor, 5 = best)

| | 1. Code reuse | 2. Postgres and security | 3. Ops, solo | 4. Platform risk | 5. Cost | Total |
|---|---|---|---|---|---|---|
| **Pure AWS** | **5**: Python Lambdas import the same pure-Python rules as Django | **4**: VM long-polls SQS with one scoped IAM key; DB allowlist unchanged; IPv6 VPC Lambda is a known Mapa fallback | **4**: the maintainer's own CDK/OIDC/CloudFront patterns; but AWS WAF has to be switched on each election and the Cloudflare proxy role changes | **4**: going over free tiers bills rather than fails; DynamoDB reads are strong; SQS keeps 14 days; path routing is native | **3**: $0.46 / $10.38 / $24.13, but federal goes over $30 at 1.3 MB/session (+$31.46) or 2x requests (+$27.75) | 20 |
| **Pure Cloudflare** (Workers Paid, D1) | **2**: TypeScript Workers copy every rule and template; Python Workers would make it about 3, but Pyodide packaging and Sentry are unproven | **3**: VM short-polls with an API token that needs queue write (acks) plus an R2 token; Hyperdrive ingest would mean raw SQL outside Django | **3**: `wrangler dev` local emulation is excellent; but heavy 2026 churn, no GitHub OIDC for API tokens (UNVERIFIED), and logs kept only 7 days without Logpush | **3**: on Paid the cliffs bill instead of failing; but KV eventual consistency (use D1), Email Service in beta, the 2025-06-12 KV and Queues outage hit exactly the write path, and one vendor holds reads, writes and Turnstile | **3**: $5.00 idle (about $5.50 with GST, UNVERIFIED) is at or over budget; elections cost $5-8 and hardly move with traffic | 14 |
| **H1: Cloudflare in front of AWS** | **5**: same Python sharing as pure AWS | **4**: same as pure AWS; Cloudflare's client-IP header is trustworthy only behind a secret origin header | **4**: Mapa patterns plus the Cloudflare zone already run today; two consoles, two cache layers | **4**: Cloudflare is already in series today and Turnstile is Cloudflare anyway; the 5 s `elections.json` handled by bypassing Cloudflare's cache | **5**: $0.46 / $1.60 / $2.62; Cloudflare absorbs egress, so extra traffic barely shows | **22** |
| **H2: Cloudflare reads, AWS writes** | **4**: Python on Lambda for writes; any read function or router on Cloudflare is a second language | **3**: the VM holds two vendors' credentials (R2 to publish, AWS for SQS) | **2**: two IaC tools, two deploy pipelines, two log systems, CORS across a data hostname; worst after two idle years | **3**: the 5 s TTL on an R2 custom domain on Free is UNVERIFIED (#6); a separate data hostname changes `/api/0.1` compatibility; two sets of limits | **5**: $0.41 / $1.11 / $1.58 (+$5 if data is served through a Worker on the same hostname) | 17 |
| **H3: writes on the VM** | **5**: no new code path | **4**: no network change, but Django's public stall endpoints stay, so doc 06 #1 and #3 and 07 #2-#4 must be fixed in place rather than removed | **5**: nothing new on the write side | **1**: **fails goal 1** (§1, §2). Writes die with the VM or DB, and the DB IP changes on reboot need a manual repoint (`README.md:246-286`) | **5**: about $0 / $0.69 / $1.15 | 20, ineligible |

## 2. Detail by dimension

### 2.1 Code reuse and duplication (Python vs TypeScript)
This dimension is about the language of the functions. Every AWS-side option lets the functions be Python Lambdas importing one pure-Python package. On Cloudflare the realistic choice is TypeScript. Python Workers are GA but run on Pyodide, and `jsonschema` pulls in `rpds-py`, a compiled wheel (Pyodide support UNVERIFIED).

| Logic | Where it lives today | How to stop drift |
|---|---|---|
| **Schema validation** | `StallsSerializer` `serializers.py:906-976` (cross-field rule "location_info vs polling_place depending on `polling_places_loaded`" at 950-976). Hand-written JSON Schema already exists in `app/schemas.py:1-60`. A third copy is in yup, `public-redesign/src/app/forms/stallForm.ts:13-108`. | Make a hand-written JSON Schema in `app/schemas.py` (or a `.json` file next to it) the single source. Django `JSONSchemaField`, the functions and the form all load that file. drf-spectacular **cannot** emit `validate()` cross-field rules, and `StallsViewSet` has `schema = None` (`stall_views.py:55`). So "generated from Django" (§8a) won't carry the rules that matter. In TypeScript the schema still works (ajv reads it as data), so this item doesn't depend on language. |
| **HMAC links** | `make_confirmation_hash` / `generate_signature` `mailgun.py:432-451`, checked with `==` at `permissions.py:59,65` and `mail_management_views.py:31` (07 #7). | One `links.py` (sign/verify, length-prefixed message, `compare_digest`) imported by Django and the Lambdas. A TypeScript port would be about 30 lines of WebCrypto plus shared test vectors. Low drift risk, but still two copies. |
| **Email templates and content** | 13 templates in `app/sausage/mail_templates/`. Selection, subjects, `getFoodDescription` (`polling_places.py:80-104`), tip-off source wording, and permalink and edit-URL building in `mailgun.py:67-400`. | **This is the strongest reason for Python.** Under §6.3 and §6.5, "edit received" is sent by the notifier before ingest and by Django after ingest. So the same `stall_edited_*` template is rendered by both sides. With Python, one renderer takes a plain-dict context (no model instances, unlike today's `model_to_dict(stall.polling_place)`). With TypeScript, two renderers will drift. |
| **The single "open" rule** | Doc 15 says four copies; there are more. `get_active_elections` (`elections.py:47-50`), `is_it_election_day` (`elections.py:53-59`), `Elections.is_active` UTC (`models.py:107-108`), `is_election_active` Perth (`election_benchmark.py:59-71`). Plus the browser-local-time `isElectionLive`, `isItElectionDay` and `isItTimeForElectionDaySpecialTipOffs` (`public-redesign/src/features/elections/electionHelpers.ts:7-27`), used by `getStallTipOffOptions` (`app/services/stalls.ts:22-30`). | One Python function and one test-vector JSON file. The frontend switches to the `elections.json` submissions-open flag (§4.1) and drops its own date checks for gating. |
| **Noms rules** | **Mismatch in §6.2.** `serializers.py:460-477` is `PollingPlaceNomsSerializer`, which runs at approve on booth noms. Stall submission only checks non-empty (`serializers.py:943-948`). | Porting 460-477 into submit tightens today's behaviour. That's fine if intended, but say so. Express the rules in the JSON Schema (`if`/`then`/`not`/`minProperties`) so no language implements them in code. |
| **Tip-off rules** | `stall_views.py:95-106` (polling-day-only types and the forced `run_out`) and `155-161` (not editable). | Shared Python `rules.py` plus vectors. |
| **Ingest** | Must write `simple_history` rows with an explicit IP (`signals.py:82-97`) and suppress the Discord ping (`signals.py:110-127`). | Keep ingest in Django (VM pull). Hyperdrive or Worker SQL ingest would re-implement history writes outside the ORM. Avoid it on every platform. |

**Existing code to extend, not duplicate:** `mailgun_webhook` plus `MailgunEvents` (`mail_management_views.py:42-74`) is already an email event log. Moving to SES strands it, so decide its fate explicitly (Q2 below).

### 2.2 Reaching Postgres and security
- **The VM pull wins on every platform.** Publishing already forces storage credentials onto the VM (§8), so pull adds only queue-consume rights. A VM compromise already exposes Postgres and every email and IP, so pull adds no new personal-data exposure.
- **Ingesting while Django is down has almost no user value.** Admins can't triage and nothing publishes. So the IPv6 VPC Lambda's one advantage (ingest during a VM-only outage, which is possible because the DB is on a separate EC2) doesn't help users.
- **The VPC Lambda would also be a second Django deployment** (Mapa's `DockerImageFunction`, `mapa-app-stack.ts:43-83`). It would have to ship in lockstep with migrations on the VM.
- **Its other open issue is outbound reach.** Sentry, Discord and Mailgun would need to be reachable over IPv6 (facts A.2, E #13).
- **AWS credentials on the VM:**
  - An IAM user scoped to `sqs:ReceiveMessage`, `DeleteMessage` and `ChangeMessageVisibility` on one queue, and `s3:*Object` plus `ListBucket` on the **data bucket only**.
  - Put the site shell in a **separate bucket** the VM can't write. Today a VM compromise can already replace the site, because nginx on the VM serves it, so this is an improvement.
  - IAM Roles Anywhere is the alternative with no long-lived key (Q3).
- **Cloudflare credentials on the VM:** the queue token needs write to ack (facts B.1). R2 tokens are per bucket (prefix scoping UNVERIFIED). The pull consumer may share the 1,200 requests per 5 minutes API limit with deploys (UNVERIFIED).
- **Security in the H1 design:**
  - **Origin bypass:** anyone can call `*.cloudfront.net` directly and skip Cloudflare's rate rule. Have CloudFront inject a secret origin header (the pattern of `mapa-app-stack.ts:249-251`), check it in the Lambda, and add API Gateway stage throttling as a backstop.
  - **Client IP:** trust `CF-Connecting-IP` **only** when the secret header is valid. Otherwise the history IP can be spoofed, which is a new variant of 07 #8.
  - **Notifier content:** the notifier must take booth name, address and state from **published data by booth id**, never from the request body. Otherwise an attacker controls both recipient and content, which makes doc 06 #2 / 07 #4 worse.
  - **Sentry:** functions must not copy Django's `send_default_pii=True`, and must strip `t` and `s` tokens from URLs before reporting.
  - **OIDC trust:** Mapa's trust is `repo:org/repo:*` (`mapa/cdk/lib/trust-stack.ts:142-145`) on a role that can assume the CDK deploy role, which has admin via CloudFormation (`:94-97`). Copying it would let any branch's workflow deploy. Scope it to `ref:refs/heads/staging` and `production`, or GitHub Environments. `dependabot-auto-merge.yaml` merging into `staging` then deploys automatically. That's acceptable, but note it.

### 2.3 Ops and solo maintainability
- **AWS-side options:**
  - Mapa already has the trust (OIDC), us-east-1 certificate, infra and app stacks (`mapa/cdk/bin/cdk-stack.ts`), so the patterns re-learned after two idle years are the maintainer's own.
  - Sentry's Python SDK has a first-class Lambda integration. The SQS console has DLQ redrive.
  - Local dev: lean on doc 15's sink abstraction (local folder) plus `moto` in pytest rather than LocalStack.
  - Costs: CDK escape hatches age (`mapa-app-stack.ts:75-83` FIXME), and the certificate must be issued in us-east-1.
- **Cloudflare:**
  - `wrangler dev` (Miniflare) emulates R2, KV, D1 and Queues in one tool, which is the best local story.
  - But: GitHub OIDC for Cloudflare API tokens is not supported as far as I know (UNVERIFIED), so CI would hold a long-lived token, against §8.
  - A lot changed in 2026 (version retention, KV API removal, observability billing; facts B.1/B.2).
  - Python Workers plus Sentry is unproven.
- **H2** doubles all of the above.
- **During an outage in H1:** Cloudflare analytics for traffic, then CloudWatch Logs Insights for functions, the SQS depth alarm, and Sentry. The runbook needs one page per console.

### 2.4 Platform risk and limits
- **Free-tier cliffs:** Cloudflare Free fails at the 00:00 UTC reset, which is 11:00 AEDT on NSW polling day (27 March 2027; NSW daylight saving ends 4 April). AWS bills instead. Pure Cloudflare is therefore Paid-only in election months.
- **KV vs the edit link:** a submitter reloading the edit form, or opening the link from a different network, can see a copy up to 60 s stale and overwrite a fresh edit with it. Use D1 on Cloudflare. DynamoDB strongly consistent reads avoid it on AWS.
- **SQS DLQ keeps the original enqueue time** (facts A.1). It only bites messages that are received and fail late. During a Django outage nothing is received, so set a low `maxReceiveCount` and DLQ retention of 14 days.
- **Cold starts:** a Python Lambda takes well under a second to start, acceptable for a form submit. The reduced Lambda concurrency on new accounts (UNVERIFIED) is a reason to use the **existing** account (Q5).
- **Routing on one hostname:** CloudFront behaviours handle it natively. Cloudflare below Enterprise needs a Worker (facts B.1).
- **Double cache in H1:** add a Cloudflare cache-bypass rule for `/data/elections.json`, `index.html` and `/api/0.1/map/`. CloudFront then owns the 5 s TTL and `stale-if-error`. That CloudFront supports `stale-if-error` is general knowledge, not in the facts file; verify it. This sidesteps UNVERIFIED #6 and the `s=` cache-key question on Cloudflare Free.

### 2.5 Cost: checking the facts file
- **The arithmetic checks out.** I re-derived A.3, B.3 and C.2 line by line.
- **Where the model is likely wrong:**
  1. **Embeds and pollers are missing.** Anyone may embed (§4.3), and one embed on a news site on federal polling day can multiply sessions. Third parties polling `/api/0.1/map/` aren't modelled either (the log analysis is pending). This is upside risk that lands on pure AWS's egress, requests and WAF per-request line. In H1 it mostly lands on Cloudflare at $0.
  2. **Bytes per session depend on two unmeasured things:** shell size (UNVERIFIED) and the §4.4 layout choice. A fuller points file could double the data.
  3. **With the Cloudflare bypass, CloudFront sees about 2 requests per session in H1,** not ≤1M per month: about 2M federal, still inside the 10M free tier.
  4. **Approval emails are overcounted.** `decline` sends none (`stall_views.py:245-270`).
  5. **Staging shares the account's free tiers** (a second SQS long-poller is +130k requests/month, still free).
  6. **The $0.40 secret** could be SSM Parameter Store (free tier UNVERIFIED).
- **Budget fit:** H1, H2 and H3 fit with a wide margin. Pure AWS (pay-as-you-go) fits only if the traffic assumptions hold. Pure Cloudflare meets or slightly exceeds the $5 idle budget.

## 3. Recommendation
**H1**, for four reasons:
- It is the only option that scores 4 or more on every dimension.
- Python functions let one package hold schema, links, rules and emails, so Django and the functions can't drift.
- It is the maintainer's own Mapa toolchain.
- It keeps today's Cloudflare proxy, rate limiting and Turnstile, and costs under $3 even in a federal month.

**Main risks:**
- The two cache layers are misconfigured.
- CloudFront is reached directly, bypassing Cloudflare.
- SES needs production access and an event log, and its lead time is a risk.
- A long-lived IAM key sits on the VM.
- A Cloudflare outage still takes everything down. That is already true today.

**What would change my mind:**
- A choice of TypeScript for the functions. Pure AWS and Cloudflare then lose their reuse lead, and the decision becomes ops versus risk.
- The maintainer already pays for Workers Paid, Python Workers plus Sentry proven in a spike, and D1 used for the store. Pure Cloudflare would rise to about 17.
- Staging shows Cloudflare-to-CloudFront problems (Host/SNI, header pass-through). Pure AWS then becomes the pick, with the flat-rate Pro plan in election months.
- Evidence that Django or the DB has never been down during an election, combined with part C slipping. H3 then becomes an interim (Q4).

## 4. What H1 forces to change in doc 15
- **§1 and §7.1:** the provider becomes H1.
- **§3:** the CDN becomes Cloudflare → CloudFront. Write functions sit behind CloudFront path behaviours (API Gateway HTTP API, or a function URL checked by the secret header; avoid OAC POST, which needs a client-side SHA-256, facts A.1).
- **§4.1 caching:** add the Cloudflare bypass rule. CloudFront owns the 5 s TTL and `stale-if-error`.
- **§9 `s=` cache-buster:** handle it in the CloudFront cache policy, and bypass on Cloudflare.
- **§6.1 and §5.3:** the store is DynamoDB with strong reads, and TTL implements "expire at election end".
- **§6.2:** fix the noms citation (submit rules vs booth rules).
- **§5.3:** say there are at least six copies of the open rule, plus the frontend copies.
- **§6.5:** SES or Mailgun, and what happens to `MailgunEvents` and `mailgun_webhook`. A Lambda outside the VPC can reach Mailgun over IPv4.
- **§7.2:** VM long-poll SQS. Drop Hyperdrive. The IPv6 VPC Lambda is a documented fallback only.
- **§7.3:** Cloudflare stays as the proxy.
- **§8:**
  - Access: the VM's IAM scope, and separate site and data buckets.
  - Firewall: the Cloudflare Free rule (1 rule, path only, 10 s).
  - Staging: Cloudflare Access, plus CloudFront rejecting requests without the secret header.
  - Billing alarms: AWS Budgets → SNS → email or Discord.
- **§8a:** CDK in `infra/` from Mapa's structure, with OIDC `sub` scoped. Tests have to be added to both workflows from scratch. DLQ settings. Old hashed assets kept by an S3 lifecycle rule.
- **§8a schema:** a hand-written JSON Schema is the source of truth, rather than drf-spectacular output.
- **§10:** close the open items for VM auth and pull vs push.

## 5. What a good build looks like
- **Shared package:** a pure-Python package (for example `django/demsausage/core/` or a top-level uv project) with `schema.py`, `links.py`, `rules.py` (open rule, tip-off, noms) and `emails.py` (render from a plain dict).
  - No Django imports. Add a test that imports it with Django unconfigured.
  - Must work on Python 3.10.
  - `mailgun.py` keeps only transport and model-to-context mapping.
- **Handlers** in `serverless/` stay thin: parse, shared rules, DynamoDB/SQS. No business logic in handlers.
- **One test-vector file** for the open rule, tip-off rules and HMAC, used by Django and function tests.
- **Frontend gating** uses the `elections.json` flag; `electionHelpers.ts:7-27` stops being used to gate submissions.
- **Ingest** is `app/sausage/ingest.py`, plus a management command run as a Compose service like `python_rq_worker`, long-polling 20 s.
- **Comments explaining why** at: the Cloudflare bypass rule, the secret origin header and `CF-Connecting-IP` trust, the DLQ enqueue-time setting, and the notifier reading booth data from storage.

## 6. Sketch
```
Browser → Cloudflare (Turnstile, rate rule; caches /data/v*/, assets; bypasses elections.json, index.html, /api/0.1/map/)
        → CloudFront (+secret header) ┬ /, /assets/*         → S3 site bucket (CI writes only)
                                      ├ /data/*, /api/0.1/<fixed> → S3 data bucket (VM publisher writes; CF Function rewrites)
                                      └ /api/0.1/stalls*, /opt-out → API GW → Python Lambdas → DynamoDB + SQS; notifier → SES
VM (DigitalOcean): Django `ingest_queue` long-polls SQS → Postgres (EC2, allowlist unchanged); publish_election() → data bucket
```

## 7. Open questions for the maintainer

**Batch 1**
1. **What language should the functions be written in?**
   - (a) **Python (recommended):** shares schema, links, rules and email rendering with Django in one package, so they can't drift.
   - (b) TypeScript: closer to the frontend and to Workers, but templates, rules and HMAC exist twice and depend on test vectors to stay in step.
2. **Which email provider for the functions and Django?**
   - (a) **SES in Sydney (recommended):** about $1 a month in elections. Needs production access and an event log (CloudWatch, or SNS into the existing `mailgun_webhook`-style ingest). `MailgunEvents` is retired.
   - (b) Keep Mailgun: per-message logs and open tracking, and the existing webhook keeps working. Cost depends on your current plan (unknown here); Basic at $15 a month would break the idle budget if it's new spend.
3. **How should Django on the VM authenticate to AWS?**
   - (a) **A scoped IAM user key (recommended):** simple. Rights limited to one queue and the data bucket, rotated in the runbook.
   - (b) IAM Roles Anywhere: no long-lived key, but you run your own CA and rotate certificates on the VM.
4. **If the write path isn't ready by late January, what happens?**
   - (a) **Allow an interim (recommended):** switch reads to static files and keep Django's stall endpoints (fixed, not removed) until the functions land. This reverses "no rollback" only for writes.
   - (b) Hold the whole switchover until everything is ready.

**Batch 2**
5. **Which AWS account?**
   - (a) **Mapa's existing account (recommended):** reuses the OIDC provider (one per account) and the DB security group, and avoids new-account concurrency limits. Free tiers are shared with Mapa.
   - (b) A new account: isolation, but new-account limits and possibly the six-month Free-plan account.
6. **Is the $5 idle budget on top of the existing droplets and EC2?**
   - (a) **Yes, incremental (recommended reading).**
   - (b) No, it's a total cap, which would change everything.

**Facts to confirm (not decisions):**
- Is demsausage's DB the same EC2 as `sg-08651a2d801c9164f`?
- Does the DB EC2 have a stable IPv6 address?
- Do you already pay for Workers Paid on any project?

## Provisional
Section 4 and the H1 rows assume Q1 = Python and Q2 = SES. If either answer goes the other way, re-score dimensions 1 and 3.

