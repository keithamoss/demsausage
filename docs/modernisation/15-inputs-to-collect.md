# Inputs to collect for doc 15

The serverless public site design ([doc 15](15-serverless-public-site.md)) is waiting on five things from the maintainer. This file is the checklist: what each one is, how to get it, and what to send back. Paste the results into the Claude Code session (or commit them where noted) and they'll be folded into doc 15.

**For Claude Code on the desktop picking this up:** check out branch `claude/magical-johnson-9w2hp8`. Doc 15 is the source of truth; its section 15 is the decision log (rounds 1-53 so far) and section 10 lists the open items these inputs unblock. Don't paste the output of item 2 anywhere except the maintainer's own screen.

| # | Input | Unblocks | Effort |
|---|---|---|---|
| 1 | Booth and stall distribution stats | The file-layout measurement (doc 15 §4.4), the first build piece | Two psql commands |
| 2 | Whether `stall.source` is safe to publish | Whether the published files keep the `source` field (section 10) | One psql command, read it yourself |
| 3 | Cloudflare traffic figures | The platform decision (§7.1) and the budget check | Dashboard |
| 4 | nginx log analysis report, and log retention | Which external `/api/0.1` routes need keeping (§4.3, section 10) and who to notify | One script on the VM |
| 5 | Privacy Act small-business exemption | Privacy wording and log/IP retention (§8, section 13) | A short self-check |

---

## 1. Booth and stall distribution stats

Gives counts, text-length percentiles and categories for Federal 2025, so the measurement can use synthetic stalls that look like real ones. **No free text, emails or IPs are output, so the result is safe to paste back.**

From the repo root, with `DATABASE_URL` pointing at production:

```sh
# Find the Federal 2025 election id
psql "$DATABASE_URL" -c "select id, name, election_day::date from demsausage.app_elections where name ilike '%federal%2025%'"

# Run the stats (replace NN with that id)
psql "$DATABASE_URL" -v election_id=NN -f docs/modernisation/experiments/booth_stats.sql > booth_stats.txt
```

**Send back:** the contents of `booth_stats.txt` (or commit it as `docs/modernisation/experiments/booth_stats_federal_2025.txt`).

## 2. Is `stall.source` safe to publish?

`source` is published in today's public API and would be written into files kept forever. This lists every distinct value. **It may contain personal names: read it yourself and don't paste or commit the output.**

```sh
psql "$DATABASE_URL" -f docs/modernisation/experiments/source_check.sql
```

**Send back:** just "safe" or "not safe", and if not safe, roughly what kinds of values appear (e.g. "some admins' first names").

## 3. Cloudflare traffic figures

From the Cloudflare dashboard for the democracysausage.org zone (Analytics & Logs, Traffic). For each of three months:

- a **federal election month** (e.g. May 2025),
- a **state election month** (e.g. the most recent state election),
- a **quiet month** with no election.

Collect:

| Figure | Federal month | State month | Quiet month |
|---|---|---|---|
| Unique visitors | | | |
| Total requests | | | |
| Cached requests (or % cached) | | | |
| Bandwidth served | | | |
| Peak day: date, requests and unique visitors | | | |

If the dashboard doesn't go back far enough for a month, note the range it does show and use the closest month available (and say which). Screenshots are fine too.

**Send back:** the filled-in table.

## 4. nginx log analysis report, and log retention

The script is standard-library Python and prints a Markdown report with **no IP addresses or full URLs** (only counts, domains and truncated user agents), so the report is safe to paste back. It splits traffic by election period and "between elections".

On the production VM (the logs are under `/apps/digitalocean-stack/logs/` per the README; if not, inside the nginx container at `/var/log/nginx/`):

```sh
# Elections list for labelling periods
psql "$DATABASE_URL" -At -F, -c "select id, short_name, election_day::date from demsausage.app_elections where not is_test order by election_day" > elections.csv

# Run over every access log, rotated .gz files included
python3 log_analysis/serverless_api_usage.py --elections elections.csv /path/to/nginx/access.log* > report.md
```

The script is `log_analysis/serverless_api_usage.py` in this repo (copy it to the VM if the repo isn't there). Options: `--before-days 42`, `--after-days 3`, `--min-count 5`.

Also check how far back the logs go:

```sh
ls -la /path/to/nginx/
# Oldest line in the oldest rotated file:
zcat "$(ls -1tr /path/to/nginx/access.log*.gz | head -1)" | head -1
```

**Send back:** `report.md`, plus the date range the logs cover and any rotation setting you know of (logrotate, Docker log options).

## 5. Privacy Act small-business exemption

Doc 15 keeps logs (with IPs) forever and stores submitter emails and IPs, so it needs to know whether the Australian Privacy Principles apply. Roughly, the small-business exemption covers organisations with **annual turnover of A$3 million or less**, unless an exception applies, such as **trading in personal information** (disclosing it for a benefit, or collecting it from someone else for a benefit). The OAIC has a checklist: search "OAIC small business exemption" or see oaic.gov.au.

**Send back:** "exempt", "not exempt" or "unsure", with a line on why. This isn't legal advice; if unsure, say so and it'll be treated as "follow the APPs anyway" for the privacy wording work.

---

## After these come in

1. **Platform decision** (§7.1), with the traffic figures as the budget check.
2. **Architect review of the measurement piece**, then build and run it in `docs/modernisation/experiments/`.
3. **Record the results** in doc 15: the external routes kept, the `source` decision, privacy notes.
4. **Draft the first GitHub issues** (measurement and part A) when the maintainer is ready.
