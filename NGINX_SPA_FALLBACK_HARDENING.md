# Hardening the SPA fallback against secrets-scanner probes

**Status:** Proposed (do after the Victorian election 2026 count settles — zero
urgency, nothing is exposed today)

## What prompted this

Log analysis of the Victorian election 2026 window
(`log_analysis/elections/victorian-election-2026/`) found sustained
vulnerability-scanner traffic hunting for leaked secrets:

- ~140k requests across the window probing paths such as `/.env`,
  `/.env.production`, `/.git/config`, `/.git/HEAD`, `/@fs/etc/passwd`,
  `/@vite/env`, `/actuator/env`, `/.aws/credentials`, and `/.azure/credentials`.
- One scanner (29 Aug – 3 Sep) replayed hostnames harvested from
  certificate-transparency logs, which is how the long-dead
  `scremsong.democracysausage.org` / `scremsong-api.democracysausage.org`
  appeared as referrers. The stale `scremsong` DNS record was deleted on
  2026-11-28, closing that route in.

**Nothing was leaked.** Every "successful" probe returned HTTP 200 with
exactly the same 1,418 bytes as `GET /` — the React app's `index.html`,
served by the SPA catch-all. Verified against the raw logs: `/.env` 200s,
`/.git/config` 200s, and the homepage are byte-identical. Redirects (301,
169 bytes) and nginx 400s/404s account for the rest.

## The problem with answering 200 to everything

The SPA fallback is this `location` block, present in each frontend server
(dev config shown; production mirrors it in the digitalocean-stack nginx):

```nginx
location / {
    alias /frontend/public-legacy/dev/;
    try_files $uri /index.html =404;
}
```

`try_files $uri /index.html` means *any* unmatched path — including
`/.env` — serves `index.html` with a 200. Consequences:

1. **Scanners keep digging.** A 200 looks like a hit, so wordlists run to
   completion and the host gets re-queued for future scans. A 404 ends the
   conversation early.
2. **Triage noise.** Automated scanners and well-meaning security
   researchers see `200 /.env` and report "possible environment file
   exposure"; each report costs investigation time to disprove.
3. **Analytics pollution.** The log dashboards count these as successful
   requests, inflating 2xx totals and URL tables with junk paths.

## Recommended change

Add a dotfile deny rule to every SPA-serving `server` block, **before** the
catch-all `location /`:

```nginx
# Never serve dotfile paths (/.env, /.git/..., /.aws/...): these are
# always scanner probes. The SPA fallback would otherwise answer 200.
location ~ /\. {
    return 404;
}
```

### Keep `/.well-known/` working

RFC 8615 well-known URIs (ACME http-01 challenges, `security.txt`,
`apple-app-site-association` under some setups) live under a dotfile-like
path. If anything relies on them now or later, add the exception *above*
the deny rule:

```nginx
location ^~ /.well-known/ {
    alias /frontend/public-legacy/dev/.well-known/;
}
```

Production currently terminates TLS via Cloudflare (origin certificates,
no http-01 renewal on the droplet), so nothing is believed to depend on
`/.well-known/` today — but confirm before deploying, and prefer shipping
the exception anyway so a future ACME setup does not silently break.

### Where to apply

| Config | Server blocks |
| --- | --- |
| `nginx/nginx/docker.https.dev.conf` (this repo, dev) | public, public-legacy, admin, admin-legacy |
| digitalocean-stack nginx config (on the droplet, prod) | the matching public/admin servers |

Keep dev and prod in lockstep so local behaviour continues to mirror
production.

## Optional follow-ups (separate decisions)

- **Unknown-Host default server.** Scanner traffic at dead hostnames still
  reaches the catch-all vhost and serves the public site. A default server
  with `return 444;` (close without response) for unrecognised `Host`
  headers stops dead-subdomain probes appearing in the logs at all.
- **Rate limiting** repeat 404 clients. Probably unnecessary once probes
  get 404s; scanners lose interest on their own.

## Verification

After deploying (dev first, then prod):

1. `curl -i https://<site>/.env` → **404**, body not `index.html`.
2. `curl -i https://<site>/.git/config` → **404**.
3. `curl -i https://<site>/.well-known/probe` → served or 404 from the
   exception block, **not** the regex deny (check `alias` resolution).
4. Normal SPA deep link (e.g. `/victorian_election_2026/...`) → 200
   `index.html` as before; map loads.
5. In the next log-analysis run, probe paths appear under 4xx in the
   status table instead of inflating the 2xx totals.
