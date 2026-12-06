# NSW overnight build: consistency pass report

Trial branch: `claude/nsw-trial` (scratch, no PR): every open `claude/nsw-*` PR branch (56) merged onto `claude/nsw-build` after the fixes below, except A2 (#4655, Python 3.12, merge after NSW), which is reverted in the trial. Each other PR branch is an ancestor of it. Its last commit is an `ours` merge of the earlier trial, so it pushes without a force-push. No PR branch holds `dump.rdb` or `.terraform/`; the trial ignores both.

## Round 3 (2026-12-06)

**Done, by PR and commit:**
- **E2E 1-7:**
  - A15 #4734 publishes on any change a card or the export reads: ebdb303b, e23719e1, 24d51666, c7c57975 (a stall moved to another election publishes both), f94b6bc2 (`favourited`, `extra_info`).
  - A24 #4738 queues no render with `PUBLISH_TO_SINK` on: acd2ee93.
  - A14 #4710 runbook line for deleted elections: e275a64c, a5f31b89.
  - A25 #4745 body: the dependency and the `_build_stats` note.
  - D1 #4727 body regenerated from the code.
  - D6 #4732 Access group by ID (f1b1955e); custom 429 response dropped, Free plan (842f3026).
  - A17 runbook: backfill a fresh fixture with `--force` (c0d0ad24).
- **stall_views:** a polling place from another election is rejected: A4/A5 #4670 691960d4, with a test.
- **A14 `--force`:** its own job name, so a waiting publish can't absorb it (`task_force_publish_election`), with a queue-level test.
- **D8 #4731:** `PUBLISH_TO_SINK` dropped from the README (01a9162f).
- **Items 6-8:**
  - A15 compresses in a 4-thread pool. Golden files unchanged. Federal: build 6.4 s → 2.6 s; publish 7.8 s → 4.1 s.
  - A21 text ends at a word boundary (9e9319b6); fixtures regenerated and carried up (A12, A15/A16 golden files, B9 5e8322d3).
  - A7/A20 strips NULs from stored Mailgun fields (eb3d1567), with a test.
- **Items 9-14:**
  - D1: environment trust; `production-guard` on `apply-staging`, which may now create or pass only D11's `loadtest-clone` EC2 role (d0021f35).
  - Per the maintainer, the plan role reads every state file (4defba20); D1's body notes this is accepted.
  - D2/D4 SecureTransport denies (7fdef3e4, 595377b8).
  - D6: Access emails out of state.
  - A7: "Use a separator in confirmation link hashes" (444e4da2).
  - The trial ignores `dump.rdb`.
- **`env = "shared"`** on account-wide resources: D1 4defba20, D2 1bb2d05c, D6 335c553b (the Cloudflare root's default; each certificate keeps its own).
- **#4670's two threads:** one fixed (`StallSubmitterType` values), one declined; both resolved.
- **Copilot round fixes:**
  - A16 #4739 looks up an unlisted folder's stats file in the sink (64aeab83).
  - A13 #4741 removes a hidden election's image even when a write fails (03ff324a).
  - #4741's dev-sink race declined.
  - D1 #4727: `apply-staging` can't change the state bucket's settings (5ab63086), or the `plan` and `site-deploy-staging` roles (52811046). #4727 reached the 4-round cap with every thread resolved; the PR has a comment saying 52811046 is unreviewed.
  - D6 #4732: maintainer check in the README on whether the Cloudflare plan token needs Logs Edit to refresh the Logpush job (c81277ab).
  - A16 #4739 and D2 #4729: the last round had no comments.
- **Merged up:** the A chain (A15 → A24 → A16, A17, A13 → A27 → A25), and the D stack (D1 → D3 → D2, D4 → D5 → D8; D6 → D4 PR 2 → D6 PR 2; D6 → PR 3 → PR 4 → PR 5).

**Not done:**
- **Dependabot (maintainer's decision 1):** not pushed. A0 and D3 should carry an identical `.github/dependabot.yml`: A0's file plus one github-actions entry in its format. That way they merge without a conflict. A0's body should also say that D3 supersedes round 152. The trial keeps that combined file. Doc 20 line 289 still says "No Dependabot for Terraform or Actions (round 152)".
- **D9, D10, D11, D12, D13/14, B5, B6, B10, B12:** owned by active sessions; in the trial but not given the D-stack merges.

## Round 2: the maintainer's decisions (by PR and commit)
- **#4672 A26** 0c191cdd (6009d679 removes egg-info I committed by mistake in 0c191cdd):
  - `is_it_election_day(election, state, now)`: polling day is today's date where the booth is (`get_local_date()`, `STATE_TIME_ZONES`). Overseas, unknown or missing states fall back to `TIME_ZONE`. It uses the booth's state, so federal works per booth.
  - The check moves after validation, where the state is known.
  - The pending unofficial-stalls list uses the same rule per stall.
  - Tests in `test_election_day.py`: NSW booth at 00:30 and 23:30 Sydney time, WA booth, federal with NSW and WA booths, unknown states, and the pending list.
  - PR description updated (Copilot).
- **#4677 A21:** merges A26.
  - 3dba9df2: the fixture test uses the new signature with each booth's state. The fixture times are fine under the new rule (small and federal fixture tests pass).
  - A4's `live_election` now uses today's Sydney date; otherwise it would fail daily between Sydney and Perth midnight.
  - `generate()` gets `# noqa: C901`.
- **#4710 A14** 5be9964f: `publish_election` gets `# noqa: C901` with a one-line reason.
- **A-chain merges:** #4705, #4734, #4738, #4739, #4740, #4741. Each passes its own suite and ruff.
- **#4744 A27** 2338acc9: `diff_compat_copies` is now three generators feeding `_difference()`, and `_changed_paths` has dict, list and child helpers. Same comparisons in the same order; `test_backfill.py` passes; no C901.
- **#4745 A25:**
  - Merges A27; the refactor is reapplied with A25's rebuilt-view calls.
  - Merges A9 (merge order: A9 before A25).
  - c6e04870 deletes `test_public_routes_never_include_source` and its unused `_keys` helper.
- **#4727 D1:**
  - 596c119d: plan trusts only `pull_request` plus the staging and production refs. The region-lock deny now also covers plan and both site-deploy roles; D1 is cleaner because the roles are defined there. Default `env` tag is `production`. README records the VM publisher key exception.
  - 5062ddf8 (Copilot): apply and site-deploy roles now trust only their GitHub environments (`terraform-staging`/`-production`, `site-staging`/`-production`). Another session's new D3 (defb5665) and D7 (291bb39d) commits run those jobs under these environments, so the old branch and `cloudflare-apply` subjects would have failed. README lists the four environments to create first.
- **#4729 D2** 7fdef3e4: the CloudTrail bucket policy denies everyone `s3:DeleteObject*` and `s3:DeleteBucket`. Versioning was already on; Object Lock is left out, since it needs a new bucket (noted in the README). `env = production`.
- **#4732 D6** 5a861f80: the same `env` fix on the Cloudflare root's AWS providers (each certificate tags its own env).
- **B13 #4703:** no change, as decided.
- **`env` value:** doc 19 allows only `staging` or `production`, and I chose `production` for the account-wide resources. Flip it if you prefer `staging`.
- **Copilot:** one round per touched PR (14).
  - Handled: #4672 (description updated), #4727 (fixed in 5062ddf8), #4729 (declined: the region-lock change is in D1).
  - #4738: a security finding on another session's A24 commit 9a43d0e7. That session fixed it in 52ba511e; my reply leaves the thread open for you.
  - #4745: two scope comments, declined with the merge order.
  - The other 10 had no comments.

## (a) Recommended merge order

Before merging a stacked PR, retarget it to `claude/nsw-build` once its parent has landed.

1. **Independent A fixes:** #4673 A0, #4653 A3, #4672 A26, #4670 A4/A5, #4671 A6/A10, #4674 A9, #4675 A7/A20, #4676 A1, #4701 A18, #4706 A23, #4700 A22.
   - New dependencies from tonight: A3 before A9; A26 and A4/A5 before A21. Each later PR now has the earlier branch merged in.
2. **The A chain:** #4677 A21, #4705 A12/A11, #4710 A14, #4734 A15, #4738 A24, #4739 A16, #4740 A17, #4741 A13, #4744 A27, #4745 A25.
3. **B:** #4702 B11, #4703 B13, #4704 B1, #4707 B7, #4708 B8, #4709 B2, #4726 D7, #4711 B3, #4743 B9, #4735 B4, #4736 B6, #4737 B5, #4742 B10.
4. **D:** #4727 D1, #4728 D3, #4729 D2, #4730 D4, #4733 D5 (after A14, which it merges), #4731 D8 (after D5; its base is now `claude/nsw-d5`), #4732 D6 (merges D2).
- New in round 2: A9 before A25 (A25 merges A9). D1's environment trust goes with D3 and D7's environment changes.

## (b) Trial-merge results (final, round 3)
| Check | Result |
|---|---|
| `makemigrations --check --dry-run` | No changes |
| Django fast | **658 passed**, 1 failed, 2 xfailed. The failure is `test_small_fixture_matches_the_generator`: A8 adds a stall `ulid`, so the fixtures need regenerating once A8 lands |
| Django slow | 7 passed |
| `ruff check` | Clean |
| Site: install, biome (141 files), tsc, build | All pass |
| Site: `pnpm test` | **163/163** |
| CloudFront Function `node --test` | 76/76 |
| Terraform 1.17.3: fmt, then init/validate | Pass; 6/6 roots (with `loadtest-clone`) |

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
- Round 2 adds:
  - `docker-compose.yml`: A1 (new d470842e) mounts `./shared/` read-write, A26 read-only, and A14 adds `./infra/` and `./publish/`. The trial keeps A1's mount plus A14's.
  - A25 `apps.py`: A23's new CORS hook kept; A25's cache-rehydration removal kept.
  - `infra/README.md` tables: merged row by row (D3's environments, D4/D5/D8 rows).
  - `.github/dependabot.yml`: see (e) 1.

## (d) Round 1 fixes, by PR and commit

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

## (e) Still open for the maintainer
1. **Dependabot:** see Round 3, "Not done".
2. **Cross-PR fixes the trial carries:**
   - A8 with A12: a merge migration (0065).
   - A8 with A6/A10: the `test_mailgun` stub ulid and snapshot.
   - A8 with B8: tests use ULID strings.
   - A8 with the A21 chain: the fixtures need regenerating.
   - Whoever merges second makes these fixes.
3. **D6 PR 2 and PR 3 are siblings:** merge PR 2 first; PR 3 then needs the combined `infra/cloudflare/main.tf` the trial uses.
4. **B5 with B10:** `map.tsx` and `navigationHelpersMap` were combined by hand in the trial.
5. **Open Copilot threads left to their owners:**
   - #4728 ×3 (D3's design);
   - #4748 and #4754 (D6 PR 3/4);
   - #4742, #4751, #4753, #4755 (B10, B12, D10, D11).
6. **Leftover XFF in tests (A4/A5, A7/A20, A23):** harmless after A3.
7. **Doc 19 and doc 20 differ from the code:** environment trust, the plan role's refs, `env = shared`. The docs session is updating doc 19.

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
- Round 2 Copilot reviews: all 14 arrived. #4734, #4739, #4740, #4741 and #4744 had no comments. #4745's two comments (the merged-in A3/A9 code reads as scope creep) were declined with the merge order and resolved. D1's second commit (5062ddf8) came after its one review round.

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
