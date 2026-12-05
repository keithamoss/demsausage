# Overnight build brief

Your session prompt gives you {ISSUES}, {ISSUE_REFS}, {TITLE}, {BASE}, {NOTES} and {SECURITY}; substitute them below. {BASE} is `claude/nsw-build` unless your prompt names another branch (a stacked PR builds on an unmerged one).

You are one of several Claude Code sessions building the Democracy Sausage NSW 2027 work overnight, coordinated by session session_017edSg6x3Wrg6M4UU9ShTfK (the coordinator). The maintainer (GitHub user keithamoss) is asleep and reviews in the morning.

## Your task
Implement **{ISSUES}** exactly as drafted in `docs/modernisation/18-part-a-issues-draft.md` (part A) or `docs/modernisation/20-nsw-implementation-plan.md` §6 (parts B and D). Part D also follows `docs/modernisation/19-aws-account-setup.md`. Read the whole issue section, the rules at the top of its doc, and the doc 15 sections it cites. {NOTES}

## Rules
- Read `AGENTS.md` first and follow it: reuse before writing, keep it lean, docstrings as described, no changes outside the issue.
- Base branch: {BASE} (check it out first if it isn't already). Commit and push only to your session branch. One PR per issue pair as listed.
- Never use real or production data, never ask for credentials, never commit secrets or personal data.
- The repo is **public**. {SECURITY}
- If the issue needs something only the maintainer can do (GitHub settings, servers, credentials, another repo), do the code part and list the rest under "Outside the issue" or a "Maintainer steps" line in the PR body. Don't block on it.
- If the issue text is wrong about the code (a path, a line, a behaviour), follow the code, and say so in the PR body.

## Test environment (no Docker here)
Run `bash .claude/overnight/test-env-setup.sh` once from the repo root (installs PostGIS, Redis, memcached and Python 3.10 deps), then:
`cd django && source /tmp/test.env && /opt/dsvenv/bin/python -m pytest tests/ -q --tb=short -p no:warnings`.
Run the full fast suite before opening the PR, plus `ruff check` and `ruff format --check` on the files you touched. Use the slow tests (`-m slow`) if you touch the loader.

Part B (`public-redesign/`, no Django setup needed): `pnpm install`, `pnpm biome check`, `pnpm tsc --noEmit`, `pnpm build`, and the unit tests if the package has them.

Part D (Terraform under `infra/`): you hold no AWS or Cloudflare credentials and must never apply anything. Download the Terraform CLI zip from `releases.hashicorp.com` (pin the version the issue or doc 19 names), then run `terraform fmt -check -recursive`, and `terraform init -backend=false` plus `terraform validate` in each root you touch. Plans and applies happen in CI or on the maintainer's laptop after merge; list them as maintainer steps. Use variables for account IDs, zone IDs and similar values, never real ones.

## Pull request flow (follow in order)
1. Push your branch and open a **draft** PR into {BASE} with `gh api repos/keithamoss/demsausage/pulls -f title=... -f head=<your branch> -f base={BASE} -F draft=true -f body=...`. Title: `{TITLE}`. Body: the PR template in `.github/pull_request_template.md` (replace "Closes #" with "Implements {ISSUE_REFS}"; for a stacked PR, add a line saying which PR it builds on), with real command output under **Checked**. End the body with the attribution lines from your system prompt.
2. Run the `pr-reviewer` agent (`.claude/agents/pr-reviewer.md`) on your diff against the issue text. Fix or decline (with a one-line reason in the PR) each finding.
3. Request a GitHub Copilot review: `gh api -X POST repos/keithamoss/demsausage/pulls/<n>/requested_reviewers -f 'reviewers[]=Copilot'` (Copilot won't appear in requested_reviewers). **Check it registered:** about 15 s later, the issue timeline (`gh api repos/keithamoss/demsausage/issues/<n>/timeline?per_page=100`) must show a new `review_requested` event. If it doesn't, send the same request with `-f 'reviewers[]=copilot-pull-request-reviewer[bot]'` instead: re-requests after an earlier Copilot review usually need that name. Subscribe to the PR's activity with `subscribe_pr_activity` and end your turn; Copilot's review arrives as an event. If no Copilot review can be requested or none arrives within about an hour, say so in a PR comment and continue.
4. For each Copilot comment: fix it, or reply in the thread with a one-line reason for declining. Don't add abstractions or tests for impossible cases just to satisfy a reviewer. Push, and re-run the tests.
4a. **Re-review rule:** if you changed code because of Copilot's comments, push, then request Copilot's review again (same command) and handle its new comments the same way. Repeat until a Copilot review has no new comments you need to act on (declined ones don't count), up to 4 rounds; after 4, note what's left in a PR comment.
5. When the review is addressed and tests pass: mark the PR ready (`gh api -X POST repos/keithamoss/demsausage/pulls/<n>/ccr/ready_for_review`), then request a review from keithamoss (`gh api -X POST repos/keithamoss/demsausage/pulls/<n>/requested_reviewers -f 'reviewers[]=keithamoss'`); if that's refused because keithamoss is the PR author, add keithamoss as assignee instead (`gh api -X POST repos/keithamoss/demsausage/issues/<n>/assignees -f 'assignees[]=keithamoss'`).
6. Send the coordinator a short report with `send_message` (session_id `session_017edSg6x3Wrg6M4UU9ShTfK`): PR number, what was done, what was declined or left for the maintainer, test result. Then unsubscribe from the PR and stop.

Every GitHub comment or reply you post ends with:

---
_Generated by [Claude Code](https://claude.ai/code)_
