# 14. Map image rendering (replacing the Selenium screenshot)

Status: design. Nothing is built. Researched on 2026-11-29 from the code here and from Mapbox's API docs and pricing pages.

> For NSW 2027 the serverless public site design in [15-serverless-public-site.md](15-serverless-public-site.md) changes the sequencing: Selenium stays (in its own job) for NSW, and this render, plus electorate views, comes after. Per-booth images are dropped. See its sections 5 and 12, which take precedence.

## 1. Decision
- Replace the Selenium and Firefox screenshot with a server-side render: a **cached basemap image** per view, with **booth icons drawn on top by Pillow** from the database.
- Icons follow the same rules as the live map: the simple icon at national zoom, and detailed icons in zoomed-in views.
- Rendering runs in the publisher's slow path (file 13, section 4.5).
- Firefox, geckodriver and Selenium are removed from the Django image.

## 2. Today
- **Uses:** `og:image` share cards (`public/index.html`, the redesign's `App.tsx` and `map.tsx`), the embed builder's static image, and the admin election preview.
- **Endpoints:** `/api/0.1/map_image/<id>/` and `/api/0.1/current_map_image/`, served from memcached by nginx.
- **How it's made** (`django/demsausage/app/webdriver.py`):
  - Headless Firefox loads `PUBLIC_SITE_URL/<election>?embed=1` at 1200×630.
  - It sleeps a fixed 8s, then polls up to 10 × 2s for `div.map-loading` to clear, then takes a full-page screenshot.
- **The map** (`public-redesign/src/features/map/openLayersMap/OpenLayersMap.tsx`):
  - OpenLayers 8, with raster tiles from the custom Mapbox style `ausdemocracysausage/cmwxhvpi200kw01st8m630112` (512px @2x).
  - One icon per booth, chosen by `nomsReader.getIconForNoms()`. Detailed icons are used below resolution 7 (`getDetailedIconsForNoms`).
  - The icons are SVGs in `public-redesign/src/features/icons/`.

### 2.1 Why it's unreliable
A render depends on six things at once:
- Firefox and geckodriver staying compatible in the Django image, including the multi-architecture install in `django/Dockerfile`.
- The public site being up and reachable.
- The API serving current data.
- Mapbox tiles loading.
- The map finishing within the fixed sleep and poll window.
- Firefox not hanging or leaving processes behind.

Any one failing gives a blank, half-loaded or missing image.

Related defects (file 13, section 2.1):
- The data rebuild waits behind the screenshot in the same job (defect 5).
- A cache miss serves a fixed 2019 federal PNG (defect 6).

## 3. Design

### 3.1 Basemap
- **Fetch once per view** from the Mapbox Static Images API, using the same custom style as the live map:
  `GET https://api.mapbox.com/styles/v1/ausdemocracysausage/<style>/static/{lon},{lat},{zoom},0,0/1200x630@2x?access_token=…`
- Pass an explicit centre and zoom computed by our own code (section 3.3), not `bbox` or `auto`, so the marker maths match the render exactly.
  - The API rounds zoom to 2 decimal places; round ours the same way before both the request and the maths.
- **Store the basemap** with the view's parameters. Refetch only when the view or the style changes.
  - Static output reflects style edits only after Mapbox's cache expires (at least 12h).
- **Views:**
  - National or election view: the election's bounding box (`Elections.geom`) with padding.
  - Zoomed-in views, added later: per electorate (division boundary bbox) or per booth (fixed zoom around the point).
- **API limits:**
  - Width and height 1–1280px each; @2x doubles the output, so 1200×630@2x gives 2400×1260.
  - Requests are limited to 8,192 characters, which is why markers can't be sent as an API overlay.
  - Web Mercator only.
- **Usage:** about one request per view per style change. The free tier is 50,000 a month (5,000 without a card on file), then $1.00 per 1,000.

### 3.2 Markers
- Query active booths and noms for the election, as the GeoJSON serialiser does.
- **Choose each icon** with a Python port of `getIconForNoms()` (about 40 lines). Use `getDetailedIconsForNoms()` when the view's resolution is below the live map's threshold.
- **Icon assets:** rasterise each SVG variant once at build time (1x and 2x) with **resvg-py**. It has prebuilt wheels for manylinux and musllinux and needs no system libraries, unlike cairosvg, which needs `libcairo2`. Store the PNGs, then paste them with Pillow at render time.
- **Draw order:** sort by latitude (north to south) so southern icons overlap northern ones, and draw red-cross or sold-out icons last if they should sit on top. Match the live map where it matters.
- **Attribution:** draw the Mapbox logo and "© Mapbox © OpenStreetMap" on the image (bottom right), because share cards and embeds have no surrounding page. Either keep the API's own `logo` and `attribution` on, or set both false and draw them ourselves to control placement.

### 3.3 Projection maths (Web Mercator, 512px GL convention)
With zoom `z`, scale `r = 2` for @2x, logical size `W × H` (1200 × 630), and bearing and pitch 0:
```
S  = 512 * 2^z                                   # world size in logical px
x  = S * (lon + 180) / 360
y  = S * (1 - ln(tan(π/4 + lat/2)) / π) / 2       # lat in radians, clamped to ±85.05113°
px = r * (x - x_c + W/2)
py = r * (y - y_c + H/2)                          # (x_c, y_c) = projected centre
```
- **Fitting a bbox with padding `p`:**
  `z = min(log2((W-2p)·360 / (512·Δlon)), log2((H-2p) / (512·Δy_norm)))`, where `y_norm = (1 - ln(tan(π/4 + φ/2))/π)/2`.
  - Example: Australia at 1200px wide (about 42° of longitude) gives z ≈ 4.3.
- **OpenLayers zoom is the GL zoom plus 1,** because OpenLayers' default EPSG:3857 resolutions are based on 256px tiles. Convert when copying zooms or resolution thresholds from the live map.
- No library is needed: this is about 50 lines with Pillow and `requests`. `py-staticmaps` (0.5.0, April 2026) is an option if tile stitching is ever needed. `staticmap` (komoot) is stale (2023) and uses 256px tiles.

### 3.4 Rendering and storage
- **Command:** `manage.py render_map_image <election_id> [--view …]`, run by the publisher in a subprocess with a timeout (file 13, section 4.5).
  - Expected render time is about a second: one database query and about 6,600 Pillow pastes on a cached basemap. Not measured yet.
- **Cadence:**
  - Today's behaviour is kept: re-render after a data change, coalesced by `image_version`.
  - A minimum gap of about 1 minute per election stops back-to-back renders during bursts.
- **Output:** written to the same memcached keys nginx reads today. A durable copy (a file, or a Postgres row) is also kept, so a miss serves the last good image instead of the 2019 PNG.
- **Tests:** a golden-image test on a fixture election, comparing the render to a stored PNG within a tolerance. A shared fixture runs the TypeScript and Python icon-choosing logic on the same noms and asserts they agree.

## 4. Mapbox support
- Request support for server-generated share and embed images through the Mapbox non-profit programme ("Build for Impact", https://www.mapbox.com/nonprofit). Applications are reviewed in May and November, and the page has a "Get in touch" contact for anything sooner.
- Describe the use concretely in the request:
  - Static images generated on our server from our custom style, with our own markers drawn on.
  - Cached and served as `og:image` share cards and embeddable images on other sites.
  - About one basemap request per election view.
- **If that isn't arranged,** the design is unchanged apart from where the basemap comes from:
  - **Self-hosted:** a Protomaps PMTiles extract of Australia (OpenStreetMap data, needs "© OpenStreetMap" attribution), rendered to PNG by tileserver-gl's static endpoint. That adds one container, and needs the custom style ported to a MapLibre style, which is real work.
  - **Hosted:** Stadia Maps' cacheable static images, from about $20 a month; custom styles need a quote.
  - OpenStreetMap's own tile servers, MapTiler's free plan and Thunderforest aren't suitable for server-side rendering.
- The live interactive map stays on Mapbox whichever is chosen.

## 5. Migration steps
1. Port `getIconForNoms()` and `getDetailedIconsForNoms()` to Python, with the shared fixture test.
2. Rasterise the icon SVGs and commit the PNGs, or generate them in the image build.
3. Write the projection and render code. Compare a Federal 2025 render with a current screenshot.
4. Arrange Mapbox support (section 4) in parallel.
5. Wire the render into the publisher's slow path (file 13). Remove `webdriver.py`, `task_generate_election_map_screenshot`, and the Firefox and geckodriver install from `django/Dockerfile`.
6. Replace the 2019 fallback with the durable last-good image.
7. Later: zoomed-in views (per electorate, per booth) with detailed icons, if wanted for embeds or share cards.

## 6. Risks
- **Not pixel-identical to the live map.** Icon scaling, overlap order and decluttering may differ. For share cards and embeds that's acceptable, and the golden test stops it drifting.
- **The icon logic lives in two languages.** The shared fixture test keeps them in step.
- **Style changes** need a basemap refetch, and show up in static output only after Mapbox's cache expires.
- **Dense areas** at national zoom (capital cities) will overlap heavily, as the live map does at that zoom. Consider drawing a smaller icon at national scale.

## 7. Open questions
- Which zoomed-in views (per electorate, per booth) are worth supporting, and where would they be used: per-booth share cards, electorate embeds?
- Should share cards show anything beyond the map, such as the election name or a booth count?
- Icon size at national zoom: match the live map, or smaller to reduce overlap?
- Confirm the roughly 1-minute minimum gap between renders per election (file 13, section 7).
