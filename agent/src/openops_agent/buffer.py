"""Bounded in-memory sample buffer.

It survives a backend outage but not an agent restart: there is no disk persistence.
When full, the oldest samples are dropped so the most recent state is kept.
"""

from collections import deque
from typing import Any


class SampleBuffer:
    def __init__(self, capacity: int) -> None:
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self._items: deque[dict[str, Any]] = deque()
        self._capacity = capacity
        self.dropped_total = 0

    def add(self, sample: dict[str, Any]) -> None:
        if len(self._items) == self._capacity:
            self._items.popleft()
            self.dropped_total += 1
        self._items.append(sample)

    def peek(self, n: int) -> list[dict[str, Any]]:
        return [self._items[i] for i in range(min(n, len(self._items)))]

    def drop(self, n: int) -> None:
        for _ in range(min(n, len(self._items))):
            self._items.popleft()

    def __len__(self) -> int:
        return len(self._items)
