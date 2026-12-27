import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from threading import Lock
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.constants import CITY_CENTRES
from app.db import utcnow
from app.errors import AppError
from app.models import ApiToken, OAuthGrant, OAuthRequest, Profile, User
from app.services.rate_limit import (
    guest_by_ip,
    guest_total,
    login_by_account,
    login_by_ip,
    reset_by_ip,
    signup_by_ip,
)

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


def _new_recovery_code() -> str:
    """100 random bits, so a fast hash is enough to store it, as for tokens."""
    letters = base64.b32encode(secrets.token_bytes(13)).decode()[:20]
    return "-".join(letters[i : i + 4] for i in range(0, 20, 4))


def _hash_recovery_code(code: str) -> str:
    """Case, spaces and dashes do not matter: people type it by hand."""
    return hash_token("".join(c for c in code.upper() if c.isalnum()))


def signup(
    db: Session,
    email: str,
    password: str,
    name: str | None,
    client_ip: str,
    visit: AuthContext | None = None,
) -> tuple[str, ApiToken, str]:
    """A guest who signs up stays the same user, with the cart, the food rules and favourites."""
    visitor = (visit.user.id, visit.token.id) if visit else None
    db.commit()  # gives the connection back during the slow hash
    # Every attempt counts: a refused one costs a slow hash too, and tells if an email is taken.
    if wait := signup_by_ip.hit(client_ip):
        raise too_many("Too many new accounts.", wait)
    code = _new_recovery_code()
    account = {
        "email": email,
        "password_hash": _hash_password(password),
        "recovery_hash": _hash_recovery_code(code),
    }
    try:
        user_id = _keep_visit(db, *visitor, account, name) if visitor else None
        if user_id is None:
            user = User(**account)
            user.profile = Profile(name=name, allergens=[])
            db.add(user)
            db.flush()
            user_id = user.id
    except IntegrityError:
        db.rollback()
        raise AppError(
            "EMAIL_TAKEN", "An account with this email already exists.", "Log in instead.", 409
        ) from None
    result = _add_token(db, user_id, SESSION_LABEL, get_settings().session_token_days)
    db.commit()
    return *result, code


def _keep_visit(
    db: Session, guest_id: str, token_id: str, account: dict[str, str], name: str | None
) -> str | None:
    """Turns the guest into the account and ends the guest's session. None if that is taken."""
    # The email is checked again here, so that of two signups only one gets the visit.
    kept = db.execute(
        update(User)
        .where(User.id == guest_id, User.email.is_(None), User.is_eval.is_(False))
        .values(**account)
    )
    if kept.rowcount != 1:
        return None
    if name:
        db.execute(update(Profile).where(Profile.user_id == guest_id).values(name=name))
    db.execute(update(ApiToken).where(ApiToken.id == token_id).values(revoked_at=utcnow()))
    return guest_id


def too_many(message: str, wait: int, otherwise: str = "") -> AppError:
    after = f"{wait} seconds" if wait < 120 else f"{wait // 60 + 1} minutes"
    headers = {"Retry-After": str(wait)}
    return AppError("RATE_LIMITED", message, f"Try again in {after}{otherwise}.", 429, headers)


def _check_login(db: Session, email: str, password: str, client_ip: str) -> User | None:
    """The user, or None if email or password is wrong. Failures count towards the limits."""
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
        return None
    login_by_account.undo(account_key)
    login_by_ip.undo(client_ip)
    return user


def login(db: Session, email: str, password: str, client_ip: str) -> tuple[str, ApiToken]:
    user = _check_login(db, email, password, client_ip)
    if user is None:
        raise AppError("UNAUTHORIZED", "Wrong email or password.", "Check both and try again.", 401)
    result = _add_token(db, user.id, SESSION_LABEL, get_settings().session_token_days)
    db.commit()
    return result


def create_recovery_code(db: Session, user: User, password: str, client_ip: str) -> str:
    """Replaces the old code. The password is asked, so that a stolen token cannot take over."""
    if user.email is None:
        raise AppError(
            "NO_PASSWORD", "This account has no password to reset.", "Create an account.", 409
        )
    if _check_login(db, user.email, password, client_ip) is None:
        raise AppError("WRONG_PASSWORD", "That is not your password.", "Try again.", 403)
    code = _new_recovery_code()
    user.recovery_hash = _hash_recovery_code(code)
    db.commit()
    return code


def reset_password(
    db: Session, email: str, code: str, password: str, client_ip: str
) -> tuple[str, ApiToken, str]:
    """Sets a new password, ends every session, token and connection, gives the next code."""
    if wait := reset_by_ip.hit(client_ip):
        raise too_many("Too many attempts to reset a password.", wait)
    given = _hash_recovery_code(code)
    known = (User.email == email, User.recovery_hash == given)
    user_id = db.scalar(select(User.id).where(*known))
    db.commit()  # gives the connection back during the slow hash
    next_code = _new_recovery_code()
    changed = None
    if user_id:
        new = {
            "password_hash": _hash_password(password),
            "recovery_hash": _hash_recovery_code(next_code),
        }
        # The code is checked again here, so that two requests cannot both use it.
        changed = db.execute(update(User).where(*known).values(**new)).rowcount
    if not changed:
        db.rollback()
        raise AppError(
            "RESET_FAILED",
            "This email and recovery code do not match.",
            "Check both. A code works only once, and a newer one replaces it.",
            400,
        )
    db.execute(
        update(ApiToken)
        .where(ApiToken.user_id == user_id, ApiToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.execute(
        update(OAuthGrant)
        .where(OAuthGrant.user_id == user_id, OAuthGrant.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    # Also a code that an app has not traded yet.
    db.execute(
        update(OAuthRequest)
        .where(OAuthRequest.user_id == user_id, OAuthRequest.grant_id.is_(None))
        .values(expires_at=utcnow())
    )
    result = _add_token(db, user_id, SESSION_LABEL, get_settings().session_token_days)
    db.commit()
    reset_by_ip.undo(client_ip)
    return *result, next_code


def unauthorized() -> AppError:
    return AppError(
        "UNAUTHORIZED",
        "Missing, invalid, expired or revoked token.",
        "Log in and send Authorization: Bearer <token>.",
        401,
        {"WWW-Authenticate": "Bearer"},
    )


def authenticate(db: Session, raw_token: str | None) -> AuthContext:
    """The token check of REST and MCP. Tokens of connected apps are not known here."""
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
    raise unauthorized()


def guest_visit(db: Session, raw_token: str | None) -> AuthContext | None:
    """The guest who is about to log in or sign up. Any other token does not matter there."""
    try:
        auth = authenticate(db, raw_token)
    except AppError:
        return None
    return auth if auth.user.is_guest else None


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
