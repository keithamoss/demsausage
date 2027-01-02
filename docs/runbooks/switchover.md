# Switchover

Move the public site from Django on the VM to the static site on S3 and CloudFront, in one weekend window (doc 15 §9.4; doc 20 §5, D12). The maintainer runs it; a Claude session can follow along and keep the notes.

- **When:** Saturday 30 January 2027 after lunch; Sunday is spare. Saturday 16 January instead, only if the rehearsal is clean by Wednesday 13 January.
- **Rehearsed** on staging on 11-13 January ([below](#the-rehearsal-on-staging)), timed, and this runbook fixed from what broke.
- **Decided before the window:** [go/no-go, part 1](#gono-go-part-1-by-the-friday-before), by the Friday before.
- No announcement, no maintenance page. Brief downtime is fine (round 75).

**Contents:** [the rehearsal](#the-rehearsal-on-staging) · [go/no-go part 1](#gono-go-part-1-by-the-friday-before) · [the window](#the-window) · [rollback before the flip](#rollback-before-the-flip) · [after the window](#after-the-window)

Related runbooks: [publishing](publishing.md), [the `backend.` host](backend-host.md), [staging refresh](staging-refresh.md); the Terraform roots' READMEs ([`infra/cloudflare`](../../infra/cloudflare/README.md), [`infra/envs/production`](../../infra/envs/production/README.md)).

## Conventions

On a server, work from the stack's folder and set these once per shell, from the service names in the stack's compose file (`keithamoss/digitalocean-stack`):

```
cd /apps/digitalocean-stack
DJANGO=<django service>              # gunicorn and the RQ worker, under supervisord
APP="<django service> <any other service on the Django image, such as cron>"
NGINX=<nginx service>
```

- A **one-off container** on the Django image is `docker compose run --rm --no-deps --entrypoint django-admin $DJANGO <command>`. The `--entrypoint` skips the image's entrypoint, which would start cron in the container.
- Secrets go in `secrets/sausage-web.env` on the server and nowhere else: never in the repo, an issue, a PR or a chat. This runbook names settings, never values.
- Run `set -o pipefail` in each shell first, so a command piped into `tee` keeps its own exit code.
- Don't run `docker image prune` until the window is over: the rollback needs the old images.

---

## The rehearsal (on staging)

**11-13 January.** Staging already runs the new code, so the rehearsal is the staging flip itself, run the way production's window will be (round 158; doc 20 D12). Record each time in the [notes](#rehearsal-notes).

**Ready when:**
- A16 merged into `staging`; A25, #4756 and #4797 approved but not merged.
- D4 PR 2 (#4747) merged and `infra/envs/staging` applied with its alias (`staging.` on staging's CloudFront, with the staging certificate). D6 PR 2 (#4752) reads `envs/staging`'s state, so its plan needs this first.
- D6 PR 2's workflow line (`CLOUDFLARE_STAGING_RECORD_ID`) landed on `staging` before the rehearsal: any change to `terraform.yml` applies every staging-side root.
- The hand-made `staging.` record's id in `CLOUDFLARE_STAGING_RECORD_ID` (`GET /zones/$ZONE_ID/dns_records?name=staging.democracysausage.org`), and any other record on that name (such as an `AAAA`) deleted. Or leave the variable empty and delete the record by hand just before the merge.
- D6 PR 2 (the `staging.` record → staging CloudFront) open, with its plan re-run and reviewed: it shows only that record, imported and updated in place (a replace means a gap of seconds) ([`infra/cloudflare` README](../../infra/cloudflare/README.md#the-staging-flip-d6-pr-2-the-timed-rehearsal)).
- Staging's `PUBLISH_SINK=s3`, its bucket and key set on the Pi (`infra/envs/staging/README.md`), and `PUBLISH_TO_SINK=true` until A25.

### 1. Refresh staging from production and migrate

[staging-refresh.md](staging-refresh.md) steps 0 to 2 (not step 3: the backfill below replaces it). Time it. The app stays stopped into step 2.

### 2. Backfill, timed, then the diff

On the Pi:

1. **The publish worker stays stopped** from the refresh. Two publishers at once can undo each other's writes ([publishing.md](publishing.md#backfill-the-switchover)). The RQ worker runs under supervisord inside the Django container (`django/supervisord.conf`), which has no `supervisorctl` socket, so the whole container stays down (staging can be down for this).
2. **Backfill to staging's bucket**, timed, keeping the output:
   ```
   time docker compose run --rm --no-deps --entrypoint django-admin $DJANGO \
     backfill --sink s3 --force --json | tee logs/backfill-rehearsal.jsonl
   ```
   The output holds election ids, names and timings, no personal data.
3. **Start the app again:** `docker compose up -d $APP`.
4. **Read the times** from the last line (the `backfill` summary): the total, and each election's time. In each election's `publish` line, `timings` shows query, build, upload, flip and prune; note the slowest stage. Note the federal 2025 election's `total` separately: it's the largest publish.

**T_backfill for production** (doc 20 §5.3): treat the Pi's total as the upper bound; the VM has more CPU and uploads from a data centre. If it's over 60 minutes, raise it at go/no-go: parallel elections in the backfill, the stats moved to after the flip, or an earlier start.

### 3. Merge A25, and clean up the Pi's nginx first

1. Merge A25 into `staging`, then the architecture docs (#4756), then the polling place search (#4797). `staging_cicd.yml` builds the new Django image (it builds no nginx image), and #4797 also changes staging's CloudFront. **After each merge, wait for both of its `staging_cicd.yml` runs to finish green before merging the next one:** they all write the same `latest-staging` image, so a slower, older run can overwrite a newer one. After #4797, wait for its `apply-staging` too, then pull.
2. Restart the Django-image containers on it:
   ```
   docker compose pull $APP
   docker compose up -d --no-deps $APP
   ```
3. **Remove the Pi's public server blocks** (the ones with `include /etc/nginx/django_memcached.conf`), as window step 10 does on the VM. Keep the admin and `staging-backend.` blocks. **Replace the `staging-backend.` block with #4797's version**, or `search/` is a 404 there; fix the certificate paths in it if they differ:
   ```
   curl -fsSL -o <server block folder>/backend_server.conf \
     https://raw.githubusercontent.com/keithamoss/demsausage/staging/nginx-prod/nginx/backend_server.conf
   docker compose exec $NGINX nginx -t
   docker compose exec $NGINX nginx -s reload
   ```
4. Stop and remove memcached (and its service in the stack's compose file); drop `MEMCACHED_LOCATION` and `PUBLISH_TO_SINK` from the env file ([publishing.md](publishing.md#the-switchover-clean-up-a25)).
5. **Republish, timed, as window step 6 will.** Wait for the queue to be empty first ([why](staging-refresh.md#3-republish-every-election)), then:
   ```
   time docker compose exec $DJANGO django-admin republish_all --force
   docker compose exec $DJANGO django-admin publish_status
   ```
   Repeat `publish_status` until the republish has finished (the rule in [staging-refresh.md](staging-refresh.md#3-republish-every-election)); record the time from the command to that point.

`staging.` is down from here until step 4. The Pi's nginx image doesn't change, so production's new nginx image isn't tested here: that check is a [go/no-go item](#gono-go-part-1-by-the-friday-before).

### 4. The `staging.` flip, timed

Merge D6 PR 2 into `staging`. Record four times: the merge, `apply-cloudflare`'s start and end, and the first response from the new site through Access. They're the estimate for window step 9.

```
curl -sI https://staging.democracysausage.org/ \
  -H "CF-Access-Client-Id: $CF_ACCESS_CLIENT_ID" -H "CF-Access-Client-Secret: $CF_ACCESS_CLIENT_SECRET" \
  | grep -i '^HTTP\|^x-amz-cf-id'    # 200 with x-amz-cf-id: served by CloudFront
```

(The service token's values come from your shell's environment, never typed into a file.) Then redraw the map images from the new site, as window step 9 does: `docker compose exec $DJANGO django-admin republish_all --force`. If the plan showed a replace, expect a few seconds with no record.

**Rollback: don't revert D6 PR 2.** The record is in Terraform's state, so a revert destroys it. Instead, in the Cloudflare dashboard edit `staging.` back to the CNAME to the Pi's tunnel, then run `terraform state rm cloudflare_dns_record.staging` in `infra/cloudflare` (from your laptop, with the state bucket) and fix the config forward.

### 5. The checks after, on `staging.`

The same as [window step 11](#11-checks-after), with these differences: use `staging.`, `staging-backend.` and `staging-admin.`; open the site in a browser logged in through Access; for curl, send the service token's headers (`CF-Access-Client-Id`, `CF-Access-Client-Secret`) from your shell's environment, never typed into a file. There's no `www` redirect and no Cronitor check on staging. The `search/` check, in full:

```
curl -s -w '\n%{http_code}\n' 'https://staging.democracysausage.org/api/0.1/polling_places/search/?election_id=<a public id>&polling_place_names=<two names, comma-separated, URL-encoded>' \
  -H "CF-Access-Client-Id: $CF_ACCESS_CLIENT_ID" -H "CF-Access-Client-Secret: $CF_ACCESS_CLIENT_SECRET"   # 200, with both booths
```

**Send it again with a long list** (about 100 names from one election, roughly 3,000 characters), so the whole path is tested with a longer address than any electorate needs.

**And once as if from behind a proxy**, by adding this to the first command. It should still be a 200 with both booths; a Cloudflare error 1000 means the CloudFront Function isn't dropping the header. (The addresses are documentation examples. Keep the value under 100 characters, or Cloudflare refuses it on the first pass.)

```
-H 'X-Forwarded-For: 2001:db8:aaaa:bbbb:cccc:dddd:eeee:ffff, 2001:db8:aaaa:bbbb:cccc:dddd:eeee:fffe, 203.0.113.10'
```

**The full write flow, staging only:** in `staging-admin.`, make a test election with a future polling day public (not hidden, `is_test` off) for a few minutes, so the site lists it. Submit a stall to it on `staging.` with an obvious test name and an allowlisted email, open its edit link from the email and change something, follow an opt-out link. Then delete the stall and hide or delete the election again.

Then D9 and D10 run on the flipped staging.

### Rehearsal notes

Fill this in at the rehearsal and copy the times into doc 20 §5.2 (replacing the estimates).

| Step | Time | Notes (what broke, what changed in this runbook) |
|---|---|---|
| 1. Refresh and migrate | | |
| 2. Backfill total (T_backfill upper bound) | | slowest stage: |
| 2. Federal 2025 publish | | |
| 3. A25 and the Pi's nginx | | |
| 3.5 `republish_all --force` until `publish_status` is clean (window step 6) | | |
| 4. `staging.` flip, merge to first good response | | |
| 5. Checks after | | |

---

## Go/no-go, part 1 (by the Friday before)

Every item ticked, on staging, before the window starts (doc 15 §9.4; doc 20 §2). Each has its check.

- [ ] **The rehearsal done and timed; this runbook fixed; T_backfill estimated.** Check: the [rehearsal notes](#rehearsal-notes) are complete, and doc 20 §5.2 has the rehearsal's times.
- [ ] **The federal publish timed on staging.** Check: the federal 2025 line from rehearsal step 2 is in the notes.
- [ ] **D9's staging checks and D10's basic load test done.** Check: both issues closed with their results.
- [ ] **D8's production plan reviewed; the production certificate issued (D6).** Check: D8's plan on its PR shows only the buckets, CloudFront and the publisher user; ACM (`us-east-1`) shows the `democracysausage.org` + `preview.` certificate as **Issued**.
- [ ] **D5 merged before the release, and attached in production.** Check: `infra/envs/production/main.tf` on `staging` has `module "function"` and `function_arn = module.function.arn`.
- [ ] **D6 PR 1 applied before staging planned D5.** D5's staging root reads the secret header from `infra/cloudflare`'s state. Check: `apply-cloudflare` had applied before D5 merged, and staging's `*.cloudfront.net` name returns 403 without the header (`infra/envs/staging/README.md`).
- [ ] **The site deploy ready for production.** The deploy can run before the production bucket exists ([window step 1](#1-release) approves it afterwards). Check: D1 applied with `site_buckets` including `demsausage-site-production`; repository variables `SITE_BUCKET_PRODUCTION` and `SITE_DEPLOY_ROLE_ARN_PRODUCTION` and the secret `SAUSAGE_PUBLIC_REDESIGN_FRONTEND_PRODUCTION_ENV` set (D7's first step fails without them).
- [ ] **Production site deploys wait for you.** Check, in GitHub → Settings → Environments → `site-production`: you're a required reviewer, **Prevent self-review** is off (otherwise you can't approve your own merge), and only the `production` branch can deploy.
- [ ] **Logpush delivering to the log bucket (D6).** Check: S3 → the Logpush bucket → `http_requests/` has a folder for today with gzipped files.
- [ ] **Admin working on its host, with the Mailgun webhook repointed there (round 63).** After the flip the apex no longer reaches Django. Check: on `staging-admin.` after the rehearsal's flip, log in, triage a test stall and see its publish in `publish_status`; Mailgun's webhook URL is on `admin.`, and Mailgun's log shows a test email's delivery event answered with a 200.
- [ ] **A real-device check of the flipped staging site** through a device cloud: iOS Safari and an older Android at least. Check: the notes name the devices and what was checked.
- [ ] **The privacy wording approved (B13).** Check: your approval is recorded on B13's PR, and it's merged into `staging`.
- [ ] **The window prep done (doc 20 §4.1).** Check each:
  - the production env changes drafted on your laptop, never in the repo ([step 2](#2-vm-prep)'s list);
  - the VM's certificate covers `backend.` ([backend-host.md](backend-host.md#1-check-the-certificate-covers-the-host) step 1, run on the VM);
  - the image record works: run [step 2](#2-vm-prep)'s first command on the VM and check it prints an image id for every container;
  - the DNS prep for steps 3 and 9 (D6 PRs 3 and 4, [`infra/cloudflare` README](../../infra/cloudflare/README.md#the-switchover-window-step-3-preview-and-backend-d6-pr-3)):
    - the PRs' workflow lines (`TF_VAR_backend_vm_ip`, `TF_VAR_apex_record_id`, `TF_VAR_www_record_id`) landed on `staging` in a small PR of their own. Any change to `terraform.yml` applies every staging-side root, which mustn't happen inside the window;
    - the repository secret `BACKEND_VM_IP` set (never written anywhere else);
    - no hand-made `preview.` or `backend.` record, or a note to delete it just before step 3;
    - the apex and `www` record ids in `CLOUDFLARE_APEX_RECORD_ID` and `CLOUDFLARE_WWW_RECORD_ID`, and any extra `A`/`AAAA`/`CNAME` on either name deleted (leave `MX` and `TXT` alone);
    - Redirect Rules empty, and any hand-made `www` forwarding Page Rule noted, to delete at step 9.
- [ ] **Production's new nginx config tested against the VM's server blocks**, so step 10 isn't untested. Check: on the VM, copy the server blocks except the public ones (with `include /etc/nginx/django_memcached.conf`) into a scratch folder, then run the Dockerfile's base image with `staging`'s `nginx-prod/nginx` and those blocks, on the stack's network so upstream names resolve:
  ```
  git clone --depth 1 -b staging https://github.com/keithamoss/demsausage /tmp/ds
  cp -r /tmp/ds/nginx-prod/nginx /tmp/nginx-test
  cp <server blocks to keep> /tmp/nginx-test/conf.d/
  image=$(awk '/^FROM/ {print $2; exit}' /tmp/ds/nginx-prod/Dockerfile)
  docker run --rm --network <the stack's network> \
    -v /tmp/nginx-test:/etc/nginx:ro -v "$PWD/keys:/app/keys:ro" "$image" nginx -t
  rm -rf /tmp/ds /tmp/nginx-test
  ```
  (`docker network ls` names the network; mount the blocks where the running container has them if they live outside `conf.d`: `docker inspect --format '{{json .Mounts}}' <nginx container>`.)
- [ ] **The rollback works: the release's migrations only add.** Check, on your laptop:
  ```
  git fetch origin production staging
  git diff --name-status origin/production origin/staging -- django/demsausage/app/migrations/
  ```
  Each new file (`A`) only adds fields or models; modified files (`M`) are formatting only. On the overnight trial that's `0062_elections_publish_state` (A12).
- [ ] **If part C has landed:** the functions' sending path verified and a test email delivered. Check: a submission on the flipped staging sends its confirmation email to an allowlisted test address, and Mailgun's log shows it delivered. If part C hasn't landed, write "n/a" in the notes.

---

## The window

Total about 3.5-4.5 hours plus T_backfill (estimates from doc 20 §5.2, replaced by the rehearsal's). Keep a note of each step's start time.

| # | Step | Estimate | Rehearsal |
|---|---|---|---|
| 1 | Release | 30-45 min | |
| 2 | VM prep (with 3) | 20 min | |
| 3 | D6 PR 3: `preview.`, `backend.` | 10 min | |
| 4 | Backfill | T_backfill | |
| 5 | Spot-check on `preview.` | 30 min | |
| 6 | Restart on the new images, republish | 15 min | |
| 7 | Write checks through `preview.` | 15 min | |
| 8 | Go/no-go, part 2 | 5 min | |
| 9 | DNS flip: D6 PR 4 | 10 min | |
| 10 | VM clean-up | 15 min | |
| 11 | Checks after | 30-45 min | |

**No other merges** into `staging` or `production` during the window, except D6 PRs 3 and 4.

### 1. Release

1. Open the PR from `staging` into `production`. Its checks:
   - `terraform.yml` plans every root the release changes. **Read `envs/production`'s plan** in the job summary: it creates the full D8 stack (two content buckets, the log bucket, OAC, cache policy, CloudFront with the apex and `preview.` aliases, the function, the publisher user) and nothing else.
   - The app checks (`checks.yml`, `nginx_check.yml`).
2. Merge it. The push to `production` starts:
   - **`terraform.yml` → `apply-production`:** once you approve it, applies `infra/envs/production`. Copy `cloudfront_domain_name` from the apply log.
   - **`site_deploy.yml`:** builds the site with production's settings, then waits for your approval. **Approve it only once `apply-production` is green,** as that creates the bucket. It then uploads the site to `demsausage-site-production`.
   - **`prod_cicd.yml`** (runs on the PR's close): builds and pushes the Django, nginx and rq-dashboard images tagged `production-<sha>` and `latest-production`. Nothing is deployed: the VM keeps running the old containers. **Step 4 pulls these images, so wait for this run to finish green first.** (It also runs if a PR into `production` is closed without merging, so don't close one during the window.)
3. Check the function is attached: a request to the CloudFront name without Cloudflare is refused.
   ```
   curl -s -o /dev/null -w '%{http_code}\n' https://<cloudfront_domain_name>/   # 403
   ```

### 2. VM prep

In parallel with step 3, on the VM.

1. **Record the running images** (for the rollback), before anything is pulled:
   ```
   docker inspect --format '{{.Name}} {{.Config.Image}} {{.Image}}' $(docker compose ps -q) \
     | tee ~/switchover-images-before.txt
   ```
   One line per container: its name, the image tag it runs and the image id.
2. **The production publisher key:** create it in the IAM console as in [`infra/envs/production/README.md`](../../infra/envs/production/README.md#runbook-the-vms-publisher-key) (user `demsausage-publisher-production`).
3. **Edit `secrets/sausage-web.env`**, keeping every existing entry. Names only here; values from the console and your drafted changes:

   | Setting | Value |
   |---|---|
   | `PUBLISH_SINK` | `s3` |
   | `PUBLISH_S3_BUCKET` | `demsausage-data-production` |
   | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | the new key (boto3's default credential chain reads them) |
   | `AWS_DEFAULT_REGION` | `ap-southeast-2` |
   | `ALLOWED_HOSTS_AND_WHITELIST` | add `https://backend.democracysausage.org`, `https://democracysausage.org` and `https://preview.democracysausage.org` |

   Don't add `PUBLISH_TO_SINK`: A25 removed it, and the new image always publishes. The old containers ignore every new setting.
4. **Install `backend_server.conf`** and reload nginx ([backend-host.md](backend-host.md) steps 2 and 4). Fetch it from the release into the folder with the other server blocks, and fix the certificate paths in it if they differ:
   ```
   curl -fsSL -o <server block folder>/backend_server.conf \
     https://raw.githubusercontent.com/keithamoss/demsausage/production/nginx-prod/nginx/backend_server.conf
   ```
   Then:
   ```
   docker compose up -d $DJANGO
   docker compose exec $NGINX nginx -t
   docker compose exec $NGINX nginx -s reload
   ```
   `up -d` here restarts Django on the **old** image with the new env (nothing has been pulled yet). Reload nginx with `exec`; don't recreate it. If `nginx -t` fails, remove the block, reload, and look into it.

### 3. D6 PR 3: `preview.` and `backend.`

D6 PR 3 is #4748; details in the [`infra/cloudflare` README](../../infra/cloudflare/README.md#the-switchover-window-step-3-preview-and-backend-d6-pr-3).

1. Wait for step 1's `apply-production` to finish: the PR reads `infra/envs/production`'s state, and its plan fails until then.
2. Re-run the PR's plan. It must show exactly 2 to add (`cloudflare_dns_record.preview`, `cloudflare_dns_record.backend`), 0 to change, 0 to destroy. Anything else: stop.
3. If DNS → Records has a hand-made `preview.` or `backend.` record, delete it now.
4. Merge into `staging`; `apply-cloudflare` creates `preview.` → production CloudFront and `backend.` → the VM, both proxied. Record the time.
5. Check:
   ```
   curl -sI https://backend.democracysausage.org/ | head -1    # answered by the VM's nginx (step 2's block), not a 52x or Access
   curl -s https://backend.democracysausage.org/api/0.1/health/    # {"ok": true} once step 6 is done; a 404 from the old Django until then is fine
   ```

`preview.` is behind Access: open it in a browser and log in. The site loads, but has no data until step 4.

### 4. Backfill

On the VM. The running containers stay on the old image throughout; the old site keeps working.

1. Check step 1's `prod_cicd.yml` run finished green, then pull the new Django images (this only downloads; running containers don't change). Not nginx: its new image can't start until step 10, so it's pulled there.
   ```
   docker compose pull $APP
   ```
2. Migrate, in a one-off container on the new image:
   ```
   docker compose run --rm --no-deps --entrypoint django-admin $DJANGO migrate
   ```
3. Backfill every public election to the production bucket, timed:
   ```
   time docker compose run --rm --no-deps --entrypoint django-admin $DJANGO \
     backfill --sink s3 --force --json | tee logs/backfill-production.jsonl
   ```
   The running worker is the old code, which writes memcached, not S3, so it doesn't need stopping. The screenshots the backfill queues are taken by that old worker, so there are no map images in S3 until step 6 queues them again.
4. The last line is the `backfill` summary. If it lists failures, re-run the same command without `--force`: up-to-date elections are skipped. A failure that repeats is a go/no-go question at step 8.

### 5. Spot-check on `preview.`

In a browser, logged in through Access, for several past elections (a federal, a state, an old one):
- the map loads its points; a booth's card opens;
- a permalink (`/<election>/place/...`) and a map URL with coordinates load directly;
- Sausagelytics (stats) loads;
- an embed (`/embed`) renders.

Note anything wrong. The `elections` list matches what the old site shows.

### 6. Restart on the new images and republish

From here the old site is degraded (its lookups need a login, and Django's public reads are gone), so keep steps 6-9 short.

```
docker compose up -d --no-deps $APP
```

**Wait for the queue to be empty first:** the RQ dashboard's `cache_hydration` queue shows nothing queued or running. A forced request for an election that already has a publish job queued or running is dropped (`rq/custom_classes.py`), so a job left in the queue would stop that election's forced republish. Jobs queued by the old code during the window run first. Then:

```
docker compose exec $DJANGO django-admin republish_all --force
docker compose exec $DJANGO django-admin publish_status
```

Leave nginx alone: it changes in step 10. The new Django's entrypoint runs `migrate` (a no-op now). Repeat `publish_status` until the republish has finished: the RQ dashboard's `cache_hydration` queue empty with no failed publish jobs, and every current election published at its latest version with a last-published time after this step started and no error. (A forced republish doesn't change the versions, so the versions alone don't show it has finished.) Screenshots render against `https://democracysausage.org`, still the old site, so some map images are empty until step 9 redraws them.

### 7. Write checks through `preview.`

1. CORS and health, from your laptop:
   ```
   curl -s https://backend.democracysausage.org/api/0.1/health/      # {"ok": true}
   curl -s -i -X OPTIONS https://backend.democracysausage.org/api/0.1/stalls/ \
     -H 'Origin: https://preview.democracysausage.org' \
     -H 'Access-Control-Request-Method: POST' \
     -H 'Access-Control-Request-Headers: content-type' | grep -i '^access-control'
   ```
   The preflight allows the `preview.` origin with `Access-Control-Max-Age: 7200`.
2. Follow an opt-out link from an allowlisted test email, on `preview.`: the link's address is `democracysausage.org`, still the old site until the flip, so put `preview.` in front of it. It should say you've been removed from the mailing list. **A full submission through the site** needs an open public election: the site lists only public, non-test elections, so it can't reach an `is_test` one. If one is open, submit a stall with an obvious test name and your own allowlisted email, open its edit link from the email, then decline and delete it in admin. If none is open (likely in January), the empty POST in item 3 shows Django answers writes on `backend.`, and the full submit and edit flow is the one checked at the rehearsal.
3. **The rate-limit rule** (D6, live on every hostname since D6 PR 1): an empty POST is refused by validation, so nothing is saved.
   ```
   for i in $(seq 1 8); do
     curl -s -o /dev/null -w '%{http_code}\n' -X POST https://backend.democracysausage.org/api/0.1/stalls/ \
       -H 'Content-Type: application/json' -d '{}'
   done
   ```
   The first five answer 400, then 429 with the JSON body naming help@democracysausage.org. Wait 10 seconds before going on.
4. Delete the test stall in admin.

### 8. Go/no-go, part 2

On `preview.`, before the DNS flip. Each item has its check:

- [ ] **Every past election published, and spot-checked by hand.** Check: step 4's summary has no failures (or each is explained and accepted), and step 5 passed.
- [ ] **The site working against production storage.** Check: step 5 ran on `preview.`, which reads `demsausage-data-production`.
- [ ] **`backend.` serving the write routes, with CORS and the rate-limit rule checked.** Check: step 7, items 1-3.
- [ ] **`polling_places/search/` answering through `preview.`,** for external API users. Not with step 11's curl: that uses the apex, which is still the old site until the flip, and the service token doesn't get through on `preview.`. Check: in a browser logged in through Access, this address shows both booths:
  ```
  https://preview.democracysausage.org/api/0.1/polling_places/search/?election_id=<a public id>&polling_place_names=<two names, comma-separated, URL-encoded>
  ```
- [ ] **`publish_status` showing every current election published at its latest version.** Check: step 6's last `publish_status`.
- [ ] **The current map image exists,** so the home page's share image and the Cronitor check work from the flip. Check: in a browser logged in through Access, `https://preview.democracysausage.org/api/0.1/current_map_image/` shows an image. The other elections' images can still be rendering.

**Go:** step 9. **No-go:** [roll back](#rollback-before-the-flip) and stop.

### 9. DNS flip: D6 PR 4

D6 PR 4 is #4754; details in the [`infra/cloudflare` README](../../infra/cloudflare/README.md#the-switchover-window-step-9-the-dns-flip-d6-pr-4). It points the apex at production CloudFront and `www` (proxied), adds the `www` → apex redirect, and widens the cache and secret-header rules to the apex. Use the rehearsal's `staging.` flip times for the estimate.

1. Re-run the PR's plan. Expect: the apex and `www` records imported (by the record-id variables) and updated in place, or **replaced** if the type changes from `A` to `CNAME` (a gap of seconds); `cloudflare_ruleset.redirect` created; `.cache` and `.transform` updated in place with the apex added; the rate-limit rule unchanged. Anything else: stop.
2. Merge into `staging`; `apply-cloudflare` runs. **Wait for that job to finish green** before going on: the purge and the VM clean-up must come after the apex has moved. Time from the merge to the first good response.
3. Delete any hand-made `www` forwarding Page Rule.
4. **Caching → Purge Everything**, so the VM's cached favicon, `robots.txt` and images under the apex don't outlive the flip.
5. Check:
   ```
   curl -s -o /dev/null -w '%{http_code}\n' https://democracysausage.org/            # 200, no Access
   curl -sI https://democracysausage.org/ | grep -i '^x-amz-cf-id\|^cf-cache-status' # through Cloudflare to CloudFront
   curl -sI 'https://www.democracysausage.org/some/path?x=1' | grep -i '^location\|^HTTP'   # 301 to the apex, same path and query
   curl -s -o /dev/null -w '%{http_code}\n' https://<cloudfront_domain_name>/        # 403
   ```
6. If a record was replaced, clear its record-id variable afterwards.
7. **Redraw the map images from the new site.** The ones from step 6 are screenshots of the old site, which has lost the maps it didn't hold in memcached, so they can be empty with no error shown. It runs in the background, so go on to step 10:
   ```
   docker compose exec $DJANGO django-admin republish_all --force
   ```

**No rollback to Django for reads after this.** Fix forward (doc 15 §9.4). **Don't revert #4754:** the apex and `www` records are in Terraform's state, so removing them from the config destroys them and takes the site down. Emergency only, seconds after the apply and before step 10: in the Cloudflare dashboard, edit the apex record back to a proxied `A` record pointing at the VM, then fix the config forward. That only reaches the degraded old site: Django's public reads have been gone since step 6.

### 10. VM clean-up

In this order (A25; [publishing.md](publishing.md#the-switchover-clean-up-a25)):

1. **Remove the public server blocks** from the VM's nginx config: the ones with `include /etc/nginx/django_memcached.conf`. Keep the admin block and `backend_server.conf`. The new nginx image has no `django_memcached.conf`, so it won't start while they're there.
2. **Pull and start the new nginx image**, then check it:
   ```
   docker compose pull $NGINX
   docker compose up -d --no-deps $NGINX
   docker compose exec $NGINX nginx -t
   ```
   If it won't start, `docker compose logs $NGINX` names the file. Admin and `backend.` are down until it starts; the public site isn't affected.
3. **Stop memcached:** `docker compose stop <memcached service> && docker compose rm -f <memcached service>`. Remove its service from the stack's compose file, and `MEMCACHED_LOCATION` and `PUBLISH_TO_SINK` from `secrets/sausage-web.env` (they take effect at the next restart).
4. **Pause the Cronitor `lookup/` check:** the lookup now needs a login.

### 11. Checks after

```
curl -s -o /dev/null -w '%{http_code}\n' https://democracysausage.org/                    # 200
curl -s https://democracysausage.org/data/elections.json | head -c 300; echo               # the published list
curl -s -o /dev/null -w '%{http_code}\n' 'https://democracysausage.org/<election URL name>/m/-33.86,151.21,z12.5/'   # 200 (app route with dots)
curl -s -o /dev/null -w '%{http_code}\n' https://democracysausage.org/no-such/path/x       # 200 (the site shows its own "not found")
curl -s -o /dev/null -w '%{http_code}\n' https://democracysausage.org/no-such-file.js     # 404
curl -s -o /dev/null -w '%{http_code} %{content_type}\n' https://democracysausage.org/api/0.1/current_map_image/   # 200 image/png
curl -s -o /dev/null -w '%{http_code}\n' https://democracysausage.org/api/0.1/polling_places/lookup/   # 410
curl -s -w '\n%{http_code}\n' 'https://democracysausage.org/api/0.1/polling_places/search/?election_id=<a public id>&polling_place_names=<two names, comma-separated, URL-encoded>'   # 200, with both booths
curl -sI https://www.democracysausage.org/ | grep -i '^location'                         # the apex
curl -s -o /dev/null -w '%{http_code}\n' https://<cloudfront_domain_name>/                # 403
```

Then:

- [ ] **The site** in a normal browser window: the map, a card, a permalink, search, Sausagelytics, an embed.
- [ ] **Every public election has a map image:** wait until the RQ dashboard's `cache_hydration` and `slow` queues are empty. No `task_generate_election_map_screenshot` job should be in the failed list; republish that election in admin if one is. Then open `api/0.1/map_image/<id>.png` for the current elections and two or three old ones: each shows booths, not an empty map or a 404.
- [ ] **Writes:** as step 7 item 2, from the live site: a test stall if an election is open (then decline and delete it), otherwise the opt-out link.
- [ ] **The polling place search external API users call:** the curl above returns both booths, with no `source` in either `stall`. A `[]` with 200 means the names or the election id don't match. A Cloudflare error 1000 or a challenge page means Cloudflare is refusing the second pass (CloudFront → `backend.`): check the same query straight on `backend.`, then Security → Events. A 410 or 404 means the distribution doesn't have the `search/` behaviour, or nginx has an old `backend_server.conf`.
- [ ] **Admin:** log in at `admin.`, triage a test stall, and check `publish_status` shows the publish.
- [ ] **Logpush:** new files under `http_requests/` with apex requests.
- [ ] **Cronitor:** the map-image check still passes; if its URL is on a VM-only host, repoint it to the apex.
- [ ] **Sentry:** no new errors from Django or the site.

Open tabs from before the flip get errors until reloaded (accepted, round 62).

---

## Rollback before the flip

Only up to step 8. After step 9 there's no rollback for reads.

1. Point each image tag back at the recorded image, then recreate the Django-image containers:
   ```
   cat ~/switchover-images-before.txt
   docker tag <image id> <image tag>          # once per line for the Django-image services
   docker compose up -d --no-deps $APP
   ```
   The old code runs on the new schema: the release's migrations only add (go/no-go part 1).
2. nginx hasn't changed (step 10 never ran); memcached still holds the old site's data.
3. Leave `preview.`, `backend.` and the production bucket: they're unused by the old site. Remove `backend_server.conf` only if it causes trouble.
4. Note what failed and pick another weekend (30-31 January if this was 16 January). NSW submissions open from about 6 February.

---

## After the window

- **The week after:** D6 PR 5 removes `preview.`'s record and its Access app. Then remove `https://preview.democracysausage.org` from production's `ALLOWED_HOSTS_AND_WHITELIST` and restart Django ([backend-host.md](backend-host.md#after-the-switchover)).
- D13: the `elections.json` Cronitor check.
- `docker image prune` once you're sure there's no going back.
- Move this window's times and anything that broke into doc 20 §5.2 and this runbook.
