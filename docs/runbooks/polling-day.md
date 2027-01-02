# Polling day

One page for polling day (NSW: Saturday 27 March 2027). One person on call: the maintainer (round 109). The full election runbook is [election.md](election.md).

**Commands** run on the production VM, from the stack folder (`cd /apps/digitalocean-stack`). `django` is the Django service in the stack's compose file; use its real name if it differs.

## 1. What alerts, and where

Everything comes to the **Discord channel** (the phone push), except the budget emails.

| Alert | Means | First step |
|---|---|---|
| Cronitor **elections.json** | The site's entry file isn't loading: Cloudflare, CloudFront or S3 | §4, then §5 |
| Cronitor **map image** | The current map image isn't loading | Same as above; if only this fails, see §3 |
| Cronitor **backend health** | Django or Postgres is down | §6 |
| "**The map image for … has failed to render 3 times in a row**" | Screenshots are failing; the site keeps the last good image | §3 |
| AWS **budget** or **cost anomaly** email | Spend is up (US$20 budget) | §5, Billing |

The checks are listed in [uptime-checks.md](uptime-checks.md). Sentry has the errors behind any of these.

## 2. Is the map up to date? (publish lag)

1. ```
   docker compose exec django python manage.py publish_status
   ```
   One line per public election. A `lag …s` means approved changes are waiting to publish; an `error:` is the last publish failure. Normal lag is seconds.
2. A lag that keeps growing: the publish worker is stuck or failing. Check `last_publish_error`, the RQ dashboard and Sentry.
3. **Republish one election:** admin → the election → **Republish**. **Always do this after fixing data with SQL:** Django doesn't see SQL changes, so the site keeps the old details and `publish_status` still says it's up to date.
4. **Republish every election** (current first):
   ```
   docker compose exec django python manage.py republish_all --force
   ```
5. Details: [publishing.md](publishing.md).

## 3. Map images

- A failed render keeps the last good image; nothing is broken for visitors. Retry by republishing the election (§2.3).
- Images not updating while publishes work: open the RQ dashboard's `slow` queue (screenshots and the loader share it).
  - A job is running or waiting (a polling place load, a screenshot backlog): wait for it.
  - Jobs are waiting but no `slow` worker is listed (`demsausage_python_rq_slow`, log `rq_workers_slow.log`): the worker has stopped. The workers run under supervisord in the Django container, so restart it: `docker compose restart django`. Writes and admin blip for a few seconds, and running jobs are cut off.
- Details: [publishing.md](publishing.md#map-images).

## 4. Cloudflare dashboard

- **Analytics & Logs → Traffic:** requests and errors for `democracysausage.org`.
- **Security → Events:** what the **rate-limit rule** blocked. It covers stall submit, edit (`update_and_resubmit`) and opt-out: 5 requests per 10 s per IP, then a 10 s block with a JSON 429.
- **Real submitters blocked** (many 429s from one IP: a carrier, a school wifi): raise the threshold with a one-line PR to the rule in `infra/cloudflare` (D6). It's one rule for both environments.

## 5. AWS console (Sydney, `ap-southeast-2`; CloudFront is global)

- **CloudFront → the production distribution → Monitoring:** requests and the 4xx and 5xx error rates.
- **Every request is a 403:** the secret origin header doesn't match. If it was just rotated, apply `infra/envs/production` (and `staging`) by hand: CI only applies the roots a push changes ([infra/cloudflare README](../../infra/cloudflare/README.md), "rotating the secret origin header").
- **S3 → the data bucket:** `data/elections.json` and `data/{id}/v…/` folders.
- **Billing:** today's spend against the US$20 budget.

## 6. Django or the database is down

**Still works** (everything the public site reads, from S3 through CloudFront and Cloudflare): the map, cards, search, permalinks, stats, embeds and map images, at the last published data.

**Fails:** stall submissions, edits and opt-outs; the polling place search external API users call (`/api/0.1/polling_places/search/`, which Django answers); the admin site (logins, approvals); publishing (the map stops changing); map screenshots.

1. **Tell the admins** (Discord): admin is down, approvals wait, nothing already saved is lost. Submitters see an error and can try again later.
2. **Tell the public on social media only.** No site banner (round 73).
3. Check: `docker compose ps`; `docker compose logs --tail=100 django`; the health route: `curl -s https://backend.democracysausage.org/api/0.1/health/` (`{"ok": false}` is the database). The database is the separate EC2 instance: check it in the AWS console.
4. **When it's back:**
   - the health check is green in Cronitor;
   - `publish_status` (§2): changes approved just before the outage may need **Republish**;
   - the workers are running (the RQ dashboard), and screenshots resume;
   - submit a test stall to an `is_test` election, then delete it;
   - Sentry: anything new since it came back.

## 7. Users report "please reload"

Their tab is more than a day older than the latest data: old version folders are deleted 24 hours after the next one. The card and permalink show a **Reload** button; nearby search shows "hit a snag". Reloading fixes it. Not an outage.

## 8. Change freeze: Sat 20 Mar to Mon 29 Mar

Urgent fixes only, through the normal PR path, fast (rounds 37, 117). No other merges or releases.
