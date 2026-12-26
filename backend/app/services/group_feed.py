"""Tells open event streams that a group changed.

In memory, like the rate limits: there is one server process. Streams also look at the database
every few seconds, so a change made elsewhere (an expiry, a closing kitchen) is only later.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Lock

_lock = Lock()
_watched: dict[str, list[int]] = {}  # group id: [open streams, changes so far]


def changed(group_id: str) -> None:
    """Call after the commit, from any thread."""
    with _lock:
        if group_id in _watched:
            _watched[group_id][1] += 1


@contextmanager
def watch(group_id: str) -> Iterator[Callable[[], int]]:
    """Gives a cheap counter of changes. Groups that nobody watches take no memory."""
    with _lock:
        entry = _watched.setdefault(group_id, [0, 0])
        entry[0] += 1
    try:
        yield lambda: entry[1]
    finally:
        with _lock:
            entry[0] -= 1
            if not entry[0]:
                del _watched[group_id]
