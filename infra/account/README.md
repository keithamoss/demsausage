# infra/account

Account-wide guard rails and log buckets (doc 20 D2, doc 19 §7). CI applies it on push to `staging` with `apply-staging`, before `cloudflare/` and `envs/staging/` ([infra/README.md](../README.md)).

| What | Resource |
|---|---|
| CloudTrail: management events, every region, log file validation | `aws_cloudtrail.management` into `demsausage-logs-cloudtrail-<account id>` (Block Public Access, versioning, `prevent_destroy`, and a bucket policy denying everyone `s3:DeleteObject*` and `s3:DeleteBucket`, and any request not over TLS) |
| Cloudflare Logpush access logs, kept forever | `demsausage-logs-logpush-<account id>` (Block Public Access, Glacier Instant Retrieval after 90 days, no expiry, `prevent_destroy`); its bucket policy lets Cloudflare's Logpush user `s3:PutObject` and denies any request not over TLS |
| Account-level S3 Block Public Access | `aws_s3_account_public_access_block.this` |
| Default EBS encryption (`ap-southeast-2`) | `aws_ebs_encryption_by_default.this` |
| IAM Access Analyzer, account zone of trust | `aws_accessanalyzer_analyzer.account` |

Both bucket names start with `demsausage-logs-`, so the `plan` role can't read them (infra/bootstrap). The account id in the names keeps them globally unique without committing it.

**Outputs:** `logpush_bucket_name` and `logpush_bucket_arn`, for D6's Logpush job.

New buckets get S3's defaults, SSE-S3 and bucket owner enforced (ACLs off), so neither is restated here. Both suit Logpush: Cloudflare's user can't use KMS keys in this account, and its `bucket-owner-full-control` ACL is accepted with ACLs off.

## Not here
- **Region lock:** every role CI assumes carries it: `apply-staging`, `apply-production`, `plan` and both `site-deploy` roles (`region-lock` inline policy in infra/bootstrap, where the roles are defined: deny outside `ap-southeast-2` and `us-east-1`). An SCP can only be attached from an Organization's management account, so if the account is a member account, the maintainer can add the same deny as an SCP there by hand.
- **The CloudTrail bucket is locked by policy, not Object Lock.** Versioning plus the deny-deletes policy is the chosen approach; Object Lock could be enabled on this versioned bucket later if retention rules are wanted. To remove the bucket deliberately, an admin first deletes or edits its bucket policy (that action isn't denied).
- **Budget and cost anomaly alerts:** hand-made in the console (doc 19 step 4).
- **CloudFront standard-log buckets:** each environment's own, created by `modules/static_site` (D4), also named `demsausage-logs-...`.

## After the first apply
- CloudTrail → Trails: `demsausage-management-events` shows **Logging: on**.
- IAM → Access Analyzer → `demsausage-account`: the Logpush bucket's grant to `arn:aws:iam::391854517948:user/cloudflare-logpush` is an expected finding; archive it. The roles trusting GitHub's OIDC provider (infra/bootstrap) may also be listed as federated access; they're expected too.
