"""Apps that connect with OAuth: what is stored and decided. The protocol is in app/oauth.py.

The tokens made here are kept apart from api_tokens on purpose. They open /mcp and nothing else,
so a connected app can never reach the rest of the API, for example to make itself a token.
"""

import unicodedata
from datetime import timedelta
from urllib.parse import urlsplit

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import LOOPBACK_HOSTS
from app.db import utcnow
from app.models import OAuthClient, OAuthGrant, OAuthRequest
from app.services.rate_limit import oauth_client_by_ip, oauth_client_total

MAX_REDIRECT_URIS = 10
MAX_URI = 500
UNUSED_CLIENT_DAYS = 7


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
