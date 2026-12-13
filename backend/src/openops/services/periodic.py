"""Background tasks run by the application lifespan (offline detection, retention)."""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable

log = logging.getLogger("openops")


async def run_periodic(
    task: Callable[[], Awaitable[object]],
    *,
    name: str,
    interval_s: float,
    stop: asyncio.Event,
    timeout_s: float = 60.0,
) -> None:
    """Run `task` now and then every `interval_s` until `stop` is set.

    Errors are logged, not fatal; a task that hangs (a stuck connection or lock) is
    cancelled after `timeout_s` so it runs again on the next round.
    """
    while not stop.is_set():
        try:
            await asyncio.wait_for(task(), timeout=timeout_s)
        except Exception:
            log.exception("%s failed", name)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval_s)
