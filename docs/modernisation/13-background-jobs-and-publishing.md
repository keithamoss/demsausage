# 13. Background jobs and publishing (replacing Redis and RQ)

Status: decision and design. Nothing is built. Research was done on 2026-11-29 by reading the code here and the source, docs and issue trackers of each candidate.

> For NSW 2027 the serverless public site design in [15-serverless-public-site.md](15-serverless-public-site.md) changes the sequencing: RQ stays through NSW and calls a new `publish_election()`; afterwards SQS and a one-minute scheduled sweep replace the trigger, so the always-on LISTEN/NOTIFY publisher below isn't built. See its sections 5 and 13, which take precedence.

## 1. Decision
- Replace the general-purpose job queue (Redis, RQ, django-rq, rq-dashboard) with two purpose-built pieces on the existing Postgres:
  1. A **publisher**: a Python process woken by Postgres `LISTEN/NOTIFY` that rebuilds an election's published data whenever its version changes.
  2. An **`Import` model**: the polling place loader becomes a stateful admin feature (upload, process, review, approve, apply), not a job.
- Both run in one long-lived management command under supervisord in the Django container.
- Containers removed: `redis`, `rq_dashboard`, `python_rq_worker`. Possibly `memcached` as well (section 4.4).
- Fallback if this stalls: RQ 3 + django-rq 4 with the official `redis` image (section 3).

## 2. Today
- **Redis 6.2** (`bitnami/redis:6.2-debian-10`, which can no longer be pulled) is used only by RQ. Nothing else uses it: the Django cache is memcached, and there are no Redis sessions, Channels or rate limits.
- **One queue** (`cache_hydration`), **one worker**: `manage.py rqworker --with-scheduler` under supervisord. rq-dashboard 0.8.6 runs in its own container. Dev nginx proxies to it; prod nginx doesn't.
- **Jobs** (`django/demsausage/rq/`):

| Job | Timeout | Triggered by | Notes |
|---|---|---|---|
| `task_regenerate_cached_election_data` | 90s | Signals on `PollingPlaceNoms` and `PollingPlaces` saves, the loader, views | Writes GeoJSON, JSON and the map PNG to memcached. Must coalesce bursts. |
| `task_generate_election_map_screenshot` | 40s | Views | Selenium and Firefox, with a fixed 8s sleep for tiles |
| `task_refresh_polling_place_data` (loader) | 900s, 1 retry | Admin upload | Writes progress stages to `job.meta`. The admin UI polls `Job.fetch(job_id)`. |

- **Custom code on top of RQ**:
  - `CustomQueue` / `CustomWorker` dedup by a custom job name, checked at enqueue and again at perform.
  - Success and failure callbacks write a history row (`models.py`, around line 440).
  - `cancel_jobs()` and `get_started_jobs_by_func_names()` have no callers; delete them.
- **The only killing that matters is RQ's timeout kill.** It stops a hung Selenium or loader run from holding the single worker. No cancel button is needed.
- **Nginx reads memcached directly** (`nginx*/nginx/django_memcached.conf`) for `elections/public`, `map`, `export`, `map_image` and `current_map_image`, and falls back to Django on a 404. Keys use Django's `demsausage:1:` prefix.
- **The map image is the share and embed image.** `og:image` in `public/index.html` and the redesign's `App.tsx` and `map.tsx`, plus the embed builder, all use it. The 1200×630 capture is share-card size.

### 2.1 Defects found while reviewing
1. **Jobs are enqueued before commit.** The signals call `.delay()` inside the save transaction, so the worker can read pre-commit data and cache it. The cache then stays wrong until the next change.
2. **The elections list is deleted, not replaced.** `clear_elections_cache()` deletes the key on every election save, so requests miss until something repopulates it.
3. **Nothing rebuilds after a memcached restart or eviction.** With `TIMEOUT: None`, keys come back only on the next edit, and every request in between falls through to Django.
4. **The test suite needs a live Redis.** Signals enqueue real jobs, and only the loader's call is mocked in `tests/conftest.py`.
5. **The data rebuild waits for Selenium.** The data and the screenshot are in one job, so fresh GeoJSON is delayed by a render that takes about 8–28s: a fixed 8s sleep, then up to 10 × 2s waiting for the loading indicator. During bursts it renders back-to-back.
6. **An image miss serves the wrong picture.** On a memcached miss, `map_image` and `current_map_image` return a fixed 2019 federal election PNG and enqueue a screenshot (`election_views.py`, around lines 216–280). After a memcached restart, share-card crawlers get the 2019 map.

## 3. Options considered

| Option | Queue containers (today 3) | Verdict | Main reasons |
|---|---|---|---|
| **Publisher + `Import` model (chosen)** | 0 | Chosen | Fits the freshness and no-miss requirement and the S3 plan (file 08). Coalescing comes from the design. Hard timeouts via subprocess. About 150 lines of loop and claim code to own. |
| RQ 3 + django-rq 4.x | 2 | Fallback | Mature, and keeps hard timeouts and `job.meta`. django-rq 4 has an admin UI, so rq-dashboard goes. Redis stays. RQ 3 changes worker internals, so delete `CustomWorker` rather than port it. `unique=True` also blocks while a finished job's result is kept, and doesn't do "one queued while one runs". |
| Procrastinate 3.12 | 0–1 | Rejected | Project health: effectively two maintainers, one unable to promise review time. Open stuck-job bugs (#1518, #1633, #1523). Since 3.12, a retry becomes `failed` if a sibling job with the same queueing lock is queued. No timeouts (#1281), results (#370, PR #1502 closed unmerged) or progress, and none on a roadmap. |
| DBOS Transact 3.7 | 0–1 | Rejected | Open-core drift: workflow retention moved behind the paid Conductor in 3.0. Fast churn: breaking 3.0 in Sep 2026, then seven minor releases. Safe recovery only with exactly one executor and a pinned version without Conductor. Thin Django support. 72% of commits from one person. Still needs the same coalescing and subprocess work. |
| Hatchet (hatchet-lite) | 1–2 | Rejected | Best dedup semantics and a bundled UI, but adds a container and its server is pre-1.0. Timeouts are cooperative. Defaults are 60s to run and 5 minutes in the queue; both can be raised per task or workflow. |
| Temporal | 3–4 | Rejected | Server, UI, worker and admin-tools containers, two databases, and deterministic-workflow constraints. No reduction. |
| `django.tasks` (Django 6.x) + django-tasks-db | 0–1 | Not yet | Core ships no production worker. The database backend has no retries, timeouts, uniqueness or progress, and has open worker-robustness bugs. Revisit when it matures. |
| django-q2, Chancy, PgQueuer, Celery, Dramatiq, Huey, arq, Taskiq, SAQ | — | Rejected | No dedup or progress (django-q2), pre-1.0 with a single maintainer (Chancy), no Django integration (PgQueuer, SAQ), or a broker still required (the rest). |

None of the alternatives can hard-kill a hung synchronous task the way RQ's work-horse does. Every option, including the chosen one, needs subprocess-level timeouts for Selenium.

## 4. Design

### 4.1 Requirements
- **Freshness:** an edit reaches the public map and API within a few seconds.
- **No cache misses:** no public request ever misses. The previous version stays served until the new one is fully written.
- **Coalescing:** a burst of saves causes at most one extra rebuild per election.
- **Hard timeouts** on the screenshot and the loader.
- **Fewer containers.** No new infrastructure.

### 4.2 Change signal: a version column plus LISTEN/NOTIFY
- Add `data_version` and `published_version` to `Elections`, plus `published_at` and `last_publish_error`.
- **One trigger for everything (decided).** A helper `mark_election_changed(election_id)` runs inside the caller's transaction. It increments `data_version` and calls `pg_notify('election_changed', '<id>')`. It replaces the `.delay()` calls in the signals, the loader and the views. Stall approvals and any other admin edit that changes public election data call it too (file 09 publishes on approval).
- Postgres semantics this relies on:
  - Notifications are delivered **only on commit**. Rolled-back saves never fire, which fixes defect 1.
  - Identical payloads in one transaction are **merged**, so a load touching thousands of rows sends one message.
  - Notifications are **not durable**. The version columns are the source of truth; NOTIFY is only a wake-up.
  - The listener needs its own long-lived connection, not one through a transaction-mode pooler (none is used today).
  - Payloads are limited to 8KB; only the ID is sent.
- Using a Django helper rather than a database trigger keeps the logic in Python where it's visible and testable.

### 4.3 Publisher loop
```
manage.py publisher   (supervisord program in the django container)
  LISTEN election_changed
  sweep()                                   # on start: catch up after downtime or a cache flush
  loop:
    wait for notifications, timeout 30s     # timeout = safety sweep
    sweep()

sweep():
  for election where data_version > published_version:
    v = data_version (read now)
    build JSON and GeoJSON with the existing serialisers
    write new outputs (overwrite, never delete)
    UPDATE published_version = v   (only raise it, never lower)
    on error: store last_publish_error, retry on next sweep
```
- **Coalescing:** saves during a rebuild raise `data_version` past `v`, so the next sweep rebuilds exactly once more. No dedup code, no race.
- **Single instance:** a Postgres advisory lock at startup makes a second copy exit, so two publishers can never run at once.
- **The elections list** is published the same way (overwritten, not deleted), which fixes defect 2.
- **Status page:** `published_version`, `published_at` and `last_publish_error` per election in Django admin replace rq-dashboard with something domain-specific.
- The serialisers stay in Python. Building the GeoJSON in SQL (`json_agg` / `ST_AsGeoJSON`) is an optional speed-up if timing shows it's needed (section 7).

### 4.4 Where outputs are written
- **First version (decided):** keep the memcached keys so nginx is unchanged. The startup sweep and the 30s sweep repopulate after a memcached restart. A miss window remains until that sweep finishes.
  - To make it detectable, the sweep checks for missing keys, not only changed versions: a `get` per published key per election, which is cheap.
- **Later:** also write files to a shared Docker volume and have nginx serve them with `try_files`, falling back to memcached and then Django during migration. Write to a temp file and `rename()` it into place, so readers never see a partial or missing file. Files survive restarts, which closes defect 3. Memcached could then be removed for these endpoints.
- **With file 08 (S3/CloudFront):** write versioned immutable objects, then flip `manifest.json`. "Within seconds" needs the manifest's TTL cut from the planned 30s to a few seconds, or an invalidation on flip.

### 4.5 Map image (slow path)
- Decouple it from the data rebuild. It can lag by minutes; the data mustn't.
- Track `image_version` separately. Keep today's behaviour (re-render after a change, coalesced), but on its own track, with a minimum gap of about 1 minute per election so bursts don't render back-to-back. The gap is proposed and needs confirming.
- Replace the 2019 fallback (defect 6): on a miss, serve the last rendered image from a durable copy (a file on the volume or in Postgres) instead of the 2019 PNG.
- Run Selenium in a **subprocess with a timeout** (`subprocess.run([... "manage.py", "render_map_image", id], timeout=60)`). That restores RQ's hard kill.
- Replace Selenium with a server-side render: a cached basemap plus Pillow-drawn icons (file 14). Until then, Selenium runs in the subprocess above. File 09 already plans a pre-rendered PNG per election in S3.

### 4.6 `Import` model (polling place loader)
- States: `uploaded → processing → ready_for_review → approved → applying → applied`, plus `failed` and `cancelled`.
- A partial unique constraint allows **one active import per election**, replacing the uniqueness flag.
- **Processing** (parse, geocode, match, dedupe) writes to a staging table. Progress stages are fields on the row, so the admin UI polls the model instead of `job.meta`.
- **Review and approve are in scope for the first version (decided).** After processing, the import stops at `ready_for_review`. An admin sees the diff against current data (added, removed, changed and unmatched booths) and must approve before it is applied. Reconciling individual differences, and letting other admins run imports, come later.
- **Applying** is one transaction ending in `mark_election_changed()`.
- **Runner:** the same process claims `uploaded` rows with `SELECT … FOR UPDATE SKIP LOCKED` and runs each in a subprocess with a timeout.
  - **No automatic retry** (maintainer, 2027-01-02): a person looks at why a load failed before running it again.
- Records who uploaded, who approved and the results. That replaces the RQ success/failure history rows for this job.
- Fits the loader redesign (section 2, phase 2, and `LOADER_REDESIGN_PLAN.md`).

**The first step: a loads table** (maintainer, 2027-01-02; doc 24 JB6). It's the start of this model, without the review and approve steps:
- **One row per load:** the election, who started it, when, the status, each stage and the result. Dry runs count.
- **The row also holds the uploaded file** (maintainer, 2027-01-02, round 175), replacing Redis. Uploading in admin doesn't change. Admin saves the row, then starts the load with only the row's id, because a background Lambda call carries at most 1 MB and the federal 2025 file is about 3 MB. **The file is wiped when the load finishes,** whether it worked or not.
- **Postgres refuses a second running load for the same election,** with a message like "already running, started by Alex at 2:15pm". Different elections can load at once.
- **Every stage shows live in admin, as today** (maintainer, 2027-01-02, round 176). The stages that change booths run in one transaction, which hides anything written in it until it commits. So each progress note is saved in its own transaction, over a second connection called **`load_progress`**: a second entry in `DATABASES` for the same database, and `.using("load_progress")`. **It's only open while a note is being saved:** Django opens it on first use, and the code closes it after each note. Nothing else uses it. Marking the load finished stays in the main transaction, as its last step.
- **The whole load is one transaction, including marking it finished.** Today it's two. So a load that's cut off leaves no half-loaded booths.
- **Three ways a failed load is marked as failed:**
  1. An ordinary error: the loader marks it.
  2. AWS cuts it off: Lambda's "on failure" setting starts the jobs function, which marks it.
  3. Both miss it: a load still "running" after **35 minutes** counts as failed, checked only when someone starts another. Lambda stops everything at 30, so it can't still be going.
- **A staging test** cuts a load off on purpose and checks all of this.
- **`save_logs()` has to change:** it writes a file under `/app/logs/` once the data is saved, which fails on Lambda's read-only disk. The result goes in the row instead.

### 4.7 Process layout
- One management command (`manage.py background`) runs two threads or event-loop tasks: the publisher, and the import runner.
- Each holds its own Postgres connection and calls `close_old_connections()` around units of work.
- Slow or risky work (Selenium, loader processing) runs in subprocesses, so a hang or memory leak is killed and doesn't take the loop down.

## 5. Migration steps
1. Prerequisites shared with other work: Python 3.12, psycopg 3, Django 5.2 LTS. Django 4.2 support ended in April 2026.
2. Add the version columns and `mark_election_changed()`. Add the publisher, writing the same memcached keys. Run it alongside RQ in staging and compare outputs.
3. Switch the signals, loader and views from `.delay()` to `mark_election_changed()`. Remove the regen and screenshot RQ jobs.
4. Move the screenshot into the subprocess slow path.
5. Build the `Import` model and runner. Point the admin loader UI at it. Remove the loader RQ job.
6. Remove Redis, RQ, django-rq, rq-dashboard and their containers, env vars (`RQ_REDIS_URL`, `RQ_DASHBOARD_REDIS_URL`, `redis.env`), CI image builds, the dev nginx proxy, and the entrypoint wait-for-Redis code. Fix the tests so no live broker is needed.
7. Optional: serve published files from a volume (section 4.4), then retire memcached for those endpoints.

## 6. Risks
- **Own code.** The loop, claiming, heartbeats and crash recovery need tests for restart, crash mid-publish, a missed notification and two publishers starting.
- **No general task runner.** Any future one-off background job has to be added to the same process, or a library brought in (section 3).
- **The listener connection drops.** Reconnect with backoff, and rely on the 30s sweep.
- **Rebuild time sets freshness.** The maintainer's estimate is about 6s to build the GeoJSON for a federal election, the largest case; this hasn't been measured.
  - An edit arriving while the publisher is idle is live in about 6s.
  - An edit arriving just after a rebuild started waits for that rebuild, then one more: about 12s worst case.
  - Smaller state elections are proportionally faster.
  - If that's too slow: build the GeoJSON in SQL (`json_agg` / `ST_AsGeoJSON`), or patch only the changed booths into the last published output. File 08's per-booth objects point the same way.
  - Profile the serialisers first for N+1 queries.

## 7. Open questions
- Is about 12s worst case on federal election night acceptable, or should the SQL or incremental path be in the first version?
- Confirm the roughly 1-minute minimum gap between map image renders per election.
- What exactly the import diff shows, and whether an admin can approve a partial import.

## 8. Decisions log
- 2026-11-29: Replace Redis/RQ with the publisher and the `Import` model; RQ 3 is the fallback.
- 2026-11-29: The first version keeps writing to memcached; files and S3 come later.
- 2026-11-29: Import v1 includes review and approval before applying.
- 2026-11-29: The current Python serialisers are kept; federal GeoJSON takes about 6s (maintainer estimate). SQL and incremental builds are optional later optimisations.
- 2026-11-29: All changes to public election data, including stall approvals, go through `mark_election_changed()`.
