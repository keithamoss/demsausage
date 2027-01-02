# infra/cloudfront-function

The one CloudFront Function (doc 15 §4.3, §7.1; doc 20 D5), run on viewer request on every behaviour of each environment's distribution. `modules/cloudfront_function` builds it from `index.js` with Terraform's `templatefile`, filling in the secret header from `infra/cloudflare`'s state and the route table from `publish_keys.json`.

| File | What it is |
|---|---|
| `index.js` | The function (runtime `cloudfront-js-2.0`, under 10 KB), a template |
| `publish_keys.json` | The `/api/0.1` route table, written by `django/demsausage/app/sausage/publish_keys.py` (A14); don't edit it by hand |
| `index.test.js` | Unit tests, run in CI on every `infra/` pull request |

## Rules, in order
1. **403** without the secret origin header (`X-Origin-Verify`, added by Cloudflare's transform rule), or with the wrong value.
2. **`/api/0.1` compat rewrites** from the route table, such as `/api/0.1/map/?election_id=12` → `/api/0.1/map/12.json`. Other query parameters (`s=`) are ignored. A missing or non-numeric `election_id` goes to S3 unchanged and gets a 404; `map_image/` without one is the current map image. Leading zeros in ids are dropped (`012` → `12`), as the old API read them.
3. **410** with a JSON body naming help@democracysausage.org for the retired reads: `polling_places/nearby/`, `lookup/`, `stall_lookup/`. `polling_places/search/` isn't retired: it passes through without its `X-Forwarded-For` header (Cloudflare refuses a long one on the second pass), and its own behaviour sends it to Django on the `backend.` host. Old write URLs aren't matched: a GET gets a 404 (round 149). POST, PATCH and other writes never reach the function, because every behaviour allows only GET and HEAD; CloudFront answers them with its own 403. Anything else under `/api/` passes through to a 404.
4. **`/data/*`** passes through.
5. **Files** pass through: any path ending in a dot, a letter, then letters or digits (`/assets/index.js`, `/media/2021.pdf`). A missing one is a 404 with `404.html`.
6. **Everything else is a page** → `/index.html`. The site shows its own "not found" for an address it doesn't know, with a 200 status and a `noindex` tag. Map URLs, election names and place names can contain dots, so a dot alone doesn't make a path a file.

There's no list of the site's pages to keep up to date. A page whose address ends in something like `St.Kilda`, with no final slash, would be taken for a file; the site's own links end in a slash.

## Testing
```sh
node --test infra/cloudfront-function/index.test.js
```
After an apply, against AWS (`aws cloudfront test-function` runs the LIVE stage; `event.json` is a viewer-request event, see the AWS docs):
```sh
etag=$(aws cloudfront describe-function --name demsausage-staging-viewer-request --stage LIVE --query ETag --output text)
aws cloudfront test-function --name demsausage-staging-viewer-request --if-match "$etag" --stage LIVE --event-object fileb://event.json
```
