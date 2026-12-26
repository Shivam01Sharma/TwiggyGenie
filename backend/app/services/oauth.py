"""Apps that connect with OAuth: what is stored and decided. The protocol is in app/oauth.py.

The tokens made here are kept apart from api_tokens on purpose. They open /mcp and nothing else,
so a connected app can never reach the rest of the API, for example to make itself a token.
"""

import secrets
import unicodedata
from datetime import timedelta
from typing import NamedTuple
from urllib.parse import urlsplit

from mcp.server.auth.provider import construct_redirect_uri
from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.config import LOOPBACK_HOSTS, get_settings
from app.db import utcnow
from app.errors import AppError
from app.models import OAuthClient, OAuthGrant, OAuthRequest, OAuthToken
from app.services.auth import hash_token, unauthorized
from app.services.rate_limit import oauth_client_by_ip, oauth_client_total

MAX_REDIRECT_URIS = 10
MAX_URI = 500
UNUSED_CLIENT_DAYS = 7
# Long enough to create an account on the way.
REQUEST_MINUTES = 30
CODE_SECONDS = 120
# Never the "tg_" of other tokens, so that neither kind is ever looked up as the other.
ACCESS_PREFIX = "tgo_"
REFRESH_PREFIX = "tgr_"
CODE_PREFIX = "tgc_"


class Tokens(NamedTuple):
    access: str
    refresh: str


def is_loopback(uri: str) -> bool:
    parts = urlsplit(uri)
    return parts.scheme == "http" and parts.hostname in LOOPBACK_HOSTS


def redirect_allowed(uri: str) -> bool:
    """HTTPS, or http to the user's own computer. This also rules out javascript: and data:."""
    try:
        parts = urlsplit(uri)
        _ = parts.port  # raises on a bad one
    except ValueError:
        return False
    if len(uri) > MAX_URI or "@" in parts.netloc or "#" in uri or not parts.hostname:
        return False
    return parts.scheme == "https" or is_loopback(uri)


def clean_name(name: str | None) -> str:
    """The app chose this text, and the user sees it when deciding: no invisible characters."""
    shown = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in name or "")
    return " ".join(shown.split())[:80].strip() or "An app without a name"


def check_client_limit(client_ip: str) -> int:
    """0, or the seconds to wait. All users of one assistant can share its servers' addresses."""
    wait = oauth_client_by_ip.hit(client_ip)
    if not wait and (wait := oauth_client_total.hit("all")):
        oauth_client_by_ip.undo(client_ip)
    return wait


def _forget_unused(db: Session) -> None:
    """Anyone can register an app, so those that nobody connected do not stay."""
    now = utcnow()
    db.execute(delete(OAuthRequest).where(OAuthRequest.expires_at < now - timedelta(days=1)))
    month_ago = now - timedelta(days=30)
    ended = or_(OAuthGrant.revoked_at < month_ago, OAuthGrant.expires_at < month_ago)
    old = select(OAuthGrant.id).where(
        ended, ~select(OAuthRequest.id).where(OAuthRequest.grant_id == OAuthGrant.id).exists()
    )
    old_ids = list(db.scalars(old.limit(500)))
    db.execute(delete(OAuthToken).where(OAuthToken.grant_id.in_(old_ids)))
    db.execute(delete(OAuthGrant).where(OAuthGrant.id.in_(old_ids)))
    db.execute(
        delete(OAuthClient).where(
            OAuthClient.created_at < now - timedelta(days=UNUSED_CLIENT_DAYS),
            ~select(OAuthGrant.id).where(OAuthGrant.client_id == OAuthClient.id).exists(),
            ~select(OAuthRequest.id).where(OAuthRequest.client_id == OAuthClient.id).exists(),
        )
    )


def register_client(db: Session, client_id: str, name: str, redirect_uris: list[str]) -> None:
    _forget_unused(db)
    db.add(OAuthClient(id=client_id, name=name, redirect_uris=redirect_uris))
    db.commit()


def get_client(db: Session, client_id: str) -> OAuthClient | None:
    return db.get(OAuthClient, client_id)


def same_but_port(asked: str, registered: str) -> bool:
    """An app on the user's computer gets a free port each time (RFC 8252, section 7.3)."""
    if not (redirect_allowed(asked) and is_loopback(asked) and is_loopback(registered)):
        return False
    a, b = urlsplit(asked), urlsplit(registered)
    return (a.hostname, a.path, a.query) == (b.hostname, b.path, b.query)


def start_request(
    db: Session,
    client_id: str,
    redirect_uri: str,
    redirect_uri_given: bool,
    state: str | None,
    code_challenge: str,
) -> str:
    row = OAuthRequest(
        client_id=client_id,
        redirect_uri=redirect_uri,
        redirect_uri_given=redirect_uri_given,
        state=state,
        code_challenge=code_challenge,
        resource=get_settings().mcp_url,
        expires_at=utcnow() + timedelta(minutes=REQUEST_MINUTES),
    )
    db.add(row)
    db.commit()
    return row.id


def _ended() -> AppError:
    return AppError(
        "NOT_FOUND",
        "This request was already answered, or it took too long.",
        "Go back to the app and connect again.",
        404,
    )


def open_request(db: Session, request_id: str) -> tuple[OAuthRequest, OAuthClient]:
    """A question that still waits for the user's answer."""
    row = db.execute(
        select(OAuthRequest, OAuthClient)
        .join(OAuthClient, OAuthClient.id == OAuthRequest.client_id)
        .where(
            OAuthRequest.id == request_id,
            OAuthRequest.answered_at.is_(None),
            OAuthRequest.expires_at > utcnow(),
        )
    ).first()
    if row is None:
        raise _ended()
    return row.OAuthRequest, row.OAuthClient


def answer_request(db: Session, user_id: str, request_id: str, allow: bool) -> str:
    """Saves the user's yes or no, once, and returns where to send the browser with it."""
    request, _ = open_request(db, request_id)
    now = utcnow()
    answer: dict = {"answered_at": now, "user_id": user_id}
    if allow:
        code = CODE_PREFIX + secrets.token_urlsafe(32)
        answer |= {
            "code_hash": hash_token(code),
            "expires_at": now + timedelta(seconds=CODE_SECONDS),
        }
        result = {"code": code}
    else:
        result = {"error": "access_denied", "error_description": "The user said no."}
    saved = db.execute(
        update(OAuthRequest)
        .where(OAuthRequest.id == request_id, OAuthRequest.answered_at.is_(None))
        .values(**answer)
    )
    db.commit()
    if not saved.rowcount:
        raise _ended()
    # iss tells an app that talks to several servers which one answered (RFC 9207).
    return construct_redirect_uri(
        request.redirect_uri, **result, state=request.state, iss=get_settings().public_url
    )


def find_code(db: Session, client_id: str, code: str) -> OAuthRequest | None:
    return db.scalar(
        select(OAuthRequest).where(
            OAuthRequest.code_hash == hash_token(code), OAuthRequest.client_id == client_id
        )
    )


def _end_grants(db: Session, *which) -> None:
    db.execute(
        update(OAuthGrant)
        .where(OAuthGrant.revoked_at.is_(None), *which)
        .values(revoked_at=utcnow())
    )


def _add_token(db: Session, grant: OAuthGrant, kind: str, prefix: str, life: timedelta) -> str:
    raw = prefix + secrets.token_urlsafe(32)
    expires_at = utcnow() + life
    db.add(
        OAuthToken(grant_id=grant.id, kind=kind, token_hash=hash_token(raw), expires_at=expires_at)
    )
    return raw


def _new_tokens(db: Session, grant: OAuthGrant) -> Tokens:
    """An access token for an hour, and a refresh token that keeps the connection alive."""
    settings = get_settings()
    life = timedelta(days=settings.oauth_refresh_days)
    grant.expires_at = utcnow() + life
    db.execute(
        delete(OAuthToken).where(OAuthToken.grant_id == grant.id, OAuthToken.expires_at < utcnow())
    )
    access = timedelta(minutes=settings.oauth_access_minutes)
    return Tokens(
        _add_token(db, grant, "access", ACCESS_PREFIX, access),
        _add_token(db, grant, "refresh", REFRESH_PREFIX, life),
    )


def use_code(db: Session, client_id: str, code: str) -> Tokens | None:
    """Trades a code for tokens, once. The caller has checked PKCE and the redirect address.

    A second use means that somebody has a copy, so it ends the connection of the first one.
    """
    request = find_code(db, client_id, code)
    if request is None:
        return None
    grant = OAuthGrant(
        user_id=request.user_id,
        client_id=client_id,
        resource=request.resource,
        expires_at=utcnow(),
    )
    db.add(grant)
    db.flush()
    used = db.execute(
        update(OAuthRequest)
        .where(
            OAuthRequest.id == request.id,
            OAuthRequest.grant_id.is_(None),
            OAuthRequest.expires_at > utcnow(),
        )
        .values(grant_id=grant.id)
        .execution_options(synchronize_session=False)
    )
    if not used.rowcount:
        db.rollback()
        first = select(OAuthRequest.grant_id).where(OAuthRequest.id == request.id)
        _end_grants(db, OAuthGrant.id == first.scalar_subquery())
        db.commit()
        return None
    # Connecting again replaces the old connection, so the list shows each app once.
    _end_grants(
        db,
        OAuthGrant.user_id == grant.user_id,
        OAuthGrant.client_id == client_id,
        OAuthGrant.id != grant.id,
    )
    tokens = _new_tokens(db, grant)
    db.commit()
    return tokens


def find_token(db: Session, kind: str, raw: str) -> tuple[OAuthToken, OAuthGrant] | None:
    """A token of a connection to this server that is not revoked. It may be used or expired."""
    row = db.execute(
        select(OAuthToken, OAuthGrant)
        .join(OAuthGrant, OAuthGrant.id == OAuthToken.grant_id)
        .where(
            OAuthToken.token_hash == hash_token(raw),
            OAuthToken.kind == kind,
            OAuthGrant.revoked_at.is_(None),
            OAuthGrant.resource == get_settings().mcp_url,
        )
    ).first()
    return (row.OAuthToken, row.OAuthGrant) if row else None


def app_user_id(db: Session, raw: str) -> str:
    """Whom a connected app acts for. The counterpart of auth.authenticate for /mcp only."""
    found = find_token(db, "access", raw) if get_settings().oauth_on else None
    if found is None or found[0].expires_at <= utcnow():
        raise unauthorized()
    return found[1].user_id


def use_refresh_token(db: Session, client_id: str, raw: str) -> Tokens | None:
    """New tokens for an old refresh token, once (OAuth 2.1, section 4.3.1).

    If a used one comes back, the app or a thief has a copy, and we cannot tell which one is
    asking. So the whole connection ends, and the user connects again.
    """
    found = find_token(db, "refresh", raw)
    if found is None or found[1].client_id != client_id:
        return None
    token, grant = found
    used = db.execute(
        update(OAuthToken)
        .where(OAuthToken.id == token.id, OAuthToken.used_at.is_(None))
        .where(OAuthToken.expires_at > utcnow())
        .values(used_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    if not used.rowcount:
        _end_grants(db, OAuthGrant.id == grant.id)
        db.commit()
        return None
    tokens = _new_tokens(db, grant)
    db.commit()
    return tokens


def end_connection(db: Session, client_id: str, raw: str) -> None:
    """The app signs out with either of its tokens. Both stop working."""
    for kind in ("access", "refresh"):
        found = find_token(db, kind, raw)
        if found and found[1].client_id == client_id:
            _end_grants(db, OAuthGrant.id == found[1].id)
            db.commit()


def connected_apps(db: Session, user_id: str) -> list[tuple[OAuthGrant, OAuthClient, str]]:
    """The live connections, newest first, each with the address its app returned to."""
    rows = db.execute(
        select(OAuthGrant, OAuthClient, OAuthRequest.redirect_uri)
        .join(OAuthClient, OAuthClient.id == OAuthGrant.client_id)
        .outerjoin(OAuthRequest, OAuthRequest.grant_id == OAuthGrant.id)
        .where(
            OAuthGrant.user_id == user_id,
            OAuthGrant.revoked_at.is_(None),
            OAuthGrant.expires_at > utcnow(),
        )
        .order_by(OAuthGrant.created_at.desc())
    )
    return [(grant, app, uri or app.redirect_uris[0]) for grant, app, uri in rows]


def disconnect(db: Session, user_id: str, grant_id: str) -> None:
    mine = (OAuthGrant.id == grant_id, OAuthGrant.user_id == user_id)
    if db.scalar(select(OAuthGrant.id).where(*mine)) is None:
        raise AppError("NOT_FOUND", "Connected app not found.", "Reload the list.", 404)
    _end_grants(db, *mine)
    db.commit()
