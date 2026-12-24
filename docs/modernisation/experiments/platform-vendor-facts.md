# Vendor facts: AWS vs Cloudflare vs hybrids for the serverless public site

Fact-finding input for the platform review of doc 15. **No recommendation here.** Every fact has a source URL. All sources were checked on **2026-12-02/03** unless marked otherwise. "UNVERIFIED" means I could not confirm it from a primary source in this session.

How the facts were gathered:
- **AWS prices** come from the AWS Price List API (machine-readable, region `ap-southeast-2` Sydney; CloudFront global file). Publication dates in the files: Lambda 2026-11-25, SQS 2026-11-25, DynamoDB 2026-11-25, S3 2026-11-29, API Gateway 2026-11-23, WAF 2026-11-23, CloudWatch 2026-11-25, Secrets Manager 2026-11-25, CloudFront 2026-10-19. URL pattern: `https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/<Service>/current/ap-southeast-2/index.json`. AWS docs and pricing pages are cited per fact.
- **Cloudflare facts** come from developers.cloudflare.com (Markdown endpoints) and the Cloudflare changelog RSS (`https://developers.cloudflare.com/changelog/rss/index.xml`).
- **Not reachable from this session:** `blog.cloudflare.com` (refused by the network allowlist) and cloudflarestatus.com. So the Cloudflare outage write-ups and the Python Workers GA post are cited from search results only and marked as such.
- **Tax:** all prices are in USD, ex-tax. Whether 10% Australian GST is added to the maintainer's bills is UNVERIFIED. If it is, a US$5.00 line becomes US$5.50.

---

## 0. Shared assumptions for the cost tables (the request model)

None of these figures come from analytics. Doc 15 says traffic data is pending, so treat every number below as a parameter.

| Parameter | Quiet month | State election month | Federal election month | Basis |
|---|---|---|---|---|
| Sessions | 5,000 | 300,000 | 1,000,000 (most on polling day) | Brief |
| CDN requests per session | 15 | 15 | 15 | Assumption: 1 HTML + ~9 hashed JS/CSS/font/icon files (cold cache) + `elections.json` + points file + 3 card/tile files. Mapbox tiles go to Mapbox and are not counted. |
| of which "data" requests (`/data/*`, `/api/0.1/*` fixed reads) | 5 | 5 | 5 | elections.json + points + 3 cards |
| Total CDN requests | 75,000 | 4,500,000 | 15,000,000 | sessions x 15 |
| Bytes per session (compressed) | 0.9 MB | 0.9 MB | 1.0 MB | Assumption: ~650 KB shell (React 18 + MUI 6 + OpenLayers 8, `public-redesign/package.json`), points file 80 KB (NSW) to 205 KB (federal, brotli-5 at 6 dp, doc 15 §4.1), cards ~15 KB. **The shell size is UNVERIFIED; measure it.** |
| CDN egress | 4.5 GB | 270 GB | 1,000 GB | sessions x bytes |
| Submissions | 20 | 3,000 | 5,000 | Brief: "a few thousand per election". Peak 200/min. |
| Edits | 5 | 900 | 1,500 | Assumption: 30% of submissions |
| Token reads | 10 | 1,350 | 2,250 | Assumption: 1.5 per edit |
| Opt-outs | 5 | 150 | 250 | Assumption: 5% |
| Queue messages (submit+edit+opt-out) | 30 | 4,050 | 6,750 | Sum |
| Confirmation emails (notifier) | 25 | 3,900 | 6,500 | Submissions + edits |
| Approval/decline emails (Django, same provider) | 20 | 3,000 | 5,000 | One per submission |
| Publishes (object writes) | ~1,000 PUTs | ~40,000 PUTs | ~100,000 PUTs | Assumption: 2,000 / 5,000 publishes x ~20 changed objects (content-hashed, doc 15 §4.1). The one-off backfill adds about 100k writes once. |
| Origin GETs (CDN misses) | ≤10,000 | ≤500,000 | ≤1,000,000 | Upper bound: `elections.json` at a 5 s TTL is at most ~17,280 misses/day per upper-tier cache, plus one miss per new versioned object per cache. |
| CDN log volume (~0.7 KB/line) | 0.05 GB | 3.2 GB | 10.5 GB | requests x 0.7 KB |

---

## A. Pure AWS (Sydney, ap-southeast-2)

### A.1 Facts

| Item | Fact | Source |
|---|---|---|
| CloudFront pay-as-you-go: always-free tier | Each month, permanently: 1 TB data out, 10,000,000 HTTP/HTTPS requests, 2,000,000 CloudFront Functions invocations, 2,000,000 KeyValueStore reads. "No limitations, all features available". | https://aws.amazon.com/cloudfront/pricing/pay-as-you-go/ |
| CloudFront, Australia | HTTPS **$0.0125 per 10,000** requests (HTTP $0.0090). Data out to internet **$0.114/GB** for the first 10 TB. | Price List API, AmazonCloudFront (`AU-Requests-Tier2-HTTPS`, `AU-DataTransfer-Out-Bytes`) |
| CloudFront Functions / Lambda@Edge | Functions $0.10 per 1M. Lambda@Edge $0.60 per 1M + $0.00005001/GB-s, with **no free tier**. | https://aws.amazon.com/cloudfront/pricing/pay-as-you-go/ |
| Invalidations | First 1,000 paths/month free, then $0.005 per path. Doc 15 uses no purges. | same |
| Origin fetch from S3 | Free ("origin fetches ... free of charge") | same |
| CloudFront standard logs | No charge to enable. Delivery cost depends on destination: CloudWatch Logs $0.50/GB (Sydney vended CloudFront logs $0.50/GB for the first 10 TB). | same; Price List AmazonCloudWatch `APS2-VendedLog-Bytes-CFLogs` |
| **CloudFront flat-rate plans** (per distribution, one apex domain each) | Free $0: 1M requests, 100 GB. Pro $15: 10M, 50 TB. Business $200: 125M, 50 TB. Premium $1,000: 500M, 50 TB. "No overage charges". | https://aws.amazon.com/cloudfront/pricing/ ; https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/flat-rate-pricing-plan.html |
| Flat-rate: going over the allowance | "Usage allowances are not hard limits". "Your first traffic spike up to 3x your monthly allowance won't affect your service that month" (a **one-time** accommodation). Sustained excess is judged over 2-3+ months, after which delivery "might be adjusted (fewer or more distant edge locations)". Emails at 50/80/100%. WAF-blocked and DDoS requests don't count. | flat-rate-pricing-plan.html §"What happens when usage exceeds the allowance" |
| Flat-rate: what's included | The distribution, the WAF web ACL plus rules plus request fees, CloudWatch Logs **ingestion** of CloudFront and WAF logs (Pro and up), Route 53 zone (if attached), and S3 Standard storage credit (Free 5 GB, Pro 50 GB). Log **storage** is not listed as covered. | flat-rate-pricing-plan.html §"Costs covered by your plan" |
| Flat-rate features by tier (Free / Pro / Business) | Cache behaviours 5 / 10 / 50. WAF rules 5 / 25 / 50. IP rate limiting (5-min window) on all tiers. **Custom caching rules and custom origin request rules only from Business**; Free and Pro get managed (default) policies only. Access logs and WAF logs Pro and up (not Free). Request body inspection 16 KB / 16 KB / 64 KB. Edge KeyValueStore Pro and up. Uptime SLA Business and up. | flat-rate-pricing-plan.html feature table |
| Flat-rate restrictions | A **WAF web ACL must stay attached** while on a plan. Not compatible with: continuous deployment/staging distributions, real-time logs, WAF rule groups, legacy ForwardedValues/OAI. Historical usage can block a downgrade to a lower tier. | flat-rate-pricing-plan.html §"Unsupported features", §"Eligibility based on historical usage" |
| S3 Standard, Sydney | $0.025/GB-month (first 50 TB). PUT/COPY/POST/LIST **$0.0055 per 1,000**. GET **$0.00044 per 1,000**. S3 to CloudFront transfer $0. | Price List AmazonS3 (`APS2-TimedStorage-ByteHrs`, `APS2-Requests-Tier1/2`, `APS2-CloudFront-Out-Bytes`) |
| Lambda, Sydney | $0.20 per 1M requests. x86 $0.0000166667/GB-s; Arm $0.0000133334/GB-s. | Price List AWSLambda |
| Lambda free tier | 1M requests + 400,000 GB-s per month | https://aws.amazon.com/lambda/pricing/ (the page doesn't say "always free"; https://aws.amazon.com/free/ says "30+ services always free" on both Free and Paid plans) |
| Lambda INIT billing | Since 2025-08-01, INIT (cold start) time is billed for ZIP functions on managed runtimes | AWS Compute Blog https://aws.amazon.com/blogs/compute/aws-lambda-standardizes-billing-for-init-phase (from search result; not fetched) |
| Lambda Python runtimes | python3.12, 3.13, 3.14 and 3.15 (added Nov 2026) on AL2023. 3.13-3.15 deprecate 2029-06-30. python3.11 (AL2) deprecates 2027-06-30. | https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html |
| Lambda limits | Sync payload 6 MB request and 6 MB response. Request line plus headers 1 MB. Timeout max 30 min. Default account concurrency 1,000, but **"New AWS accounts have reduced concurrency and memory quotas"** (raised automatically with usage). | https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html |
| Lambda function URLs | No separate charge (only Lambda request/duration). Behind CloudFront with OAC: **"If you use PUT or POST ... your users must compute the SHA256 of the body and include ... `x-amz-content-sha256`"**, because Lambda doesn't support unsigned payloads. | https://aws.amazon.com/lambda/pricing/ ; https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-lambda.html |
| API Gateway HTTP API, Sydney | **$1.29 per million** (first 300M). REST API $3.50/M. Limits: 10 MB payload, 30 s integration timeout. | Price List AmazonApiGateway; https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-quotas.html |
| DynamoDB on-demand, Sydney | **$0.71 per million WRU**, $0.1425 per million RRU. 1 WRU = 1 KB write. 1 RRU = 4 KB strongly consistent read (half for eventually consistent). | Price List AmazonDynamoDB; https://aws.amazon.com/dynamodb/pricing/on-demand/ |
| DynamoDB free tier | 25 GB-month storage. **25 provisioned WCU + 25 RCU** (18,600 unit-hours/month); on-demand requests not covered. 2.5M Streams reads. | Price List AmazonDynamoDB (`APS2-WriteCapacityUnit-Hrs` free tier rows); on-demand pricing page |
| SQS standard, Sydney | $0.40 per million requests. **First 1M requests/month free.** Max retention **14 days** (1,209,600 s). Max message 1 MiB. Long-poll wait max 20 s. Visibility timeout max 12 h. | Price List AWSQueueService; https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/quotas-messages.html ; …/sqs-short-and-long-polling.html |
| **SQS dead-letter retention trap** | For standard queues "the expiration of a message is always based on its original enqueue timestamp. When a message is moved to a dead-letter queue, the enqueue timestamp is unchanged." So a message that dead-letters on day 13 of 14 has about 1 day left in the DLQ. (FIFO resets it.) | https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html |
| Lambda SQS event source mapping | Lambda polls the queue for you; provisioned mode has 2-200 pollers. The idle polling request count (billed as SQS requests) is not stated: UNVERIFIED. | https://docs.aws.amazon.com/lambda/latest/dg/with-sqs.html |
| SES, Sydney | **$0.10 per 1,000** recipients, $0.12/GB attachments. Optional plans (Essentials/Pro/Enterprise) cost $0.16-0.23 per 1,000. Free tier is now the AWS Free-plan credits (up to $200, 6 months), not a standing SES allowance. | Price List AmazonSES (`APS2-Recipients`); https://aws.amazon.com/ses/pricing/ |
| SES event logging | Events (send, delivery, open, click, bounce, complaint, reject, rendering failure, delay) publish to CloudWatch, Firehose, Pinpoint, SNS or **EventBridge**. The CloudWatch destination gives **metrics**, not a per-message log; a per-message log needs EventBridge or SNS or Firehose into CloudWatch Logs. | https://docs.aws.amazon.com/ses/latest/dg/monitor-using-event-publishing.html |
| AWS WAF (pay-as-you-go) | **$5.00 per web ACL per month** (prorated hourly), **$1.00 per rule per month**, **$0.60 per million requests** inspected. Bot Control $10/month per group. | Price List awswaf (`APS2-WebACLV2`, `APS2-Rule`, `APS2-RequestV2-Tier1`) |
| CloudWatch, Sydney | Custom log ingestion $0.67/GB. Vended logs (Lambda and others) $0.67/GB for the first 10 TB. Storage $0.033/GB-month. Logs Insights $0.0067/GB scanned. Alarms $0.10 each. **Free: 5 GB ingestion, 5 GB storage, 5 GB scanned, 10 alarms per month.** | Price List AmazonCloudWatch |
| Secrets Manager, Sydney | $0.40 per secret per month, $0.05 per 10k API calls | Price List AWSSecretsManager |
| VPC Lambda over IPv6 | "Your function can connect to resources in dual-stack VPC subnets over IPv6." It's off by default (`Ipv6AllowedForDualStack=true`). All attached subnets must be dual-stack. **No outbound IPv6 for IPv6-only subnets, or for functions not attached to a VPC.** | https://docs.aws.amazon.com/lambda/latest/dg/configuration-vpc.html#configuration-vpc-ipv6 |
| Egress-only internet gateway | "There is no charge for an egress-only internet gateway" (normal data transfer applies). Without NAT there is no IPv4 internet (NAT64/DNS64 needs a NAT gateway). | https://docs.aws.amazon.com/vpc/latest/userguide/egress-only-internet-gateway.html |
| IPv6 reach of the AWS APIs an in-VPC Lambda might call | Public endpoints with IPv6: SQS **yes**, SES **yes**, Secrets Manager **yes**, CloudWatch Logs **yes**, S3 **yes**. **DynamoDB is not listed** in AWS's IPv6 table (use the free gateway endpoint). | https://docs.aws.amazon.com/vpc/latest/userguide/aws-ipv6-support.html |
| AWS Free Tier change | New accounts pick a **Free plan** (up to $200 credits; the account closes after 6 months or when credits run out) or a **Paid plan**. "Always free" offers apply on both. | https://aws.amazon.com/free/ |

### A.2 Limits and risks that matter here

- **Free-tier cliffs bill; they don't fail.** Going past CloudFront's 10M requests or 1 TB, Lambda's 1M, SQS's 1M or CloudWatch's 5 GB just starts billing. There's no hard spending cap (Budgets alert only; UNVERIFIED that Budgets actions can stop CloudFront).
- **Federal egress is right at the 1 TB free line.** At 1.0 MB/session × 1M sessions it's 1,000 GB. At 1.3 MB/session it's +$31.46 (sensitivity row below). Shell size and returning-visitor caching decide this.
- **WAF on pay-as-you-go costs as much as everything else put together** in election months ($5 + $1 + $0.60/M). Every request to the distribution is inspected, not only writes. Turning it off between elections is a manual step.
- **Flat-rate Free is too small for a state election month:** 4.5M requests is 4.5x the 1M allowance, over the one-time 3x accommodation. Flat-rate Pro (10M) covers state, and federal at 15M is 1.5x (inside the 3x one-time spike). Flat-rate Free and Pro allow **only managed cache and origin-request policies**. Check that the 5 s `elections.json` TTL (from origin headers), dropping `s=` from the cache key, and forwarding write bodies work with managed policies only. Pro allows **10 cache behaviours**.
- **Function URL behind CloudFront OAC needs a client-side SHA-256 header on POST.** API Gateway HTTP API ($1.29/M) avoids that.
- **The ingest Lambda in a dual-stack VPC without NAT** can reach only IPv6 or VPC-endpoint destinations. SQS (if it calls SQS), SES, Secrets Manager and CloudWatch Logs have IPv6 endpoints. DynamoDB and S3 via free gateway endpoints. **Sentry and Discord must be reachable over IPv6** (UNVERIFIED for Sentry's ingest host). With an SQS event source mapping, Lambda polls SQS itself, so the function needs no SQS route.
- **The SQS DLQ keeps the original enqueue time.** The "14 days of outage survival" (doc 15 §8a) holds for the main queue, but anything that dead-letters late has little DLQ time left.
- Cold starts: Python on Lambda, INIT now billed (tiny at this volume). New accounts get reduced concurrency (value UNVERIFIED). 200 submissions/min is about 3.3/s, roughly 2 concurrent at 0.5 s each.
- **The 200/min peak fits the DynamoDB free provisioned capacity:** 3.3 writes/s × 2 WRU ≈ 7 WCU < 25. That's an alternative to on-demand.
- **Notable outage:** 2025-10-19/20, us-east-1. A DynamoDB DNS automation race left the regional endpoint empty, hitting DynamoDB, Lambda, EC2, STS and IAM console sign-in, and some effects spread **outside us-east-1** (IAM sign-in in other regions, Redshift). https://aws.amazon.com/message/101925/ . A Sydney-region 2026 event: none found from a primary source (UNVERIFIED either way). CloudFront and WAF-for-CloudFront are configured through us-east-1 (general knowledge; UNVERIFIED in this session).
- **Deprecations:** python3.11 on Lambda deprecates 2027-06-30 (after NSW). Nothing else found that affects this stack.

### A.3 Costs: pure AWS, pay-as-you-go CloudFront, Sydney

| Line item | Quiet (5k sessions) | State (300k) | Federal (1M) |
|---|---|---|---|
| CloudFront requests | 75k ≤ 10M free → **$0** | 4.5M ≤ 10M free → **$0** | (15M − 10M) / 10k × $0.0125 = 500 × 0.0125 = **$6.25** |
| CloudFront egress | 4.5 GB ≤ 1 TB → **$0** | 270 GB → **$0** | 1,000 GB ≤ 1 TB → **$0** (see sensitivity) |
| CloudFront Functions (≈2 per session) | 10k → $0 | 600k → $0 | 2M ≤ 2M free → $0 |
| S3 GET (misses) | 10k × $0.00044/1k = $0.004 | 500k × 0.00044/1k = $0.22 | 1M × 0.00044/1k = $0.44 |
| S3 PUT (publishes) | 1k × $0.0055/1k = $0.006 | 40k × 0.0055/1k = $0.22 | 100k × 0.0055/1k = $0.55 |
| S3 storage (assume 2 GB incl. backfill) | 2 × $0.025 = $0.05 | $0.05 | $0.05 |
| Lambda (≤15k invocations, ~0.5 s at 256 MB ≈ 1,900 GB-s) | ≤ free → $0 | $0 | $0 |
| API Gateway HTTP API (submit+edit+token+opt-out) | 40 × $1.29/M ≈ $0 | 5,400 × 1.29/M = $0.007 | 9,000 × 1.29/M = $0.012 |
| DynamoDB on-demand writes (submit 2 WRU + post-ingest strip 2 WRU; edit 2 WRU) | ≈ $0 | (3,000×4 + 900×2) = 13,800 × $0.71/M = $0.010 | (5,000×4 + 1,500×2) = 23,000 × 0.71/M = $0.016 |
| DynamoDB reads, storage | ≈ $0 (≤25 GB free) | ≈ $0 | ≈ $0 |
| SQS (3 req/message + VM long-poll 3/min × 43,200 min = 129,600) | 129.7k ≤ 1M → $0 | 141.8k → $0 | 149.9k → $0 |
| SES confirmations | 25 × $0.10/1k = $0.003 | 3,900 × 0.10/1k = $0.39 | 6,500 × 0.10/1k = $0.65 |
| SES approval emails from Django | $0.002 | 3,000 → $0.30 | 5,000 → $0.50 |
| SES events → EventBridge → CloudWatch Logs (~6 KB/email) | ≪ 5 GB free → $0 | ~47 MB → $0 | ~70 MB → $0 |
| **AWS WAF** (election months only: 1 web ACL + 1 rate rule + requests) | off → **$0** (left on: $5 + $1 + 0.075 × 0.60 = **$6.05**) | $5 + $1 + 4.5 × $0.60 = **$8.70** | $5 + $1 + 15 × $0.60 = **$15.00** |
| CloudFront logs → S3 (legacy standard logging, storage only, cumulative) | ≈ $0 | 3.2 GB × $0.025 = $0.08 | 10.5 GB × 0.025 = $0.26 |
| (alt.) CloudFront logs → CloudWatch Logs | 0.05 GB × $0.50 = $0.03 | 3.2 × 0.50 = $1.60 | 10.5 × 0.50 = $5.25, plus $0.033/GB-month forever |
| CloudWatch alarms (~6) | ≤10 free → $0 | $0 | $0 |
| HMAC secret in Secrets Manager (or Parameter Store, UNVERIFIED free) | $0.40 | $0.40 | $0.40 |
| **Total (S3 logs, WAF only in election months)** | **≈ $0.46** | **≈ $10.38** | **≈ $24.13** |
| Total without WAF | $0.46 | $1.68 | $9.13 |
| Sensitivity: federal at 1.3 MB/session | | | +(1,300 − 1,024) × $0.114 = **+$31.46** |
| Sensitivity: 2x requests (bots, API users) | $0 | +$0 CloudFront, +$2.70 WAF | +$18.75 CloudFront (20M over) + $9.00 WAF |

### A.4 Costs: AWS with a CloudFront flat-rate plan

| Line item | Quiet | State | Federal |
|---|---|---|---|
| Plan | Free $0 (75k / 1M requests, 4.5 / 100 GB) | Pro **$15** (4.5M / 10M) | Pro **$15** (15M = 1.5x of 10M; inside the one-time 3x accommodation) |
| WAF, CloudFront, CloudWatch log ingestion | included (Free: no access logs) | included | included |
| S3 (GET + PUT; storage offset by the S3 credit) | $0.01 | $0.44 | $0.99 |
| Lambda, API Gateway, DynamoDB, SQS | ≈ $0 | $0.017 | $0.028 |
| SES (confirmations + approvals) | $0.005 | $0.69 | $1.15 |
| CloudWatch Logs **storage** of CloudFront/WAF logs (not covered) | $0 | 3.2 × $0.033 = $0.10/month, cumulative | 10.5 × 0.033 = $0.35/month, cumulative |
| Secret | $0.40 | $0.40 | $0.40 |
| **Total** | **≈ $0.42** | **≈ $16.65** | **≈ $17.92** |

Switching Free ↔ Pro each election: a downgrade can be blocked by historical usage, and the timing of a downgrade below Premium is UNVERIFIED (the Premium usage-level decrease takes effect at the next billing cycle). Staging needs its own distribution, and each plan covers one distribution.

---

## B. Pure Cloudflare

### B.1 Facts

| Item | Fact | Source |
|---|---|---|
| Zone plans | Free $0. **Pro $20/month billed annually or $25 monthly.** Business $200 annually or $250 monthly. | https://www.cloudflare.com/plans/ |
| Workers Free | 100,000 requests/day (reset **00:00 UTC**, i.e. 11:00 AEDT). **10 ms CPU per invocation.** 128 MB. 50 subrequests. Over the daily limit: **Error 1027**, unless the route is set to **fail open** (bypass the Worker). | https://developers.cloudflare.com/workers/platform/limits/ |
| Workers Paid | **$5/month minimum.** 10M requests + 30M CPU-ms included, then $0.30/M requests and $0.02/M CPU-ms. CPU up to 5 min (default 30 s). Subrequests not billed. **Spending limit** available: blocks new invocations at a threshold and "can interrupt every Worker on your account". | https://developers.cloudflare.com/workers/platform/pricing/ |
| Static assets | **Requests to static assets are free and unlimited** (Free and Paid). No storage charge. 20,000 files per version on Free, 100,000 on Paid; 25 MiB per file. Requests matching `run_worker_first` invoke (and bill) the Worker; on Free, over the limit they get 429 rather than falling back to assets. | https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/ ; limits page |
| Static assets: version skew | "An older page may also request a file missing from the version handling that request". Assets belong to a version's manifest. Since 2026-11-19, **Worker versions are deleted after 30 days except the 100 most recent and the deployed one**. Keeping old hashed chunks for 30 days (doc 15 §8a) means carrying them into each deploy, or serving them from R2. | https://developers.cloudflare.com/workers/versions-and-deployments/version-skew/ ; changelog 2026-11-19 https://developers.cloudflare.com/changelog/post/2026-11-19-workers-pages-version-retention/ |
| Request body size | 100 MB (Free, Pro zone) | limits page |
| **Python Workers status** | Cloudflare announced **GA on 2026-09-21**. Primary post https://blog.cloudflare.com/python-workers-ga/ was not reachable; GA is corroborated by search results (InfoQ, Simon Willison). The current docs page carries **no beta label** (checked). Runs on Pyodide (Python 3.14 default from compat date 2026-09-08). Needs the `python_workers` compat flag and the `pywrangler` CLI (uv + Node). Supports pure-Python and PyEmscripten wheels from PyPI plus Pyodide's bundled packages; "WebAssembly support for Python packages is still in early stages". No threads or multiprocessing. Async SQLAlchemy not supported. WSGI/ASGI (Django, Flask, FastAPI) supported from 2026-09-02. Hyperdrive from Python from 2026-09-16 (asyncpg recommended, psycopg tested). | https://developers.cloudflare.com/workers/languages/python/ ; …/python/packages/ ; changelog 2026-09-08, 2026-09-02, 2026-09-16 ; https://developers.cloudflare.com/hyperdrive/examples/python-workers/ |
| Python cold start | Deploy-time memory snapshot. Cloudflare's own benchmark (httpx + fastapi + pydantic) gives mean cold start **1,027 ms** (vs its Lambda measurement of 2,502 ms); about 10 s without a snapshot. **Vendor-run benchmark.** | changelog 2025-12-08 https://developers.cloudflare.com/changelog/post/2025-12-08-python-cold-start-improvements/ |
| R2 | Standard $0.015/GB-month. Class A (PUT/LIST) $4.50/M. Class B (GET/HEAD) $0.36/M. **Egress free.** **Free monthly: 10 GB-month, 1M Class A, 10M Class B.** Usage rounds **up** to the next unit. Location hint **`oc` (Oceania)** available; no AU jurisdiction. | https://developers.cloudflare.com/r2/pricing/ ; https://developers.cloudflare.com/r2/reference/data-location/ |
| R2 public access | Use a **custom domain** (the hostname is bound to the bucket) for caching and WAF. r2.dev is for non-production. Only some file types are cached by default, so JSON needs a cache rule. Since 2026-12-01 there's a default account bandwidth limit of 100 Gbps (429 when it's saturated). | https://developers.cloudflare.com/r2/buckets/public-buckets/ ; changelog 2026-12-01 |
| Workers KV | Free: 100k reads/day, **1,000 writes/day**, 1 GB. Paid: 10M reads + 1M writes included, then $0.50/M reads and $5/M writes. **1 write/s per key.** Over the free limit: "operations of the exceeded type fail with an error", resetting 00:00 UTC. | pricing page; https://developers.cloudflare.com/kv/platform/limits/ |
| **KV consistency** | "Changes may take **up to 60 seconds or more** to be visible in other global network locations". **"Negative lookups ... are also cached"**, so a key read before it exists can stay "missing" for the same delay. Data is stored centrally, with no AU jurisdiction (EU, FedRAMP and similar only). "KV Instant" (strong) is in **private beta**. | https://developers.cloudflare.com/kv/concepts/how-kv-works/ ; …/kv/platform/limits/ ; …/kv/reference/data-location/ |
| D1 | Free: 5M rows read and **100k rows written per day**, 5 GB. Paid: 25B reads and 50M writes per month included. Single primary; **strongly consistent unless you opt in to read replicas** via the Sessions API. Location hints wnam/enam/weur/eeur/apac/**oc (Oceania)** (corrected by the main session 2026-12-03 from the data-location page). Over the free daily limit, queries return errors. | https://developers.cloudflare.com/d1/platform/pricing/ ; …/d1/platform/limits/ ; …/d1/best-practices/read-replication/ ; …/d1/configuration/data-location/ |
| **Queues** | Free: 10,000 operations/day, **retention 24 h, not configurable.** Paid: 1M ops/month included, then $0.40/M; retention **4 days by default, up to 14 days**. ~3 ops per message (write, read, delete) per 64 KB. Message 128 KB. Max retries 100. 5,000 msg/s per queue. Backlog 25 GB. `visibilityTimeout` 12 h. Jurisdictions EU, US, FedRAMP only (2026-10-12). Free-plan behaviour when the daily ops limit is hit is not stated: UNVERIFIED. | https://developers.cloudflare.com/queues/platform/pricing/ ; …/queues/platform/limits/ ; …/queues/configuration/data-location/ |
| Queues: DLQ | Set per consumer; without one, messages that hit max retries are **deleted permanently**. `wrangler queues consumer http add` takes `--dead-letter-queue`, so **the HTTP pull consumer supports a DLQ**. Whether retention restarts when a message moves to the DLQ: UNVERIFIED. | https://developers.cloudflare.com/queues/configuration/dead-letter-queues/ ; https://developers.cloudflare.com/workers/wrangler/commands/queues/ |
| **Queues: pull consumer from the VM** | HTTP pull "from any environment". Needs an API token with queues read **and write** (acks mutate the queue). **Short polling only:** "Queues does not hold an open connection ('long polling')". Multiple concurrent pull consumers allowed. Whether empty pulls count as billed operations: UNVERIFIED. | https://developers.cloudflare.com/queues/configuration/pull-consumers/ |
| Cloudflare API rate limit (affects pull polling) | **1,200 requests per 5 minutes per user/token, shared with the dashboard and API**. Going over blocks **all** API calls for 5 minutes. Polling once a second uses 300 of the 1,200. Whether Queues pull counts against this global limit: UNVERIFIED (it is on api.cloudflare.com). | https://developers.cloudflare.com/fundamentals/api/reference/limits/ |
| Hyperdrive | Included in Free and Paid. Free: 100,000 queries/day (then errors), ~20 origin connections. Paid: unlimited queries, up to 1,500 connections (raised 2026-11-11). Private DB via **Tunnel + Access** service token, or via **Workers VPC** (recommended by the docs; VPC Services in beta since 2025-11, VPC Networks public beta 2026-04-14). | https://developers.cloudflare.com/hyperdrive/platform/pricing/ ; …/hyperdrive/platform/limits/ ; …/hyperdrive/configuration/connect-to-private-database/ ; changelog 2026-04-14 |
| Tunnel | No per-tunnel charge (Zero Trust Free "$0 forever" for under 50 users). `cloudflared` runs on the VM and dials out. | https://www.cloudflare.com/plans/ (Zero Trust section) ; https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/ |
| Turnstile | Free, up to 20 widgets. No request quota stated. | https://developers.cloudflare.com/turnstile/plans/ |
| **Rate-limiting rules (WAF)** | **Free: 1 rule, fields Path + Verified Bot only (no Method, no IP field), counting by IP, period 10 s, mitigation 10 s.** Pro: 2 rules, adds Host/URI/Query, periods up to 1 min, mitigation up to 1 h. Business: 5 rules, Method and source IP fields. Counters are per data centre, with a delay of up to a few seconds. | https://developers.cloudflare.com/waf/rate-limiting-rules/ |
| **Origin Rules (path-based routing to another origin)** | Override Host header, SNI, DNS record: **Enterprise only**. Free/Pro/Business can override only the destination port. So sending `/api/0.1/stalls*` on the public hostname to a non-Cloudflare origin needs a Worker or a separate hostname. | https://developers.cloudflare.com/rules/origin-rules/ |
| Cache TTL and stale directives | Minimum **Edge Cache TTL** you can *set* in a rule: Free 2 h, Pro 1 h, Business 1 s. `stale-while-revalidate` (asynchronous) and `stale-if-error` (5xx only) honoured, ignored if Always Online is on or with `s-maxage`/`must-revalidate`/`no-cache`. Whether an origin `Cache-Control: max-age=5` is honoured as-is on Free (rather than the 2 h minimum override): UNVERIFIED. | https://developers.cloudflare.com/cache/how-to/edge-browser-cache-ttl/ ; https://developers.cloudflare.com/cache/concepts/cache-control/ |
| Purge limits | Single-file: Free 800 URLs/s, Pro 1,500/s. Hostname/tag/prefix/everything: **Free 5 requests/min**, Pro 5/s. Doc 15 uses no purges. | https://developers.cloudflare.com/cache/how-to/purge-cache/ |
| **Email Service** | Email Sending is in **public beta** (since 2026-04-16). The overview still shows "Email Sending **Beta**". Since 2026-11-24, **Workers Free sends only to verified destination addresses**, so any recipient needs **Workers Paid**. Paid: **3,000 emails/month included, then $0.35 per 1,000.** New accounts start on a "conservative daily quota" that rises with reputation; over it, the binding returns `E_DAILY_LIMIT_EXCEEDED`. Activity log statuses: Sent, Delivered, Delivery failed, Rejected (suppressed), Failed, **with no "opened" status**, filterable up to 30 days. Message previews kept about 7 days. SMTP submission is beta. | https://developers.cloudflare.com/email-service/ ; …/email-service/platform/pricing/ ; …/email-service/platform/limits/ ; …/email-service/observability/logs/ ; changelog 2026-04-16, 2026-11-24 |
| Email alternatives from a Worker | Calling SES (SigV4) or Mailgun over HTTPS is a plain `fetch`. SES $0.10/1k (Sydney). Mailgun: Free 100/day with 1-day logs; Basic $15 (10k/month, 1-day logs); Foundation $35 (50k, 5-day logs). Open tracking per Mailgun plan: unclear on the page (UNVERIFIED). | https://www.mailgun.com/pricing/ |
| Workers Logs / Observability | Max retention **7 days** (Free 3 days). **From 2026-12-01 billed under Cloudflare Observability:** Free 0.5 GB/day ingestion (stops ingesting at the cap), 7-day retention. Paid 50 GB ingestion + 10 GB-month storage per cycle, then $0.25/GB and $0.10/GB-month. | https://developers.cloudflare.com/workers/observability/logs/workers-logs/ ; https://developers.cloudflare.com/observability/pricing/ |
| **Logpush (HTTP request logs) on Free/Pro** | **Available on all plans since 2026-09-30, usage-based:** 25 GB/month to internal destinations (R2) then $0.03/GB; 25 GB external then $0.10/GB. **Workers Trace Events Logpush** (function logs) is Workers Paid only: 10M requests/month included, then $0.05/M. Permanent retention means Logpush to R2 (R2 storage applies). | https://developers.cloudflare.com/logs/logpush/pricing/ ; changelog 2026-09-30 |

### B.2 Limits and risks that matter here

- **Free-tier cliffs fail; they don't bill.** Workers (1027, or fail-open bypass), KV (1,000 writes/day: errors), D1 and Hyperdrive (errors), Queues (24 h retention; ops-limit behaviour UNVERIFIED), Email (verified recipients only). Polling day is 200/min; 5,000 submissions would be ~15,000 queue ops in a day, over the 10,000/day free quota. Daily limits reset at 00:00 UTC (11:00 AEDT, mid polling day).
- **So doc 15's requirements need Workers Paid ($5/month) at least in election months:** 14-day queue retention, email to arbitrary recipients, KV writes. **$5.00 is the whole idle budget** before GST (UNVERIFIED) and before any other line. Dropping to Free between elections cuts confirmation emails (unless sending via SES/Mailgun) and queue retention to 24 h.
- **KV eventual consistency vs the edit link:** a submitter who clicks the emailed edit link within about 60 s may be served by another location. **A cached negative lookup can return "not found" for that delay.** D1 (strong, single primary, `oc` Oceania hint available) or Durable Objects avoid this.
- **No Australian data location** for KV or Queues. D1 and R2 have an `oc` (Oceania) hint, not an Australian jurisdiction.
- **Pull consumer:** short polling only, so "within seconds" ingest means frequent polls against an account-wide API rate limit of 1,200/5 min that the deploy tooling also uses (whether it applies to Queues pull is UNVERIFIED). A push consumer Worker plus Hyperdrive over Tunnel avoids polling but puts `cloudflared` on the write path.
- **Same-hostname path routing to R2 or another origin needs a Worker** (Origin Rules can't change host or DNS below Enterprise, and an R2 custom domain is a whole hostname). If `/data/*` and the `/api/0.1/*` compat reads are served by a Worker with an R2 binding, **every such read is a billed Worker request**: Workers run before the cache, about 5M on federal day. On Workers Free that's past 100k/day. The alternative is a separate data hostname (CORS, plus a redirect for `/api/0.1/map/`).
- **Python Workers:** GA (2026-09), but package support depends on PyEmscripten wheels. On **Workers Free, CPU is 10 ms per request**; whether a Python submit handler (schema validation, HMAC, Turnstile fetch) stays under it is UNVERIFIED. Paid has 30 s by default.
- **Rate limiting on Free is coarse:** one rule, path-only, 10 s window and 10 s block. "Switched on in election months" is free; Pro ($25 monthly) gives 2 rules and 1 min windows.
- **Email Service is beta.** No open tracking (statuses have no "opened"), and new-account daily quotas are conservative. A burst of 200/min on polling day against a new account's quota is a risk (the quota number is UNVERIFIED).
- **Deprecations:** legacy KV namespace API routes stopped working **2026-10-15** (changelog 2026-07-15). Undocumented Queues `/queues/{id}/{action}` endpoints were deprecated 2024-06-30 (pull-consumers page). The Worker version retention change (30 days) is above.
- **Notable outages:**
  - **2025-06-12:** a storage-infrastructure failure under Workers KV. About 90% of KV requests failed and **Queues push and consume were unavailable**. Primary https://blog.cloudflare.com/cloudflare-service-outage-june-12-2025/ was not reachable; details are from search results.
  - **2025-11-18:** a global proxy outage. Turnstile and dashboard login were affected (https://blog.cloudflare.com/18-november-2025-outage/, not reachable; details UNVERIFIED).
  - **2025-12-05:** a short global outage (UNVERIFIED, no primary source fetched).
  - **2026-02-20:** a BYOIP routing incident (https://blog.cloudflare.com/cloudflare-outage-february-20-2026/, not reachable).
  - **2026-10-24:** reported incidents affecting R2, D1 and Durable Objects (third-party tracker only, UNVERIFIED).
  - A Cloudflare outage takes out the CDN, the functions **and Turnstile** together. Doc 15's Turnstile "fail open" covers `siteverify` from the function, not the browser widget failing to load.

### B.3 Costs: pure Cloudflare (Free zone plan, Workers Paid, R2 for data)

Variant shown: site shell from Workers static assets (free); data and `/api/0.1/*` compat reads through a Worker with an R2 binding on the same hostname (5 Worker requests/session); write functions as Workers; KV (or D1) store; Queues with pull from the VM; Email Service.

| Line item | Quiet | State | Federal |
|---|---|---|---|
| Workers Paid subscription | **$5.00** | **$5.00** | **$5.00** |
| Worker requests (data Worker + write functions) | 25k + 40 ≤ 10M → $0 | 1.5M + 5.4k ≤ 10M → $0 | 5M + 9k ≤ 10M → $0 |
| Worker CPU (~1 ms per data read, ~50 ms per Python write, UNVERIFIED) | ≪ 30M ms → $0 | 1.5M + 0.27M = 1.77M ms → $0 | 5M + 0.45M = 5.45M ms → $0 |
| Static asset requests (shell, 10/session) | free | free | free |
| R2 Class B (cache misses, ≤ origin-GET bound) | 10k ≤ 10M → $0 | 500k → $0 | 1M → $0 |
| R2 Class A (publishes + Logpush objects) | 1k → $0 | 40k → $0 | 100k → $0 |
| R2 storage (2 GB data + cumulative logs) | ≤ 10 GB → $0 | ≤ 10 GB → $0 | after a federal month ~14 GB: ⌈14 − 10⌉ × $0.015 = $0.06/month, cumulative |
| KV writes (13.8k / 23k) and reads | ≤ 1M → $0 | $0 | $0 |
| Queues ops (3/message) | 90 → $0 | 12,150 ≤ 1M → $0 | 20,250 → $0 (empty pulls UNVERIFIED) |
| Email Service, confirmations only | 25 ≤ 3,000 → $0 | (3,900 − 3,000) × $0.35/1k = **$0.32** | (6,500 − 3,000) × 0.35/1k = **$1.23** |
| Email Service, if Django's approval emails also use it | $0 | (6,900 − 3,000) × 0.35/1k = **$1.37** | (11,500 − 3,000) × 0.35/1k = **$2.98** |
| (alt.) SES from the Worker, confirmations + approvals | $0.005 | $0.69 | $1.15 |
| Logpush HTTP logs → R2 | 0.05 GB ≤ 25 GB → $0 | 3.2 GB → $0 | 10.5 GB → $0 |
| Workers Trace Events Logpush (function logs) | ≤ 10M → $0 | $0 | $0 |
| Workers Logs / Observability | ≤ 50 GB included → $0 | $0 | $0 |
| Rate-limiting rule (1, Free zone), Turnstile, Tunnel, Hyperdrive | $0 | $0 | $0 |
| **Total (Email Service for confirmations only)** | **$5.00** | **≈ $5.32** | **≈ $6.29** |
| Total (Email Service for all mail) | $5.00 | $6.37 | $8.04 |
| Sensitivity: shell also through the Worker (`run_worker_first`), 15 req/session | $0 | 4.5M ≤ 10M → $0 | (15.009M − 10M) × $0.30/M = **+$1.50** |
| Sensitivity: 2x requests | $0 | $0 | data Worker 10M → +$0.00 to +$0.30 |
| Zone Pro (if 2 rate rules or 1 min windows are wanted) | +$25 monthly / +$20 annual | | |
| Variant: Workers **Free** between elections | **$0** (queue retention 24 h, emails only to verified addresses, KV 1k writes/day, 10 ms CPU) | n/a | n/a |

---

## C. Hybrids

### C.1 Facts specific to hybrids

| Item | Fact | Source |
|---|---|---|
| Cloudflare in front of CloudFront: request counts | CloudFront (and its WAF, if any) sees only what Cloudflare forwards: Cloudflare cache misses, uncacheable requests, and writes. With Smart Tiered Cache, misses to the origin are about 1 per TTL per object for the upper tier: ~17,280/day for `elections.json` at 5 s, plus one per new versioned object. Bound used below: **≤ 1M CloudFront requests/month**, inside the 10M always-free tier. | Derived; tiered cache: https://developers.cloudflare.com/r2/buckets/public-buckets/ (Smart Tiered Cache note). Exact miss behaviour: UNVERIFIED. |
| Double-CDN caching | Cloudflare Free can't *set* an edge TTL below 2 h (B.1), so the 5 s TTL must come from origin `Cache-Control` being respected (UNVERIFIED on Free). JSON isn't cached by default without a cache rule. `stale-if-error` works on both CDNs only for 5xx. | B.1 sources |
| Path routing on one hostname (Cloudflare → AWS) | Not possible with Origin Rules below Enterprise (Host/DNS override). Options: the whole hostname to CloudFront (CloudFront does the path routing); a Worker on `/api/0.1/stalls*` that `fetch`es API Gateway; or a separate `api.` hostname proxied to an API Gateway custom domain. | https://developers.cloudflare.com/rules/origin-rules/ |
| CloudFront flat-rate Free behind Cloudflare | 1M requests and 100 GB allowance; a WAF web ACL is required but included. Cloudflare-filtered origin traffic (≤ 1M/month) would fit; going over 3x is a one-time accommodation. | A.1 flat-rate facts |
| R2 vs S3 for Django's publisher | Both have S3-compatible APIs; R2's credentials are an API token scoped per bucket (doc 15 §10 open item). | https://developers.cloudflare.com/r2/pricing/ |

### C.2 Hybrid 1: Cloudflare in front (DNS, proxy, firewall, cache) → CloudFront → S3, Lambda, DynamoDB, SQS, SES

- **Firewall:** Cloudflare's free rate-limit rule replaces AWS WAF ($0 instead of $8.70/$15.00). CloudFront still needs origin protection (for example a secret header checked by a CloudFront Function, or AWS WAF). UNVERIFIED: the best practice without WAF.
- **Risks:** two caches to reason about for the 5 s manifest and stale-if-error; two vendors' outages in series for reads (either one down means the site is down); the CloudFront free tier still counts all regions.

| Line item | Quiet | State | Federal |
|---|---|---|---|
| Cloudflare zone (Free) | $0 | $0 | $0 |
| CloudFront requests (≤ 1M from Cloudflare misses + writes) | $0 | $0 | $0 (≤ 10M free) |
| CloudFront egress to Cloudflare (misses only, ≪ 1 TB) | $0 | $0 | $0 |
| S3 GET / PUT / storage | $0.06 | $0.49 | $1.04 |
| Lambda, API GW, DynamoDB, SQS | $0 | $0.017 | $0.028 |
| SES (all mail) | $0.005 | $0.69 | $1.15 |
| AWS WAF | $0 | $0 | $0 |
| Logs: Cloudflare Logpush → R2 (≤ 25 GB, R2 ≤ 10 GB) | $0 | $0 | $0 |
| Secret | $0.40 | $0.40 | $0.40 |
| **Total** | **≈ $0.46** | **≈ $1.60** | **≈ $2.62** |

### C.3 Hybrid 2: Cloudflare static site + reads (Workers static assets + R2), write path on AWS

- **Reads:** shell from Workers static assets (free); data from R2. Either use a separate data hostname (R2 custom domain, cached, $0, CORS needed, `/api/0.1/*` compat on the main host by redirect or a Worker), or a same-host Worker (billed requests: on Workers Free the 100k/day cliff is hit on federal polling day, so it needs Paid +$5).
- **Writes:** API Gateway HTTP API on a separate `api.` hostname (proxied by Cloudflare for the rate-limit rule), or a thin Worker on `/api/0.1/stalls*` (Free plan; writes are only ~9k/month, far under 100k/day). Store DynamoDB, queue SQS (14 days, VM long-poll or the IPv6 VPC Lambda), email SES. **Writes survive a Django outage.**
- Reads survive an AWS outage; writes survive a Cloudflare-origin outage only if they're on a hostname that doesn't depend on Cloudflare. If proxied, a Cloudflare outage takes out both, plus Turnstile.

| Line item | Quiet | State | Federal |
|---|---|---|---|
| Cloudflare zone Free, static assets, R2 (within free tier), rate rule, Turnstile | $0 | $0 | $0 |
| Optional thin routing Worker on writes (Free plan, ≤ 100k/day) | $0 | $0 | $0 |
| API Gateway HTTP API | $0 | $0.007 | $0.012 |
| Lambda, SQS | $0 | $0 | $0 |
| DynamoDB | $0 | $0.010 | $0.016 |
| SES (all mail) | $0.005 | $0.69 | $1.15 |
| Secret | $0.40 | $0.40 | $0.40 |
| **Total** | **≈ $0.41** | **≈ $1.11** | **≈ $1.58** |
| If a same-host data Worker is used instead of a data hostname | +$5 (Workers Paid) | +$5 | +$5 |

UNVERIFIED: whether R2 needs a payment method or Workers Paid to enable (pricing shows a free tier independent of the Workers plan: "The bucket allowance ... applies regardless of your Workers plan").

### C.4 Hybrid 3: static on either CDN, writes on the existing VM (Django) behind Cloudflare

- **This loses outage survival for writes.** When the VM, Django or Postgres is down, submit, edit, token read and opt-out all fail. That reverses doc 15 goal 1 ("stall submit, edit, token read and opt-out" work with Django down) and the 14-day queue design. Reads still survive.
- No key-value store, queue or functions needed; the VM handles 200/min easily. The email provider stays as Django's (Mailgun or SES).

| Line item | Quiet | State | Federal |
|---|---|---|---|
| CDN: Cloudflare (static assets + R2, Free) | $0 | $0 | $0 |
| or CDN: CloudFront pay-as-you-go + S3 (no WAF; Cloudflare not in front) | $0.06 | $0.49 | $7.29 (requests $6.25 + S3 $1.04) |
| Writes on the VM | $0 extra | $0 extra | $0 extra |
| Email (SES all mail, or existing Mailgun plan, UNVERIFIED which) | $0.005 | $0.69 | $1.15 |
| **Total (Cloudflare CDN)** | **≈ $0.01** | **≈ $0.69** | **≈ $1.15** |

---

## D. Cross-candidate summary of cliffs and limits

| Concern | AWS | Cloudflare |
|---|---|---|
| Over the free tier | Bills (CloudFront, Lambda, SQS, CloudWatch); no hard cap | Fails (1027 / 429 / errors) on Free; bills on Paid, with an optional spending limit that can stop all Workers |
| Queue retention max | 14 days; the DLQ keeps the original enqueue time | 14 days (Paid), 24 h (Free); DLQ retention semantics UNVERIFIED |
| Queue consumer from the VM | Long-poll up to 20 s; 129,600 receives/month at 1 poller (free) | Short-poll only; API rate limit 1,200/5 min (applicability UNVERIFIED) |
| Store consistency | DynamoDB strongly consistent reads available | KV eventual (≥ 60 s, negative caching); D1 strong (single primary) |
| AU data location | Sydney for everything except the CloudFront/WAF control plane | R2 `oc` hint only; KV, D1 and Queues have no AU option |
| Request size | API GW 10 MB; Lambda 6 MB; WAF inspects 16 KB (flat Free/Pro) | 100 MB (Free/Pro zone); Queues message 128 KB |
| CPU / time | Lambda up to 30 min | Workers Free 10 ms CPU; Paid 30 s default, 5 min max |
| Cold start (Python) | INIT billed since Aug 2025; number UNVERIFIED for this code | ~1 s mean with snapshot (vendor benchmark) |
| Purge | 1,000 free paths/month, then $0.005 | Free: single-file 800/s; prefix/tag 5/min |
| Files per deploy | S3: no limit | Workers static assets 20k (Free) / 100k (Paid) per version; versions kept 30 days or the last 100 |
| Beta pieces | None in the core path | Email Sending (beta); Workers VPC (beta); KV Instant (private beta) |
| Firewall cost | WAF pay-as-you-go $6/month + $0.60/M, or included in flat-rate | Free rate-limit rule (1 rule, 10 s); Pro $25 for 2 rules / 1 min |

---

## E. UNVERIFIED list

1. Python Workers GA date and wording: the primary blog post (blog.cloudflare.com) wasn't reachable. Inferred from search results plus the docs having no beta label.
2. Cloudflare outage details (2025-06-12, 2025-11-18, 2025-12-05, 2026-02-20, 2026-10-24): blog.cloudflare.com and cloudflarestatus.com weren't reachable.
3. Whether an empty Cloudflare Queues HTTP pull is billed as an operation, and whether pulls count toward the 1,200/5-min global API limit.
4. Cloudflare Queues DLQ: whether retention restarts when a message moves to the DLQ.
5. Cloudflare Queues Free-plan behaviour when 10,000 ops/day is exceeded.
6. Whether Cloudflare Free honours an origin `max-age=5` at the edge (the 2 h minimum applies to TTLs *set* by rule).
7. Whether a Python Worker write handler fits in the Free plan's 10 ms CPU; per-request CPU for Python (~50 ms used in the tables is a guess).
8. Cloudflare Email Service starting daily quota for a new account, and the effect of a 200/min burst.
9. R2 enablement prerequisites (payment method, plan).
10. Whether Australian GST is added to AWS and Cloudflare bills for this account (+10%).
11. AWS: the reduced Lambda concurrency value for new accounts; the idle SQS polling volume of a Lambda event source mapping; whether CloudWatch's 5 GB free ingestion covers vended logs (Lambda/CloudFront); Parameter Store standard parameters being free.
12. AWS flat-rate: downgrade timing for Free/Pro/Business; whether managed cache and origin policies alone meet doc 15's cache-key and TTL needs.
13. IPv6 reachability of Sentry's ingest host from the IPv6-only-egress VPC Lambda. DynamoDB is missing from AWS's IPv6 table (use the gateway endpoint).
14. Lambda@Edge and CloudFront control-plane dependence on us-east-1 (general knowledge, not re-checked).
15. Mailgun: open tracking per plan; the maintainer's current Mailgun plan; Mailgun region options.
16. All traffic and byte figures in §0: assumptions, not measurements. The public shell bundle size in particular decides whether federal CloudFront egress crosses 1 TB.
17. No AWS ap-southeast-2 major outage in 2026 found from a primary source (absence not confirmed).
