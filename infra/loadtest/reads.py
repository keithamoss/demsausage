"""Read scenario (D10): a burst against `staging.` through Cloudflare and Access.

Each user loads the site, the `/data/elections.json` manifest, and the data
files the manifest links to (points, cards, stats), the way the public site
does. The Access service token's headers come from the environment, never
from this file; Access answers with a `CF_Authorization` cookie, which the
session keeps.

    locust -f reads.py --headless -u 200 -r 20 -t 5m \
        --host https://staging.democracysausage.org
"""

import random
import re
from urllib.parse import urlparse

from common import env
from locust import HttpUser, between, task

ACCESS_HEADERS = {
    "CF-Access-Client-Id": env("CF_ACCESS_CLIENT_ID"),
    "CF-Access-Client-Secret": env("CF_ACCESS_CLIENT_SECRET"),
}


def data_paths(value: object) -> list[str]:
    """Find every `/data/...` path in the manifest, whatever its field names.

    Args:
        value: the parsed `elections.json`, or any part of it.

    Returns:
        The paths, e.g. `["/data/58/v143-20270116093012/points.json"]`.
        Absolute URLs are reduced to their path.
    """
    if isinstance(value, dict):
        return [path for item in value.values() for path in data_paths(item)]
    if isinstance(value, list):
        return [path for item in value for path in data_paths(item)]
    if isinstance(value, str) and "/data/" in value:
        return [urlparse(value).path]
    return []


def stats_name(path: str) -> str:
    """Group data files by name in Locust's stats, across elections and versions."""
    return re.sub(r"^/data/\d+/[^/]+/", "/data/[election]/[version]/", path)


class SiteVisitor(HttpUser):
    """Loads the site and its published data, like a browser on the map page."""

    wait_time = between(1, 5)

    def on_start(self) -> None:
        self.client.headers.update(ACCESS_HEADERS)
        manifest = self.client.get("/data/elections.json").json()
        self.paths = data_paths(manifest)

        # Test elections are never published (doc 15 §4.1), so an empty list
        # means staging has nothing to read; stop rather than report empty runs.
        if not self.paths:
            raise RuntimeError("elections.json links no /data/ files to read")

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
