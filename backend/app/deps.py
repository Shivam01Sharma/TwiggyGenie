from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.auth import AuthContext, authenticate

_bearer = HTTPBearer(auto_error=False)

Db = Annotated[Session, Depends(get_db)]


def require_auth(
    db: Db, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> AuthContext:
    return authenticate(db, credentials.credentials if credentials else None)


Auth = Annotated[AuthContext, Depends(require_auth)]
