import os
import secrets
import tempfile
import threading
import time
from pathlib import Path

# Set before app imports. Overrides .env, so by default tests use a temporary SQLite file.
# TEST_ON_POSTGRES=1 uses the .env database instead, inside a new schema that is dropped after.
_tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
PG_SCHEMA = f"test_{secrets.token_hex(6)}" if os.environ.get("TEST_ON_POSTGRES") == "1" else None
if PG_SCHEMA:
    from app.config import Settings

    # A pooled connection can lose its search_path, so always connect directly.
    os.environ["DATABASE_URL"] = Settings().database_url.replace("-pooler.", ".", 1)
else:
    os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp.name).as_posix()}/test.db"

import httpx  # noqa: E402
import pytest  # noqa: E402
import uvicorn  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event, text  # noqa: E402

from app.db import engine_args, get_engine, get_sessionmaker  # noqa: E402
from app.main import app  # noqa: E402
from app.services.rate_limit import (  # noqa: E402
    attack_by_ip,
    attack_total,
    guest_by_ip,
    guest_total,
    login_by_account,
    login_by_ip,
    oauth_client_by_ip,
    oauth_client_total,
    oauth_request_by_ip,
    reset_by_ip,
    signup_by_ip,
)

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def _use_test_schema(connection, _record) -> None:
    """Only the test schema is on the path, so no query can reach the main tables."""
    cursor = connection.cursor()
    cursor.execute(f"SET search_path TO {PG_SCHEMA}")
    cursor.execute("SELECT current_schema()")
    assert cursor.fetchone()[0] == PG_SCHEMA
    cursor.close()
    connection.commit()  # a rollback would undo the SET


@pytest.fixture(scope="session")
def postgres_schema():
    if not PG_SCHEMA:
        yield
        return
    url, kwargs = engine_args(os.environ["DATABASE_URL"])
    admin = create_engine(url, **kwargs)
    with admin.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {PG_SCHEMA}"))
    try:
        event.listen(get_engine(), "connect", _use_test_schema)
        yield
    finally:
        get_engine().dispose()
        with admin.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {PG_SCHEMA} CASCADE"))
        admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def database(postgres_schema):
    """Build the schema through the real migration, not create_all."""
    config = Config(str(ALEMBIC_INI))
    command.upgrade(config, "head")
    yield config
    get_engine().dispose()


@pytest.fixture(scope="session")
def live_server(database):
    """The real app on a real port, as a deployed client would see it."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started:
        assert thread.is_alive() and time.monotonic() < deadline, "server did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(timeout=15)


@pytest.fixture
def running(live_server):
    """A client for tests that need /mcp. Starting the app a second time would stop it for both."""
    with httpx.Client(base_url=live_server, timeout=60) as http:
        yield http


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    login_by_account.clear()
    login_by_ip.clear()
    reset_by_ip.clear()
    signup_by_ip.clear()
    guest_by_ip.clear()
    guest_total.clear()
    attack_by_ip.clear()
    attack_total.clear()
    oauth_client_by_ip.clear()
    oauth_client_total.clear()
    oauth_request_by_ip.clear()


@pytest.fixture
def db():
    with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def client():
    return TestClient(app)
