from fastapi import APIRouter, Request

from app.deps import Auth, Db
from app.schemas import (
    AuthOut,
    EvalTokenIn,
    EvalTokenOut,
    LoginIn,
    MeOut,
    ProfileIn,
    ProfileOut,
    SignupIn,
    TokenCreated,
    TokenIn,
    TokenInfo,
)
from app.services import auth as auth_service
from app.services.normalise import unverified_allergens
from app.services.profile import update_profile

router = APIRouter(prefix="/api")


def _me(auth: Auth) -> MeOut:
    profile = ProfileOut.model_validate(auth.user.profile)
    return MeOut(
        id=auth.user.id,
        email=auth.user.email,
        is_eval=auth.user.is_eval,
        profile=profile,
        unverified_allergens=unverified_allergens(profile.allergens),
    )


@router.post("/auth/signup", status_code=201)
def signup(body: SignupIn, db: Db) -> AuthOut:
    raw, token = auth_service.signup(db, body.email, body.password, body.name)
    return AuthOut(token=raw, expires_at=token.expires_at)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: Db) -> AuthOut:
    client_ip = request.client.host if request.client else "unknown"
    raw, token = auth_service.login(db, body.email, body.password, client_ip)
    return AuthOut(token=raw, expires_at=token.expires_at)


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
