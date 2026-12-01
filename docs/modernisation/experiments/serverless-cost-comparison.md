# Serverless cost comparison: AWS vs Cloudflare (researched 1 Dec 2026)

All prices are USD. They come from vendor pricing pages, read through web search
results: direct fetches of `docs.aws.amazon.com` and `developers.cloudflare.com` were
blocked in the research sandbox. "(unverified)" means I could not confirm the figure on
the vendor page, or the sources disagreed. Check those figures in the AWS Pricing
Calculator (region ap-southeast-2) or the Cloudflare dashboard before you commit.

## Workload assumptions

| | Idle month | Election month |
|---|---|---|
| Page views | 50k | 1.5M (peak day 500k) |
| CDN egress | 2 GB | 300 GB (about 1M map loads x 290 KB gzip points file, plus booth JSON) |
| CDN/static requests | 200k | 30M (page assets plus 15-20 booth JSON fetches of 1-2 KB per map click) |
| Function invocations | ~0 | 200k |
| Stall submissions / emails | 0 / 0 | 5k (peak 100/min) / 10k |
| Queue messages / KV items | 0 | 10k / 10k |
| Object writes (publishing) | ~0 | **2.5M (my assumption)**: 3,000/min for about 10 h on election night = 1.8M, plus about 0.7M through pre-poll |
| Origin reads (cache misses) | small | 3M (assumes a 90% cache hit rate) |
| Storage | 2 GB | 2 GB |

Budget: no more than $5/month idle and no more than $30/month in an election.

## Headline totals

| Scenario | AWS (pay-as-you-go) | AWS (CloudFront flat-rate) | Cloudflare |
|---|---|---|---|
| Idle month | **~$0.60** | ~$0-0.60 (Free plan) | **$0** (Workers Free), or $5.00 if Workers Paid is kept all year |
| Election month | **~$42** (over budget; ~$60+ with WAF) | **~$32** (Pro plan); ~$21 if writes are cut to 500k | **~$14** (up to ~$20 if every request goes through a Worker) |

## A) AWS line items

Free tier: accounts created after 15 Jul 2025 get $100-200 in credits for 6 months
instead of the old 12-month free tier. The "always free" allowances (Lambda, CloudFront
1 TB, DynamoDB 25 GB and others) still apply.
[AWS whats-new](https://aws.amazon.com/about-aws/whats-new/2025/07/aws-free-tier-credits-month-free-plan)

| Item | Rate (source) | Idle | Election |
|---|---|---|---|
| CloudFront PAYG egress | 1 TB/month always free; Australia $0.114/GB after that (unverified) [pricing](https://aws.amazon.com/cloudfront/pricing/pay-as-you-go) | $0 | 300 GB < 1 TB, so $0 |
| CloudFront PAYG HTTPS requests | 10M/month free, then $0.0120 per 10k for AU/NZ [pricing](https://aws.amazon.com/cloudfront/pricing/pay-as-you-go) | $0 | (30M - 10M)/10k x $0.012 = **$24.00** |
| CloudFront flat-rate plans | Free $0 (1M requests, 100 GB); Pro $15 (10M requests, 50 TB); Business $200 (125M). Every plan bundles WAF, DDoS protection, Route 53 DNS, CloudWatch Logs ingestion and S3 credits. There are no overage charges, but use above the allowance "may reduce performance". The first spike of up to 3x the allowance is fully accommodated [docs](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/flat-rate-pricing-plan.html), [blog](https://aws.amazon.com/blogs/networking-and-content-delivery/introducing-flat-rate-pricing-plans-with-no-overages) | Free: $0 | Pro: **$15** (30M = 3x the allowance, so right at the tolerance limit) |
| S3 storage | about $0.025/GB-month (Sydney rate unverified) [pricing](https://aws.amazon.com/s3/pricing/) | $0.05 | $0.05 |
| S3 PUTs | $0.005 per 1k (us-east-1); about $0.0055 in Sydney (unverified) | ~$0 | 2.5M x $0.0055/1k = **$13.75** |
| S3 GETs (cache misses) | about $0.0004 per 1k (unverified) | ~$0 | 3M x $0.0004/1k = $1.20 |
| Lambda | always free: 1M requests and 400k GB-s; then $0.20/M (us-east-1, Sydney unverified) [pricing](https://aws.amazon.com/lambda/pricing/) | $0 | 200k requests, ~15k GB-s: $0 |
| API Gateway HTTP API | $1.00/M (us-east-1, Sydney unverified); free tier is 12-month/legacy only [pricing](https://aws.amazon.com/api-gateway/pricing/) | $0 | $0.20 |
| SQS | 1M requests/month always free (unverified) | $0 | ~30k requests: $0 |
| DynamoDB on-demand | $0.625/M writes, $0.125/M reads (us-east-1, unverified); 25 GB storage free [pricing](https://aws.amazon.com/dynamodb/pricing/on-demand) | $0 | ~$0.10 |
| SES sending | a-la-carte $0.10/1k. Plans launched Jul 2026: Essentials $0.16/1k, Pro +$105/month (unverified) [pricing](https://aws.amazon.com/ses/pricing/), [plans](https://aws.amazon.com/about-aws/whats-new/2026/07/amazon-ses-pricing-plans/) | $0 | $1.00 |
| SES Virtual Deliverability Manager (optional) | $0.07/1k emails [whats-new](https://aws.amazon.com/about-aws/whats-new/2025/02/amazon-ses-tiered-pricing-virtual-deliverability-manager) | $0 | $0.70 |
| SES event publishing (delivery/bounce/open logs) | The configuration set itself is free. You pay for the destination: SNS deliveries, CloudWatch metrics, or EventBridge to CloudWatch Logs [docs](https://docs.aws.amazon.com/ses/latest/dg/monitor-using-event-publishing.html) | $0 | ~$0.10 (unverified) |
| Route 53 | $0.50 per hosted zone plus $0.40/M queries [pricing](https://aws.amazon.com/route53/pricing/) | $0.54 | ~$0.90 (included in flat-rate plans) |
| CloudWatch alarms | $0.10 per standard alarm; about 10 free (unverified) | $0 | $0-1 |
| WAF (optional, PAYG) | $5 per web ACL, $1 per rule, $0.60/M requests [pricing](https://aws.amazon.com/waf/pricing) | $5 + $3 = $8 | $8 + 30M x $0.60/M = **$26** (included in flat-rate plans) |

PAYG election month: 24.00 + 13.75 + 1.20 + 0.05 + 0.20 + 0.10 + 1.70 + 0.10 + 0.90 = **~$42**.
On the Pro flat-rate plan, $15 replaces the CloudFront ($24.00) and Route 53 ($0.90) lines and adds WAF, giving **~$32**.

## B) Cloudflare line items

| Item | Rate (source) | Idle | Election |
|---|---|---|---|
| Workers plan | Free: 100k requests/day, 10 ms CPU. Paid: $5/month minimum, includes 10M requests and 30M CPU-ms, then $0.30/M requests and $0.02/M CPU-ms. Static asset requests are free and unlimited [pricing](https://developers.cloudflare.com/workers/platform/pricing/) | $0 (Free) | **$5.00** |
| R2 | $0.015/GB-month; Class A $4.50/M; Class B $0.36/M; free each month: 10 GB, 1M Class A, 10M Class B; **zero egress** [pricing](https://developers.cloudflare.com/r2/pricing/) | $0 | (2.5M - 1M) x $4.50/M = **$6.75** |
| Pages / Workers static assets | free and unlimited requests (as above); per-version file-count limits apply (unverified) | $0 | $0 |
| CDN bandwidth (DNS + proxy, Free plan) | unmetered [plans](https://www.cloudflare.com/plans/) | $0 | $0 |
| Queues | Free: 10k operations/day. Paid: 1M/month, then $0.40/M; about 3 operations per message [pricing](https://developers.cloudflare.com/queues/pricing/) | $0 | ~30k operations: $0 |
| KV | Free: 100k reads and 1k writes per day. Paid: 10M reads and 1M writes, then $0.50/M and $5/M [pricing](https://developers.cloudflare.com/workers/platform/pricing/) | $0 | $0 |
| D1 / Durable Objects | D1 free: 5 GB, 5M rows read/day. DO free: 100k requests/day [pricing](https://developers.cloudflare.com/workers/platform/pricing/) | $0 | $0 |
| Hyperdrive | Free: 100k queries/day. Paid: unlimited, no extra charge [pricing](https://developers.cloudflare.com/hyperdrive/platform/pricing) | $0 | $0 |
| Rate limiting rules | Free plan includes 1 rule, Pro 2, Business 5 [blog](https://blog.cloudflare.com/unmetered-ratelimiting/) | $0 | $0 |
| Turnstile | Free, up to 20 widgets [plans](https://developers.cloudflare.com/turnstile/plans) | $0 | $0 |
| Cache purge (Free) | single-URL purge about 800 URLs/s, or 1,000/min with 30 per call (the docs conflict); tag/prefix purge 5 requests/min [docs](https://developers.cloudflare.com/cache/how-to/purge-cache) | - | Use versioned prefixes and a short-TTL manifest, not purges |
| Email Service (sending) | Workers Paid only: 3,000 emails/month included, then $0.35/1k. Public beta since Apr 2026 [pricing](https://developers.cloudflare.com/email-service/platform/pricing/) | $0 | (10k - 3k) x $0.35/1k = **$2.45** |

Election month: 5.00 + 6.75 + 2.45 = **~$14.20**. If the points and booth JSON are served
through a Worker rather than from cached R2 or static assets, add
(30M - 10M) x $0.30/M = $6.00, for **~$20**.
Email Routing handles inbound mail only. Email Service *can* now send transactional
mail, but whether it gives Mailgun-like per-message logs with opens is (unverified).
It is in beta, so the fallback is a third-party sender (below) called from a Worker.

## C) Email providers with Mailgun-like logs (10k emails in an election month, ~0 idle)

| Provider | 10k/month | Idle (~0) | Log/event retention | Source |
|---|---|---|---|---|
| Mailgun | Basic $15 (10k) | Free $0 (100/day) | Basic: 1 day; Foundation ($35): 5 days; Scale ($90): 30 days | [mailgun.com/pricing](https://www.mailgun.com/pricing/) |
| Amazon SES | $1.00 (+$0.70 VDM) | $0 (pay per use) | Your own: events go to EventBridge or SNS, then CloudWatch Logs, kept as long as you choose. The VDM dashboard covers opens and deliverability | [SES pricing](https://aws.amazon.com/ses/pricing/) |
| Postmark | Basic $15 (10k) | needs a plan change (free developer tier unverified) | 45 days by default (unverified) | [postmarkapp.com/pricing](https://postmarkapp.com/pricing) |
| Resend | Pro $20 (50k). Free (3k/month, 100/day) is too small for an election | Free $0 | sources disagree: 1-60 days (unverified) | [resend.com/pricing](https://resend.com/pricing) |
| Cloudflare Email Service | $2.45 (on top of Workers Paid) | $0 | (unverified) | [CF pricing](https://developers.cloudflare.com/email-service/platform/pricing/) |

SES is the cheapest option and keeps logs for as long as you set. It costs one-time setup:
domain verification, leaving the SES sandbox, and a configuration set with an event destination.
Mailgun Basic or Postmark cost $15 in election months and $0 in idle months, provided you
downgrade between elections (Postmark free tier unverified).

## D) Raspberry Pi for idle months

5 W x 730 h = 3.65 kWh/month. At about A$0.35/kWh (unverified) that is about A$1.30, or US$0.85.
It would need Cloudflare Tunnel to be reachable, and someone to look after it: OS patches,
SD card failure, home internet outages. It also means running a second deploy path
alongside serverless. Serverless idle months already cost $0-5, so the Pi saves at most
a few dollars a month at a real maintenance cost. **Not recommended**, except possibly as
the `cloudflared` host for reaching the database (see below).

## Fixed egress IP for the allowlisted Postgres

- **AWS:** Lambda only gets a fixed IP when it runs in a VPC behind a NAT gateway. In
  Sydney that costs $0.059/h x 730 = **$43.07/month**, plus $0.059/GB processed
  [pricing](https://aws.amazon.com/network-firewall/pricing/), plus a public IPv4 address
  at $0.005/h = $3.65/month (unverified). That is about **$47/month**, which alone breaks
  both budgets. A self-managed NAT instance (t4g.nano plus an elastic IP, about $7/month)
  would be cheaper, but it is (unverified) and is a server to maintain.
- **Cloudflare:** Dedicated CDN Egress IPs (formerly Aegis) are Enterprise, contact-sales
  only, with no public price. They **do not apply to `connect()` TCP sockets**, so Postgres
  traffic would not use them [docs](https://developers.cloudflare.com/smart-shield/configuration/dedicated-egress-ips/other-products/).
  The workable route is **Hyperdrive over Cloudflare Tunnel**, or the newer Workers VPC.
  `cloudflared` runs on a host inside the database's network, or on a host already on
  the allowlist, and makes an *outbound* connection. The database then sees connections
  coming from that host, so its allowlist stays as it is
  [docs](https://developers.cloudflare.com/hyperdrive/configuration/connect-to-private-database).
  Hyperdrive is included on both Free and Paid. Tunnel is free and Workers VPC pricing
  is unknown (both unverified). The catch: you need somewhere to run `cloudflared` that
  the database trusts.

## Key caveats

1. **Requests, not bandwidth, drive cost.** 15-20 booth JSON fetches per click produce most
   of the 30M requests. Bundling them (one file per area, or embedding them in the points
   file) cuts the CloudFront PAYG request cost and keeps the flat-rate plan under its
   allowance.
2. **Publishing writes are the next-biggest cost on both platforms.** Writing only changed
   objects, debouncing the 10 s publish loop, and batching booths into tiles could take
   2.5M writes down to under 500k. That makes S3 about $2.75 and R2 $0.
3. **The AWS flat-rate plan is "no overage", but not unlimited.** At 30M requests the Pro
   plan is right at the 3x spike tolerance. Whether you can move between Free and Pro each
   month around an election is (unverified). Accounts still on the AWS Free Tier cannot
   use flat-rate plans.
4. Sydney-specific rates for S3, Lambda, API Gateway and DynamoDB were not confirmed.
   us-east-1 rates are shown, and Sydney is typically 0-20% higher.
5. Cloudflare Workers Free fails requests once a daily limit is hit (100k requests/day).
   Keep public reads on static assets or cached R2 so that the 500k-view peak day never
   runs a Worker per page.

## Recommendation

**Cloudflare fits both budgets with room to spare:** $0 idle (or $5 to keep the paid plan
all year) and about $14-20 in an election month. Zero egress and unmetered CDN bandwidth
mean a traffic spike or an attack cannot produce a large bill. Use R2 for versioned
election data, Workers static assets for the SPA, and Workers, Queues and KV for the write
path. Reach Postgres through Hyperdrive plus Tunnel or Workers VPC, which needs no static
IP. For email, use **SES via its API from the Worker** ($1/month, logs kept as long as you
like). Mailgun Basic or Postmark at $15 is the fallback if you would rather not build the
log pipeline. Cloudflare Email Service becomes an option once it has shown it provides
delivery and open logs.

AWS only fits the budget if you use the CloudFront Pro flat-rate plan **and** cut object
writes and per-click requests. Avoid any design on AWS that needs a NAT gateway for a fixed IP.

## Note added after review: the IPv6 route on AWS
The fixed-IP section above prices only a NAT gateway. Mapa (`keithamoss/mapa`, see file 15 section 7) avoids that cost: Lambdas in a dual-stack VPC with no NAT connect to Postgres over IPv6, and the database allowlists the subnets' IPv6 `/64`s. That costs nothing extra. It needs the database host to have IPv6, and a Lambda placed in that VPC can probably reach only IPv6 or dual-stack endpoints, plus free gateway endpoints for S3 and DynamoDB. So the ingest function should be the only one inside the VPC.
