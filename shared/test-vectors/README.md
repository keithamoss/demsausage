# Shared test vectors

Cases that Django (pytest) and the public site (Vitest) both run, so they agree.

`election_open.json` pins the "open" rule (doc 15 §5.3, A26): an election is open until the end of polling day in its state's time zone. Each case is:

- `polling_day`: the polling date, `YYYY-MM-DD` (as `elections.json` publishes it);
- `jurisdiction`: the election's jurisdiction (`nsw`, `vic`, ..., `aus` for federal);
- `state`: the booth's or unofficial stall's state, or `null`. Only federal elections use it; an unknown or missing state means Perth;
- `now`: the time to check, in UTC;
- `open`: whether submissions and edits are accepted at `now`.

`published/` holds the files Django publishes for the small synthetic fixture's NSW election (A15, doc 15 §4.1): `data/elections.json`, `data/upcoming_elections.json`, and the version folder's `points.json`, `stalls.json` and `cards/{cf}.json`. They're stored here uncompressed; the published version-folder files are brotli. Django's golden-file test (`django/tests/test_publish_points_cards.py`) compares a publish with them byte for byte, and rewrites them when run with `UPDATE_PUBLISHED_GOLDEN_FILES=1`.

`nearby.json` pins nearby search (doc 20 B6): Django's `polling_places/nearby/` results for a few points, computed over election 1 of the A21 synthetic fixture (`synthetic_small`). The public site's `findNearbyFeatures()` must return the same booths, with distances within 0.5%: Django measures on the Earth's slightly squashed shape, and the site on a sphere. Booths that close to each other can swap places. It has:

- `points`: the election's active booths, as `[id, lon, lat]`;
- `cases`: each with a `name`, the search point's `lon` and `lat`, and Django's `results`, nearest first, each an `id` and its `distance_km` (rounded to 2 places, as Django returns it).

Only Vitest reads this file: it's Django's output from a one-off run, since the fixture isn't on this branch yet. To regenerate, load the fixture's elections, booths and noms into a test database and call the endpoint for each case with `election_id=1`.
