"""Readers for host-level metrics exposed by the Linux /proc filesystem.

Every reader takes the filesystem root as a parameter so tests can use fixture trees.
"""

import os
from dataclasses import dataclass
from pathlib import Path

PROC = Path("/proc")
ETC = Path("/etc")


@dataclass(frozen=True)
class CpuTimes:
    """Aggregate CPU time over all cores, in clock ticks."""

    busy: int
    total: int


def read_host_cpu_times(proc_root: Path = PROC) -> CpuTimes:
    for line in (proc_root / "stat").read_text().splitlines():
        if line.startswith("cpu "):
            # user nice system idle iowait irq softirq steal (guest time is included in user)
            values = [int(v) for v in line.split()[1:9]]
            idle = values[3] + values[4]
            total = sum(values)
            return CpuTimes(busy=total - idle, total=total)
    raise ValueError("no aggregate 'cpu' line in stat")


def read_host_memory(proc_root: Path = PROC) -> tuple[int, int]:
    """Return (used, total) in bytes, where used = MemTotal - MemAvailable."""
    fields: dict[str, int] = {}
    for line in (proc_root / "meminfo").read_text().splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts:
            fields[key] = int(parts[0]) * 1024
    total = fields["MemTotal"]
    return total - fields["MemAvailable"], total


def read_uptime(proc_root: Path = PROC) -> float:
    """Kernel uptime in seconds. Inside a container this is still the host kernel's."""
    return float((proc_root / "uptime").read_text().split()[0])


def read_init_uptime(
    proc_root: Path = PROC,
    *,
    host_uptime_s: float,
    clk_tck: int | None = None,
) -> float:
    """Seconds since PID 1 of the current PID namespace started.

    Inside a container this is the container's uptime; on a host it is close to boot time.
    """
    ticks = clk_tck if clk_tck is not None else os.sysconf("SC_CLK_TCK")
    stat = (proc_root / "1" / "stat").read_text()
    # The command name (field 2) may contain spaces, so split after its closing parenthesis.
    fields_from_state = stat.rsplit(")", 1)[1].split()
    start_ticks = int(fields_from_state[19])  # field 22 overall: starttime
    return max(0.0, host_uptime_s - start_ticks / ticks)


def read_net_bytes(proc_root: Path = PROC) -> tuple[int, int]:
    """Return (received, transmitted) bytes summed over all interfaces except loopback.

    /proc/net/dev is per network namespace, so inside a container it describes the container.
    """
    rx = tx = 0
    for line in (proc_root / "net" / "dev").read_text().splitlines()[2:]:
        name, _, data = line.partition(":")
        if name.strip() == "lo":
            continue
        values = data.split()
        rx += int(values[0])
        tx += int(values[8])
    return rx, tx


def read_os_name(etc_root: Path = ETC) -> str:
    try:
        content = (etc_root / "os-release").read_text()
    except FileNotFoundError:
        return "Linux"
    for line in content.splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    return "Linux"
