# 19. New AWS account: setup checklist

Status: for the maintainer to work through **this week** (round 115). It covers only the steps that need your root login, console or billing. Everything after step 6 is Terraform, built by an agent in parallel with part A.

Decisions this follows (doc 15):
- a new account in Sydney (`ap-southeast-2`), with staging and production in the same account as separate, prefixed stacks (rounds 47, 76);
- Terraform for AWS and Cloudflare (round 76);
- GitHub OIDC scoped by GitHub environment: the apply and site-deploy roles trust only their environment (`terraform-staging`, `terraform-production`, `site-staging`, `site-production`), each limited to its branch; the `plan` role trusts PRs plus the `staging` and `production` refs (round 59);
- no long-lived keys for people or CI;
- a budget of US$20 a month plus a cost-anomaly alert (round 112);
- CloudTrail and a region lock (round 76).

Tick each step as you go. **Don't paste any key, password or account email into chat or the repo.**

## 1. Create the account
- [ ] **If you already have an AWS Organization** (for example with Mapa's account): create the new member account from the management account (Organizations → Add an AWS account). Use a dedicated email alias, such as an alias of your usual address, which you control.
- [ ] **Otherwise:** sign up standalone at aws.amazon.com with that alias. Choose the Basic (free) support plan.
- [ ] Name it something like `democracy-sausage`.

## 2. Lock down root
- [ ] Sign in as root and set a strong unique password in your password manager.
- [ ] Add MFA to root. A hardware key or passkey is best; add two if you can.
- [ ] Make sure root has no access keys (IAM → Security credentials).
- [ ] Set the account's alternate contacts (billing, operations, security) to addresses you read.
- [ ] For a member account: turn on centralised root access management in the management account (IAM → Root access management), if available, so the member account's root credentials can be removed.

## 3. Your day-to-day login
- [ ] **Preferred:** IAM Identity Center in `ap-southeast-2`. Create your user with MFA and a permission set (`AdministratorAccess` to start), and assign it to the account.
- [ ] **Alternative, standalone and simpler:** one IAM user for you, with console access, MFA enforced, and no access keys.
- [ ] From now on, use this login, never root.

## 4. Billing guardrails
- [ ] Billing → Budgets: a **US$20 monthly cost budget**, emailing you at 50%, 80% and 100% of actual spend and at 100% of forecast.
- [ ] Billing → Cost Anomaly Detection: a monitor on AWS services, with a **daily** email alert above about US$5.
- [ ] Billing preferences: turn on free tier usage alerts.
- [ ] Billing → Cost allocation tags: activate `project` and `env` once Terraform has tagged something. Note it as a reminder for now.

## 5. Terraform state bucket (one-off, by hand)
It's created by hand because Terraform can't create the bucket that holds its own state.
- [ ] In `ap-southeast-2`, create an S3 bucket, for example `demsausage-tfstate-<random suffix>`, with:
  - Block Public Access all on;
  - versioning on;
  - default encryption SSE-S3;
  - object ownership "bucket owner enforced".
- [ ] Add a lifecycle rule: expire noncurrent versions after 90 days.
- [ ] Locking: Terraform 1.10+ supports S3-native locking (`use_lockfile = true`), so no DynamoDB table is needed.
- [ ] Note the bucket name. It isn't secret; it goes in the Terraform backend config.

## 6. GitHub OIDC provider and the bootstrap role (one-off)
CI needs a role before it can run Terraform. This one role is made by hand (or by a local `terraform apply` run once with your Identity Center login), and the agent takes it from there.
- [ ] IAM → Identity providers → add the OpenID Connect provider `https://token.actions.githubusercontent.com`, audience `sts.amazonaws.com`.
- [ ] **Recommended:** let the agent write a small `infra/bootstrap/` Terraform that you apply once from your laptop with your Identity Center session. It creates:
  - the OIDC provider (if not done above);
  - a `plan` role that PRs in `keithamoss/demsausage` and pushes to `staging` and `production` can assume, read-only plus state access;
  - `apply-staging` and `apply-production` roles trusted only from the GitHub environments `terraform-staging` and `terraform-production` (`repo:keithamoss/demsausage:environment:terraform-staging`, and the same for production). The apply jobs run under these environments, so their OIDC subject is the environment, not the branch. Each environment allows only its branch and the production one needs the maintainer's approval, so create them before applying (`infra/bootstrap/README.md`);
  - the per-environment **site-deploy** roles for D7, trusted only from the `site-staging` and `site-production` environments, each writing only its site bucket;
  - the `plan` role is read-only, with an explicit deny on `s3:GetObject` and `s3:GetObjectVersion` for the Logpush, CloudFront log and CloudTrail buckets and on `cloudtrail:LookupEvents`, so PR plans can't read logs (they hold visitor IPs).

  Then nothing else is clicked by hand, except the VM's and the Pi's publisher access keys. They are the one exception to "no long-lived keys": the publishing job runs on the VM and can't use GitHub's OIDC, so each environment has a publisher IAM user that can only write its own data bucket, with a key created by hand (`infra/bootstrap/README.md`, D4/D8).

## 7. Account-wide settings (Terraform from here, listed so you know)
The agent's first Terraform PR covers:
- a CloudTrail trail for management events (all regions) into a versioned S3 bucket whose policy denies deletes;
- the access-log bucket for Cloudflare Logpush, kept forever, with a bucket policy letting Cloudflare's Logpush principal write (Access Analyzer will flag it; that's expected);
- a region lock: a deny on every role CI assumes (`plan`, both `apply` roles and both `site-deploy` roles), allowing `ap-southeast-2` plus `us-east-1` (for CloudFront certificates and global services). If the account is in an Organization, you can add the same deny as an SCP by hand from the management account;
- S3 Block Public Access at account level;
- default EBS encryption (no EC2 planned, but cheap insurance);
- IAM Access Analyzer;
- tags `project=demsausage` and `env=staging|production|shared` on everything; account-wide resources (the OIDC provider, CloudTrail, the state bucket and the CI roles) use `env=shared`.

## 8. Send back
- The account id. It isn't secret, but keep it out of public issues if you prefer.
- Whether you used Organizations or standalone, and Identity Center or an IAM user.
- The state bucket name.
- That root MFA is done and the budget and anomaly alerts are set.

## 9. Cloudflare (week of 14 December)
Terraform uses two custom API tokens (doc 15 round 152). Create them in the **week of 14 December**, so the shared Cloudflare root (D6) can plan and apply from the start of the holiday block. Use the Cloudflare dashboard (My Profile → API Tokens → Create Token → Custom token). Never put either in the repo or chat.
- [ ] **Plan token (read only):** Zone Read, Zone Settings Read, DNS Read, Zone WAF / rulesets Read (cache, transform, rate limiting, redirect), Logs Read, Access: Apps and Policies Read (account level too, if Access is managed there), and Cloudflare Tunnel Read if the Pi's tunnel is remotely managed. Zone resources: only `democracysausage.org`. Save it as the GitHub **repository secret** `CLOUDFLARE_API_TOKEN_PLAN`.
- [ ] **Apply token (edit):** the same permissions at Edit level, plus Account: Access edit if Access is managed at account level, and Cloudflare Tunnel Edit if the Pi's tunnel is remotely managed (D6 adds the `staging-backend.` route). Same zone only. Save it as the **environment secret** `CLOUDFLARE_API_TOKEN` in the **`terraform-staging`** environment (created in step 6, deployment branches `staging` only), whose job applies `infra/cloudflare`.
- [ ] Optionally set an expiry on both, with a calendar reminder to replace them.
- [ ] **Access service token** (Zero Trust → Access → Service credentials): one for automated tests on staging, used by the Selenium screenshot job and the load test. Create it by hand so its secret never sits in Terraform state; Terraform's Access policy refers to it by id. Put the id and secret in the Pi's secrets env file. Leave **strict service token authentication** off: with it on, Access doesn't return the `CF_Authorization` cookie the screenshot job relies on.
- [ ] **The Pi's tunnel:** check whether it's remotely managed (dashboard) or locally managed (a config file on the Pi): Zero Trust → Networks → Tunnels (inputs file §10).

The agent's Terraform PR lists the exact permissions it ends up needing. Adjust the tokens to match.
