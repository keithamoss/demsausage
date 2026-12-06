# infra

Terraform for the AWS account and the Cloudflare zone (doc 15 §7.4). CI plans and applies it with `.github/workflows/terraform.yml` (doc 20 D3).

## Layout
| Root | What it holds | Applied by |
|---|---|---|
| `bootstrap/` | GitHub OIDC provider and the CI roles (D1) | The maintainer, once, from their laptop ([README](bootstrap/README.md)) |
| `account/` | CloudTrail, the Logpush log bucket and account-wide settings (D2, [README](account/README.md)) | CI, on push to `staging`, with `apply-staging` and the `terraform-staging` environment |
| `cloudflare/` | Every Cloudflare rule and record, and the ACM certificates (D6) | CI, on push to `staging`, with `apply-staging` and the `terraform-staging` environment |
| `envs/staging/` | The staging AWS stack (D4) | CI, on push to `staging`, with `apply-staging` and the `terraform-staging` environment |
| `envs/production/` | The production AWS stack (D8) | CI, on push to `production`, with `apply-production` and the `terraform-production` environment, after a reviewer approves |
| `modules/` | Shared modules, not roots: `static_site` (buckets and CloudFront) and `vm_publisher_user` (the VM's publishing user), D4; `cloudfront_function` (D5) | With the roots that use them |
| `cloudfront-function/` | The CloudFront Function's code, route table and unit tests (D5, [README](cloudfront-function/README.md)); built by `modules/cloudfront_function` | With the roots that use that module |
| `loadtest-clone/` | A short-lived production-sized clone for the sizing load test (D11) | By hand: the **Load test clone** workflow applies it with `apply-staging` and the `terraform-staging` environment, and destroys it in the same run ([README](loadtest-clone/README.md)) |
| `loadtest/` | Locust scripts for the load tests, not Terraform (D10, D11; [README](loadtest/README.md)) | Run by hand on staging, or by the **Load test clone** workflow |
| `staging-checks/` | Not Terraform: D9's Cloudflare caching checks, run by hand at the rehearsal ([README](staging-checks/README.md)) | The maintainer |

Each root's state key is its path under `infra/` (`envs/staging/terraform.tfstate`), in the state bucket passed at init with `-backend-config="bucket=..."`.

## What CI does
Only changes under `infra/` (or to the workflow) run it. A root counts as changed when a file in it changes, or a module it uses (`source = "../../modules/<name>"`) changes; a change under `cloudfront-function/` counts as a change to `modules/cloudfront_function`. A change to the workflow runs every root.

- **Pull request to `staging` or `production`:** the CloudFront Function's unit tests, `fmt -check` over all of `infra/`, then `validate` and `plan` for each changed root, with the read-only `plan` role. The plan goes in the job summary. A new root is planned without editing the workflow. Skipped, with a notice: the plan on fork PRs (they get no OIDC token), `bootstrap/` (applied by hand), and `cloudflare/` until the `CLOUDFLARE_API_TOKEN_PLAN` secret exists.
- **Push to `staging`:** apply, in order, **`account/` → `cloudflare/` → `envs/staging/`**, each only if changed. A failure stops the roots after it; once the cause is fixed, use **Re-run failed jobs** on that run, which also runs the skipped roots after it. A later push applies only the roots it changes, so it won't pick them up. Every apply job runs under the `terraform-staging` environment; `cloudflare/` is the only one that reads its Cloudflare edit token, and it's skipped, with a notice, until that token exists.
- **Push to `production`:** apply `envs/production/` if changed. The job runs under the `terraform-production` environment and waits for its required reviewer to approve; that approval is the gate, so the apply itself uses `-auto-approve`.

Each root's applies share a concurrency group, so two applies of one root never overlap. Each apply checks out its own push's commit, so it applies exactly what was approved. If an older run is still waiting when a newer one for the same root has applied, cancel the older run rather than approve it, or it will put that root back to older code. Plans take the state lock too and wait up to 10 minutes for an apply to finish.

A new root is planned automatically, but it is applied only once the workflow has an apply job for it. `loadtest-clone/` is the exception: it is left out of the changed-roots discovery, so this workflow never plans or applies it (`fmt -check` still covers it).

## A record that needs an environment's output
`cloudflare/` applies before `envs/staging/`, and reads the environments' outputs (CloudFront domains) from their state. So a record that needs an output (`staging.`, `preview.`, the apex) is added in a PR **after** that environment has applied, never in the same PR that creates the environment.

## GitHub settings
Settings → Secrets and variables → Actions:

| Name | Kind | Value |
|---|---|---|
| `TF_STATE_BUCKET` | variable | The state bucket (doc 19 step 5) |
| `PLAN_ROLE_ARN` | variable | `plan_role_arn` from `bootstrap/` |
| `APPLY_STAGING_ROLE_ARN` | variable | `apply_staging_role_arn` from `bootstrap/` |
| `APPLY_PRODUCTION_ROLE_ARN` | variable | `apply_production_role_arn` from `bootstrap/` |
| `CLOUDFLARE_API_TOKEN_PLAN` | repository secret | The read-only Cloudflare token (doc 19 §9) |
| `CLOUDFLARE_API_TOKEN` | secret in the `terraform-staging` environment | The Cloudflare edit token (doc 19 §9) |
| `CLOUDFLARE_ZONE_ID`, `CLOUDFLARE_ACCOUNT_ID`, `PI_TUNNEL_ID`, `ACCESS_SERVICE_TOKEN_ID`, `LOGPUSH_OWNERSHIP_CHALLENGE`, `CLOUDFLARE_RATELIMIT_RULESET_ID`, `CLOUDFLARE_STAGING_RECORD_ID` | variables | `cloudflare/`'s inputs ([README](cloudflare/README.md)) |
| `ACCESS_ALLOWED_EMAILS` | repository secret | The Access email allowlist, a JSON list (personal data, so a secret) |
| `CLOUDFLARE_ZONE_ID`, `CLOUDFLARE_ACCOUNT_ID`, `PI_TUNNEL_ID`, `ACCESS_SERVICE_TOKEN_ID`, `LOGPUSH_OWNERSHIP_CHALLENGE`, `CLOUDFLARE_RATELIMIT_RULESET_ID`, `CLOUDFLARE_APEX_RECORD_ID`, `CLOUDFLARE_WWW_RECORD_ID` | variables | `cloudflare/`'s inputs ([README](cloudflare/README.md)) |
| `CLOUDFLARE_ZONE_ID`, `CLOUDFLARE_ACCOUNT_ID`, `PI_TUNNEL_ID`, `ACCESS_SERVICE_TOKEN_ID`, `LOGPUSH_OWNERSHIP_CHALLENGE`, `CLOUDFLARE_RATELIMIT_RULESET_ID` | variables | `cloudflare/`'s inputs ([README](cloudflare/README.md)) |
| `BACKEND_VM_IP` | repository secret | The production VM's IPv4 address, for `cloudflare/`'s `backend.` record |
| `ACCESS_ALLOWED_GROUP_ID` | repository variable | The id of the hand-made Access group of allowed emails (`infra/cloudflare/README.md`); the emails stay out of Terraform |

Settings → Environments: create these four. The apply roles trust only the `terraform-*` names (D1), and the site deploy uses the `site-*` ones (D7).

| Environment | Deployment branches | Required reviewer |
|---|---|---|
| `terraform-staging` | `staging` only | None |
| `terraform-production` | `production` only | The maintainer |
| `site-staging` | `staging` only | None |
| `site-production` | `production` only | The maintainer |

The required reviewer on `terraform-production` is what stops an unreviewed production apply: the job waits for approval, then applies with `-auto-approve`.

Roots that read another root's state get the bucket as `var.state_bucket` (CI sets `TF_VAR_state_bucket`).
