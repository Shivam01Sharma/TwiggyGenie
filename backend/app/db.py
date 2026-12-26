import ssl
from collections.abc import Iterator
from datetime import UTC, datetime
from functools import lru_cache

from sqlalchemy import DateTime, Engine, create_engine, event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from app.config import get_settings


class Base(DeclarativeBase):
    pass


class UTCDateTime(TypeDecorator):
    """Aware UTC datetimes on every backend (SQLite drops the timezone)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime; use utcnow()")
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def utcnow() -> datetime:
    return datetime.now(UTC)


def engine_args(raw_url: str) -> tuple[URL, dict]:
    """Accept a plain Neon URL and adapt it to pg8000, which takes TLS as an ssl_context."""
    url = make_url(raw_url)
    if url.get_backend_name() == "sqlite":
        return url, {}
    if url.drivername not in ("postgres", "postgresql", "postgresql+pg8000"):
        raise ValueError(f"unsupported database driver: {url.drivername}")
    sslmode = url.query.get("sslmode")
    url = url.set(drivername="postgresql+pg8000").difference_update_query(
        ["sslmode", "channel_binding"]
    )
    # Verified TLS unless explicitly disabled (local servers only).
    context = None if sslmode == "disable" else ssl.create_default_context()
    return url, {"connect_args": {"ssl_context": context}, "pool_recycle": 300}


def _enable_sqlite_fks(dbapi_connection, _record) -> None:
    dbapi_connection.execute("PRAGMA foreign_keys=ON")


@lru_cache
def get_engine() -> Engine:
    url, kwargs = engine_args(get_settings().database_url)
    # Errors end up in the log, and their parameters can be emails, addresses or hashes.
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True, **kwargs)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_fks)
    return engine


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session
