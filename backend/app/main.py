import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.deps import Db
from app.errors import register_error_handlers
from app.routes.auth import router as auth_router

logger = logging.getLogger(__name__)

app = FastAPI(title="Twiggy Commerce API")
register_error_handlers(app)
app.include_router(auth_router)


@app.get("/healthz")
def healthz(db: Db) -> JSONResponse:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.error("health check: database unreachable (%s)", type(exc).__name__)
        return JSONResponse({"status": "error", "database": "unreachable"}, status_code=503)
    return JSONResponse({"status": "ok", "database": "ok"})
