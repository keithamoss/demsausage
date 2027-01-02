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

Each publish of a public election writes a new version folder, `data/{id}/v{n}-{yyyymmddHHMMSS}/`, holding `points.json`, `cards/{cf}.json` (about 100 booths per card file) and `stalls.json` (the booth of each stall that was ever approved, so stall links in emails work). They're stored brotli-only (`Content-Encoding: br`) and cached for a year, so they never change once written. Then `elections.json` is rewritten to point at the new folder.

A folder is deleted once the folder after it is more than 24 hours old, so open tabs keep their card files for a day. To roll back, republish: there are no old versions to switch to.

A federal-size publish takes about 7 s on a 4-core machine, most of it brotli compression. The `timings` in each publish's log line show where the time goes.

## Map images

Each public election's map image is at `api/0.1/map_image/{id}.png`, and the primary election's is copied to `api/0.1/current_map_image.png` (doc 15 §4.5).

- **A new election has no image until its first screenshot succeeds**, usually shortly after its first public publish. Until then its address is a 404. If it still has none after the retries, republish the election.
- After every public publish, the publisher queues `task_generate_election_map_screenshot`, which renders the map in Firefox and writes it through the sink. Each publish of the primary election also rewrites the current copy, so it follows a change of primary even if the render fails.
- **Screenshots and the loader run on the `slow` RQ queue**, with their own worker (`demsausage_python_rq_slow` in supervisord, logging to `rq_workers_slow.log`), so a publish on `cache_hydration` never waits behind them (A13). There's no throttling: each election has at most one screenshot running and one waiting, and extra requests are dropped. If images stop updating while publishes still work, check that worker is running.
- **A failed render keeps the last good image**, including when the page opens but its map doesn't load (the job waits for the site's `map-loaded` mark), and is retried up to three times, after 10, 30 and 60 seconds. Each failure goes to Sentry and adds one to the election's `map_image_failures`; the third in a row posts one Discord message. A success resets the count. To retry, republish the election.
- **Staging's site is behind Cloudflare Access.** The screenshot job gets through with the Access service token in `CF_ACCESS_CLIENT_ID` and `CF_ACCESS_CLIENT_SECRET` (staging only; never log the secret). If renders fail there with "Cloudflare Access set no CF_Authorization cookie (HTTP 302 ...)", Access didn't accept the token and redirected to its login page; check the token in the Access app (D6). The job never follows that redirect, so the token headers only go to the site.

## Republish

- **One election:** the **Republish** button in admin (Election Controls), or wait: every change queues a publish.
- **Every election** (after a staging refresh, or in an emergency), current elections first:
  ```
  python manage.py republish_all --force
  ```
  Without `--force`, elections that are already up to date are skipped.
- **After deleting an election:** run `python manage.py republish_all --force`. A delete queues no publish, so the election stays in `elections.json` until another election publishes; without `--force`, up-to-date elections are skipped and `elections.json` isn't rewritten.

## Settings

- `PUBLISH_TO_SINK=true` turns the publisher on (default off). Off, the job writes memcached as before; production stays off until the switchover. In dev, add it to `secrets/dev/sausage-web.dev.env` once the public site reads `/data/` (part B); before that, the current site still needs memcached.
- `PUBLISH_SINK` is `local` (a folder, `PUBLISH_LOCAL_FOLDER`, served by the dev `data_nginx` service at `/data/`) or `s3` (`PUBLISH_S3_BUCKET`, `PUBLISH_S3_PREFIX`; credentials from boto3's default chain).
