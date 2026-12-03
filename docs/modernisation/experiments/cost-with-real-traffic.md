# Platform costs with real traffic (2026-12-03)

This reruns the cost tables in [`platform-vendor-facts.md`](platform-vendor-facts.md) (sections A.3, B.3, C.2 and C.3) with the maintainer's Cloudflare figures (doc 15 §7.1) in place of the assumed request model. Unit prices are the ones in that facts file (Sydney, USD, checked 2026-12-02).

## Traffic used

| | Quiet month | State election month (NSW 2027) | Federal election month |
|---|---|---|---|
| Basis | Not collected; the facts file's guess | Victoria 2026 actuals (30 Oct to 29 Nov), plus 25% for NSW's larger population | Federal 2025 Web Analytics visits (one week), scaled by Victoria's ratios, plus 20% for the rest of the month |
| Edge visits | ~5K | ~265K | ~1.9M |
| Edge requests | ~75K | ~2.7M | ~20M |
| Edge data transfer | ~1.5 GB | ~73 GB | ~530 GB |

Victoria's ratios: about 10 requests and 275 KB per edge visit; edge visits are about 4.4x Web Analytics visits (bots, scripts, ad blockers). A third of Victoria's visits came on election day.

## What's left out (the same on every platform)

- **Email:** Mailgun for NSW is existing spend. SES later is about $0.10 per 1,000 emails (roughly $0.70 state, $1.15 federal).
- **Secrets:** SSM Parameter Store (decided), free.
- **The VM, the database EC2 and Mapbox:** unchanged.

## Results, USD per month

| Option | Quiet | State (NSW) | Federal | Notes |
|---|---|---|---|---|
| **Hybrid 1**: Cloudflare in front, AWS behind | **~$0.06** | **~$0.30** | **~$0.65** | CloudFront only sees what Cloudflare doesn't cache: `index.html`, `elections.json`, `/api/0.1/map/` and cache misses, about 2 requests per visit (~0.5M state, ~3.8M federal), inside its 10M free requests and 1 TB free transfer. What's left is S3 writes from publishing and storage. Rate limiting is Cloudflare's free rule. |
| **Pure AWS**, pay-as-you-go CloudFront and AWS WAF in election months | ~$0.06 (WAF off) | **~$8.20** | **~$32** | Federal: requests over 10M cost $12.50, WAF $18 ($5 + $1 rule + $0.60 per million requests), the rest ~$1.30. **Over the $30 budget.** Transfer stays under the 1 TB free tier unless pages double in size (+~$4 then). Without WAF there's no rate limiting. |
| Pure AWS, CloudFront flat-rate plan | $0 (Free plan) | $15 (Pro) | $15 (Pro, 2x its 10M allowance) | Federal leans on a **one-time** 3x overage allowance; the next overage needs a bigger plan. Switching plans around each election has unverified timing. |
| **Pure Cloudflare**: Workers Paid, R2, D1, Queues | $5 (or $0 on Workers Free, with its 24 h queue retention and 100K requests a day) | ~$5 | ~$5 to $8 | A same-hostname data Worker counts about 5 data requests per visit (~9.5M federal, at the edge of the 10M included). Workers Paid would be new spend. |
| Hybrid 2: Cloudflare reads on a data hostname, AWS writes | ~$0.05 | ~$0.10 | ~$0.10 | Cheapest, but it scored 17/25 for other reasons (two vendors' tooling, a separate data hostname changes `/api/0.1` compatibility, CORS). +$5 if a same-host Worker serves the data. |

## Sensitivity

| Change | Hybrid 1 | Pure AWS | Pure Cloudflare |
|---|---|---|---|
| Federal traffic 2x (40M requests) | Still ~$0.65 until CloudFront sees over 10M requests, which needs about 5M visits a month | +$25 requests, +$12 WAF: ~$69 | +$0 to $3 |
| Pages twice as heavy (the measurement picks a fuller points file) | $0: Cloudflare serves the bytes | +~$4 federal (over 1 TB) | $0 |
| An embed or poller hammering `/api/0.1/map/` (bypassed, so it reaches CloudFront) | 10M extra requests a month before it costs anything, then $1.25 per million; the Cloudflare rate rule caps it | Same request price, plus WAF $0.60 per million | Worker requests, $0.30 per million over 10M |

## Conclusion

The real figures make the gap clearer than the guessed ones did. Hybrid 1 is under a dollar a month in every case, because Cloudflare (which is already in front and free) absorbs almost all the traffic. Pure AWS goes over the $30 budget in a federal month and has no free rate limiting. Pure Cloudflare is a flat ~$5, but it's new spend and scored lowest on the other dimensions. Cost confirms the review's pick: **Hybrid 1**.
