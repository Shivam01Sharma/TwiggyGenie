"""Runs a chat turn in the background and saves it, whoever is still listening."""

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Any

from anyio.to_thread import run_sync

from app.agent.llm import LLM
from app.agent.loop import FAILED, Turn, mcp_client
from app.db import get_sessionmaker
from app.errors import AppError
from app.services import conversations
from app.services.catalog import dish_kinds
from app.services.common import get_profile
from app.services.conversations import ChatState
from app.services.rate_limit import RateLimiter
from app.services.usual import usual_orders

logger = logging.getLogger(__name__)

TURN_SECONDS = 150
# Eval tokens are free to create, so the total is limited too: every message costs LLM tokens.
chat_by_user = RateLimiter(limit=20, window=60)
chat_by_guest = RateLimiter(limit=8, window=60)
chat_total = RateLimiter(limit=120, window=60)

Event = tuple[str, dict[str, Any]]
_busy: set[str] = set()  # conversations with a turn in progress, in this process
_tasks: set[asyncio.Task] = set()


def check_rate(user_id: str, is_guest: bool) -> None:
    own = chat_by_guest if is_guest else chat_by_user
    wait = own.hit(user_id) or chat_total.hit("all")
    if wait:
        raise AppError(
            "RATE_LIMITED",
            "Too many messages.",
            f"Try again in {wait} seconds.",
            429,
            {"Retry-After": str(wait)},
        )


def _facts(user_id: str, text: str, avoid: list[str]) -> dict[str, Any]:
    with get_sessionmaker()() as db:
        profile = get_profile(db, user_id)
        return {
            "profile": {
                "name": profile.name,
                "city": profile.city,
                "address": profile.address_text,
                "diet": profile.diet or "not set",
                "allergens": profile.allergens,
                "usual_budget": profile.default_budget,
            },
            "usual_orders": [u.model_dump() for u in usual_orders(db, user_id, text, avoid)],
        }


def _dish_kinds() -> list[dict[str, Any]]:
    with get_sessionmaker()() as db:
        return dish_kinds(db)


def _load(conversation_id: str) -> tuple[list[dict[str, Any]], ChatState]:
    with get_sessionmaker()() as db:
        return conversations.load(db, conversation_id)


def _save(conversation_id: str, messages: list[dict[str, Any]], state: ChatState) -> None:
    with get_sessionmaker()() as db:
        conversations.save_turn(db, conversation_id, messages, state)


class ChatStream:
    """One turn. The work goes on if the client leaves, so a placed order is always recorded."""

    def __init__(
        self, llm: LLM, mcp_url: str, token: str, user_id: str, conversation_id: str, text: str
    ):
        self.llm, self.mcp_url, self.token = llm, mcp_url, token
        self.user_id, self.conversation_id, self.text = user_id, conversation_id, text
        self._queue: asyncio.Queue[Event | None] = asyncio.Queue()
        self._listening = True

    def start(self) -> None:
        if self.conversation_id in _busy:
            raise AppError(
                "CONVERSATION_BUSY",
                "The previous message in this conversation is still being answered.",
                "Wait for it to finish.",
                409,
            )
        _busy.add(self.conversation_id)
        task = asyncio.create_task(self._work())
        _tasks.add(task)  # the event loop itself keeps only a weak reference
        task.add_done_callback(_tasks.discard)

    def _emit(self, event: str, data: dict[str, Any]) -> None:
        self._queue.put_nowait((event, data))

    async def _work(self) -> None:
        turn: Turn | None = None
        try:
            try:
                async with asyncio.timeout(TURN_SECONDS):
                    history, state = await run_sync(_load, self.conversation_id)
                    turn = Turn(self.llm, None, self._emit, self.text, history, state, facts={})
                    turn.facts = await run_sync(_facts, self.user_id, self.text, state.avoid)
                    turn.dish_kinds = await run_sync(_dish_kinds)
                    async with mcp_client(self.mcp_url, self.token) as client:
                        turn.client = client
                        await turn.run()
            except Exception as exc:
                logger.error("chat turn failed (%s)", type(exc).__name__)
                if turn:
                    turn.abort("INTERNAL_ERROR", FAILED)
                else:
                    self._emit("error", {"code": "INTERNAL_ERROR", "message": FAILED})
            if turn:
                if not self._listening:  # nobody saw the preview, so nobody can approve it
                    turn.state.pending_id = None
                await run_sync(_save, self.conversation_id, turn.messages, turn.state)
        except Exception as exc:
            logger.error("chat turn not saved (%s)", type(exc).__name__)
            self._emit("error", {"code": "INTERNAL_ERROR", "message": FAILED})
        finally:
            _busy.discard(self.conversation_id)
            usage = [asdict(u) for u in turn.usage] if turn else []
            self._emit("done", {"conversation_id": self.conversation_id, "llm_calls": usage})
            self._queue.put_nowait(None)

    async def events(self) -> AsyncIterator[Event]:
        try:
            while (item := await self._queue.get()) is not None:
                yield item
        finally:
            self._listening = False
