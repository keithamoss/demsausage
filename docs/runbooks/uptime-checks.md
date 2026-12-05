# Uptime checks (Cronitor)

The Cronitor checks ("Monibot") are the site's uptime alarms. They alert the current Discord channel, which is also the phone push (doc 15 §8, round 155). There's no other paging channel. Set up after the switchover (D13).

The checks live in the maintainer's Cronitor account and are set up by hand in its dashboard. Nothing in this repo creates or changes them, and no Cronitor key is kept here or in CI.

## The checks for NSW

| Check | URL | Every | Passes when | Why |
|---|---|---|---|---|
| **elections.json** (new) | `https://democracysausage.org/data/elections.json` | 5 min | Status 200, and the body is valid JSON | The site's entry file. If it's missing or broken, the map and election list don't load. Replaces the `lookup/` check |
| **Map image** (keep) | `https://democracysausage.org/api/0.1/current_map_image/` (unchanged) | 5 min | Status 200 | Social previews and embeds. After the switchover, CloudFront serves it from the data bucket |
| **Backend health** (new) | `https://backend.democracysausage.org/api/0.1/health/` | 5 min | Status 200, and the body contains `"ok": true` | The VM and Postgres. The other two are served from S3, so they keep passing when the VM or database is down (round 160). The route runs `SELECT 1`: 200 when the database answers, 503 when it doesn't (A23) |
| ~~Lookup~~ (retire) | `…/api/0.1/polling_places/lookup/?…` | | | Paused in the switchover window (step 10); it now needs a login, and the public route returns 410. Delete it once the new checks have run for a week |

All three alert the same Discord channel the map image check uses today.

## Set up a check

In the Cronitor dashboard, for each new check:

1. **Create monitor → Check** (an HTTP request).
2. **URL:** from the table. Method `GET`. No headers, no body.
3. **Schedule:** every 5 minutes.
4. **Assertions:**
   - all checks: response status code is `200`;
   - `elections.json`: the body is valid JSON. If the assertion list has no "valid JSON" option, use a JSON assertion on the first entry (for example `$[0].id` exists), or the body contains `"id"`;
   - backend health: the body contains `"ok": true`.
5. **Name:** `elections.json`, `backend health`. Use the same names in the Discord alerts so they're recognisable on a lock screen.
6. **Notify:** the existing Discord integration (the one the map image check uses).
7. Save, and confirm the first run passes.

Cronitor may also accept monitors as YAML (its CLI or API). It couldn't be checked while writing this, so it isn't used: the dashboard steps above are the setup.

## Prove each check alerts (D13 acceptance)

1. In each check, use Cronitor's **send a test alert** (or temporarily change the expected status code to `201`) and confirm the message reaches Discord on the phone. Put the assertion back.
2. **The health check on staging:** add a temporary fourth check on `https://staging-backend.democracysausage.org/api/0.1/health/` (no Cloudflare Access on that host), same settings. On the Pi, stop the Django container (`docker compose stop django`, from the stack folder). Within about 5 minutes the check fails and Discord gets the alert. Start it again (`docker compose start django`), see the check recover, then delete the temporary check.

## When a check fires

See [polling-day.md](polling-day.md) for what each alert means and the first steps.
