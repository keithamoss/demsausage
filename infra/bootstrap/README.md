# infra/bootstrap

The GitHub OIDC provider and the roles CI uses to run Terraform (doc 20 D1, doc 19 step 6). The maintainer applies this **once, from their laptop**, with their Identity Center session. Everything else in `infra/` is planned and applied by CI with these roles.

| Role | Who can assume it (`sub` claim) | Permissions |
|---|---|---|
| `plan` | `repo:keithamoss/demsausage:pull_request`, `repo:keithamoss/demsausage:ref:refs/heads/staging`, `repo:keithamoss/demsausage:ref:refs/heads/production` (fork PRs get no token) | `ReadOnlyAccess`; read all state; write `*.tflock`; **denied** `s3:GetObject` and `s3:GetObjectVersion` on `demsausage-logs-*` buckets and on the state files that hold the origin header (`cloudflare/`, `envs/staging/` and `envs/production/terraform.tfstate`; those roots are planned under their environments, D3), `cloudfront:GetFunction` (the function code holds it too), and `cloudtrail:LookupEvents`; denied outside `ap-southeast-2` and `us-east-1` |
| `apply-staging` | `repo:keithamoss/demsausage:environment:terraform-staging` | `AdministratorAccess`, denied outside `ap-southeast-2` and `us-east-1`, and denied production (`production-guard`, below) |
| `apply-production` | `repo:keithamoss/demsausage:environment:terraform-production` | `AdministratorAccess`, denied outside `ap-southeast-2` and `us-east-1` |
| `site-deploy-staging` | `repo:keithamoss/demsausage:environment:site-staging` | `s3:ListBucket` on the staging site bucket; `s3:PutObject`, `s3:DeleteObject` on its objects; denied outside `ap-southeast-2` and `us-east-1` |
| `site-deploy-production` | `repo:keithamoss/demsausage:environment:site-production` | The same, on the production site bucket |

Every role also requires the audience `sts.amazonaws.com`.

**`production-guard` on `apply-staging`:** staging and production share one account, so the staging apply role is denied: `s3:*` on `*-production` buckets; writes to `envs/production/` in the state bucket; `cloudfront:*` on distributions tagged `env = production` (and creating or tagging one with it); `iam:*` on `demsausage-publisher-production`, `apply-production`, `site-deploy-production` and its own role, so it can't edit its policies to lift the deny; and `sts:AssumeRole`, creating access keys or login profiles, and creating, retrusting or passing any role except the load test clone's `loadtest-clone` role (D11), which may only be passed to EC2 and only gets `AmazonSSMManagedInstanceCore`, so it can't get round the deny through a new identity (part C's Lambda roles will need a permissions boundary). The production site bucket is denied by name too, whatever `site_buckets.production` is. **A separate production account is the long-term fix.**

Resources here are tagged `project = "demsausage"` and `env = "production"` (doc 19 §7 allows only `staging` or `production`); each role's own `env` tag overrides it.

**One exception to "no long-lived keys" (doc 19):** the VM's and the Pi's publisher IAM users (`demsausage-publisher-production` and `-staging`, `infra/modules/vm_publisher_user`, D4/D8) use access keys. The publishing job runs on the VM, which is neither a person nor CI and can't use GitHub's OIDC. Each key can only write its own environment's data bucket, it's created by hand so it never sits in Terraform state, and it's rotated after NSW or on any suspected leak (`infra/envs/staging/README.md`).

## Conventions the other roots follow
- **State:** one key per root, named after its path under `infra/`: `bootstrap/terraform.tfstate`, `account/terraform.tfstate`, `cloudflare/terraform.tfstate`, `envs/staging/terraform.tfstate`, `envs/production/terraform.tfstate`. Region `ap-southeast-2`, `use_lockfile = true`, and the bucket passed at init with `-backend-config="bucket=..."`.
- **Log buckets:** every bucket holding logs with visitor IPs (CloudTrail, Logpush, CloudFront standard logs) is named `demsausage-logs-...`, so the `plan` role can't read it.

## Apply (once)
**First, create the four environments** (GitHub → Settings → Environments → New environment), each with deployment branches set to **selected branches** as below. The apply and deploy jobs run under them (D3, D7), so each role trusts its environment's subject, not a branch. GitHub creates a missing environment with no branch rule the first time a workflow names it, so without this step a job on any branch could assume the role.

| Environment | Deployment branches | Required reviewer | Role |
|---|---|---|---|
| `terraform-staging` | `staging` only | None | `apply-staging` |
| `terraform-production` | `production` only | The maintainer | `apply-production` |
| `site-staging` | `staging` only | None | `site-deploy-staging` |
| `site-production` | `production` only | The maintainer | `site-deploy-production` |

The Cloudflare edit token can wait for doc 19 §9; it goes in `terraform-staging` (D3).

Needs Terraform 1.10 or later and the AWS CLI. Replace `<bucket>` with the state bucket from doc 19 step 5, `<profile>` with your Identity Center profile, and `<staging site>`/`<production site>` with the site bucket names from D4's module: `demsausage-site-staging` and `demsausage-site-production` ([envs/staging](../envs/staging/README.md)). The roles only matter once D7 deploys.

```sh
aws sso login --profile <profile>
export AWS_PROFILE=<profile>
cd infra/bootstrap

terraform init -backend-config="bucket=<bucket>"

# Only if you already created the OIDC provider by hand (doc 19 step 6):
terraform import -var "state_bucket=<bucket>" \
  -var 'site_buckets={staging="<staging site>",production="<production site>"}' \
  aws_iam_openid_connect_provider.github \
  "arn:aws:iam::$(aws sts get-caller-identity --query Account --output text):oidc-provider/token.actions.githubusercontent.com"

terraform plan -var "state_bucket=<bucket>" \
  -var 'site_buckets={staging="<staging site>",production="<production site>"}' \
  -out bootstrap.tfplan
terraform apply bootstrap.tfplan
terraform output
```

The plan should show only the OIDC provider, the five roles, three policy attachments (`ReadOnlyAccess` on `plan`, `AdministratorAccess` on each apply role) and nine inline policies: `region-lock` on all five roles, `state-and-log-deny` on `plan`, `site-bucket-write` on each site-deploy role, and `production-guard` on `apply-staging`.

Then put the outputs in GitHub (Settings → Secrets and variables → Actions → Variables): `plan_role_arn`, `apply_staging_role_arn` and `apply_production_role_arn` as `PLAN_ROLE_ARN`, `APPLY_STAGING_ROLE_ARN` and `APPLY_PRODUCTION_ROLE_ARN`, and the state bucket as `TF_STATE_BUCKET`, for the Terraform workflow ([infra/README.md](../README.md)); `site_deploy_role_arns` as `SITE_DEPLOY_ROLE_ARN_STAGING` and `SITE_DEPLOY_ROLE_ARN_PRODUCTION`, for D7.

## Check it
Push a branch with a throwaway workflow and open a PR from it (delete both afterwards):

```yaml
on: pull_request
permissions: { id-token: write, contents: read }
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: aws-actions/configure-aws-credentials@v4
        with: { role-to-assume: "arn:aws:iam::<account id>:role/plan", aws-region: ap-southeast-2 }
      - run: aws sts get-caller-identity
      - uses: aws-actions/configure-aws-credentials@v4
        continue-on-error: true
        id: apply
        with: { role-to-assume: "arn:aws:iam::<account id>:role/apply-staging", aws-region: ap-southeast-2 }
      - run: test "${{ steps.apply.outcome }}" = failure
```

The `plan` step prints the assumed role; the `apply-staging` step must fail.
