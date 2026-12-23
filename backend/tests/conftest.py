import os
import tempfile
from pathlib import Path

# Set before app imports. Overrides .env, so tests can never touch the real database.
_tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp.name).as_posix()}/test.db"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import get_engine, get_sessionmaker  # noqa: E402
from app.main import app  # noqa: E402
from app.services.rate_limit import login_by_account, login_by_ip  # noqa: E402

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture(scope="session", autouse=True)
def database():
    """Build the schema through the real migration, not create_all."""
    config = Config(str(ALEMBIC_INI))
    command.upgrade(config, "head")
    yield config
    get_engine().dispose()


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    login_by_account.clear()
    login_by_ip.clear()


@pytest.fixture
def db():
    with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def client():
    return TestClient(app)
