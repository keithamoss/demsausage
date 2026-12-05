# 18. Part A issues (draft for review)

Status: **draft, 2026-12-04.** For the maintainer to edit before any issues are created (round 105). Once agreed, each becomes a GitHub issue under the **NSW 2027** milestone with the label **part-a**.

**The cross-part plan** (milestones, critical path, week-by-week, and the part B and D issues) is [doc 20](20-nsw-implementation-plan.md).

**How to read this:**
- Each issue is written to be picked up cold by Claude or GitHub Copilot.
- Line numbers were checked on the `claude/magical-johnson-9w2hp8` branch on 2026-12-04. Re-check them before editing: they drift.
- "Doc 15" means `docs/modernisation/15-serverless-public-site.md`. It reaches `staging` with the docs PR.
- The numbers group issues by topic. **The working order is the schedule under "Triage"** (round 116).

**Rules for every issue:**
- One PR per issue, small and reviewable. Branch from **`staging`** (the working branch; `main` is dead).
- Django stays on **4.2**. Add no new dependencies unless the issue says so.
- Each behaviour change comes with tests (pytest, in `django/tests/`). `ruff check` and `ruff format` must be clean.
- Nothing may change what the public site or admin sees, unless the issue says so. Part A ships to production early, before the switchover.
- Don't log or commit personal data: emails, IPs, or `stall.source` values.
- Agents never get staging or production credentials (round 119).
- Where behaviour changes, update `ARCHITECTURE.md` and the runbook in the same PR (round 119).

---

## Triage for the 16-17 January switchover (round 115)

A recommendation for the maintainer to confirm. It covers parts A, B and the read side of D, about 6 weeks away at 3-5 reviews a week plus the Christmas block.

**Buckets:**
- **1. Before the switchover:** the switchover can't happen without it.
- **2. Before NSW submissions open (6-13 February):** it protects or improves the NSW period, but doesn't block the switchover.
- **3. Defer to after NSW:** not needed for the NSW baseline.

| Item | Bucket | Why |
|---|---|---|
| A0 automation to `staging`, `AGENTS.md` | 1 (first) | An hour of work; stops agents building on dead `main` |
| A1 Django tests in CI | 1 (first) | Checks every later PR |
| A23 `backend.` hostname: Django and nginx | 1 | The site's writes go there at the switchover (round 148); nothing else owns the Django and nginx side |
| A22 stall emails link to booths | 1 | Tiny. Without it, every NSW stall email's permalink leads to not-found after the switchover (round 154) |
| A19 Azure AD login | 1, or sooner | Possible admin takeover today. If the query shows nobody uses Microsoft, it's a one-line removal |
| A18 Redis image swap | 1 (early) | `bitnami/redis:6.2-debian-10` can't be pulled, so a fresh deploy or rebuild could fail |
| A18 other small fixes | 2 | Tiny; the dry-run removal follows A11 |
| A3 client IP helper | 1 | Today's parsing 500s on any extra proxy hop or a missing header; writes move to `backend.` at the switchover (doc 15 §6.0) |
| A11 after-commit queueing and data version | 1 | Publishing correctness |
| A12 publish-state columns | 1 | A11, A14 and the publish-lag runbook command need them |
| A14 publisher, sinks, `elections.json` | 1 | The switchover itself |
| A15 points and card files | 1 | The switchover itself. **Defer content-hashing:** write each version's card files in full (already on the cut list) |
| A17 backfill (publish every past election) | 1 | Past elections, permalinks and embeds need files. Its `--diff` runs once A16 lands, still before the switchover |
| A4 stall create allow-list | 1 (early, with A5) | Fixes a live hole now; changes serializers the publisher reuses, so it should land before A15/A16 |
| A5 resubmit status | 1 (early, with A4) | Same serializers as A4; one PR |
| A6 email escaping | 1 (early, with A10) | A live phishing risk; same send path as A10; one PR |
| A7 constant-time checks | 1 (early) | Small and independent |
| A9 hide `stall.source` | 1 (early) | Today's API publishes it now; the base serializer change shapes A16's compat copies, so it goes before them |
| A10 staging allowlist and timeouts | 1 (early, with A6) | Same send path as A6 |
| A16 compat copies and stats | **1** (round 153) | Lands before the switchover (week of 4 Jan), so nothing public needs Django reads afterwards. If it slips: a temporary CloudFront behaviour sends those GETs to `backend.` until it lands. Stats must be live for NSW |
| A13 screenshot split and second queue | 2 | Keeps publishing fast while screenshots run; relies on the existing RQ deduplication, so there's no throttling code (round 135) |
| A8 stall ULIDs | **3** | Only part C's edit links need them, and part C is a stretch. Today's permalinks and links keep working |
| A2 Python 3.12 | **3** | Not needed for reads or the NSW baseline. Python 3.10 has been end-of-life since October 2026, accepted like Django 4.2 (round 107) |
| B: map, cards, lookup, by-ids, nearby, `elections.json`, permalinks | 1 | The read path |
| B: embeds and stats page reading the new files | 2 | Must work for NSW; Django serves them until then |
| B: per-election share card | 3 | Already allowed to slip |
| D: account, state, OIDC, data and site buckets, CloudFront and its function, Cloudflare rules, `/api/0.1` rewrites, `backend.` hostname, Logpush | 1 | The switchover itself |
| D: basic load test (read burst, submissions through Django) | 1 | Keep |
| D: shadow mode, extended load-test scenarios | **3** | Already on the cut list |
| D: the `elections.json` Cronitor check | 2 | Needed by polling day, not the switchover. Other alarms and paging wait until after NSW (round 155) |
| D: Sentry Web Vitals (round 109) | 2 | Small |
| D: sizing load test on a production-sized clone (round 104) | 2 | Decides the NSW resize |

**Net effect:** bucket 1 is about 18-22 PRs, which fits 6 weeks with the Christmas block, leaving margin. Deferring A2 and A8 saves the two riskiest part A items: the dependency churn in A2, and the migration and backfill in A8.

**Schedule (round 116):** paired issues ship as one PR, so a normal week has 4-5 reviews.

| Week | Part A | Parts B and D (parallel) |
|---|---|---|
| 7 Dec | A0; A1 + Copilot setup + Redis swap (one PR); A19 (once the Azure query is in); A7+A20 (one PR) | Terraform bootstrap and account baseline, after the doc 19 steps |
| 14 Dec | A4+A5; A9; A6+A10; A3+A21 (one PR each pair) | Staging buckets and CloudFront |
| 21 Dec to 3 Jan (holiday block) | A12+A11, A14, A15, A17, A22, A23 | B core read path (against fixture files shaped like A15's output); Cloudflare rules, `/api/0.1` rewrites, `backend.` hostname and the site's API base URL, Logpush |
| 4 Jan | A16 (moved before the switchover, round 153) | Stats page and embeds on the new files; basic load test, a switchover dry run on staging, go/no-go |
| 11 Jan | Buffer: fixes from the dry run | Final go/no-go by Fri 15 Jan (doc 20) |
| 16-17 Jan | **Switchover** | |
| 18 Jan to 6 Feb | A13, rest of A18 | The `elections.json` Cronitor check, Web Vitals, sizing load test |
| After NSW | A2, A8 | Shadow mode, extended load tests, content hashing, share card |

**Dependencies:**
- A0 and A1 come first.
- The publishing chain is in order: A12+A11 → A14 → A15 → A17. A16 needs A14.
- A18's dry-run removal needs A11.
- Everything else stands alone.

**If bucket 1 still slips:** move to 30-31 January rather than cut more. That's the last weekend before submissions open.

---

## A0. Point repository automation at `staging` (round 106)

**Goal:** the live code gets dependency alerts, update PRs and code scanning again, and agents start from the right branch.

**Context:**
- `main` is dead but is the GitHub default branch.
- Dependabot, its auto-merge workflow, CodeQL and `linkage_diff_tests.yml`'s push trigger all target `main`.
- Live code uses uv (`django/uv.lock`) and pnpm (`public-redesign`, `admin-redesign`). `dependabot.yml` names pip for `/django` and npm for the CRA `/admin`.

**Do:**
- **Maintainer, GitHub settings:** make `staging` the default branch. Then tag `main` (for example `archive/main-2026-12`) and delete the branch (round 108). Leave the old Dependabot PRs and alerts alone.
- **`dependabot.yml`:**
  - `uv` for `/django`;
  - `npm` (which handles pnpm) for `/public-redesign` and `/admin-redesign`;
  - drop the legacy `/admin` and `/public` entries, or leave them until those folders are deleted;
  - no `github-actions` or `terraform` entries until after NSW (doc 15 round 152);
  - `target-branch: staging`;
  - group patch and minor updates to cut noise, with a sensible `open-pull-requests-limit`.
- **Auto-merge:** already done. `dependabot-auto-merge.yaml` was deleted in PR #4646 (round 114). Every Dependabot PR into `staging` gets a manual review.
- **CodeQL:** run on `staging` and `production` pushes and on PRs into them.
- **Agent rules (round 113):** add `AGENTS.md` with the shared rules:
  - `staging` is the base branch;
  - Django stays on 4.2;
  - one PR per issue;
  - test and lint commands;
  - never commit or log personal data (emails, IPs, `stall.source`), production data or secrets;
  - doc 15 is the design reference.
  
  Make `CLAUDE.md` and `.github/copilot-instructions.md` point to it, folding the 15 lines of existing Copilot instructions into `AGENTS.md`.
- **`linkage_diff_tests.yml`:** change the push trigger from `main` to `staging`.

**Acceptance:**
- Dependabot opens its first PRs against `staging`.
- CodeQL runs on a PR into `staging`.
- The repository's security tab shows alerts for the live lockfiles.

---

## A20. Frontends: make the browser floor explicit; remove the `browserslist` leftover (round 126)

**Goal:** one honest statement of which browsers the site supports, in the place the build actually reads.

**Context (verified 2026-12-05):**
- `public-redesign` and `admin-redesign` both carry a `browserslist` field in `package.json` (`">0.2%", "not dead", "not op_mini all"`), left over from Create React App.
- **Vite doesn't read it.** Vite's build uses `build.target`, which defaults to `modules` = `es2020, edge88, firefox78, chrome87, safari14` in Vite 6, and `build.cssTarget` defaults to the same. Vite 6.4.6's built code doesn't reference browserslist at all.
- The only package in `public-redesign`'s lockfile that reads browserslist is Babel's `@babel/helper-compilation-targets`, which comes in through `@vitejs/plugin-react`. Both apps install that plugin but **import `@vitejs/plugin-react-swc`** instead, so it's unused.
- **Empirical check:** a production build of `public-redesign` with and without the `browserslist` field produced byte-identical output, 29 files excluding source maps. The bundles ship ES2020 syntax (`?.`, `??`) untranspiled, as the target says.
- One thing still loads browserslist during the build: it prints a "caniuse-lite is 22 months old" warning, probably from a plugin. It doesn't affect the output.

**Do (each app):**
- Set `build.target` explicitly in `vite.config.ts` to today's effective value, `['es2020', 'edge88', 'firefox78', 'chrome87', 'safari14']`, with a comment saying it's the supported-browser floor and pointing to doc 15 round 125 (brotli relies on it).
- Delete the `browserslist` field from `package.json`.
- Remove the unused `@vitejs/plugin-react` devDependency.
- Find what prints the browserslist warning, and note it in the PR.

**Acceptance:**
- The build output is byte-identical before and after (compare hashes, excluding `.map`). If it isn't, explain why.
- CI and the app still work.

**Week:** 7 Dec (small; Copilot).

---

## A21. Minimal synthetic data and a migratable fresh database (round 141)

**Goal:** agents (synthetic data only, round 139) and the sizing load test (round 140) get a realistic database without production data.

**Context:** doc 10 found a fresh database can't migrate. Migration 0028 hard-codes the `demsausage` schema, and 0052 is a data migration that imports the live model.

**Do:**
- **Patch the two migrations:** make 0028 schema-agnostic, and make 0052 use the historical model (`apps.get_model`). Production has already run both, so this changes nothing there. Check by running `migrate` from empty against PostGIS.
- **Add a `generate_synthetic_data` management command:**
  - Federal-size by default: about 7,000 booths across all states, about 3,600 stalls with history rows, plus realistic noms, divisions and opening hours.
  - Booth positions come from the public Federal 2025 map file, passed in as a path or downloaded once (positions only, not committed). All names, addresses, stall text and people are generated (round 142).
  - A `--small` flag (a few hundred booths, with made-up positions so it needs no download) for quick dev.
- **Commit both sets as fixtures** (round 143): run the generator once at each size with a fixed seed and commit the output as Django fixtures (`loaddata`). Tests, the golden files and agents use the small one; dev and the load test use the federal-size one. No environment regenerates them. Regenerate and recommit only when the schema or the generator changes.
  - The federal-size fixture is gzipped (`.json.gz`, which `loaddata` reads). It holds real public booth positions only; all names, text and people are fake. Don't commit the map file it was built from.
  - Deterministic with `--seed`.
  - Fake names, emails and IPs from reserved ranges (`example.com`, `192.0.2.0/24`, `2001:db8::/32`).
  - Refuses to run when `ENVIRONMENT` is `PRODUCTION`.
- Document the two commands (migrate, generate) in `AGENTS.md`.

**Out of scope:** the rest of doc 10 (the one-command stack and its other fixes), after NSW.

**Acceptance:**
- In CI, `migrate` from an empty PostGIS database succeeds.
- The generator runs at both sizes, and the publisher (once A14/A15 exist) publishes its output.
- Both committed fixtures load into a freshly migrated database.

**Week:** 14 Dec.

---

## A1. Run Django's tests in GitHub Actions

**Goal:** every PR runs the Django test suite, so the rest of part A is checked automatically.

**Context:**
- Tests run only locally today and need Postgres/PostGIS and a live Redis.
- Pytest config is in `django/pyproject.toml`: `--no-migrations -n auto -m 'not slow'`. Dependencies come from `uv.lock`.
- Existing workflows are in `.github/workflows/`, including `linkage_diff_tests.yml`, a possible pattern to copy.

**Do:**
- Add a workflow that runs on PRs into `staging` and `production`, and on pushes to `staging`, when `django/**` changes.
- Use service containers for PostGIS (matching production's major version; check `docker-compose` files and the prod image) and `redis:6.2`.
- Install with `uv sync --frozen` and run `pytest` and `ruff check`.
- Cache uv.
- Give the workflow read-only `permissions:`.
- Add `.github/workflows/copilot-setup-steps.yml` with the same Postgres/PostGIS and Redis services and `uv sync`, so GitHub Copilot's agent can run the tests (round 119).

**Acceptance:**
- The workflow passes on `staging` as it stands.
- A deliberately failing test makes it fail; check this in the PR, then remove the test.
- Runtime is under 10 minutes.

**Refs:** doc 15 round 104.

---

## A2. Upgrade Django's Python to 3.12 (minimal)

**Goal:** run on Python 3.12 with the smallest set of changes (round 105).

**Where:**
- `django/Dockerfile:1`: `FROM python:3.10-slim-bookworm`.
- `django/pyproject.toml`: `requires-python = ">=3.10,<4.0"` and ruff `target-version = "py310"`.
- `uv.lock`.

**Do:**
- Move to `python:3.12-slim-bookworm`, `requires-python = ">=3.12,<3.13"` and `target-version = "py312"`.
- Bump only the packages that don't install or work on 3.12. Likely candidates are `gevent`, `greenlet` and `psycopg2-binary`; confirm each.
- Regenerate `uv.lock` with the minimum changes.
- Fix any deprecations that fail tests, such as `datetime.utcnow`, `distutils` or `imp`.
- Check the Selenium/Firefox screenshot job still runs in the image.
- Check the RQ worker, cron container and gunicorn (gevent worker) start.

**Don't:** upgrade Django, DRF or anything else for its own sake. That's post-NSW.

**Acceptance:**
- CI (A1) is green.
- The image builds for `linux/amd64` and `linux/arm64` (staging runs on a Raspberry Pi).
- A manual smoke test passes on staging: admin login, stall submit, approve, the map loads, and the screenshot job runs.

**Depends on:** A1.

---

## A3. Shared client IP helper (fixes 500s on stall writes with extra proxy hops)

**Goal:** get the client IP safely, whatever the number of proxy hops.

**Where:** `django/demsausage/app/signals.py:86-97`.
- `remote_addr, rest = forwarded_for.split(", ")` handles exactly two entries.
- `request.META["HTTP_X_FORWARDED_FOR"]` raises `KeyError` when the header is missing.

After the switchover, the site posts writes straight to `backend.democracysausage.org` (Cloudflare → nginx → Django; doc 15 round 148), the same hop count as today. But any extra proxy hop or a missing header makes today's code 500 on every stall create or edit (which records history through `HistoricalRecords`), so make it robust.

**Do:**
- Add `get_client_ip(request)` in one shared module, for example `app/sausage/request_ip.py`.
- Use the visitor IP that nginx resolves from Cloudflare (its existing `set_real_ip_from` list and `CF-Connecting-IP`). Check what reaches Django today through nginx and gunicorn, and read that one value rather than parsing `X-Forwarded-For` by position. Don't trust a client-supplied header that nginx hasn't vetted.
- Never raise; return `None` if no IP can be found.
- Replace the code in `signals.py` and any other place that parses `X-Forwarded-For`; grep for it.

**Acceptance:** tests cover:
- 1-, 2- and 3-hop headers;
- a missing header;
- an IPv6 address.

**Refs:** doc 16 §1 row 1; doc 07 §14.3 #8.

---

## A4. Anonymous stall create: allow only submitter fields

**Goal:** close the mass-assignment hole in anonymous stall creation.

**Where:**
- `StallEditingPermissions` allows `create` (`app/views/stall_views.py`). It uses `StallsOwnerManagementSerializer`, an empty subclass of the admin `StallsManagementSerializer` (`app/serializers.py`, around lines 1016-1040).
- So the client can set `status`, `previous_status`, `triaged_on`, `triaged_by` and `polling_place`, bypassing moderation and forging a moderator id.

**Do:**
- Give anonymous create its own serializer with an explicit allow-list of the fields the public form sends. Check `public-redesign`'s add-stall form and `stallOwnerForm.tsx` for the list.
- Force `status=PENDING` server-side, and make the triage fields read-only.
- Check the staff pending list and history pages, which crashed on forged values (doc 07 #2).

**Acceptance:**
- Tests show forbidden fields are ignored or rejected and the status is always Pending.
- The public form still submits successfully. Add a test using the form's real payload shape.

**Refs:** doc 06 #1; doc 07 #2.

---

## A5. update_and_resubmit: submitters can't set status

**Goal:** a token holder can't self-approve.

**Where:** `StallsUserEditSerializer` (`app/serializers.py`, around lines 965-988). Its `status` and `submitter_type` are writable. The view forces Pending only when the stall is Approved or Declined.

**Do:**
- Make `status` and `submitter_type` read-only for this route.
- Always set Pending on resubmit, as today's rules intend. Check the view for the exact current transitions and keep them.

**Acceptance:** tests show that a Pending stall can't be made Approved, and that the existing resubmit flows still behave as before.

**Refs:** doc 06 #3; doc 07 #3.

---

## A6. Escape user input in HTML emails

**Goal:** stop HTML injection and phishing through the stall emails.

**Where:** `app/sausage/mailgun.py:61-63` (`format_map`) and the templates in `app/sausage/mail_templates/`.

These fields are inserted unescaped:
- `STALL_NAME`, `STALL_DESCRIPTION`, `STALL_OPENING_HOURS`, `STALL_WEBSITE`;
- `TIPOFF_SOURCE`;
- the location name and address.

**Do:**
- HTML-escape every user-supplied value at the single substitution point, with `django.utils.html.escape`.
- Validate `STALL_WEBSITE` as `http(s)` before linking it.
- Keep the plain-text part unescaped.

**Acceptance:**
- Tests show `<script>`, `<a href>` and `"` in each field are escaped in the HTML part.
- The emails' existing look is unchanged (snapshot one template before and after).

**Refs:** doc 06 #2; doc 07 #4.

---

## A7. Constant-time signature checks

**Goal:** no timing leaks on link or webhook checks.

**Where:**
- `app/views/mail_management_views.py:31`: `make_confirmation_hash(stall.id, token) != signature`.
- The stall edit token and signature check in `app/views/stall_views.py`, around line 165.
- `verify_webhook` in `mailgun.py`.

**Do:** use `hmac.compare_digest` for every comparison of a token, signature or hash. Keep today's link scheme; ULID links come later.

**Acceptance:** tests for valid and invalid signatures still pass, and grep finds no `==` or `!=` on these values.

**Refs:** doc 15 §6.4.

---

## A8. Stall ULID column and ULID permalinks in emails

**Goal:** every stall has a public ULID (round 66), so NSW emails carry permalinks that survive the switchover.

**Do:**
- Add `Stalls.ulid`, unique, indexed and non-null.
- Write the migration in two steps: add it nullable, backfill, then make it non-null. Backfill with a ULID derived from `reported_timestamp` (or the created time), so ordering is kept.
- Generate a ULID on create.
- Add a small dependency such as `python-ulid`, or write a 20-line generator with `secrets`. Say which in the PR.
- Use the ULID in the permalink in Django's stall emails, pointing to the public site's polling-place or stall route. Check doc 15 §6.4 and the site's routes for the exact URL.
- Edit and opt-out links keep today's scheme until part C.

**Acceptance:**
- The migration is tested on a copy of a realistic dataset.
- Tests cover uniqueness and ULIDs on create.
- The email permalink resolves on the site. If the site route doesn't exist yet, note it for part B.

**Refs:** doc 15 §6.4, round 66.

---

## A9. Stop publishing `stall.source` publicly

**Goal:** `source` (which holds emails and URLs) appears only to logged-in admins (rounds 54-55).

**Do:**
- The base stall serializer leaves `source` out.
- An admin subclass adds it back. It's used by:
  - the admin viewset;
  - the CSV download;
  - the management serializers;
  - the admin save path (`_update_or_create_stall`).
- The public `by_ids` and search routes get public serializers.
- Grep for every serializer that nests stall or noms data (`PollingPlaceNomsSerializer`, around `serializers.py:434-455`) and check each public route.

**Acceptance:**
- Tests: an anonymous request to each public route (map, search, lookup, by_ids, nearby, export) has no `source` key.
- Admin routes and the CSV still include it.

**Refs:** doc 15 §4.1, rounds 54-55.

---

## A10. Staging email allowlist and HTTP timeouts in the send helpers

**Goal:**
- staging never emails real people;
- an outbound call can't hang a worker.

**Where:** `mailgun.send()` in `app/sausage/mailgun.py` and `send_discord_webhook_message()` in `app/sausage/discord.py`.

**Do:**
- When `ENVIRONMENT` isn't `PRODUCTION`, send only to addresses in `EMAIL_ALLOWLIST` (comma-separated setting) and log-and-skip the rest.
- Add explicit `timeout=` values to every `requests` call in both helpers (for example 5 s connect, 10 s read).
- Put the guards inside these two functions, not at call sites.

**Acceptance:** tests cover allowlisted and non-allowlisted addresses on staging, production unaffected, and a timeout being passed.

**Refs:** doc 16 §1 row 10.

---

## A11. Queue publishing only after commit, with a data version

**Goal:** the worker never publishes data from before the commit, and repeated jobs are harmless.

**Where (call sites of `task_regenerate_cached_election_data.delay`):**
- `app/signals.py:26, 35, 47, 61`;
- `app/sausage/loader.py:1976, 2061, 2100, 2285`;
- `app/views/election_views.py:186`;
- `app/views/pollingplace_views.py:515`.

The loader-start call (`election_views.py:139`) stays as it is.

**Do:**
- Add `queue_election_publish(election_id)`. Inside the caller's transaction, it increments `Elections.data_version` with an `F()` update and sets `data_changed_at`. It then calls `transaction.on_commit` to enqueue the job.
- Replace every call site above with it.
- Add a regression test for `approve` (`stall_views.py:181-241`): the job must see the approved data.

**Acceptance:**
- Tests show no job is queued when the transaction rolls back, and that the job sees the committed data.
- A test that approving an unofficial stall, which creates a polling place (`stall_unofficial_views.py:257`), queues exactly one publish after commit (round 121). Before the NSW load, booths arrive this way.
- Existing dedup (same job name and meta) still applies.

**Depends on:** A12 (the column). They can be one PR if small.

**Refs:** doc 15 §5.2; doc 16 §1 row 2.

---

## A12. Publish-state columns on `Elections`

**Do:**
- Add `data_version` (int, default 0), `data_changed_at`, `published_version` (int, default 0), `published_at`, `last_publish_error` (text, blank) and `map_image_key` (text, blank).
- Write the migration.
- Show them read-only in Django admin.

**Acceptance:** the migration applies cleanly on a production-like dump. There's no behaviour change.

**Refs:** doc 15 §5.2.

---

## A13. Screenshots out of the publish job, on their own queue (round 135)

**Goal:** a publish never waits for a Selenium screenshot or a long loader run.

**Where:**
- `django/demsausage/rq/jobs.py`: `task_regenerate_cached_election_data` (line 21) takes a screenshot inside every publish today. `task_generate_election_map_screenshot` (line 71) already exists.
- `rq/custom_classes.py` (`CustomQueue.enqueue_call`): the existing deduplication.
- `supervisord.conf` and the compose files for the workers.

**Do:**
- Remove the screenshot code from the regeneration job. At the end of a successful publish, enqueue `task_generate_election_map_screenshot` instead.
- **Rely on the existing deduplication; add no throttling code.** Both jobs carry `_ensure_task_is_unique_in_scheduled_jobs`, so a request is dropped when a job with the same name is already waiting. That gives at most one running and one waiting per election, and the waiting one captures the latest changes.
- Move the screenshot job, and the loader job (`jobs_loader.py`), to a second queue, for example `slow`, via the `@job(...)` queue name. Add a worker for it in `supervisord.conf` and the compose files.

**Acceptance:**
- Tests: a burst of publishes for one election results in at most one running and one queued screenshot job.
- A publish runs while a screenshot is running; check on staging.
- Note in the PR how long screenshots take back to back on staging. The sizing load test (round 104) decides whether that load is acceptable.

**Refs:** doc 15 §5.2, round 135.

---

## A14. `publish_election()` and storage sinks: skeleton and `elections.json`

**Goal:** a provider-agnostic publisher that writes versioned files through a sink chosen in settings.

**Do:**
- Create `app/sausage/publishing.py` with a `Sink` interface (`put(key, bytes, content_type, cache_control)`, `delete`, `list`). Implement two (no memcached sink, round 136):
  - **local folder**, for dev; the Vite dev server serves it;
  - **S3**. Take only the bucket and prefix from settings and use boto3's default credential chain (doc 16 row 5). Add `boto3`.
- `publish_election(election_id)` becomes the body of `task_regenerate_cached_election_data` (same job name and meta). In this issue it writes only `elections.json`:
  - built from Postgres;
  - written to a temporary key, then into place;
  - entries carry the election's public details, polling day and state, `published_version`, `published_at`, file URLs and the map image URL. **No submissions-open flag:** the site computes the open rule itself (doc 15 §4.1, §5.3; round 129).
- Also publish **the upcoming file:** every future hidden, non-test election with its public details (id, name, date, jurisdiction); the site filters to 12 weeks (rounds 129-130).
- Every `put` sets the file class's `Cache-Control` from doc 15 §4.1 (round 144). Never `no-cache`, `must-revalidate`, `s-maxage` or `no-transform`.
- Republish `elections.json` on every election save.
- Hidden and test elections are left out.
- Output is deterministic: sorted keys, ordered by id.
- Set `published_version` and `published_at`. Record failures in `last_publish_error`.
- Name each version folder by its published version number, for example `/data/58/v143/` (round 128).
- On a storage error, fail the job and let RQ retry the whole publish 3 times with backoff. `elections.json` is written last, so a partial version stays invisible (round 128).
- If `published_version >= data_version`, do nothing.
- Write one structured JSON log line per run: election, version, booth count, files written, bytes, and timings per stage (query, build, upload, flip, prune) (round 127).
- Add an nginx service to the dev compose stack that serves the local sink's folder at `/data/` with production-like headers, including `Content-Encoding: br` for brotli files (round 127).

**Acceptance:**
- Tests with the local sink: file contents, determinism, idempotence and error recording.
- Production keeps today's job body until the switchover, chosen by a setting; the new publisher runs locally and on staging only until then (round 136).
- Replace admin's "clear cache" action with a "Republish" button on the election that calls `queue_election_publish()`, and add a `republish_all` management command (round 136).

**Depends on:** A11, A12.

**Refs:** doc 15 §4.1, §5.2, §5.3.

---

## A15. `publish_election()`: points file and card chunk files

**Goal:** publish the site's read-path files in the decided layout (round 83).

**Do:**
- **Points file:** today's properties (`id` at the feature level, `noms`, `name`, `premises`, `state`, `ec_id`) plus `cf`, the card file key. Keep today's property names; no short keys (round 127). Coordinates are rounded to 6 decimal places.
- **Card files:** booths in Hilbert-curve order, about 100 per file. Each file maps booth id to card. A card has every field the UI reads:
  - `name`, `premises`, `state`, `geom`, `address`, `divisions`, `entrance_desc`, `booth_info`;
  - `wheelchair_access`, **`wheelchair_access_description`** (the card crashes without it);
  - `chance_of_sausage`, `has_approved_subs` (one annotated `Exists`);
  - `stall` with `noms`, `name`, `description`, `opening_hours` and `website`.
  - Leave out `extras`, `facility_type`, `stall.source` and other unread fields.
- **Naming and versions:** card files are written in full into each version folder (`/data/{id}/v{n}/`). Content hashing is deferred to after NSW (triage above).
- **Pruning (round 134):** after each publish, delete version folders older than 24 hours, except the current one.
- **Compression (round 125):** store the site's points and card files as brotli-11 only, with `Content-Encoding: br`; Cloudflare decompresses for clients that don't accept br. Never set `Cache-Control: no-transform` on them. The `/api/0.1` copies (A16) are stored uncompressed.

**Reference implementation:** `build_layouts.py` in git history at commit `0fd881b2` (`docs/modernisation/experiments/layout_measurement/`) shows the shapes, the Hilbert ordering and the card fields.

**Acceptance:**
- **Golden files:** publish a small synthetic fixture election (generated with a fixed seed, committed; round 142) to the local sink and compare every file byte for byte with checked-in expected output (round 124). Part B's tests load the same files (round 127).
- Tests on a fixture election: every booth is in exactly one card file, file sizes are sensible, and output is deterministic.
- A federal-size publish takes about 6 s or less on staging hardware. Report the time.

**Depends on:** A14.

**Refs:** doc 15 §4.1, §4.4.1, round 83.

---

## A16. `publish_election()`: `/api/0.1` compatibility copies and stats

**Do:**
- Publish exact copies of today's public responses, without `stall.source`, for external users:
  - `/api/0.1/map/?election_id=N`;
  - `elections/public/` (dropping test elections);
  - `elections/upcoming/` (public details only);
  - and the others listed in doc 15 §4.3.
- Publish stats (Sausagelytics) with each publish. Time the query; if it pushes freshness past the target, run it after the `elections.json` flip.

**Acceptance:** tests compare each copy with the live view's response for the same fixture data; they must be byte-identical apart from documented differences.

**Depends on:** A14.

**Refs:** doc 15 §4.3, §5.2.

---

## A17. Backfill command with an automated diff

**Do:**
- Add a management command that publishes every past election once. It takes a sink argument and prints JSON output (doc 16 row 9).
- Past elections get the branded fallback card as their map image.
- Add a `--diff` mode that compares each published compat file with Django's live API response for every election and reports differences.

**Acceptance:** it runs on staging against a production-like dump, the diff report is clean or each difference is explained, and it can be safely re-run.

**Depends on:** A15, A16.

---

## A19. Azure AD login: stop using the email claim as the user id (round 106)

**Goal:** close a likely admin account takeover ("nOAuth").

**Where:** `django/demsausage/app/auth.py` `social_uid`: for `AzureADOAuth2` it returns `{"uid": response["email"]}`.
- `AzureADOAuth2` signs in through the multi-tenant `common` endpoint.
- Admin access is an email allowlist (`AllowedUsers`, `allowed_email`).
- The Azure AD `email` claim can be set by any tenant's admin, so it doesn't prove ownership of the address.

**Do:**
- **Maintainer, first:** run `docs/modernisation/experiments/azure_login_usage.sql` (round 108). **If nobody uses Microsoft login, remove `AzureADOAuth2` from `AUTHENTICATION_BACKENDS`** and the custom `social_uid` branch; the rest of this issue then doesn't apply. Otherwise, check the Azure app registration.
  - Is it multi-tenant?
  - Is it older than mid-2023?
  - Are unverified email claims removed?
  - Which organisation's accounts actually sign in?
- **Use the immutable `oid` with `tid` as the uid.** Migrate existing `UserSocialAuth` rows for the Azure AD provider: map each by its current email to the `oid` on that user's next login, or by a one-off script run with admin consent.
- If only one organisation's accounts are used, **pin the tenant** with a single-tenant backend (`AzureADTenantOAuth2` with `TENANT_ID`).
- When checking the allowlist, require the email to be verified. Reject Azure AD logins whose `email` comes from an unverified domain (the `xms_edov` claim), or use `preferred_username`/`upn` only from the pinned tenant.
- Check the Google path too: the uid is Google's `sub` (fine). The allowlist check should require `email_verified`.

**Acceptance:**
- Tests: a forged Azure response with an allowed email but a different `oid`/`tid` can't sign in as the existing admin.
- Existing admins can still sign in after the migration.
- Google login is unaffected.

**Refs:** doc 15 round 106.

---

## A22. Stall emails link to the booth, not the stall (round 154)

**Goal:** permalinks in NSW stall emails keep working after the switchover, without ULIDs.

**Context:** today's stall permalink is `/{election}/stalls/{id}`, which the site resolves through `polling_places/stall_lookup/`. That route becomes a 410 for the public at the switchover, and no stall lookup is published.

**Do:**
- In `django/demsausage/app/sausage/mailgun.py`, change `STALL_PERMALINK` and `get_stall_permalink()` to the booth's public URL: `/{election}/polling_places/{name}/{premises}/{state}/`, or without premises when it's empty, matching the site's routes and how `find_by_lookup_terms` matches (`_` for spaces).
- Keep today's behaviour of giving no link for stalls with no polling place.
- Leave edit and opt-out links unchanged.

**Out of scope:** the site's `/{election}/stalls/{id}` route. Part B makes it a friendly not-found ("this link no longer works; find the booth on the map").

**Acceptance:** email tests check the booth URL for a stall with premises, without premises, and with no polling place (no link).

**Week:** holiday block.

---

## A23. `backend.` hostname: Django and nginx side (round 148)

**Goal:** the public site's writes work against `backend.democracysausage.org` (and `staging-backend.`), cross-origin, before the switchover.

**Context:** doc 15 §6.0. Cloudflare DNS and the rate-limit rule for `backend.` are part D (Terraform). The site's `VITE_API_BASE_URL` change is part B.

**Do:**
- **Django settings** (`django/demsausage/settings.py`):
  - add the `backend.` hostnames to `ALLOWED_HOSTS` through the environment;
  - make sure the public site's origins (production, staging, dev) are in `ALLOWED_HOSTS_AND_WHITELIST`, which feeds `CORS_ALLOWED_ORIGINS`;
  - set `CORS_PREFLIGHT_MAX_AGE` (for example 7200);
  - check whether `CORS_ALLOW_CREDENTIALS = True` is still needed (public writes send no cookies; admin is same-origin) and say what you find in the PR.
- **nginx** (`nginx-prod/nginx/`): a server block for the `backend.` hostnames, with Cloudflare's real-IP config, that proxies only `/api/0.1/stalls*` (submit, the token-checked `GET` for the edit page, `update_and_resubmit`) and the opt-out route to Django, and returns 404 for everything else.
- **Env templates and `ENVIRONMENTS.md`:** the new hostnames and settings.

**Acceptance:**
- Tests: a CORS preflight and a POST from the public origin to the stall create route succeed; a request from another origin gets no CORS headers.
- An nginx config test (`nginx -t` in CI or a container) passes.
- A manual check on staging once part D's DNS exists: submit and edit a stall through `staging-backend.`.

**Week:** holiday block.

---

## A18. Small fixes while touching this code

**Do:**
- `clear_elections_json` is registered for `post_delete`, which passes no `created`, so deleting an election raises `TypeError` (`signals.py:64-67`). Fix it.
- `get_default_election()` uses `.get()` and raises; return `None` instead (`sausage/elections.py:43-44`).
- Remove the dry-run regeneration hacks (`loader.py:2098-2102`, `election_views.py:184-186`), which `on_commit` (A11) makes unnecessary.
- Swap Redis to the official `redis:6.2` image, replacing the unpullable `bitnami/redis:6.2-debian-10`. Its password config (bitnami environment variables) and data path (`/bitnami/redis/data`) change with it.

**Acceptance:** each fix has a test, or a note for the Redis swap, which is checked on staging.

**Depends on:** A11 (for the dry-run removal).

---

## Not in part A (for reference)

- The read path in `public-redesign` (part B).
- Functions, store, queue and ingest (part C).
- Terraform, the new AWS account and the switchover (part D).
- The shared package location (`shared/demsausage_core/`, round 78) is set up when part C starts.
