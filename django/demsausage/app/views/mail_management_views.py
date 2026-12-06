from datetime import datetime

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from demsausage.app.models import Stalls
from demsausage.app.sausage.mailgun import (
    make_confirmation_hash,
    signatures_match,
    verify_webhook,
)
from demsausage.app.sausage.ulids import is_ulid
from demsausage.app.serializers import MailgunEventsSerializer
from demsausage.util import get_or_none


def _strip_nul(value):
    """
    Return `value` with NUL characters removed from every string in it, keys
    included. Postgres can't store NUL in text or jsonb, so a signed event
    containing one would otherwise fail with a 500.

    Example: _strip_nul({"a\x00": ["b\x00c"]}) == {"a": ["bc"]}
    """
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {_strip_nul(k): _strip_nul(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_strip_nul(v) for v in value]
    return value


def _parse_timestamp(value: object) -> int | None:
    """Read a Mailgun webhook timestamp: an integer, or a string of digits.

    Returns None for anything else (fractions, booleans, missing or junk values),
    so the webhook can reject it with a 406.

    Example: _parse_timestamp("1733411755") == 1733411755; _parse_timestamp(1.5) is None
    """
    if isinstance(value, int) and not isinstance(value, bool):
        return value

    if isinstance(value, str) and value.isascii() and value.isdigit():
        try:
            return int(value)
        except ValueError:
            # More digits than Python will convert from a string.
            return None

    return None


class MailManagementViewSet(viewsets.ViewSet):
    schema = None
    permission_classes = (AllowAny,)

    @action(detail=False, methods=["get"])
    def opt_out(self, request, format=None):
        stall_id = request.query_params.get("stall_id", None)
        token = request.query_params.get("token", None)
        signature = request.query_params.get("signature", None)

        # A8: links carry the stall's ULID; links sent before A8 carry its numeric id.
        if is_ulid(stall_id):
            stall = get_or_none(Stalls, ulid=stall_id)
        else:
            stall = get_or_none(Stalls, id=stall_id)

        if stall is None:
            raise APIException("Invalid confirmation key")

        if stall.mail_confirmed is True:
            if not signatures_match(make_confirmation_hash(stall.id, token), signature):
                raise APIException("Invalid confirmation key")
            else:
                stall.mail_confirmed = False
                stall.save()

        return Response(
            "No worries, we've removed you from our mailing list :)",
            content_type="text/html",
        )

    @action(detail=False, methods=["post"])
    def mailgun_webhook(self, request, format=None):
        """Record a Mailgun event after checking its signature.

        Returns 406 for a missing or malformed body, or a bad or stale signature.
        """
        timestamp = None
        token = None
        signature = None
        event_type = None

        # A7: read every field defensively so a malformed body gets a 406, not a 500.
        if not isinstance(request.data, dict):
            return Response({"status": 1}, status=status.HTTP_406_NOT_ACCEPTABLE)

        signature_data = request.data.get("signature", None)
        if isinstance(signature_data, dict):
            timestamp = _parse_timestamp(signature_data.get("timestamp"))
            token = signature_data.get("token")
            signature = signature_data.get("signature")

        event_data = _strip_nul(request.data.get("event-data", None))
        if isinstance(event_data, dict) and isinstance(event_data.get("event"), str):
            # Blank or whitespace-only events would fail the serializer (it trims).
            event_type = event_data["event"] if event_data["event"].strip() else None

        if (
            timestamp is None
            or token is None
            or signature is None
            or event_type is None
        ):
            return Response({"status": 1}, status=status.HTTP_406_NOT_ACCEPTABLE)

        if verify_webhook(token, timestamp, signature) is False:
            return Response({"status": 2}, status=status.HTTP_406_NOT_ACCEPTABLE)

        serializer = MailgunEventsSerializer(
            data={
                "timestamp": datetime.utcfromtimestamp(timestamp).strftime(
                    "%Y-%m-%dT%H:%M:%S"
                ),
                "event_type": event_type,
                "payload": event_data,
            }
        )

        if serializer.is_valid() is True:
            serializer.save()
            return Response({"status": "OK"})
        else:
            raise APIException(serializer.errors)
