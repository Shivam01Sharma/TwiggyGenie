"""OAuth for /mcp, so that an assistant can connect with only our address.

Follows the MCP authorization specification of 2026-07-28. This server is both the resource
server and the authorization server. The protocol itself (parsing, PKCE, error bodies) is the
official SDK's; what it stores and decides is in services/oauth.py. All of it answers 404 until
PUBLIC_URL and WEB_URL are set.
"""

from collections.abc import Awaitable, Callable

from mcp.server.auth.handlers.metadata import MetadataHandler, ProtectedResourceMetadataHandler
from mcp.server.auth.routes import cors_middleware
from mcp.shared.auth import OAuthMetadata, ProtectedResourceMetadata
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from app.config import get_settings

SCOPE = "orders"
# offline_access is how some clients ask for a refresh token. Every connection gets one.
SCOPES = [SCOPE, "offline_access"]
RESOURCE_METADATA = "/.well-known/oauth-protected-resource"

Handler = Callable[[Request], Awaitable[Response]]


def challenge(request: Request) -> str:
    """The WWW-Authenticate value that tells a client where to start."""
    settings = get_settings()
    if not settings.oauth_on:
        return "Bearer"
    # RFC 6750: no error when no token was sent.
    error = 'error="invalid_token", ' if request.headers.get("authorization") else ""
    where = f"{settings.public_url}{RESOURCE_METADATA}/mcp"
    return f'Bearer {error}resource_metadata="{where}", scope="{SCOPE}"'


async def resource_metadata(request: Request) -> Response:
    settings = get_settings()
    metadata = ProtectedResourceMetadata(
        resource=settings.mcp_url,
        authorization_servers=[settings.public_url],
        scopes_supported=[SCOPE],
        resource_name="Twiggy Genie",
    )
    return await ProtectedResourceMetadataHandler(metadata).handle(request)


async def server_metadata(request: Request) -> Response:
    url = get_settings().public_url
    metadata = OAuthMetadata(
        issuer=url,
        authorization_endpoint=f"{url}/authorize",
        token_endpoint=f"{url}/token",
        scopes_supported=SCOPES,
        response_types_supported=["code"],
        grant_types_supported=["authorization_code", "refresh_token"],
        token_endpoint_auth_methods_supported=["none"],
        code_challenge_methods_supported=["S256"],
        authorization_response_iss_parameter_supported=True,
    )
    return await MetadataHandler(metadata).handle(request)


def _route(path: str, handler: Handler, method: str, cors: bool = True) -> Route:
    async def only_if_on(request: Request) -> Response:
        if not get_settings().oauth_on:
            raise HTTPException(404)
        return await handler(request)

    methods = [method, "OPTIONS"] if cors else [method]
    return Route(
        path, cors_middleware(only_if_on, methods) if cors else only_if_on, methods=methods
    )


ROUTES = [
    # With the path of /mcp as RFC 9728 builds it, and at the root for clients that look there.
    _route(f"{RESOURCE_METADATA}/mcp", resource_metadata, "GET"),
    _route(RESOURCE_METADATA, resource_metadata, "GET"),
    _route("/.well-known/oauth-authorization-server", server_metadata, "GET"),
]
