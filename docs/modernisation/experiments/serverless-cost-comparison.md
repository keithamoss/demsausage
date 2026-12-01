# Serverless cost comparison: AWS vs Cloudflare (researched 1 Dec 2026, prices checked 1 Dec 2026)

All prices are USD. AWS figures come from the AWS Price List bulk API
(`pricing.us-east-1.amazonaws.com`, region **ap-southeast-2 / Sydney** wherever the service
is regional; CloudFront, Route 53 and WAF are global) and from aws.amazon.com /
docs.aws.amazon.com pages. Cloudflare figures come from developers.cloudflare.com and
www.cloudflare.com/plans. Mailgun is from www.mailgun.com/pricing. Status tags:
**verified**, **corrected (old → new)**, or **(unverified)** where no primary source was
reachable. The [Verification log](#verification-log) lists every check.

## Workload assumptions

| | Idle month | Election A (original model) | Election B, 300k sessions | Election B, 1M sessions |
|---|---|---|---|---|
| Page views / sessions | 50k | 1.5M (peak day 500k) | 300k sessions | 1M sessions |
| CDN egress | 2 GB | 300 GB (about 1M map loads x 290 KB gzip points file, plus booth JSON) | ~90 GB (~0.3 MB/session, assumption) | ~300 GB |
| CDN/static requests | 200k | 30M (page assets plus 15-20 booth JSON fetches of 1-2 KB per map click) | **3M** (sessions x 10, below) | **10M** |
| Function invocations | ~0 | 200k | 200k | 200k |
| Stall submissions / emails | 0 / 0 | 5k (peak 100/min) / 10k | 5k / 10k | 5k / 10k |
| Queue messages / KV items | 0 | 10k / 10k | 10k / 10k | 10k / 10k |
| Object writes (publishing) | ~0 | **2.5M (assumption)**: 3,000/min for ~10 h on election night = 1.8M, plus ~0.7M pre-poll | **500k** (only changed objects written) | **500k** |
| Origin reads (10% cache miss) | small | 3M | 0.3M | 1M |
| Storage | 2 GB | 2 GB | 2 GB | 2 GB |

**Election B request model (requests ≈ sessions x 10).** First visit: HTML 1 + JS bundles 2 +
CSS 1 + favicons ~2 + PWA manifest 1 + `elections.json` 1 + data manifest 1 + points file 1
= ~10. Repeat visit: ~4 (HTML, manifests, revalidations). Each map interaction with tiles:
1-3. Blend: 60% first visits x 9 + 40% repeat x 4 = 7.0, plus ~1.5 map interactions x 2 = 3.0,
so ~10 per session. 300k x 10 = 3M; 1M x 10 = 10M.

Budget: no more than $5/month idle and no more than $30/month in an election.

## Headline totals

| Scenario | AWS (pay-as-you-go) | AWS (CloudFront flat-rate) | Cloudflare |
|---|---|---|---|
| Idle month | **~$0.55** | **~$0** (Free plan) | **$0** (Workers Free), or $5.00 if Workers Paid is kept all year |
| Election A (30M req, 2.5M writes) | **~$42.60** (over budget; ~$68.60 with WAF) | **~$32.10** (Pro); ~$21.10 if writes are cut to 500k | **~$16.45** (~$22.45 if every request runs a Worker) |
| Election B, 300k sessions | **~$5.45** (~$15.25 with WAF) | **~$19.90** (Pro) | **~$7.45** |
| Election B, 1M sessions | **~$5.75** (~$19.75 with WAF) | **~$20.20** (Pro) | **~$7.45** |

## A) AWS line items (Sydney)

Free tier: accounts created after 15 Jul 2025 get $100 in credits plus up to $100 more,
on a 6-month free plan, instead of the old 12-month free tier (verified,
[whats-new](https://aws.amazon.com/about-aws/whats-new/2025/07/aws-free-tier-credits-month-free-plan)).
The always-free allowances used below (Lambda, CloudFront 1 TB/10M, SQS 1M, DynamoDB 25 GB,
CloudWatch 10 alarms and 5 GB logs) are in the price list (verified).

| Item | Rate and status | Idle | A | B 300k | B 1M |
|---|---|---|---|---|---|
| CloudFront PAYG egress | 1 TB/month free, then Australia $0.114/GB (verified) [pricing](https://aws.amazon.com/cloudfront/pricing/pay-as-you-go) | $0 | $0 | $0 | $0 |
| CloudFront PAYG HTTPS requests | 10M/month free (verified), then AU **corrected $0.0120 → $0.0125 per 10k** | $0 | 2,000 x $0.0125 = **$25.00** | $0 (3M < 10M) | $0 (10M = free tier; +$1.25 per extra 1M) |
| CloudFront flat-rate plans | Free $0 (1M req, 100 GB, 5 GB S3 credit); Pro $15 (10M req, 50 TB, 50 GB S3 credit); Business $200 (125M) (verified). Bundles WAF, DDoS, Route 53 zone + queries, CloudWatch Logs ingestion of CloudFront/WAF logs. No overage charges; first spike up to 3x the allowance is accommodated, sustained excess may be slowed. Upgrades are immediate and prorated, downgrades apply next billing cycle (verified) [docs](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/flat-rate-pricing-plan.html), [pricing](https://aws.amazon.com/cloudfront/pricing/) | Free: $0 | Pro: $15 (30M = 3x, at the tolerance limit) | Pro: $15 (3M = 3x the Free plan, so Pro) | Pro: $15 (10M = 1x) |
| S3 storage | $0.025/GB-month (verified) [pricing](https://aws.amazon.com/s3/pricing/) | $0.05 | $0.05 | $0.05 | $0.05 |
| S3 PUTs | $0.0055 per 1k (verified) | ~$0 | 2.5M: **$13.75** | 500k: $2.75 | 500k: $2.75 |
| S3 GETs (cache misses) | **corrected $0.0004 → $0.00044 per 1k** | ~$0 | 3M: $1.32 | 0.3M: $0.13 | 1M: $0.44 |
| Lambda | 1M req + 400k GB-s free; then $0.20/M, $0.0000166667/GB-s (x86) (verified, same as us-east-1) [pricing](https://aws.amazon.com/lambda/pricing/) | $0 | $0 | $0 | $0 |
| API Gateway HTTP API | **corrected $1.00 → $1.29/M** (Sydney) [pricing](https://aws.amazon.com/api-gateway/pricing/) | $0 | 200k: $0.26 | $0.26 | $0.26 |
| SQS | 1M requests/month free, then $0.40/M (verified) | $0 | $0 | $0 | $0 |
| DynamoDB on-demand | **corrected $0.625 → $0.71/M writes, $0.125 → $0.1425/M reads**; 25 GB free (verified) [pricing](https://aws.amazon.com/dynamodb/pricing/on-demand) | $0 | ~$0.10 | ~$0.10 | ~$0.10 |
| SES sending | a-la-carte $0.10/1k; Essentials plan $0.16/1k **includes VDM**; Pro $105/month + $0.22/1k (verified). New accounts start on Essentials since 21 Jul 2026 and can switch [pricing](https://aws.amazon.com/ses/pricing/) | $0 | $1.60 (Essentials) | $1.60 | $1.60 |
| SES VDM on a-la-carte | $0.07/1k (verified); a-la-carte + VDM = $1.70 > Essentials $1.60 | - | - | - | - |
| SES event publishing | Free config set; ~4 events/email = 40k events. SNS→SQS/Lambda delivery free, 1M SNS publishes free; or EventBridge ≤ $1.00/M = $0.04; CloudWatch Logs ~60 MB in 5 GB free (else $0.67/GB) (verified rates; event count is an estimate) | $0 | ~$0.05 | ~$0.05 | ~$0.05 |
| Route 53 | $0.50/zone, $0.40/M queries (verified); **corrected: queries to ALIAS records are free**, so ~$0.50 not $0.54/$0.90. Included in flat-rate plans [pricing](https://aws.amazon.com/route53/pricing/) | $0.50 | $0.50 | $0.50 | $0.50 |
| CloudWatch alarms | $0.10 per standard alarm, 10 free (verified) | $0 | $0-1 | $0-1 | $0-1 |
| WAF (optional, PAYG) | $5/web ACL, $1/rule, $0.60/M requests (verified) [pricing](https://aws.amazon.com/waf/pricing) | $8 | $8 + $18 = $26 | $8 + $1.80 = $9.80 | $8 + $6 = $14 |

PAYG totals (ex alarms, ex WAF):
- A: 25.00 + 13.75 + 1.32 + 0.05 + 0.26 + 0.10 + 1.60 + 0.05 + 0.50 = **$42.63**.
- B 300k: 2.75 + 0.13 + 0.05 + 0.26 + 0.10 + 1.60 + 0.05 + 0.50 = **$5.44**.
- B 1M: 2.75 + 0.44 + 0.05 + 0.26 + 0.10 + 1.60 + 0.05 + 0.50 = **$5.75**.
- Idle: 0.50 + 0.05 = **$0.55**.

Pro flat-rate totals: drop CloudFront, Route 53 and S3 storage (covered), add $15:
A = 42.63 - 25.00 - 0.50 - 0.05 + 15 = **$32.08** (with 500k writes: 32.08 - 11.00 = $21.08);
B 300k = 5.44 - 0.55 + 15 = **$19.89**; B 1M = 5.75 - 0.55 + 15 = **$20.20**.
In scenario B, PAYG is cheaper; Pro is only worth it for the bundled WAF/DDoS and the
no-overage cap.

## B) Cloudflare line items

| Item | Rate and status | Idle | A | B 300k | B 1M |
|---|---|---|---|---|---|
| Workers plan | Free: 100k req/day, 10 ms CPU. Paid: $5/month, 10M req + 30M CPU-ms, then $0.30/M and $0.02/M CPU-ms. Static asset requests free and unlimited (verified) [pricing](https://developers.cloudflare.com/workers/platform/pricing/) | $0 | $5.00 | $5.00 | $5.00 |
| R2 | $0.015/GB-month; Class A $4.50/M; Class B $0.36/M; free 10 GB, 1M A, 10M B; zero egress (verified). **Corrected: billed in whole millions**, so 1.5M Class A bills as 2M [pricing](https://developers.cloudflare.com/r2/pricing/) | $0 | (2.5M - 1M) → 2M x $4.50 = **$9.00** (was $6.75) | $0 | $0 |
| Workers static assets | free, unlimited requests; 20,000 files per version (Free), 100,000 (Paid), 25 MiB per file (verified) [limits](https://developers.cloudflare.com/workers/platform/limits/) | $0 | $0 | $0 | $0 |
| CDN bandwidth (Free plan) | no bandwidth charge; plans page lists Free at $0 and "Unmetered DDoS Protection" (verified) [plans](https://www.cloudflare.com/plans/) | $0 | $0 | $0 | $0 |
| Queues | Free: 10k ops/day. Paid: 1M/month, then $0.40/M; ~3 ops per message (verified) [pricing](https://developers.cloudflare.com/queues/platform/pricing/) | $0 | 30k ops: $0 | $0 | $0 |
| KV | Free: 100k reads, 1k writes/day. Paid: 10M reads, 1M writes, then $0.50/M and $5/M (verified) [pricing](https://developers.cloudflare.com/kv/platform/pricing/) | $0 | $0 | $0 | $0 |
| D1 / Durable Objects | D1 free: 5 GB, 5M rows read/day, 100k rows written/day. DO free: 100k req/day (verified) [D1](https://developers.cloudflare.com/d1/platform/pricing/), [DO](https://developers.cloudflare.com/durable-objects/platform/pricing/) | $0 | $0 | $0 | $0 |
| Hyperdrive | Free: 100k queries/day. Paid: unlimited, pooling and caching included (verified) [pricing](https://developers.cloudflare.com/hyperdrive/platform/pricing/) | $0 | $0 | $0 | $0 |
| Rate limiting rules | Free 1 rule, Pro 2, Business 5 (verified) [docs](https://developers.cloudflare.com/waf/rate-limiting-rules/) | $0 | $0 | $0 | $0 |
| Turnstile | Free, up to 20 widgets (verified) [plans](https://developers.cloudflare.com/turnstile/plans/) | $0 | $0 | $0 | $0 |
| Cache purge (Free) | **corrected:** single-URL purge 800 URLs/s, max 100 per request; tag/prefix/hostname purge 5 requests/min, bucket 25 (the "1,000/min, 30 per call" figure is gone) [docs](https://developers.cloudflare.com/cache/how-to/purge-cache/) | - | - | - | - |
| Email Service (sending) | Paid: 3,000/month included, then $0.35/1k (verified). Since 24 Nov 2026 Workers Free can send only to verified addresses. Sending still labelled beta [pricing](https://developers.cloudflare.com/email-service/platform/pricing/) | $0 | $2.45 | $2.45 | $2.45 |

Totals: A = 5.00 + 9.00 + 2.45 = **$16.45**; if all 30M requests run a Worker, add
(30M - 10M) x $0.30/M = $6.00 → **$22.45**. B (both sizes) = 5.00 + 0 + 2.45 = **$7.45**;
running every request through a Worker adds $0 (3M and 10M are within the 10M included).
With SES instead of Email Service, B is 5.00 + 1.60 = $6.60.

## C) Email providers with Mailgun-like logs (10k emails in an election month, ~0 idle)

| Provider | 10k/month | Idle (~0) | Log/event retention | Source |
|---|---|---|---|---|
| Mailgun | Basic $15 (10k, then $1.80/1k) (verified) | Free $0 (100/day) (verified) | Free and Basic: 1 day; Foundation ($35, 50k): 5 days; Scale ($90, 100k): 30 days (verified) | [mailgun.com/pricing](https://www.mailgun.com/pricing/) |
| Amazon SES | $1.60 Essentials incl. VDM, or $1.00 a-la-carte without (verified) | $0 | Your own: config set → SNS/EventBridge/Firehose/CloudWatch, kept as long as you choose, ~$0.05/month at 10k. Open and click events are supported (verified) | [pricing](https://aws.amazon.com/ses/pricing/), [events](https://docs.aws.amazon.com/ses/latest/dg/monitor-using-event-publishing.html) |
| Postmark | Basic $15 (10k) (unverified) | free developer tier (unverified) | 45 days by default (unverified) | [postmarkapp.com/pricing](https://postmarkapp.com/pricing) |
| Resend | Pro $20 (50k); Free 3k/month, 100/day (unverified) | Free $0 | sources disagree: 1-60 days (unverified) | [resend.com/pricing](https://resend.com/pricing) |
| Cloudflare Email Service | $2.45 on top of Workers Paid (verified) | $0 | Activity log and GraphQL analytics, 31 days: sent, delivered, bounced, deferred, failed, rejected, complained, with SMTP response. **No open or click tracking.** Queue event subscriptions since Jul 2026 (verified) | [logs](https://developers.cloudflare.com/email-service/observability/logs/), [analytics](https://developers.cloudflare.com/email-service/observability/metrics-analytics/) |

SES is the cheapest option with open tracking and keeps logs as long as you set. One-time setup:
domain verification, leaving the SES sandbox, and a configuration set with an event destination.
Mailgun Basic costs $15 in election months and $0 in idle months if you downgrade between
elections. Cloudflare Email Service now gives Mailgun-like delivery logs (31 days) but not opens.

## D) Raspberry Pi for idle months

5 W x 730 h = 3.65 kWh/month. At about A$0.35/kWh (unverified) that is about A$1.30, or US$0.85
(exchange rate unverified). It would need Cloudflare Tunnel to be reachable, and someone to look
after it: OS patches, SD card failure, home internet outages, and a second deploy path. Serverless
idle months already cost $0-5, so the Pi saves at most a few dollars a month at a real maintenance
cost. **Not recommended**, except possibly as the `cloudflared` host for reaching the database.

## Fixed egress IP for the allowlisted Postgres

- **AWS:** Lambda only gets a fixed IP in a VPC behind a NAT gateway. In Sydney that is
  $0.059/h x 730 = **$43.07/month** plus $0.059/GB processed (verified; source link
  **corrected** from the Network Firewall page to [VPC pricing](https://aws.amazon.com/vpc/pricing/)),
  plus a public IPv4 address at $0.005/h = $3.65/month (verified). About **$47/month**, which
  alone breaks both budgets. A self-managed NAT instance is **corrected ~$7 → ~$8.30/month**:
  t4g.nano $0.0053/h = $3.87 + public IPv4 $3.65 + 8 GB gp3 at $0.096 = $0.77 (verified rates),
  and it is a server to maintain.
- **Cloudflare:** Dedicated CDN Egress IPs are Enterprise only and **are not used for `connect()`
  TCP sockets** (verified) [docs](https://developers.cloudflare.com/smart-shield/configuration/dedicated-egress-ips/other-products/).
  The workable route is **Hyperdrive over Cloudflare Tunnel**, or Workers VPC. `cloudflared` runs
  on a host inside the database's network or already on the allowlist and makes an *outbound*
  connection, so the allowlist stays as it is
  [docs](https://developers.cloudflare.com/hyperdrive/configuration/connect-to-private-database/).
  Hyperdrive is included on Free and Paid (verified). Tunnel: every account includes 1,000 tunnels
  at no cost (verified, [docs](https://developers.cloudflare.com/tunnel/features/tunnels-for-platforms/)).
  Workers VPC is free during its open beta (verified, [pricing](https://developers.cloudflare.com/workers-vpc/platform/pricing/)).
  The catch: you need somewhere to run `cloudflared` that the database trusts.

## Key caveats

1. **Requests, not bandwidth, drive cost.** Election A's 30M requests come from 15-20 booth JSON
   fetches per click. Under the sessions x 10 model (B) CloudFront requests stay inside the
   10M free tier and AWS PAYG drops to ~$5.50-5.75.
2. **Publishing writes are the next-biggest cost.** Writing only changed objects, debouncing the
   10 s publish loop, and batching booths into tiles takes 2.5M writes to ~500k: S3 $2.75, R2 $0.
3. **The AWS flat-rate plan is "no overage", but not unlimited.** Election A is at Pro's 3x spike
   tolerance; B 300k is at the Free plan's 3x, so use Pro. Moving Free → Pro is immediate and
   prorated; Pro → Free takes effect next billing cycle, so downgrade before month end (verified).
   Accounts on the AWS Free (credits) plan cannot use flat-rate plans (verified).
4. All AWS regional rates above are Sydney rates from the price list. Sydney differs from
   us-east-1 for API Gateway, DynamoDB and S3 GETs; Lambda, SQS and S3 PUT/storage match.
5. Cloudflare Workers Free fails requests once 100k requests/day is hit. Keep public reads on
   static assets or cached R2 so the 500k-view peak day never runs a Worker per page.

## Recommendation

**Cloudflare fits both budgets in every scenario:** $0 idle (or $5 to keep Paid all year) and
about $7.45 (B) to $16.45-22.45 (A) in an election month. Zero egress and unmetered CDN
bandwidth mean a spike or attack cannot produce a large bill. Use R2 for versioned election data,
Workers static assets for the SPA, and Workers, Queues and KV for the write path. Reach Postgres
through Hyperdrive plus Tunnel or Workers VPC. For email, use **SES via its API from the Worker**
(~$1.60/month including VDM and open events). Mailgun Basic at $15 is the fallback if you would
rather not build the log pipeline; Cloudflare Email Service is fine if you can live without opens.

AWS PAYG fits the budget under the realistic model B (~$5.50-5.75 without WAF), but not under A
unless writes and per-click requests are cut and the CloudFront Pro plan is used. Avoid any AWS
design that needs a NAT gateway for a fixed IP.

## Note added after review: the IPv6 route on AWS
The fixed-IP section above prices only a NAT gateway. Mapa (`keithamoss/mapa`, see file 15 section 7) avoids that cost: Lambdas in a dual-stack VPC with no NAT connect to Postgres over IPv6, and the database allowlists the subnets' IPv6 `/64`s. That costs nothing extra. It needs the database host to have IPv6, and a Lambda placed in that VPC can probably reach only IPv6 or dual-stack endpoints, plus free gateway endpoints for S3 and DynamoDB. So the ingest function should be the only one inside the VPC.

## Verification log

Checked 1 Dec 2026. AWS bulk files: `/offers/v1.0/aws/<Service>/current/ap-southeast-2/index.json`
(CloudFront, Route 53, WAF: `/current/index.json`).

| Check | Source | Result |
|---|---|---|
| CloudFront AU egress $0.114/GB, 1 TB + 10M req free | AmazonCloudFront bulk file | verified |
| CloudFront AU HTTPS requests | AmazonCloudFront bulk file | corrected $0.0120 → $0.0125/10k |
| Flat-rate prices, allowances, 3x spike, S3 credits, Free Tier exclusion, up/downgrade timing | aws.amazon.com/cloudfront/pricing/, flat-rate-pricing-plan.html | verified |
| S3 storage $0.025, PUT $0.0055/1k | AmazonS3 bulk file | verified |
| S3 GET | AmazonS3 bulk file | corrected $0.0004 → $0.00044/1k |
| Lambda $0.20/M, $0.0000166667/GB-s, 1M + 400k GB-s free | AWSLambda bulk file | verified |
| API Gateway HTTP API | AmazonApiGateway bulk file | corrected $1.00 → $1.29/M |
| SQS 1M free, $0.40/M | AWSQueueService bulk file | verified |
| DynamoDB on-demand, 25 GB free | AmazonDynamoDB bulk file | corrected to $0.71/M writes, $0.1425/M reads |
| SES $0.10/1k, Essentials $0.16/1k (VDM incl.), Pro $105 + $0.22/1k, VDM $0.07/1k, default plan | AmazonSES bulk file, aws.amazon.com/ses/pricing/ | verified; Essentials-includes-VDM added |
| SES event destinations incl. opens | docs.aws.amazon.com/ses/.../monitor-using-event-publishing.html | verified |
| SNS (1M publishes free, SQS/Lambda delivery free), EventBridge $1/M, CW Logs $0.67/GB, 5 GB + 10 alarms free, alarm $0.10 | AmazonSNS, AWSEvents, AmazonCloudWatch bulk files; aws.amazon.com/eventbridge/pricing/ | verified |
| Route 53 $0.50/zone, $0.40/M, ALIAS queries free | AmazonRoute53 bulk file | verified; ALIAS-free corrects totals |
| WAF $5/ACL, $1/rule, $0.60/M | awswaf bulk file | verified |
| NAT gateway $0.059/h + $0.059/GB, public IPv4 $0.005/h, t4g.nano $0.0053/h, gp3 $0.096/GB | AmazonEC2, AmazonVPC bulk files | verified; NAT instance ~$7 → ~$8.30 |
| AWS Free Tier credits / 6-month plan | aws.amazon.com whats-new 2025/07, aws.amazon.com/free/ | verified |
| Workers Free/Paid, KV, static assets free | developers.cloudflare.com/workers/platform/pricing/ | verified |
| Static asset limits 20k/100k files, 25 MiB | developers.cloudflare.com/workers/platform/limits/ | verified |
| R2 prices, free tier, whole-million rounding | developers.cloudflare.com/r2/pricing/ | verified; rounding corrects $6.75 → $9.00 |
| Queues, D1, Durable Objects, Hyperdrive | developers.cloudflare.com/{queues,d1,durable-objects,hyperdrive}/platform/pricing/ | verified |
| Rate limiting rules 1/2/5 | developers.cloudflare.com/waf/rate-limiting-rules/ | verified (source changed from blog) |
| Turnstile 20 widgets | developers.cloudflare.com/turnstile/plans/ | verified |
| Cache purge limits | developers.cloudflare.com/cache/how-to/purge-cache/ | corrected (800 URLs/s, 100 per request; 5 req/min tag/prefix) |
| Email Service price, Free-plan change, logs/analytics, no opens | developers.cloudflare.com/email-service/ (pricing, logs, metrics-analytics, event-subscriptions, changelog) | verified |
| Tunnel free (1,000 tunnels), Workers VPC free in beta, egress IPs not for `connect()` | developers.cloudflare.com tunnel, workers-vpc, smart-shield pages | verified |
| Cloudflare Free plan $0, unmetered DDoS | www.cloudflare.com/plans/ | verified |
| Mailgun plans, included emails, log retention | www.mailgun.com/pricing/ | verified |
| Postmark, Resend | hosts not reachable | unverified |
| A$0.35/kWh, AUD/USD rate | no source checked | unverified |
