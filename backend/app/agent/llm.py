"""One streaming call to any OpenAI-compatible provider, with retries and usage records."""

import asyncio
import logging
import random
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Protocol

from openai import (
    APIConnectionError,
    APIStatusError,
    AsyncOpenAI,
    InternalServerError,
    OpenAIError,
    RateLimitError,
)

from app.config import get_settings
from app.errors import AppError

logger = logging.getLogger(__name__)

ATTEMPTS = 4
MAX_WAIT = 20.0
MAIN_REST_SECONDS = 60.0  # how long the backup answers first after the main model failed


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    model: str = ""  # which model gave this answer


@dataclass
class Reply:
    text: str = ""
    # OpenAI wire format, kept as is so provider extras (Gemini signatures) survive the round trip.
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)


class LLMError(Exception):
    """The provider failed. The message is safe to show. LLM_BUSY means its rate limit was hit.

    `down` is true for a rate limit, no connection or a server error, and false when the provider
    rejected the request itself.
    """

    def __init__(self, message: str, code: str = "LLM_ERROR", down: bool = False):
        super().__init__(message)
        self.code = code
        self.down = down


class LLM(Protocol):
    def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> AsyncIterator[str | Reply]:
        """Yield text pieces, then exactly one Reply."""


def _retry_after(exc: Exception) -> float | None:
    try:
        return float(exc.response.headers["retry-after"])
    except (AttributeError, KeyError, ValueError):
        return None


_CALL_FIELDS = ("id", "type", "function")


def _for_provider(message: dict[str, Any], own: frozenset[str]) -> dict[str, Any]:
    """A saved message as a provider accepts it.

    Without the model's name, which is our own record. Extra fields of a tool call (Gemini's
    signatures) only go back to the provider they came from: others may refuse them.
    """
    clean = {k: v for k, v in message.items() if k != "model"}
    if clean.get("tool_calls") and message.get("model") not in own:
        clean["tool_calls"] = [
            {k: call[k] for k in _CALL_FIELDS if k in call} for call in clean["tool_calls"]
        ]
    return clean


class OpenAICompatible:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float,
        attempts: int = ATTEMPTS,
        siblings: frozenset[str] = frozenset(),
    ):
        self.model = model
        self.own = siblings | {model}  # models of this same provider
        self.attempts = attempts
        # Retries are ours, so that waits are bounded and logged.
        self.client = AsyncOpenAI(
            base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0
        )

    async def stream(self, messages, tools):
        for attempt in range(1, self.attempts + 1):
            started = False
            try:
                async for piece in self._once(messages, tools):
                    started = True
                    yield piece
                return
            except (RateLimitError, APIConnectionError, InternalServerError) as exc:
                wait = _retry_after(exc) or 2 ** (attempt - 1) + random.random()
                logger.warning("llm attempt %d failed (%s)", attempt, type(exc).__name__)
                # Text already streamed cannot be taken back, so only a clean start is retried.
                if started or attempt == self.attempts or wait > MAX_WAIT:
                    busy = isinstance(exc, RateLimitError)
                    if busy:
                        message = "The AI service is busy. Try again in a minute."
                        raise LLMError(message, "LLM_BUSY", down=True) from None
                    message = "The AI service is not responding. Try again."
                    raise LLMError(message, down=True) from None
            except OpenAIError as exc:
                # The status only: error bodies can repeat the prompt.
                status = exc.status_code if isinstance(exc, APIStatusError) else "-"
                logger.error("llm call failed (%s, status %s)", type(exc).__name__, status)
                raise LLMError("The AI service rejected the request.") from None
            await asyncio.sleep(wait)

    async def _once(self, messages, tools):
        began = time.monotonic()
        extra = {"tools": tools} if tools else {}
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[_for_provider(m, self.own) for m in messages],
            stream=True,
            stream_options={"include_usage": True},
            **extra,
        )
        reply = Reply(usage=Usage(model=self.model))
        slots: dict[int, dict[str, Any]] = {}
        async for chunk in response:
            if chunk.usage:
                reply.usage.prompt_tokens = chunk.usage.prompt_tokens or 0
                # Some providers report thinking tokens only in the total, and bill them as output.
                thinking = (chunk.usage.total_tokens or 0) - reply.usage.prompt_tokens
                shown = chunk.usage.completion_tokens or 0
                reply.usage.completion_tokens = max(shown, thinking)
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                reply.text += delta.content
                yield delta.content
            for part in delta.tool_calls or []:
                self._merge(reply.tool_calls, slots, part)
        reply.usage.latency_ms = round((time.monotonic() - began) * 1000)
        logger.info(
            "llm call model=%s prompt=%d completion=%d ms=%d",
            self.model,
            reply.usage.prompt_tokens,
            reply.usage.completion_tokens,
            reply.usage.latency_ms,
        )
        yield reply

    @staticmethod
    def _merge(calls: list[dict[str, Any]], slots: dict[int, dict[str, Any]], part: Any) -> None:
        slot = slots.get(part.index)
        # Some providers send every parallel call with the same index but a new id.
        if slot is None or (part.id and slot["id"] and part.id != slot["id"]):
            slot = {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}
            slots[part.index] = slot
            calls.append(slot)
        slot["id"] = slot["id"] or part.id or ""
        slot.update(part.model_extra or {})
        if part.function:
            slot["function"]["name"] = slot["function"]["name"] or part.function.name or ""
            slot["function"]["arguments"] += part.function.arguments or ""


class WithBackup:
    """The main model, and a second one for when the first is rate limited or down.

    Only the text generator changes. The agent's gates run on whatever either model asks for.
    """

    def __init__(
        self,
        main: OpenAICompatible,
        backup: OpenAICompatible,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.main, self.backup, self.clock = main, backup, clock
        self._main_rests_until = 0.0

    def _backup_began_this_turn(self, messages: list[dict[str, Any]]) -> bool:
        for message in reversed(messages):
            if message["role"] == "user":
                return False
            if message["role"] == "assistant":
                return message.get("model") not in self.main.own
        return False

    def _order(self, messages: list[dict[str, Any]]) -> list[LLM]:
        # Gemini refuses tool calls of the current turn that lack its own signature, so a turn
        # that the backup has taken over is also finished by it.
        if self._backup_began_this_turn(messages):
            return [self.backup]
        if self.clock() < self._main_rests_until:  # do not wait for the same failure every time
            return [self.backup, self.main]
        return [self.main, self.backup]

    async def stream(self, messages, tools):
        failure: LLMError | None = None
        for llm in self._order(messages):
            started = False
            try:
                async for piece in llm.stream(messages, tools):
                    started = True
                    yield piece
                return
            except LLMError as exc:
                if llm is self.main and exc.down:
                    self._main_rests_until = self.clock() + MAIN_REST_SECONDS
                # Text already streamed cannot be taken back, and a request that the main model
                # rejects is a mistake of ours, which another model must not hide.
                if started or (llm is self.main and not exc.down):
                    raise
                if failure is None or llm is self.main:
                    failure = exc  # the main model's failure is the one worth reporting
                logger.warning("%s model failed", "main" if llm is self.main else "backup")
        raise failure


@lru_cache
def _client(base_url: str, api_key: str, model: str, timeout: float) -> OpenAICompatible:
    return OpenAICompatible(base_url, api_key, model, timeout)


@lru_cache
def _with_backup(main: tuple[str, str, str], backup: tuple[str, str, str], timeout: float):
    # One attempt on the main model: with a backup ready, waiting and retrying only costs time.
    same_provider = main[0].rstrip("/") == backup[0].rstrip("/")
    siblings = frozenset({main[2], backup[2]} if same_provider else ())
    return WithBackup(
        OpenAICompatible(*main, timeout, attempts=1, siblings=siblings),
        OpenAICompatible(*backup, timeout, siblings=siblings),
    )


def get_llm() -> LLM:
    settings = get_settings()
    key = settings.llm_api_key.get_secret_value()
    if not (settings.llm_base_url and key and settings.llm_model):
        raise AppError(
            "LLM_NOT_CONFIGURED",
            "The chat assistant is not configured on this server.",
            "Set LLM_BASE_URL, LLM_API_KEY and LLM_MODEL.",
            503,
        )
    main = (settings.llm_base_url, key, settings.llm_model)
    if not settings.has_fallback:
        return _client(*main, settings.llm_timeout_seconds)
    backup = (
        settings.llm_fallback_base_url,
        settings.llm_fallback_api_key.get_secret_value(),
        settings.llm_fallback_model,
    )
    return _with_backup(main, backup, settings.llm_timeout_seconds)
