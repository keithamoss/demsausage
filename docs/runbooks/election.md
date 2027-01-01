# Running an election

Before, on and after polling day, for federal and state elections. Polling day itself has its own page: [polling-day.md](polling-day.md). This replaces `FEDERAL_ELECTIONS.md` and `STATE_ELECTIONS.md` (round 120).

**Commands** run on the VM (or the Pi, for staging) from the stack folder (`cd /apps/digitalocean-stack`). `django` is the Django service in the stack's compose file; use its real name if it differs.

## Before

### When the election is on the horizon

1. **Federal only:** load the new electoral boundaries.
2. If available, load the expected polling places (see "Load the polling places" below).
3. Book at least two days of leave before polling day, and one or two after.
4. Check the [uptime checks](uptime-checks.md) are all green and alerting Discord.

### Set up the election

1. In admin, create the election: name, short name, polling day, jurisdiction, federal or state. Leave it **hidden** until it should appear on the site.
2. Unhide it, and make it **primary** when it becomes the main election. Each change publishes; check it with `publish_status` (below) and on the site.
3. Submissions and edits stay open until the end of polling day in the election's state time zone (federal: the booth's state, Perth if unknown). It closes by itself; nothing to do (A26, round 129).

### Rehearse on staging

For NSW, the dress rehearsal (20-21 Feb) runs both runbooks on staging, with a federal-size load before the real NSW load (round 120). Fix the runbooks from what breaks.

- Staging emails only addresses in `EMAIL_ALLOWLIST` (in `sausage-web`'s env file, comma-separated), so add your test address there to see the emails (A10). Everyone else is skipped.
- Staging's sites are behind Cloudflare Access.
- If staging was refreshed from production first, follow D12's staging refresh steps, next to the [switchover runbook](switchover.md).

### Load the polling places

Load on **staging, then production, the same day, with the same file**, so they match and a problem shows on staging first.

1. Admin → the election → **Load a new polling places file**: paste the JSON config, keep **Dry run** ticked, upload the file.
2. Read the loader report. Fix the file or config and dry-run again until it's clean.
3. Untick **Dry run** and load. The loader runs on the `slow` queue, so publishing carries on (A13).
4. Check `publish_status` and the map on the site.
5. Repeat 1-4 on production with the same file and config.

**Federal:** once the election is called, refresh the overseas polling places (they may take a few days to appear), merge them with the official list, then load.

### Turn on the AWS firewall (about a month before polling day)

It costs about US$7 a month, plus US$0.60 per million requests. Staging first, then production.

1. Set `waf_enabled = true` in `infra/envs/staging/main.tf` by pull request. Once it's applied, check the map, a stall and a booth search on staging, and a search with a whole electorate's booths.
2. Set it back to `false` for staging, and to `true` in `infra/envs/production/main.tf`. Repeat the checks on production.
3. Over the next few days, look for real visitors being blocked: AWS console → WAF → **Global (CloudFront)** → `demsausage-production` → sampled requests. If any are, turn it off the same way and fix the rules in `infra/modules/static_site/waf.tf`.

### Resize (the weekend before polling day)

Resize the weekend before, to miss the peak. **NSW 2027:** use the sizes from D11's sizing load test (doc 20 D11). The history:

| Election | VM | Database | Notes |
|---|---|---|---|
| Federal 2022 | 8 vCPU / 16 GB | | Over-specced; no issues |
| Federal 2025 | 4 vCPU / 16 GB | 4 vCPU / 16 GB (t2.xlarge), `shared_buffers` 2048MB, `maintenance_work_mem` 1GB | Fine |
| SA 2026 | 2 vCPU / 4 GB | 2 vCPU / 4 GB (t2.medium), `shared_buffers` 3000MB, `maintenance_work_mem` 512MB | Fine |

Normal size: VM 1 vCPU / 2 GB; database 1 vCPU / 2 GB (t2.small), `shared_buffers` 250MB, `maintenance_work_mem` 128MB. Set `maintenance_work_mem` to about 10% of memory, at most 1GB.

Optionally, CloudWatch alarms on the database EC2 (Federal 2025 slow queries built up until it stopped answering): CPU at or over 30%, and more than 5 log events in a minute.

## Polling day

Follow [polling-day.md](polling-day.md). The change freeze runs from the Saturday before to the Monday after (NSW: 20-29 March).

## After

1. **Stats final:** once the last edits are in (the Monday after), republish the election (admin → **Republish**) so its published stats are final, and check the stats page.
2. **Resize down** the VM and database to the normal size above, and **turn off the AWS firewall**: `waf_enabled = false` in `infra/envs/production/main.tf`.
3. Remove volunteer access:
   ```
   UPDATE demsausage.auth_user SET is_active = False WHERE is_staff = False;
   ```
4. Snapshot the server.
5. Copy the logs off the server for analysis; bookmark interesting Sentry issues; log a ticket to look over the RQ job results.
6. Stash stats and logs:
   - usage screenshots from AWS, DigitalOcean, Cloudflare and Mapbox into the usage spreadsheet;
   - archive, reset and clean up the server's log files into S3;
   - Cloudflare's four analytics reports;
   - analyse `access.log`, `error.log`, `django.log`, the RQ and supervisord logs (with the local dashboard; see `log_analysis/README.md`), and log GitHub issues;
   - Google Analytics reports: Acquisition overview; Engagement overview, events, pages and screens (page size 250); Retention; Search Console queries (page size 250); User attributes overview; Tech overview.
7. **NSW 2027:** the post-NSW review the week after (doc 15 §8, rounds 122-123).
