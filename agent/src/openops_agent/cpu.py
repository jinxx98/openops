"""CPU utilisation from the difference between two counter readings."""

import time
from collections.abc import Callable

from openops_agent.procfs import CpuTimes


class CpuSampler:
    """Turns cumulative CPU counters into a percentage of the available CPU.

    Host scope uses /proc/stat busy/total ticks over all cores. Cgroup scope uses the
    cgroup's consumed CPU time against wall time multiplied by its effective CPUs, so
    100 % means "the whole limit", not "the whole machine".
    """

    def __init__(
        self,
        read_host: Callable[[], CpuTimes] | None = None,
        read_cgroup_usec: Callable[[], int] | None = None,
        cpus: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if (read_host is None) == (read_cgroup_usec is None):
            raise ValueError("exactly one of read_host and read_cgroup_usec must be given")
        self._read_host = read_host
        self._read_cgroup_usec = read_cgroup_usec
        self._cpus = cpus
        self._clock = clock
        self._previous: tuple[float, float] | None = None

    def _reading(self) -> tuple[float, float]:
        """Return (busy, capacity) as cumulative values in a common unit."""
        if self._read_host is not None:
            times = self._read_host()
            return float(times.busy), float(times.total)
        assert self._read_cgroup_usec is not None
        usage_usec = self._read_cgroup_usec()
        return float(usage_usec), self._clock() * 1_000_000 * self._cpus

    def sample(self) -> float | None:
        current = self._reading()
        previous, self._previous = self._previous, current
        if previous is None:
            return None
        busy = current[0] - previous[0]
        capacity = current[1] - previous[1]
        if busy < 0 or capacity <= 0:
            return None
        return min(100.0, max(0.0, 100.0 * busy / capacity))
