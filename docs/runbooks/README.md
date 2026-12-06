# Runbooks

Phone-friendly runbooks for running Democracy Sausage: short numbered steps and copy-paste commands, readable on GitHub mobile (round 120). Operational tasks are non-interactive management commands with a `--json` option, run with `docker exec` on the VM.

Each PR that changes how something is run updates its runbook here, and `ARCHITECTURE.md`, in the same PR (round 119).

## Index

- [Switchover](switchover.md): the January 2027 switchover window, its staging rehearsal and the go/no-go lists (doc 20 D12).
- [Staging refresh](staging-refresh.md): copy production's database to staging, migrate and republish.

Still to come: the election runbook and the one-page polling-day runbook (doc 20 D14).

- [election.md](election.md): running an election, before, on and after polling day (D14).
- [polling-day.md](polling-day.md): one page for polling day: alerts, publish lag, the consoles, Django or the database down (D14).
- [uptime-checks.md](uptime-checks.md): the Cronitor checks and how to set them up (D13).
- [switchover.md](switchover.md): the switchover window (D12).
- [publishing.md](publishing.md): checking and fixing the static publish, republishing and the switchover backfill (A14).
- [backend-host.md](backend-host.md): setting up the `backend.` host for the public site's writes (A23).

## Not yet moved here

These older guides at the repo root still apply until a runbook replaces them:

- [`UNOFFICIAL_STALLS_ADMIN.md`](../../UNOFFICIAL_STALLS_ADMIN.md): triaging stalls before polling places are loaded.
- [`ENVIRONMENTS.md`](../../ENVIRONMENTS.md): the staging server.
