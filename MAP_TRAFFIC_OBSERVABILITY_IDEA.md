# Idea: Understand map traffic with lightweight beacons

## Goal

Understand how people use the map and how that relates to Mapbox Static Tiles
usage, without sending a separate analytics request for every tile or adding a
new analytics database.

This is an idea, not an implemented feature. In particular, it cannot recover
historical tile counts or reliably distinguish browser-cache hits from Mapbox
network requests.

## Browser summaries in Cloudflare logs

While the map is open, keep cumulative counters in the page for:

- Mapbox tile-load attempts initiated by OpenLayers.
- Map-data API call attempts initiated by the application.
- Completed map movements, with the exact event definition documented when
  implemented.

Periodically send a small request to a first-party endpoint and also send an
update when the page becomes hidden, including when a tab is closed. Put the
counts in the request's query string, so Cloudflare's existing HTTP request logs
can record them without inspecting a POST body:

```text
/map-stats?id=<page-id>&seq=3&tiles=42&map_data=3&moves=7&site=democracysausage.org&ref=example.org
```

The endpoint could return an empty response from the existing infrastructure;
it does not require a Worker or database. Ensure the request reaches
Cloudflare rather than being satisfied from the browser cache. A small POST
with the fields in the URL or a non-cached GET are possible; the endpoint
and logging behavior need to be verified before relying on them.

### Multiple updates

Generate a random, temporary ID for each page load and increment a sequence
number on each update. Send cumulative counts rather than increments:

| Page ID | Sequence | Tile attempts | Map-data calls | Movements |
| --- | ---: | ---: | ---: | ---: |
| A | 1 | 12 | 1 | 2 |
| A | 2 | 28 | 2 | 5 |
| A | 3 | 42 | 3 | 7 |

When analysing the logs, group by page ID and take the row with the highest
sequence number. Page A has **42** tile attempts, not 82. This also handles
duplicate and out-of-order deliveries. Keep the same ID if a hidden tab becomes
visible again; a new page load gets a new ID. This is a page-load identifier,
not a persistent user or browser identifier.

Send updates periodically, for example every 30-60 seconds while active, and
on `visibilitychange` when the page becomes hidden. A keepalive request can
continue after navigation, but delivery is not guaranteed. If the last update
is lost, the previous snapshot is still useful but can undercount the visit.
The first hidden update is not necessarily the end of a visit: a visitor may
return to the tab and produce further updates.

Cloudflare's logs already contain the client IP and user agent. These can help
associate a report with other requests in a time window; do not put the IP in
the URL. An IP plus browser is not a person or a unique session: users can
share IPs and IPs can change during a visit.

### Referring domains

Record only hostnames, not full URLs:

- **Site host:** the hostname of the page running the map.
- **Referring host:** the hostname from the page's `document.referrer`, when
  present. For an embedded map this may be the embedding page's host; for a
  normal navigation it is the referring page's host.

The referring host can be empty, limited by referrer policy, or supplied by
an untrusted client. It is not necessarily the same as the domain Mapbox
derives from the tile request's HTTP referrer. Send no page referrer with the
telemetry request itself, because map page URLs can contain precise positions.

### Questions this could answer

For reported page loads, we could calculate distributions of tile attempts,
map-data call attempts, and movements, and compare them by referring host,
site host, or broad browser category. We could calculate both total tile
attempts divided by total map-data calls and a per-page distribution, treating
pages with zero map-data calls separately.

These are not a census of all visitors: requests can be blocked or lost, and
direct Mapbox clients may never run our JavaScript. Counters can also be
spoofed. OpenLayers tile-load events count attempts, not every tile displayed:
in-memory reuse may not trigger a new attempt. A tile attempt may be served
from the browser cache, fail, or contact Mapbox. Likewise, an application
map-data call attempt is not necessarily a network request if caching applies.

The inspected Mapbox response did not include `Timing-Allow-Origin`, and a
browser test could not classify any of its six Mapbox resources as cached or
network. Do not treat a zero resource `transferSize` as proof of a cache hit.
Ask Mapbox whether it can expose timing for our Static Tiles responses if that
distinction is needed.

## Mapbox usage data

Mapbox's [Statistics page](https://docs.mapbox.com/accounts/guides/statistics/)
shows metered usage by product, UTC date range and active access token. For
many products, it also shows country, browser, domain and tileset breakdowns as
percentages for periods up to 31 days. Domain is derived from the request
referrer; missing values can appear as `Not set`. Usage may take up to 24
hours to appear. The page does not provide per-request logs, IP addresses,
HTTP status codes or cache outcomes.

The [Mapbox CLI usage documentation](https://docs.mapbox.com/cli/reference/usage/)
describes a **Statistics API** that can provide daily product usage for the
whole account or a specific token. It says Mapbox support must enable access
for the account and the token needs the `statistics:read` scope. The documented
CLI supports date ranges of at most 31 days and JSON output with daily figures.
The documentation does not establish that the API provides the dashboard's
country, browser, domain or tileset breakdowns; ask Mapbox before depending on
them.

There is a documentation conflict: the Statistics page guide says
programmatic access is not available, whereas the CLI guide describes the
gated API. Confirm current access, available fields, reporting lag and any
cost with Mapbox. Keep any Statistics API credential server-side, never in the
browser or a beacon URL.

If enabled, daily Static Tiles usage would give us an authoritative
**aggregate metered-usage series** to compare with the browser summaries over
aligned UTC periods. It would not join individual Mapbox requests to page IDs
or IPs, identify browser-cache hits, or tell us how much traffic is legitimate.

## Cost and privacy considerations

The existing Cloudflare Log Explorer HTTP dataset can store the summaries.
Cloudflare documents an [average HTTP log size of 1.56 kB](https://developers.cloudflare.com/observability/logs/log-explorer/pricing/)
and [Log Explorer ingestion at $1 per GB](https://developers.cloudflare.com/observability/pricing/#log-explorer-legacy).
As a rough illustration, 40,000 reporting page loads per day for 30 days at
one update each would add about 1.87 GB, or **$1.87 USD** in ingestion; three
updates per page would add about 5.62 GB, or **$5.62 USD**. These are not
traffic forecasts: actual page loads, updates, record sizes, subscription
charges and account terms may differ. Other existing log traffic is additional.

The page ID, IP address, user agent and referring hostname can be linkable
data, even without names or precise locations. Avoid sending Mapbox tile URLs,
access tokens, coordinates, full referrers or cookies; limit access and
retention according to the site's privacy requirements. Cloudflare's HTTP
logs have their own retention and access controls. Validate and rate-limit the
endpoint, and verify logging completeness and actual costs before rollout.

## References

- [Cloudflare HTTP request log fields](https://developers.cloudflare.com/logs/logpush/logpush-job/datasets/zone/http_requests/):
  `ClientRequestURI` includes the query string.
- [MDN: sending analytics when a page becomes hidden](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/sendBeacon).
- [MDN: resource transfer size and cross-origin restrictions](https://developer.mozilla.org/en-US/docs/Web/API/PerformanceResourceTiming/transferSize).
- [Mapbox Static Tiles API](https://docs.mapbox.com/api/maps/static-tiles/).
