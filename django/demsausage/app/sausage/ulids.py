"""ULIDs: the public stall id (A8, doc 15 §6.4, round 66).

A ULID is 26 characters of Crockford base32: a 48-bit millisecond timestamp
then 80 random bits. ULIDs sort by time as plain strings. Written here with
`secrets` rather than adding the `python-ulid` dependency (AGENTS.md).
"""

import re
import secrets
from datetime import datetime, timezone

# Crockford base32: no I, L, O or U. In ASCII order, so strings sort like the numbers.
CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

ULID_PATTERN = re.compile(r"[0-7][0-9A-HJKMNP-TV-Z]{25}")


def encode_ulid(value: int) -> str:
    """Encode a 128-bit number as a 26-character ULID string.

    Example: encode_ulid(0) == "00000000000000000000000000"
    """
    if not 0 <= value < 2**128:
        raise ValueError("A ULID is a 128-bit number")

    chars = []
    for _ in range(26):
        value, remainder = divmod(value, 32)
        chars.append(CROCKFORD_ALPHABET[remainder])
    return "".join(reversed(chars))


def ulid_as_int(ulid: str) -> int:
    """Decode a ULID string back to its 128-bit number (the reverse of encode_ulid)."""
    value = 0
    for char in ulid:
        value = value * 32 + CROCKFORD_ALPHABET.index(char)
    return value


def new_ulid(when: datetime | None = None) -> str:
    """Return a new ULID for `when` (default now), with 80 random bits.

    Args:
        when: a timezone-aware time to put in the ULID; the backfill passes a
            stall's `reported_timestamp` so ULIDs keep the stalls' order.

    Returns:
        A 26-character ULID, such as "01JF8Z3Q4M5N6P7R8S9T0V1W2X".
    """
    if when is None:
        when = datetime.now(timezone.utc)

    milliseconds = int(when.timestamp() * 1000)
    return encode_ulid((milliseconds << 80) | secrets.randbits(80))


def is_ulid(value: object) -> bool:
    """True if `value` is a ULID string in canonical (upper case) form.

    Used to tell a ULID in a link from an older link's numeric stall id.

    Example: is_ulid("01JF8Z3Q4M5N6P7R8S9T0V1W2X") is True; is_ulid("123") and is_ulid(None) are False
    """
    return isinstance(value, str) and ULID_PATTERN.fullmatch(value) is not None
