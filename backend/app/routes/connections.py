"""The user's side of OAuth: the approval page and the list of connected apps."""

from urllib.parse import urlsplit

from fastapi import APIRouter

from app.deps import Auth, Db
from app.schemas import AppAnswerIn, AppAnswerOut, AppRequestOut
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
