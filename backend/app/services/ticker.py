"""Background thread that persists order events as the simulated delivery moves on."""

import logging
import threading

from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.db import get_sessionmaker
from app.services.orders import advance_orders, order_placed

logger = logging.getLogger(__name__)


class Ticker:
    """Polls only while orders are in progress, so an idle database can go to sleep."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="order-ticker", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        order_placed.set()
        self._thread.join(timeout=10)

    def _run(self) -> None:
        while not self._stop.is_set():
            order_placed.clear()  # before the query, so a new order is never missed
            try:
                with get_sessionmaker()() as db:
                    active = advance_orders(db)
            except SQLAlchemyError as exc:
                logger.error("order ticker: database error (%s)", type(exc).__name__)
                active = 1  # retry
            if self._stop.is_set():
                return
            if active:
                self._stop.wait(get_settings().order_tick_seconds)
            else:
                order_placed.wait()
