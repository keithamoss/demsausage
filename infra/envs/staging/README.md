# infra/envs/staging

The staging read stack (doc 20 D4; doc 15 §7.1): the site and data buckets, CloudFront in front of them, and the IAM user the Pi's publishing job writes with. CI applies it on push to `staging` with `apply-staging`, after `account/` and `cloudflare/` ([infra/README.md](../../README.md)).

| Resource | Name |
|---|---|
| Site bucket (the app build, deployed by D7) | `demsausage-site-staging` |
| Data bucket (`data/...`, `api/0.1/...`; `prevent_destroy`) | `demsausage-data-staging` |
| CloudFront standard logs (30 days) | `demsausage-logs-cloudfront-staging` |
| Publisher IAM user | `demsausage-publisher-staging` |

Bucket names are global across AWS. If one is taken, the first apply fails on that bucket; change the name in `modules/static_site/main.tf` and in the places below.

The module is shared: D8's production root uses it with `env = "production"`, giving `demsausage-site-production` and so on.

## CloudFront
- Default behaviour → site bucket; `/data/*` and `/api/0.1/*` → data bucket, no origin path. `/data/elections.json` uses the managed `CachingDisabled` policy (round 161); the rest follow the origin's `Cache-Control`, with query strings left out of the cache key.
- Both buckets are private, read through Origin Access Control, and every bucket here (site, data, logs) denies requests not made over TLS. CloudFront may `ListBucket`, so a missing file is a 404, served as `/404.html` from the site bucket and cached for 10 seconds.
- Until D5 attaches the CloudFront Function, the `*.cloudfront.net` name is open to anyone and deep links (`/federal_election_2025`) are 404s. Upload only test files before then.
- Until D4 PR 2, there's no alias and CloudFront uses its default certificate.

## Outputs
`terraform output` (or the apply log) gives `cloudfront_domain_name` and `cloudfront_distribution_id` (D6), `site_bucket` (D1, D7), `data_bucket` (the Pi) and `publisher_user_name`.

## Maintainer steps
1. **D1's site-deploy roles:** apply `infra/bootstrap` with `site_buckets={staging="demsausage-site-staging",production="demsausage-site-production"}` (its README).
2. **D7:** set the repository variable `SITE_BUCKET_STAGING` to `demsausage-site-staging`.
3. **After the first apply, check it** with your Identity Center session:
   ```sh
   echo ok > /tmp/hello.txt
   aws s3 cp /tmp/hello.txt s3://demsausage-site-staging/hello.txt
   aws s3 cp /tmp/hello.txt s3://demsausage-site-staging/404.html --content-type text/html
   d=$(cd infra/envs/staging && terraform output -raw cloudfront_domain_name)
   curl -i "https://$d/hello.txt"          # 200, "ok"
   curl -i "https://$d/no-such-file.txt"   # 404, with the 404.html body
   curl -i "https://demsausage-site-staging.s3.ap-southeast-2.amazonaws.com/hello.txt"  # 403
   aws s3 rm s3://demsausage-site-staging/hello.txt
   aws s3 rm s3://demsausage-site-staging/404.html
   ```

## Runbook: the Pi's publisher key
Terraform creates the user but never its key, so the key never sits in state (round 150). Create it once after the first apply, and again to rotate it (after NSW, or on any suspected leak).

1. IAM → Users → `demsausage-publisher-staging` → Security credentials → **Create access key** → "Application running outside AWS". Don't add a description containing anything personal.
2. Put the key id and secret in the Pi's secrets env file for the Django and RQ containers, with the data bucket `demsausage-data-staging` and region `ap-southeast-2` (the setting names come with the publishing code, A11/A14). Never paste the key into chat, an issue or the repo.
3. Restart the containers that publish, and trigger a publish of a test election. The files appear under `data/` in the data bucket.
4. **Rotating:** create the second key, switch the env file to it and restart, check a publish works, then deactivate and delete the old key.
