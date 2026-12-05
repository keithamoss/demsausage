# 20. NSW 2027 implementation plan

Status: **draft, 2026-12-05.** For the maintainer to review before the first issues are created. It follows doc 15 through round 156.

## 1. Purpose and how to use it

- **[Doc 15](15-serverless-public-site.md) is the design: the *what*.** It's the source of truth. Where this doc and doc 15 disagree, doc 15 wins unless the maintainer says otherwise, and this doc gets fixed.
- **[Doc 18](18-part-a-issues-draft.md) holds part A's issue drafts** (Django prep), with the triage.
- **This doc is the *how and when*:** the milestones and gates, the critical path across parts A, B and D, a week-by-week plan, and the issue drafts for **part B** (the site's read path) and **part D** (infrastructure and switchover).
- **[Doc 19](19-aws-account-setup.md)** is the maintainer's AWS checklist. **[The inputs file](15-inputs-to-collect.md)** lists what's still awaited from the maintainer.
- Part C (serverless writes) is a stretch for NSW and isn't planned here (doc 15 §6.0a).

Issue drafts in this doc use doc 18's format and rules ("Rules for every issue" in doc 18 applies to B and D too, apart from the Django-specific lines). Each becomes a GitHub issue under the **NSW 2027** milestone, labelled **part-b** or **part-d**.

## 2. Milestones and gates

| # | Milestone | Date | Entry criteria (all must hold) |
|---|---|---|---|
| M0 | **Building starts** | Week of Mon 7 Dec 2026 | PR #4646 merged into `staging`; `staging` is the default branch; the first issue batch created (7) |
| M1 | **AWS account ready for Terraform** | By Fri 11 Dec | Doc 19 steps 1-5 done and sent back (account id, login type, state bucket name, MFA and alerts done) |
| M2 | **CI and infrastructure pipeline live** | End of week of 7 Dec | A0 and A1 merged; D1 applied by the maintainer; D3's plan runs on PRs |
| M3 | **Staging stack up** | End of week of 14 Dec | D2 and D4 applied to staging: site and data buckets, CloudFront serving a placeholder `index.html` at its `*.cloudfront.net` name |
| M4 | **Publishing chain complete on staging** | By Sun 3 Jan 2027 | A12+A11, A14, A15 and A17 merged; staging Django publishes every election to the staging data bucket; A15's golden files committed |
| M5 | **Part B on staging** | By Sun 3 Jan | B1-B8 merged; D5, D6 (staging hostnames) and D7 live; `staging.democracysausage.org` serves the new site from the staging stack, with writes through `staging-backend.` |
| M6 | **Switchover ready (go/no-go)** | Week of Mon 4 Jan, decided by Fri 15 Jan | A16, B9 and B10 merged; D8 (production stack) applied; D10 basic load test passed; the D12 dry run done on staging and the runbook fixed; doc 15 §9.4's go/no-go list all ticked (below) |
| M7 | **Switchover** | Sat 16 - Sun 17 Jan 2027 (fallback Sat 30 - Sun 31 Jan) | M6 passed |
| M8 | **NSW submissions open** | About Sat 6 - Sat 13 Feb | M7 done; the `elections.json` Cronitor check live (D13); NSW election set up |
| M9 | **NSW polling places loaded** | About Sat 20 Feb | Loaded on staging, then production |
| M10 | **Dress rehearsal** | Sat 20 - Sun 21 Feb, on staging | Includes a federal-size load (doc 15 §9.2); D11's sizing result applied to the NSW VM and database sizes |
| M11 | **Code freeze** | Sat 27 Feb (4 weeks before polling day) | Fixes only from here; loading and publishing fixes are exempt (rounds 102, 121) |
| M12 | **NSW polling day** | Sat 27 Mar 2027 | The polling-day runbook ready; the maintainer on call |
| M13 | **Post-NSW review** | Week after polling day | Drafted by Claude against the four success measures (doc 15 §8) |

**M6 go/no-go list** (doc 15 §9.4):
- every past election published, and spot-checked by hand (map, cards, permalinks, stats, embeds for several elections);
- the site working against production storage through a preview hostname (D8);
- `backend.` serving the write routes, with CORS and the rate-limit rule checked (A23, D6);
- Logpush delivering to the log bucket (D6);
- admin working on its host, with the Mailgun webhook repointed there (round 63);
- if part C has landed: the functions' sending path verified and a test email delivered.

## 3. Critical path and dependencies

**Critical path:** doc 19 steps → D1 → D2/D3 → D4 (staging stack) → A12+A11 → A14 → A15 → (B core on staging, with D5-D7) → A17 + A16 → D8 → D12 dry run → go/no-go → switchover.

```
Maintainer: merge #4646, doc 19 steps 1-5
        │
        ├──► A0 ─► A1 ──────────────────────────────► (CI checks every later PR)
        │
        └──► D1 bootstrap (maintainer applies) ─► D3 Terraform CI ─► D2 account baseline
                                                         │
                                                         ▼
                                                   D4 staging stack ─► D5 function ─┐
                                                         │            D6 Cloudflare ─┤
                                                         │            D7 site deploy ─┤
A12+A11 ─► A14 ─► A15 ─► A17 (backfill) ────────────────┼───────────────────────────┤
              └──► A16 (compat, stats) ──────────────────┤                           │
B1 (data layer, fixtures) ─► B2-B8 (against fixtures) ───┴──► part B on staging ◄────┘
                                                                     │
A23 (`backend.` Django/nginx) + D6 (`staging-backend.` DNS) ─► writes checked on staging
                                                                     ▼
                                    D8 production stack ─► D12 dry run ─► go/no-go ─► switchover
```

**Dependencies:**

| Item | Needs | Notes |
|---|---|---|
| Everything | A0, A1 | A0 stops agents building on dead `main`; A1 checks every PR |
| D1 bootstrap | Doc 19 steps 1-5 | The maintainer applies D1 once, from their laptop |
| D2, D3, D4 | D1 | They run through CI with the OIDC roles |
| D4 staging stack | D2 (region lock, account Block Public Access) | D4 can start in parallel and merge after D2 |
| A14 | A11, A12 | |
| A15 | A14 | |
| A16, A17 | A14; A17 also A15 | A17's `--diff` needs A16 |
| B2-B8 | B1 | B1 sets up the data layer and test fixtures |
| B on real data | A15 (shapes), A14 (local sink, dev nginx) | Until A15 merges, part B works against hand-written fixtures in A15's documented shape (doc 15 §4.1; B1). Once A15 merges, part B's tests switch to A15's golden files, and local dev publishes the committed small synthetic fixture (A21) through the local sink, served by the dev nginx container (A14) |
| Part B on staging | D4, D5, D7, D6 (staging hostname) and A14/A15 deployed to staging Django | Staging Django runs on the Pi and publishes to the staging data bucket with the staging IAM key (D4) |
| A23 manual check | D6's `staging-backend.` record and the Pi's tunnel route | See question 2 (§10) |
| B9 stats page | A16 (published stats) | |
| D6 Logpush | D4 (the log bucket) | Must exist before the switchover: no backfill |
| D8 production stack | D4 (the module), A17 run against production | |
| D12 dry run | M4, M5, D8 | |
| D11 sizing test | A21 federal-size fixture, D4's module | Decides the NSW VM and database sizes |
| A13 | A14 | Bucket 2: after the switchover |

## 4. Week-by-week plan

| Week | Part A (doc 18) | Part B | Part D | Maintainer | Gate |
|---|---|---|---|---|---|
| **Mon 7 Dec** | A0; A1 + Copilot setup + Redis swap; A19 (once the Azure counts are in); A7+A20 | — | D1 bootstrap (write; the maintainer applies), D3 Terraform CI | Merge #4646; make `staging` default; tag and delete `main`; doc 19 steps 1-5; run `azure_login_usage.sql` (counts only); apply D1; review about 5 PRs | M0, M1, M2 |
| **Mon 14 Dec** | A4+A5; A9; A6+A10; A3+A21 | — | D2 account baseline; D4 static-site module and staging env | Send the inputs (inputs file §6-9); review about 5 PRs; create the staging IAM key (D4) and put it on the Pi | M3 |
| **Mon 21 Dec to Sun 3 Jan** (holiday block) | A12+A11, A14, A15, A17, A22, A23 | B1-B8 (core read path) | D5 CloudFront Function; D6 shared Cloudflare root (staging hostnames first); D7 site deploy workflow | Create the two Cloudflare tokens and the `cloudflare-apply` environment (doc 19 §9); add `staging-backend.` to the Pi's tunnel; more reviews (holiday pace) | M4, M5 |
| **Mon 4 Jan** | A16 | B9 stats page; B10 embeds and map image URLs | D8 production stack and preview hostname; D9 staging checks; D10 basic load test; D12 dry run on staging | Create the production IAM key; review the dry-run notes; go/no-go | M6 |
| **Mon 11 Jan** | Buffer: fixes from the dry run | Buffer | D12 runbook final; D6 widened to production hostnames | Final go/no-go by Fri 15 Jan | M6 |
| **Sat 16 - Sun 17 Jan** | **Switchover** (D12) | | | Runs the switchover with the coordinating session | M7 |
| **Mon 18 Jan to Fri 5 Feb** | A13; rest of A18 | B11 Web Vitals; B12 clean-up | D13 Cronitor check; D11 sizing load test | Apply D11's sizing; set up the NSW election | M8 |
| **Feb** | Fixes | Fixes | Fixes | NSW polling places loaded (~20 Feb); dress rehearsal 20-21 Feb | M9, M10, M11 |
| **March** | Freeze: fixes only | | | Polling-day runbook; on call 27 Mar | M12 |
| **After NSW** | A2, A8 | Share card, Playwright | Shadow mode, extended load tests, content hashing | Post-NSW review | M13 |

**Compared with doc 18's schedule:**
- **The week of 11 January** wasn't listed. It's shown as a buffer for fixes from the dry run, with the final go/no-go by Friday 15 January.
- Doc 18's "D: Sentry Web Vitals" is drafted here as **B11**, because it's a change in the site.

Nothing else moves. Doc 18's schedule table now has the 11 January row too.

## 5. Part D issue drafts

The first two weeks (D1-D4) are written in full. The rest are fuller outlines, finished when their batch is created.

**Rules for every part D issue, on top of doc 18's:**
- Terraform 1.10+ with S3-native state locking (`use_lockfile = true`) and the committed `.terraform.lock.hcl`.
- Every resource tagged `project=demsausage` and `env=staging|production`.
- No secrets, account emails or origin IP addresses in the repo. Pass the VM's IP to Terraform as a GitHub Actions secret (`TF_VAR_...`): the repo is public, and committing it would expose the origin behind Cloudflare.
- Agents never apply. They write code, and the plan runs on the PR; applies happen in CI after merge (doc 15 §7.4), or by the maintainer for D1.

---

### D1. Terraform bootstrap: OIDC provider and roles

**Goal:** CI can run Terraform without long-lived keys (doc 15 §7.4; doc 19 step 6).

**Context:** the maintainer applies this once from their laptop with their Identity Center session. Everything after it runs in CI.

**Do:**
- Create `infra/bootstrap/` (its own state key in the hand-made state bucket) with:
  - the GitHub OIDC provider (`token.actions.githubusercontent.com`, audience `sts.amazonaws.com`), unless the maintainer already created it (import it then);
  - a **`plan`** role any PR or branch in `keithamoss/demsausage` can assume: read-only (`ReadOnlyAccess`, or a narrower custom policy) plus read/write on the state bucket's lock files and read on state;
  - **`apply-staging`**, trusted only from `repo:keithamoss/demsausage:ref:refs/heads/staging`, and **`apply-production`**, trusted only from `refs/heads/production`. Start with admin-level permissions limited to `ap-southeast-2` and `us-east-1`, and note in the PR what a tighter policy would need.
  - the **site-deploy** roles used by D7 (one per environment, write access to that environment's site bucket only, trusted from that branch). They can be added in D7 instead if the bucket names aren't known yet; say which in the PR.
- A `README.md` in `infra/bootstrap/` with the exact commands for the maintainer: `terraform init` with the backend, `plan`, `apply`.

**Acceptance:**
- `terraform validate` and `fmt -check` pass in CI.
- The trust policies are shown in the PR description, with the `sub` conditions spelled out.
- After the maintainer applies it, a throwaway workflow run on a PR branch can assume `plan` and run `aws sts get-caller-identity`, and can't assume `apply-staging`.

**Depends on:** doc 19 steps 1-5; A0.

**Week:** 7 Dec.

---

### D2. Account baseline (`infra/account`)

**Goal:** the account-wide guard rails from doc 19 §7 (doc 15 §7.4).

**Do:**
- `infra/account/` root, applied from `staging` with the `apply-staging` role (account-wide, not per environment), containing:
  - a CloudTrail trail for management events, all regions, into a dedicated S3 bucket (Block Public Access on, versioning on, `prevent_destroy`);
  - the region lock: allow only `ap-southeast-2` and `us-east-1` (an SCP if the account is in an Organization, otherwise an IAM permissions boundary or deny policy on the CI roles; doc 19's answer decides which);
  - account-level S3 Block Public Access;
  - default EBS encryption;
  - IAM Access Analyzer (account zone of trust);
  - the budget and anomaly monitor, **only if** the maintainer didn't create them by hand (doc 19 step 4). If they exist, leave them alone and say so.
- Default tags through the AWS provider's `default_tags`.

**Acceptance:**
- The plan on the PR shows only these resources.
- After apply, CloudTrail is logging and Access Analyzer shows no public-access findings.

**Depends on:** D1, D3.

**Week:** 14 Dec.

---

### D3. Terraform CI workflows

**Goal:** a plan on every PR, and an automatic apply on merge (doc 15 §7.4, round 150).

**Do:**
- `.github/workflows/terraform.yml`, triggered only on changes under `infra/` (and the workflow itself):
  - **on `pull_request`** to `staging` or `production`: for each changed root, `fmt -check`, `validate` and `plan`, with the `plan` role and, for `infra/cloudflare`, the read-only `CLOUDFLARE_API_TOKEN_PLAN`. Post the plan summary as a PR comment, or into the job summary. Skip cleanly on fork PRs, which get no OIDC token.
  - **on `push`** to `staging`: apply `infra/account`, `infra/envs/staging` and **`infra/cloudflare`** (the shared root applies from `staging`, round 151), using `apply-staging` and the `cloudflare-apply` environment's edit token for Cloudflare.
  - **on `push`** to `production`: apply `infra/envs/production` with `apply-production`.
  - Concurrency groups per root, so two applies never overlap.
- Pin actions by version. No Dependabot for Terraform or Actions (round 152).
- `infra/README.md`: the layout, which branch applies which root, and how to add a root.

**Acceptance:**
- A no-op PR shows a clean plan.
- A merge to `staging` applies only the staging-side roots.
- The Cloudflare edit token is used only in jobs that name the `cloudflare-apply` environment.

**Depends on:** D1. The Cloudflare parts need doc 19 §9's tokens; until then, the Cloudflare jobs are skipped with a clear message.

**Week:** 7 Dec.

---

### D4. Static-site module and the staging environment

**Goal:** the staging read stack: buckets, CloudFront and the VM's publishing user (doc 15 §7.1, §7.4).

**Do:**
- `infra/modules/static_site/`, reusable for production and, later, admin:
  - **site bucket** and **data bucket**, private, bucket owner enforced, SSE-S3;
  - **CloudFront** with OAC to both buckets, **price class All**, no Origin Shield; behaviours: default → site bucket, `/data/*` and `/api/0.1/*` → data bucket;
  - CloudFront's OAC policy also grants **`s3:ListBucket`**, so missing files are real 404s (round 145);
  - a cache policy that **honours origin `Cache-Control`** (minimum TTL 0), with query strings excluded from the cache key (the function rewrites the path first);
  - **error caching about 10 s**, and a custom error response serving `/404.html` with status 404 (round 152);
  - an ACM certificate in `us-east-1` for the environment's hostname, validated by DNS records created in Cloudflare by this root (doc 15 §7.4: each environment's DNS records live in its own root);
  - **CloudFront standard logs** to a log bucket with a 30-day expiry;
  - a hook for the CloudFront Function's ARN (filled by D5).
- `infra/modules/vm_publisher_user/`: an IAM user that can `PutObject`, `DeleteObject` and `ListBucket` on that environment's data bucket only. **No access key in Terraform:** the maintainer creates it by hand in the console (round 150).
- **The access-log bucket** for Logpush (used by D6): one per account, Block Public Access on, gzipped objects moving to Glacier Instant Retrieval after 90 days, no expiry, `prevent_destroy` (rounds 145, 150).
- **`prevent_destroy`** on the data bucket and the access-log bucket.
- `infra/envs/staging/` using the modules for `staging.democracysausage.org`. Don't point the staging DNS name at CloudFront yet: D6 does that, after the site works on the CloudFront name.

**Acceptance:**
- The plan shows the expected resources. After apply, a file uploaded by hand to the site bucket is served at the `*.cloudfront.net` name; a missing file returns 404 with `404.html`; a direct S3 URL is denied.
- The maintainer creates the staging IAM key and puts it in the Pi's secrets env file (the runbook step is written in this PR).

**Depends on:** D2 (can be built in parallel), D3.

**Week:** 14 Dec.

---

### D5. The CloudFront Function (outline)

**Goal:** the one function from doc 15 §3 and §4.3 (rounds 145, 146, 149).

**Do:**
- `infra/cloudfront-function/index.js` (runtime `cloudfront-js-2.0`, under 10 KB), on viewer request, attached to every behaviour:
  - **403** if the secret origin header is missing or wrong. The value is injected at build time from Terraform (`random_password` in `infra/cloudflare`, read by each environment's root through `terraform_remote_state` or a variable).
  - **Compat query rewrites:** `/api/0.1/map/?election_id=N`, `export`, `elections/public/`, `elections/upcoming/`, `elections/{id}/stats/`, `map_image/`, `map_image/{id}/`, `current_map_image/` → the file paths A16 writes. Ignore other parameters (such as `s=`).
  - **Deep links:** the app's route shapes from `public-redesign/src/app/routing/routes.tsx` → `/index.html`: `/elections`, `/sausagelytics/...`, `/embed`, `/about`, `/media`, `/add-stall/...`, `/edit-stall/...`, `/debug`, and the election routes (`/:election_name`, `/:election_name/m/...`, `/place/...`, `/gps/...`, `/by_ids/...`, `/search/...`, `/polling_places/...`, `/stalls/:stall_id/`). Paths with a file extension pass through.
  - **410** with the JSON body (doc 15 §4.3, help@democracysausage.org) for the retired third-party GETs: `polling_places/nearby/`, `lookup/`, `search/`, `stall_lookup/`. Old write URLs on the public hostname aren't matched: they fall through to a plain 404 (round 149).
- **Unit tests** in CI (Node's built-in test runner, no new dependencies), table-driven over every rule, plus `aws cloudfront test-function` against the published function in the PR's plan job where possible.
- Terraform: `aws_cloudfront_function` with `publish = true`, wired into D4's module.

**Acceptance:** the tests cover each route class, a missing secret header, extra query parameters, and an unknown path.

**Depends on:** D4; A16's file paths (agree them in A16's PR, or put them in a shared constant both read).

**Week:** holiday block.

---

### D6. Shared Cloudflare root (`infra/cloudflare`) (outline)

**Goal:** the zone-wide settings, owned by one root applied from `staging` (rounds 146, 151).

**Do:**
- Import nothing that exists today except what Terraform must own (the existing zone settings and DNS stay hand-managed until after NSW, doc 15 §7.4). Reference the zone by id.
- **DNS:** `staging-backend.` and `backend.` (proxied, to the Pi's tunnel and to the VM respectively; the VM's IP from a secret, see the part D rules); `staging.` → staging CloudFront once D4 and B are ready; the apex → production CloudFront only at the switchover (D12).
- **Rules, environment-neutral and scoped by hostname** (each names its hostnames in its expression):
  - one cache rule: cache `/data/*`, `/api/0.1/*` and the site files, "use Cache-Control if present, bypass if not";
  - the transform rule adding the secret origin header (from `random_password`);
  - **the one rate-limit rule** on `backend.` and `staging-backend.` for `/api/0.1/stalls*` and the opt-out route (round 148);
  - the `www` → apex redirect (production hostname only, enabled at the switchover);
  - the **disabled** "pause submissions" rule (round 110);
  - **Always Online off** (round 144); content-rewriting features off for `/data/*` (doc 15 §4.1).
- **Cloudflare Access** on `staging.` and `staging-admin.` (email allowlist), with a service token for automated tests (round 141).
- **Logpush:** the HTTP requests dataset, **every field**, gzipped, to D4's access-log bucket (with S3's ownership challenge). Created before the switchover; it doesn't backfill (round 145).
- **Rollout:** the staging hostnames first; production hostnames are added in a second PR (doc 15 §7.4's two-step rule).

**Acceptance:** the plan shows only the listed resources; after apply on staging, Logpush files arrive in the bucket, the rate-limit rule shows in the dashboard, and a request to staging's CloudFront without Cloudflare gets 403.

**Depends on:** D3; D4 (the log bucket); doc 19 §9 tokens; the tunnel route (question 2).

**Week:** holiday block (staging), week of 11 Jan (production hostnames).

---

### D7. Site deploy workflow (outline)

**Goal:** deploy `public-redesign` to the site bucket on merge (rounds 145, 150).

**Do:**
- `.github/workflows/site_deploy.yml`: on push to `staging` or `production` touching `public-redesign/`:
  1. build with that environment's settings (`VITE_API_BASE_URL` = `https://staging-backend.democracysausage.org/api` or the production equivalent, B1);
  2. upload hashed assets with `public, max-age=31536000, immutable`;
  3. upload `index.html` (`public, max-age=0, stale-if-error=86400`) and `404.html`;
  4. delete assets older than 30 days.
- OIDC deploy role per environment (D1 or here), writing only its site bucket. No cache purge.
- Existing Sentry release and sourcemap upload, if the current build does it, kept.

**Acceptance:** a merge to `staging` deploys; an open tab on the previous build keeps working; the workflow can't write the data bucket.

**Depends on:** D4.

**Week:** holiday block.

---

### D8. Production environment and preview hostname (outline)

**Goal:** the production stack ready before the switchover.

**Do:**
- `infra/envs/production/` with the same modules for `democracysausage.org`.
- A **preview hostname** (name chosen in the PR, for example `preview.democracysausage.org`) pointing at production CloudFront through Cloudflare, behind Access, for the go/no-go check against production storage.
- The production IAM key, created by hand by the maintainer, on the VM.
- Run A17's backfill against production storage (the maintainer runs the command), and spot-check through the preview hostname.

**Acceptance:** the go/no-go items that need production storage can be checked through the preview hostname.

**Depends on:** D4, D5, D7; A17.

**Week:** 4 Jan.

---

### D9. Staging checks (outline)

**Goal:** settle doc 15 §10's two Cloudflare behaviours before the switchover.

**Do, on staging, written up in the PR or issue:**
1. Cache a file through Cloudflare, make the origin return 503 (for example a temporary function rule on a test path), and check Cloudflare serves stale for `index.html` and a short-cache file.
2. Repeat with the origin unreachable (a test hostname pointed at a dead origin) to see what 52x does.
3. Check `max-age=0` is cached and revalidated, not bypassed.
4. Brotli: fetch a points file with `Accept-Encoding: br`, `gzip` and none, and record what each gets (round 125).

**Acceptance:** results recorded in doc 15 §10 (closing those items) and any header change raised as a question.

**Depends on:** D4-D6.

**Week:** 4 Jan.

---

### D10. Basic load test (outline)

**Goal:** confirm the switchover stack and the write path hold a burst (doc 15 §8a).

**Do:** Locust scripts in `infra/loadtest/` (or `loadtest/`): a read burst against staging through Cloudflare (with the Access service token), and submissions through `staging-backend.` to Django, about 200 a minute (round 81). Synthetic data only.

**Acceptance:** error rate and latency reported; no 5xx from the read path.

**Depends on:** M5.

**Week:** 4 Jan.

---

### D11. Sizing load test (outline)

**Goal:** decide the NSW VM and database sizes (rounds 103, 104, 140).

**Do:** a temporary production-sized clone in AWS (VM and database matching production), loaded with the federal-size synthetic fixture (A21), run against Locust, then torn down. Terraform in its own short-lived root, applied and destroyed by CI on the maintainer's instruction.

**Acceptance:** a short report with the recommended sizes and the measured headroom.

**Depends on:** A21; D4's patterns.

**Week:** 18 Jan to 5 Feb.

---

### D12. Switchover runbook, dry run and DNS flip (outline)

**Goal:** a rehearsed, timed switchover (doc 15 §9.4, round 71).

**Do:**
- `docs/runbooks/switchover.md`: phone-friendly numbered steps covering:
  - backfill;
  - the go/no-go checks;
  - repointing the Mailgun webhook;
  - the DNS change in D6's second PR (apex and `www` to production CloudFront);
  - removing the memcached-backed routes and the public-redesign build from the production nginx image (hand-maintained server blocks on the VM);
  - removing Django's public-only read views;
  - the memcached change;
  - the checks afterwards.
- **Dry run on staging** in the week of 4 Jan, timed, and the runbook fixed from what breaks.

**Acceptance:** the dry run is done and timed; every go/no-go item has a named check.

**Depends on:** M4, M5, D8.

**Week:** 4 Jan (dry run), 16-17 Jan (switchover).

---

### D13. `elections.json` Cronitor check (outline)

**Goal:** the NSW uptime check (doc 15 §8, round 155).

**Do:** in Cronitor (the maintainer's account): `elections.json` reachable and valid JSON every 5 minutes, alerting the current Discord channel. Retire the `lookup/` check (it returns 410). Keep the `current_map_image/` check. Write the runbook entry.

**Week:** 18 Jan to 5 Feb (the maintainer configures it; the issue holds the details).

## 6. Part B issue drafts

The holiday-block work (B1-B8) is written in full; the rest are outlines.

**Rules for every part B issue, on top of doc 18's:**
- Work in `public-redesign/`. Keep RTK Query: point the endpoints at the published files with `queryFn`s, rather than adding a new data library (doc 15 §4.2).
- Switch outright. There's no runtime flag for today's API (round 109).
- Don't change the look or behaviour of the UI except where the issue says so.
- `pnpm` typecheck, build and Biome clean. Tests run against the fixture files (B1).
- Same-origin `/data/...` paths only (round 51).

---

### B1. Data layer foundations: types, fixtures, URLs and dev setup

**Goal:** everything the other B issues build on.

**Context:**
- Today the site calls Django through RTK Query (`src/app/services/api.ts`, base `${getAPIBaseURL()}/0.1/`).
- `getAPIBaseURL()` (`src/app/utils.ts`) is **also** used for map image URLs:
  - the `og:image` tags in `src/App.tsx:44` and `src/features/map/map.tsx:234`;
  - `getEmbedStaticMapImageURL` in `src/features/embedBuilder/embedBuilderHelpers.ts:6`;
  - the points file URL in `src/features/map/openLayersMap/OpenLayersMap.tsx:375`.

**Do:**
- **TypeScript types** for `elections.json`, the upcoming file, the points file (GeoJSON with today's property names plus `cf`) and card files, matching doc 15 §4.1 and A15's output. Hand-written for NSW (round 124).
- **Fixtures:** until A15 merges, hand-written fixture files in `public-redesign/src/test-fixtures/` (or similar) in that shape, generated from a few booths of the shape in doc 15 §4.1. Once A15 merges, replace them with A15's golden files (a symlink or a copy step), so a shape change breaks both sides (round 127).
- **A small fetch helper** for `/data/...` JSON (errors surface as today's RTK Query errors).
- **URLs:**
  - `VITE_API_BASE_URL` becomes the **write** base: `https://backend.democracysausage.org/api` in production and `https://staging-backend.democracysausage.org/api` on staging (round 148). Only the stall endpoints in `src/app/services/stalls.ts` use it after part B.
  - The map image URLs (`og:image`, the embed builder's static image) become **same-origin** `/api/0.1/...` paths on the public hostname, where A16's copies are served. They must not move to `backend.`, which serves write routes only.
  - The points URL moves to the published file (B3).
- **Dev:** document in `public-redesign/README.md` (or `DEV_WORKFLOWS.md`) how to run the site against the local sink, with the dev nginx container serving `/data/` (A14), publishing the committed small synthetic fixture (A21). Vite proxies `/data` to that container.

**Acceptance:**
- Typecheck and build pass.
- A test loads each fixture file through the helper and the types.
- `grep` shows no `getAPIBaseURL()` use outside the stall endpoints, apart from documented same-origin image paths.

**Depends on:** A0, A1. Works before A14/A15 with the hand-written fixtures.

**Week:** holiday block (first).

---

### B2. Elections list and upcoming elections from published files

**Goal:** the elections list and the upcoming panel read the published files (doc 15 §4.1, §5.3).

**Context:**
- `src/app/services/elections.ts`: `getElections` (`elections/public/`), `getUpcomingElections` (`elections/upcoming/`).
- Used in `AddStall.tsx`, `EditStall.tsx`, `upcomingElections.tsx` and `addStallNoLiveElection.tsx`.

**Do:**
- `getElections` reads `/data/elections.json` and maps entries to today's `Election` shape (plus `published_version` and the file URLs).
- `getUpcomingElections` reads the upcoming file and **filters to the next 12 weeks in the browser** (rounds 129-130).
- **Port the one "open" rule** (doc 15 §5.3): open until the end of polling day in the election's state time zone. Use it wherever the site decides whether submissions are open. Unit-test it across time zones and the midnight boundary.
- If `elections.json` fails to load, use today's error handling (doc 15 §4.2).

**Acceptance:** tests over fixture elections for the 12-week filter and the open rule; the pages listed above render as today.

**Depends on:** B1.

**Week:** holiday block.

---

### B3. Points file and map drawing

**Goal:** the map draws from the published light points file.

**Context:** `OpenLayersMap.tsx:369-394` builds a `VectorSource` whose loader fetches `/0.1/map/?election_id=…&s=…`.

**Do:**
- Load the points file URL from the election's `elections.json` entry instead. Drop the `s=` cache-buster: versioned files are immutable.
- Keep today's feature properties, styling and filters (`mapFilterHelpers.ts`). The extra `cf` property is carried on each feature for B4.
- Keep the click handler's `features.slice(0, 20)` cap (`OpenLayersMap.tsx:360`, round 70).
- Expose the loaded features (or a booth index by id) for B4-B6. Reuse what the map already holds; don't fetch twice.

**Acceptance:** the map renders the fixture election with the same styling; first-map timing isn't worse than today's harness numbers (a quick manual check is enough for NSW).

**Depends on:** B1, B2.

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

**Depends on:** B3.

**Week:** holiday block.

---

### B5. By-ids search and polling-place permalinks in the browser

**Goal:** replace `polling_places/search/` and `polling_places/lookup/` with lookups over the points and card data.

**Context:**
- `getPollingPlaceByIdsLookup` is used by `searchByIdsStackComponent.tsx`.
- `getPollingPlaceByUniqueDetailsLookup` is used by `pollingPlaceCardDrawer.tsx`, `addStallStallCreatorForm.tsx` and `debugViewHelpers.tsx`.

**Do:**
- **By-ids:** resolve up to 20 ids from the points data, with cards from B4. Keep the cap of 20.
- **Permalink lookup:** port `find_by_lookup_terms` (`django/demsausage/app/sausage/polling_places.py:41-64`):
  - `ec_id` first, if it's numeric and unique;
  - then name and state, case-insensitive with `_` as a space, plus premises when given;
  - exactly one match, otherwise not found.
- Replace both endpoints with `queryFn`s returning today's `IPollingPlace` shape, so the components stay unchanged.

**Acceptance:** unit tests for the lookup rules (ec_id, missing premises, duplicates, `_` handling); the by-ids route and a polling-place permalink work on the fixture election.

**Depends on:** B4.

**Week:** holiday block.

---

### B6. Nearby search in the browser

**Goal:** replace `polling_places/nearby/` (doc 15 §4.2).

**Context:** `getPollingPlaceByLatLonLookup`, used by `searchComponent.tsx` (address and GPS search).

**Do:**
- Compute the nearest booths from the points data: the 50 km search, then the 1,000 km fallback, with today's result count and ordering (check `polling_places/nearby/` in Django for the exact rules: limit, distance and tie-breaks).
- Cards come from B4.
- A `queryFn` returning today's shape.

**Acceptance:** unit tests matching Django's results for a few fixture points, including a rural point that needs the fallback.

**Depends on:** B4.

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

**Depends on:** B1.

**Week:** holiday block.

---

### B8. Writes through `backend.`

**Goal:** submit, the edit-page load and resubmit work cross-origin against `backend.` (round 148).

**Context:** `src/app/services/stalls.ts`: `getStall` (`stalls/{id}/` with token and signature), `addStall` (`stalls/`), `updateAndResubmit` (`stalls/{id}/update_and_resubmit/`). `api.ts` adds `X-CSRFToken` from a cookie when one exists.

**Do:**
- The stall endpoints use the write base from B1 (`VITE_API_BASE_URL`).
- Confirm requests go without credentials (fetch's default `same-origin`), so no cookies are sent cross-origin; the CSRF header logic then does nothing (doc 15 §6.0).
- Errors still show the form's error as today.

**Acceptance:** on staging, once A23 and D6's `staging-backend.` exist: submit a stall, open its edit link, resubmit. A CORS preflight is visible once, then cached.

**Depends on:** B1, A23, D6 (staging).

**Week:** holiday block.

---

### B9. Stats page on the published stats (outline)

**Goal:** Sausagelytics reads the published stats file (A16).

**Do:** `getElectionStats` (`elections/{id}/stats/`, used by `src/features/sausagelytics/Sausagelytics.tsx`) reads the stats file named in the election's `elections.json` entry. Same shape as today (`ISausagelyticsFederalStats`, `ISausagelyticsStateStats`).

**Acceptance:** the federal and state pages render from fixture stats.

**Depends on:** A16; B2.

**Week:** 4 Jan.

---

### B10. Embeds and map image URLs (outline)

**Goal:** embeds and link previews work on the new stack.

**Do:**
- Check the embed path end to end: the embed builder (`src/features/embedBuilder/`), the embedded map route and `isEmbedModeActive` (the screenshot service's user agent). Embeds use the same files and bundle as the main site (doc 15 §4.3).
- Check the map image URLs from B1 (`og:image`, the static image link) resolve through the CloudFront Function to A16's files.

**Acceptance:** an embed of the fixture election works on staging, and the image URLs return images.

**Depends on:** A16, B1-B4. Also see question 1 (§10) on map images reaching storage.

**Week:** 4 Jan.

---

### B11. Sentry Web Vitals, no Replay (outline)

**Goal:** round 109's performance sampling.

**Do:** in `src/app/sentry.ts`, set `tracesSampleRate` to about 0.1-0.2 with the existing `reactRouterV6BrowserTracingIntegration`; confirm Web Vitals are reported. Don't add Session Replay (round 110).

**Week:** 18 Jan to 5 Feb.

---

### B12. Clean-up of retired calls (outline)

**Goal:** no code left calling retired routes.

**Do:**
- Remove the unused endpoints and helpers left after B2-B9.
- Remove the commented `lookup/` code in `appSlice.ts`.
- Update `debugViewHelpers.tsx` to the new lookups.
- `grep` the site for `0.1/` and `getAPIBaseURL`.
- Update `ARCHITECTURE.md`.

**Week:** 18 Jan to 5 Feb.

## 7. Ways of working

Details are in doc 15 §8a and §9.2, and in doc 18. In short:
- **Issues are created in rolling batches** after PR #4646 merges (round 117):
  - **Batch 1 (weeks of 7 and 14 Dec):** A0, A1, A19, A7+A20, A4+A5, A9, A6+A10, A3+A21, and D1-D4.
  - **Batch 2 (holiday block):** A12+A11, A14, A15, A17, A22, A23, B1-B8, and D5-D7.
  - **Batch 3:** the rest.
- **Routing:**
  - Copilot gets the small isolated fixes (A7, the Redis swap, A9, A6+A10).
  - Claude sessions get the rest: A0, A1, A3, A4+A5, A19, the publishing chain, part B and part D (round 118).
- **At most 2-3 build sessions at once.**
- **Each PR** opens as a draft and is marked ready only when CI is green and the review agent's findings are fixed. Then the coordinating session messages the maintainer (round 142).
- **Agents use synthetic data only and never hold staging or production credentials** (rounds 119, 139). Anything touching real infrastructure goes through CI after merge, or through the maintainer.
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
| A16 slips | Not merged by about 11 Jan | A temporary CloudFront behaviour sends those GETs to `backend.`, whose nginx block allows them, until A16 lands (round 153) |
| Federal-size publish too slow | A15's timing well over about 6 s | The maintainer is consulted before choosing a fallback (doc 15 §9.3) |
| Doc 19 not done in the week of 7 Dec | M1 missed | Part D slips day for day. Part A and B1-B7 carry on, since they don't need AWS. M5 is then at risk |
| Logpush needs a payment method or isn't offered | The inputs §9 check | Add a payment method, or the Worker fallback (doc 15 §7.5) |
| Microsoft login is used by admins | The Azure counts | A19 fixes it (`oid`/`tid`, pinned tenant) rather than removing it; a bigger PR in the week of 7 Dec |
| Agent PRs pile up | More than about 5 waiting for review | Pause starting new sessions; the holiday block has more review time |
| The Pi as staging is slow or offline | Staging checks fail | Fix the Pi first; the dry run needs staging |

## 9. Open items that affect delivery

See doc 15 §10. The ones that gate dates here:
- the Microsoft login counts (A19, week of 7 Dec);
- the Logpush account check (D6);
- the doc 19 steps (M1);
- the two Cloudflare tokens (D3's Cloudflare jobs, D6).

## 10. Questions for the maintainer

1. **Map images after memcached goes.** Today `task_generate_election_map_screenshot` (`django/demsausage/rq/jobs.py:71`) writes the PNG to memcached (`cache.set(get_election_map_png_cache_key(...))`), and memcached is removed at the switchover. No part A issue writes map images to the data bucket (A12 adds `map_image_key`, A13 is after the switchover, and A16 only says the image routes are served). The map image must work at the switchover (doc 15 §9.3). **Suggestion:** add "the screenshot job writes the image through the sink, with the branded fallback card for new elections" to A16, or make it a small new A24 in the holiday block. Which do you prefer?
2. **`staging-backend.` on the Pi.** Staging Django runs on the Pi behind Cloudflare Tunnel. `staging-backend.` needs a route in that tunnel. Is the tunnel's config managed in the Cloudflare dashboard (then D6 can add it in Terraform) or in a config file on the Pi (then it's a maintainer step)?
3. **Preview hostname for the go/no-go:** is `preview.democracysausage.org` fine, behind Access?
4. **The week of 11 January** isn't in doc 18's schedule. This plan treats it as a buffer for fixes from the dry run, with the final go/no-go by Friday 15 January. OK?
