"""In-memory throttling: sign-in failures per client address, ingest requests per agent key.

Kept in the process: correct for the single backend process of this project (documented
limitation); a shared store would be needed with several replicas.
"""

import math
import time
from collections import defaultdict, deque
from collections.abc import Callable


class LoginRateLimiter:
    def __init__(
        self,
        max_failures: int = 5,
        window_s: float = 300,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max = max_failures
        self._window = window_s
        self._clock = clock
        self._failures: defaultdict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str) -> deque[float]:
        attempts = self._failures[key]
        limit = self._clock() - self._window
        while attempts and attempts[0] <= limit:
            attempts.popleft()
        return attempts

    def blocked(self, key: str) -> bool:
        return len(self._prune(key)) >= self._max

    def record_failure(self, key: str) -> None:
        self._prune(key).append(self._clock())

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)


class RequestRateLimiter:
    """At most `max_requests` admitted requests per key in any `window_s` seconds.

    Refused requests do not use the budget, so a client that backs off and retries
    is admitted as soon as its oldest admitted request leaves the window.
    """

    def __init__(
        self,
        max_requests: int,
        window_s: float = 60,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max = max_requests
        self._window = window_s
        self._clock = clock
        self._admitted: defaultdict[str, deque[float]] = defaultdict(deque)

    def admit(self, key: str) -> int | None:
        """Record and admit a request (None), or refuse it with seconds to wait."""
        now = self._clock()
        admitted = self._admitted[key]
        while admitted and admitted[0] <= now - self._window:
            admitted.popleft()
        if len(admitted) >= self._max:
            return max(1, math.ceil(admitted[0] + self._window - now))
        admitted.append(now)
        return None
