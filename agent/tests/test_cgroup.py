from pathlib import Path

from openops_agent.cgroup import (
    detect_cgroup,
    effective_cpus,
    read_cgroup_cpu_usage_usec,
    read_cgroup_memory,
)

from .fixtures import write_tree

LIMITED = {"cpu.max": "100000 100000\n", "memory.max": "max\n", "cpu.stat": "usage_usec 42\n"}
UNLIMITED = {"cpu.max": "max 100000\n", "memory.max": "max\n", "cpu.stat": "usage_usec 42\n"}


def cgroup_files(prefix: str, files: dict[str, str]) -> dict[str, str]:
    return {f"{prefix}/{name}": content for name, content in files.items()}


def test_detect_limited_cgroup(tmp_path: Path) -> None:
    proc, cg = tmp_path / "proc", tmp_path / "cg"
    write_tree(proc, {"self/cgroup": "0::/system.slice/x\n"})
    write_tree(cg, cgroup_files("system.slice/x", LIMITED))
    assert detect_cgroup(proc, cg) == cg / "system.slice/x"


def test_detect_cgroup_namespace_root(tmp_path: Path) -> None:
    proc, cg = tmp_path / "proc", tmp_path / "cg"
    write_tree(proc, {"self/cgroup": "0::/\n"})
    write_tree(cg, LIMITED)
    assert detect_cgroup(proc, cg) == cg


def test_detect_falls_back_to_mount_root_when_path_not_visible(tmp_path: Path) -> None:
    proc, cg = tmp_path / "proc", tmp_path / "cg"
    write_tree(proc, {"self/cgroup": "0::/docker/abc\n"})
    write_tree(cg, LIMITED)
    assert detect_cgroup(proc, cg) == cg


def test_detect_memory_limit_only(tmp_path: Path) -> None:
    proc, cg = tmp_path / "proc", tmp_path / "cg"
    write_tree(proc, {"self/cgroup": "0::/\n"})
    write_tree(cg, {**UNLIMITED, "memory.max": "536870912\n"})
    assert detect_cgroup(proc, cg) == cg


def test_detect_unlimited_returns_none(tmp_path: Path) -> None:
    proc, cg = tmp_path / "proc", tmp_path / "cg"
    write_tree(proc, {"self/cgroup": "0::/\n"})
    write_tree(cg, UNLIMITED)
    assert detect_cgroup(proc, cg) is None


def test_detect_without_cgroup_v2_returns_none(tmp_path: Path) -> None:
    proc, cg = tmp_path / "proc", tmp_path / "cg"
    write_tree(proc, {"self/cgroup": "4:memory:/x\n3:cpu,cpuacct:/x\n"})
    assert detect_cgroup(proc, cg) is None
    assert detect_cgroup(tmp_path / "missing", cg) is None


def test_cpu_usage_usec(tmp_path: Path) -> None:
    write_tree(tmp_path, {"cpu.stat": "usage_usec 123456\nuser_usec 1\nsystem_usec 2\n"})
    assert read_cgroup_cpu_usage_usec(tmp_path) == 123456


def test_effective_cpus_from_quota(tmp_path: Path) -> None:
    write_tree(tmp_path, {"cpu.max": "50000 100000\n"})
    assert effective_cpus(tmp_path) == 0.5


def test_effective_cpus_from_cpuset(tmp_path: Path) -> None:
    write_tree(tmp_path, {"cpu.max": "max 100000\n", "cpuset.cpus.effective": "0-3,6\n"})
    assert effective_cpus(tmp_path) == 5.0


def test_cgroup_memory_subtracts_inactive_file(tmp_path: Path) -> None:
    write_tree(
        tmp_path,
        {
            "memory.current": "600\n",
            "memory.max": "1000\n",
            "memory.stat": "anon 400\ninactive_file 100\n",
        },
    )
    assert read_cgroup_memory(tmp_path, tmp_path / "proc") == (500, 1000)


def test_memory_unlimited_falls_back_to_host_total(tmp_path: Path) -> None:
    cg, proc = tmp_path / "cg", tmp_path / "proc"
    write_tree(
        cg, {"memory.current": "600\n", "memory.max": "max\n", "memory.stat": "inactive_file 0\n"}
    )
    write_tree(proc, {"meminfo": "MemTotal: 2048 kB\nMemAvailable: 1024 kB\n"})
    assert read_cgroup_memory(cg, proc) == (600, 2_097_152)
