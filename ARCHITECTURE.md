# Architecture

A short summary of how Democracy Sausage runs **today** (December 2026). It describes the current state, not the plan: every PR that changes behaviour updates this file in the same PR (round 119). The plan for NSW 2027 is in [doc 15](docs/modernisation/15-serverless-public-site.md), and diagrams of today and each later stage are in [doc 21](docs/modernisation/21-architecture-diagrams.md).

## What it is

A volunteer-run site that maps sausage sizzles and cake stalls at Australian polling places. The public reports stalls; a few admins check each report before it appears on the map. Traffic is near zero most of the year and spikes hard on polling-day morning. One part-time maintainer runs it.

## What runs where

The public site and its data are static files in S3, served through CloudFront; writes and the admin site go to Django on one DigitalOcean VM. Cloudflare (Free plan) is in front of every request. Design: [doc 15](docs/modernisation/15-serverless-public-site.md).

| Part | What it is | Where |
|---|---|---|
| Public site | `public-redesign/`: React + Vite SPA (map, search, stall forms) | S3 site bucket behind CloudFront, deployed by `.github/workflows/site_deploy.yml` |
| Admin site | `admin-redesign/`: React SPA (elections, stall triage) | Built into the nginx image; served by nginx on the VM |
| nginx | Serves the admin SPA and proxies the API to Django. On the `backend.` hosts it serves only the public write routes, the health check and `polling_places/search/` (`nginx-prod/nginx/backend_server.conf`) | VM, Docker |
| API | `django/`: Django 4.2 on gunicorn. Public API (`/api/0.1`), admin API, Google and Azure AD login | VM, Docker |
| Published data | Versioned JSON files under `data/`, and the map images at their old `/api/0.1` addresses, written by the publish job (`django/demsausage/app/sausage/publishing.py`; [`docs/runbooks/publishing.md`](docs/runbooks/publishing.md)) | S3 data bucket behind CloudFront (`PUBLISH_SINK=s3`); a local folder in dev |
| Jobs | Redis + two RQ workers (`django/demsausage/rq/`): publishing on the `cache_hydration` queue; map screenshots and the polling place loader on the `slow` queue | VM, Docker |
| Database | Postgres with PostGIS. Accepts only allowlisted IPs. TLS is libpq's `sslmode`, set by `DB_SSLMODE` (default `prefer`; see `ENVIRONMENTS.md`) | A separate AWS EC2 instance |

The `admin/`, `public/`, `admin-legacy/` and `public-legacy/` folders are dead frontends; ignore them.

**Outside services:** Mapbox (map tiles and address search), Mailgun (email, with a delivery webhook back to Django), Sentry (errors), Cronitor ("Monibot" uptime checks on `lookup/` and a map image), and Discord (admin pings and alerts, which are also the maintainer's phone push).

## Hosts

| Host | Serves |
|---|---|
| `democracysausage.org` | The public site and its API (`/api/0.1`), through Cloudflare to nginx on the VM |
| `admin.democracysausage.org` | The admin site and admin API, through Cloudflare to the VM |
| `backend.democracysausage.org`, `staging-backend.` | The public site's writes (stall submit and edit) and a health check (`/api/0.1/health/`), through Cloudflare to nginx and Django on the VM (staging: the Pi). CloudFront sends two of the public site's addresses here: the email opt-out links, and `/api/0.1/polling_places/search/` for external API users. Everything else is a 404 ([`docs/runbooks/backend-host.md`](docs/runbooks/backend-host.md)) |
| `staging.`, `staging-admin.` and other `staging-` hosts | Staging: the same Docker stack on a Raspberry Pi with an SSD, reached through Cloudflare Tunnel. Its database is a copy of production's, so it holds real personal data |
| `*.test.democracysausage.org` | Local development (`docker-compose.yml`; see `README.md`) |

## How a stall gets from the form to the map

1. A member of the public fills in the stall form on the public site, which posts to `/api/0.1/stalls/` (`django/demsausage/app/views/stall_views.py`). The stall is saved as **pending**.
2. Django emails the submitter a confirmation with an edit link, and a signal on the stall pings Discord so admins know the queue isn't empty.
3. An admin approves or declines it in the admin site. Approving copies the stall's details onto its polling place. Before the polling places are loaded, a stall with a location is approved as an "unofficial" polling place (`stall_unofficial_views.py`).
4. Signals on the polling place's food details (`PollingPlaceNoms`, in `django/demsausage/app/signals.py`) queue `task_regenerate_cached_election_data` on RQ (`django/demsausage/rq/jobs.py`). The queue's deduplication (`rq/custom_classes.py`) keeps it to one running and one waiting job per election.
5. The job (`publish_election()` in `app/sausage/publishing.py`) writes the election's files to a new version folder in the S3 data bucket, rewrites `data/elections.json` to point at it, and queues a new map screenshot on the `slow` queue.
6. The next time a browser loads the map, it reads `data/elections.json` and the new version's files from S3, through Cloudflare and CloudFront.

The map shows the polling place, not the stall report: if an approved stall is edited through the emailed link, it goes back to pending and the map keeps the approved details until an admin approves the edit.

## Branches and deploys

- `staging` is the working branch: every PR goes there. `main` is dead.
- Merging to `staging` builds and pushes staging's images (`.github/workflows/staging_cicd.yml`); merging to `production` builds and pushes production's (`prod_cicd.yml`). Neither deploys: the new images are pulled and the containers restarted by hand on the server (doc 20 §10, question 6).
- The public site is different: `site_deploy.yml` deploys it when `public-redesign/` changes, straight away on `staging`. On `production` it builds, then waits for the maintainer's approval in GitHub. If the release also changes Django, update Django on the server first, then approve the site.
- Nothing is released from `staging` to `production` before the switchover (30-31 January 2027). Urgent production fixes are cherry-picked onto a branch off `production` ([doc 20](docs/modernisation/20-nsw-implementation-plan.md) §7).
- Dependabot and CodeQL watch `staging` (`.github/dependabot.yml`, `.github/workflows/codeql-analysis.yml`).

## Where the docs are

- `AGENTS.md`: the rules for anyone, human or agent, changing the code.
- `docs/runbooks/`: phone-friendly runbooks; [`docs/runbooks/README.md`](docs/runbooks/README.md) is the index.
- `docs/modernisation/`: the modernisation plan. Doc 15 is the design reference; doc 18 has the part A issues; doc 20 the NSW plan; doc 22 a pack for reviewers new to the project.
- `README.md`: setting up the local dev stack. `ENVIRONMENTS.md`: the staging server.
