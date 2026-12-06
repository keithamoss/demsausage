"""Read scenario (D10): a burst against `staging.` through Cloudflare and Access.

Each user loads the site, the `/data/elections.json` manifest, and each
election's points file and card files, the way the public site does. The
Access service token's headers come from the environment, never from this
file; Access answers with a `CF_Authorization` cookie, which the session
keeps.

    locust -f reads.py --headless -u 200 -r 20 -t 5m \
        --host https://staging.democracysausage.org
"""

import random
import re

from common import env
from locust import HttpUser, between, task

ACCESS_HEADERS = {
    "CF-Access-Client-Id": env("CF_ACCESS_CLIENT_ID"),
    "CF-Access-Client-Secret": env("CF_ACCESS_CLIENT_SECRET"),
}


def card_paths(cards_folder: str, points: dict) -> list[str]:
    """List an election's card files, the way the site finds them (B1).

    Args:
        cards_folder: the manifest's `files.cards`, ending in `/`.
        points: the election's points file, a FeatureCollection whose booths
            carry their card file key in `properties.cf` (A15).

    Returns:
        One path per card file, e.g. `["/data/58/v143-20270116093012/cards/3.json"]`.
    """
    keys = {feature["properties"]["cf"] for feature in points["features"]}
    return [f"{cards_folder}{key}.json" for key in sorted(keys)]


def stats_name(path: str) -> str:
    """Group data files in Locust's stats, across elections, versions and cards."""
    path = re.sub(r"^/data/\d+/[^/]+/", "/data/[election]/[version]/", path)
    return re.sub(r"/cards/[^/]+\.json$", "/cards/[cf].json", path)


class SiteVisitor(HttpUser):
    """Loads the site and its published data, like a browser on the map page."""

    wait_time = between(1, 5)

    def on_start(self) -> None:
        self.client.headers.update(ACCESS_HEADERS)
        manifest = self.client.get("/data/elections.json").json()

        # Each election's points file, then the card files its booths name.
        self.paths = []
        for election in manifest:
            points_path = election["files"]["points"]
            points = self.client.get(points_path, name=stats_name(points_path)).json()
            self.paths.append(points_path)
            self.paths += card_paths(election["files"]["cards"], points)

        # Test elections are never published (doc 15 §4.1), so an empty list
        # means staging has nothing to read; stop rather than report empty runs.
        if not self.paths:
            raise RuntimeError("elections.json lists no published elections")

    @task(1)
    def site(self) -> None:
        self.client.get("/", name="/")

    @task(3)
    def manifest(self) -> None:
        self.client.get("/data/elections.json")

    @task(6)
    def data_file(self) -> None:
        path = random.choice(self.paths)
        self.client.get(path, name=stats_name(path))
