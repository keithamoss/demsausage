# Email reputation and fraud-risk services

Research date: 28 November 2026. Prices are in US dollars and may change.

## What these services do

Hosted services can check an email address through an API and return signals
that help identify potentially suspicious submissions. Depending on the
provider, these can include:

- Whether the address appears deliverable or belongs to a disposable provider.
- Whether the address or domain has been associated with abuse.
- When the provider first saw the address, or an estimated age.
- An overall fraud-risk score, potentially incorporating IP address and other
  information.

These are different kinds of checks. A deliverable email address is not
necessarily trustworthy, and an address with little online history is not
necessarily suspicious. Email confirmation proves access to an inbox at that
time; it does not prove that the person or submission is trustworthy.

## Reputation and fraud-risk products

| Service | Signals and suitability | Published price |
| --- | --- | --- |
| [IPQualityScore (IPQS)](https://www.ipqualityscore.com/email-verification) | Email fraud score, disposable-address detection, validity and abuse signals. A useful starting point for individual email checks. | Advertises 1,000 free email lookups per month. Current paid prices could not be verified directly. Confirm daily limits and which signals the free plan includes. |
| [MaxMind minFraud](https://support.maxmind.com/knowledge-base/articles/compare-the-minfraud-services) | An overall event risk score using email and other supplied data. Insights includes email high-risk, first-seen and disposable flags. Designed for transactions but can also score other types of events. | Score: $0.005 per query; Insights: $0.015; Factors: $0.02. [Prepaid credit starts at $20](https://www.maxmind.com/en/minfraud-feature-comparison). |
| [EmailRep](https://emailrep.io/) | Email reputation based on signals such as domain age, online presence, breaches and reported malicious activity. | [Community tier](https://emailrep.io/key): 250 queries per month, limited to 10 per day. Confirm eligibility and commercial pricing with the provider. |
| [FraudLabs Pro](https://www.fraudlabspro.com/pricing) | An overall transaction fraud score using email, IP, blacklist and other signals. Primarily geared towards ecommerce. | Free Micro plan: 500 queries per month, subject to eligibility. Mini: $29.95 per month for 1,500 queries. Disposable-email detection is listed from the $99.95-per-month Small plan. |
| [SEON](https://seon.io/pricing/) | Email risk score, fraud-network history, disposable detection and digital-footprint information. See the [Email API documentation](https://docs.seon.io/api-reference/email-api). | Starter: $699 per month for 2,500 fraud checks. Confirm standalone Email API inclusion and overage costs with SEON. |

MaxMind's overall score is for the event, not an email-only trust score. Its
[email risk data](https://support.maxmind.com/knowledge-base/articles/minfraud-email-risk-data)
includes separate email signals. The usefulness of a score depends on the
information provided and whether the provider's fraud model fits the use case.

## Email validation products

These services mainly assess email quality or deliverability. They are not
necessarily substitutes for a database of abuse or fraud reputation.

| Service | Checks | Published price |
| --- | --- | --- |
| [Bouncer](https://www.usebouncer.com/pricing/) | Deliverability, disposable addresses and related email-quality signals. | Pay as you go: $8 for 1,000 checks. |
| [Verifalia](https://verifalia.com/pricing) | Email validation and deliverability. | 25 free standard checks per day; prepaid packs start at $7.90 for 1,000 standard checks. |
| [Abstract API](https://www.abstractapi.com/compare/abstract-vs-hunter) | Deliverability; higher plans add disposable, quality and breach signals. | Advertises 100 free requests; paid plans start at $19 per month, with richer signals from $39 per month. |

## Cloudflare and AWS

- [Cloudflare Account Abuse Protection](https://developers.cloudflare.com/bots/account-abuse-protection/)
  offers disposable-email detection and an email-risk field for eligible
  login and signup traffic. Its current documentation describes the risk
  result as `high` for known disposable domains and `unknown` otherwise. It is
  in early access for Enterprise Bot Management customers; it is not presented
  as a general standalone email-reputation API.
- [Amazon Fraud Detector](https://docs.aws.amazon.com/frauddetector/latest/ug/frauddetector-availability-change.html)
  is no longer open to new customers as of 7 November 2025. AWS points to
  alternatives including AWS WAF Fraud Control for account-creation abuse.

## Suggested approach for Democracy Sausage

1. Trial IPQS and MaxMind Insights with a small, representative sample of
   submissions. IPQS advertises a free allowance; MaxMind has pay-as-you-go
   pricing.
2. Compare individual signals as well as overall scores, including known
   abuse, disposable addresses, first-seen dates and unknown results.
3. Initially flag suspicious submissions for review rather than rejecting them
   automatically. Payment-fraud models may not match the risks associated with
   community stall submissions.
4. Review privacy terms, data retention and processing locations before sending
   addresses to a provider. IP addresses and device information are additional
   data if included.
5. Before choosing a plan, confirm API access, plan-specific signals, daily
   limits, overages and how the application should handle unavailable or
   inconclusive results.
