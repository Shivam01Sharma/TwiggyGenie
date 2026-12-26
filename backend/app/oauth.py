"""OAuth for /mcp, so that an assistant can connect with only our address.

Follows the MCP authorization specification of 2026-07-28. This server is both the resource
server and the authorization server. The protocol itself (parsing, PKCE, error bodies) is the
official SDK's; what it stores and decides is in services/oauth.py. All of it answers 404 until
PUBLIC_URL and WEB_URL are set.
"""

import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any

from anyio.to_thread import run_sync
from mcp.server.auth.handlers.authorize import AuthorizationHandler
from mcp.server.auth.handlers.metadata import MetadataHandler, ProtectedResourceMetadataHandler
from mcp.server.auth.handlers.register import RegistrationHandler
from mcp.server.auth.handlers.revoke import RevocationHandler
from mcp.server.auth.handlers.token import TokenHandler
from mcp.server.auth.middleware.client_auth import ClientAuthenticator
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
)
from mcp.server.auth.routes import cors_middleware
from mcp.server.auth.settings import ClientRegistrationOptions
from mcp.shared.auth import (
    InvalidRedirectUriError,
    OAuthClientInformationFull,
    OAuthMetadata,
    OAuthToken,
    ProtectedResourceMetadata,
)
from pydantic import AnyUrl
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from app.client_ip import client_ip
from app.config import get_settings
from app.db import get_sessionmaker
from app.services import oauth
from app.services.rate_limit import oauth_request_by_ip

SCOPE = "orders"
# offline_access is how some clients ask for a refresh token. Every connection gets one.
SCOPES = [SCOPE, "offline_access"]
RESOURCE_METADATA = "/.well-known/oauth-protected-resource"
MAX_STATE = 4096
NO_STORE = {"Cache-Control": "no-store"}
logger = logging.getLogger(__name__)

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
        revocation_endpoint=f"{url}/revoke",
        revocation_endpoint_auth_methods_supported=["none"],
        scopes_supported=SCOPES,
        response_types_supported=["code"],
        grant_types_supported=["authorization_code", "refresh_token"],
        token_endpoint_auth_methods_supported=["none"],
        code_challenge_methods_supported=["S256"],
        authorization_response_iss_parameter_supported=True,
    )
    return await MetadataHandler(metadata).handle(request)


class RegisteredApp(OAuthClientInformationFull):
    def validate_redirect_uri(self, redirect_uri: AnyUrl | None) -> AnyUrl:
        """Exactly a registered address. Only the port of a local app may differ."""
        try:
            return super().validate_redirect_uri(redirect_uri)
        except InvalidRedirectUriError:
            known = self.redirect_uris or []
            if redirect_uri and any(oauth.same_but_port(str(redirect_uri), str(u)) for u in known):
                return redirect_uri
            raise


def _is_ours(resource: object) -> bool:
    """RFC 8707. Clients from before that rule send nothing, and can only mean this server."""
    return not resource or str(resource).rstrip("/") == get_settings().mcp_url


def _approval_page(key: str, value: str) -> str:
    return f"{get_settings().web_url}/authorize?{key}={value}"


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

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        row = await self._run(oauth.get_client, client_id)
        return row and RegisteredApp(
            client_id=row.id,
            client_name=row.name,
            redirect_uris=[AnyUrl(uri) for uri in row.redirect_uris],
            token_endpoint_auth_method="none",
            scope=" ".join(SCOPES),
        )

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        """Nothing is decided here: the browser goes on to our approval page."""
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", params.code_challenge):
            raise AuthorizeError("invalid_request", "code_challenge must be an S256 hash")
        if len(params.state or "") > MAX_STATE:
            raise AuthorizeError("invalid_request", "state is too long")
        if not _is_ours(params.resource):
            raise AuthorizeError("invalid_target", "Unknown resource")
        request_id = await self._run(
            oauth.start_request,
            client.client_id,
            str(params.redirect_uri),
            params.redirect_uri_provided_explicitly,
            params.state,
            params.code_challenge,
        )
        return _approval_page("request", request_id)

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        row = await self._run(oauth.find_code, client.client_id, authorization_code)
        return row and AuthorizationCode(
            code=authorization_code,
            scopes=SCOPES,
            expires_at=row.expires_at.timestamp(),
            client_id=row.client_id,
            code_challenge=row.code_challenge,
            redirect_uri=AnyUrl(row.redirect_uri),
            redirect_uri_provided_explicitly=row.redirect_uri_given,
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        tokens = await self._run(oauth.use_code, client.client_id, authorization_code.code)
        return _token_answer(tokens, "authorization code was already used")

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        found = await self._run(oauth.find_token, "refresh", refresh_token)
        # Whether it was used is decided together with using it, in exchange_refresh_token.
        return found and RefreshToken(
            token=refresh_token,
            client_id=found[1].client_id,
            scopes=SCOPES,
            expires_at=int(found[0].expires_at.timestamp()),
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        tokens = await self._run(oauth.use_refresh_token, client.client_id, refresh_token.token)
        return _token_answer(tokens, "refresh token was already used")

    async def load_access_token(self, token: str) -> AccessToken | None:
        found = await self._run(oauth.find_token, "access", token)
        return found and AccessToken(token=token, client_id=found[1].client_id, scopes=SCOPES)

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        await self._run(oauth.end_connection, token.client_id, token.token)


def _token_answer(tokens: oauth.Tokens | None, problem: str) -> OAuthToken:
    if tokens is None:
        raise TokenError("invalid_grant", problem)
    return OAuthToken(
        access_token=tokens.access,
        refresh_token=tokens.refresh,
        expires_in=get_settings().oauth_access_minutes * 60,
        scope=" ".join(SCOPES),
    )


_provider = Provider()


async def register(request: Request) -> Response:
    if wait := oauth.check_client_limit(client_ip(request)):
        body = {"error": "too_many_requests", "error_description": f"Try again in {wait} seconds."}
        return JSONResponse(body, 429, {"Retry-After": str(wait)})
    return await RegistrationHandler(_provider, ClientRegistrationOptions(enabled=True)).handle(
        request
    )


async def authorize(request: Request) -> Response:
    """Sends the browser to the approval page, and to nowhere else.

    The SDK would return an error straight to the app's address. As anyone can register an app,
    our address could then be used to hide a link to any site. Our own page tells the user instead.
    """
    if oauth_request_by_ip.hit(client_ip(request)):
        return RedirectResponse(_approval_page("problem", "busy"), 302, NO_STORE)
    response = await AuthorizationHandler(_provider).handle(request)
    if response.headers.get("location", "").startswith(_approval_page("request", "")):
        return response
    logger.info("authorization request refused before the approval page")
    return RedirectResponse(_approval_page("problem", "app"), 302, NO_STORE)


async def token(request: Request) -> Response:
    if not all(_is_ours(value) for value in (await request.form()).getlist("resource")):
        body = {"error": "invalid_target", "error_description": "Unknown resource"}
        return JSONResponse(body, 400, NO_STORE)
    return await TokenHandler(_provider, ClientAuthenticator(_provider)).handle(request)


async def revoke(request: Request) -> Response:
    return await RevocationHandler(_provider, ClientAuthenticator(_provider)).handle(request)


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
    _route("/authorize", authorize, "GET", cors=False),
    _route("/token", token, "POST"),
    _route("/revoke", revoke, "POST"),
]
