"""cgroup v2 detection and readers (see ADR-0003).

The agent reports cgroup-scoped values only when its own cgroup has a CPU or memory
limit. This logic is generic: it applies to containers and to limited systemd units.
"""

import os
from pathlib import Path

from openops_agent.procfs import PROC, read_host_memory

CGROUP_ROOT = Path("/sys/fs/cgroup")


def _read(path: Path) -> str:
    return path.read_text().strip()


def _is_limited(cg: Path) -> bool:
    cpu_quota = _read(cg / "cpu.max").split()[0] if (cg / "cpu.max").exists() else "max"
    memory_max = _read(cg / "memory.max") if (cg / "memory.max").exists() else "max"
    return cpu_quota != "max" or memory_max != "max"


def detect_cgroup(proc_root: Path = PROC, cgroup_root: Path = CGROUP_ROOT) -> Path | None:
    """Return the agent's cgroup v2 directory if it has CPU or memory limits, else None."""
    try:
        lines = (proc_root / "self" / "cgroup").read_text().splitlines()
    except OSError:
        return None
    v2_paths = [line[3:] for line in lines if line.startswith("0::")]
    if not v2_paths:
        return None
    candidate = cgroup_root / v2_paths[0].lstrip("/")
    if not (candidate / "cpu.stat").exists():
        # With a cgroup namespace or a container mount, the agent's own cgroup is the
        # mount root even when /proc/self/cgroup shows a longer path.
        candidate = cgroup_root
    if not (candidate / "cpu.stat").exists():
        return None
    return candidate if _is_limited(candidate) else None


def read_cgroup_cpu_usage_usec(cg: Path) -> int:
    for line in (cg / "cpu.stat").read_text().splitlines():
        key, _, value = line.partition(" ")
        if key == "usage_usec":
            return int(value)
    raise ValueError("usage_usec missing from cpu.stat")


def _count_cpus(cpuset: str) -> int:
    count = 0
    for part in cpuset.split(","):
        if "-" in part:
            low, high = part.split("-")
            count += int(high) - int(low) + 1
        elif part:
            count += 1
    return count


def effective_cpus(cg: Path) -> float:
    """CPUs available to the cgroup: quota/period, else the cpuset size, else all CPUs."""
    quota, _, period = _read(cg / "cpu.max").partition(" ")
    if quota != "max":
        return int(quota) / int(period)
    cpuset = cg / "cpuset.cpus.effective"
    if cpuset.exists() and _read(cpuset):
        return float(_count_cpus(_read(cpuset)))
    return float(os.cpu_count() or 1)


def read_cgroup_memory(cg: Path, proc_root: Path = PROC) -> tuple[int, int]:
    """Return (used, limit) in bytes. Used excludes reclaimable page cache (inactive_file),
    matching `docker stats`. Without a memory limit, the limit is the host's MemTotal."""
    current = int(_read(cg / "memory.current"))
    inactive_file = 0
    for line in (cg / "memory.stat").read_text().splitlines():
        key, _, value = line.partition(" ")
        if key == "inactive_file":
            inactive_file = int(value)
    raw_limit = _read(cg / "memory.max")
    limit = read_host_memory(proc_root)[1] if raw_limit == "max" else int(raw_limit)
    return max(0, current - inactive_file), limit
