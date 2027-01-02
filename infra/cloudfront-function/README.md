# infra/cloudfront-function

The one CloudFront Function (doc 15 §4.3, §7.1; doc 20 D5), run on viewer request on every behaviour of each environment's distribution. `modules/cloudfront_function` builds it from `index.js` with Terraform's `templatefile`, filling in the secret header from `infra/cloudflare`'s state.

| File | What it is |
|---|---|
| `index.js` | The function (runtime `cloudfront-js-2.0`, under 10 KB), a template |
| `index.test.js` | Unit tests, run in CI on every `infra/` pull request |

## Rules, in order
1. **403** without the secret origin header (`X-Origin-Verify`, added by Cloudflare's transform rule), or with the wrong value.
2. **The old API's map image addresses**, which link previews use: `/api/0.1/map_image/12/` and `/api/0.1/map_image/?election_id=12` → `/api/0.1/map_image/12.png`; `/api/0.1/map_image/` and `/api/0.1/current_map_image/` → `/api/0.1/current_map_image.png`. Other query parameters (`s=`) are ignored. An `election_id` that isn't a number gets a 404. Leading zeros are dropped (`012` → `12`), as the old API read them.
3. **410** with a JSON body naming help@democracysausage.org for the retired reads: `polling_places/nearby/`, `lookup/`, `stall_lookup/`. Old write URLs aren't matched: a GET gets a 404 (round 149). POST, PATCH and other writes never reach the function, because every behaviour allows only GET and HEAD; CloudFront answers them with its own 403. `polling_places/search/` and `mail/opt_out/` pass through without their `X-Forwarded-For` header (Cloudflare refuses a long one on the second pass), and their own behaviours send them to Django on the `backend.` host. Anything else under `/api/` passes through to a 404.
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
