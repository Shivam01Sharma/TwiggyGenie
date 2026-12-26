import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from threading import Lock
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.constants import CITY_CENTRES
from app.db import utcnow
from app.errors import AppError
from app.models import ApiToken, Profile, User
from app.services.rate_limit import guest_by_ip, guest_total, login_by_account, login_by_ip

SESSION_LABEL = "session"
_hasher = PasswordHasher()
# Each argon2 run takes 64 MB. Several at once would exceed the memory of a small server.
_one_at_a_time = Lock()


@dataclass(frozen=True)
class AuthContext:
    user: User
    token: ApiToken


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _hash_password(password: str) -> str:
    with _one_at_a_time:
        return _hasher.hash(password)


@lru_cache
def _dummy_hash() -> str:
    return _hash_password(secrets.token_urlsafe(16))


def _password_ok(user: User | None, password: str) -> bool:
    # Always verify something, so timing does not reveal whether the account exists.
    stored = user.password_hash if user and user.password_hash else None
    expected = stored or _dummy_hash()
    try:
        with _one_at_a_time:
            _hasher.verify(expected, password)
    except (VerificationError, InvalidHashError):
        return False
    return stored is not None


def _add_token(db: Session, user_id: str, label: str, days: int) -> tuple[str, ApiToken]:
    raw = "tg_" + secrets.token_urlsafe(32)
    token = ApiToken(
        user_id=user_id,
        token_hash=hash_token(raw),
        label=label,
        expires_at=utcnow() + timedelta(days=days),
    )
    db.add(token)
    return raw, token


def signup(db: Session, email: str, password: str, name: str | None) -> tuple[str, ApiToken]:
    user = User(email=email, password_hash=_hash_password(password))
    user.profile = Profile(name=name, allergens=[])
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AppError(
            "EMAIL_TAKEN", "An account with this email already exists.", "Log in instead.", 409
        ) from None
    result = _add_token(db, user.id, SESSION_LABEL, get_settings().session_token_days)
    db.commit()
    return result


def too_many(message: str, wait: int, otherwise: str = "") -> AppError:
    after = f"{wait} seconds" if wait < 120 else f"{wait // 60 + 1} minutes"
    headers = {"Retry-After": str(wait)}
    return AppError("RATE_LIMITED", message, f"Try again in {after}{otherwise}.", 429, headers)


def login(db: Session, email: str, password: str, client_ip: str) -> tuple[str, ApiToken]:
    account_key = f"{client_ip}|{email}"
    # Attempts are counted before the slow password check, so parallel guesses cannot slip by.
    wait = login_by_account.hit(account_key)
    if not wait and (wait := login_by_ip.hit(client_ip)):
        login_by_account.undo(account_key)
    if wait:
        raise too_many("Too many login attempts.", wait)
    user = db.scalar(select(User).where(User.email == email))
    db.commit()  # gives the connection back while this login waits for its turn
    if not _password_ok(user, password):
        raise AppError("UNAUTHORIZED", "Wrong email or password.", "Check both and try again.", 401)
    login_by_account.undo(account_key)
    login_by_ip.undo(client_ip)
    result = _add_token(db, user.id, SESSION_LABEL, get_settings().session_token_days)
    db.commit()
    return result


def authenticate(db: Session, raw_token: str | None) -> AuthContext:
    """The single token check, shared by REST and MCP."""
    if raw_token:
        row = db.execute(
            select(ApiToken, User)
            .join(User, User.id == ApiToken.user_id)
            .where(
                ApiToken.token_hash == hash_token(raw_token),
                ApiToken.revoked_at.is_(None),
                ApiToken.expires_at > utcnow(),
            )
        ).first()
        if row:
            return AuthContext(user=row.User, token=row.ApiToken)
    raise AppError(
        "UNAUTHORIZED",
        "Missing, invalid, expired or revoked token.",
        "Log in and send Authorization: Bearer <token>.",
        401,
        {"WWW-Authenticate": "Bearer"},
    )


def create_api_token(
    db: Session, user_id: str, label: str, days: int | None
) -> tuple[str, ApiToken]:
    result = _add_token(db, user_id, label, days or get_settings().api_token_days)
    db.commit()
    return result


def list_tokens(db: Session, user_id: str) -> list[ApiToken]:
    query = select(ApiToken).where(ApiToken.user_id == user_id).order_by(ApiToken.expires_at)
    return list(db.scalars(query))


def revoke_token(db: Session, user_id: str, token_id: str) -> None:
    token = db.scalar(select(ApiToken).where(ApiToken.id == token_id, ApiToken.user_id == user_id))
    if token is None:
        raise AppError("NOT_FOUND", "Token not found.", "List your tokens to see valid ids.", 404)
    if token.revoked_at is None:
        token.revoked_at = utcnow()
        db.commit()


def _add_ready_user(
    db: Session, user: User, city: str, diet: str, allergens: list[str], **profile: Any
) -> None:
    """A user who can order at once: the address is the city centre."""
    centre = CITY_CENTRES[city]
    user.profile = Profile(
        address_text=centre.address_text,
        city=city,
        lat=centre.lat,
        lng=centre.lng,
        diet=diet,
        allergens=allergens,
        **profile,
    )
    db.add(user)
    db.flush()


def create_guest(
    db: Session, city: str, diet: str, allergens: list[str], client_ip: str
) -> tuple[str, ApiToken]:
    wait = guest_by_ip.hit(client_ip)
    if not wait and (wait := guest_total.hit("all")):
        guest_by_ip.undo(client_ip)
    if wait:
        raise too_many("Too many guest accounts.", wait, " or create an account")
    user = User()
    _add_ready_user(db, user, city, diet, allergens)
    result = _add_token(db, user.id, SESSION_LABEL, get_settings().guest_token_days)
    db.commit()
    return result


def create_eval_token(
    db: Session, diet: str, allergens: list[str], city: str, budget: int | None
) -> str:
    user = User(is_eval=True)
    _add_ready_user(db, user, city, diet, allergens, name="Eval user", default_budget=budget)
    raw, _ = _add_token(db, user.id, "eval", get_settings().eval_token_days)
    db.commit()
    return raw
