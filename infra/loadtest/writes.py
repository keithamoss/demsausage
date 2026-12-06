"""Write scenario (D10): about 200 stall submissions a minute to an `is_test` election.

Run it from the Pi's own network straight to its nginx, not through Cloudflare,
so the rate-limit rule (5 per 10 seconds per IP) doesn't block it. Each user
submits one stall every 3 seconds, so `-u 10` gives 200 a minute.

    locust -f writes.py --headless -u 10 -r 2 -t 10m \
        --host https://staging-backend.democracysausage.org

See README.md for the environment variables and the host-file entry.
"""

import os

from common import env, polling_place_ids, stall_payload
from locust import HttpUser, constant_throughput, task

ELECTION_ID = int(env("LOADTEST_ELECTION_ID"))
POLLING_PLACES = polling_place_ids()


class StallSubmitter(HttpUser):
    """Posts synthetic stalls the way the public site's forms do."""

    wait_time = constant_throughput(1 / 3)

    def on_start(self) -> None:
        # Locust turns off trust_env, so requests won't read REQUESTS_CA_BUNDLE
        # itself. Use it to trust the Pi's origin certificate; verify as normal
        # when it isn't set.
        self.client.verify = os.environ.get("REQUESTS_CA_BUNDLE") or True

    @task
    def submit_stall(self) -> None:
        with self.client.post(
            "/api/0.1/stalls/",
            json=stall_payload(ELECTION_ID, POLLING_PLACES),
            name="POST /api/0.1/stalls/",
            catch_response=True,
        ) as response:
            # Only a 201 means a stall was created; a redirect to a 200 page isn't.
            if response.status_code != 201:
                response.failure(f"Expected 201, got {response.status_code}")
