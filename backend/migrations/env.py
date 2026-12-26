from logging.config import fileConfig

from alembic import context
from sqlalchemy import text

from app import models  # noqa: F401  (registers the tables)
from app.db import Base, UTCDateTime, get_engine

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)


def render_item(type_, obj, _autogen_context):
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


if context.is_offline_mode():
    raise SystemExit("offline migrations are not supported")

# The URL comes from settings (.env), never from alembic.ini.
with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_item=render_item)
    with context.begin_transaction():
        if connection.dialect.name == "postgresql":
            # Two servers may start on one database at the same time: the second one waits.
            connection.execute(text("SELECT pg_advisory_xact_lock(7494)"))
        context.run_migrations()
