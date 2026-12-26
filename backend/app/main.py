import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from mcp.server.transport_security import RequestBodyLimitMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.routing import Route

from app.deps import Db
from app.errors import register_error_handlers
from app.mcp_server import McpEndpoint, create_session_manager
from app.oauth import ROUTES as OAUTH_ROUTES
from app.routes.attacks import router as attacks_router
from app.routes.auth import router as auth_router
from app.routes.chat import router as chat_router
from app.routes.commerce import router as commerce_router
from app.routes.connections import router as connections_router
from app.routes.evals import router as evals_router
from app.routes.explore import router as explore_router
from app.routes.groups import router as groups_router
from app.routes.personal import router as personal_router
from app.services.ticker import Ticker

MAX_BODY_BYTES = 256 * 1024
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    ticker = Ticker()
    ticker.start()
    app.state.mcp = create_session_manager()
    try:
        async with app.state.mcp.run():
            yield
    finally:
        ticker.stop()


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
register_error_handlers(app)
# Before any parsing or login check: large bodies would use up the memory of a small server.
app.add_middleware(RequestBodyLimitMiddleware, max_body_size=MAX_BODY_BYTES)
app.include_router(auth_router)
app.include_router(commerce_router)
app.include_router(explore_router)
app.include_router(personal_router)
app.include_router(chat_router)
app.include_router(attacks_router)
app.include_router(evals_router)
app.include_router(groups_router)
app.include_router(connections_router)
# Both spellings are served directly: a redirect can make clients drop the Authorization header.
app.router.routes.extend(Route(path, McpEndpoint()) for path in ("/mcp", "/mcp/"))
app.router.routes.extend(OAUTH_ROUTES)


@app.get("/healthz")
def healthz(db: Db) -> JSONResponse:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.error("health check: database unreachable (%s)", type(exc).__name__)
        return JSONResponse({"status": "error", "database": "unreachable"}, status_code=503)
    return JSONResponse({"status": "ok", "database": "ok"})
