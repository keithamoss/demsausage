# The `backend.` host (A23)

The public site posts its writes (stall submit, edit, resubmit) to `backend.democracysausage.org` (staging: `staging-backend.democracysausage.org`), through Cloudflare to nginx and Django. nginx serves only `/api/0.1/stalls/…`, `/api/0.1/mail/opt_out/`, `/api/0.1/health/` and `/api/0.1/polling_places/search/` there; everything else is a 404. Opt-out links in emails keep the site's own address. From the switchover, CloudFront sends them here, and `polling_places/search/` for external API users, so the log lines for both show CloudFront's addresses. Design: doc 15 §6.0.

**When:** staging now; production in the switchover window (doc 20 §5, step 2). The DNS records are D6.

## 1. Check the certificate covers the host

On the VM (or the Pi), from `/apps/digitalocean-stack`:

```
openssl x509 -in keys/wildcard.democracysausage.org.pem -noout -subject -ext subjectAltName
```

It must list `*.democracysausage.org` (or the `backend.` host itself). If it doesn't, issue a Cloudflare origin certificate that does and install it before going on.

**Staging only:** the Pi is reached through Cloudflare Tunnel. `staging-backend.` needs a tunnel route to nginx over HTTPS on 443, the same as the other staging hosts. D6 adds it if the tunnel is remotely managed; if it's locally managed, add it to the Pi's `config.yml` and restart `cloudflared` (doc 20 §4.1).

## 2. Install the server block

1. Copy `nginx-prod/nginx/backend_server.conf` from this repo into the folder with the other server blocks.
2. If the certificate files have other names on this machine, change `ssl_certificate` and `ssl_certificate_key` to match.

## 3. Update the env file

In `secrets/sausage-web.env`, keep the existing entries and add:

| Variable | Production | Staging |
|---|---|---|
| `ALLOWED_HOSTS_AND_WHITELIST` | add `https://backend.democracysausage.org` | add `https://staging-backend.democracysausage.org` |
| `PUBLIC_SITE_ORIGINS` (new) | `https://democracysausage.org,https://preview.democracysausage.org` | `https://staging.democracysausage.org,https://public.test.democracysausage.org` (the dev origin, to test a local build against `staging-backend.`, B8) |

`PUBLIC_SITE_ORIGINS` get CORS only on the public write paths (stall submission and the edit link), never with credentials, and are never CSRF-trusted, even if `ALLOWED_HOSTS_AND_WHITELIST` also lists them. The admin origins in `ALLOWED_HOSTS_AND_WHITELIST` work as before.

Leave `PUBLIC_API_BASE_URL` as it is: the opt-out links in emails are built from it, and they stay on the site's own address.

## 4. Reload

```
docker compose up -d django
docker compose exec nginx nginx -t
docker compose exec nginx nginx -s reload
```

Use the service names from the stack's compose file. If `nginx -t` fails, remove the block and reload before you look into it.

## 5. Check

```
curl -s https://staging-backend.democracysausage.org/api/0.1/health/      # {"ok": true}
curl -s -o /dev/null -w '%{http_code}\n' https://staging-backend.democracysausage.org/api/0.1/elections/   # 404
curl -s -o /dev/null -w '%{http_code}\n' 'https://staging-backend.democracysausage.org/api/0.1/polling_places/search/?election_id=0&polling_place_names=x'   # 200
curl -s -i -X OPTIONS https://staging-backend.democracysausage.org/api/0.1/stalls/ \
  -H 'Origin: https://staging.democracysausage.org' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: content-type' | grep -i '^access-control'
```

The preflight answers with `Access-Control-Allow-Origin` for the site's origin and `Access-Control-Max-Age: 7200`, and no `Access-Control-Allow-Credentials`. Then, on the site: submit a stall to an `is_test` election and open its edit link. Delete the test stall.

## After the switchover

Remove `https://preview.democracysausage.org` from production's `PUBLIC_SITE_ORIGINS` when D6 removes the `preview.` record.
