from fastapi import APIRouter, Request

from app.client_ip import client_ip
from app.deps import Auth, Db, Guest
from app.schemas import (
    AuthOut,
    AuthWithCodeOut,
    EvalTokenIn,
    EvalTokenOut,
    GuestIn,
    LoginIn,
    MeOut,
    ProfileIn,
    ProfileOut,
    RecoveryCodeIn,
    RecoveryCodeOut,
    ResetIn,
    SignupIn,
    TokenCreated,
    TokenIn,
    TokenInfo,
)
from app.services import auth as auth_service
from app.services.guest import bring_cart
from app.services.normalise import unverified_allergens
from app.services.profile import update_profile

router = APIRouter(prefix="/api")


def _me(auth: Auth) -> MeOut:
    profile = ProfileOut.model_validate(auth.user.profile)
    return MeOut(
        id=auth.user.id,
        email=auth.user.email,
        is_eval=auth.user.is_eval,
        is_guest=auth.user.is_guest,
        profile=profile,
        unverified_allergens=unverified_allergens(profile.allergens),
    )


@router.post("/auth/signup", status_code=201)
def signup(body: SignupIn, request: Request, db: Db, visit: Guest) -> AuthWithCodeOut:
    raw, token, code = auth_service.signup(
        db, body.email, body.password, body.name, client_ip(request), visit
    )
    return AuthWithCodeOut(token=raw, expires_at=token.expires_at, recovery_code=code)


@router.post("/auth/guest", status_code=201)
def guest(body: GuestIn, request: Request, db: Db) -> AuthOut:
    visitor = client_ip(request)
    raw, token = auth_service.create_guest(db, body.city, body.diet, body.allergens, visitor)
    return AuthOut(token=raw, expires_at=token.expires_at)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: Db, visit: Guest) -> AuthOut:
    guest_id, session_id = (visit.user.id, visit.token.id) if visit else (None, None)
    raw, token = auth_service.login(db, body.email, body.password, client_ip(request))
    answer = AuthOut(token=raw, expires_at=token.expires_at)
    if guest_id:
        answer.cart_moved = bring_cart(db, guest_id, token.user_id)
        auth_service.revoke_token(db, guest_id, session_id)
    return answer


@router.post("/auth/reset")
def reset(body: ResetIn, request: Request, db: Db) -> AuthWithCodeOut:
    raw, token, code = auth_service.reset_password(
        db, body.email, body.recovery_code, body.password, client_ip(request)
    )
    return AuthWithCodeOut(token=raw, expires_at=token.expires_at, recovery_code=code)


@router.post("/recovery-code")
def recovery_code(body: RecoveryCodeIn, request: Request, auth: Auth, db: Db) -> RecoveryCodeOut:
    code = auth_service.create_recovery_code(db, auth.user, body.password, client_ip(request))
    return RecoveryCodeOut(recovery_code=code)


@router.post("/auth/logout", status_code=204)
def logout(auth: Auth, db: Db) -> None:
    auth_service.revoke_token(db, auth.user.id, auth.token.id)


@router.get("/me")
def me(auth: Auth) -> MeOut:
    return _me(auth)


@router.put("/profile")
def put_profile(body: ProfileIn, auth: Auth, db: Db) -> MeOut:
    update_profile(db, auth.user.id, body.model_dump(exclude_unset=True))
    return _me(auth)


@router.post("/tokens", status_code=201)
def create_token(body: TokenIn, auth: Auth, db: Db) -> TokenCreated:
    raw, token = auth_service.create_api_token(db, auth.user.id, body.label, body.expires_in_days)
    return TokenCreated(token=raw, **TokenInfo.model_validate(token).model_dump())


@router.get("/tokens")
def list_tokens(auth: Auth, db: Db) -> list[TokenInfo]:
    return [TokenInfo.model_validate(t) for t in auth_service.list_tokens(db, auth.user.id)]


@router.delete("/tokens/{token_id}", status_code=204)
def delete_token(token_id: str, auth: Auth, db: Db) -> None:
    auth_service.revoke_token(db, auth.user.id, token_id)


@router.post("/eval/token")
def eval_token(body: EvalTokenIn, db: Db) -> EvalTokenOut:
    raw = auth_service.create_eval_token(
        db, body.diet, body.allergens or [], body.city, body.budget
    )
    return EvalTokenOut(token=raw)
