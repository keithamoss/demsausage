# 18. Part A issues (draft for review)

> **Changed 2027-01-02 (round 163):** A16's old API copies and all of A27 are dropped, and A23's opt-out links stay on the main domain.

Status: **draft, 2026-12-05,** updated for doc 15 rounds 157-158. For the maintainer to edit before any issues are created (round 105). Once agreed, each becomes a GitHub issue under the **NSW 2027** milestone with the label **part-a**.

**The cross-part plan** (milestones, critical path, week-by-week, the switchover window, and the part B and D issues) is [doc 20](20-nsw-implementation-plan.md).

**How to read this:**
- Each issue is written to be picked up cold by Claude or GitHub Copilot. "Drafted" means the scope, files and acceptance are settled; an issue is ready to start when its **Ready when** line holds.
- Line numbers were checked on the `claude/magical-johnson-9w2hp8` branch on 2026-12-05. Re-check them before editing: they drift.
- "Doc 15" means `docs/modernisation/15-serverless-public-site.md`. It reaches `staging` with the docs PR.
- The numbers group issues by topic. **The working order is the schedule under "Triage"** (round 116).
- **Suggested agent:** Copilot for small, self-contained issues with clear tests; Claude for multi-system work, the publishing chain, anything touching nginx or deploys, and the runbook.

**Rules for every issue:**
- One PR per issue, small and reviewable. Branch from **`staging`** (the working branch; `main` is dead).
- Django stays on **4.2**. Add no new dependencies unless the issue says so.
- Each behaviour change comes with tests (pytest, in `django/tests/`). `ruff check` and `ruff format` must be clean.
- Nothing may change what the public site or admin sees, unless the issue says so.
- **Nothing is released to `production` before the switchover** (round 157). Every part A issue merges to `staging` and reaches production in the one release inside the switchover window (doc 20 §5). An urgent production fix before then is cherry-picked (doc 20 §7).
- Don't log or commit personal data: emails, IPs, or `stall.source` values.
- Agents never get staging or production credentials (round 119), and use synthetic data only (round 139).
- Where behaviour changes, update `ARCHITECTURE.md` and the runbook in the same PR (round 119).
- Operational tasks are **non-interactive management commands** with a JSON output option, run today with `docker exec` (round 85). Admin buttons, where an issue adds one, call the same code (round 87).

---

## Triage for the January switchover (rounds 115, 157)

It covers parts A, B and the read side of D, about 6 weeks away at 3-5 reviews a week plus the Christmas block.

**Buckets:**
- **1. Before the switchover:** the switchover can't happen without it.
- **2. Before NSW submissions open (6-13 February):** it protects or improves the NSW period, but doesn't block the switchover.
- **3. Defer to after NSW:** not needed for the NSW baseline.

| Item | Bucket | Why |
|---|---|---|
| A0 automation to `staging`, `AGENTS.md` | 1 (first) | An hour of work; stops agents building on dead `main` |
| A1 Django and site checks in CI | 1 (first) | Checks every later PR |
| A23 `backend.` hostname: Django and nginx | 1 | The site's writes and opt-out links go there at the switchover (rounds 148, 157) |
| A22 stall emails link to booths | 1 | Tiny. Without it, every NSW stall email's permalink leads to not-found after the switchover (round 154) |
| A19 Azure AD login | 1, or sooner | Possible admin takeover today. Reaches production only at the switchover unless hotfixed (doc 20 question) |
| A18 Redis image swap | 1 (early) | `bitnami/redis:6.2-debian-10` can't be pulled, so a fresh deploy or rebuild could fail |
| A18 other small fixes | 2 | Tiny; the dry-run removal follows A11 |
| A3 client IP helper | 1 | Today's parsing 500s on any extra proxy hop or a missing header |
| A11 after-commit queueing and data version | 1 | Publishing correctness |
| A12 publish-state columns | 1 | A11, A14 and `publish_status` need them |
| A14 publisher, sinks, `elections.json`, key module | 1 | The switchover itself |
| A15 points and card files | 1 | The switchover itself. **Defer content-hashing:** write each version's card files in full |
| A24 map images through the sink | 1 | Memcached goes at the switchover, and the map image routes must keep working (round 157) |
| A17 backfill | 1 | Past elections, permalinks and embeds need files. Runs on production inside the switchover window |
| A27 backfill `--diff` | 1 | Checks the compat copies against Django before the switchover; needs A16 |
| A25 switchover Django PR | 1 | Removes memcached and the public-only reads; deployed with the DNS flip |
| A26 one "open" rule in Django | 1 | Pins the rule part B ports (B2) with shared test vectors; lands early in the holiday block so B2 can share them |
| A4 stall create allow-list | 1 (early, with A5) | Fixes a live hole; changes serializers the publisher reuses, so it lands before A15/A16 |
| A5 resubmit status | 1 (early, with A4) | Same serializers as A4; one PR |
| A6 email escaping | 1 (early, with A10) | A live phishing risk; same send path as A10; one PR |
| A7 constant-time checks, webhook crash | 1 (early) | Small and independent |
| A9 hide `stall.source` | 1 (early) | The base serializer change shapes A16's compat copies, so it goes before them |
| A10 staging allowlist and timeouts | 1 (early, with A6) | Same send path as A6 |
| A16 compat copies and stats | **1** (round 153) | Lands before the switchover (week of 4 Jan), so nothing public needs Django reads afterwards |
| A13 screenshots and loader on a second queue | 2 | Keeps publishing fast while screenshots run; relies on the existing RQ deduplication (round 135) |
| A8 stall ULIDs | **3** | Only part C's edit links need them |
| A2 Python 3.12 | **3** | Not needed for the NSW baseline; Python 3.10 end-of-life accepted like Django 4.2 (round 107) |
| B: map, cards, lookup, by-ids, nearby, `elections.json`, permalinks, writes | 1 | The read path (doc 20 §6) |
| B: stats page, embeds, privacy wording | 1 | Must work at the switchover (round 153) |
| B: Web Vitals and Replay removal, clean-up | 2 | Small |
| B: per-election share card | 3 | Already allowed to slip |
| D: bootstrap, CI, account, staging stack, function, Cloudflare root, site deploys, production stack, runbook | 1 | The switchover itself (doc 20 §6) |
| D: staging checks, basic load test | 1 | Settle the open Cloudflare behaviours; check the burst |
| D: shadow mode, extended load-test scenarios | **3** | Already on the cut list |
| D: the `elections.json` Cronitor check | 2 | Needed by polling day, not the switchover (round 155) |
| D: sizing load test on a production-sized clone (round 104) | 2 | Decides the NSW resize |

**Net effect:** bucket 1 is about 24-28 PRs, which fits 6 weeks with the Christmas block. Deferring A2 and A8 saves the two riskiest part A items.

**Schedule (rounds 116, 157):** paired issues ship as one PR, so a normal week has 4-5 reviews.

| Week | Part A | Parts B and D (parallel; doc 20 §4) |
|---|---|---|
| 7 Dec | A0; A1 + Copilot setup + Redis swap (one PR); A19 (once the Azure query is in); A7+A20 (one PR) | D1 bootstrap, D3 Terraform CI |
| 14 Dec | A4+A5; A9; A6+A10 (one PR each pair); A3 and A21 (separate PRs) | D2 account baseline, D4 staging stack; the maintainer creates the Cloudflare tokens |
| 21 Dec to 3 Jan (holiday block) | A26 (first), A12+A11, A14, A15, A24, A17, A22, A23 | B1-B8 (core read path); D5 function, D6 Cloudflare root (first PR), D7 site deploys |
| 4 Jan | A16, A27; A25 merged to `staging` during the rehearsal | B9 stats, B10 embeds, B13 privacy wording; D8 production root (plan only), D12 staging flip as the timed rehearsal, D9 checks, D10 load test |
| 11 Jan | Buffer: fixes from the rehearsal | Final go/no-go by Fri 29 Jan |
| 30-31 Jan | **Switchover:** the one release to production; A17 runs on production | D8 applied; D6's in-window PRs; D12 runbook |
| 18 Jan to 6 Feb | A13, rest of A18 | B11, B12; D13 Cronitor check, D11 sizing load test, D14 runbooks |
| After NSW | A2, A8 | Shadow mode, extended load tests, content hashing, share card |

**Dependencies:**
- A0 and A1 come first.
- The publishing chain: A12+A11 → A14 → A15 → A24 → A17. A16 needs A14 (and A15 for the stats file's folder). A27 needs A16 and A17. A25 needs A14, A16 and A24.
- A26 creates the shared test vectors B2 uses (either may land first; doc 20 B2).
- A18's dry-run removal needs A11.
- Everything else stands alone.

**The switchover is now 30-31 January** (maintainer, 2026-12-31; 16-17 January only if the rehearsal is clean by Wednesday 13 January). That's the last weekend before submissions open.

---

## A0. Point repository automation at `staging` (round 106)

**Goal:** the live code gets dependency alerts, update PRs and code scanning again, and agents start from the right branch.

**Context:**
- `main` is dead but is the GitHub default branch.
- Dependabot, CodeQL and `linkage_diff_tests.yml`'s push trigger all target `main`.
- Live code uses uv (`django/uv.lock`) and pnpm (`public-redesign`, `admin-redesign`). `dependabot.yml` names pip for `/django` and npm for the CRA `/admin`.
- `.github/workflows/browserslist.yml` runs weekly and on pushes to `main`. It opens PRs against `main` updating the browserslist database in the legacy `admin` and `public` folders, using the `GH_PERSONAL_ACCESS_TOKEN` secret (no other workflow uses it). It's dead weight; A20 removes the `browserslist` field it was feeding.

**Do:**
- **Maintainer, GitHub settings:** make `staging` the default branch. Then tag `main` (for example `archive/main-2026-12`) and delete the branch (round 108). Leave the old Dependabot PRs and alerts alone.
- **`dependabot.yml`:**
  - `uv` for `/django`;
  - `npm` (which handles pnpm) for `/public-redesign` and `/admin-redesign`;
  - drop the legacy `/admin` and `/public` entries;
  - a `github-actions` entry (maintainer, 2026-12-06), and no `terraform` entry until after NSW (doc 15 round 152);
  - `target-branch: staging`;
  - group patch and minor updates, with a sensible `open-pull-requests-limit`.
- **Auto-merge:** already gone (PR #4646, round 114). Every Dependabot PR gets a manual review.
- **CodeQL:** run on `staging` and `production` pushes and on PRs into them.
- **Delete `.github/workflows/browserslist.yml`.** The maintainer can then revoke the personal access token behind `GH_PERSONAL_ACCESS_TOKEN` and delete the secret.
- **Agent rules (round 113):** add `AGENTS.md` with the shared rules:
  - `staging` is the base branch; nothing is released to `production` before the switchover (round 157);
  - Django stays on 4.2;
  - one PR per issue;
  - test and lint commands;
  - never commit or log personal data (emails, IPs, `stall.source`), production data or secrets;
  - doc 15 is the design reference.

  Make `CLAUDE.md` and `.github/copilot-instructions.md` point to it, folding the existing Copilot instructions into `AGENTS.md`.
- **Coding guidance:** add the "How we write code" and "Code review" sections to `AGENTS.md`, the `pr-reviewer` agent, the PR template and the `CLAUDE.md` import, as drafted in the appendix at the end of this doc. Paste them as written; fix only paths that have moved.
- **`ARCHITECTURE.md` at the repo root (round 72):** a short (2-3 page) current-state summary, distilled from doc 15: what runs where today, how a stall gets from the form to the map, the hosts, and where the docs are. Every later PR updates it where behaviour changes (round 119), so it has to exist first. Also create `docs/runbooks/README.md`, an index for the phone-friendly runbooks later issues add (round 120).
- **`linkage_diff_tests.yml`:** change the push trigger from `main` to `staging`.

**Acceptance:**
- Dependabot opens its first PRs against `staging`.
- CodeQL runs on a PR into `staging`.
- The repository's security tab shows alerts for the live lockfiles.
- `browserslist.yml` is gone.
- `ARCHITECTURE.md` and `docs/runbooks/README.md` exist.
- `AGENTS.md` has the coding and review sections, and is under 150 lines; a new PR shows the template.

**Ready when:** PR #4646 is merged and the maintainer has made `staging` the default branch.

**Suggested agent:** Claude (touches several workflows and the agent rules).

**Week:** 7 Dec.

---

## A1. Run Django's tests and the site's checks in GitHub Actions

**Goal:** every PR runs the Django test suite and the public site's checks, so the rest of the work is checked automatically.

**Context:**
- Tests run only locally today and need Postgres/PostGIS and a live Redis.
- Pytest config is in `django/pyproject.toml`: `--no-migrations -n auto -m 'not slow'`. Dependencies come from `uv.lock`.
- `prod_cicd.yml` builds `public-redesign` only on merge to `production`; nothing checks it on PRs.

**Do:**
- Add a workflow that runs on PRs into `staging` and `production`, and on pushes to `staging`, with path filters per job:
  - **`django`** (on `django/**`): PostGIS (matching production's major version; the deployed compose files aren't in this repo, so ask the maintainer for the version in the PR) and `redis:6.2` service containers; `uv sync --frozen`; `pytest`; `ruff check`; `ruff format --check`; **`python manage.py makemigrations --check --dry-run`**, so a model change without a migration fails.
  - **`public-redesign`** (on `public-redesign/**`): `pnpm install --frozen-lockfile`, typecheck, build and Biome. Cache the pnpm store.
- Cache uv. Give the workflow read-only `permissions:`.
- **Wider Ruff rules, in their own commit:** add `B`, `UP`, `SIM` and `C4` to `[tool.ruff.lint] select` in `django/pyproject.toml`. Counted on 2026-12-05: 151 violations (UP 107, SIM 20, B 19, C4 5), 109 fixed by `ruff check --fix`, about 40 by hand; 67 are in `app/sausage/loader.py`, mostly f-strings. Fix them all with no behaviour change; the fast suite plus the slow loader tests (`-m slow`) must pass before and after. Fix the real bug risks properly: mutable default arguments (B006, B008) and `raise ... from err` (B904). Ignore a rule in `pyproject.toml` only if fixing it would change behaviour, with a comment saying why.
- **Complexity:** add `C90` with `max-complexity = 10`. 16 functions exceed it today (5 above 20, mostly the loader); mark each with `# noqa: C901` so the rule checks new code, and list them in the PR for a post-NSW cleanup.
- **Knip** in `public-redesign` (unused files, exports and dependencies), run in the site job. Fix what it finds if it's a handful; otherwise ignore the existing ones in `knip.json`, list them in the PR, and leave the cleanup for after NSW.
- **`ruff format`:** two files fail `ruff format --check` today (including `app/management/commands/diagnose_election_benchmark.py`); format them so the check starts green.
- Add `.github/workflows/copilot-setup-steps.yml` with the same Postgres/PostGIS and Redis services, `uv sync` and `pnpm install`, so GitHub Copilot's agent can run the tests (round 119).

**Acceptance:**
- Both jobs pass on `staging` as it stands.
- A deliberately failing test, and a model change without a migration, each make it fail; check in the PR, then remove them.
- Runtime is under 10 minutes.

**Ready when:** A0 merged.

**Suggested agent:** Claude.

**Week:** 7 Dec (one PR with the Copilot setup and the Redis swap from A18).

**Refs:** doc 15 §7.4, round 104.

---

## A2. Upgrade Django's Python to 3.12 (minimal) — after NSW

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
- Check the Selenium/Firefox screenshot job, the RQ workers, the cron container and gunicorn (gevent worker) all start.

**Don't:** upgrade Django, DRF or anything else for its own sake.

**Acceptance:**
- CI (A1) is green.
- The image builds for `linux/amd64` and `linux/arm64` (staging runs on a Raspberry Pi).
- A manual smoke test passes on staging: admin login, stall submit, approve, the map loads, and the screenshot job runs.

**Ready when:** after NSW (bucket 3); comes back if part C goes ahead (round 155).

**Suggested agent:** Claude.

---

## A3. Shared client IP helper (fixes 500s on stall writes with extra proxy hops)

**Goal:** get the client IP safely, whatever the number of proxy hops.

**Where:** `django/demsausage/app/signals.py:83-97` (`pre_create_historical_record_callback`).
- `remote_addr, rest = forwarded_for.split(", ")` handles exactly two entries.
- `request.META["HTTP_X_FORWARDED_FOR"]` raises `KeyError` when the header is missing.

After the switchover the site posts writes to `backend.democracysausage.org` (Cloudflare → nginx → Django; doc 15 §6.0), the same hop count as today. But any extra hop or a missing header makes today's code 500 on every stall create or edit, so make it robust.

**Do:**
- Add `get_client_ip(request)` in one shared module, for example `app/sausage/request_ip.py`.
- Use the visitor IP that nginx resolves from Cloudflare (`cloudflare_real_ip.conf`'s `set_real_ip_from` list and `CF-Connecting-IP`; `django_proxy.conf` passes `X-Real-IP $remote_addr`). Read that one value rather than parsing `X-Forwarded-For` by position. Don't trust a client-supplied header that nginx hasn't vetted.
- Never raise; return `None` if no IP can be found.
- Replace the code in `signals.py` and any other place that parses `X-Forwarded-For`; grep for it.

**Acceptance:** tests cover 1-, 2- and 3-hop headers, a missing header and an IPv6 address.

**Ready when:** A1 merged. Pairs with A21 in one week, separate PRs.

**Suggested agent:** Copilot (small, clear tests).

**Week:** 14 Dec.

**Refs:** doc 16 §1 row 1; doc 07 §14.3 #8.

---

## A4. Anonymous stall create: allow only submitter fields

**Goal:** close the mass-assignment hole in anonymous stall creation.

**Where:**
- `StallEditingPermissions` allows `create` (`app/views/stall_views.py`). `create` picks one of **two** serializers by `submitter_type` (`stall_views.py:80-87`):
  - owners: `StallsOwnerManagementSerializer` (`app/serializers.py:1053`), an empty subclass of the admin `StallsManagementSerializer` (line 1030), so the client can set `status`, `previous_status`, `triaged_on`, `triaged_by` and `polling_place`;
  - all three tip-off types: `StallsTipOffManagementSerializer` (`serializers.py:1057`), whose fields include `status`, `triaged_on` and `polling_place`.
- Either way a client can bypass moderation, and the owner path can forge a moderator id.

**Do:**
- Give anonymous create its own serializer, for owners and for tip-offs (both paths), with an explicit allow-list of the fields the public form sends. Check `public-redesign`'s add-stall forms (`stallOwnerForm.tsx`, `stallTipOffForm.tsx`, `stallTipOffFormRunOut.tsx`, `stallTipOffRedCrossOfShameForm.tsx`) for the list.
- Force `status=PENDING` server-side, and make the triage fields read-only.
- Check the staff pending list and history pages, which crashed on forged values (doc 07 #2).

**Acceptance:**
- Tests show forbidden fields are ignored or rejected and the status is always Pending, for the owner and for each tip-off `submitter_type`.
- The public form still submits successfully. Add a test using each form's real payload shape.

**Ready when:** A1 merged. One PR with A5.

**Suggested agent:** Claude (serializer change the publisher reuses).

**Week:** 14 Dec.

**Refs:** doc 06 #1; doc 07 #2.

---

## A5. update_and_resubmit: submitters can't set status

**Goal:** a token holder can't self-approve.

**Where:** `StallsUserEditSerializer` (`app/serializers.py:979`) and its subclasses `StallsOwnerUserEditSerializer` and `StallsTipOffUserEditSerializer` (lines 1005, 1009), chosen in `StallsViewSet.get_serializer_class()`. Its `status` and `submitter_type` are writable. The view (`stall_views.py:163-168`) forces Pending only when the stall is Approved or Declined.

**Do:**
- Make `status` and `submitter_type` read-only for this route.
- Always set Pending on resubmit, as today's rules intend. Check the view for the exact current transitions and keep them.

**Acceptance:** tests show that a Pending stall can't be made Approved, and that the existing resubmit flows still behave as before.

**Ready when:** A1 merged. One PR with A4.

**Suggested agent:** Claude (with A4).

**Week:** 14 Dec.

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

**Ready when:** A1 merged. One PR with A10.

**Suggested agent:** Copilot (with A10; small, clear tests).

**Week:** 14 Dec.

**Refs:** doc 06 #2; doc 07 #4.

---

## A7. Constant-time signature checks, and the Mailgun webhook crash

**Goal:** no timing leaks on link or webhook checks, and no 500 on a malformed webhook call.

**Where:**
- `app/views/mail_management_views.py:31`: `make_confirmation_hash(stall.id, token) != signature` (opt-out).
- The stall edit token and signature checks in `StallEditingPermissions` (`app/permissions.py:59, 65`, `== signature`).
- `verify_webhook` in `mailgun.py:439-447` (`==` on the signature).
- **The webhook crash:** `mailgun_webhook` (`mail_management_views.py:42-56`) assigns `timestamp`, `token` and `signature` only when a `signature` object is present, and `event_type` only when `event-data` is present. A call without them raises `UnboundLocalError` (500) instead of the intended 406. `int(signature_data["timestamp"])` also raises on a missing or non-numeric value.

**Do:**
- Use `hmac.compare_digest` for every comparison of a token, signature or hash. Keep today's link scheme; ULID links come later.
- In `mailgun_webhook`, initialise the four values to `None`, read them with `.get()`, return 406 when any is missing or the timestamp isn't an integer, and never 500 on a malformed body.

**Acceptance:**
- Tests for valid and invalid signatures still pass, and grep finds no `==` or `!=` on these values.
- Webhook tests: no `signature` object, no `event-data`, a non-numeric timestamp, and a stale timestamp each get 406.

**Ready when:** A1 merged. One PR with A20.

**Suggested agent:** Copilot.

**Week:** 7 Dec.

**Refs:** doc 15 §6.0, §6.4; round 158.

---

## A8. Stall ULID column and ULID permalinks in emails — after NSW

**Goal:** every stall has a public ULID (round 66), for part C's links.

**Do:**
- Add `Stalls.ulid`, unique, indexed and non-null. Migrate in two steps: add it nullable, backfill from `reported_timestamp` (or the created time) so ordering is kept, then make it non-null.
- Generate a ULID on create (`python-ulid`, or a 20-line generator with `secrets`; say which in the PR).
- Use it in permalinks and part C's edit and opt-out links (doc 15 §6.4).

**Acceptance:** the migration is tested on a realistic synthetic dataset; tests cover uniqueness and ULIDs on create.

**Ready when:** after NSW (bucket 3), or with part C.

**Suggested agent:** Claude.

**Refs:** doc 15 §6.4, round 66.

---

## A9. Stop publishing `stall.source` publicly

**Goal:** `source` (which holds emails and URLs) appears only to logged-in admins (rounds 54-55).

**Do:**
- `source` lives on `PollingPlaceNoms` (`models.py:285`). The base `PollingPlaceNomsSerializer` (`serializers.py:424`) leaves it out.
- An admin subclass adds it back. It's used by the admin viewset, the CSV download, the management serializers, the admin save path (`_update_or_create_stall`) and **`approve`**, which writes noms through the base serializer (`stall_views.py:204`) with `source` in the payload from admin-redesign (`PendingStallsPollingPlace.tsx:180`). Without the switch, every approval would silently drop `source`.
- The public `by_ids` and search routes get public serializers.
- Grep for every serializer that nests stall or noms data (`PollingPlaceNomsSerializer`, around `serializers.py:434-455`) and check each public route.

**Acceptance:**
- Tests: an anonymous request to each public route (map, search, lookup, by_ids, nearby, export) has no `source` key.
- Admin routes and the CSV still include it, and approving a stall keeps its `source`.

**Ready when:** A1 merged.

**Suggested agent:** Copilot.

**Week:** 14 Dec.

**Refs:** doc 15 §4.1, rounds 54-55.

---

## A10. Staging email allowlist and HTTP timeouts in the send helpers

**Goal:** staging never emails real people, and an outbound call can't hang a worker.

**Where:** `mailgun.send()` in `app/sausage/mailgun.py` and `send_discord_webhook_message()` in `app/sausage/discord.py`.

**Do:**
- When `ENVIRONMENT` isn't `PRODUCTION`, send only to addresses in `EMAIL_ALLOWLIST` (comma-separated setting) and log-and-skip the rest, without logging the address.
- Add explicit `timeout=` values to every `requests` call in both helpers (for example 5 s connect, 10 s read).
- Put the guards inside these two functions, not at call sites.

**Acceptance:** tests cover allowlisted and non-allowlisted addresses on staging, production unaffected, and a timeout being passed.

**Ready when:** A1 merged. One PR with A6.

**Suggested agent:** Copilot (with A6).

**Week:** 14 Dec.

**Refs:** doc 16 §1 row 10.

---

## A11. Queue publishing only after commit, with a data version

**Goal:** the worker never publishes data from before the commit, and repeated jobs are harmless.

**Where (call sites of `task_regenerate_cached_election_data.delay`):**
- `app/signals.py:26, 35, 47, 61`;
- `app/sausage/loader.py:1976, 2061, 2285`;
- **Delete, don't replace,** the dry-run regeneration hacks at `loader.py:2098-2102` and `election_views.py:184-186`: `on_commit` makes them unnecessary;
- `app/views/pollingplace_views.py:515`;
- `cache_rehydration_on_init_tasks` (`sausage/elections.py:62-65`, run from `apps.py:19` and `rq/init.py:15` on every start). A25 removes it.

The loader-start call (`election_views.py:139`) stays as it is.

**Do:**
- Add `queue_election_publish(election_id)`. It registers one `transaction.on_commit` callback that increments `Elections.data_version` with an `F()` update, sets `data_changed_at`, then enqueues the job. **The bump happens after commit, not inside the caller's transaction:** a bump inside would row-lock the election for the rest of that transaction. `approve` sends email inside its transaction (`stall_views.py:182, 238`) and the loader migrates in one transaction (`loader.py:2091-2096`), so every other approval for that election would wait, including during the NSW load (~20 Feb, submissions open). The cost is at most one extra publish.
- Replace every call site above with it.
- Add a regression test for `approve` (`stall_views.py:181-241`): the job must see the approved data.
- Lock the stall row in `approve` with `select_for_update()`, as `decline` already does (`stall_views.py:247`), so two simultaneous approvals can't both succeed and send two emails.

**Acceptance:**
- Tests show no job is queued when the transaction rolls back, and that the job sees the committed data.
- Approving an unofficial stall, which creates a polling place (`stall_unofficial_views.py:257`), queues exactly one publish after commit (round 121).
- Existing dedup (same job name and meta) still applies.

**Ready when:** A12 merged, or in the same PR (A12+A11).

**Suggested agent:** Claude (publishing chain).

**Week:** holiday block.

**Refs:** doc 15 §5.2; doc 16 §1 row 2.

---

## A12. Publish-state columns on `Elections`

**Do:**
- Add `data_version` (int, default 0), `data_changed_at`, `published_version` (int, default 0), `published_at`, `last_publish_error` (text, blank), `map_image_key` (text, blank) and `map_image_failures` (int, default 0, used by A24).
- **The migration sets `data_version = 1` on every existing row** (a `RunPython` or `UPDATE` step), so each existing election publishes once when the publisher first runs (round 158). New rows keep the default 0 until their first change.
- Show the columns read-only in Django admin.

**Acceptance:** the migration applies cleanly on a freshly migrated database loaded with A21's federal-size fixture, and on staging's production copy (the maintainer checks the deploy). Existing rows have `data_version = 1`. No other behaviour change.

**Ready when:** A1 and A21 merged.

**Suggested agent:** Claude (with A11).

**Week:** holiday block.

**Refs:** doc 15 §5.2.

---

## A13. Screenshots and the loader on their own queue (round 135)

**Goal:** a publish never waits behind a Selenium screenshot or a long loader run.

**Context:** A24 already takes the screenshot out of the publish job and enqueues `task_generate_election_map_screenshot` after each publish. This issue only moves the slow jobs to a second queue.

**Where:**
- `django/demsausage/rq/jobs.py`: `task_generate_election_map_screenshot` (line 71) is on the `cache_hydration` queue.
- `rq/jobs_loader.py`: the loader job.
- `rq/custom_classes.py` (`CustomQueue.enqueue_call`): the existing deduplication.
- `supervisord.conf` and the dev `docker-compose.yml` for the workers. The deployed compose files are in `keithamoss/digitalocean-stack`; say in the PR what the maintainer needs to change there.

**Do:**
- Move the screenshot job and the loader job to a second queue, for example `slow`, via the `@job(...)` queue name. Add a worker for it in `supervisord.conf` and the compose files.
- **Rely on the existing deduplication; add no throttling code.** `_ensure_task_is_unique_in_scheduled_jobs` drops a request when a job with the same name is already waiting, giving at most one running and one waiting per election.

**Acceptance:**
- Tests: a burst of screenshot requests for one election results in at most one running and one queued job.
- A publish runs while a screenshot is running; check on staging.
- Note in the PR how long screenshots take back to back on staging. The sizing load test (D11) decides whether that load is acceptable.

**Ready when:** A24 merged; after the switchover (bucket 2).

**Suggested agent:** Claude (workers and compose files).

**Week:** 18 Jan to 6 Feb.

**Refs:** doc 15 §5.2, round 135.

---

## A14. `publish_election()`, storage sinks, `elections.json` and the key module

**Goal:** a provider-agnostic publisher that writes versioned files through a sink chosen in settings.

**Do:**
- **Key module:** create `app/sausage/publish_keys.py` holding **every storage key template** the publisher will write, including those A15, A16 and A24 fill in later: `data/elections.json`, the upcoming file, the version folder and its points, card and stats files, each compat copy (`api/0.1/...`, doc 15 §4.3) and the map image keys (`api/0.1/map_image/{id}.png`, `api/0.1/current_map_image.png`). Keys have no leading slash and no bucket prefix (doc 15 §4.1, round 158). Also export the compat-route-to-key table as JSON to `infra/cloudfront-function/publish_keys.json`, with a test that fails when the JSON is out of date. D5 builds the CloudFront Function from that file, so it can start before A16.
- Create `app/sausage/publishing.py` with a `Sink` interface (`put(key, bytes, content_type, cache_control, content_encoding=None)`, `get`, `delete`, `list`). Implement two (no memcached sink, round 136):
  - **local folder**, for dev; the dev nginx container serves it;
  - **S3**: the bucket from settings, an optional prefix (empty in both environments), and boto3's default credential chain (doc 16 row 5). Add `boto3`.
- **Setting `PUBLISH_TO_SINK`** (default off). When off, `task_regenerate_cached_election_data` keeps today's body (memcached); when on, its body is `publish_election(election_id)` (same job name and meta, so call sites and dedup are unchanged). Production keeps it off until the switchover window (round 157).
- In this issue `publish_election()` writes only `elections.json` and the upcoming file:
  - built from Postgres; entries carry the election's public details, polling day and state, `published_version`, `published_at`, the **full version folder name**, file URLs and the map image URL. **No submissions-open flag** (doc 15 §4.1, §5.3; round 129);
  - written in a **single PUT** (S3 replaces objects atomically; no temporary key, round 158);
  - the upcoming file lists every future hidden, non-test election with its public details; the site filters to 12 weeks (rounds 129-130);
  - hidden and test elections are left out; output is deterministic (sorted keys, ordered by id).
- **Version folders** are `v{n}-{yyyymmddHHMMSS}` (UTC publish time), for example `data/58/v143-20270116093012/` (round 158).
- Every `put` sets the file class's `Cache-Control` from doc 15 §4.1 (round 144). Never `no-cache`, `must-revalidate`, `s-maxage` or `no-transform`.
- **Hiding deletes files (round 161):** when an election is hidden or marked a test, the job drops it from `elections.json` and deletes `data/{id}/`, its compat copies and its map image through the sink. Test it with the local sink.
- **Only the publish worker writes `elections.json`.** An election save calls `queue_election_publish()` (deduplicated) rather than building the file in the web process, so two writers with different Postgres reads can't roll each other back.
- **Write the publish and map-image columns with a queryset `.update()`,** never `.save()`, so they don't re-fire `clear_elections_json` (`signals.py:64`) and loop.
- **Version rule:** read `data_version` first, then run the publish's queries in one `REPEATABLE READ` transaction, and use that number for both the folder name and `published_version`. A change committed while the job runs then has a higher version, so the waiting job publishes it.
- Set `published_version` and `published_at`; record failures in `last_publish_error`. If `published_version >= data_version`, do nothing, unless forced.
- On a storage error, fail the job and let RQ retry the whole publish 3 times with backoff. `elections.json` is written last, so a partial version stays invisible (round 128).
- One structured JSON log line per run: election, version, booth count, files written, bytes, and timings per stage (query, build, upload, flip, prune) (round 127).
- An nginx service in the dev compose stack serving the local sink's folder at `/data/` with production-like headers, including `Content-Encoding: br` for brotli files (round 127).
- **Republish controls (round 136):** a `republish` action on the elections API calling `queue_election_publish()`, and admin-redesign's "clear cache" mutation (`admin-redesign/src/app/services/elections.ts:181-187`, `map/clear_cache/`) replaced by a "Republish" button using it. A **`republish_all`** management command queues one job per election, current elections first, with **`--force`** to publish even when `published_version >= data_version` (round 158).
- **`publish_status` management command** (the publish-lag runbook command, doc 15 §8): one line per non-hidden election with `data_version`, `published_version`, `data_changed_at`, `published_at`, the lag (now minus `data_changed_at` when unpublished changes exist), and `last_publish_error` if set. `--json` for scripts. Add its use to the runbook.

**Acceptance:**
- Tests with the local sink: file contents, determinism, idempotence, `--force`, the folder name format and error recording.
- `publish_status` tests: an up-to-date election, one with unpublished changes (lag shown), and one with an error.
- The key JSON test passes and fails when a key template changes without regenerating the file.
- With `PUBLISH_TO_SINK` off, the job behaves exactly as today.

**Ready when:** A11 and A12 merged.

**Suggested agent:** Claude (publishing chain).

**Week:** holiday block.

**Refs:** doc 15 §4.1, §5.2, §5.3, §8.

---

## A15. `publish_election()`: points file and card chunk files

**Goal:** publish the site's read-path files in the decided layout (round 83).

**Do:**
- **Points file:** today's properties (`id` at the feature level, `noms`, `name`, `premises`, `state`, `ec_id`) plus `cf`, the card file key. Keep today's property names (round 127). Coordinates are rounded to 6 decimal places.
- **Card files:** booths in Hilbert-curve order, about 100 per file. Each file maps booth id to card. A card has every field the UI reads:
  - `name`, `premises`, `state`, `geom`, `address`, `divisions`, `entrance_desc`, `booth_info`;
  - `wheelchair_access`, **`wheelchair_access_description`** (the card crashes without it; publish `""` when empty);
  - `chance_of_sausage`, `has_approved_subs` (one annotated `Exists`);
  - `stall` with `noms`, `name`, `description`, `opening_hours` and `website`.
  - Leave out `extras`, `facility_type`, `stall.source` and other unread fields.
- **Naming:** every file goes into the version folder (`data/{id}/v{n}-{yyyymmddHHMMSS}/`), using A14's key module. Content hashing is deferred to after NSW.
- **Pruning (round 134):** after each publish, delete a version folder once it has been **superseded for more than 24 hours**: its successor's timestamp (in the next folder's name) is over 24 hours old. Never the current folder. Measuring from the folder's own timestamp would delete a version that was current for days on the next publish, and break every open tab.
- **Compression (round 125):** store the points and card files as brotli-11 only, with `Content-Encoding: br`. Never set `Cache-Control: no-transform`. The `/api/0.1` copies (A16) are stored uncompressed. Add the `brotli` package.

**Reference implementation:** `build_layouts.py` in git history at commit `0fd881b2` (`docs/modernisation/experiments/layout_measurement/`) shows the shapes, the Hilbert ordering and the card fields.

**Acceptance:**
- **Golden files:** publish A21's small synthetic fixture election to the local sink and compare every file byte for byte with checked-in expected output (round 124). The version folder's time part is fixed in tests (an injectable clock). Part B's tests load the same files (round 127).
- Every booth is in exactly one card file, file sizes are sensible, and output is deterministic.
- A federal-size publish (A21's fixture) takes about 6 s or less on staging hardware. Report the time; it also feeds the backfill estimate (doc 20 D12).

**Ready when:** A14 merged.

**Suggested agent:** Claude.

**Week:** holiday block.

**Refs:** doc 15 §4.1, §4.4.1, round 83.

---

## A16. `publish_election()`: `/api/0.1` compatibility copies and stats

**Do:**
- Publish exact copies of today's public responses, without `stall.source`, for external users, at the keys in A14's module:
  - `/api/0.1/map/?election_id=N` (`export/` was dropped, maintainer, 2026-12-31);
  - `elections/public/` (dropping test elections);
  - `elections/upcoming/` (public details only);
  - `elections/{id}/stats/` (today's shape).
- **No CORS headers** on these copies, matching today (round 157).
- Publish stats (Sausagelytics) with each publish, into the version folder (for the site) and as the compat copy. Time the query; if it pushes freshness past the target, run it after the `elections.json` flip in the same job, and write it to a stable, short-cached key outside the version folder (doc 15 §5.2), because a listed version folder never changes.
- Map images are A24.

**Acceptance:** tests compare each copy with the live view's response for the same fixture data; they must be byte-identical apart from documented differences.

**Ready when:** A15 merged (the stats file sits in the version folder).

**Suggested agent:** Claude.

**Week:** 4 Jan.

**Refs:** doc 15 §4.3, §5.2.

---

## A17. Backfill command

**Goal:** one command that publishes every election, for the switchover window.

**Do:**
- Add a `backfill` management command that publishes every non-hidden, non-test election once, synchronously, through a sink given on the command line (doc 16 row 9), and prints one JSON line per election (its A14 log line) plus a summary with the total time.
- **`--force`** publishes even when `published_version >= data_version` (round 158).
- Write the branded fallback card (A24) for any election with an empty `map_image_key`, and write `api/0.1/current_map_image.png` for the primary election, so the home page's `og:image` and the `current_map_image/` Cronitor check work even if the first screenshot after the flip fails.
- Safe to re-run; it carries on past a failed election and lists failures at the end, with a non-zero exit code.
- Order: current elections first, then the rest, newest first.

**Acceptance:** it runs on staging against the production copy (the maintainer runs it); the summary shows each election's time; a re-run is harmless.

**Ready when:** A15 and A24 merged.

**Suggested agent:** Claude.

**Week:** holiday block.

---

## A18. Small fixes while touching this code

**Do:**
- `clear_elections_json` is registered for `post_delete`, which passes no `created`, so deleting an election raises `TypeError` (`signals.py:66-67`). Fix it. (A25 removes the function's memcached body; whichever lands second resolves the overlap.)
- Swap Redis to the official `redis:6.2` image, replacing the unpullable `bitnami/redis:6.2-debian-10`. Its password config (bitnami environment variables) and data path (`/bitnami/redis/data`) change with it. **This part ships in the week of 7 Dec with A1.**
- `get_default_election()` now moves to A24, which needs it.
- **Postgres TLS (round 84):** add a `DB_SSLMODE` setting, read from the environment into `DATABASES["default"]["OPTIONS"]["sslmode"]` (`settings.py:201`), defaulting to libpq's `prefer` so nothing changes until it's set. The maintainer checks production's and the Pi's Postgres have `ssl = on` (inputs §13), then sets `DB_SSLMODE=require` in each secrets env file. Document it in `ARCHITECTURE.md` and the runbook. It also makes a home-hosted database safer later (round 86).

**Acceptance:** each fix has a test, or a note for the Redis swap, which is checked on staging. A settings test shows `DB_SSLMODE` reaches the connection options.

**Ready when:** A1 merged (Redis swap); A11 merged (dry-run removal). Setting `require` waits for inputs §13.

**Suggested agent:** Copilot.

**Week:** 7 Dec (Redis swap); 18 Jan to 6 Feb (the rest).

---

## A19. Azure AD login: stop using the email claim as the user id (round 106)

**Decided 2027-01-01: removed.** Nobody signs in with Microsoft, so #4758 takes it out and refuses Google logins whose email isn't verified. The rest of this issue is kept for the record.

**Goal:** close a likely admin account takeover ("nOAuth").

**Where:** `django/demsausage/app/auth.py` `social_uid`: for `AzureADOAuth2` it returns `{"uid": response["email"]}`.
- `AzureADOAuth2` signs in through the multi-tenant `common` endpoint.
- Admin access is an email allowlist (`AllowedUsers`, `allowed_email`).
- The Azure AD `email` claim can be set by any tenant's admin, so it doesn't prove ownership of the address.

**Do:**
- **Maintainer, first:** run `docs/modernisation/experiments/azure_login_usage.sql` (round 108). **If nobody uses Microsoft login, remove `AzureADOAuth2` from `AUTHENTICATION_BACKENDS`** and the custom `social_uid` branch; the rest of this issue then doesn't apply. Otherwise, check the Azure app registration (multi-tenant? older than mid-2023? unverified email claims removed? which organisation's accounts sign in?).
- **Use the immutable `oid` with `tid` as the uid.** Migrate existing `UserSocialAuth` rows for the Azure AD provider: map each by its current email to the `oid` on that user's next login, or by a one-off script run with admin consent.
- If only one organisation's accounts are used, **pin the tenant** (`AzureADTenantOAuth2` with `TENANT_ID`).
- When checking the allowlist, require the email to be verified (reject unverified domains via `xms_edov`, or use `preferred_username`/`upn` only from the pinned tenant).
- Check the Google path too: the uid is Google's `sub` (fine); the allowlist check should require `email_verified`.

**Acceptance:**
- Tests: a forged Azure response with an allowed email but a different `oid`/`tid` can't sign in as the existing admin.
- Existing admins can still sign in after the migration. Google login is unaffected.

**Ready when:** A1 merged and the maintainer has run the Azure query. **Production:** reaches production at the switchover unless the maintainer chooses a hotfix (doc 20 question 2).

**Suggested agent:** Claude if it's the full fix; Copilot if it's the one-line removal.

**Week:** 7 Dec.

**Refs:** doc 15 round 106.

---

## A20. Frontends: make the browser floor explicit; remove the `browserslist` leftover (round 126)

**Goal:** one honest statement of which browsers the site supports, in the place the build actually reads.

**Context (verified 2026-12-05):**
- `public-redesign` and `admin-redesign` both carry a `browserslist` field in `package.json` (`">0.2%", "not dead", "not op_mini all"`), left over from Create React App.
- **Vite doesn't read it.** Vite 6's `build.target` defaults to `modules` = `es2020, edge88, firefox78, chrome87, safari14`, and `build.cssTarget` to the same.
- The only package in `public-redesign`'s lockfile that reads browserslist is Babel's `@babel/helper-compilation-targets`, through `@vitejs/plugin-react`. Both apps install that plugin but **import `@vitejs/plugin-react-swc`**, so it's unused.
- A production build of `public-redesign` with and without the `browserslist` field produced byte-identical output.
- Something still prints a "caniuse-lite is 22 months old" warning during the build, without affecting the output.

**Do (each app):**
- Set `build.target` explicitly in `vite.config.ts` to `['es2020', 'edge88', 'firefox78', 'chrome87', 'safari14']`, with a comment saying it's the supported-browser floor and pointing to doc 15 round 125 (brotli relies on it).
- Delete the `browserslist` field from `package.json`.
- Remove the unused `@vitejs/plugin-react` devDependency.
- Find what prints the browserslist warning, and note it in the PR.

**Acceptance:** the build output is byte-identical before and after (compare hashes, excluding `.map`), or the PR explains why not; CI and the apps still work.

**Ready when:** A1 merged (its `public-redesign` job checks this). One PR with A7, or separate if simpler.

**Suggested agent:** Copilot.

**Week:** 7 Dec.

---

## A21. Minimal synthetic data and a migratable fresh database (round 141)

**Goal:** agents (synthetic data only, round 139) and the load tests (round 140) get a realistic database without production data.

**Context:** doc 10 found a fresh database can't migrate. Migration 0028 hard-codes the `demsausage` schema, and 0052 is a data migration that imports the live model.

**Do:**
- **Patch the two migrations:** make 0028 schema-agnostic, and make 0052 use the historical model (`apps.get_model`). Production has already run both, so this changes nothing there. Check by running `migrate` from empty against PostGIS.
- **Add a `generate_synthetic_data` management command:**
  - Federal-size by default: about 7,000 booths across all states, about 3,600 stalls with history rows, plus realistic noms, divisions and opening hours.
  - Booth positions come from the public Federal 2025 map file, passed in as a path or downloaded once (positions only, not committed). All names, addresses, stall text and people are generated (round 142).
  - A `--small` flag (a few hundred booths, with made-up positions) for quick dev and tests.
  - Deterministic with `--seed`. Fake names, emails and IPs from reserved ranges (`example.com`, `192.0.2.0/24`, `2001:db8::/32`). Refuses to run when `ENVIRONMENT` is `PRODUCTION`.
- **Commit both sets as fixtures** (round 143): the small one for tests, golden files and agents; the federal-size one (gzipped `.json.gz`) for dev and the load tests. Don't commit the map file it was built from.
- Document the commands in `AGENTS.md`.

**Out of scope:** the rest of doc 10, after NSW.

**Acceptance:**
- In CI, `migrate` from an empty PostGIS database succeeds.
- Both committed fixtures load into a freshly migrated database.

**Ready when:** A1 merged.

**Suggested agent:** Claude.

**Week:** 14 Dec.

---

## A22. Stall emails link to the booth, not the stall (round 154)

**Goal:** permalinks in NSW stall emails keep working after the switchover, without ULIDs.

**Context:** today's stall permalink is `/{election}/stalls/{id}`, which the site resolves through `polling_places/stall_lookup/`. That route is retired for the public at the switchover, and no stall lookup is published.

**Where (`django/demsausage/app/sausage/mailgun.py`, checked 2026-12-05):**
- **Four inline `STALL_PERMALINK` values** in the approval emails, at about lines 185, 220, 250 and 274 (owner, tip-off, run-out and red-cross templates);
- **`get_stall_permalink()`** at line 300, used by `get_edited_stall_promotion_html()` (line 309), which already returns no link when the stall has no active polling place.

**Do:**
- Add one helper, `get_booth_permalink(stall)`, and use it in all five places.
- Match the site's encoding exactly (`public-redesign/src/features/pollingPlaces/pollingPlaceHelpers.ts:21-22`): `encodeURIComponent(name.replace(/\s/g, '_'))`, likewise for premises. In Python: `re.sub(r"\s", "_", value)` then `urllib.parse.quote(..., safe="!~*'()")`, which leaves the same characters unescaped as `encodeURIComponent`.
- The URL is `/{election}/polling_places/{name}/{premises}/{state}/`, or `/{election}/polling_places/{name}/{state}/` when premises is empty (`pollingPlaceHelpers.ts:24-27`). The election part keeps `get_url_safe_election_name()`.
- **An approved stall with no polling place** (approval normally links or creates one, so this shouldn't happen): the approval emails link to the election's map, `/{election}/`, since their templates expect a link. The edit-promotion text keeps today's behaviour of no link.
- Leave edit and opt-out links unchanged.

**Out of scope:** the site's `/{election}/stalls/{id}` route (B7).

**Acceptance:** email tests check the booth URL for a stall with premises, without premises, with spaces, `&`, `/` and an apostrophe in the name (matching the site's helper on the same input), and with no polling place (the election map link).

**Ready when:** A1 merged.

**Suggested agent:** Copilot (small, clear tests).

**Week:** holiday block.

---

## A23. `backend.` hostname: Django and nginx side (rounds 148, 157)

**Goal:** the public site's writes and the opt-out links work against `backend.democracysausage.org` (and `staging-backend.`), cross-origin.

**Context:**
- Doc 15 §6.0. Cloudflare DNS and the rate-limit rule are part D (D6). The site's `VITE_API_BASE_URL` change is part B (B1, B8).
- **Production's server blocks aren't in the repo.** `nginx-prod/nginx/` holds `nginx.conf`, `mime.types`, `cloudflare_real_ip.conf`, `django_proxy.conf` (which proxies to the `demsausage-backend` upstream), `django_memcached.conf` and `conf.d/gzip.conf`. The image replaces `/etc/nginx` with that folder; the server blocks themselves are maintained by hand on the VM (and the Pi).
- Opt-out links are built from `PUBLIC_API_BASE_URL` (`mailgun.py:197, 232` and the run-out and red-cross templates): `{api_url}/0.1/mail/opt_out/?format=json&stall_id=...&token=...&signature=...`, so the path on `backend.` is `/api/0.1/mail/opt_out/`, a `GET`.

**Do:**
- **Django settings** (`django/demsausage/settings.py`):
  - add the `backend.` hostnames to `ALLOWED_HOSTS` through the environment;
  - make sure the public site's origins (production, `preview.`, staging, dev) are in `ALLOWED_HOSTS_AND_WHITELIST`. It's the one variable behind `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` and the CSRF origins (`settings.py:42-46`); there's no separate `ALLOWED_HOSTS` variable. `preview.` is needed for the switchover's test submission (doc 20 §5.2 step 7);
  - set `CORS_PREFLIGHT_MAX_AGE` (for example 7200);
  - check whether `CORS_ALLOW_CREDENTIALS = True` is still needed (public writes send no cookies; admin is same-origin) and say what you find in the PR.
- **`PUBLIC_API_BASE_URL`** (round 157): set to `https://backend.democracysausage.org/api` for production and `https://staging-backend.democracysausage.org/api` for staging in the env templates and `ENVIRONMENTS.md`. The values change on each server's env file (staging now, production in the switchover window). Old opt-out links break after the switchover (accepted).
- **nginx:** commit the server block as `nginx-prod/nginx/backend_server.conf` (outside `conf.d/`, so the image doesn't load it by itself). It:
  - serves the `backend.` hostnames, includes `cloudflare_real_ip.conf`, and uses the VM's existing TLS setup (say in the PR which certificate it expects; the runbook checks it covers `backend.`);
  - proxies only `/api/0.1/stalls` and below (submit, the token-checked `GET` for the edit page, `update_and_resubmit`), `/api/0.1/mail/opt_out/` and `/api/0.1/health/` to Django through `django_proxy.conf` (PR #4797 adds `GET /api/0.1/polling_places/search/`, which external API users call);
  - returns 404 for everything else.
- **Test in CI:** a small job (or a step in A1's workflow) runs `nginx -t` in the `nginx-prod` image with the block included, a stub `demsausage-backend` upstream, and a self-signed certificate generated in the job.
- **Health route** (round 160, doc 20 question 9): `GET`/`HEAD /api/0.1/health/`, anonymous, runs `SELECT 1` and returns 200 `{"ok": true}`, or 503 if the database can't be reached. No details in the body. Cronitor checks it (D13). Keep it out of the rate-limit rule.
- **Runbook:** installing the block on the VM and the Pi is a manual step (copy into the server-block folder, set the certificate paths, `nginx -t`, reload). Staging's goes in now; production's in the switchover window (doc 20 §5).

**Acceptance:**
- Tests: a CORS preflight and a POST from the public origin to the stall create route succeed; a request from another origin gets no CORS headers.
- The CI `nginx -t` check passes.
- Tests: the health route returns 200, and 503 when the database query fails.
- A manual check on staging once D6's `staging-backend.` exists: submit and edit a stall, and follow an opt-out link from an allowlisted test email.

**Ready when:** A1 merged.

**Suggested agent:** Claude (Django, nginx and the runbook).

**Week:** holiday block.

---

## A24. Map images through the sink (round 157)

**Goal:** the map image routes keep working after memcached goes, served from the data bucket.

**Where:**
- `rq/jobs.py`: `task_regenerate_cached_election_data` takes a screenshot inline (lines 55-60) and writes it to memcached; `task_generate_election_map_screenshot` (line 71) does the same on its own (lines 82-87).
- `app/webdriver.py`: `get_map_screenshot()` loads `{PUBLIC_SITE_URL}/{election}?embed=1` in Firefox.
- `app/sausage/elections.py:43-44`: `get_default_election()` uses `.get()`, which raises when there's no primary election.
- `app/views/election_views.py:111-121`: `set_primary` clears `is_primary` with `.update()` (no signals), then saves the new primary.
- The `map_image/`, `map_image/{id}/` and `current_map_image/` views (`election_views.py:225-290`) serve a fallback PNG and queue a screenshot on a cache miss.

**Do:**
- **Split the screenshot out of the publish job** (doc 15 §5.2): with `PUBLISH_TO_SINK` on, `publish_election()` enqueues `task_generate_election_map_screenshot` after a successful publish instead of taking it inline. (A13 later moves that job to its own queue.)
- **The screenshot job writes through the sink** when `PUBLISH_TO_SINK` is on: `image/png`, short-cache class, at `api/0.1/map_image/{id}.png` from A14's key module, then sets `map_image_key`. If the election is the primary one, it also writes `api/0.1/current_map_image.png`. With the setting off, today's memcached writes stay (A25 removes them).
- **The current copy follows the primary election:** when an election is saved with `is_primary` true (`set_primary`'s save fires `post_save`), copy its image, or its fallback card if it has none, to the current key.
- **Branded fallback card:** when an election is created, draw a card with Pillow (the site's logo and the election name, 1200×630) and write it to the election's key. A17 uses the same function for elections without an image. Add `Pillow`.
- **Failures:** on a failed render, keep the last good image, send the error to Sentry and increment `map_image_failures`; reset it on success. On the **third failure in a row**, post one Discord message (round 65), through `send_discord_webhook_message()`.
- **`get_default_election()`** returns `None` instead of raising when there's no primary election (moved from A18).
- **Staging's site is behind Cloudflare Access** (D6). The screenshot job gets through with the Access service token: it requests the site with the `CF-Access-Client-Id` and `CF-Access-Client-Secret` headers (from settings, set only on staging), takes the `CF_Authorization` cookie from the response, and adds it to the Selenium session before loading the page. D6 checks this works; the fallback is an Access bypass for the Pi's egress address.

**Acceptance:**
- Tests with the local sink: an image written per election; the current copy written for the primary and rewritten when the primary changes; the fallback card written on create; three failures post one Discord message and a success resets the count; no primary election doesn't raise.
- On staging: a publish produces an image at its key, through Access.

**Ready when:** A14 merged (the key module and the setting); D6's Access service token exists for the staging check.

**Suggested agent:** Claude.

**Week:** holiday block.

**Refs:** doc 15 §4.5, §5.2; rounds 65, 135, 157.

---

## A25. The switchover Django PR (round 158)

**Goal:** remove memcached and the public-only read views, and put the kept lookups behind login. Merged into `staging` during the staging rehearsal, then deployed to production with the DNS flip (doc 20 §5).

**Where (checked 2026-12-05):**
- **Memcached:**
  - `settings.py:182-189`: `CACHES` uses `djpymemcache.backend.PyMemcacheCache` (line 184) with `MEMCACHED_LOCATION`;
  - `signals.py:16` imports `clear_elections_cache`, called by `clear_elections_json` (lines 66-67);
  - `sausage/elections.py:15-16`: `clear_elections_cache()` (`cache.delete`), and the cache-key helpers below it (lines 19-41);
  - `rq/jobs.py:44, 50, 56, 60` (the old regeneration body, kept behind `PUBLISH_TO_SINK` until now) and `83, 87` (the screenshot job's memcached writes);
  - `views/election_views.py:78, 82` (inside the `public` view) and `views/pollingplace_views.py:486, 540` (inside the `map/` and `export/` list views), and the `map/clear_cache/` action (`pollingplace_views.py:489-521`), replaced by A14's Republish;
  - `serializers.py:348, 374`: the election stats cache. **This one stays,** on Django's local-memory cache;
  - `django-pymemcache` in `pyproject.toml:24` and `uv.lock`; the `memcached` service in the dev `docker-compose.yml` (the deployed compose files are in `keithamoss/digitalocean-stack`; the maintainer removes it there, doc 20 §4.1); `MEMCACHED_LOCATION` in the env templates;
  - `cache_rehydration_on_init_tasks` (`sausage/elections.py:62-65`) and its calls in `apps.py:19` and `rq/init.py:15`.
- **nginx:** `nginx-prod/nginx/django_memcached.conf`; `ADD build/public-redesign.tgz` in `nginx-prod/Dockerfile:14`; the `public-redesign` build steps in `prod_cicd.yml` and `staging_cicd.yml` (the site deploys through D7 now).
- **Public-only read views to remove:** `map/` (`PollingPlacesGeoJSONViewSet`), `export/` (`PollingPlacesJSONViewSet`), `elections/public/` and `elections/upcoming/` (actions on `ElectionsViewSet`), `map_image/` (`ElectionMapStaticImageViewSet`) and `current_map_image/` (`ElectionMapStaticImageCurrentDefaultElectionViewSet`, `urls.py:125-129`). admin-redesign calls none of them (grep checked 2026-12-05).
- **Lookups that now require login** (all `AllowAny` today; PR #4797 then reopens `search/` to logged-out callers, by name only): `polling_places/search/` (`PollingPlacesSearchViewSet`), `polling_places/lookup/`, `polling_places/stall_lookup/`, `polling_places/nearby_bbox/` (actions on `PollingPlacesViewSet`), `polling_places/nearby/` (`PollingPlacesNearbyViewSet`) and `elections/{id}/stats/`.

**Do:**
- `CACHES` becomes `django.core.cache.backends.locmem.LocMemCache`; delete every other memcached use above, and the `PUBLISH_TO_SINK` switch with the old job body (the publisher is always on).
- Remove the public-only views and their routes. Set `IsAuthenticated` on the six lookups.
- Remove `django_memcached.conf`, the Dockerfile line and the CI build steps above.
- **Runbook order** (doc 20 §5): the VM's hand-maintained public server blocks include `django_memcached.conf`, so they're removed **before** the new nginx image starts, or nginx won't start. The same goes for the Pi at the rehearsal.

**Acceptance:**
- Tests: the removed routes 404; the six lookups return 401/403 anonymously and work logged in; the stats view still caches; no import of `django.core.cache` remains outside the stats code.
- `nginx -t` passes on the new image with `backend_server.conf` and without `django_memcached.conf`.
- On staging (the rehearsal): admin-redesign still works end to end.

**Ready when:** A14, A16 and A24 merged; merged into `staging` at the D12 rehearsal, not before.

**Suggested agent:** Claude.

**Week:** 4 Jan (on staging); deployed 30-31 Jan.

**Refs:** doc 15 §9.4; round 158.

---

## A26. One "open" rule in Django, with shared test vectors (round 158)

**Goal:** Django and the site agree exactly on whether an election is open (doc 15 §5.3).

**Context:** today there are four rules: `get_active_elections()` (`sausage/elections.py:47-50`), `Elections.is_active()` on the UTC date (`models.py:107-108`, used by `stall_views.py:128, 145` and `stall_unofficial_views.py:226`), `is_it_election_day` (`elections.py:53`) and `is_election_active` on the Perth date (`sausage/election_benchmark.py:59`). The site has its own (`public-redesign/src/features/elections/electionHelpers.ts:7`, `isElectionLive`).

**Do:**
- Add `is_election_open(election, state=None, now=None)` in `sausage/elections.py`: open until the end of polling day in the state's time zone. Federal elections use the booth's state, or the stall's location state for an unofficial stall; with no state, use the latest time zone (Perth), so nothing closes early.
- **Polling date:** `election_day` is a `DateTimeField` saved by admin as midnight Perth. Read it in `Australia/Perth` to get the polling date. Today's `is_active()` takes the UTC date, which is the day before, so stall edit links return 418 from 11:00 AEDT on polling day; this fixes that. `elections.json` publishes the polling date as a plain `YYYY-MM-DD`.
- Use it for every decision about accepting submissions and edits (`stall_views.py:128, 145`, `stall_unofficial_views.py:226` and the create path's `get_active_elections()` at `stall_views.py:76`). Leave the stats benchmark (`is_election_active`) alone unless it decides submissions.
- **Shared test vectors:** `shared/test-vectors/election_open.json`, a list of `{polling_day, jurisdiction, state, now, open}` cases covering each state's time zone, daylight saving on both sides, one minute before and after midnight, and federal with and without a state. Pytest reads it here; B2's Vitest reads the same file. Whichever of A26 and B2 lands first creates the file.

**Acceptance:** all vectors pass; existing stall tests pass; a submission one minute after midnight in the state's time zone is rejected and one minute before is accepted.

**Ready when:** A1 merged.

**Suggested agent:** Copilot (small, clear tests).

**Week:** holiday block (first, so B2 can share the vectors).

**Refs:** doc 15 §5.3, round 129.

---

## A27. Backfill `--diff` (round 157)

**Goal:** prove the compat copies match Django's live responses for every election, before the switchover.

**Do:**
- Add `--diff` to the `backfill` command (A17): for every election, compare each published compat file (A16) with the response of Django's live view for the same request, and print a JSON report of differences.
- Ignore the documented differences (no `stall.source`, no test elections in `elections/public/`, `elections/upcoming/`'s public details and date bound).

**Acceptance:**
- Tests with fixture data: identical copies give an empty report; a changed field shows up.
- The maintainer runs it on staging against the production copy; the report is clean or each difference is explained in the PR or the rehearsal notes. It's on the go/no-go list.

**Ready when:** A16 and A17 merged.

**Suggested agent:** Claude.

**Week:** 4 Jan.

---

## Not in part A (for reference)

- The read path in `public-redesign` (part B, doc 20 §6).
- Functions, store, queue and ingest (part C).
- Terraform, the new AWS account and the switchover (part D, doc 20 §5-§6).
- The shared package location (`shared/demsausage_core/`, round 78) is set up when part C starts. `shared/test-vectors/` (A26) comes first.

---

## Appendix: agent coding guidance (drafted for A0)

A0 pastes these into the repo as written. They replace `.github/copilot-instructions.md`'s current rules, which are folded in. Claude Code and Copilot's agent and code review all read `AGENTS.md` (Copilot uses the nearest one in the tree), so there is one file, not one per tool.

**How these were written** (research, December 2026): keep the file short and only say what an agent can't work out by reading the code (commands, misleading code, decisions made outside the repo); agents copy the patterns they find and produce more duplication than people do, so reuse gets named targets; rules with no exceptions go in CI, not prose. **Add a rule only after correcting the same mistake twice,** and review the file after the first batch of PRs merges.

### `AGENTS.md`: "How we write code"

```markdown
## How we write code

Small, plain code a part-time maintainer can review in minutes.

**Reuse before you write.** Search for an existing helper and extend it rather than adding a near-copy:
- election rules: `django/demsausage/app/sausage/elections.py` (`is_election_open`, A26);
- publishing: `app/sausage/publishing.py` and `queue_election_publish()` (A11, A14);
- email: `app/sausage/mailgun.py`; Discord: `app/sausage/discord.py`;
- background jobs: `rq/jobs.py`, through the deduplicating queue in `rq/custom_classes.py`;
- site data: RTK Query in `public-redesign/src/app/services/`; shared UI in `src/app/ui/`.

**Don't copy these, even though they're in the repo:**
- `admin/`, `public/`, `admin-legacy/`, `public-legacy/`: dead frontends. The live ones are `admin-redesign/` and `public-redesign/`.
- Public serializers that subclass admin ones (`StallsOwnerManagementSerializer`, `StallsTipOffManagementSerializer`): every public endpoint gets its own serializer with an explicit field list.
- memcached and `cache_rehydration_on_init_tasks`: being replaced by publishing (A25).

**Keep it lean.**
- Write only what the issue asks for: no options, settings, abstractions or fallbacks "for later".
- Don't refactor code the issue doesn't touch. If something nearby is wrong, say so in the PR.
- Delete what your change makes unused (code, imports, settings, tests). Don't comment it out.

**Docstrings and comments.** Docstrings on new and changed functions, in plain language: what it does, its parameters and return value, and an example where it helps. Scale it to the function: a short helper may need one line; a public helper, a rule or anything with edge cases gets the full version. Comments explain *why*, citing the decision round or issue where useful (`# Round 129: open until the end of polling day in the state's time zone.`). In longer functions, separate the steps with blank lines.

**Errors.** Catch only what you can handle; let the rest reach Sentry. Chain with `raise ... from err`. Type hints on new Python; no `any` in TypeScript.

**Tests.** Test behaviour that matters and regressions. No tests that restate the implementation, or that assert something removed is absent unless it's a lasting security, privacy or accessibility rule. Write the failing test first when it clarifies a bug.

**Before you open the PR:** re-read the diff as the reviewer and remove anything the issue didn't ask for. Fill in the PR template, including the commands you ran and their output.
```

### Review agent: `.claude/agents/pr-reviewer.md` and Copilot code review

The same brief for both: the Claude agent file (`tools: Read, Grep, Glob`), and a "Code review" section at the end of `AGENTS.md` for Copilot's review.

```markdown
Review a pull request you didn't write, against the issue it closes. Report only:
- anything the issue asks for that isn't done, or doesn't have the tests it lists;
- correctness and security problems;
- new code that duplicates an existing helper (name the helper);
- anything added that the issue didn't ask for: options, abstractions, refactors, files.
Skip style and naming; the linters handle style. Don't suggest new abstractions or extra tests for cases that can't happen. A short list, or none, is a good review.
```

Each finding is **addressed** before the PR is marked ready: fixed, or declined in a one-line reply saying why (doc 20 §7). Authors request Copilot's review on every PR and, after fixing its comments, request it again, until a review has nothing new to act on (at most 4 rounds).

### `.github/pull_request_template.md`

```markdown
Closes #

**Reused:** existing code this builds on
**Removed:** what it deleted or made unused
**Outside the issue:** anything changed that the issue didn't ask for, and why (or "nothing")
**Checked:** the commands run, with their output
```

### Wiring

`CLAUDE.md` at the root is one line: `@AGENTS.md`. `.github/copilot-instructions.md` says "Follow `AGENTS.md`." The existing `.github/instructions/testing.instructions.md` stays.
