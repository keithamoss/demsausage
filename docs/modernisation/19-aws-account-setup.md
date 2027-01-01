# 19. AWS account: setup checklist

Status: for the maintainer to work through **this week** (round 115). It covers only the steps that need your root login, console or billing. Everything after step 6 is Terraform, built by an agent in parallel with part A.

Decisions this follows (doc 15):
- one account, in Sydney (`ap-southeast-2`), with staging and production in the same account as separate, prefixed stacks (rounds 47, 76);
- Terraform for AWS and Cloudflare (round 76);
- GitHub OIDC scoped by GitHub environment: the apply and site-deploy roles trust only their environment (`terraform-staging`, `terraform-production`, `site-staging`, `site-production`), each limited to its branch; the `plan` role trusts PRs plus the `staging` and `production` refs (round 59);
- no long-lived keys for people or CI;
- a budget of US$20 a month plus a cost-anomaly alert (round 112);
- CloudTrail and a region lock (round 76).

Tick each step as you go. **Don't paste any key, password or account email into chat or the repo.**

## 1. Take stock of the existing account
The maintainer already has a personal AWS account for this project, with a few old S3 buckets in it. Everything is built in it, after a clean-up, and it becomes the only account in a new AWS Organization (2027-01-01). The live database server isn't in this account. The steps below replace the original "create a new account".

- [ ] Sign in, open **CloudShell** (the terminal icon in the console's top bar) with the region set to Sydney, and run this. It only reads, and prints names and settings, no keys or file contents:

```
echo "== Buckets"; for b in $(aws s3api list-buckets --query 'Buckets[].Name' --output text); do
  pub=$(aws s3api get-bucket-policy-status --bucket "$b" --query PolicyStatus.IsPublic --output text 2>/dev/null || echo no-policy)
  acl=$(aws s3api get-bucket-acl --bucket "$b" --query "length(Grants[?contains(Grantee.URI || '', 'AllUsers')])" --output text 2>/dev/null)
  web=$(aws s3api get-bucket-website --bucket "$b" >/dev/null 2>&1 && echo yes || echo no)
  n=$(timeout 60 aws s3 ls "s3://$b" --recursive --summarize --human-readable 2>/dev/null | tail -2 | tr -s ' \n' ' ')
  echo "$b | public policy: $pub | public grants: $acl | website: $web |$n"; done
echo "== Root MFA and keys"; aws iam get-account-summary --query 'SummaryMap.{RootMFA:AccountMFAEnabled,RootKeys:AccountAccessKeysPresent}'
echo "== IAM users, and active keys"; for u in $(aws iam list-users --query 'Users[].UserName' --output text); do
  echo "$u | active keys: $(aws iam list-access-keys --user-name "$u" --query "length(AccessKeyMetadata[?Status=='Active'])") | MFA devices: $(aws iam list-mfa-devices --user-name "$u" --query 'length(MFADevices)')"; done
echo "== Roles"; aws iam list-roles --query "Roles[?!starts_with(Path, '/aws-service-role/')].RoleName" --output text
echo "== GitHub login provider"; aws iam list-open-id-connect-providers --query 'length(OpenIDConnectProviderList)'
echo "== Trails"; aws cloudtrail describe-trails --query 'trailList[].[Name,HomeRegion,IsMultiRegionTrail]' --output text
echo "== CloudFront"; aws cloudfront list-distributions --query 'DistributionList.Items[].[DomainName,Enabled,Comment]' --output text
echo "== Servers in Sydney"; aws ec2 describe-instances --region ap-southeast-2 --query 'Reservations[].Instances[].[InstanceType,State.Name]' --output text
echo "== Budgets"; aws budgets describe-budgets --account-id "$(aws sts get-caller-identity --query Account --output text)" --query 'Budgets[].BudgetName' --output text
echo "== Cost by service, last 30 days (US$)"; aws ce get-cost-and-usage --time-period Start=$(date -d '30 days ago' +%F),End=$(date +%F) --granularity MONTHLY --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE --query 'ResultsByTime[].Groups[].[Keys[0],Metrics.UnblendedCost.Amount]' --output text
```

(The last command costs US$0.01, which is what AWS charges for a cost lookup. Skip it if you'd rather look at Billing → Bills.)

- [ ] For each old bucket, decide: delete it, or keep it. Look before deleting. What matters here:
  - **Public buckets stop being public.** Our Terraform turns on Block Public Access for the whole account (§7), so anything still linking to a file in an old public bucket breaks.
  - **Pull request checks can't read old buckets' files.** The `plan` role is limited to the Terraform state bucket (#4727). It can still see bucket names and settings.
- [ ] Delete or deactivate old IAM users and access keys nothing uses.
- [ ] If there's already a CloudTrail trail, note it: the first copy of management events is free, and a second one isn't.

## 2. Lock down root
- [ ] Sign in as root and set a strong unique password in your password manager.
- [ ] Add MFA to root. A hardware key or passkey is best; add two if you can.
- [ ] Make sure root has no access keys (IAM → Security credentials).
- [ ] Set the account's alternate contacts (billing, operations, security) to addresses you read.

## 3. Your day-to-day login
Do this after steps 1 and 2.
- [ ] With the region set to Sydney, open **IAM Identity Center** and choose **Enable**, then the option that sets it up **with AWS Organizations**. That creates the Organization, with this account as its management account. Both are free. (The other option, an account instance, can't give access to AWS accounts.)
- [ ] AWS may send a verification email to the account's address. Confirm it.
- [ ] In Identity Center, create your user with MFA, and a permission set with `AdministratorAccess`. Assign both to this account.
- [ ] Sign in through the AWS access portal address it gives you, and bookmark it. For the command line, run `aws configure sso` once, then `aws sso login`.
- [ ] Once that works, delete your old IAM user, or at least its access keys, if nothing else uses them.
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
- a region lock: a deny on every role CI assumes (`plan`, both `apply` roles and both `site-deploy` roles), allowing `ap-southeast-2` plus `us-east-1` (for CloudFront certificates and global services). An SCP can't do this here: they don't apply to an Organization's management account, which this is;
- S3 Block Public Access at account level;
- default EBS encryption (no EC2 planned, but cheap insurance);
- IAM Access Analyzer;
- tags `project=demsausage` and `env=staging|production|shared` on everything; account-wide resources (the OIDC provider, CloudTrail, the state bucket and the CI roles) use `env=shared`.

## 8. Send back
- The account id. It isn't secret, but keep it out of public issues if you prefer.
- That the Organization and your Identity Center login work.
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
