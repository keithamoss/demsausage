"""CORS for the public site's writes to the `backend.` host (A23).

The public site's origins are allowed cross-origin only on the public write paths, and never
with credentials, so a request from the public site can't carry an admin session. Admin origins
keep the global CORS and CSRF settings.
"""

import re

from corsheaders.middleware import CorsMiddleware
from django.conf import settings
from django.http import HttpRequest, HttpResponseBase

# Stall submission, the owner's edit link (read, then update_and_resubmit) and email opt-out.
PUBLIC_WRITE_PATHS = re.compile(
    r"^/api/0\.1/(stalls/(\d+/(update_and_resubmit/)?)?|mail/opt_out/)$"
)


def is_public_site_origin(request: HttpRequest) -> bool:
    """True if the request's `Origin` is one of `settings.PUBLIC_SITE_ORIGINS`."""
    return request.headers.get("origin") in settings.PUBLIC_SITE_ORIGINS


def allow_public_site_origin(sender, request: HttpRequest, **kwargs) -> bool:
    """`check_request_enabled` handler: allow the public site's origin on the public write paths.

    Example: an `Origin: https://democracysausage.org` preflight for `POST /api/0.1/stalls/` is
    allowed; the same origin on `/api/0.1/stalls/pending/` is not.
    """
    return is_public_site_origin(request) and bool(
        PUBLIC_WRITE_PATHS.match(request.path_info)
    )


class PublicSiteCorsMiddleware(CorsMiddleware):
    """corsheaders' middleware, minus `Access-Control-Allow-Credentials` for the public site.

    `CORS_ALLOW_CREDENTIALS` is global in corsheaders, so it's removed here for the public
    site's origins and kept for the admin ones.
    """

    def add_response_headers(
        self, request: HttpRequest, response: HttpResponseBase
    ) -> HttpResponseBase:
        response = super().add_response_headers(request, response)
        if is_public_site_origin(request):
            response.headers.pop("Access-Control-Allow-Credentials", None)
        return response
