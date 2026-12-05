# infra/envs/production

The production read stack (doc 20 D8; doc 15 §7.1): the same modules as [staging](../staging/README.md), with CloudFront answering to `democracysausage.org` and `preview.democracysausage.org` on the production certificate. CI applies it on push to `production` with `apply-production` ([infra/README.md](../../README.md)).

**When:** written, planned and merged to `staging` in the week of 4 Jan. Nothing is released to `production` before the switchover, so the first apply is the release in the window (doc 20 §5.2 step 1, Saturday 16 Jan).

| Resource | Name |
|---|---|
| Site bucket (the app build, deployed by D7) | `demsausage-site-production` |
| Data bucket (`data/...`, `api/0.1/...`; `prevent_destroy`) | `demsausage-data-production` |
| CloudFront standard logs (30 days) | `demsausage-logs-cloudfront-production` |
| Publisher IAM user | `demsausage-publisher-production` |

## What it needs first
- **The production certificate (D6 PR 1).** This root reads `production_certificate_arn` from `infra/cloudflare`'s state (`cloudflare/terraform.tfstate`), so its plan fails until D6 PR 1 has applied and issued the certificate.
- **The CloudFront Function (D5).** Attached as in staging (`demsausage-production-viewer-request`): without Cloudflare's secret header from `infra/cloudflare`'s state every request gets a 403. If that header changes, apply this root again by hand, or production returns 403 (CI applies only the roots a push changes).

## CloudFront
As staging (its README). The differences are the two aliases and the certificate (TLS 1.2 minimum, SNI). The aliases need no DNS to exist: `preview.` and the apex point here only when D6 PRs 3 and 4 apply, in the window.

## Outputs
`cloudfront_domain_name` (D6 PRs 3 and 4), `cloudfront_distribution_id`, `site_bucket` (D1, D7), `data_bucket` (the VM) and `publisher_user_name`.

## Maintainer steps
Before the window:
1. **D1's site-deploy roles:** `infra/bootstrap` takes `site_buckets={staging="demsausage-site-staging",production="demsausage-site-production"}` (its README).
2. **D7:** set the repository variable `SITE_BUCKET_PRODUCTION` to `demsausage-site-production`.
3. **Review the plan** on this PR's CI run (or on your laptop with `-backend-config="bucket=..."` and `-var state_bucket=...`): it should show only the buckets, CloudFront and the publisher user.

In the window (doc 20 §5.2):
1. **Step 1, the release:** the merge into `production` applies this root. Check the apply log for `cloudfront_domain_name`.
2. **Step 2:** create the publisher key (below).
3. **Step 3:** D6 PR 3 points `preview.` here; `preview.` then serves the site.

## Runbook: the VM's publisher key
Terraform creates the user but never its key, so the key never sits in state (round 150). Create it in the window, step 2, and again to rotate it.

1. IAM → Users → `demsausage-publisher-production` → Security credentials → **Create access key** → "Application running outside AWS". Don't add a description containing anything personal.
2. Put the key id and secret in the VM's secrets env file for the Django and RQ containers, with the data bucket `demsausage-data-production` and region `ap-southeast-2` (the setting names come with the publishing code, A11/A14), and `PUBLISH_TO_SINK` still off. Never paste the key into chat, an issue or the repo.
3. The containers pick it up when they're restarted on the new images (step 6); the backfill's one-off container (step 4) reads the same file.
4. **Rotating:** create the second key, switch the env file to it and restart, check a publish works, then deactivate and delete the old key.
