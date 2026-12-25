"""The optional backup model. No real provider is ever called here."""

import pytest

from app.agent import llm as llm_module
from app.agent.llm import LLMError, OpenAICompatible, Reply, Usage, WithBackup, get_llm
from app.config import Settings

pytestmark = pytest.mark.anyio

BACKUP = {
    "llm_fallback_base_url": "https://backup.example.com/v1",
    "llm_fallback_api_key": "backup-secret",
    "llm_fallback_model": "backup-model",
}


def settings(**values) -> Settings:
    """Settings that ignore the developer's own .env."""
    return Settings(_env_file=None, database_url="sqlite://", **values)


def test_the_backup_is_off_until_all_three_settings_are_there():
    assert not settings().has_fallback
    for name in BACKUP:
        assert not settings(**BACKUP | {name: ""}).has_fallback
    ready = settings(**BACKUP)
    assert ready.has_fallback
    assert "backup-secret" not in repr(ready)


@pytest.fixture
def anyio_backend():
    return "asyncio"


BUSY = LLMError("busy", "LLM_BUSY", down=True)
DOWN = LLMError("no answer", down=True)
REJECTED = LLMError("rejected")


class Model:
    """Answers with its own name, or fails: before the first word, or after it."""

    def __init__(self, name, failure=None, words_first=False):
        self.own = {name}
        self.name, self.failure, self.words_first = name, failure, words_first
        self.calls = 0

    async def stream(self, messages, tools):
        self.calls += 1
        if self.words_first or not self.failure:
            yield self.name
        if self.failure:
            raise self.failure
        yield Reply(self.name, [], Usage(model=self.name))


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


async def answer(llm, messages=()) -> str:
    return [piece async for piece in llm.stream(list(messages), [])][-1].usage.model


async def test_the_backup_is_not_used_while_the_main_model_works():
    main, backup = Model("main"), Model("backup")
    assert await answer(WithBackup(main, backup)) == "main"
    assert backup.calls == 0


@pytest.mark.parametrize("failure", [BUSY, DOWN], ids=["rate limited", "down"])
async def test_the_backup_answers_then_the_main_model_returns(failure):
    main, backup, clock = Model("main", failure), Model("backup"), Clock()
    llm = WithBackup(main, backup, clock)
    assert await answer(llm) == "backup"
    assert await answer(llm) == "backup"
    assert main.calls == 1  # it rests, instead of failing again on every call
    main.failure = None
    clock.now += llm_module.MAIN_REST_SECONDS
    assert await answer(llm) == "main"


async def test_a_rejected_request_or_a_half_answer_is_not_passed_on():
    for main in (Model("main", REJECTED), Model("main", BUSY, words_first=True)):
        backup = Model("backup")
        with pytest.raises(LLMError) as failed:
            await answer(WithBackup(main, backup))
        assert failed.value is main.failure and backup.calls == 0


async def test_both_failing_reports_the_main_failure_every_time():
    main, backup = Model("main", BUSY), Model("backup", REJECTED)
    llm = WithBackup(main, backup)
    for _ in range(2):  # the second time the backup is asked first
        with pytest.raises(LLMError) as failed:
            await answer(llm)
        assert failed.value.code == "LLM_BUSY"
    assert (main.calls, backup.calls) == (2, 2)


def test_which_client_the_settings_give(monkeypatch):
    main = {"llm_base_url": "https://m.example.com/", "llm_api_key": "k", "llm_model": "main"}
    current = settings(**main)
    monkeypatch.setattr(llm_module, "get_settings", lambda: current)
    alone = get_llm()
    assert isinstance(alone, OpenAICompatible) and alone.attempts == llm_module.ATTEMPTS
    current = settings(**main, **BACKUP)
    both = get_llm()
    assert isinstance(both, WithBackup) and both is get_llm()  # one object remembers the rest
    assert (both.main.model, both.main.attempts) == ("main", 1)
    assert (both.backup.model, both.backup.attempts) == ("backup-model", llm_module.ATTEMPTS)
    assert (both.main.own, both.backup.own) == ({"main"}, {"backup-model"})
    current = settings(**main, **BACKUP | {"llm_fallback_base_url": "https://m.example.com"})
    assert get_llm().main.own == get_llm().backup.own == {"main", "backup-model"}


async def test_a_turn_begun_by_the_backup_is_finished_by_it():
    main, backup = Model("main"), Model("backup")
    llm = WithBackup(main, backup)
    begun = [
        {"role": "user", "content": "a dosa"},
        {"role": "assistant", "content": None, "tool_calls": [{}], "model": "backup"},
        {"role": "tool", "tool_call_id": "a", "content": "{}"},
    ]
    assert await answer(llm, begun) == "backup"
    assert await answer(llm, [*begun, {"role": "user", "content": "yes"}]) == "main"
    main.own = {"main", "backup"}  # the same provider reads its own signatures
    assert await answer(llm, begun) == "main"


def test_provider_extras_only_go_back_to_their_own_provider():
    call = {"id": "a", "type": "function", "function": {"name": "view_cart", "arguments": "{}"}}
    saved = {"role": "assistant", "content": None, "model": "main"}
    saved["tool_calls"] = [call | {"extra_content": {"sig": "s"}}]
    sent = {"role": "assistant", "content": None}
    own = llm_module._for_provider(saved, frozenset({"main"}))
    assert own == sent | {"tool_calls": saved["tool_calls"]}
    other = llm_module._for_provider(saved, frozenset({"backup"}))
    assert other == sent | {"tool_calls": [call]}
    assert "extra_content" in saved["tool_calls"][0]  # the history itself stays complete
