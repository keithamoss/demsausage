from django.db import DatabaseError, connection
from django.http import HttpRequest, HttpResponseNotFound, JsonResponse
from django.views.decorators.http import require_safe

from demsausage.util import make_logger

logger = make_logger(__name__)


def api_not_found(request):
    return HttpResponseNotFound()


@require_safe
def health(request: HttpRequest) -> JsonResponse:
    """Report whether Django is up and can reach the database.

    Anonymous `GET` or `HEAD` on `/api/0.1/health/`, checked by Cronitor through the
    `backend.` host (A23, round 160). The body never carries error details.

    Returns:
        200 `{"ok": true}` if `SELECT 1` succeeds, otherwise 503 `{"ok": false}`.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"ok": False}, status=503)

    return JsonResponse({"ok": True})
