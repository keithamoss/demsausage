"""Run with: python -m unittest discover -s ops_dashboard"""

import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from generate_dashboard import render_html


def render(publishing):
    """Render the page with only the publishing data filled in."""
    skipped = {"skipped": "test"}
    services = ("cloudflare", "digitalocean", "aws", "mailgun", "sentry")
    return render_html(
        {
            "fetched_at": "now",
            "fetched_at_epoch": 0,
            **{service: skipped for service in services},
            "database": {"postgres": skipped, "redis": skipped, "rq": skipped},
            "publishing": publishing,
            "status_feeds": {},
        }
    )


class PublishingCardTests(unittest.TestCase):
    @patch.dict(os.environ, {"DASHBOARD_TZ": "Australia/Perth"})
    def test_up_to_date(self):
        page = render(
            {
                "total": 3,
                "last_published_at": datetime(2027, 3, 27, tzinfo=timezone.utc),
                "unfinished": [],
            }
        )

        self.assertIn("all 3 elections up to date", page)
        self.assertIn("Last publish: 27 Mar 08:00:00 AWST", page)

    def test_unfinished_turns_red_after_five_minutes(self):
        for waiting, colour, label in (
            (20, "bg-yellow-lt", "unfinished for 20s"),
            (300, "bg-red-lt", "unfinished for 5m 00s"),
            (None, "bg-red-lt", "never published"),
        ):
            with self.subTest(waiting=waiting):
                page = render(
                    {
                        "total": 1,
                        "last_published_at": None,
                        "unfinished": [
                            {"name": "NSW", "waiting_seconds": waiting, "error": "<oops>"}
                        ],
                    }
                )

                self.assertIn(f'<span class="badge {colour}">{label}</span>', page)
                self.assertIn("&lt;oops&gt;", page)
                self.assertNotIn("up to date", page)


if __name__ == "__main__":
    unittest.main()
