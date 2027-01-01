# Publishing runbook

How to check and fix the static publish (doc 15 §5.2, §8). Run the commands inside the Django container, for example `docker exec -it <django container> python manage.py publish_status`.

## Is the site's data up to date?

1. Check every public election:
   ```
   python manage.py publish_status
   ```
   One line per non-hidden election: data and published versions, when it last published, when its data last changed, the lag if it has unpublished changes, and the last error.
2. For scripts or the dashboard, add `--json`.
3. A lag that keeps growing means the worker is stuck or failing. Check `last_publish_error`, the RQ dashboard and Sentry. The lag is how long the oldest unpublished change has waited.
4. After a Redis outage, run `python manage.py republish_all`: changes saved while it was down weren't queued, and this publishes the elections that are behind.

## What a publish writes

Each publish of a public election writes a new version folder, `data/{id}/v{n}-{yyyymmddHHMMSS}/`, holding `points.json`, `cards/{cf}.json` (about 100 booths per card file) and `stats.json` (Sausagelytics; none for elections 1 and 29, which the stats view refuses). They're stored brotli-only (`Content-Encoding: br`) and cached for a year, so they never change once written. Then `elections.json` is rewritten to point at the new folder.

After that flip, the job writes the `/api/0.1` compatibility copies, uncompressed with the short cache: `api/0.1/map/{id}.json`, `api/0.1/elections/{id}/stats.json`, `api/0.1/elections/public.json` and `api/0.1/elections/upcoming.json`. They match today's API responses except: booths in id order, no test elections in `public`, and `upcoming` lists every future hidden election (no 12-week limit). If writing them (or pruning) fails, the error is recorded and the job's retry publishes again, even though the version is already listed.

A folder is deleted once the folder after it is more than 24 hours old, so open tabs keep their card files for a day. To roll back, republish: there are no old versions to switch to.

A federal-size publish takes about 7 s to the `elections.json` flip on a 4-core machine, most of it brotli compression, then about 3 s more for the compat copies. The `timings` in each publish's log line show where the time goes.

## Map images

Each public election's map image is at `api/0.1/map_image/{id}.png`, and the primary election's is copied to `api/0.1/current_map_image.png` (doc 15 §4.5).

- Until its first successful render, an election's image is a **branded fallback card** (the logo and the election name), written by its first public publish.
- After every public publish, the publisher queues `task_generate_election_map_screenshot`, which renders the map in Firefox and writes it through the sink. Each publish of the primary election also rewrites the current copy, so it follows a change of primary even if the render fails.
- **Screenshots and the loader run on the `slow` RQ queue**, with their own worker (`demsausage_python_rq_slow` in supervisord, logging to `rq_workers_slow.log`), so a publish on `cache_hydration` never waits behind them (A13). There's no throttling: each election has at most one screenshot running and one waiting, and extra requests are dropped. If images stop updating while publishes still work, check that worker is running.
- **A failed render keeps the last good image.** Each failure goes to Sentry and adds one to the election's `map_image_failures`; the third in a row posts one Discord message. A success resets the count. To retry, republish the election.
- **Staging's site is behind Cloudflare Access.** The screenshot job gets through with the Access service token in `CF_ACCESS_CLIENT_ID` and `CF_ACCESS_CLIENT_SECRET` (staging only; never log the secret). If renders fail there with "Cloudflare Access set no CF_Authorization cookie (HTTP 302 ...)", Access didn't accept the token and redirected to its login page; check the token in the Access app (D6). The job never follows that redirect, so the token headers only go to the site.

## Republish

- **One election:** the **Republish** button in admin (Election Controls), or wait: every change queues a publish.
- **Every election** (after a staging refresh, or in an emergency), current elections first:
  ```
  python manage.py republish_all --force
  ```
  Without `--force`, elections that are already up to date are skipped.
- **After deleting an election:** run `python manage.py republish_all --force`. A delete queues no publish, so the election stays in `elections.json` until another election publishes; without `--force`, up-to-date elections are skipped and `elections.json` isn't rewritten.

## Backfill (the switchover)

Publish every public (non-hidden, non-test) election once, synchronously, current elections first:
```
python manage.py backfill --sink s3 --force --json
```
- **Stop the publish worker first** (the RQ worker that runs publish jobs) and start it again afterwards. The backfill publishes in its own process, and two publishers at once can delete each other's unlisted version folders or roll back each other's `elections.json` entries. Publishes queued meanwhile wait and run when the worker restarts.
- `--sink` (`local` or `s3`) is required and must match `PUBLISH_SINK`, so the target is stated, not assumed. Publish state (`published_version`, `published_at`) is shared, so a backfill to any other sink is refused. The bucket or folder comes from settings.
- **Use `--force` for a new or emptied bucket** (the switchover, after a staging refresh). Without it, elections the database already records as published are skipped, and only their map images are written.
- **Also after loading a synthetic fixture** (`loaddata synthetic_small`, for local dev or tests): its elections have `data_version` and `published_version` both 0, so they count as up to date and `backfill --sink local` without `--force` publishes nothing.
- One JSON line per election (its publish log line, or `publish_skipped` / `publish_failed`), then a `backfill` summary with each election's time and the total.
- Every public election ends with an image at `api/0.1/map_image/{id}.png` (the fallback card if it has none) and the primary's copy at `api/0.1/current_map_image.png`, even when its publish was skipped. Each publish also queues the usual screenshot job, which writes through the worker's own `PUBLISH_SINK`: expect a long render queue after a full backfill, and possibly `map_image_failures` alarms.
- A failed election doesn't stop the rest; failures are listed at the end and the command exits non-zero. Re-running is safe: without `--force`, up-to-date elections are skipped.
- Unlike `republish_all`, which queues jobs for the worker (and includes hidden elections, to delete their files), the backfill publishes in this process and reports as it goes.

### Checking the compat copies (`--diff`)

Before the switchover (it's on the go/no-go list), check the `/api/0.1` copies against what Django's old public views return. A25 removed those views and their routes; `--diff` rebuilds their responses from the same queries and serializers, and the stats with the stats view's own code:
```
python manage.py backfill --sink s3 --diff
```
- Publishes nothing, so the worker can keep running; run it after the backfill, with no publishes pending, or a newer change shows up as a difference. `--sink` must still match `PUBLISH_SINK`.
- For each public election it reads `map/{id}.json` and `elections/{id}/stats.json` from the sink and compares each, byte for byte, with the old view's response; then `elections/public.json` and `elections/upcoming.json`. A hidden, test or deleted election's map or stats copy is reported as `unexpected` (deleting an election leaves its copies in the bucket). Map images aren't compared.
- The documented differences are ignored: booths in id order, no test elections in `public`, and `upcoming` is compared only on hidden elections from today (Perth) to 12 weeks out (the view has no lower bound, the copy no upper one).
- Prints a JSON report (indented; one line with `--json`): `files_compared` and `differences`, each with the `key` and `missing`, `unexpected` or `changed`. A changed file lists up to 20 changed paths (such as `features[id=12].properties.stall`) and the full count; it never prints values. A changed file with no paths has the same JSON rendered differently. The command exits non-zero if anything differs; explain each difference in the rehearsal notes.

## Settings

- The publisher is always on (A25 removed the `PUBLISH_TO_SINK` switch and memcached). Every publish job and map screenshot writes through the sink below. In dev, the public site needs part B's `/data/` reads: the old `map/`, `export/` and election list routes are gone.
- `PUBLISH_SINK` is `local` (a folder, `PUBLISH_LOCAL_FOLDER`, served by the dev `data_nginx` service at `/data/`) or `s3` (`PUBLISH_S3_BUCKET`, `PUBLISH_S3_PREFIX`; credentials from boto3's default chain).

## The switchover clean-up (A25)

A25 removes memcached, the public-only read routes (`map/`, `export/`, `elections/public/`, `elections/upcoming/`, `map_image/`, `current_map_image/`) and the public-redesign build from the nginx image. `polling_places/search/` stays public, for external API users. The other lookups admin uses (`polling_places/lookup/`, `stall_lookup/`, `nearby/`, `nearby_bbox/` and `elections/{id}/stats/`) now need a login. It merges into `staging` at the D12 rehearsal and reaches production in the switchover release (doc 20 §5).

**Three steps of the window change** (doc 20 §5.2; the runbook is D12's `docs/runbooks/switchover.md`):

- **Step 6, the restart** of the Django, worker and cron containers on the new images: there's no `PUBLISH_TO_SINK` to set any more, because the new image always publishes. So don't restart them before the backfill (step 4) is done. From then on the old site's lookups need a login (it finds booths by id, and only `polling_places/search/` by name stays open), and its map is empty for any election that isn't still in memcached.
- **After step 9, the DNS flip: run `republish_all --force` again.** Map images are screenshots of the public site, so any drawn between steps 6 and 9 come from the old one and can be empty maps, with no error shown. This redraws them all from the new site.
- **Step 10, the VM clean-up, in this order.** The hand-maintained public server blocks `include /etc/nginx/django_memcached.conf`, which the new nginx image no longer has, so nginx won't start until they're gone:
  1. Remove the public server blocks (the ones with that `include`) from the VM's nginx config. Keep the admin and `backend.` blocks (`backend_server.conf`, A23).
  2. Pull and start the new nginx image, then check it: `docker exec <nginx container> nginx -t`.
  3. Stop and remove the `memcached` container and its service in `keithamoss/digitalocean-stack`, and drop `MEMCACHED_LOCATION` and `PUBLISH_TO_SINK` from the secrets env file.
  4. Pause the Cronitor `lookup/` check: the lookup now needs a login.

**At the rehearsal, the same on the Pi** (D12 step 3): once A25 merges into `staging`, remove the Pi's public server blocks before the new nginx image starts, then stop memcached there.

The election stats cache stays, on Django's local-memory cache: each process keeps its own copy for an hour, and a restart clears it.
