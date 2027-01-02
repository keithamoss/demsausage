# NSW 2027: merge order

Written 2026-12-31. Updated 2027-01-01, when the export removal (#4798) was folded into the pull requests that added it, #4799 was added, and the review findings on the publishing pull requests were fixed. Updated 2027-01-02 after round 163: #4744 closed, #4808 added. #4809 added (round 170) and #4810 added (round 171). The order for the 58 open `claude/nsw-*` pull requests, checked by merging them in a scratch copy (results at the end). [Doc 20](20-nsw-implementation-plan.md) has the plan and dates; the [switchover runbook](https://github.com/keithamoss/demsausage/pull/4749) has the rehearsal and window steps.

## How it works

Every pull request is already merged, in this order and with its conflicts resolved, on two branches:

- **`claude/nsw-merged-3`** has batches 1-9, #4745 and #4756. #4797 is based on it. #4727's latest commit is on top, so batch 6 needs it merged in as well. The same goes for #4733 (no longer keeps a list of the site's pages) in batch 9, #4672 (new tests) in batch 1, and #4653, #4674, #4671, #4675, #4706 and #4799 (new tests) and #4758 (now removes Microsoft login) in batch 2; #4705, #4710, #4734, #4738, #4739 and #4740 in batch 3; #4746 (republish after SQL fixes) and #4749 (switchover runbook) in batch 5; and #4709, #4735, #4743 and #4742 (new tests) #4736 and #4708 (so Knip passes) and #4808 in batch 4.
- **`claude/nsw-batch-3`** is batch 3 on its own, with its latest commits and without #4744. The later batches merge onto it cleanly.
- **`claude/nsw-merged-later-3`** adds #4797, #4808, #4809, #4810, #4800, #4801, #4802, #4752, the two switchover pull requests and the four after it. It includes the DNS changes, so never merge it whole.

They replace `claude/nsw-merged`, `claude/nsw-merged-2` and their `later` versions, which are out of date: don't use those.

**For each batch:**
1. The maintainer reviews its pull requests and approves the batch in chat.
2. Claude points them at `claude/nsw-build` and moves that branch forward to the batch's commit below. GitHub then marks them as merged.
3. Any review fixes go on top, then into both merged branches.
4. The maintainer merges `claude/nsw-build` into `staging`: once after batch 5, then once per batch. Use "Create a merge commit", never squash or rebase.

**Terraform** only shows a plan on a pull request into `staging`, and merging there applies it. So each of batches 6-9 needs the one before it applied.

**Undo:** `staging-snapshot-2026-12-31-before-nsw` is `staging` as it was before any of this (`08a7e729`).

**Bold** means read it closely: logins, personal data, migrations, DNS or cloud permissions.

| Batch | Commit on `claude/nsw-merged-3` |
|---|---|
| 1 | `ea4372f8` |
| 2 | `2b427a5d` |
| 3 | `01ae7323`, on `claude/nsw-batch-3` |
| 4 | `aeb52b74` |
| 5 | `6ab4e9ee` |
| 6 | `05079552` |
| 7 | `ffc0948a` |
| 8 | `02b6f17e` |
| 9 | `61230139` |

## Before the rehearsal (46)

| Batch | Pull requests, in order | What it does |
|---|---|---|
| 0 | #4646 (not one of the 58) | The design docs into `staging`. Then make `staging` the default branch |
| 1. Checks and test data | #4673, #4676, #4672, **#4677** | Tests on every pull request, the shared "is the election open" rule, synthetic data. #4677 edits old migrations so a new database can be built |
| 2. Django fixes | #4653, **#4674**, **#4670**, #4671, **#4675**, #4701, **#4758**, **#4706**, **#4799** | Stall forms, emails, admin login, the `backend.` address, and the polling place search |
| 3. Publishing | **#4705**, **#4710**, #4734, #4738, #4739, #4740 | Django writes each election's files to storage. #4705 has the only new migration |
| 4. Public site | #4704, #4709, #4711, #4735, #4736, #4737, #4707, #4708, #4742, #4743, #4702, **#4703**, #4726, #4808, #4809, #4810 | The site reads the published files. #4809 and #4810 are Django only: saving a stall before emailing, and removing the unused load undo. #4703 is the privacy wording and #4808 the "couldn't send your stall" message; the maintainer approves the wording of both |
| 5. Runbooks | #4746, #4749 | Election, polling day and switchover runbooks |
| **→ `staging`** | One pull request from `claude/nsw-build` | First deploy to the Pi |
| 6. Terraform set-up | **#4727**, **#4728** | CI's access to AWS. The maintainer applies #4727 from their laptop first |
| 7. AWS | #4729, #4730 | Log storage, staging's buckets and CloudFront |
| 8. Cloudflare | **#4732**, #4750, #4753 | Certificates, rules, log delivery; the staging checks and load test scripts |
| 9. Rest of the edge | **#4733**, #4747, #4731, and one new small pull request | The CloudFront Function, staging's certificate, production's plan. The new one adds the four DNS settings lines to `terraform.yml`, so no window merge changes that file |

## At the rehearsal (4)

1. **#4745** (its latest commit conflicts with #4706 in `apps.py`; `claude/nsw-merged-3` has it resolved, keeping both): Django stops serving the public reads, and the export endpoint goes. It also closes the old polling place search until #4797, so merge these three together. On its own, five search tests fail.
2. #4756: architecture docs. #4797 needs it.
3. **#4797**: the old search keeps working for external API users, by name only, and so do the opt-out links in emails.
4. **#4752**: points `staging.` at CloudFront. Last, and timed.

#4797 replaces #4795, whose branch also held the DNS change and after-NSW work. #4798 (and #4796 before it) removed the export file that earlier pull requests added; those no longer add it, so it was closed.

## Later (8)

| When | Pull requests |
|---|---|
| In the switchover window | #4748 (step 3), **#4754** (step 9, the DNS change) |
| After the switchover, before the February dress rehearsal | #4757, #4751, #4741, #4755 |
| After NSW | #4760, #4759 (renumber its migrations first) |

## Needed from the maintainer

| Before | What |
|---|---|
| Batch 1 reaches `staging` | `staging` as the default branch |
| #4758 merges (Claude does this once batch 1 is in) | Add to #4758: drop the two `AZUREAD` lines from `.github/ci-test.env` (#4676) and "and Azure AD" from `ARCHITECTURE.md` (#4673) |
| Batch 6 | The AWS account and state bucket (doc 19 steps 1-5), the four GitHub environments, then #4727 applied from the laptop |
| Batch 8 | The two Cloudflare tokens, the Cloudflare variables, and "Logs Edit" on the token |
| After the switchover (tidy-up) | Delete the `SOCIAL_AUTH_AZUREAD_*` lines from the servers' env files, and the Azure app registration |
| The rehearsal | On the Pi: the storage key and settings, the `staging-backend.` tunnel route, `backend_server.conf` |

## Dates

Agreed with the maintainer, 2026-12-31:

- **Switchover: 30-31 January,** the fallback weekend in doc 20. Keep 16-17 January only if the rehearsal is clean by Wednesday 13 January.
- **Rehearsal: aim for 11-13 January.** None of the AWS or Cloudflare setup was done on 31 December, and batches 6-9 go one after another.
- Submissions open about 6-13 February, a week after the switchover.

## Checks

- **Django:** 626 passed at batch 3 (rebuilt 2027-01-02); batches 4 and 5 don't change Django, so that covers the first staging deploy. 646 passed with everything up to the rehearsal except #4752, which is Terraform only. The 7 slow tests pass on the second, and lint is clean at both.
- **Public site:** 174 tests, type checks and lint pass on both merged branches.
- **Terraform:** every root validates up to the rehearsal, and the CloudFront Function's 77 tests pass.
- **`claude/nsw-merged-later-3`:** 665 Django tests passed (2027-01-02); the 7 slow ones passed before the latest changes, and its Terraform validates.
- **`staging` as of 31 December is already merged in,** so moving there won't conflict. Its recent `log_analysis` note is carried into the election runbook.
- **Not run:** any Terraform plan (no credentials here) or a real deploy.

## To discuss next

Logged by the maintainer, 2026-12-31. Status below.

1. ✅ **Go through what was pushed to `staging` on 31 December** (2027-01-01). Nothing in it breaks the build. Two small pull requests came out of it, both approved by the maintainer and safe to merge any time after batch 1, as they only touch local tools: **#4800** (the log dashboard reads Cloudflare's logs) and **#4801** (the ops dashboard shows publishing). Scanners: no code; Cloudflare's free managed rules, with a paid plan around elections after NSW (doc 24 §10). Map traffic tracking and email reputation wait until after NSW.
2. ✅ **Factor in the maintainer's comments from reviewing the diagrams** (doc 21; 2027-01-02). Decisions are in round 163.
3. ✅ **Check that every open pull request has tests for the code it adds or changes** (2027-01-01). Most do; the map screens (#4711) are the main gap, checked by hand for NSW. Decided: browser tests stay after NSW as planned (SM15), the slow Django tests stay manual, and the approach is written up in **#4802** (documents only; merge it any time after batch 1).

## Code review rounds (agreed 2027-01-02)

Claude reviews all 58 pull requests with code in them, in merge order, one round at a time. In each round: a short intro; the review, with every finding checked against the code; clear mistakes as one list; real choices one at a time; then fix, test, push, and ask the maintainer to approve the group. The next round starts when the last is finished.

| Round | Pull requests | Status |
|---|---|---|
| 1. Checks, test data and the "is this election open" rule | #4673, #4676, #4672, #4677 | Under review |
| 2. Django: stall forms, emails, admin login, old search | #4653, #4674, #4670, #4671, #4675, #4701, #4758, #4706, #4799 | |
| 3. Publishing | #4705, #4710, #4734, #4738, #4739, #4740 | |
| 4. Public site: map, search and booth pages | #4704, #4709, #4711, #4735, #4736, #4737, #4707, #4742, #4743 | |
| 5. Public site: sending stalls, wording, deploys; load undo removed | #4708, #4702, #4703, #4726, #4808, #4809, #4810 | |
| 6. AWS and Cloudflare | #4727, #4728, #4729, #4730, #4732, #4750, #4753, #4733, #4747, #4731 | |
| 7. The switchover and after, and the local dashboards | #4745, #4797, #4752, #4748, #4754, #4757, #4751, #4741, #4755, #4760, #4759, #4800, #4801 | |

#4710, #4734, #4739, #4797 and #4799 were reviewed on 1 January, so only what's changed since is checked.
