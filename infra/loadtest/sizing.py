"""Sizing scenario (D11): D10's stall submissions against the load test clone.

After the switchover the site's reads come from S3 through CloudFront, so on
polling day the VM's load is the write path plus publishing and screenshots.
This file runs D10's `StallSubmitter` (one submission every 3 seconds per user;
`-u 10` is round 81's 200 a minute) against the clone's federal fixture
election. The publishes and back-to-back screenshots run on the VM itself, from
`pressure.sh` (infra/loadtest-clone/README.md).

    locust -f sizing.py --headless -u 20 -r 10 -t 20m --host http://<clone>

The Load test clone workflow runs it; there's nothing to set by hand.
"""

import os

# A21's synthetic_federal fixture: election 1, with active polling places 1 to
# 6,966. Set before importing writes.py, which reads them at import.
os.environ.setdefault("LOADTEST_ELECTION_ID", "1")
os.environ.setdefault(
    "LOADTEST_POLLING_PLACE_IDS", ",".join(str(i) for i in range(1, 6967))
)

# Locust runs every user class in this file.
from writes import StallSubmitter  # noqa: F401
