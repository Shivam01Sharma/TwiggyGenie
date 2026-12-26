"""OAuth for /mcp, so that an assistant can connect with only our address.

Follows the MCP authorization specification of 2026-07-28. This server is both the resource
server and the authorization server. The protocol itself (parsing, PKCE, error bodies) is the
official SDK's; what it stores and decides is in services/oauth.py. All of it answers 404 until
PUBLIC_URL and WEB_URL are set.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from anyio.to_thread import run_sync
from mcp.server.auth.handlers.metadata import MetadataHandler, ProtectedResourceMetadataHandler
from mcp.server.auth.handlers.register import RegistrationHandler
from mcp.server.auth.provider import RegistrationError
from mcp.server.auth.routes import cors_middleware
from mcp.server.auth.settings import ClientRegistrationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthMetadata, ProtectedResourceMetadata
from pydantic import AnyUrl
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from app.client_ip import client_ip
from app.config import get_settings
from app.db import get_sessionmaker
from app.services import oauth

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
        registration_endpoint=f"{url}/register",
        scopes_supported=SCOPES,
        response_types_supported=["code"],
        grant_types_supported=["authorization_code", "refresh_token"],
        token_endpoint_auth_methods_supported=["none"],
        code_challenge_methods_supported=["S256"],
        authorization_response_iss_parameter_supported=True,
    )
    return await MetadataHandler(metadata).handle(request)


class Provider:
    """What the SDK's handlers ask of us, answered by services/oauth.py in a worker thread."""

    async def _run[T](self, work: Callable[..., T], *args: Any) -> T:
        def with_db() -> T:
            with get_sessionmaker()() as db:
                return work(db, *args)

        return await run_sync(with_db)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        """RFC 7591 lets us change what the app asked for; the answer tells it so.

        No app gets a secret, addresses that we would never send a code to are left out, and
        every scope we have is allowed.
        """
        uris = [str(uri) for uri in client_info.redirect_uris or []]
        allowed = [uri for uri in dict.fromkeys(uris) if oauth.redirect_allowed(uri)]
        if not allowed or len(allowed) > oauth.MAX_REDIRECT_URIS:
            raise RegistrationError(
                "invalid_redirect_uri",
                "redirect_uris must be https, or http on localhost, without a fragment",
            )
        client_info.redirect_uris = [AnyUrl(uri) for uri in allowed]
        client_info.client_name = oauth.clean_name(client_info.client_name)
        client_info.token_endpoint_auth_method = "none"
        client_info.client_secret = client_info.client_secret_expires_at = None
        client_info.scope = " ".join(SCOPES)
        await self._run(
            oauth.register_client, client_info.client_id, client_info.client_name, allowed
        )


_provider = Provider()


async def register(request: Request) -> Response:
    if wait := oauth.check_client_limit(client_ip(request)):
        body = {"error": "too_many_requests", "error_description": f"Try again in {wait} seconds."}
        return JSONResponse(body, 429, {"Retry-After": str(wait)})
    return await RegistrationHandler(_provider, ClientRegistrationOptions(enabled=True)).handle(
        request
    )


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
    _route("/register", register, "POST"),
]
