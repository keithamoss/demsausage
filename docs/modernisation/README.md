# Democracy Sausage: modernisation plan

Status: analysis and planning. The only code-adjacent change so far is the set of read-only security agents in `.github/agents/`. Stale docs (`FOO.md`, `LOADER_REDESIGN_PLAN.md`, `MPP_SUBTASK_REDESIGN_SPEC.md`) are intentionally left in place.

The plan was split from one document, so section numbers (1 to 15) are kept and cross-references like "section 13" still apply across files.

| File | Sections | Contents |
|---|---|---|
| [01-context-and-roadmap.md](01-context-and-roadmap.md) | 1-2 | Context, constraints, four-phase roadmap |
| [02-data-model-and-matcher.md](02-data-model-and-matcher.md) | 3-7 | Target Django data model, matcher decision, evidence, caveats, next steps |
| [03-known-bugs-and-config-audit.md](03-known-bugs-and-config-audit.md) | 8-9 | Known bugs, audit of the 262 `fix_data_issues` entries |
| [04-scrape-time-validation.md](04-scrape-time-validation.md) | 10-11 | Scrape-time validation design, backtests on historical data |
| [05-frontend-api-delivery.md](05-frontend-api-delivery.md) | 12 | Frontend, API and delivery analysis |
| [06-security-review.md](06-security-review.md) | 13 | Security review of Django and the redesigned apps, with verification |
| [07-security-agents.md](07-security-agents.md) | 14-14.5 | Security-agent research, trials, results, recall ideas, business-logic invariants |
| [08-static-public-site.md](08-static-public-site.md) | 15 | Static S3/CDN public site design, local Compose stack, loaded data, benchmarks |
| [09-serverless-public-write-path.md](09-serverless-public-write-path.md) | n/a | Serverless replacement for stall submission, token reads, notifications and og:image |
| [10-dev-environment-and-synthetic-data.md](10-dev-environment-and-synthetic-data.md) | n/a | Plan for a one-command agent-friendly dev stack with deterministic synthetic data |
| [11-electoral-boundaries-pipeline.md](11-electoral-boundaries-pipeline.md) | n/a | Flagged need: a source and pipeline for current boundaries across all jurisdictions (for point-in-polygon checks and the loader) |
| [12-mui-upgrade.md](12-mui-upgrade.md) | n/a | Stub: investigate upgrading Material UI and the admin drawer backdrop fix |
| [13-background-jobs-and-publishing.md](13-background-jobs-and-publishing.md) | n/a | Decision to replace Redis/RQ with a Postgres LISTEN/NOTIFY publisher and an `Import` model; options compared (RQ 3, Procrastinate, DBOS, Hatchet, Temporal, django.tasks) |
| [14-map-image-rendering.md](14-map-image-rendering.md) | n/a | Replace the Selenium map screenshot with a cached Mapbox basemap plus Pillow-drawn booth icons; projection maths, icons, zoomed-in views |
| [15-serverless-public-site.md](15-serverless-public-site.md) | n/a | Current architecture and implementation plan for the serverless public site and NSW 2027 (scope, architecture, read and write paths, publishing, platform, infrastructure and CI, operations, delivery plan, open items). Supersedes overlapping parts of 08, 09, 13 and 14 |
| [15-decision-log.md](15-decision-log.md) | n/a | The rounds of questions and answers behind doc 15, with every reversal. History only; doc 15 wins where they differ |
| [15-inputs-to-collect.md](15-inputs-to-collect.md) | n/a | Checklist of the inputs doc 15 is waiting on (booth stats, `source` check, Cloudflare figures, log report, Privacy Act check), with commands and what to send back |
| [16-retiring-the-vm-sketch.md](16-retiring-the-vm-sketch.md) | n/a | Advisory sketch of retiring the Django VM after NSW 2027: what to change now, moving parts, IPv6 egress, phase order |
| [17-openfreemap-fallback-basemap.md](17-openfreemap-fallback-basemap.md) | n/a | Post-NSW: OpenFreeMap as a fallback base map alongside Mapbox, and whether to build in a toggle |
| [18-part-a-issues-draft.md](18-part-a-issues-draft.md) | n/a | Draft part A GitHub issues (Django prep for NSW 2027), self-contained, for review before creation |
| [19-aws-account-setup.md](19-aws-account-setup.md) | n/a | Maintainer checklist for creating and locking down the new AWS account (root MFA, budget, state bucket, OIDC bootstrap) |
| [20-nsw-implementation-plan.md](20-nsw-implementation-plan.md) | n/a | NSW 2027 implementation plan: milestones and gates, critical path, week-by-week plan, and the part B and part D issue drafts |
| [21-architecture-diagrams.md](21-architecture-diagrams.md) | n/a | Architecture diagrams in the C4 style (Mermaid) for three states: now, midterm (NSW) and final (VM retired). Each has an outside view (who calls us, what we rely on), an inside view and what changes between them, plus step-by-step flows, supporting services and email |
| [22-reviewer-pack.md](22-reviewer-pack.md) | n/a | Architecture pack for reviewers new to the project: start-here summary with constraints and decisions, stall and election lifecycles, security and trust boundaries, personal data map, map freshness, and how changes ship |
| [23-part-c-issues-draft.md](23-part-c-issues-draft.md) | n/a | Draft part C GitHub issues: one public function (Django in Lambda) for new stalls, edits, opt-outs and the old booth search, required before the federal election. What's decided, diagrams, order and estimates |
| [24-post-nsw-hosting-plan.md](24-post-nsw-hosting-plan.md) | n/a | Post-NSW plan to the federal election and beyond: the four Lambda functions, then the order of work: small items, the public site without the VM (part C), database hosting (managed in elections, the Pi between), retiring the VM, then load speed; issue-sized items, drills and the maintainer's answers |
| [25-nsw-merge-order.md](25-nsw-merge-order.md) | n/a | The order to merge the open NSW pull requests, in batches, with what each needs first and the dates |
| [experiments/](experiments/) | n/a | Throwaway scripts behind the matcher and detector evidence |

## Notes
- Findings come from reading code. Unless a section says a reproduction was run, nothing was exploited against a live system.
- The `experiments/` scripts are exploratory. They assume a scratch directory at `/tmp` and downloaded data that is not in the repo, so they are evidence of method, not runnable tools.
- If reproducing the historical-data experiments, copy the current experiment scripts together into `/tmp`; `historical.py` is imported without running its main routine.
- Draft invariants in section 14.5 are inferred from code and need maintainer confirmation.
