# Load tests (D10, D11)

Locust scripts that check the switchover stack and the write path hold a burst (doc 20 D10, doc 15 §8a). Synthetic data only. Run them once, on the flipped staging, in the week of 4 January. Only `sizing.py` (D11) runs in CI, from the Load test clone workflow.

| Script | What it does | Through |
|---|---|---|
| `reads.py` | A burst of site visits: `/`, `/data/elections.json`, and each election's points and card files | `staging.`, Cloudflare and Access (service token) |
| `writes.py` | About 200 stall submissions a minute to an `is_test` election | The Pi's nginx directly, not Cloudflare |
| `ratelimit.py` | A small burst over the rate-limit rule's threshold (5 per 10 seconds) | `staging-backend.`, Cloudflare |
| `sizing.py` | D11's sizing test: `writes.py`'s submissions against the load test clone's synthetic federal election | The **Load test clone** workflow ([`infra/loadtest-clone`](../loadtest-clone/README.md)), not by hand |

The write payloads are the public forms' (owner stalls and tip-offs, three to one), with the fields A4's allow-lists accept. Every stall's email is `loadtest-<random>@example.com`, which is how the clean-up finds them.

Locust has its own pinned requirements, so it's not a Django or site dependency.

## Before you start

- **Ready when:** D6 PR 2 applied (the `staging.` flip); A21's fixture loaded into an `is_test` election on staging; A4 (#4670), A10 (#4671) and A23 (#4706) deployed to staging.
- **Email:** each submission sends the "stall received" email. On staging, A10 skips every address not in `EMAIL_ALLOWLIST`, so nothing is sent to `example.com`. Don't run the write scenarios against an environment without A10.
- **Discord:** each submission also posts to the pending-stalls channel. For the run, remove `DISCORD_WEBHOOK_URL_PENDING_STALLS_BOT` from staging's `secrets/sausage-web.env` and `docker compose up -d django`; put it back afterwards.
- **The election:** it must be open (not hidden, polling day not past). Note its id. If it has polling places loaded, list some active ones for the payloads (from `/apps/digitalocean-stack` on the Pi):

  ```
  docker compose exec django python manage.py shell -c "from demsausage.app.models import PollingPlaces; print(','.join(str(i) for i in PollingPlaces.objects.filter(election_id=ELECTION_ID, status='Active').values_list('id', flat=True)[:500]))"
  ```

Install Locust on the machine you run from (a laptop on the Pi's network, or the Pi):

```
python3 -m venv .venv && .venv/bin/pip install -r infra/loadtest/requirements.txt
source .venv/bin/activate
cd infra/loadtest
```

## Environment variables

| Variable | Used by | Value |
|---|---|---|
| `CF_ACCESS_CLIENT_ID`, `CF_ACCESS_CLIENT_SECRET` | `reads.py` | The Access service token (doc 19 §9). Export them in the shell; never write them to a file in the repo. |
| `LOADTEST_ELECTION_ID` | `writes.py`, `ratelimit.py` | The `is_test` election's id |
| `LOADTEST_POLLING_PLACE_IDS` | `writes.py`, `ratelimit.py` | The comma-separated ids from above. Leave unset for an election without polling places loaded; the stalls then carry a made-up location in Sydney. |

Add `--csv results/<name>` or `--html results/<name>.html` to any run to keep the numbers. Don't commit them.

## 1. Reads

```
locust -f reads.py --headless -u 200 -r 20 -t 5m --host https://staging.democracysausage.org
```

Test elections are never published (doc 15 §4.1), so this reads the non-test elections staging has published (A16's backfill). If `elections.json` lists no elections, every user stops with an error; publish an election first.

Pass: no 5xx in the failures table. Note the error rate and the 50th, 95th and 99th percentile times per path.

## 2. Writes

The rate-limit rule counts by IP, so send the writes straight to the Pi's nginx.

First check how nginx serves the `staging-backend.` block on the Pi: its `listen` port and `ssl_certificate` in the installed `backend_server.conf` (A23 ships it as `listen 443 ssl` with the `*.democracysausage.org` Cloudflare origin certificate), and that the port is published by the compose file (`docker compose port nginx 443`). If it is different, adjust the steps below to match.

Point `staging-backend.democracysausage.org` at the Pi's LAN address in `/etc/hosts` (or at `127.0.0.1` if you run on the Pi; if the port isn't reachable on the LAN, run on the Pi). A Cloudflare origin certificate isn't publicly trusted: download Cloudflare's Origin CA root certificate (RSA) from Cloudflare's Origin CA documentation and point `REQUESTS_CA_BUNDLE` at it.

```
export REQUESTS_CA_BUNDLE=/path/to/origin_ca_rsa_root.pem
locust -f writes.py --headless -u 10 -r 2 -t 10m --host https://staging-backend.democracysausage.org
```

Each user submits one stall every 3 seconds: `-u 10` is 200 a minute. Pass: no failures (every submission a 201). Note the error rate and the times.

If the Pi's nginx can't be reached directly, the fallback is a short-lived PR that turns the rule off for the test and another that turns it back on, within an hour, since the rule covers production's paths too (doc 20 D10).

## 3. The rate-limit rule blocks

Remove the `/etc/hosts` entry and unset `REQUESTS_CA_BUNDLE`, so this goes through Cloudflare.

```
locust -f ratelimit.py --headless -u 1 -r 1 -t 30s --host https://staging-backend.democracysausage.org
```

It sends 2 submissions a second and prints the outcome, for example `Rate-limit check: {'allowed (201)': 15, 'blocked (429)': 45}`. Pass: some 429s with the rule's JSON body. If there are none, check the rule in the Cloudflare dashboard.

## 4. Clean up

Delete the test stalls (and their history rows, which hold the load machine's IP) from the Pi:

```
docker compose exec django python manage.py delete_loadtest_stalls --election-id ELECTION_ID --json
```

It prints `{"election_id": ..., "stalls": ..., "history_rows": ...}`. It deletes only stalls whose email starts with `loadtest-`, and refuses an election that isn't `is_test`. Then put the Discord webhook back (above).

## 5. Report

In the D10 issue: the error rate and latency for reads and writes, the number of 5xx on the read path (should be 0), and the rate-limit outcome line.
