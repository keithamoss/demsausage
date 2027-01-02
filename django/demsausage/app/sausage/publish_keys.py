"""
Every storage key the publisher writes (A14, doc 15 §4.1).

Keys have no leading slash and no bucket prefix: CloudFront's `/data/*` and
`/api/0.1/*` behaviours map straight onto them (round 158). A15, A16 and A24
fill in the files; the templates all live here.
"""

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
# Each approved stall's booth, for the stall links in emails.
STALLS = VERSION_FOLDER + "stalls.json"
STATS = VERSION_FOLDER + "stats.json"

# Map images (doc 15 §4.5, A24). The CloudFront Function (D5) sends the old
# `/api/0.1` image addresses here, so change both together.
MAP_IMAGE = "api/0.1/map_image/{election_id}.png"
CURRENT_MAP_IMAGE = "api/0.1/current_map_image.png"
