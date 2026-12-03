# 17. OpenFreeMap as a fallback base map (post-NSW)

Status: **post-NSW 2027, not decided.** Raised by the maintainer on 2026-12-03 (doc 15 round 100). NSW keeps today's Mapbox base map unchanged.

## 1. The idea

Keep Mapbox as the base map, and build in OpenFreeMap as a backup we can switch to if we can't or don't want to use Mapbox. Examples:
- a Mapbox outage or a token problem on election day;
- a usage bill or pricing change;
- losing the non-profit arrangement;
- a decision to move off Mapbox.

The question this doc frames is **whether to build the fallback into the site, with a toggle that flips the base map on the fly**, or to keep it as a prepared change we ship only when needed.

## 2. What we know (doc 15 §4.6)

- **Speed:** with the light points layout, OpenFreeMap still passes the first-map mark: points ready 7,695 ms, against today's 8,180 ms. Its base map finishes drawing at about 12 s. Today's Mapbox base map wasn't timed, but its tile bytes are similar.
- **Cost to the bundle:** `ol-mapbox-style` adds about 36 KB brotli of JavaScript. Mapbox today is a plain OpenLayers `XYZ` image-tile layer, which needs no extra library.
- **Look:** close in colour and roads after an approximate recolour. Mapbox has hill shading and more town labels at middle zooms. OpenFreeMap shows state and council boundaries and more water labels. There are screenshots in the evaluation.
- **Terms:**
  - Free, with no request limits and no keys, and commercial use is allowed.
  - No SLA; it "may discontinue it at any time without notice".
  - Run by one person's company and funded by donations.
  - Attribution "© OpenMapTiles" and "Data from OpenStreetMap" is required.
  - Vector tiles only; there are no image tiles.
  - Open source, with weekly planet downloads, so it can be self-hosted.
- **Prototype:** `experiments/openfreemap/apply.mjs` replaces `getBasemap()` in `OpenLayersMap.tsx` with a `MapboxVectorLayer` using a recoloured style (`recolour.py`).

Because each provider can fail on its own, two providers are more resilient than either alone. That's the point of the fallback, not speed.

## 3. Options

| Option | How it works | Pros | Cons |
|---|---|---|---|
| **A. Prepared change, not shipped** | Keep the patch and style in the repo, tested occasionally; ship a release to switch | No bundle cost; nothing new in production | Switching needs a build and deploy, slow on election day; the patch rots |
| **B. Built in, config toggle** (recommended to evaluate) | Both base maps in the app. A `basemap` field in a small published config file (for example `elections.json` or a `site-config.json`) chooses which. Flip it by publishing the file, with no deploy | Switch in about a minute through the normal publish path; testable any time | Every user carries both code paths (lazy-load the OpenFreeMap code so Mapbox users don't pay for it) |
| **C. Built in, automatic failover** | B, plus the app switches itself if Mapbox tiles fail (errors or timeouts on the first N tiles) | Covers outages with no human in the loop | More logic to test; risk of flapping; a token or quota error might mask a real problem |
| **D. Switch fully to OpenFreeMap** | Mapbox becomes the fallback, or goes away | No Mapbox token or bill for the base map | Depends on a donation-funded service with no SLA; look changes; not what was asked |

**Leaning:** B, with the OpenFreeMap code lazy-loaded. Consider C's automatic switch only after B has been used for real. A URL override such as `?basemap=ofm` for testing and comparison is cheap to add with B.

## 4. Things to work out

1. **Where the toggle lives:** a field in `elections.json`, a separate small config file, or an edge rule. Whatever the publish path already writes is simplest. It needs a cache time short enough that a flip takes effect within minutes.
2. **Who can flip it, and how:**
   - an admin setting that triggers a publish;
   - a runbook command;
   - the ops dashboard (doc 15 rounds 96-97).
   It should be in the polling-day runbook.
3. **Style:**
   - Host our own recoloured style file (OpenFreeMap requires that for custom styles), bundled or served from our domain.
   - Self-host the label font instead of jsDelivr.
   - Decide how close to the Mapbox look we need.
4. **Attribution:** show it in full for both providers, swapping the text with the base map.
5. **Lazy loading:** load `ol-mapbox-style` and the style only when OpenFreeMap is active, so the default path stays as small as today's.
6. **Other Mapbox uses this doesn't cover:**
   - **address search** (Mapbox Search Box API, `app/services/mapbox.ts`);
   - **map image rendering** (doc 14's cached Mapbox base map).
   A full Mapbox fallback would also need a geocoder alternative and an image-render base map. Decide whether those are in scope or a separate piece of work.
7. **Self-hosting as the fallback's fallback:** if OpenFreeMap's public instance goes away, the options are self-hosting (about 170 GB per planet version, a small VPS, which conflicts with the serverless goal) or an Australia-only extract served as static PMTiles from S3/CloudFront. The second fits the serverless platform and is worth a look.
8. **Testing:**
   - a CI or Playwright check that both base maps render;
   - an occasional manual flip on staging;
   - a timing run with the measurement harness (restore from git history, commit `0fd881b2`).
9. **Interaction with the load-speed work** (doc 15 §13, round 99): the base map choice affects first-map time. Do this alongside that work, not separately.

## 5. Not in scope for NSW

Nothing here changes the NSW build. The only NSW-era consideration is to keep `getBasemap()` as the single place the base map is defined, so this can slot in later.
