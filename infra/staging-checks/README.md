# infra/staging-checks

D9's checks (doc 20 D9): how Cloudflare caches the site, settling doc 15 §10's two open items before the switchover. The maintainer runs them at the rehearsal, after D6 PR 2 has pointed `staging.` at staging CloudFront, through Access with the service token. Fill the results into doc 15 §10.1.

`staging_checks.py` is Python 3.10+ standard library only. Each run fetches the paths you give it and prints one line per fetch, or JSON with `--json`. It exits 0 when every result is ok and 1 when any isn't. It records only the status and the `cf-cache-status`, `Age`, `Cache-Control`, `Content-Encoding`, `Content-Type` and `cf-ray` headers: never the token or a cookie.

| Command | Check | ok when |
|---|---|---|
| `prime` | Gets paths into Cloudflare's cache | the second of two fetches is a 200 from the cache (`HIT`, `REVALIDATED`, `EXPIRED`, `UPDATING` or `STALE`) |
| `revalidate` | 3: `max-age=0` is cached and revalidated, not bypassed | the 2nd and 3rd of three fetches are 200s with `REVALIDATED` (304 from the origin) or `EXPIRED` (cached, but the origin sent the whole file) |
| `stale` | 1 and 2: stale served while the origin is broken | a 200 with `STALE` |
| `brotli` | 4: a points file asked for with `Accept-Encoding: br`, `gzip` and none (round 125) | each is a 200 the client can read: br as br or plain, gzip as gzip or plain, none as plain |

The expected headers (doc 15 §4.1; A14, A15, D7):

| File | `Cache-Control` | `Content-Encoding` at the origin |
|---|---|---|
| `index.html` | `public, max-age=0, stale-if-error=86400` | none |
| Short class: `elections.json`, `404.html`, `robots.txt` and the rest of `public/` | `public, max-age=5, stale-while-revalidate=30, stale-if-error=86400` | none |
| Points and card files, in version folders | `public, max-age=31536000, immutable` | `br` |

## Before you start
In a shell on your laptop, with an AWS profile that can write the staging site bucket and edit CloudFront Functions, and Cloudflare dashboard access:

```sh
cd infra/staging-checks
export CF_ACCESS_CLIENT_ID=...       # the service token from doc 19 §9
export CF_ACCESS_CLIENT_SECRET=...
B=https://staging.democracysausage.org
```

Upload two test objects with the `index.html` and short-class headers. The CloudFront Function passes `/_d9/...` through to the site bucket unchanged.

```sh
printf '<!doctype html><title>D9</title>\n' > /tmp/d9-index.html
printf '{"d9": true}\n' > /tmp/d9-short.json
aws s3 cp /tmp/d9-index.html s3://demsausage-site-staging/_d9/index.html \
  --content-type text/html --cache-control "public, max-age=0, stale-if-error=86400"
aws s3 cp /tmp/d9-short.json s3://demsausage-site-staging/_d9/short.json \
  --content-type application/json --cache-control "public, max-age=5, stale-while-revalidate=30, stale-if-error=86400"
```

Find a points file from the current `elections.json`:

```sh
P=$(curl -s "$B/data/elections.json" -H "CF-Access-Client-Id: $CF_ACCESS_CLIENT_ID" \
  -H "CF-Access-Client-Secret: $CF_ACCESS_CLIENT_SECRET" \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)[0]["files"]["points"])')
echo "$P"
```

Save each run's `--json` output; it goes in the D9 issue.

## Checks 3 and 4: no changes needed

```sh
python3 staging_checks.py revalidate --json --base-url "$B" / /_d9/index.html > d9-revalidate.json
python3 staging_checks.py brotli --json --base-url "$B" "$P" > d9-brotli.json
```

The standard library can't decode brotli, so the script only checks that a `br` body is compressed. Check it decodes (needs the `brotli` command, e.g. `brew install brotli`):

```sh
curl -sf "$B$P" -H 'Accept-Encoding: br' -H "CF-Access-Client-Id: $CF_ACCESS_CLIENT_ID" \
  -H "CF-Access-Client-Secret: $CF_ACCESS_CLIENT_SECRET" -o d9-points.br \
  && brotli -dc d9-points.br > d9-points.json && python3 -m json.tool d9-points.json > /dev/null && echo "br decodes"
```

## Check 1: the origin returns 503
A temporary rule in the staging CloudFront Function returns 503 for `/_d9/...`. It's edited in place with the AWS CLI and put back the same way, so Terraform's state never changes.

1. Prime the test objects:
   ```sh
   python3 staging_checks.py prime --base-url "$B" /_d9/index.html /_d9/short.json
   ```
2. Save the live function and its config:
   ```sh
   F=demsausage-staging-viewer-request
   aws cloudfront get-function --name $F --stage LIVE d9-live.js
   aws cloudfront describe-function --name $F --stage LIVE \
     --query 'FunctionSummary.FunctionConfig' --output json > d9-config.json
   cp d9-live.js d9-test.js
   ```
3. In `d9-test.js`, paste this inside `handler`, straight after the secret-header check (the block that returns 403):
   ```js
   // D9 temporary rule: put the saved function back after the check.
   if (uri.indexOf("/_d9/") === 0) {
     return { statusCode: 503, statusDescription: "Service Unavailable" };
   }
   ```
4. Publish it:
   ```sh
   E=$(aws cloudfront describe-function --name $F --query ETag --output text)
   E=$(aws cloudfront update-function --name $F --if-match "$E" \
     --function-config file://d9-config.json --function-code fileb://d9-test.js --query ETag --output text)
   aws cloudfront publish-function --name $F --if-match "$E"
   ```
5. Wait for the rule to reach the edge: a path nothing has cached returns 503 once it's live. Each try uses a new path, because a missing path's 404 is `404.html` with the short class's `stale-if-error`, so Cloudflare would keep serving a cached 404 instead of the 503:
   ```sh
   until [ "$(curl -s -o /dev/null -w '%{http_code}' "$B/_d9/nope-$(date +%s)" -H "CF-Access-Client-Id: $CF_ACCESS_CLIENT_ID" \
     -H "CF-Access-Client-Secret: $CF_ACCESS_CLIENT_SECRET")" = 503 ]; do sleep 10; done
   ```
   Running `stale` before that would fetch a fresh copy, and you'd have to prime and wait again.
6. Then, at least **40 s after step 1**, so the short class's `max-age=5` plus `stale-while-revalidate=30` has run out and only `stale-if-error` is left, then:
   ```sh
   python3 staging_checks.py stale --json --base-url "$B" /_d9/index.html /_d9/short.json > d9-stale-503.json
   ```
7. Put the saved function back, the same way as step 4 with `fileb://d9-live.js`, and check:
   ```sh
   aws cloudfront get-function --name $F --stage LIVE d9-now.js && diff d9-live.js d9-now.js && echo restored
   ```

## Check 2: the origin is unreachable (52x)
For a couple of minutes, `staging.` points at a test hostname whose address doesn't answer, so Cloudflare can't connect at all. `198.51.100.1` is a reserved documentation address (RFC 5737) that nothing listens on. (Not `192.0.2.1`: Cloudflare treats that one as the placeholder origin for Workers-only hostnames.)

1. Prime again, including real files:
   ```sh
   python3 staging_checks.py prime --base-url "$B" /_d9/index.html /_d9/short.json / /data/elections.json
   ```
2. In the Cloudflare dashboard (DNS → Records):
   - add `d9-dead`, type **A**, `198.51.100.1`, **DNS only** (grey cloud);
   - edit the `staging` CNAME's target from the CloudFront name to `d9-dead.democracysausage.org`, keeping it proxied. Note the CloudFront name first (or get it later with `terraform output -raw cloudfront_domain_name` in `infra/envs/staging`).
3. About 30 s after the DNS edit, confirm Cloudflare really can't connect: a path nothing has cached must return 521, 522 or 523 (it can take about 20 s). Record the code in §10.1. If it's anything else, the 52x case can't be tested this way: say so in §10.1 and skip to step 5.
   ```sh
   curl -s -o /dev/null -w '%{http_code}\n' "$B/_d9/nope-$(date +%s)" -H "CF-Access-Client-Id: $CF_ACCESS_CLIENT_ID" \
     -H "CF-Access-Client-Secret: $CF_ACCESS_CLIENT_SECRET"
   ```
4. Then, at least 40 s after step 1:
   ```sh
   python3 staging_checks.py stale --json --base-url "$B" /_d9/index.html /_d9/short.json / /data/elections.json > d9-stale-52x.json
   ```
   Each fetch can take about 20 s while Cloudflare tries to connect. A path that isn't `STALE` shows the code Cloudflare returned.
5. Put the `staging` CNAME's target back to the CloudFront name, delete `d9-dead`, and check the site loads. Terraform owns the `staging.` record (D6 PR 2), so the next `infra/cloudflare` plan must show no change to it.

## Clean up

```sh
aws s3 rm s3://demsausage-site-staging/_d9/ --recursive
rm -f /tmp/d9-index.html /tmp/d9-short.json d9-points.br d9-points.json d9-live.js d9-test.js d9-now.js d9-config.json
```

Paste the four `d9-*.json` results into the D9 issue (#4720) and fill in doc 15 §10.1. If a result calls for a header change, raise it as a question rather than changing it in the same PR (D9's acceptance).
