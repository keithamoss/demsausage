# NSW overnight build: consistency pass report

Trial branch: `claude/nsw-trial` (scratch, no PR): every one of the 41 PR branches merged onto `claude/nsw-build`, after the fixes below. Each PR branch is an ancestor of it.

## (a) Recommended merge order

Before merging a stacked PR, retarget it to `claude/nsw-build` once its parent has landed.

1. **Independent A fixes:** #4673 A0, #4653 A3, #4672 A26, #4670 A4/A5, #4671 A6/A10, #4674 A9, #4675 A7/A20, #4676 A1, #4701 A18, #4706 A23, #4700 A22.
   - New dependencies from tonight: A3 before A9; A26 and A4/A5 before A21. Each later PR now has the earlier branch merged in.
2. **The A chain:** #4677 A21, #4705 A12/A11, #4710 A14, #4734 A15, #4738 A24, #4739 A16, #4740 A17, #4741 A13, #4744 A27, #4745 A25.
3. **B:** #4702 B11, #4703 B13, #4704 B1, #4707 B7, #4708 B8, #4709 B2, #4726 D7, #4711 B3, #4743 B9, #4735 B4, #4736 B6, #4737 B5, #4742 B10.
4. **D:** #4727 D1, #4728 D3, #4729 D2, #4730 D4, #4733 D5 (after A14, which it merges), #4731 D8 (after D5; its base is now `claude/nsw-d5`), #4732 D6 (merges D2).

## (b) Trial-merge results (final trial, after the fixes)

| Check | Result |
|---|---|
| `makemigrations --check --dry-run` | No changes |
| Django fast suite | **595 passed, 1 failed**, 2 xfailed. The first trial had 574 passed, 3 failed and 19 errors. The failure is decision 1 below. |
| Django slow (`-m slow`) | 7 passed |
| `ruff format --check` | 184 files clean |
| `ruff check` | **4 errors**, all C901 (decision 2) |
| Site: `pnpm install`, `biome check` (138 files), `tsc --noEmit`, `build` | All pass |
| Site: `pnpm test` | **144/144**. The first trial had 143 passing and 1 failing (B4/B9, fixed). |
| CloudFront Function `node --test` | 74/74 |
| Terraform 1.17.3 `fmt -check -recursive infra` | Pass |
| `init -backend=false` + `validate` | 5/5 roots pass (account, bootstrap, cloudflare, envs/staging, envs/production) |

## (c) Conflicts and how they were resolved

- **A4/A5 `stall_views.py` `create()`:** A26's `is_election_open` check first, then A4's `save(status=PENDING)`. The same conflict came up and was resolved the same way when I merged A12 into A14.
- **A1 and B1 `pnpm-lock.yaml`:** `package.json` merged cleanly (A7 drops `@vitejs/plugin-react` and `browserslist`; A1 adds `knip`). The lockfile was regenerated with `pnpm install --lockfile-only`.
- **A23 `ENVIRONMENTS.md`:** kept both A18's `DB_SSLMODE` section and A23's `backend.` paragraph.
- **A21 `signals.py`:** A18's signature (no `created`, because `post_delete` has none) plus A21's raw-loaddata guard.
- **A12/A11:**
  - `models.py`: A12's publish-state columns and `save()`. Dropped `is_active()`, which A26 had already removed.
  - `signals.py`: `queue_election_publish` plus A3's `get_client_ip` import.
- **A14 `.gitignore`:** keep both `/publish/` and the `*.egg-info/` rule.
- **A16 `publishing.py` / `test_publishing.py`:** A16 is a sibling of A24. I used the resolution from A27's own merge of A16 (0ff16ac): both import sets, a combined docstring, the screenshot queued and then the compat copies, and 12 files expected in the test.
- **A25:**
  - `signals.py`: A25's deletion of `clear_elections_json`.
  - `urls.py`: kept A23's `health` route and A25's removal of the map-image views.
  - `stall_lookup`: A25's `IsAuthenticated` plus A9's explicit `PollingPlacesSerializer`.
  - `test_map_images.py`: kept A13's two tests, without `PUBLISH_TO_SINK`.
- **B2 `shared/test-vectors/README.md`:** add/add with A26's copy. The vectors are identical; kept A15's `published/` paragraph.
- **B4 `pollingPlacesInterfaces.ts`:** took B4's trimmed `IPollingPlaceStall` (A9 had only removed `source`).
- **B6 README:** kept both A15's and B6's sections.
- **D5 `infra/README.md` roots table:** kept D8's production row and D5's module and function rows.

## (d) What I fixed, by PR and commit

- **#4670 A4/A5** dd2486c: the tests patch `rq.jobs.task_regenerate_cached_election_data.delay`, not the name on `signals`, which A12 removes. This works before and after A12.
- **#4674 A9:**
  - af36cfe: the same patch fix.
  - d3adb7f: merges A3.
  - 99dc2b4: drops the `X-Forwarded-For` workaround, since A3's helper makes it unnecessary (item 4).
- **#4677 A21:**
  - Merges A4/A5. e38fee4: the fixture test uses A4's `Stalls*SubmissionSerializer` (the old names were removed).
  - 8913491: merges A26. c0e1959: the generator uses A26's `STATE_TIME_ZONES`/`PERTH` instead of its own copy (item 2). The fixtures are unchanged.
- **#4705 A12/A11** 84f92e2 (merges current A21), a9b100b: both fixtures regenerated with A21's latest generator plus the A12 columns (item 3).
  - Small fixture: the text merge already matched the generator.
  - Federal fixture: gains the Election columns; nothing else changed.
  - The queueing test's stall 48 became stall 10.
- **#4710 A14** e60b08e (merge), eeeff06: untracks `django/demsausage.egg-info/` and ignores it with A1's rule (item 8).
- **#4733 D5** 9f49538: untracks the same egg-info it got from merging A14.
- **#4734 A15** d90e55d and **#4739 A16** 705a1aa: golden files regenerated from the new fixture (`UPDATE_PUBLISHED_GOLDEN_FILES=1`).
- **Merges only (the chain update):** #4738 A24 6478f91, #4740 A17 7952914, #4741 A13 7cc626c, #4744 A27 730217b, #4745 A25 870479f. All pass their own fast suites (463–496 passed).
- **#4743 B9** 7c54f68: election 2's site fixtures refreshed from A16's current golden files (item 10). Its `elections.json` entry already matched.
- **#4735 B4** 82c9f1b: the card test finds election 901 by id, because B9 puts election 2 first.
- **#4731 D8** 2e9ab2d (merges D5), dc08417 (item 6):
  - Adds `module "function"` (`env = "production"`, header name and value from the cloudflare remote state) and `function_arn = module.function.arn`.
  - Updates the README.
  - It can't avoid D5, which owns the module, so the PR base was moved to `claude/nsw-d5` and the body says so.
- **#4732 D6** 162baad: the rotation runbook in `infra/cloudflare/README.md` now says to apply the env roots by hand, because CI applies only changed roots; otherwise CloudFront returns 403 (item 7).

**Checked, nothing to change:**
- Item 2: only A3's client-IP helper exists, and `elections.py` has the one open rule.
- Item 10: B6's `nearby.json` still matches Django's `nearby/` on the regenerated fixture (7/7 cases). The site tests pass against A15/A16's golden files.
- Item 11: B1 already proxies `/data` to `http://data_nginx` in `vite.config.ts`.

**Copilot:** one re-review per touched PR (17). Each shows a `review_requested` and a Copilot review after my push. 4 comments, all declined with a reason and resolved:
- #4674 (2) and #4677 (1): the merged-in A3 and A4 code reads as scope creep. It drops out of the diff once A3 and A4 land.
- #4734 (1): the retry after a failed prune is skipped. A16 already fixes this.

## (e) Decisions waiting on the maintainer

1. **A9 vs A25 privacy test.** `test_public_routes_never_include_source` fails after A25: no public route is left (map and export return 404; search, lookups and nearby return 403). Options:
   - (a) drop it in A25, since A15's card test already keeps `source` out of published files;
   - (b) rewrite it as "these routes need a login". A25 has no such test.
2. **C901 (A1's complexity limit)** flags functions from branches not based on A1: `publish_election` (A14/A16/A24, 22), A21's `generate` (17), and A27/A25's `diff_compat_copies` (14) and `_changed_paths` (11). Choose `# noqa: C901` or a refactor.
3. **`is_it_election_day()` (item 5).** It's identical on all 42 branches: `election_day__date=timezone.now()`.
   - With `TIME_ZONE = "Australia/Perth"`, both sides are Perth dates, not UTC. A probe found it true from 16:00Z the day before to 16:00Z on polling day.
   - A26's PR body ("date of the UTC timestamp") is wrong.
   - In practice, run-out and red-cross tip-offs are accepted from 03:00 to 03:00 AEDT for NSW. That covers polling hours, so it's consistent with A26's rule during voting, but it isn't the same rule (local midnight).
   - Also: the synthetic fixture stores `election_day` at 00:00Z rather than the admin's 16:00Z (midnight Perth); the polling date comes out the same.
4. **Doc 19 vs D1/D2 (item 9).** No hard mismatches in names, roles, buckets or variables across D2, D4, D7 and D8. Soft points:
   - D1/D2 tag `env = "shared"`; doc 19:70 says `staging|production`.
   - The CloudTrail bucket has no Object Lock or deny-delete; doc 19:64 says "locked".
   - D1's `plan` role trusts `repo:...:*`, not only PRs.
   - The region lock is D1's IAM policy on the apply roles only.
   - The VM publisher's long-lived key isn't recorded as an exception to doc 19:9.
5. **Leftover `X-Forwarded-For` in tests** of A4/A5, A7/A20 and A23. These are harmless after A3 and could be dropped.
6. **A26's note:** the pending unofficial-stalls list compares the Perth date with the UTC date, so admins may briefly see stalls they can't approve.

## (f) Couldn't do, and why

- No ARCHITECTURE.md or runbook lines written (item 12). The lines PR bodies say are needed:
  - **A18 #4701:** Database row: "TLS is libpq's `sslmode`, set by `DB_SSLMODE` (default `prefer`; see `ENVIRONMENTS.md`)".
  - **A23 #4706:** the `backend.` row in the Hosts table; `backend-host.md` in `docs/runbooks/README.md`'s index.
  - **A14 chain #4710/4734/4738/4739/4741/4744/4745:**
    - `publishing.md` in the runbook index.
    - ARCHITECTURE.md still describes memcached, nginx serving from it and the publish-to-memcached flow (lines 17–20, 42–43). After A25 these should describe the publisher, the S3/local sink and the compat copies.
  - **A6/A10 #4671, A1 #4676:** the setting and the Redis note went into `ENVIRONMENTS.md`; mirror them in ARCHITECTURE.md if wanted.
  - **D4 #4730:** its runbook step lives in `infra/envs/staging/README.md` (no runbook file existed); link it from the runbook index.
  - **Said no change needed:** A3, A4/A5, A26, A9, A7/A20, A22, A12/A11, B11, B13, B10, D7.
- `docs/runbooks/README.md` still says "Index: none yet", but `publishing.md` and `backend-host.md` exist.
- Byte-identical `synthetic_federal.json.gz`: the regenerated federal fixture is gzipped deterministically (`gzip -n -9`), so its bytes differ from A21's even where the JSON is equal.
- #4677's last push (c0e1959) came after its one Copilot round (reviewed at e38fee4), so that commit hasn't had a Copilot review.

## Addendum: checks 13 and 14

**13. Names line up.** No mismatches were found.
- **Published files:**
  - Django's `publish_keys.py` writes `data/elections.json`, `data/upcoming_elections.json`, and `data/{id}/v{n}-{%Y%m%d%H%M%S}/points.json`, `cards/{cf}.json` and `stats.json`.
  - D5's `infra/cloudfront-function/publish_keys.json` is byte-identical to `compat_routes_json()` on the trial.
- **Site:**
  - The site's `PublishedElection` keys match the golden `elections.json` exactly: `polling_day`, `published_version`, `published_at`, `version_folder`, `files.points`/`cards`/`stats` and `map_image_url`, plus the 10 picked Election fields.
  - `PublishedUpcomingElection` (`id`, `name`, `polling_day`, `jurisdiction`) matches the golden upcoming file.
  - The site builds no data paths itself; it reads `files.*` from the manifest.
- **Infrastructure:**
  - Roles: `plan`, `apply-staging`, `apply-production`, `site-deploy-{env}` (D1).
  - Buckets: `demsausage-site-{env}`, `demsausage-data-{env}`, and `demsausage-logs-{cloudfront-{env},cloudtrail-<acct>,logpush-<acct>}`.
  - State keys are each root's path under `infra/`. D4/D5/D8 read `cloudflare/terraform.tfstate`, and every output they read exists (`origin_header_name`, `origin_header_value`, `production_certificate_arn`). `staging_certificate_arn` is unused until D4 PR 2.
  - D7 uses `vars.SITE_BUCKET_{STAGING,PRODUCTION}` and `vars.SITE_DEPLOY_ROLE_ARN_{STAGING,PRODUCTION}`.

**14. Scaffolding to remove before staging.** Listed only; nothing was removed.
- `.claude/overnight/` (BRIEF.md and test-env-setup.sh).
- `claude/nsw-build` in the `push` branches of `.github/workflows/checks.yml` (A1) and `.github/workflows/nginx_check.yml` (A23).
- `test-env-setup.sh` still installs and starts memcached and exports `MEMCACHED_LOCATION`, though A25 removes memcached (moot if the folder goes).
- This report, if it isn't wanted in the repo, and the scratch branch `claude/nsw-trial`.
