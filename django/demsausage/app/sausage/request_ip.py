import ipaddress

from django.http import HttpRequest


def get_client_ip(request: HttpRequest) -> str | None:
    """Return the visitor's IP address for a request, or None if there isn't a valid one.

    nginx resolves the visitor IP from Cloudflare's `CF-Connecting-IP` header (only for
    requests from Cloudflare's ranges, see `cloudflare_real_ip.conf`) and passes it to
    Django as `X-Real-IP` (`django_proxy.conf`). We read only that one value, so the
    number of proxy hops in `X-Forwarded-For` doesn't matter and a client can't spoof it.

    Never raises.

    Example: a request with `X-Real-IP: 2001:db8::1` returns "2001:db8::1".
    """
    value = request.META.get("HTTP_X_REAL_IP", "").strip()
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None
