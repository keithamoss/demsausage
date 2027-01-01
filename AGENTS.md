# AGENTS.md

Rules for AI agents (Claude Code, GitHub Copilot) working in this repository. Humans are welcome too.

## The project

Democracy Sausage maps sausage sizzles and cake stalls at Australian polling places. Live code: `django/` (Django 4.2 API, admin API, RQ jobs), `public-redesign/` (public site, React + Vite) and `admin-redesign/` (admin site). The design reference is `docs/modernisation/15-serverless-public-site.md`; issue drafts are in `docs/modernisation/18-part-a-issues-draft.md` and `20-nsw-implementation-plan.md`.

## Working rules

- One PR per issue, small and reviewable. Branch from the base branch you're given (normally `staging`; `main` is dead).
- Nothing is released to `production` before the January 2027 switchover; urgent fixes are cherry-picked (doc 20 §7).
- Django stays on 4.2 and Python 3.10 syntax. Add no dependencies unless the issue says so.
- Never commit or log personal data (emails, IPs, `stall.source` values), production data or secrets. Use synthetic data only. Agents never hold staging or production credentials.
- Where behaviour changes, update `ARCHITECTURE.md` and the runbook in the same PR.
- Operational tasks are non-interactive management commands with a `--json` option; admin buttons call the same code.

## Commands

Django (from `django/`, with the dev stack running, see `.github/instructions/testing.instructions.md`):
- tests: `python -m pytest tests/ --tb=short -q` (add `-m slow` for the slow loader tests)
- lint and format: `ruff check .` and `ruff format --check .`
- migrations: `python manage.py makemigrations --check --dry-run`
- synthetic data (A21; never real data): on a freshly migrated database, `python manage.py loaddata synthetic_small` (3 elections, 440 booths: tests, golden files, agents) or `synthetic_federal` (one federal-size election, about 7,000 booths: dev and load tests; takes a minute). Both are committed in `demsausage/app/fixtures/`.
- regenerating them, only when the schema or the generator changes: on an empty migrated database, `python manage.py generate_synthetic_data --small` (or `--positions <map file or AEC CSV>` for the federal size), then `python manage.py dumpdata app auth.user --indent 1 -o demsausage/app/fixtures/synthetic_small.json` (or `-o demsausage/app/fixtures/synthetic_federal.json.gz`, without `--indent`). `--seed` changes the data; the same seed gives the same data.

Public site (from `public-redesign/`): `pnpm install`, `pnpm biome check`, `pnpm tsc --noEmit`, `pnpm build`.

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

**Keep it lean.**
- Write only what the issue asks for: no options, settings, abstractions or fallbacks "for later".
- Don't refactor code the issue doesn't touch. If something nearby is wrong, say so in the PR.
- Delete what your change makes unused (code, imports, settings, tests). Don't comment it out.

**Docstrings and comments.** Docstrings on new and changed functions, in plain language: what it does, its parameters and return value, and an example where it helps. Scale it to the function: a short helper may need one line; a public helper, a rule or anything with edge cases gets the full version. Comments explain *why*, citing the decision round or issue where useful (`# Round 129: open until the end of polling day in the state's time zone.`). In longer functions, separate the steps with blank lines.

**Errors.** Catch only what you can handle; let the rest reach Sentry. Chain with `raise ... from err`. Type hints on new Python; no `any` in TypeScript.

**Tests.** Before writing or changing a test, read `docs/testing.md` (what to test, and which kind of test) and `docs/writing-good-tests.md` (how to write a good one). Don't assert that something removed is absent unless it's a lasting security, privacy or accessibility rule. Always:
1. Work out the right answer from the requirement, not the code. If the requirement isn't clear, ask.
2. Never weaken, skip or delete a test to make it pass. Every PR lists the existing tests it changed or removed, and why, or says "none".
3. For important rules, really break the code and check that the test fails. Say in the PR what you broke and which test caught it.

**Before you open the PR:** re-read the diff as the reviewer and remove anything the issue didn't ask for. Fill in the PR template, including the commands you ran and their output.

## Code review

Review a pull request you didn't write, against the issue it closes. Report only:
- anything the issue asks for that isn't done, or doesn't have the tests it lists;
- correctness and security problems;
- new code that duplicates an existing helper (name the helper);
- anything added that the issue didn't ask for: options, abstractions, refactors, files.
Skip style and naming; the linters handle style. Don't suggest new abstractions or extra tests for cases that can't happen. A short list, or none, is a good review.

**For authors:** request GitHub Copilot's review on every PR. Fix each comment or decline it with a one-line reason, and resolve the thread. If you changed code, request Copilot's review again, until a review has nothing new to act on (at most 4 rounds). Only then mark the PR ready.
