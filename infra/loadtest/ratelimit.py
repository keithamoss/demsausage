"""Rate-limit check (D10): a small burst through Cloudflare, over the rule's threshold.

The rule (D6, `infra/cloudflare/main.tf`) allows 5 submissions per 10 seconds
per IP, then answers 429 for 10 seconds. One user sending 2 a second for 30
seconds should see some allowed and most blocked. A 429 with the rule's JSON
body counts as a success here; the counts are printed at the end.

    locust -f ratelimit.py --headless -u 1 -r 1 -t 30s \
        --host https://staging-backend.democracysausage.org

The allowed submissions are real stalls; delete them with the clean-up step.
"""

from collections import Counter

from common import env, polling_place_ids, stall_payload
from locust import HttpUser, constant_throughput, events, task

ELECTION_ID = int(env("LOADTEST_ELECTION_ID"))
POLLING_PLACES = polling_place_ids()

outcomes: Counter = Counter()


# The rule's response body, as set in infra/cloudflare/main.tf.
RULE_BODY = {
    "error": "Too many requests. Please wait a few seconds and try again, "
    "or email help@democracysausage.org."
}


def is_rule_block(response) -> bool:
    """Whether a 429 is the rule's block: exactly the rule's JSON body."""
    try:
        return response.json() == RULE_BODY
    except ValueError:
        return False


class BurstSubmitter(HttpUser):
    """Posts synthetic stalls faster than the rule allows."""

    wait_time = constant_throughput(2)

    @task
    def submit_stall(self) -> None:
        with self.client.post(
            "/api/0.1/stalls/",
            json=stall_payload(ELECTION_ID, POLLING_PLACES),
            name="POST /api/0.1/stalls/ (burst)",
            catch_response=True,
        ) as response:
            if response.status_code == 201:
                outcomes["allowed (201)"] += 1
                response.success()
            elif response.status_code == 429 and is_rule_block(response):
                outcomes["blocked (429)"] += 1
                response.success()
            else:
                outcomes[f"other ({response.status_code})"] += 1
                response.failure(f"Unexpected {response.status_code}")


@events.test_stop.add_listener
def report_outcomes(**kwargs) -> None:
    """Print how many submissions the rule let through and how many it blocked."""
    print("Rate-limit check:", dict(outcomes))
