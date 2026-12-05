"""
Every storage key the publisher writes (A14, doc 15 §4.1).

Keys have no leading slash and no bucket prefix: CloudFront's `/data/*` and
`/api/0.1/*` behaviours map straight onto them (round 158). A15, A16 and A24
fill in the files; the templates all live here so the CloudFront Function's
route table (`infra/cloudfront-function/publish_keys.json`) is built from one
place.

This module has no Django imports, so it can be run on its own to rewrite the
JSON file after a change:

    python django/demsausage/app/sausage/publish_keys.py
"""

import json
import os

# The site's files (doc 15 §4.1).
ELECTIONS = "data/elections.json"
UPCOMING = "data/upcoming_elections.json"
ELECTION_FOLDER = "data/{election_id}/"
# v{n}-{yyyymmddHHMMSS}: version number and UTC publish time (round 158).
VERSION_FOLDER = ELECTION_FOLDER + "v{version}-{timestamp}/"
VERSION_FOLDER_TIMESTAMP_FORMAT = "%Y%m%d%H%M%S"
POINTS = VERSION_FOLDER + "points.json"
CARDS_FOLDER = VERSION_FOLDER + "cards/"
# `cf` is the card file key a booth carries in the points file (A15).
CARDS = CARDS_FOLDER + "{cf}.json"
STATS = VERSION_FOLDER + "stats.json"

# The /api/0.1 compatibility copies (doc 15 §4.3).
COMPAT_MAP = "api/0.1/map/{election_id}.json"
COMPAT_EXPORT = "api/0.1/export/{election_id}.json"
COMPAT_ELECTIONS_PUBLIC = "api/0.1/elections/public.json"
COMPAT_ELECTIONS_UPCOMING = "api/0.1/elections/upcoming.json"
COMPAT_STATS = "api/0.1/elections/{election_id}/stats.json"

# Map images (doc 15 §4.5, A24).
MAP_IMAGE = "api/0.1/map_image/{election_id}.png"
CURRENT_MAP_IMAGE = "api/0.1/current_map_image.png"

# The per-election keys outside the election's data folder, deleted when an
# election is hidden or marked a test (round 161).
ELECTION_COMPAT_KEYS = (COMPAT_MAP, COMPAT_EXPORT, COMPAT_STATS, MAP_IMAGE)

# Compat route -> key, for the CloudFront Function (D5). The first matching
# route wins. `query` names the query parameter holding the election id;
# `{election_id}` in a path is a path segment.
COMPAT_ROUTES = [
    {"path": "/api/0.1/map/", "query": "election_id", "key": COMPAT_MAP},
    {"path": "/api/0.1/export/", "query": "election_id", "key": COMPAT_EXPORT},
    {"path": "/api/0.1/elections/public/", "key": COMPAT_ELECTIONS_PUBLIC},
    {"path": "/api/0.1/elections/upcoming/", "key": COMPAT_ELECTIONS_UPCOMING},
    {"path": "/api/0.1/elections/{election_id}/stats/", "key": COMPAT_STATS},
    {"path": "/api/0.1/map_image/{election_id}/", "key": MAP_IMAGE},
    {"path": "/api/0.1/map_image/", "query": "election_id", "key": MAP_IMAGE},
    {"path": "/api/0.1/map_image/", "key": CURRENT_MAP_IMAGE},
    {"path": "/api/0.1/current_map_image/", "key": CURRENT_MAP_IMAGE},
]

PUBLISH_KEYS_JSON_PATH = os.path.join(
    os.path.dirname(__file__),
    "..",
    "..",
    "..",
    "..",
    "infra",
    "cloudfront-function",
    "publish_keys.json",
)


def compat_routes_json() -> str:
    """
    Return the compat route table as the text of `publish_keys.json`.

    Example:
        >>> json.loads(compat_routes_json())["routes"][0]["key"]
        'api/0.1/map/{election_id}.json'
    """
    return json.dumps({"routes": COMPAT_ROUTES}, indent=2) + "\n"


if __name__ == "__main__":
    with open(PUBLISH_KEYS_JSON_PATH, "w") as f:
        f.write(compat_routes_json())
    print(f"Wrote {os.path.normpath(PUBLISH_KEYS_JSON_PATH)}")
