"""Synthetic stall submissions for the write scenarios (D10).

Every payload matches what the public site's forms post to `/api/0.1/stalls/`
(the field allow-lists in `StallsOwnerSubmissionSerializer` and
`StallsTipOffSubmissionSerializer`, A4). All text is made up, in the style of
A21's synthetic data; there are no real names or emails. Emails use the
reserved `example.com` domain, and staging's allowlist (A10) skips sending to
them.
"""

import os
import random
import uuid

# The clean-up command (`delete_loadtest_stalls`) deletes stalls by this prefix.
LOADTEST_EMAIL_PREFIX = "loadtest-"

STALL_GROUPS = ["P&C", "Scouts", "Rotary Club", "Netball Club", "Fire Brigade"]
STALL_NAME_SUFFIXES = ["Sausage Sizzle", "Cake Stall", "Fundraiser"]
DESCRIPTIONS = [
    "Sausages, onions and bread from 8am until we sell out.",
    "Homemade slices, cupcakes and lemon tarts on the cake table.",
    "Vegetarian sausages too, cooked on a separate plate.",
]
OPENING_HOURS = ["8am-2pm", "From 8am", "9am until sold out"]
TIPOFF_SOURCES = ["in-person", "online", "newsletter"]

# Greater Sydney, for elections without polling places loaded.
SYDNEY_BBOX = (150.6, -34.2, 151.3, -33.6)


def env(name: str) -> str:
    """Return a required environment variable, or stop with a clear message."""
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Set {name} (see infra/loadtest/README.md)")
    return value


def polling_place_ids() -> list[int]:
    """The polling place ids from `LOADTEST_POLLING_PLACE_IDS` (comma-separated).

    Empty when it isn't set, for an election without polling places loaded.
    """
    raw = os.environ.get("LOADTEST_POLLING_PLACE_IDS", "")
    return [int(i) for i in raw.split(",") if i.strip()]


def stall_payload(election_id: int, polling_places: list[int]) -> dict:
    """Build one synthetic submission: three owner stalls to one tip-off.

    Args:
        election_id: the `is_test` election to submit to.
        polling_places: polling place ids to pick from. When empty, the stall
            carries `location_info` instead, as the form does for an election
            without polling places loaded.

    Returns:
        The JSON body for `POST /api/0.1/stalls/`.
    """
    number = random.randint(1, 999)
    payload: dict = {
        "election": election_id,
        "email": f"{LOADTEST_EMAIL_PREFIX}{uuid.uuid4().hex}@example.com",
    }

    if random.random() < 0.75:
        payload |= {
            "submitter_type": "owner",
            "name": f"Testville {random.choice(STALL_GROUPS)} {random.choice(STALL_NAME_SUFFIXES)}",
            "description": random.choice(DESCRIPTIONS),
            "opening_hours": random.choice(OPENING_HOURS),
            "website": "",
            "noms": {"bbq": True, "cake": random.random() < 0.5},
        }
    else:
        payload |= {
            "submitter_type": "tipoff",
            "noms": {"bbq": True},
            "tipoff_source": random.choice(TIPOFF_SOURCES),
            "tipoff_source_other": "",
        }

    if polling_places:
        payload["polling_place"] = random.choice(polling_places)
    else:
        lon = random.uniform(SYDNEY_BBOX[0], SYDNEY_BBOX[2])
        lat = random.uniform(SYDNEY_BBOX[1], SYDNEY_BBOX[3])
        payload["location_info"] = {
            "name": f"Testville Public School {number}",
            "address": f"{number} Test St, Testville NSW 2000",
            "state": "NSW",
            "geom": {"type": "Point", "coordinates": [lon, lat]},
        }

    return payload
