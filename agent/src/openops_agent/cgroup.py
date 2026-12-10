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


def cpu_quota(cg: Path) -> float | None:
    """CPUs allowed by cpu.max (quota / period), or None when unlimited or absent.

    cpu.max is absent when the cpu controller is not enabled for this cgroup, which is
    common for rootless containers. Malformed content raises ValueError.
    """
    path = cg / "cpu.max"
    if not path.exists():
        return None
    parts = _read(path).split()
    if len(parts) != 2:
        raise ValueError(f"unexpected cpu.max content: {' '.join(parts)!r}")
    quota, period = parts
    return None if quota == "max" else int(quota) / int(period)


def memory_max(cg: Path) -> int | None:
    """Bytes allowed by memory.max, or None when unlimited or absent."""
    path = cg / "memory.max"
    if not path.exists():
        return None
    raw = _read(path)
    return None if raw == "max" else int(raw)


def _is_limited(cg: Path) -> bool:
    return cpu_quota(cg) is not None or memory_max(cg) is not None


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
    quota = cpu_quota(cg)
    if quota is not None:
        return quota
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
    cgroup_limit = memory_max(cg)
    limit = read_host_memory(proc_root)[1] if cgroup_limit is None else cgroup_limit
    return max(0, current - inactive_file), limit
