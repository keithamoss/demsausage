# 16. Retiring the Django VM after NSW 2027: a sketch

> **Partly superseded by doc 15** (December 2026): writes no longer go through CloudFront (they use `backend.`), row 4 and open questions 1-2 are settled in doc 15 §5.1 and §6.5, and row 9's midnight `elections.json` rewrite was dropped (round 129). Don't adopt row 1's advice to trust `CF-Connecting-IP` only with the secret origin header: `backend.` requests never carry it.

Status: an advisory sketch from the delivery-architect agent, 2026-12-03. **Nothing here is decided.** It builds on doc 15 (§13, "Fully serverless admin, using Mapa's pattern") and translates Mapa's CDK (`keithamoss/mapa/cdk/lib/`) into concepts, since this project uses Terraform (round 76). Items marked **(verify)** couldn't be confirmed from the repo.

## 1. Does this change what we build now?

Most of the NSW plan is unaffected. A few seams are cheaper to get right now, and one is a likely NSW bug.

| # | NSW-era decision | Recommendation | Why |
|---|---|---|---|
| 1 | **Client IP extraction** (`django/demsausage/app/signals.py:86-97`) | **Change now (part A)** | **Confirmed by reading the code.** `remote_addr, rest = forwarded_for.split(", ")` only handles exactly two entries, and `META["HTTP_X_FORWARDED_FOR"]` raises if the header is missing. In the NSW baseline, stall writes go Cloudflare → CloudFront → nginx → Django. CloudFront isn't in nginx's `set_real_ip_from` list (`nginx-prod/nginx/cloudflare_real_ip.conf`), and `$proxy_add_x_forwarded_for` appends a hop, so three entries are likely. Every stall create or edit (`HistoricalRecords`) would then return a 500. **Fix:** one `get_client_ip(request)` helper in the shared package, trusting `CF-Connecting-IP` only when the request carries the secret origin header. Tests for 1-, 2- and 3-hop headers and a missing header. (This is finding #8 in doc 07 §14.3, made near-certain by the new path.) |
| 2 | **Publish trigger seam:** `queue_election_publish()` (doc 15 §5.2) | **Change now (small)** | Increment `Elections.data_version` inside the caller's transaction, then `on_commit` enqueue. `publish_election()` does nothing when `published_version >= data_version`. Publishing becomes idempotent under at-least-once delivery, and after NSW the trigger can be RQ, SQS or a sweep with only the enqueue line changing. |
| 3 | **Doc 13's long-lived LISTEN/NOTIFY publisher** | **Reconsider (post-NSW)** | It needs a long-running process, the thing being removed. With #2, post-NSW goes RQ → SQS plus an EventBridge sweep. |
| 4 | **Shared package location** | **Decide now** | Doc 15 §6.5 says `django/demsausage/core/`, while round 78 says `shared/demsausage_core/`. With three or more images (functions, Django-in-Lambda, image renderer), a top-level `shared/` package with its own `pyproject.toml` keeps build contexts small. |
| 5 | **S3 sink credentials** in `publish_election()` | **Change now (convention)** | Take only bucket and prefix from settings, and use boto3's default credential chain. Then the same code runs with the VM's IAM user now and a Lambda role later. |
| 6 | **Terraform layout** (`infra/`) | **Change now (cheap at creation)** | A reusable "SPA on S3 + CloudFront behind Cloudflare" module (public now, admin later). The Django origin is a variable (VM hostname now, Lambda later). The VM's IAM user goes in its own module. |
| 7 | **VPC / IPv6 in the new account** | **Defer** | Nothing in NSW needs it. The DB security group appears to live in another account (Mapa edits it from its stack; **verify**), so allowlisting needs a second provider or a manual step later. |
| 8 | **Ingest core shape** (part C) | **Keep, one shape rule** | `process_batch(messages) -> failed_message_ids`. The VM long-poll command is a thin wrapper now, and an SQS-triggered Lambda (`batchItemFailures`) later. |
| 9 | **Runbook and scheduled tasks** (republish, DLQ replay, backfill, the midnight `elections.json` rewrite, the daily `cron.py`) | **Change now (convention)** | Non-interactive management commands with JSON output, not RQ-scheduler jobs or shell scripts. After the VM they become invocations of a management Lambda (Mapa's pattern), triggered by EventBridge or CI. |
| 10 | **Email and Discord seams** (`mailgun.send()`, `send_discord_webhook_message()`) | **Keep; add guards there** | The staging allowlist and HTTP timeouts go inside these two functions, not at call sites. |
| 11 | **Map image: Selenium for NSW** | **Keep** | Post-NSW, doc 14's Pillow renderer should read the **published points file**, not Postgres, so it runs outside the VPC. |
| 12 | **Loader** | **Defer; measure now** | It's coupled to RQ (`loader.py:522-524`, `:332-335`), and uploads go through RQ (`election_views.py:139-145`). Don't add coupling. Measure a federal-size load's wall time: that decides Lambda (15-minute cap, the same as today's RQ timeout) versus Fargate. |
| 13 | **Queue choice** | **Keep** | RQ through NSW, SQS for functions, SQS replaces RQ after. |
| 14 | **Function image base** | **Decide at part C start** | Django needs GDAL/GEOS. `python:3.12-slim-bookworm` plus the Lambda runtime client or Lambda Web Adapter serves both functions and Django. |
| 15 | **Postgres TLS** | **Check now (verify)** | `DATABASES` sets no `sslmode` (`settings.py:198-215`), and DB traffic already crosses the public internet. If production doesn't enforce TLS, that's a gap today. |

## 2. Moving parts that need a server today

| Part | Today | Serverless home | Constraint | Effort |
|---|---|---|---|---|
| Admin API (DRF) | gunicorn under supervisord | Django in a Lambda container (Lambda Web Adapter), dual-stack no-NAT VPC, behind CloudFront with **OAC on the function URL** (not Mapa's `authType: NONE`) | IPv6 to Postgres; egress (section 3); 6 MB payload; origin timeouts | M |
| Admin SPA | nginx on the VM | S3 + CloudFront, the same module as public; `/api/*` on the same host, so cookies and CSRF are unchanged | none | S |
| Login (Google, Azure AD) | social-django, DB sessions | Unchanged inside the Django Lambda | token-endpoint egress (**verify** IPv6) | S |
| Publish | RQ worker | VPC Lambda from SQS plus a 1-minute EventBridge sweep; S3 via a free gateway endpoint | ~6 s federal | S-M |
| Loader | RQ job, CSV pickled into Redis, admin polls every 3 s | S3 presigned upload; a Lambda if a federal run is well under 15 min, otherwise Fargate; progress in a DB row (doc 13 Import model) | one transaction per run (`loader.py:2091`) | M-L |
| Map image | Selenium + Firefox in the Django image | Doc 14's Pillow render in a non-VPC Lambda reading published files | browser size and flakiness | M |
| Ingest (part C) | VM long-polls SQS | VPC Lambda on an SQS event source mapping | none | S |
| Daily cron, midnight rewrite | crond in the container | EventBridge Scheduler → management Lambda | Mailgun egress | S |
| Mailgun webhook | Django view | Same view in the Django Lambda | none | S |
| Migrations, runbook | `migrate` at container start; `docker exec` | Management Lambda with an allowlist of commands and no URL, invoked from GitHub Actions (OIDC) | deploy order | S |
| CSV exports | direct GET | Stream, or write to a private bucket and redirect to a presigned URL | 6 MB response (**verify** federal size) | S |
| Django static | nginx | WhiteNoise | none | S |
| Logging | files in `/app/logs` | stdout → CloudWatch | read-only filesystem | S |
| Redis, RQ, rq-dashboard, memcached | containers | removed | none | S |

Cap the Django Lambda's reserved concurrency (about 10), so it can't exhaust connections on the Postgres host Mapa shares.

## 3. The central constraint: egress from a no-NAT VPC

A Lambda in Mapa's VPC shape can reach Postgres over IPv6, S3 and DynamoDB through free gateway endpoints, and any host with an AAAA record. Nothing else. Check each outbound host for IPv6 (**verify**): Mailgun, Sentry, Google OAuth and Geocoding, Microsoft login, Discord, Mapbox, SSM and SQS endpoints. If some are IPv4-only:
- **(a) Outbox split (recommended):** VPC code touches only Postgres and S3/DynamoDB, and writes "send this" records that a non-VPC function acts on.
- **(b) A NAT instance:** about US$7-8 a month, but a small server again.
- **(c) Interface endpoints:** about US$7-10 a month each. Over budget.

### 3.1 IPv6 check (2026-12-03)

AAAA lookups through Google's DNS-over-HTTPS resolver, from a cloud session. They show whether each host has an IPv6 address, not whether every path works.

| Service | Host | IPv6? |
|---|---|---|
| Mailgun API | `api.mailgun.net` | **No** |
| Discord (webhooks) | `discord.com` | **No** |
| Mapbox API | `api.mapbox.com` | **No** |
| SQS, classic endpoint | `sqs.ap-southeast-2.amazonaws.com` | **No** (use the dual-stack name below) |
| Sentry ingest | `o<n>.ingest.us.sentry.io`, `o<n>.ingest.sentry.io` | Yes |
| Google OAuth, accounts, Geocoding | `oauth2.googleapis.com`, `accounts.google.com`, `maps.googleapis.com` | Yes |
| Microsoft login | `login.microsoftonline.com` | Yes |
| Cloudflare API | `api.cloudflare.com` | Yes |
| AWS dual-stack endpoints | `sqs`, `ssm`, `email` (SES), `sts`, `logs`, `lambda` `.ap-southeast-2.api.aws`; `s3.dualstack.ap-southeast-2.amazonaws.com` | Yes (the AWS SDK needs `use_dualstack_endpoint`) |

**What it means:** from a no-NAT VPC, Django could log in users (Google, Microsoft), report to Sentry and reach AWS. It **couldn't** send Mailgun email, post Discord alerts or call Mapbox.
- Email is solved by the planned post-NSW move to SES (dual-stack).
- Mapbox is only needed by the map image renderer, which runs outside the VPC anyway (row 11).
- That leaves Discord. Either an outbox to a non-VPC notifier, or alarms through CloudWatch → SNS → a non-VPC function. No NAT is needed.

## 4. Postgres

Stay on the existing EC2 instance, shared with Mapa. RDS (about US$20 a month) and Aurora Serverless v2 (a ~15 s resume and ACU-hours in election weeks) don't fit the budget (figures unverified). To do: an AAAA record for the DB hostname, enforced TLS, a connection cap, and the cross-account allowlist step in the runbook.

## 5. Auth, sessions, admin hosting

Sessions stay DB-backed, and OAuth callbacks stay on the admin hosts (round 64). Expect Mapa's `X-Forwarded-Host` / `ALLOWED_HOSTS` handling behind a function URL. The VM's long-lived IAM key disappears, replaced by Lambda roles. OIDC stays scoped per branch (round 59), not Mapa's `repo:*`.

## 6. Rough phase order after NSW

0. **Cheap checks** (ideally before NSW): loader duration, IPv6 for each egress host, Postgres TLS.
1. **Part C** (write path), if it didn't land.
2. **Pillow map image** from published files: removes Selenium and Firefox.
3. **Publish trigger to SQS plus a sweep, ingest as a Lambda, cron to EventBridge:** removes RQ, Redis and cron. Skips doc 13's long-lived publisher.
4. **Loader:** the Import model, S3 upload, and a Lambda or Fargate runner.
5. **Django admin in Lambda**, the admin SPA on S3/CloudFront, and the management Lambda. Flip the admin host.
6. **Decommission the VM** and run the round 77 Terraform imports.

## 7. Open questions

1. Doc 13's LISTEN/NOTIFY publisher: skip it for RQ → SQS plus a sweep (recommended), or run it as an always-on Fargate task (~US$10 a month)?
2. Shared package: `shared/demsausage_core/` (recommended) or `django/demsausage/core/`?
3. IPv4-only egress hosts, if any: an outbox (recommended) or a NAT instance?
4. Doc 15 §13's "database hosted elsewhere": **deferred** (round 85). Options include staying on the shared EC2, a managed database, or the maintainer's Raspberry Pi outside election periods.
