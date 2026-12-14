"""Compose the individual readers into one scoped sample."""

import os
import socket
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import openops_agent
from openops_agent.cgroup import (
    CGROUP_ROOT,
    cpu_quota,
    detect_cgroup,
    effective_cpus,
    memory_max,
    read_cgroup_cpu_usage_usec,
    read_cgroup_memory,
)
from openops_agent.checks import run_check
from openops_agent.config import CheckConfig
from openops_agent.cpu import CpuSampler
from openops_agent.disk import read_disk_usage
from openops_agent.model import DiskUsage, LimitSource, Sample, Scope, SystemInfo
from openops_agent.procfs import (
    ETC,
    PROC,
    read_host_cpu_times,
    read_host_memory,
    read_init_uptime,
    read_net_bytes,
    read_os_name,
    read_uptime,
)

READ_ERRORS = (OSError, ValueError, KeyError, IndexError)


class Collector:
    """Collects samples in the scope detected once at start-up (host or limited cgroup)."""

    def __init__(
        self,
        mounts: Sequence[str] = ("/",),
        proc_root: Path = PROC,
        cgroup_root: Path = CGROUP_ROOT,
        etc_root: Path = ETC,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        clk_tck: int | None = None,
        checks: Sequence[CheckConfig] = (),
        interval_s: int | None = None,
    ) -> None:
        self._interval_s = interval_s
        self._mounts = tuple(mounts)
        self._checks = tuple(checks)
        self._proc = proc_root
        self._etc = etc_root
        self._clock = clock
        self._now = now
        self._clk_tck = clk_tck
        self._started = clock()
        self._mono = self._started
        self._scope_error: str | None = None
        try:
            self._cgroup = detect_cgroup(proc_root, cgroup_root)
            cgroup_cpus = None if self._cgroup is None else effective_cpus(self._cgroup)
        except READ_ERRORS as exc:
            # Unreadable cgroup files must never stop collection: fall back to host scope.
            self._cgroup, cgroup_cpus = None, None
            self._scope_error = f"{type(exc).__name__}: {exc} (falling back to host scope)"
        self.scope: Scope = "host" if self._cgroup is None else "cgroup"
        if self._cgroup is None or cgroup_cpus is None:
            self.cpu_limit: float | None = None
            self.cpu_limit_source: LimitSource | None = None
            self._cpu = CpuSampler(read_host=lambda: read_host_cpu_times(proc_root))
        else:
            cg = self._cgroup
            self.cpu_limit = cgroup_cpus
            self.cpu_limit_source = "cgroup" if cpu_quota(cg) is not None else "host"
            self._cpu = CpuSampler(
                read_cgroup_usec=lambda: read_cgroup_cpu_usage_usec(cg),
                cpus=self.cpu_limit,
                clock=lambda: self._mono,
            )

    def _system(self) -> SystemInfo:
        return SystemInfo(
            hostname=socket.gethostname(),
            os_name=read_os_name(self._etc),
            kernel=os.uname().release,
            agent_version=openops_agent.__version__,
        )

    def collect(self) -> Sample:
        self._mono = self._clock()
        errors: dict[str, str] = {}
        if self._scope_error is not None:
            errors["scope"] = self._scope_error

        def attempt[T](name: str, read: Callable[[], T]) -> T | None:
            try:
                return read()
            except READ_ERRORS as exc:
                errors[name] = f"{type(exc).__name__}: {exc}"
                return None

        cpu_pct = attempt("cpu", self._cpu.sample)
        mem_source: LimitSource = "host"
        if self._cgroup is None:
            memory = attempt("memory", lambda: read_host_memory(self._proc))
        else:
            cg = self._cgroup
            memory = attempt("memory", lambda: read_cgroup_memory(cg, self._proc))
            if attempt("memory", lambda: memory_max(cg)) is not None:
                mem_source = "cgroup"
        network = attempt("network", lambda: read_net_bytes(self._proc))
        host_uptime = attempt("uptime", lambda: read_uptime(self._proc))
        init_uptime = (
            None
            if host_uptime is None
            else attempt(
                "init_uptime",
                lambda: read_init_uptime(
                    self._proc, host_uptime_s=host_uptime, clk_tck=self._clk_tck
                ),
            )
        )
        disks: list[DiskUsage] = []
        for mount in self._mounts:
            usage = attempt(f"disk:{mount}", partial(read_disk_usage, mount))
            if usage is not None:
                disks.append(usage)

        return Sample(
            ts=self._now(),
            scope=self.scope,
            cpu_pct=cpu_pct,
            cpu_limit=self.cpu_limit,
            cpu_limit_source=self.cpu_limit_source,
            mem_used_bytes=None if memory is None else memory[0],
            mem_limit_bytes=None if memory is None else memory[1],
            mem_limit_source=None if memory is None else mem_source,
            net_rx_bytes=None if network is None else network[0],
            net_tx_bytes=None if network is None else network[1],
            host_uptime_s=host_uptime,
            init_uptime_s=init_uptime,
            agent_uptime_s=self._mono - self._started,
            disks=tuple(disks),
            system=self._system(),
            errors=errors,
            checks=tuple(run_check(check, self._proc) for check in self._checks),
            interval_s=self._interval_s,
        )
