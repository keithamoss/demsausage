# Inputs to collect for doc 15

Everything the plan is waiting on from the maintainer, each listed once. [Doc 20 §4.1](20-nsw-implementation-plan.md) says which week each is needed; doc 15 §10 lists the open items they unblock. Paste results (counts and yes/no answers only, never personal data) into the coordinating Claude session.

**For Claude Code on the desktop picking this up:** check out branch `claude/magical-johnson-9w2hp8`. Doc 15 is the source of truth. Don't paste the output of item 2 or item 11 anywhere except the maintainer's own screen.

| # | Input | Unblocks | Status |
|---|---|---|---|
| 1 | Booth and stall distribution stats | The layout measurement (doc 15 §4.4) | ✅ received 2026-12-03 |
| 2 | Is `stall.source` safe to publish? | The published fields | ✅ not safe: dropped (round 54) |
| 3 | Cloudflare traffic figures | The platform decision (doc 15 §7.1) | ✅ received 2026-12-03 |
| 4 | nginx log analysis and log retention | Which `/api/0.1` routes stay (doc 15 §4.3) | ✅ done (round 58) |
| 5 | Privacy Act small-business exemption | Privacy wording, log retention | ✅ exempt (round 156) |
| 6 | Mapbox token URL restriction | Token safety for NSW | Week of 14 Dec |
| 7 | Database load in Federal 2025 (CloudWatch) | Election database sizing (post-NSW) | Week of 14 Dec |
| 8 | Visitor browser and OS versions (GA4) | The browser floor (A20) | Week of 14 Dec |
| 9 | Can the Free plan push full request logs? | Logpush (D6) | Week of 14 Dec |
| 10 | How is the Pi's Cloudflare Tunnel managed? | The `staging-backend.` route (D6) | Week of 14 Dec |
| 11 | Microsoft (Azure AD) login counts | A19: fix or remove | Week of 7 Dec |
| 12 | Federal loader run time | Lambda vs Fargate for the loader (post-NSW) | Week of 14 Dec |
| 13 | Postgres TLS on production and the Pi | `DB_SSLMODE=require` (A18) | Before 18 Jan |
| 14 | Push the ops dashboard branch | The dashboard design (doc 15 §10) | ✅ pushed to `staging` 2026-12-31 |
| 15 | Are Cloudflare's free managed rules on? | Protection from common attacks | Next time at the laptop |

---

## 1. Booth and stall distribution stats: received 2026-12-03

Gives counts, text-length percentiles and categories for Federal 2025, so the measurement can use synthetic stalls that look like real ones. **No free text, emails or IPs are output, so the result is safe to paste back.**

It's one read-only query. Open `docs/modernisation/experiments/booth_stats.sql`, paste the whole file into Postico (or any SQL client connected to production) and run it. The first row names the election it picked: check it's Federal 2025 (if not, change the `'%federal%2025%'` pattern near the top).

**Send back:** the result table (select all rows and copy, or export as CSV).

## 2. Is `stall.source` safe to publish? Done: not safe, dropped (round 54)

`source` is published in today's public API and would be written into files kept forever. This lists every distinct value. **It may contain personal names: read it yourself and don't paste or commit the output.**

Paste `docs/modernisation/experiments/source_check.sql` into Postico and run it (also one read-only query).

If that's too many rows to read (Federal and state elections together give hundreds), run these two instead:

- `experiments/source_summary.sql` sorts every value into a class (contains @, URL, phone-like, name-like, a label used by 5+ stalls, rare other) and **outputs counts only, so you can paste it back**.
- `experiments/source_flagged.sql` lists only the values that look like emails, phone numbers or names, usually a much shorter list. **Read it yourself; don't paste it.**

**Send back:** the summary table, plus just "safe" or "not safe", and if not safe, roughly what kinds of values appear (e.g. "some admins' first names").

## 3. Cloudflare traffic figures

Cloudflare has two analytics pages that count different things, so the figures won't match. Both are useful:

- **Analytics & Logs → Traffic** (zone analytics) counts **every HTTP request at the edge**: pages, JS, API calls, images, bots and scripts. Its "unique visitors" is unique IP addresses. **This drives cost**, so requests, cached share and bandwidth come from here.
- **Web Analytics** counts **page loads in browsers that ran Cloudflare's beacon script**. Bots, API calls and people with ad blockers don't show up, and it may be sampled. **This is roughly the human audience**, so visits and page views come from here.

For each of three months:

- a **federal election month** (e.g. May 2025),
- a **state election month** (e.g. the most recent state election),
- a **quiet month** with no election.

Collect:

| Figure | Page | Federal month | State month | Quiet month |
|---|---|---|---|---|
| Total requests | Traffic | | | |
| Cached requests (or % cached) | Traffic | | | |
| Bandwidth served | Traffic | | | |
| Unique visitors (unique IPs) | Traffic | | | |
| Peak day: date and requests | Traffic | | | |
| Visits | Web Analytics | | | |
| Page views | Web Analytics | | | |
| Peak day: date and visits | Web Analytics | | | |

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

## 5. Privacy Act small-business exemption: confirmed exempt (maintainer, 2026-12-05; round 156)

Doc 15 keeps logs (with IPs) forever and stores submitter emails and IPs, so it needs to know whether the Australian Privacy Principles apply. Roughly, the small-business exemption covers organisations with **annual turnover of A$3 million or less**, unless an exception applies, such as **trading in personal information** (disclosing it for a benefit, or collecting it from someone else for a benefit). The OAIC has a checklist: search "OAIC small business exemption" or see oaic.gov.au.

**Send back:** "exempt", "not exempt" or "unsure", with a line on why. This isn't legal advice; if unsure, say so and it'll be treated as "follow the APPs anyway" for the privacy wording work.

## 6. Mapbox token restriction (round 103)

The public site's Mapbox token is visible in the JavaScript. In the Mapbox account (Tokens page), check whether it has **URL restrictions** limiting it to Democracy Sausage's domains. If not, add them for NSW, with a separate token for staging.

**Send back:** "restricted", "not restricted (will fix)", or the list of allowed URLs.

## 7. Database load in Federal 2025 (round 103)

To size the managed election database, look at the database EC2's CloudWatch metrics for the federal 2025 polling week, while it ran as a t2.xlarge (4 vCPU / 16 GB): **peak CPU %** and **CPU credit balance**. If the Postgres stats are handy, also the **peak connection count** and the **database size** (`SELECT pg_size_pretty(pg_database_size('demsausage'));`).

**Send back:** the four numbers (or whichever you can get). Most of that load came from uncached public map and search requests, which the new design removes, so this is an upper bound.

## 8. Visitor browser and OS versions (round 126)

This checks how many visitors are below the site's browser floor (Safari/iOS 14, Chrome 87, Firefox 78, Edge 88). In **Google Analytics 4**, for the Democracy Sausage property:

1. **Reports → Tech → Tech details.**
2. Date range: **1 April - 4 May 2025** (the Federal 2025 run-up and polling day). Repeat for **SA 2026** (about 1 - 21 March 2026).
3. Change the table's dimension to **Operating system with version**, then to **Browser** with a secondary dimension **Browser version**. In GA4, click the "+" next to the dimension column for the secondary dimension.
4. For each table, **Share → Download file → CSV**. Or just read off the rows below.

**Send back** (percentages of users, no personal data involved):
- iOS 13 or older, and iOS 14;
- Safari below 14;
- Chrome below 87 (including Android WebView, if listed);
- Firefox below 78;
- Samsung Internet below 14;
- "(not set)" or other.

If GA's version detail is thin, Cloudflare's dashboard has a rougher breakdown: **Analytics & Logs → Web Analytics → the site → Browsers / Operating systems**.

---

## 9. Can the Free plan push full request logs? (round 145)

Cloudflare's docs say yes (doc 15 round 145, checked 2026-12-05). This confirms it for our account and checks whether a payment method is needed. Two minutes in the dashboard, read only:
- [ ] Cloudflare dashboard → the `democracysausage.org` zone → **Analytics & Logs → Logpush** (it may be under **Observability → Logs**). Click **Create a Logpush job** (or **Add Logpush job**). You can back out before saving.
- [ ] Is **HTTP requests** offered as a dataset, or greyed out or missing with an upgrade prompt?
- [ ] Is **Amazon S3** offered as a destination?
- [ ] Does it ask for a payment method?
- [ ] Send back: "HTTP requests: yes/no; S3: yes/no; payment method needed: yes/no". **Don't create the job:** Terraform will.

---

## 10. How is the Pi's Cloudflare Tunnel managed? (round 157)

Staging Django runs on the Pi behind Cloudflare Tunnel. `staging-backend.` needs a route in that tunnel (D6). One minute in the dashboard, read only:
- [ ] Cloudflare dashboard → **Zero Trust → Networks → Tunnels**. Find the Pi's tunnel.
- [ ] Does it say **remotely managed** (routes edited in the dashboard, under Public Hostname) or **locally managed** (routes in a `config.yml` on the Pi)?
- [ ] Send back: "Pi tunnel: remote" or "Pi tunnel: local". If remote, D6 adds the route in Terraform; if local, the route is a runbook step on the Pi.

---

## 11. Who uses Microsoft login? (round 108)

Run `docs/modernisation/experiments/azure_login_usage.sql` (read-only) against production. Its output lists admin emails: keep it on your screen.

**Send back:** per provider, the number of accounts and the latest sign-in date. No emails. If nobody uses Microsoft, A19 removes it; otherwise A19 fixes it with `oid`/`tid` and a pinned tenant.

---

## 12. How long do big loads take? (round 84)

Run `docs/modernisation/experiments/loader_duration.sql` (read-only) against production. It returns timings and counts only.

**Send back:** the rows for the largest loads (federal especially): polling places, total seconds and the stage timings. It decides later whether the loader fits Lambda's 15-minute cap or needs Fargate.

---

## 13. Is Postgres serving TLS? (round 84)

A18 adds a `DB_SSLMODE` setting; it's set to `require` only once both databases support TLS. On production's database EC2 and on the Pi, in `psql` as an admin:
- [ ] `SHOW ssl;` — is it `on`?
- [ ] Optionally, from the VM: `psql "sslmode=require host=... dbname=demsausage" -c 'select 1'` connects.
- [ ] Send back: "production ssl: on/off; Pi ssl: on/off". If off, turning it on (a certificate and `ssl = on` in `postgresql.conf`) is a small runbook step before setting `require`.

---

## 14. Push the ops dashboard branch (rounds 96-97)

The election-day dashboard script lives on a branch on your laptop. Push it when you have a weekend; Claude then reviews it against doc 15 and recommends the hosting and the NSW feed (doc 20 question 8).

## 15. Are Cloudflare's free managed rules on?

Cloudflare maintains these rules and turns them on by default on the Free plan. They block widely used attacks on every hostname, including `admin.` and `backend.`. They're the only attack rules NSW has: AWS WAF was dropped (maintainer, 2027-01-01).

Cloudflare dashboard → `democracysausage.org` → **Security** → **Settings**, and look for the managed rules (the menu names may have changed). Turn them on if they're off.

**Send back:** on or off.
