# Architecture

A short summary of how Democracy Sausage runs **today** (December 2026). It describes the current state, not the plan: every PR that changes behaviour updates this file in the same PR (round 119). The plan for NSW 2027 is in [doc 15](docs/modernisation/15-serverless-public-site.md), and diagrams of today and each later stage are in [doc 21](docs/modernisation/21-architecture-diagrams.md).

## What it is

A volunteer-run site that maps sausage sizzles and cake stalls at Australian polling places. The public reports stalls; a few admins check each report before it appears on the map. Traffic is near zero most of the year and spikes hard on polling-day morning. One part-time maintainer runs it.

## What runs where

Everything public goes through Django on one DigitalOcean VM. Cloudflare (Free plan) is in front of every request but caches almost nothing, because it doesn't cache JSON or HTML by default; nginx and memcached absorb the load.

| Part | What it is | Where |
|---|---|---|
| Public site | `public-redesign/`: React + Vite SPA (map, search, stall forms) | Built into the nginx image; served by nginx on the VM |
| Admin site | `admin-redesign/`: React SPA (elections, stall triage) | Built into the nginx image; served by nginx on the VM |
| nginx | Serves both SPAs, answers some public API reads straight from memcached (`nginx-prod/nginx/django_memcached.conf`), proxies the rest to Django | VM, Docker |
| API | `django/`: Django 4.2 on gunicorn. Public API (`/api/0.1`), admin API, Google and Azure AD login | VM, Docker |
| Cache | memcached: the published map GeoJSON, flat JSON, the elections list and map images | VM, Docker |
| Jobs | Redis + an RQ worker (`django/demsausage/rq/`): publishing to memcached, Selenium map screenshots, the polling place loader | VM, Docker |
| Database | Postgres with PostGIS. Accepts only allowlisted IPs | A separate AWS EC2 instance |

The `admin/`, `public/`, `admin-legacy/` and `public-legacy/` folders are dead frontends; ignore them.

**Outside services:** Mapbox (map tiles and address search), Mailgun (email, with a delivery webhook back to Django), Sentry (errors), Cronitor ("Monibot" uptime checks on `lookup/` and a map image), and Discord (admin pings and alerts, which are also the maintainer's phone push).

## Hosts

| Host | Serves |
|---|---|
| `democracysausage.org` | The public site and its API (`/api/0.1`), through Cloudflare to nginx on the VM |
| `admin.democracysausage.org` | The admin site and admin API, through Cloudflare to the VM |
| `staging.`, `staging-admin.` and other `staging-` hosts | Staging: the same Docker stack on a Raspberry Pi with an SSD, reached through Cloudflare Tunnel. Its database is a copy of production's, so it holds real personal data |
| `*.test.democracysausage.org` | Local development (`docker-compose.yml`; see `README.md`) |

## How a stall gets from the form to the map

1. A member of the public fills in the stall form on the public site, which posts to `/api/0.1/stalls/` (`django/demsausage/app/views/stall_views.py`). The stall is saved as **pending**.
2. Django emails the submitter a confirmation with an edit link, and a signal on the stall pings Discord so admins know the queue isn't empty.
3. An admin approves or declines it in the admin site. Approving copies the stall's details onto its polling place. Before the polling places are loaded, a stall with a location is approved as an "unofficial" polling place (`stall_unofficial_views.py`).
4. Signals on the polling place's food details (`PollingPlaceNoms`, in `django/demsausage/app/signals.py`) queue `task_regenerate_cached_election_data` on RQ (`django/demsausage/rq/jobs.py`). The queue's deduplication (`rq/custom_classes.py`) keeps it to one running and one waiting job per election.
5. The job rebuilds the election's GeoJSON and flat JSON, writes them to memcached, and takes a new map screenshot.
6. The next time a browser loads the map, nginx serves the new GeoJSON from memcached.

The map shows the polling place, not the stall report: if an approved stall is edited through the emailed link, it goes back to pending and the map keeps the approved details until an admin approves the edit.

## Branches and deploys

- `staging` is the working branch: every PR goes there. `main` is dead.
- Merging to `staging` builds and pushes staging's images (`.github/workflows/staging_cicd.yml`); merging to `production` builds and pushes production's (`prod_cicd.yml`). Neither deploys: the new images are pulled and the containers restarted by hand on the server (doc 20 §10, question 6).
- Nothing is released from `staging` to `production` before the switchover (16-17 January 2027). Urgent production fixes are cherry-picked onto a branch off `production` ([doc 20](docs/modernisation/20-nsw-implementation-plan.md) §7).
- Dependabot and CodeQL watch `staging` (`.github/dependabot.yml`, `.github/workflows/codeql-analysis.yml`).

## Where the docs are

- `AGENTS.md`: the rules for anyone, human or agent, changing the code.
- `docs/runbooks/`: phone-friendly runbooks; [`docs/runbooks/README.md`](docs/runbooks/README.md) is the index.
- `docs/modernisation/`: the modernisation plan. Doc 15 is the design reference; doc 18 has the part A issues; doc 20 the NSW plan; doc 22 a pack for reviewers new to the project.
- `README.md`: setting up the local dev stack. `ENVIRONMENTS.md`: the staging server.
