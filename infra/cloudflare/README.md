# infra/cloudflare

The shared Cloudflare root (doc 20 D6; doc 15 §7.4): the rules, Access, Logpush and the records the project adds to the `democracysausage.org` zone, plus the ACM certificates. CI applies it on push to `staging`, after `account/` and before `envs/staging/`, with `apply-staging` and the `terraform-staging` environment ([infra/README.md](../README.md)).

**One zone serves staging and production.** Every merge that changes this root changes production's zone too, so review its plan closely. The zone's existing hand-made records and settings aren't managed here and must never be imported, except as D6's later PRs say (`staging.`, the apex, `www`).

| What | Resource | Scope |
|---|---|---|
| ACM certificates (`us-east-1`), validation records, `aws_acm_certificate_validation` | `aws_acm_certificate.staging`, `.production`, `cloudflare_dns_record.acm_validation` | `staging.`; the apex and `preview.` |
| `staging.` CNAME to staging's CloudFront (`infra/envs/staging`'s `cloudfront_domain_name`), proxied; the hand-made record imported (D6 PR 2) | `cloudflare_dns_record.staging` | |
| `staging-backend.` CNAME to the Pi's tunnel, proxied, no Access | `cloudflare_dns_record.staging_backend` | |
| `preview.` CNAME to production CloudFront, proxied, behind Access (D6 PR 3; removed by PR 5) | `cloudflare_dns_record.preview` | |
| `backend.` A record to the production VM, proxied, no Access (D6 PR 3) | `cloudflare_dns_record.backend` | |
| Cache rule: use Cache-Control if present, bypass if not | `cloudflare_ruleset.cache` | `staging.`, `preview.` |
| Secret origin header `X-Origin-Verify` (`random_password`) | `cloudflare_ruleset.transform` | `staging.`, `preview.` |
| Rate limit: 5 requests per 10 s per IP, then a 10 s block with Cloudflare's default response (a custom response needs Pro), all year | `cloudflare_ruleset.rate_limit` | Every hostname (Free can't filter by host): path equals `/api/0.1/stalls/`, contains `update_and_resubmit`, or equals `/api/0.1/mail/opt_out/` |
| Always Online off | `cloudflare_zone_setting.always_online` | The zone |
| Access: the allowed-emails group (made by hand); the service token on `staging.` only | `cloudflare_zero_trust_access_application.this`, two account-level policies | `staging.`, `staging-admin.`, `preview.` |
| Logpush: HTTP requests, every field, gzipped NDJSON | `cloudflare_logpush_ownership_challenge`, `cloudflare_logpush_job` | To `infra/account`'s Logpush bucket, under `http_requests/` |

**Outputs:** `staging_certificate_arn`, `production_certificate_arn` (D4 PR 2, D8), and `origin_header_name` and `origin_header_value` (sensitive; D5), read by the env roots with `terraform_remote_state`.

The zone has one entry-point ruleset per phase, so each ruleset here owns its phase: the cache rules, the request header transform rules and the rate-limiting rules. Only the rate-limiting phase's existing ruleset is imported (and its hand-made rule replaced); the other two must be empty.

## Inputs
CI sets them from GitHub (infra/README.md). None is committed.

| Variable | GitHub name | Kind |
|---|---|---|
| `zone_id` | `CLOUDFLARE_ZONE_ID` | repository variable |
| `account_id` | `CLOUDFLARE_ACCOUNT_ID` | repository variable |
| `pi_tunnel_id` | `PI_TUNNEL_ID` | repository variable: the tunnel's id (Zero Trust → Networks → Tunnels) |
| `access_service_token_id` | `ACCESS_SERVICE_TOKEN_ID` | repository variable: the hand-made service token's id, not its secret (doc 19 §9) |
| `access_allowed_group_id` | `ACCESS_ALLOWED_GROUP_ID` | repository variable: the id of the hand-made Access group of allowed emails (below), not the emails |
| `logpush_ownership_challenge` | `LOGPUSH_OWNERSHIP_CHALLENGE` | repository variable, set after the first apply (below) |
| `backend_vm_ip` | `BACKEND_VM_IP` | **repository secret**: the production VM's IPv4 address. Sensitive, so plans show `(sensitive value)` |
| `existing_ratelimit_ruleset_id` | `CLOUDFLARE_RATELIMIT_RULESET_ID` | repository variable, only if the zone already has a rate-limiting rule (below) |
| `staging_record_id` | `CLOUDFLARE_STAGING_RECORD_ID` | repository variable: the hand-made `staging.` record's id, for its import (below) |

## Token permissions
What this root needs, for doc 19 §9's two tokens (Read on the plan token, Edit on the apply token):
- Zone (`democracysausage.org` only): Zone, Zone Settings, DNS, Config Rules / Cache Rules, Transform Rules, Zone WAF (rate limiting rules), Logs.
- Account: Access: Apps and Policies (the policies are account-level).
- No Cloudflare Tunnel permission: the tunnel's route isn't managed here (below).
- **Maintainer check, Logs on the plan token:** Cloudflare's Logpush permissions page says reading a Logpush job needs Logs Edit, so once the job exists a Logs Read plan token may fail to refresh it. If the first plan after the apply fails there, either give the plan token Logs Edit (it only runs for this repo's PRs; fork PRs get no secrets) or plan this root under `terraform-staging` with the apply token.

## Before the first merge
1. **Zero Trust is set up** with a team domain and the One-time PIN login method, which the email allowlist uses.
2. **Check the three rule phases** in the dashboard (Rules → Overview).
   - **Rate limiting rules:** production probably has a hand-made one. If so, get the phase's entry-point ruleset id (`GET /zones/{zone_id}/rulesets/phases/http_ratelimit/entrypoint`) and set `CLOUDFLARE_RATELIMIT_RULESET_ID`. Re-run the PR's plan: it imports the ruleset and shows the old rule replaced by this one.
   - **Cache rules and request header transform rules** must have none, or the apply fails creating them. If one exists, decide before merging: delete it, or add it to this root in the PR.
3. **`staging-backend.` doesn't exist yet** (DNS → Records). If it does, delete it just before the merge.
4. **Record the zone's content-rewriting settings** in the PR (Speed → Optimization, SSL/TLS → Edge Certificates, Scrape Shield): Rocket Loader, Email Obfuscation, Automatic HTTPS Rewrites. They must be off for `/data/*` (doc 15 §4.1).

## After the first apply
1. **Certificates:** ACM (`us-east-1`) shows both as **Issued**; the apply waits for it.
2. **Logpush, the second apply:** S3 → `demsausage-logs-logpush-<account id>` → `http_requests/` → the `ownership-challenge-*.txt` file. Download it, copy the token in it into the repository variable `LOGPUSH_OWNERSHIP_CHALLENGE`, then re-run the Terraform workflow's `apply-cloudflare` job (or merge any change to this root). Within a few minutes, gzipped files arrive under `http_requests/{date}/`. The challenge token is valid for a limited time; if the job's creation fails as expired, taint `cloudflare_logpush_ownership_challenge.http_requests` and repeat.
3. **Rate limit:** Security → WAF → Rate limiting rules shows the rule. A burst of more than 5 POSTs in 10 seconds to `https://staging-backend.democracysausage.org/api/0.1/stalls/` gets Cloudflare's default rate-limit block.
4. **Access:** open `https://staging.democracysausage.org` in a private window: the Access login appears. `staging-backend.` doesn't ask.
5. **Selenium through Access (round 158; A24 uses this):**
   ```sh
   curl -si https://staging.democracysausage.org/ \
     -H "CF-Access-Client-Id: $ID" -H "CF-Access-Client-Secret: $SECRET" | grep -i '^set-cookie: CF_Authorization'
   ```
   It should print the cookie. Then check that a browser session carrying that cookie loads the site and its `/data/` files. Record the result in the PR. If no cookie comes back, add an Access bypass for the Pi's egress address, only if it's stable.
6. **Direct hits:** once D5 is live, a request to staging's `*.cloudfront.net` name without Cloudflare gets 403.

## The `staging.` flip (D6 PR 2, the timed rehearsal)
Merged only at the rehearsal in the week of 4 January (D12), as the rehearsal of the apex flip (D6 PR 4). Until then `staging.` points at the Pi. `infra/envs/staging` must have applied with its alias (D4 PR 2) first: CloudFront rejects a `Host` it doesn't list.

1. **Get the record's id** (ids aren't secret): `curl -s -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records?name=staging.democracysausage.org" | jq -r '.result[] | .id, .type, .content'`. Set the repository variable `CLOUDFLARE_STAGING_RECORD_ID`, then re-run the PR's plan. It shows `cloudflare_dns_record.staging` imported and updated in place (its content and comment). If there's more than one record for the name (say an `AAAA` too), delete the others by hand first.
2. **If the plan shows a replace** instead (for example from a type change), expect a gap of seconds between the delete and the create. Alternatively, leave the variable empty and delete the hand-made record in the dashboard just before the merge; the gap is then the time from the delete to the apply.
3. **Merge into `staging` and time it:** note the merge time, the `apply-cloudflare` job's start and end, and when `https://staging.democracysausage.org/` first serves the new site (through Access). Record them in the rehearsal notes (D12).
4. **Check:** the page loads after the Access login, and its responses carry CloudFront's `x-amz-cf-id` header. The import block does nothing once the record is in state, so the variable can stay set.

## The switchover window, step 3: `preview.` and `backend.` (D6 PR 3)
This PR reads `infra/envs/production`'s state for the CloudFront domain, so **it can't plan until the release has applied production** (doc 20 §5.2, step 1). Its CI plan fails with a missing-state error until then; that's expected.

Before the window:
1. Set the repository secret `BACKEND_VM_IP` to the VM's IPv4 address.
2. Land this PR's two `TF_VAR_backend_vm_ip` lines in `.github/workflows/terraform.yml` on `staging` ahead of the window, in a small PR of their own. Other roots ignore the variable, so it changes nothing; but a workflow change makes CI apply **every** staging-side root, which mustn't happen inside the window. Once it's on `staging`, this PR's merge touches only `infra/cloudflare/`.
3. Check DNS → Records has no `preview` or `backend` record. If one exists, delete it just before the merge.

In the window, after step 1's production apply has finished:
1. Re-run the PR's Terraform plan. It should show only `cloudflare_dns_record.preview` and `cloudflare_dns_record.backend` to add (2 to add, 0 to change, 0 to destroy).
2. Merge into `staging`; `apply-cloudflare` creates both.
3. Check: `https://preview.democracysausage.org` shows the Access login, then the new site; once step 2 has reloaded nginx with `backend_server.conf` (`nginx -T` lists its `backend.` HTTPS server block), `curl -s -o /dev/null -w '%{http_code}\n' https://backend.democracysausage.org/` prints `404`: that block's answer for everything outside the write routes. A 200 or a redirect means nginx's default server answered, so the block isn't loaded; a 52x means Cloudflare can't reach the VM. After step 6, `https://backend.democracysausage.org/api/0.1/health/` returns `{"ok": true}`; step 7 checks the writes.

## Runbook: the Pi's tunnel route for `staging-backend.`
Inputs §10 (remote or local tunnel) is unanswered, so Terraform adds only the CNAME.
- **Locally managed** (a config file on the Pi): add an ingress rule above the catch-all in `cloudflared`'s `config.yml`, pointing `staging-backend.democracysausage.org` at the nginx service that serves `backend_server.conf` (A23), then restart `cloudflared`.
- **Remotely managed** (dashboard): Zero Trust → Networks → Tunnels → the Pi's tunnel → Public hostnames → add `staging-backend` on `democracysausage.org` with the same service. Moving that into Terraform later means importing the tunnel's whole configuration first, so its other routes aren't dropped.

## Runbook: rotating the secret origin header
It guards against cache bypass and cost, not data, so it isn't rotated on a schedule (round 150). If it leaks: `terraform apply -replace=random_password.origin_header` here, then apply each env root (`infra/envs/staging`, and `infra/envs/production` once it exists) by hand so the CloudFront Function picks up the new value. CI applies only the roots a push changes, so it won't re-apply them: until they are applied, CloudFront returns 403 for every request.

## The Access email allowlist (by hand)
The allowed emails are personal data, so they're kept out of Terraform and its state:
1. Zero Trust → Access → Access groups → **Add a group**, named `demsausage allowed emails`, with an **Emails** include rule listing each address.
2. Copy the group's id (on its page, or in the URL) into the repository variable `ACCESS_ALLOWED_GROUP_ID`.
3. Add or remove people in that group from then on; no apply is needed. The policy here only references the group.
