"""Runs before every server start: migrate, and seed only if the dataset is not loaded yet.

A free host restarts the server after each sleep, so a full re-seed here would make every
wake-up more than a minute longer. `python -m scripts.seed` still forces one.
"""

import logging

from alembic import command
from alembic.config import Config

from app.config import REPO_ROOT
from app.db import get_sessionmaker
from scripts.seed import EXPECTED, current_counts, seed

logger = logging.getLogger("release")


def main() -> None:
    command.upgrade(Config(str(REPO_ROOT / "backend" / "alembic.ini")), "head")
    with get_sessionmaker()() as db:
        if current_counts(db) == EXPECTED:
            logger.warning("dataset already loaded, seed skipped")
        else:
            logger.warning("seeded %s", seed(db))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
