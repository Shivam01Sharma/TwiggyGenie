"""The optional backup model. No real provider is ever called here."""

from app.config import Settings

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
