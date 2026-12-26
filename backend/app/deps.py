from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.auth import AuthContext, authenticate

_bearer = HTTPBearer(auto_error=False)

Db = Annotated[Session, Depends(get_db)]


def raw_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str | None:
    return credentials.credentials if credentials else None


RawToken = Annotated[str | None, Depends(raw_token)]


def require_auth(db: Db, token: RawToken) -> AuthContext:
    return authenticate(db, token)


Auth = Annotated[AuthContext, Depends(require_auth)]
