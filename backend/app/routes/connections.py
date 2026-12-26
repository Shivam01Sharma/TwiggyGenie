"""The user's side of OAuth: the approval page and the list of connected apps."""

from urllib.parse import urlsplit

from fastapi import APIRouter

from app.deps import Auth, Db
from app.schemas import AppAnswerIn, AppAnswerOut, AppRequestOut, ConnectedApp
from app.services import oauth

router = APIRouter(prefix="/api")


@router.get("/oauth/requests/{request_id}")
def read_request(request_id: str, auth: Auth, db: Db) -> AppRequestOut:
    request, app = oauth.open_request(db, request_id)
    return AppRequestOut(
        app=app.name,
        returns_to=urlsplit(request.redirect_uri).hostname,
        on_this_computer=oauth.is_loopback(request.redirect_uri),
    )


@router.post("/oauth/requests/{request_id}")
def answer_request(request_id: str, body: AppAnswerIn, auth: Auth, db: Db) -> AppAnswerOut:
    return AppAnswerOut(redirect_to=oauth.answer_request(db, auth.user.id, request_id, body.allow))


@router.get("/apps")
def list_apps(auth: Auth, db: Db) -> list[ConnectedApp]:
    return [
        ConnectedApp(
            id=grant.id,
            app=app.name,
            returns_to=urlsplit(uri).hostname,
            connected_at=grant.created_at,
            expires_at=grant.expires_at,
        )
        for grant, app, uri in oauth.connected_apps(db, auth.user.id)
    ]


@router.delete("/apps/{app_id}", status_code=204)
def disconnect(app_id: str, auth: Auth, db: Db) -> None:
    oauth.disconnect(db, auth.user.id, app_id)
