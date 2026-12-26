"""Server-sent events: the Genie chat and live order status."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any

from anyio.to_thread import run_sync
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AfterValidator, StringConstraints

from app.agent.llm import LLM, get_llm
from app.config import get_settings
from app.db import get_sessionmaker
from app.schemas_commerce import Id, OrderOut, StrictIn
from app.services import orders
from app.services.auth import authenticate
from app.services.chat import ChatStream, check_rate
from app.services.conversations import open_conversation

router = APIRouter(prefix="/api")
_bearer = HTTPBearer(auto_error=False)
PING_SECONDS = 15


def _no_nul(value: str) -> str:
    return value.replace("\x00", "")


class ChatIn(StrictIn):
    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        AfterValidator(_no_nul),
    ]
    conversation_id: Id | None = None


class Caller:
    def __init__(self, user_id: str, token: str, is_guest: bool):
        self.user_id, self.token, self.is_guest = user_id, token, is_guest


def stream_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Caller:
    """Like deps.Auth, but gives the database connection back before the stream starts."""
    token = credentials.credentials if credentials else None
    with get_sessionmaker()() as db:
        user = authenticate(db, token).user
        return Caller(user.id, token or "", user.is_guest)


StreamAuth = Annotated[Caller, Depends(stream_auth)]


async def _sse(events: AsyncIterator[tuple[str, dict[str, Any]]]) -> AsyncIterator[str]:
    """SSE text, with a comment line in quiet moments so proxies keep the connection."""
    pending = None
    try:
        while True:
            pending = pending or asyncio.ensure_future(anext(events, None))
            done, _ = await asyncio.wait({pending}, timeout=PING_SECONDS)
            if not done:
                yield ": ping\n\n"
                continue
            item, pending = pending.result(), None
            if item is None:
                return
            yield f"event: {item[0]}\ndata: {json.dumps(item[1], ensure_ascii=False)}\n\n"
    finally:
        if pending:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        await events.aclose()


def event_stream(events: AsyncIterator[tuple[str, dict[str, Any]]]) -> StreamingResponse:
    return StreamingResponse(
        _sse(events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _open(user_id: str, conversation_id: str | None) -> str:
    with get_sessionmaker()() as db:
        return open_conversation(db, user_id, conversation_id)


@router.post("/chat")
async def chat(
    body: ChatIn, request: Request, caller: StreamAuth, llm: Annotated[LLM, Depends(get_llm)]
) -> StreamingResponse:
    check_rate(caller.user_id, caller.is_guest)
    conversation_id = await run_sync(_open, caller.user_id, body.conversation_id)
    # This server's own port, from the socket and never from a header: the token goes there.
    url = f"http://127.0.0.1:{request.scope['server'][1]}/mcp"
    stream = ChatStream(llm, url, caller.token, caller.user_id, conversation_id, body.message)
    stream.start()
    return event_stream(stream.events())


def _track(user_id: str, order_id: str) -> OrderOut:
    with get_sessionmaker()() as db:
        return orders.track_order(db, user_id, order_id)


async def _order_events(user_id: str, order: OrderOut) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    status = None
    while True:
        if order.status != status:
            status = order.status
            yield "order_status", order.model_dump(mode="json")
        if status in orders.FINAL:
            yield "done", {"order_id": order.id}
            return
        await asyncio.sleep(get_settings().order_tick_seconds)
        order = await run_sync(_track, user_id, order.id)


@router.get("/orders/{order_id}/events")
async def order_events(order_id: str, caller: StreamAuth) -> StreamingResponse:
    """The current status at once, then every change until the order is delivered or cancelled."""
    order = await run_sync(_track, caller.user_id, order_id)
    return event_stream(_order_events(caller.user_id, order))
