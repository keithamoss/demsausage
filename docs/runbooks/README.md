# Runbooks

Phone-friendly runbooks for running Democracy Sausage: short numbered steps and copy-paste commands, readable on GitHub mobile (round 120). Operational tasks are non-interactive management commands with a `--json` option, run with `docker exec` on the VM.

Each PR that changes how something is run updates its runbook here, and `ARCHITECTURE.md`, in the same PR (round 119).

## Index

- [Switchover](switchover.md): the January 2027 switchover window, its staging rehearsal and the go/no-go lists (doc 20 D12).
- [Staging refresh](staging-refresh.md): copy production's database to staging, migrate and republish.

Still to come: the election runbook and the one-page polling-day runbook (doc 20 D14).

## Not yet moved here

These older guides at the repo root still apply until a runbook replaces them:

- [`FEDERAL_ELECTIONS.md`](../../FEDERAL_ELECTIONS.md) and [`STATE_ELECTIONS.md`](../../STATE_ELECTIONS.md): setting up and running an election. They fold into the one election runbook (D14).
- [`UNOFFICIAL_STALLS_ADMIN.md`](../../UNOFFICIAL_STALLS_ADMIN.md): triaging stalls before polling places are loaded.
- [`ENVIRONMENTS.md`](../../ENVIRONMENTS.md): the staging server.
