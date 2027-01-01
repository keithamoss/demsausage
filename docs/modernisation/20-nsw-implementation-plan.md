# 20. NSW 2027 implementation plan

Status: **draft, 2026-12-05.** For the maintainer to review before the first issues are created. It follows doc 15 through round 158, and a last pass checked every round of the decision log against this doc, docs 15, 18 and 19 and the inputs file (doc 15 §16).

## 1. Purpose and how to use it

- **[Doc 15](15-serverless-public-site.md) is the design: the *what*.** It's the source of truth. Where this doc and doc 15 disagree, doc 15 wins unless the maintainer says otherwise, and this doc gets fixed.
- **[Doc 18](18-part-a-issues-draft.md) holds part A's issue drafts** (Django prep), with the triage.
- **This doc is the *how and when*:** milestones and gates, the critical path across parts A, B and D, a week-by-week plan, the switchover window, and the issue drafts for **part D** (infrastructure and switchover) and **part B** (the site's read path).
- **Why no part C:** part C is the serverless write path. It's a stretch goal for NSW and otherwise built before the federal election (doc 15 §6.0a).
- **[Doc 19](19-aws-account-setup.md)** is the maintainer's AWS and Cloudflare checklist. **[The inputs file](15-inputs-to-collect.md)** lists what's still awaited from the maintainer.
- Part C (serverless writes) is a stretch for NSW and isn't planned here (doc 15 §6.0a).

**Every issue is drafted in full.** "Drafted" means the scope, files, acceptance and dependencies are settled, so Claude or Copilot can pick it up cold. An issue is ready to start when its **Ready when** line holds: its dependencies merged, the maintainer's inputs in, and A0/A1 landed where relevant. Each issue also names a **Suggested agent**: Copilot for small, self-contained issues with clear tests; Claude for Terraform, Cloudflare, multi-system work, the chunk loader and the runbook.

Issue drafts use doc 18's format and rules ("Rules for every issue" in doc 18 applies to B and D too, apart from the Django-specific lines). Each becomes a GitHub issue under the **NSW 2027** milestone, labelled **part-b** or **part-d**.

## 2. Milestones and gates

| # | Milestone | Date | Entry criteria (all must hold) |
|---|---|---|---|
| M0 | **Building starts** | Week of Mon 7 Dec 2026 | PR #4646 merged into `staging`; `staging` is the default branch; the first issue batch created (§7) |
| M1 | **AWS account ready for Terraform** | By Fri 11 Dec | Doc 19 steps 1-5 done and sent back (account id, login type, state bucket name, MFA and alerts done) |
| M2 | **CI and infrastructure pipeline live** | End of week of 7 Dec | A0 and A1 merged; D1 applied by the maintainer; D3's plan runs on PRs |
| M3 | **Staging stack up** | End of week of 14 Dec | D2 and D4 applied: site and data buckets, CloudFront serving a placeholder at its `*.cloudfront.net` name; the Cloudflare tokens created (doc 19 §9) |
| M4 | **Publishing chain complete on staging** | By Sun 3 Jan 2027 | A26, A12+A11, A14, A15, A24 and A17 merged; staging Django (with `PUBLISH_TO_SINK` on) publishes every election and its map image to the staging data bucket; A15's golden files committed |
| M5 | **Part B and the edge ready on staging** | By Sun 3 Jan | B1-B8 merged and checked locally against the golden files; D5, D6's first PR and D7 live; the new site deployed to the staging site bucket; `staging-backend.` accepting writes (A23) |
| M6 | **Staging rehearsal done** | Week of Mon 4 Jan | A16, A27, A25, B9, B10, B11 and B13 merged; D8's plan reviewed; D6's `staging.` flip done as the timed rehearsal (D12); D9 and D10 done on the flipped staging |
| M7 | **Go/no-go, part 1** | By Fri 29 Jan | The part 1 list below all ticked |
| M8 | **Switchover** | Sat 30 - Sun 31 Jan 2027 (Sat 16 - Sun 17 Jan only if the rehearsal is clean by Wed 13 Jan; maintainer, 2026-12-31) | M7 passed; the part 2 list ticked inside the window before the DNS flip (§5) |
| M9 | **NSW submissions open** | About Sat 6 - Sat 13 Feb | M8 done; the `elections.json` Cronitor check live (D13); NSW election set up |
| M10 | **NSW polling places loaded** | About Sat 20 Feb | Loaded on staging, then production |
| M11 | **Dress rehearsal** | Sat 20 - Sun 21 Feb, on staging | Includes a federal-size load (doc 15 §9.2); D11's sizing result applied to the NSW VM and database sizes; D14's runbooks used and fixed from what breaks |
| M12 | **Code freeze** | Sat 27 Feb (4 weeks before polling day) | Fixes only from here; loading and publishing fixes are exempt (rounds 102, 121) |
| M12a | **Polling-day change freeze** | Sat 20 Mar - Mon 29 Mar | Only urgent fixes, through the normal path, fast (rounds 37, 117) |
| M13 | **NSW polling day** | Sat 27 Mar 2027 | The polling-day runbook ready (D14); the maintainer on call |
| M14 | **Post-NSW review** | Week after polling day | Drafted by Claude against the four success measures (doc 15 §8) |

**Go/no-go, part 1, by Friday 29 January** (doc 15 §9.4; checked on staging):
- the rehearsal (D12) done and timed, the runbook fixed, and the production backfill's time estimated (§5);
- A27's diff clean, or each difference explained;
- D9's staging checks and D10's basic load test done;
- D8's production plan reviewed; the production certificate issued (D6);
- Logpush delivering to the log bucket (D6);
- admin working on its host, with the Mailgun webhook repointed there (round 63);
- a real-device check of the flipped staging site through a device cloud (iOS Safari and an older Android at least);
- the privacy wording approved (B13);
- the maintainer's window prep done (§4.1): production env changes drafted, the VM's certificate covers `backend.`, image digests recordable;
- if part C has landed: the functions' sending path verified and a test email delivered.

**Go/no-go, part 2, inside the window, on `preview.democracysausage.org`, before the DNS flip:**
- every past election published, and spot-checked by hand (map, cards, permalinks, stats, embeds for several elections);
- the site working against production storage;
- `backend.` serving the write routes, with CORS and the rate-limit rule checked (A23, D6);
- `publish_status` showing every current election published at its latest version (A14).

## 3. Critical path and dependencies

**Critical path:** doc 19 steps → D1 → D3 → D2/D4 (staging stack) → D6 first PR (certificates) → A21 (fixtures) → A12+A11 → A14 → A15 → A24 → A17 → (B core, D5, D7 on staging) → A16 → A27 → D12 rehearsal (staging flip, with A25) → go/no-go part 1 → the switchover window (release, D8 apply, backfill, preview checks, DNS flip).

```
Maintainer: merge #4646, doc 19 steps 1-5, Cloudflare tokens (14 Dec)
        │
        ├──► A0 ─► A1 ──────────────────────────────────────► (CI checks every later PR)
        │
        └──► D1 bootstrap (maintainer applies) ─► D3 Terraform CI ─► D2 account (log buckets)
                                                         │
                                                         ▼
                                       D4 staging stack ─► D6 PR 1 (certs, rules, Logpush, Access)
                                                         │      ├─► D4 PR 2 (staging alias)
                                                         │      ├─► D5 function ◄── A14 key JSON
                                                         │      └─► D7 site deploys
A26 ─► A12+A11 ─► A14 ─► A15 ─► A24 ─► A17 ─────────────┤
                    │      └──► A16 ─► A27 ──────────────┤
B1 (fixtures) ─► B2-B8 (against fixtures, then golden files) ─┤
A23 + D6 (`staging-backend.`) ─► writes checked on staging ───┤
                                                              ▼
                     A25 + D6 PR 2 (`staging.` flip) = D12 timed rehearsal ─► D9, D10
                                                              ▼
                                 go/no-go part 1 (Fri 29 Jan) ─► switchover window (§5)
```

**Dependencies:**

| Item | Needs | Notes |
|---|---|---|
| Everything | A0, A1 | A0 stops agents building on dead `main`; A1 checks every PR |
| D1 bootstrap | Doc 19 steps 1-5 | The maintainer applies D1 once, from their laptop |
| D2, D3, D4 | D1 | They run through CI with the OIDC roles |
| D4 | D2 (region lock, account Block Public Access) | Can be built in parallel and merge after D2 |
| D6 | D3, D2 (the log bucket), D4 (staging outputs), the Cloudflare tokens | Applied from `staging`, after `infra/account` and before `infra/envs/staging` |
| D4 PR 2 (staging alias) | D6 PR 1 (the staging certificate) | |
| D5 | D4; A14's `publish_keys.json` | D5 can start with the key JSON before A16 exists |
| A14 | A11, A12 | |
| A15 | A14 | |
| A24 | A14 | Its staging check needs D6's Access service token |
| A17 | A15, A24 | |
| A16 | A15 | |
| A27 | A16, A17 | Run by the maintainer on staging |
| A25 | A14, A16, A24 | Merged into `staging` at the rehearsal, not before |
| B2-B8 | B1 | B1 sets up the data layer and test fixtures |
| B2 | A26's shared vectors | Either may land first and create the file |
| B on real data | A15 (shapes), A14 (local sink, dev nginx), A21 | Until A15 merges, part B works against hand-written fixtures; then it switches to A15's golden files |
| B8 staging check | A23, D6 (`staging-backend.`), the Pi's tunnel route | Inputs §10 decides who adds the route |
| B9 | A16 | |
| B10 | A16, A24 | |
| D8 | D4's module, D6 PR 1 (production certificate) | Written and planned in the week of 4 Jan; applied only in the window |
| D12 rehearsal | M4, M5, A16, A25, A27 | The `staging.` flip is the timed run |
| D9, D10 | The `staging.` flip | |
| D11 | A21's federal-size fixture, D4's patterns | Decides the NSW VM and database sizes |
| A13 | A24 | Bucket 2: after the switchover |

## 4. Week-by-week plan

| Week | Part A (doc 18) | Part B | Part D | Maintainer | Gate |
|---|---|---|---|---|---|
| **Mon 7 Dec** | A0; A1 + Copilot setup + Redis swap; A19 (once the Azure counts are in); A7+A20 | — | D1 bootstrap (write; the maintainer applies), D3 Terraform CI | §4.1; review about 5 PRs | M0, M1, M2 |
| **Mon 14 Dec** | A4+A5; A9; A6+A10; A3+A21 | — | D2 account baseline; D4 static-site module and staging env | §4.1, including the Cloudflare tokens; review about 5 PRs | M3 |
| **Mon 21 Dec to Sun 3 Jan** (holiday block) | A26 (first), A12+A11, A14, A15, A24, A17, A22, A23 | B1-B8 (core read path) | D6 PR 1; D4 PR 2; D5 CloudFront Function; D7 site deploys | §4.1; more reviews (holiday pace) | M4, M5 |
| **Mon 4 Jan** | A16, A27; A25 at the rehearsal | B9 stats; B10 embeds and map images; B11 Sentry; B13 privacy wording | D8 production root (plan only); D12 runbook and rehearsal (D6 PR 2, the `staging.` flip); then D9, D10 | §4.1; run the timed rehearsal; review its notes | M6 |
| **Mon 11 Jan** | Buffer: fixes from the rehearsal | Buffer | D12 runbook final | Final go/no-go by Fri 29 Jan | M7 |
| **Sat 30 - Sun 31 Jan** | **Switchover** (§5): the one release; A17 on production | | D8 applied; D6 PRs 3 and 4 | Runs the switchover with the coordinating session | M8 |
| **Mon 18 Jan to Fri 5 Feb** | A13; rest of A18 | B12 clean-up | D6 PR 5 (remove `preview.`); D13 Cronitor check; D11 sizing load test; D14 runbooks (draft) | Apply D11's sizing; set up the NSW election | M9 |
| **Feb** | Fixes | Fixes | D14 fixed from the dress rehearsal | NSW polling places loaded (~20 Feb); dress rehearsal 20-21 Feb | M10, M11, M12 |
| **March** | Freeze: fixes only; urgent fixes only from Sat 20 Mar to Mon 29 Mar | | | Polling-day runbook (D14); on call 27 Mar | M12a, M13 |
| **After NSW** | A2, A8 | Share card, Playwright | Shadow mode, extended load tests, content hashing | Post-NSW review | M14 |

The holiday block keeps the load agreed in round 157: 8 part A PRs, 8 part B and 4 part D. Doc 18's schedule matches this table.

### 4.1 The maintainer's laptop and console list

Things only the maintainer can do (credentials, dashboards, servers). Agents never hold these (round 119).

- **Week of 7 Dec:**
  - merge #4646; make `staging` the default branch; tag and delete `main` (A0);
  - doc 19 steps 1-5, then apply D1 from the laptop;
  - run `azure_login_usage.sql` (counts only) for A19 (inputs §11);
  - after A0 merges, revoke the token behind `GH_PERSONAL_ACCESS_TOKEN` and delete the secret.
- **Week of 14 Dec:**
  - the two Cloudflare tokens, the edit one in the `terraform-staging` environment (doc 19 §9);
  - the Access service token, by hand, into the Pi's secrets env file (doc 19 §9);
  - **the Pi's tunnel: remotely or locally managed?** (inputs §10);
  - inputs §6-9 (Mapbox, Federal 2025 database figures, browser versions, the Logpush check), §12 (`loader_duration.sql`) and §13 (Postgres `ssl = on`, for A18);
  - the staging IAM key, once D4 has applied, into the Pi's secrets env file;
  - the record ids of the hand-made `staging.`, apex and `www` records, for D6's `import` blocks (ids aren't secret).
- **Holiday block:**
  - if the tunnel is locally managed: add the `staging-backend.` route to the Pi's `config.yml` and restart `cloudflared`;
  - **in `keithamoss/digitalocean-stack`** (the deployed compose files live there, not in this repo, `ENVIRONMENTS.md:22`): A18's Redis image and data path for the Pi, and later the VM; A25's removal of memcached. Agents can't make these changes;
  - on the Pi: `PUBLISH_TO_SINK=true`, the S3 bucket settings, `PUBLIC_API_BASE_URL` (A23) and the Access token settings (A24); install `backend_server.conf` (A23);
  - after D6's first apply, read the Logpush ownership-challenge file and set the repository variable (D6).
- **Week of 4 Jan:**
  - refresh staging from production, run `migrate`, then `republish_all --force` (runbook);
  - run A17's `backfill --force` on the Pi, timed, and A27's `--diff`; send both summaries (no data);
  - run the rehearsal (D12), including the Pi's server-block edit before A25's nginx image starts. `staging_cicd.yml` builds no nginx image, so also pull A25's production nginx image onto the VM and run `nginx -t` against the VM's server blocks in a throwaway container, so window step 10 isn't untested;
  - repoint the Mailgun webhook to the admin host (round 63);
  - check the VM's TLS certificate covers `backend.democracysausage.org`, and if it doesn't, issue one that does (for example a Cloudflare origin certificate for `*.democracysausage.org`) and install it in nginx before the window (question 4: not sure);
  - the real-device check through BrowserStack (question 5; apply for its free open-source plan in December); approve B13's wording;
  - draft the production env changes for the window (`PUBLISH_TO_SINK`, the S3 bucket, `PUBLIC_API_BASE_URL`, `ALLOWED_HOSTS`) on the laptop, never in the repo.
- **The window:** §5.
- **After:** merge D6 PR 5; configure D13 in Cronitor; push the ops dashboard branch when there's a weekend (inputs §14).

## 5. Releases and the switchover window (round 157)

### 5.1 No release until the switchover

**Nothing is released from `staging` to `production` until the switchover weekend.** Consequences:
- **Part A's fixes, security fixes included** (A3-A7, A9, A10, A19), run only on staging until the switchover (30 January). Production keeps today's behaviour, including the holes they fix, unless a fix is hotfixed (§7; question 2).
- **The production stack is created inside the window.** `infra/envs/production` applies only on a push to `production` (D3), so D8 is written and planned in the week of 4 January and applied by the release. The production certificate is issued earlier, by the shared root (D6), so the window doesn't wait on DNS validation.
- **The production backfill (A17), the publisher setting flip, `republish_all --force` (current elections first) and the preview checks all happen inside the window.**
- **Doc 15's "local and staging only" rule** for storage writes holds until the switchover weekend.
- **The site deploy (D7) and Terraform workflows** don't exist on `production` until the release brings them, so nothing runs there early.
- **Production's Django deploy is a manual pull on the VM** (`prod_cicd.yml` builds and pushes images when a PR into `production` closes). The window relies on that: the VM keeps running the old containers until the maintainer restarts them (question 6).

### 5.2 The window, step by step

The runbook (D12, `docs/runbooks/switchover.md`) holds the exact commands. Times are estimates, to be replaced by the rehearsal's.

| # | Step | Estimate |
|---|---|---|
| 1 | **Release:** open and merge the PR from `staging` into `production`. CI applies `infra/envs/production` (D8: buckets, CloudFront with the apex and `preview.` aliases, the IAM user), deploys the site to the production bucket (D7), and builds the images. The site deploy can run before Terraform has made the bucket and fail: re-run it once the apply is green. | 30-45 min |
| 2 | **VM prep** (in parallel with 3): record the running image digests (for a rollback before the flip); create the production IAM key in the console and add it, the S3 settings and the new `PUBLIC_API_BASE_URL` and `ALLOWED_HOSTS` to the VM's secrets env file, with `PUBLISH_TO_SINK` still off; install `backend_server.conf`, `nginx -t`, reload. | 20 min |
| 3 | **D6 PR 3:** the `preview.` and `backend.` records. Merge into `staging`; the shared root applies. | 10 min |
| 4 | **Backfill:** `docker compose pull`, then, with a one-off container on the new image (the running containers stay on the old one): `migrate`, then `backfill --force` to the production bucket. The old site keeps working meanwhile. | **T_backfill** (5.3) |
| 5 | **Spot-check on `preview.`:** several past elections (map, cards, permalinks, stats, embeds). | 30 min |
| 6 | **Restart** the Django, worker and cron containers on the new images with `PUBLISH_TO_SINK` on; `republish_all --force` (current elections first); `publish_status`. From here the old site is degraded (its lookups need login), so keep steps 6-9 short. | 15 min |
| 7 | **Write checks through `preview.`:** a submission to an `is_test` election (CORS preflight, then the POST), its edit link, an opt-out link from an allowlisted test email; a burst over the rate-limit threshold gets blocked. Delete the test stall. | 15 min |
| 8 | **Go/no-go, part 2** (§2). A no-go here: restart the containers on the recorded digests and stop; A12's migration only adds columns. | 5 min |
| 9 | **DNS flip, D6 PR 4:** the apex and `www` records, the redirect, and the cache and secret-header rules widened to the apex. Merge into `staging`; the shared root applies. | 10 min |
| 10 | **VM clean-up:** remove the public server blocks (they include `django_memcached.conf`), then pull and start the new nginx image; stop memcached; pause the Cronitor `lookup/` check. | 15 min |
| 11 | **Checks after:** the site, map, cards, permalinks, compat routes, map images, writes, admin, Logpush files arriving. | 30-45 min |

**Total:** about 3.5-4.5 hours plus T_backfill. Start on the Saturday (30 January) after lunch (question 3); Sunday is spare. No rollback to Django for reads after step 9 (doc 15 §9.4).

### 5.3 How long will the backfill take? (the window's main unknown)

**Concern:** the backfill publishes every election in one sitting: points, card files, compat copies, stats and a fallback card each. Election ids reach the high 50s, so up to about 60 elections. At A15's target of about 6 s for a federal-size publish, and smaller state elections, that's roughly 10-30 minutes. But the stats query is unmeasured (the stats view caches finished elections for an hour, which hints it's slow), and so is S3 upload time from the VM. If it runs over an hour, the window gets long and the old site is on stale data for longer.

**Estimate it on staging, at the rehearsal:**
1. Refresh staging from production a few days before (`db-pg/scripts/replace-staging-with-prod.sh`), then `migrate` (A12 sets `data_version = 1`), so staging holds every election.
2. Run `backfill --force` on the Pi to the staging bucket, with `time`. A17's summary gives the total; each election's A14 log line gives query, build, upload and prune times, so the slow stage is visible.
3. **Treat the Pi's time as an upper bound** for production: the VM has more CPU, and its uploads go from a data centre rather than a home connection. If the A15 federal timing has been run on both the Pi and the VM (the latter with a throwaway database), scale by that ratio instead.
4. **If the staging time is over 60 minutes:** add a `--jobs N` option to A17 (parallel elections), or move the slow stats to after the flip, or start the window earlier. Raise it at the part 1 go/no-go.

## 6. Issue drafts

**55 issues in all:** part A 28 (A0-A27, of which A2 and A8 are deferred to after NSW; doc 18), part B 13 (B1-B13) and part D 14 (D1-D14). Suggested agents: Claude 40, Copilot 14, the maintainer 1 (D13).

**Rules for every part D issue, on top of doc 18's:**
- Terraform 1.10+ with S3-native state locking (`use_lockfile = true`) and the committed `.terraform.lock.hcl`.
- Every resource tagged `project=demsausage` and `env=staging|production`.
- No secrets, account emails or origin IP addresses in the repo. Pass the VM's IP to Terraform as a GitHub Actions secret (`TF_VAR_...`): the repo is public, and committing it would expose the origin behind Cloudflare.
- Agents never apply. They write code, and the plan runs on the PR; applies happen in CI after merge (doc 15 §7.4), or by the maintainer for D1.
- **Every Cloudflare record lives in `infra/cloudflare`** (round 158). Env roots hold only AWS resources.

**Rules for every part B issue, on top of doc 18's:**
- Work in `public-redesign/`. Keep RTK Query: point the endpoints at the published files with `queryFn`s, rather than adding a new data library (doc 15 §4.2).
- Switch outright. There's no runtime flag for today's API (round 109).
- Don't change the look or behaviour of the UI except where the issue says so.
- `pnpm` typecheck, build and Biome clean (A1's job). Tests run against the fixture files (B1).
- Same-origin `/data/...` paths for reads (round 51).

---

### D1. Terraform bootstrap: OIDC provider and roles

**Goal:** CI can run Terraform without long-lived keys (doc 15 §7.4; doc 19 step 6).

**Context:** the maintainer applies this once from their laptop with their Identity Center session. Everything after it runs in CI.

**Do:**
- Create `infra/bootstrap/` (its own state key in the hand-made state bucket) with:
  - the GitHub OIDC provider (`token.actions.githubusercontent.com`, audience `sts.amazonaws.com`), unless the maintainer already created it (import it then);
  - a **`plan`** role that PRs and the `staging` and `production` refs in `keithamoss/demsausage` can assume: read-only (`ReadOnlyAccess`, or a narrower custom policy), read on all Terraform state, read/write on the lock files, and an **explicit deny on `s3:GetObject` and `s3:GetObjectVersion`** for the Logpush, CloudFront log and CloudTrail buckets, which hold visitor IPs (by name pattern, since `infra/account` creates them later) (round 158);
  - **`apply-staging`** and **`apply-production`**, trusted only from `repo:keithamoss/demsausage:environment:terraform-staging` and `...:environment:terraform-production` (the subject a job gets when it names that environment; round 158). The four GitHub environments (`terraform-staging`, `terraform-production`, `site-staging`, `site-production`) each allow only their branch and must exist before the apply. Start with admin-level permissions limited to `ap-southeast-2` and `us-east-1`, and note in the PR what a tighter policy would need;
  - the **site-deploy** roles used by D7 (one per environment, write access to that environment's site bucket only, trusted from its `site-staging` or `site-production` environment). They can be added in D7 instead if the bucket names aren't known yet; say which in the PR.
- A `README.md` in `infra/bootstrap/` with the exact commands for the maintainer: `terraform init` with the backend, `plan`, `apply`.

**Acceptance:**
- `terraform validate` and `fmt -check` pass in CI.
- The trust policies are shown in the PR description, with every `sub` condition spelled out.
- After the maintainer applies it, a throwaway workflow run on a PR branch can assume `plan` and run `aws sts get-caller-identity`, and can't assume `apply-staging`.

**Ready when:** doc 19 steps 1-5 sent back; A0 merged.

**Suggested agent:** Claude.

**Week:** 7 Dec.

---

### D2. Account baseline (`infra/account`)

**Goal:** the account-wide guard rails and log buckets (doc 19 §7; doc 15 §7.4, §7.5).

**Do:**
- `infra/account/` root, applied from `staging` with `apply-staging` (account-wide, not per environment), containing:
  - a CloudTrail trail for management events, all regions, into a dedicated S3 bucket (Block Public Access on, versioning on, `prevent_destroy`);
  - **the access-log bucket for Logpush** (round 158): Block Public Access on, gzipped objects moving to Glacier Instant Retrieval after 90 days, no expiry, `prevent_destroy`, and a **bucket policy letting Cloudflare's Logpush principal `s3:PutObject`** (take the principal ARN from Cloudflare's Logpush S3 docs). Access Analyzer will flag it; that's intended, and the PR says so;
  - the region lock: allow only `ap-southeast-2` and `us-east-1` (an SCP if the account is in an Organization, otherwise a deny policy or permissions boundary on the CI roles; doc 19's answer decides which);
  - account-level S3 Block Public Access (the Logpush bucket policy is a cross-account grant, not public);
  - default EBS encryption;
  - IAM Access Analyzer (account zone of trust).
- Outputs: the log bucket's name and ARN, for D6.
- Default tags through the AWS provider's `default_tags`.
- The budget and anomaly monitor stay hand-made (doc 19 step 4); this root doesn't touch them.

**Acceptance:**
- The plan on the PR shows only these resources.
- After apply, CloudTrail is logging, and Access Analyzer shows exactly one expected finding (the Logpush grant).

**Ready when:** D1 applied; D3 merged.

**Suggested agent:** Claude.

**Week:** 14 Dec.

---

### D3. Terraform CI workflows

**Goal:** a plan on every PR, and an automatic apply on merge, in the right order (doc 15 §7.4, rounds 150, 158).

**Do:**
- `.github/workflows/terraform.yml`, triggered only on changes under `infra/` (and the workflow itself):
  - **on `pull_request`** to `staging` or `production`: for each changed root, `fmt -check`, `validate` and `plan`, with the `plan` role and, for `infra/cloudflare`, the read-only `CLOUDFLARE_API_TOKEN_PLAN`. Post the plan summary to the job summary. Skip cleanly on fork PRs, which get no OIDC token. A PR touching `infra/modules` plans every root that uses it.
  - **on `push`** to `staging`: apply in order **`infra/account` → `infra/cloudflare` → `infra/envs/staging`**, each only if changed (a module change applies its users). The apply jobs name the **`terraform-staging` environment**, which holds the Cloudflare edit token, and assume `apply-staging` (their subject is the environment one, D1).
  - **on `push`** to `production`: apply `infra/envs/production` with `apply-production`.
  - Concurrency groups per root, so two applies never overlap.
- Pin actions to commit SHAs. Dependabot keeps the Actions current (maintainer, 6 Dec 2026, superseding round 152); no Dependabot for Terraform.
- `infra/README.md`: the layout, which branch applies which root, the apply order, and the rule that a record needing an env output is added in a PR after that env has applied.

**Acceptance:**
- A no-op PR shows a clean plan.
- A merge to `staging` applies only the staging-side roots, in order.
- The Cloudflare edit token is read only by the `infra/cloudflare` apply job.

**Ready when:** D1 applied. The Cloudflare jobs need doc 19 §9's tokens; until then they're skipped with a clear message.

**Suggested agent:** Claude.

**Week:** 7 Dec.

---

### D4. Static-site module and the staging environment

**Goal:** the staging read stack: buckets, CloudFront and the VM's publishing user (doc 15 §7.1, §7.4).

**Do (PR 1, week of 14 Dec):**
- `infra/modules/static_site/`, reusable for production and, later, admin:
  - **site bucket** and **data bucket**, private, bucket owner enforced, SSE-S3. The data bucket has **no prefix**: keys are `data/...` and `api/0.1/...` (round 158);
  - **CloudFront** with OAC to both buckets, **price class All**, no Origin Shield; behaviours: default → site bucket, `/data/*` and `/api/0.1/*` → data bucket, with no origin path;
  - OAC's bucket policy also grants **`s3:ListBucket`**, so missing files are real 404s (round 145);
  - a cache policy that **honours origin `Cache-Control`** (minimum TTL 0), with query strings excluded from the cache key (the function rewrites the path first);
  - a separate behaviour for `data/elections.json` with the managed `CachingDisabled` policy, so only Cloudflare caches the pointer and the two caches' delays don't add up (round 161);
  - **error caching about 10 s**, and a custom error response serving `/404.html` with status 404 (round 152);
  - optional **aliases and a certificate ARN** as inputs (empty for now);
  - **CloudFront standard logs** to a log bucket with a 30-day expiry;
  - a hook for the CloudFront Function's ARN (filled by D5).
- `infra/modules/vm_publisher_user/`: an IAM user that can `PutObject`, `GetObject`, `DeleteObject` and `ListBucket` on that environment's data bucket only. **No access key in Terraform:** the maintainer creates it by hand (round 150).
- `prevent_destroy` on the data bucket.
- `infra/envs/staging/` using the modules. Outputs: the CloudFront domain and distribution id, for D6.

**Do (PR 2, holiday block, after D6 PR 1):** read the staging certificate ARN from `infra/cloudflare`'s state (`terraform_remote_state`) and set the `staging.democracysausage.org` alias. DNS still points at the Pi; D6 PR 2 flips it.

**Acceptance:**
- After PR 1's apply, a file uploaded by hand to the site bucket is served at the `*.cloudfront.net` name; a missing file returns 404 with `404.html`; a direct S3 URL is denied.
- After PR 2's apply, CloudFront lists the alias with the issued certificate.
- The maintainer creates the staging IAM key and puts it in the Pi's secrets env file (the runbook step is written in PR 1).

**Ready when:** D3 merged; D2 applied or close (D4 can be built in parallel). PR 2: D6 PR 1 applied.

**Suggested agent:** Claude.

**Week:** 14 Dec (PR 1); holiday block (PR 2).

---

### D5. The CloudFront Function

**Goal:** the one function from doc 15 §3 and §4.3 (rounds 145, 146, 149, 158).

**Do:**
- `infra/cloudfront-function/index.js` (runtime `cloudfront-js-2.0`, under 10 KB), on viewer request, attached to every behaviour. Terraform builds it with `templatefile`, filling in the secret header and the route table from `infra/cloudfront-function/publish_keys.json` (written by A14's key module).
- **Rules, in this order:**
  1. **403** if the secret origin header is missing or wrong. The value comes from `random_password` in `infra/cloudflare`, read by each env root through `terraform_remote_state`.
  2. **Compat rewrites** (`/api/0.1/...` with query strings), using the key table: `map/?election_id=N`, `elections/public/`, `elections/upcoming/`, `elections/{id}/stats/`, `map_image/{id}/` and `map_image/?election_id=N` → that election's image, `map_image/` and `current_map_image/` → the current copy. Ignore other parameters (such as `s=`). A missing or non-numeric `election_id` passes through to a 404.
  3. **410** with the JSON body (doc 15 §4.3, help@democracysausage.org) for the retired third-party GETs: `polling_places/nearby/`, `lookup/`, `stall_lookup/`. `search/` passes through to Django (maintainer, 2026-12-31; PR #4797). Old write URLs aren't matched: they fall through to a plain 404 (round 149).
  4. **`/data/*`** passes through unchanged.
  5. **Known app routes → `/index.html`,** matched against the route shapes in `public-redesign/src/app/routing/routes.tsx`: `/`, `/elections`, `/sausagelytics/...`, `/embed`, `/about`, `/media`, `/add-stall/...`, `/edit-stall/...`, `/debug`, and the election routes (`/:election_name`, `/:election_name/m/...`, `/place/...`, `/gps/...`, `/by_ids/...`, `/search/...`, `/polling_places/...`, `/stalls/:stall_id/`). **These are matched before any extension check**, because map URLs carry dots (for example `/federal_election_2025/m/-33.86,151.21,z12.5/`). The exception is a one-segment path ending in one of rule 6's extensions, such as `/robots.txt`, which is a file, not an election.
  6. **Real asset extensions pass through** (`.js`, `.css`, `.map`, `.png`, `.svg`, `.ico`, `.webp`, `.jpg`, `.woff2`, `.json`, `.txt`, `.xml`, `.html`, `.webmanifest`).
  7. Anything else passes through, so S3 returns 404 and CloudFront serves `404.html`.
- **Unit tests** in CI (Node's built-in test runner, no new dependencies), table-driven over every rule, reading the same `publish_keys.json`, plus `aws cloudfront test-function` against the published function in the PR's plan job where possible.
- Terraform: `aws_cloudfront_function` with `publish = true`, wired into D4's module.

**Acceptance:** tests cover each route class, a missing or wrong secret header, extra query parameters, a map URL with dots, a real asset, `/data/` paths, an old write URL (404) and an unknown path.

**Ready when:** D4 PR 1 applied; A14 merged (the key JSON). D6 PR 1 merged (the secret header).

**Suggested agent:** Claude.

**Week:** holiday block.

---

### D6. Shared Cloudflare root (`infra/cloudflare`)

**Goal:** the zone-wide settings, every DNS record, and the ACM certificates, in one root applied from `staging` (rounds 146, 151, 157, 158).

**Context:**
- Staging and production share one zone; the zone's settings stay hand-managed until after NSW (doc 15 §7.4). Reference the zone by id.
- **Free plan rate limiting** (Cloudflare docs, checked 2026-12-05): one rule; the expression can use only **Path** and **Verified Bot**, not the hostname; counting by IP; a 10-second period and a 10-second mitigation timeout. One rule can still list several paths, and admin triage uses different paths from the public writes, so the rule covers only the public write paths and never counts admins.

**Do, in five PRs:**
- **PR 1 (holiday block):**
  - **ACM certificates** in `us-east-1` (an aliased AWS provider, `apply-staging`): staging (`staging.democracysausage.org`) and production (`democracysausage.org`, `preview.democracysausage.org`), each with its validation records and `aws_acm_certificate_validation` in this root, so one apply issues them. Outputs: the ARNs. (Why here, not in the env roots: doc 15 §7.4, round 158.)
  - **`staging-backend.`**: if the Pi's tunnel is remotely managed (inputs §10), a proxied CNAME to the tunnel and the tunnel route in Terraform; **import the tunnel's existing configuration first,** so Terraform doesn't drop the Pi's other routes. If it's locally managed, only the CNAME, and the route is a runbook step on the Pi.
  - **The cache rule:** "use Cache-Control if present, bypass if not", scoped to `staging.` and `preview.`.
  - **The secret-header transform rule** (from `random_password`), scoped to `staging.` and `preview.` (round 157).
  - **The rate-limit rule:** path equals `/api/0.1/stalls/`, or contains `update_and_resubmit`, or equals `/api/0.1/mail/opt_out/` (the public submit, edit and opt-out paths; admin triage paths don't match); count by IP; **5 requests per 10 seconds, then block for 10 seconds; on all year** (questions 1 and 7, decided); a JSON body naming help@democracysausage.org. Changes to it apply to staging and production at once.
  - **Cloudflare Access** on `staging.`, `staging-admin.` and `preview.`: an email allowlist (variable), plus a Service Auth policy for the hand-made service token (by id, doc 19 §9) on `staging.`. Leave strict service-token authentication off.
  - **Selenium through Access** (round 158): check on staging that a request with the service token's headers returns a `CF_Authorization` cookie, and that a browser session carrying that cookie loads the site and its `/data/` files (A24 uses this). If it doesn't, add an Access bypass for the Pi's egress address (only if it's stable) and say so in the PR.
  - **Logpush:** the HTTP requests dataset, **every field**, gzipped, to D2's log bucket. The ownership challenge is two applies: the first creates the challenge, the maintainer reads the file in the S3 console and sets a repository variable, the second creates the job. No plan reads the log bucket (D1's deny).
  - **Always Online off** (round 144). Record the zone's content-rewriting settings (Rocket Loader, Email Obfuscation, Automatic HTTPS Rewrites) in the PR; they must be off for `/data/*` (doc 15 §4.1).
- **PR 2 (week of 4 Jan, the rehearsal):** the `staging.` record → staging CloudFront (from `infra/envs/staging`'s state). The hand-made record is imported with an `import` block, or deleted just before the apply. If the plan shows a replace (for example a type change), expect a gap of seconds. This is the timed rehearsal of PR 4 (D12).
- **PR 3 (the window, step 3):** `preview.` → production CloudFront (from `infra/envs/production`'s state, which exists only after the release) and `backend.` → the VM (IP from a secret), both proxied.
- **PR 4 (the window, step 9, the DNS flip; round 158):** the apex → production CloudFront and `www` (proxied), imported or deleted-then-created as rehearsed in PR 2; the `www` → apex redirect rule; the cache rule and the secret-header rule widened to the apex.
- **PR 5 (week after):** remove `preview.`'s record and Access app (its certificate name can stay).
- **No "pause submissions" rule** (post-NSW, doc 15 §13).

**Acceptance:**
- PR 1: the plan shows only the listed resources; after apply, both certificates are issued, Logpush files arrive, the rate-limit rule shows in the dashboard, a request to staging's CloudFront name without Cloudflare gets 403 (once D5 is live), and the Selenium cookie check is recorded.
- PRs 2-4: each plan shows only its records and rule changes; PR 2's apply time is recorded in the rehearsal notes.

**Ready when:** D3 merged; D2 applied (the log bucket); D4 PR 1 applied; doc 19 §9's tokens and service token; inputs §10 answered (or PR 1 lands with the CNAME only and the route as a runbook step).

**Suggested agent:** Claude.

**Week:** holiday block (PR 1); 4 Jan (PR 2); the window (PRs 3, 4); 18 Jan (PR 5).

---

### D7. Site deploy workflow

**Goal:** deploy `public-redesign` to the site bucket on merge (rounds 145, 150, 158).

**Do:**
- `.github/workflows/site_deploy.yml`: on push to `staging` or `production` touching `public-redesign/` or this workflow (it holds `VITE_API_BASE_URL`, which C22 and C25 change):
  1. build with that environment's settings (`VITE_API_BASE_URL` = `https://staging-backend.democracysausage.org/api` or `https://backend.democracysausage.org/api`, B1);
  2. upload hashed assets with `public, max-age=31536000, immutable`;
  3. upload the unhashed files from `public/` (`robots.txt`, `manifest.json`, `logo/`, `app-icon/`, `media/`, `BingSiteAuth.xml`, the Google verification file) and `404.html` with the short class (`public, max-age=5, stale-while-revalidate=30, stale-if-error=86400`);
  4. upload `index.html` (`public, max-age=0, stale-if-error=86400`);
  5. delete keys that are **both** missing from this build **and** older than 30 days.
- OIDC deploy role per environment (D1 or here), writing only its site bucket. No cache purge.
- Keep the existing Sentry release and sourcemap upload, if the current build does it.

**Acceptance:** a merge to `staging` deploys; an open tab on the previous build keeps working; a file still in the build is never deleted, however old; the workflow can't write the data bucket.

**Ready when:** D4 PR 1 applied; B1 merged (for `404.html`).

**Suggested agent:** Claude.

**Week:** holiday block.

---

### D8. Production environment

**Goal:** the production stack, written and planned before the switchover and applied by the release (round 157).

**Do:**
- `infra/envs/production/` with the same modules: buckets, CloudFront with the aliases `democracysausage.org` and `preview.democracysausage.org` and the production certificate from `infra/cloudflare`'s state, the CloudFront Function, the VM publisher user.
- Outputs: the CloudFront domain, for D6 PRs 3 and 4.
- The runbook step for the production IAM key (created by hand in the window, step 2).

**Acceptance:**
- The PR's plan (with the `plan` role, before any production apply) shows the full stack and nothing else.
- In the window: the release's apply succeeds, and `preview.` serves the site once D6 PR 3 has applied.

**Ready when:** D4's module and D5 merged; D6 PR 1 applied (the production certificate).

**Suggested agent:** Claude.

**Week:** 4 Jan (written, planned, merged to `staging`); applied in the switchover.

---

### D9. Staging checks

**Goal:** settle doc 15 §10's two Cloudflare behaviours before the switchover.

**Do, on the flipped staging (through Access with the service token), written up in the issue:**
1. Cache a file through Cloudflare, make the origin return 503 (for example a temporary function rule on a test path), and check Cloudflare serves stale for `index.html` and a short-cache file.
2. Repeat with the origin unreachable (a test hostname pointed at a dead origin) to see what 52x does.
3. Check `max-age=0` is cached and revalidated, not bypassed.
4. Brotli: fetch a points file with `Accept-Encoding: br`, `gzip` and none, and record what each gets (round 125).

**Acceptance:** results recorded in doc 15 §10 (closing those items); any header change raised as a question.

**Ready when:** D6 PR 2 applied (the rehearsal).

**Suggested agent:** Claude (the coordinating session or a short session; the maintainer runs anything needing the token).

**Week:** 4 Jan.

---

### D10. Basic load test

**Goal:** confirm the switchover stack and the write path hold a burst (doc 15 §8a).

**Do:**
- Locust scripts in `infra/loadtest/`, synthetic data only:
  - **reads:** a burst against `staging.` through Cloudflare, sending the Access service token's headers;
  - **writes:** about 200 submissions a minute (round 81) to an `is_test` election through Django.
- **Rate-limit bypass, kept simple:** the rule counts by IP and can't match a header on Free, so one Locust machine would be blocked. Run the write scenario from the Pi's own network straight to its nginx, not through Cloudflare. If that isn't possible, a short-lived PR disables the rule for the test and another re-enables it (it covers production's paths too, so keep it under an hour).
- Separately, a small burst through `staging-backend.` over the threshold, to check the rule blocks.
- Delete the test stalls afterwards.

**Acceptance:** error rate and latency reported; no 5xx from the read path; the rule's block seen.

**Ready when:** D6 PR 2 applied; A21's fixture loaded into an `is_test` election on staging.

**Suggested agent:** Claude.

**Week:** 4 Jan.

---

### D11. Sizing load test

**Goal:** decide the NSW VM and database sizes (rounds 103, 104, 140).

**Do:** a temporary production-sized clone in AWS (VM and database matching production), loaded with A21's federal-size synthetic fixture, run against Locust, then torn down. Terraform in its own short-lived root (`infra/loadtest-clone/`), applied and destroyed by CI on the maintainer's instruction (a `workflow_dispatch` with the `apply-staging` role). Include back-to-back screenshots (A13) in the scenario.

**Acceptance:** a short report with the recommended sizes and the measured headroom; the clone destroyed.

**Ready when:** A21 merged; A13 merged; after the switchover.

**Suggested agent:** Claude.

**Week:** 18 Jan to 5 Feb.

---

### D12. Switchover runbook, rehearsal and window

**Goal:** a rehearsed, timed switchover (doc 15 §9.4, rounds 71, 157, 158).

**Do:**
- **`docs/runbooks/switchover.md`:** phone-friendly numbered steps with copy-paste commands for §5.2's eleven steps, including:
  - the release PR and what each workflow does;
  - recording image digests, and the rollback before the flip;
  - the production IAM key and env changes (names only, never values);
  - installing `backend_server.conf`;
  - the one-off container for `migrate` and `backfill --force`;
  - the preview checks and the part 2 go/no-go;
  - D6 PRs 3 and 4, and importing or deleting the hand-made records;
  - the VM clean-up order (server blocks before the new nginx image);
  - pausing the Cronitor `lookup/` check;
  - the checks after.
- **`docs/runbooks/staging-refresh.md`** (or a section): refresh from production, `migrate`, then `republish_all --force` (round 158).
- **The rehearsal on staging, week of 4 Jan, timed** (round 158). Staging already runs the new code, so the rehearsal is:
  1. refresh staging from production and `migrate`;
  2. `backfill --force`, timed (§5.3), and A27's `--diff`;
  3. merge A25; on the Pi, edit the server blocks before the new nginx image starts;
  4. merge D6 PR 2 (the `staging.` flip), timed;
  5. the checks after, on `staging.` (through Access).
- Fix the runbook from what breaks, and replace §5.2's estimates with the rehearsal's times.

**Acceptance:** the rehearsal done and timed; T_backfill estimated (§5.3); every go/no-go item has a named check in the runbook.

**Ready when:** M4 and M5; A16, A25 and A27 ready to merge; D8 merged.

**Suggested agent:** Claude (the runbook and coordinating the rehearsal; the maintainer runs it).

**Week:** 4 Jan (rehearsal), 30-31 Jan (switchover).

---

### D13. `elections.json` Cronitor check

**Goal:** the NSW uptime check (doc 15 §8, round 155).

**Do:** in Cronitor (the maintainer's account): `https://democracysausage.org/data/elections.json` reachable and valid JSON every 5 minutes, alerting the current Discord channel. Retire the `lookup/` check (paused in the window; it returns 410). Keep the `current_map_image/` check. Add a third check: A23's health route on `https://backend.democracysausage.org/api/0.1/health/` every 5 minutes, alerting the same channel, so a VM or Postgres outage pages someone (round 160, question 9). Write the runbook entry.

**Acceptance:** a test alert reaches Discord from each check; stopping the backend container on staging trips the health check.

**Ready when:** the switchover done.

**Suggested agent:** none (the maintainer configures it; the issue holds the details).

**Week:** 18 Jan to 5 Feb.

---

### D14. The election runbook and the polling-day runbook

**Goal:** the maintainer can run NSW, and polling day alone, from a phone (doc 15 §8; rounds 71, 109, 120).

**Do:**
- **`docs/runbooks/election.md`:** fold `FEDERAL_ELECTIONS.md` and `STATE_ELECTIONS.md` into one election runbook with three parts: before (set up the election, load polling places on staging then production the same day with the same file, resize from D11's result), polling day, and after (resize down, stats final). Leave the old files as one-line pointers (round 120).
- **`docs/runbooks/polling-day.md`, one page:** short numbered steps and copy-paste commands, readable on GitHub mobile:
  - what alerts and where (the current Discord channel, which is the phone push; the Cronitor checks; the map image's three-failures alarm; budget emails) (round 155);
  - checking publish lag with `publish_status`, and republishing one election or all (`republish_all`);
  - the Cloudflare and AWS consoles: where to look, and the rate-limit rule;
  - **Django or the database down:** what still works (every read), what fails (submissions, edits, admin), what to tell admins, what to check when it's back (round 22);
  - problems are announced on social media only, with no site banner (round 73);
  - the polling-day change freeze (Sat 20 Mar to Mon 29 Mar): urgent fixes only, through the normal PR path, fast (rounds 37, 117).
- **The polling-day dress rehearsal (20-21 Feb)** uses both, including a federal-size load on staging before the real NSW load (round 120). Fix them from what breaks.

**Acceptance:** both pages render on GitHub mobile; every command in them was run on staging at the dress rehearsal; `docs/runbooks/README.md` links them.

**Ready when:** the switchover done; A13, A14 and D13 merged.

**Suggested agent:** Claude (the runbook; the maintainer runs the rehearsal).

**Week:** 18 Jan to 5 Feb (draft); dress rehearsal 20-21 Feb (fixes).

---

### B1. Data layer foundations: types, fixtures, URLs, `404.html` and dev setup

**Goal:** everything the other B issues build on.

**Context:**
- Today the site calls Django through RTK Query (`src/app/services/api.ts`, base `${getAPIBaseURL()}/0.1/`).
- `getAPIBaseURL()` (`src/app/utils.ts`) is **also** used for map image URLs: the `og:image` tags (`src/App.tsx:44`, `src/features/map/map.tsx:234`), `getEmbedStaticMapImageURL` (`src/features/embedBuilder/embedBuilderHelpers.ts:6`), and the points file URL (`src/features/map/openLayersMap/OpenLayersMap.tsx:375`).

**Do:**
- **TypeScript types** for `elections.json` (with the full version folder name), the upcoming file, the points file (GeoJSON with today's property names plus `cf`) and card files, matching doc 15 §4.1 and A15's output. Hand-written for NSW (round 124).
- **Fixtures:** until A15 merges, hand-written fixture files in `public-redesign/src/test-fixtures/` in that shape. Once A15 merges, replace them with A15's golden files (a copy step checked in CI), so a shape change breaks both sides (round 127).
- **A small fetch helper** for `/data/...` JSON (errors surface as today's RTK Query errors).
- **URLs:**
  - `VITE_API_BASE_URL` becomes the **write** base: `https://backend.democracysausage.org/api` in production and `https://staging-backend.democracysausage.org/api` on staging (round 148). Only the stall endpoints in `src/app/services/stalls.ts` use it after part B.
  - The map image URLs (`og:image`, the embed builder's static image) become `/api/0.1/map_image/{id}/` and `/api/0.1/current_map_image/` on the **public hostname**, written as absolute URLs (`getBaseURL()` plus the path, because crawlers need an absolute `og:image`), which the CloudFront Function rewrites to A24's images. They must not move to `backend.`.
  - The points URL moves to the published file (B3).
- **`public/404.html`:** a small branded page (the logo, "We couldn't find that page", a link home), self-contained with inline CSS, served by CloudFront's custom error response (round 152).
- **Dev:** document in `public-redesign/README.md` how to run the site against the local sink, with the dev nginx container serving `/data/` (A14) and the committed small synthetic fixture (A21) published into it. Vite proxies `/data` to that container.

**Acceptance:**
- Typecheck and build pass; the build output includes `404.html`.
- A test loads each fixture file through the helper and the types.
- `grep` shows no `getAPIBaseURL()` use outside the stall endpoints, apart from documented same-origin image paths.

**Ready when:** A0 and A1 merged. Works before A14/A15 with the hand-written fixtures.

**Suggested agent:** Claude.

**Week:** holiday block (first).

---

### B2. Elections list and upcoming elections from published files

**Goal:** the elections list and the upcoming panel read the published files (doc 15 §4.1, §5.3).

**Context:**
- `src/app/services/elections.ts`: `getElections` (`elections/public/`), `getUpcomingElections` (`elections/upcoming/`).
- Used in `AddStall.tsx`, `EditStall.tsx`, `upcomingElections.tsx` and `addStallNoLiveElection.tsx`.
- Today's live check is `isElectionLive` (`src/features/elections/electionHelpers.ts:7`).

**Do:**
- `getElections` reads `/data/elections.json` and maps entries to today's `Election` shape (plus `published_version`, the folder and file URLs).
- `getUpcomingElections` reads the upcoming file and **filters to the next 12 weeks in the browser** (rounds 129-130).
- **Port the one "open" rule** (doc 15 §5.3): open until the end of polling day in the election's state time zone. Replace `isElectionLive`'s rule with it wherever the site decides whether submissions are open.
- **Shared test vectors:** test against `shared/test-vectors/election_open.json` (A26). If A26 hasn't landed, create the file here in A26's format, and A26 reuses it.
- If `elections.json` fails to load, use today's error handling (doc 15 §4.2).

**Acceptance:** every shared vector passes in Vitest; tests over fixture elections for the 12-week filter; the pages listed above render as today.

**Ready when:** B1 merged.

**Suggested agent:** Claude.

**Week:** holiday block.

---

### B3. Points file and map drawing

**Goal:** the map draws from the published light points file.

**Context:** `OpenLayersMap.tsx:369-394` builds a `VectorSource` whose loader fetches `/0.1/map/?election_id=…&s=…` (line 375).

**Do:**
- Load the points file URL from the election's `elections.json` entry instead. Drop the `s=` cache-buster: versioned files are immutable.
- Keep today's feature properties, styling and filters (`mapFilterHelpers.ts`). The extra `cf` property is carried on each feature for B4.
- Keep the click handler's `features.slice(0, 20)` cap (`OpenLayersMap.tsx:360`, round 70).
- Expose the loaded features (or a booth index by id) for B4-B6. Reuse what the map already holds; don't fetch twice.

**Acceptance:** the map renders the fixture election with the same styling; first-map timing isn't worse than today's harness numbers (a quick manual check is enough for NSW).

**Ready when:** B1 and B2 merged.

**Suggested agent:** Claude.

**Week:** holiday block.

---

### B4. Card chunk loader and cards from chunk data

**Goal:** round 133's simple loader, and cards built from card files (doc 15 §4.2).

**Do:**
- A small module (about 40-50 lines) that:
  1. after the first draw, fetches the card files covering the view;
  2. after a pan or zoom settles (`moveend`), fetches newly visible card files;
  3. on a request for a booth's card: uses the cached file, joins its in-flight request, or fetches it; retries twice with a short backoff, then reports failure.
- No queue, priority or concurrency limit.
- **Sentry:** capture an event on the first failure and again on the final failure, with the URL, status and attempt number (round 137).
- **Card UI:** `pollingPlaceCard.tsx` and `pollingPlaceCardDrawer.tsx` get the booth from the points data and the card fields from the chunk. On final failure, show today's "hit a snag" card with Try again (round 70). If the tab's version was pruned (a 404 on its own version), show the "please reload" message (doc 15 §4.2).
- Keep `wheelchair_access_description` (the card reads `.length`, `pollingPlaceCard.tsx:422`).

**Acceptance:**
- Unit tests: cache hit, joined in-flight request, retry then success, retry then failure (two Sentry events), and the pruned version.
- The card renders the same fields as today for the fixture election.

**Ready when:** B3 merged.

**Suggested agent:** Claude (the chunk loader).

**Week:** holiday block.

---

### B5. By-ids search and polling-place permalinks in the browser

**Goal:** replace `polling_places/search/` and `polling_places/lookup/` with lookups over the points and card data.

**Context:**
- `getPollingPlaceByIdsLookup` is used by `searchByIdsStackComponent.tsx`.
- `getPollingPlaceByUniqueDetailsLookup` is used by `pollingPlaceCardDrawer.tsx`, `addStallStallCreatorForm.tsx` and `debugViewHelpers.tsx`.

**Do:**
- **By-ids:** resolve up to 20 ids from the points data, with cards from B4. Keep the cap of 20.
- **Permalink lookup:** port `find_by_lookup_terms` (`django/demsausage/app/sausage/polling_places.py:41-64`): `ec_id` first, if it's numeric and unique; then name and state, case-insensitive with `_` as a space, plus premises when given; exactly one match, otherwise not found.
- Replace both endpoints with `queryFn`s returning today's `IPollingPlace` shape, so the components stay unchanged.

**Acceptance:** unit tests for the lookup rules (ec_id, missing premises, duplicates, `_` handling, a name A22's email encoder produces); the by-ids route and a polling-place permalink work on the fixture election.

**Ready when:** B4 merged.

**Suggested agent:** Claude.

**Week:** holiday block.

---

### B6. Nearby search in the browser

**Goal:** replace `polling_places/nearby/` (doc 15 §4.2).

**Context:** `getPollingPlaceByLatLonLookup`, used by `searchComponent.tsx` (address and GPS search).

**Do:**
- Compute the nearest booths from the points data: the 50 km search, then the 1,000 km fallback, with today's result count and ordering (check `PollingPlacesNearbyViewSet`, `pollingplace_views.py:544`, for the exact limit, distance and tie-breaks).
- Cards come from B4. A `queryFn` returning today's shape.

**Acceptance:** unit tests matching Django's results for a few fixture points, including a rural point that needs the fallback.

**Ready when:** B4 merged.

**Suggested agent:** Copilot (self-contained, clear tests), or Claude if B4's interfaces are still moving.

**Week:** holiday block.

---

### B7. Stall permalink route: friendly not-found

**Goal:** old `/{election}/stalls/{id}` links fail gracefully (round 154; A22 changes the emails).

**Context:** `src/features/stalls/stallPermalink.tsx` calls `useGetPollingPlaceByStallIdLookupQuery` (`stall_lookup/`).

**Do:**
- Remove the `stall_lookup/` call.
- Show: "This link no longer works. Find the booth on the map", with a link to the election's map.
- Remove `getPollingPlaceByStallIdLookup` from `pollingPlaces.ts`.

**Acceptance:** the route renders the message for any id; no request goes to `stall_lookup/`.

**Ready when:** B1 merged.

**Suggested agent:** Copilot.

**Week:** holiday block.

---

### B8. Writes through `backend.`

**Goal:** submit, the edit-page load and resubmit work cross-origin against `backend.` (round 148).

**Context:** `src/app/services/stalls.ts`: `getStall` (`stalls/{id}/` with token and signature), `addStall` (`stalls/`), `updateAndResubmit` (`stalls/{id}/update_and_resubmit/`). `api.ts` adds `X-CSRFToken` from a cookie when one exists.

**Do:**
- The stall endpoints use the write base from B1 (`VITE_API_BASE_URL`).
- Confirm requests go without credentials (fetch's default `same-origin`), so no cookies are sent cross-origin; the CSRF header logic then does nothing (doc 15 §6.0).
- Errors still show the form's error as today.

**Acceptance:**
- Unit tests: the stall endpoints build `backend.` URLs and send no credentials.
- On staging: before the flip, from a local build pointed at `staging-backend.` (the dev origin is in staging's CORS list, A23); at the rehearsal, from `staging.`: submit a stall, open its edit link, resubmit. A preflight is visible once, then cached.

**Ready when:** B1 and A23 merged; D6's `staging-backend.` and the tunnel route live.

**Suggested agent:** Claude.

**Week:** holiday block.

---

### B9. Stats page on the published stats

**Goal:** Sausagelytics reads the published stats file (A16).

**Context:** `getElectionStats` (`elections/{id}/stats/`) is used by `src/features/sausagelytics/Sausagelytics.tsx`; types `ISausagelyticsFederalStats` and `ISausagelyticsStateStats`.

**Do:**
- `getElectionStats` reads the stats file named in the election's `elections.json` entry, through B1's helper. Same shape as today.
- Keep today's loading and error states.
- Add the stats file to B1's fixtures (from A16's golden output once it exists).

**Acceptance:** the federal and state pages render from fixture stats; no request goes to `elections/{id}/stats/`.

**Ready when:** A16 and B2 merged.

**Suggested agent:** Copilot (small, clear tests).

**Week:** 4 Jan.

---

### B10. Embeds and map image URLs

**Goal:** embeds and link previews work on the new stack.

**Do:**
- Check the embed path end to end: the embed builder (`src/features/embedBuilder/`), the embedded map route (`?embed=1`) and `isEmbedModeActive` (the screenshot service's user agent). Embeds use the same files and bundle as the main site (doc 15 §4.3). Fix anything still calling Django.
- Check the map image URLs from B1 (`og:image`, the static image link) resolve through the CloudFront Function to A24's images, including `current_map_image/` for the home page.
- Check the Selenium screenshot (A24) renders the embed page on staging through Access.

**Acceptance:** on staging after the flip: an embed of a backfilled election works in a test page on another origin; the image URLs return PNGs; a fresh publish produces a new screenshot.

**Ready when:** A16, A24 and B1-B4 merged; D5 live.

**Suggested agent:** Claude.

**Week:** 4 Jan.

---

### B11. Sentry: Web Vitals on, Session Replay removed (round 158)

**Goal:** round 109's performance sampling, without Replay.

**Where:** `src/app/sentry.ts`: `Sentry.replayIntegration({` at line 32, `tracesSampleRate: 0.25` at line 41, `replaysSessionSampleRate: 0.005` at line 48, `replaysOnErrorSampleRate: 1.0` at line 52.

**Do:**
- Remove `replayIntegration` and both replay sample rates (round 110).
- Set `tracesSampleRate` to 0.1-0.2 (round 109) with the existing `reactRouterV6BrowserTracingIntegration`, and confirm Web Vitals are reported.

**Acceptance:** the build no longer includes the Replay bundle (check the bundle size drops); a staging page load shows a transaction with Web Vitals in Sentry.

**Ready when:** A1 merged.

**Suggested agent:** Copilot.

**Week:** 4 Jan (tiny, so it ships in the switchover release, before submissions open).

---

### B12. Clean-up of retired calls

**Goal:** no code left calling retired routes.

**Do:**
- Remove the unused endpoints and helpers left after B2-B10.
- Remove the commented `lookup/` code in `appSlice.ts`.
- Update `debugViewHelpers.tsx` to the new lookups.
- `grep` the site for `0.1/` and `getAPIBaseURL`; anything left is the stall endpoints or the documented image paths.
- Update `ARCHITECTURE.md`.

**Acceptance:** typecheck, build and Biome clean; the grep result is listed in the PR.

**Ready when:** B2-B10 merged; after the switchover.

**Suggested agent:** Copilot.

**Week:** 18 Jan to 5 Feb.

---

### B13. Privacy wording (rounds 82, 145, 156)

**Goal:** the site says plainly what's collected and kept, before the switchover.

**Context:** there's no privacy page today. The add-stall forms show `AddStallFormPrivacyNotice` (`src/features/addStall/addStallStallForm/addStallFormPrivacyNotice.tsx`), used by the four stall forms. The About page is `src/features/aboutPage/`.

**Do:**
- Add a short **Privacy** section to the About page (with an anchor), covering: Google Analytics; Sentry for errors; what submitters' emails are used for (stall emails and, if they opt in, the mailing list); and **access logs, including IP addresses, kept indefinitely**. The project relies on the small-business exemption (round 156) but follows the APPs as good practice; the page needn't mention the exemption.
- Link to it from `AddStallFormPrivacyNotice`.
- Put the proposed text in the PR description for the maintainer to edit; don't merge until they approve it.

**Acceptance:** the section renders on `/about`; the notice links to it; the maintainer has approved the wording.

**Ready when:** A1 merged.

**Suggested agent:** Claude (wording needs care).

**Week:** 4 Jan.

## 7. Ways of working

Details are in doc 15 §8a and §9.2, and in doc 18. In short:
- **Issues are created in rolling batches** after PR #4646 merges (round 117):
  - **Batch 1 (weeks of 7 and 14 Dec):** A0, A1, A19, A7+A20, A4+A5, A9, A6+A10, A3+A21, and D1-D4.
  - **Batch 2 (holiday block):** A26, A12+A11, A14, A15, A24, A17, A22, A23, B1-B8, and D5-D7.
  - **Batch 3 (week of 4 Jan):** A16, A27, A25, B9-B11, B13, D8-D10, D12.
  - **Batch 4:** the rest (A13, A18's rest, B12, D11, D13, D14).
- **Routing:** each issue's **Suggested agent** line. Copilot gets the small isolated fixes (A3, A6+A10, A7+A20, A9, A18, A22, A26, B6, B7, B9, B11, B12); Claude sessions get the rest (round 118).
- **At most 2-3 build sessions at once.**
- **No weekly progress note** (round 113): ready PRs and blockers are announced in the coordinating session as they happen.
- **Each PR** opens as a draft and is marked ready only when CI is green and the review agent's and GitHub Copilot's findings are addressed: fixed, or declined in a one-line reply saying why (the review brief is in doc 18's appendix). After fixing Copilot's comments, Copilot reviews again, until a review has nothing new to act on (at most 4 rounds). Then the coordinating session messages the maintainer (round 142).
- **Agents use synthetic data only and never hold staging or production credentials** (rounds 119, 139). Anything touching real infrastructure goes through CI after merge, or through the maintainer (§4.1).
- **Releases (round 157):** everything merges to `staging`. Nothing goes to `production` until the switchover's release PR (§5).
- **Hotfixes before the switchover:** only for something urgent on production, by cherry-pick:
  1. the fix merges to `staging` first, as usual;
  2. branch from `production` (`git switch -c hotfix/<name> origin/production`) and `git cherry-pick -x <commit>` (the squash-merge commit on `staging`);
  3. if it doesn't apply cleanly because it depends on part A code production doesn't have, write a minimal production-only version and say so in the PR;
  4. open a PR into `production`; CI runs; merge. `prod_cicd.yml` builds the images, and the maintainer pulls them on the VM;
  5. at the switchover release, git usually merges a cherry-picked change cleanly; on a conflict, take `staging`'s version.
- **After the switchover,** normal promotion from `staging` to `production` resumes (doc 15 §7.4).
- **"Done" for an issue:**
  - CI green;
  - acceptance checks met;
  - golden files updated if the published shape changed;
  - `ARCHITECTURE.md` and the runbook updated where behaviour changed (round 119);
  - doc 15 updated if a decision changed (only with the maintainer's agreement).

## 8. Risks and fallbacks

| Risk | Signal | Fallback |
|---|---|---|
| Bucket 1 slips | M4 or M5 not met by 3 Jan | Move the switchover to 30-31 Jan rather than cut more (doc 18) |
| A16 slips | Not merged by about 11 Jan | Switch over without the compat copies (doc 15 §9, round 68); third-party `/api/0.1` reads fail until A16 lands, then `republish_all` fills them in. (The earlier fallback, sending those GETs to `backend.`, can't work: A23's nginx block refuses them and A25 deletes the views; round 161.) |
| **The backfill is long** | The rehearsal's T_backfill over 60 minutes | §5.3: parallel elections, stats after the flip, or an earlier start |
| **Something fails in the window before the DNS flip** | A step in §5.2 fails | Restart the containers on the recorded digests; the old site carries on; retry the next day. A12's migration only adds columns, and keeps their defaults in the database so the old code can still create elections |
| **The production apply fails in the window** | Step 1's Terraform job fails | Fix on `staging`, release again; the old site is untouched until step 6 |
| Security fixes wait on staging until the switchover | Any sign of exploitation of a known hole | Hotfix by cherry-pick (§7; question 2) |
| The rate-limit rule blocks real submitters behind a shared IP (mobile carrier, school wifi) | 429s in the Cloudflare dashboard or submitter complaints on polling day | Raise the threshold with a one-line PR (it's one rule, applied to both environments) |
| Selenium can't get through Access on staging | D6's cookie check fails | An Access bypass for the Pi's egress, if stable; else screenshots are checked on production only |
| A25's nginx image won't start | `nginx -t` fails on the VM | The runbook removes the public server blocks first; if missed, edit them and restart |
| Federal-size publish too slow | A15's timing well over about 6 s | The maintainer is consulted before choosing a fallback (doc 15 §9.3) |
| Doc 19 not done in the week of 7 Dec | M1 missed | Part D slips day for day. Part A and B1-B7 carry on. M5 is then at risk |
| Logpush needs a payment method or isn't offered | The inputs §9 check | Add a payment method, or the Worker fallback (doc 15 §7.5) |
| Microsoft login is used by admins | The Azure counts | A19 fixes it (`oid`/`tid`, pinned tenant) rather than removing it; a bigger PR in the week of 7 Dec |
| Agent PRs pile up | More than about 5 waiting for review | Pause starting new sessions; the holiday block has more review time |
| The Pi as staging is slow or offline | Staging checks fail | Fix the Pi first; the rehearsal needs staging |

## 9. Open items that affect delivery

See doc 15 §10. The ones that gate dates here:
- the Microsoft login counts (A19, week of 7 Dec);
- the Logpush account check (D6);
- the doc 19 steps (M1) and the Cloudflare tokens (week of 14 Dec);
- the Pi's tunnel management (inputs §10; D6);
- the rehearsal's backfill time (§5.3).

## 10. Questions for the maintainer

1. **Rate-limit threshold.** On Free the one rule matches by path only, so it covers the write paths on every hostname, including admin's `/api/0.1/stalls/...` calls; it counts by IP over 10 seconds and blocks for 10 seconds. **Proposed: 30 requests per 10 seconds per IP.** OK, or do admins triage faster than that from one address? **Decided (2026-12-05): the rule matches only the public submit, edit and opt-out paths (admin triage paths differ, so admins aren't counted), at 5 requests per 10 seconds per IP.**
2. **Security fixes before the switchover.** With no release until 16 January, A4+A5 (stall create and resubmit holes), A6 (email HTML injection) and A19 (possible Azure AD admin takeover) stay open on production for about five more weeks. Hotfix any of them by cherry-pick (§7) as they merge? **Suggestion:** A19 and A4+A5 at least; A19 is a one-line removal if nobody uses Microsoft login. **Decided (2026-12-05): none; all wait for the switchover release.** The details are in private draft security advisories.
3. **The window's shape.** About 3.5-4.5 hours plus the backfill, starting Saturday 16 January in the morning, with Sunday spare (§5.2). Does that suit you? **Decided: yes, but starting Saturday afternoon.**
4. **The VM's TLS certificate.** Does the certificate nginx uses on the VM cover `backend.democracysausage.org` (for example a wildcard Cloudflare origin certificate)? If not, one needs issuing before the window. **Answer: not sure,** so checking it (and issuing one if needed) is on the week-of-4-January list in §4.1.
5. **Device cloud.** Which service (or your own devices) for the real-device check on the go/no-go list? **Decided: BrowserStack.**
6. **Production deploys.** Is production updated only by pulling images on the VM by hand (`prod_cicd.yml` builds and pushes, with no deploy step)? The window's order (§5.2) depends on the old containers running until you restart them. **Confirmed: yes, images are pulled by hand on the VM;** the window order stands.
7. **The rate-limit rule out of season.** Round 4 had the firewall on "in election months"; later rounds just say "the one rate-limit rule". Keep it on all year, or switch it on only around elections? **Suggestion:** on all year. A threshold that suits admins doesn't bother anyone off-season, and there's nothing to remember to switch on. **Decided: on all year.**
8. **A status endpoint for the ops dashboard.** Round 89 said the dashboard needs only an authenticated status endpoint for NSW (per-election publish version, lag, last error); round 96 then said it can't rely on admin alone, and round 123 made a hosted collector optional. Build the endpoint for NSW? **Suggestion:** no. The laptop script already reads Postgres directly, so it can read A12's publish columns itself; decide the endpoint with the dashboard design after the branch is pushed. **Decided (round 160): no endpoint for NSW.** The laptop dashboard reads the publish columns from Postgres; consider an endpoint after NSW once it's settled where the dashboard lives.
9. **Nothing alerts on a VM outage during NSW** (found drawing doc 21 §6.3). After the switchover both Cronitor checks (`elections.json` and `current_map_image/`) are served from S3, so they keep passing when the VM or Postgres is down. The map image three-failures alarm runs on the VM, so it goes quiet too, and Sentry alert rules are deferred until after NSW. The only signal would be Sentry reports of failed submissions, which nobody is paged for. **Suggestion:** add a third Cronitor check on a cheap Django route through `backend.` (for example a `HEAD` on a health route that touches the database), alerting the same Discord channel. That is one D13 checkbox plus a tiny health view in A23. Add it, or accept the gap for NSW? **Decided (round 160): add the health check** (D13 and A23).
