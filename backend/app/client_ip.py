"""The visitor's IP address, for rate limits only.

X-Forwarded-For is never read: clients can write anything into it. Two sources are trusted, and
only when they are configured: the web app (it proves itself with a shared secret, because all its
visitors arrive from the web server's own address), and a header that the host itself overwrites.
"""

import ipaddress
import secrets

from starlette.requests import Request

from app.config import get_settings

SECRET_HEADER = "x-web-proxy-secret"
WEB_IP_HEADER = "x-web-client-ip"


def _parse(value: str | None) -> str | None:
    try:
        address = ipaddress.ip_address((value or "").strip())
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        # One IPv6 customer owns a whole /64, so single addresses would be free to rotate.
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


def client_ip(request: Request) -> str:
    settings = get_settings()
    secret = settings.web_proxy_secret.get_secret_value()
    given = request.headers.get(SECRET_HEADER, "")
    if secret and secrets.compare_digest(given.encode(), secret.encode()):
        if ip := _parse(request.headers.get(WEB_IP_HEADER)):
            return ip
    if settings.client_ip_header:
        if ip := _parse(request.headers.get(settings.client_ip_header)):
            return ip
    host = request.client.host if request.client else None
    return _parse(host) or host or "unknown"
