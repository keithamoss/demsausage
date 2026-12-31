# NSW 2027: merge order

Written 2026-12-31. The order for the 58 open `claude/nsw-*` pull requests, checked by merging them in a scratch copy (results at the end). [Doc 20](20-nsw-implementation-plan.md) has the plan and dates; the [switchover runbook](https://github.com/keithamoss/demsausage/pull/4749) has the rehearsal and window steps.

## How it works

- **Batches 1-5 merge into `claude/nsw-build`,** then go to `staging` as one pull request.
- **Batches 6-9 go to `staging` one batch at a time.** Terraform only shows a plan on a pull request into `staging`, and merging there applies it. Each batch needs the one before it applied.
- **Use "Create a merge commit", never squash or rebase.** The pull requests are stacked, and squashing one breaks those above it.
- **Within a batch, merge in the order listed.** Point each pull request at `claude/nsw-build` before merging it.
- **Bold** means read it closely: logins, personal data, migrations, DNS or cloud permissions. The rest are lower risk.

## Before the rehearsal (45)

| Batch | Pull requests, in order | What it does |
|---|---|---|
| 0 | #4646 (not one of the 58) | The design docs into `staging`. Then make `staging` the default branch |
| 1. Checks and test data | #4673, #4676, #4672, **#4677** | Tests on every pull request, the shared "is the election open" rule, synthetic data. #4677 edits old migrations so a new database can be built |
| 2. Django fixes | #4653, **#4674**, **#4670**, #4671, #4700, **#4675**, #4701, **#4758**, **#4706** | Stall forms, emails, admin login, and the `backend.` address |
| 3. Publishing | **#4705**, **#4710**, #4734, #4738, #4739, #4740, #4744 | Django writes each election's files to storage. #4705 has the only new migration |
| 4. Public site | #4704, #4709, #4711, #4735, #4736, #4737, #4707, #4708, #4742, #4743, #4702, **#4703**, #4726 | The site reads the published files. #4703 is the privacy wording, which needs the maintainer's approval |
| 5. Runbooks | #4746, #4749 | Election, polling day and switchover runbooks |
| **→ `staging`** | One pull request from `claude/nsw-build` | First deploy to the Pi |
| 6. Terraform set-up | **#4727**, **#4728** | CI's access to AWS. The maintainer applies #4727 from their laptop first |
| 7. AWS | #4729, #4730 | Log storage, staging's buckets and CloudFront |
| 8. Cloudflare | **#4732**, #4750, #4753 | Certificates, rules, log delivery; the staging checks and load test scripts |
| 9. Rest of the edge | **#4733**, #4747, #4731, and one new small pull request | The CloudFront Function, staging's certificate, production's plan. The new one adds the four DNS settings lines to `terraform.yml`, so no window merge changes that file |

## At the rehearsal (5)

1. **#4745**: Django stops serving the public reads.
2. #4756: architecture docs. #4795 needs it.
3. #4795: the old search keeps working.
4. #4796: the export endpoint goes.
5. **#4752**: points `staging.` at CloudFront. Last, and timed.

**Don't merge #4795 or #4796 as they stand.** They're built on `claude/nsw-trial`, which also holds the DNS change and work meant for after NSW, so merging either would bring all of it in. Copy only their own commits (`a1e3ea8f`; `75dd6a7a` and `ecdda08c`) onto `claude/nsw-build` once #4756 is in.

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
| #4758 is deployed | The `xms_edov` claim in Azure |
| Batch 6 | The AWS account and state bucket (doc 19 steps 1-5), the four GitHub environments, then #4727 applied from the laptop |
| Batch 8 | The two Cloudflare tokens, the Cloudflare variables, and "Logs Edit" on the token |
| The rehearsal | On the Pi: the storage key and settings, the `staging-backend.` tunnel route, `backend_server.conf` |

## Dates

- **The first five batches need only review.** Batches 6-9 have to go one after another, each applied and checked.
- **The rehearsal in the week of 4 January is unlikely.** Aim for 11-13 January.
- **Suggested switchover: 30-31 January,** the fallback weekend in doc 20. It leaves about a week before submissions open (about 6-13 February). Keep 16-17 January only if the rehearsal is clean by Wednesday 13 January.

## What the trial merge showed

- **Conflicts:** about 15 of the merges up to the rehearsal conflict. All are small: neighbouring lines, doc tables, imports, lockfiles.
- **Two need care:** in `signals.py`, keep both #4701's and #4677's changes to the same function. In `terraform.yml`, keep #4728's line that applies the push's own commit.
- **Carry over one fix that is only on `claude/nsw-trial`:** `82c9f1b8`, for a site test that fails once #4743 is in.
- **`staging` has moved on:** the move there also conflicts in `FEDERAL_ELECTIONS.md`, `STATE_ELECTIONS.md` and `docker-compose.yml`.
- **Django tests pass at both points:** 627 with everything up to batch 9, and 632 with #4745, #4756, #4795 and #4796 added. Lint found only import tidying left by the conflicts.
- **Public site:** type checks pass at both points, and all 163 tests pass once the fix above is in (162 without it).
- **Not run:** any Terraform plan (no credentials here), the slow tests on these combinations, or a real deploy.
