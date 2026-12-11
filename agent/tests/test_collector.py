from datetime import UTC, datetime
from pathlib import Path

from openops_agent.collector import Collector

from .fixtures import write_tree
from .test_procfs import NET_DEV

NOW = datetime(2026, 12, 10, 14, 40, 12, tzinfo=UTC)
INIT_STAT = "1 (init) S 0 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 100 0 0\n"


def host_tree(root: Path, *, cgroup: dict[str, str]) -> tuple[Path, Path, Path]:
    proc, cg, etc = root / "proc", root / "cg", root / "etc"
    write_tree(
        proc,
        {
            "stat": "cpu  100 0 50 800 50 0 0 0 0 0\n",
            "meminfo": "MemTotal: 1000 kB\nMemAvailable: 250 kB\n",
            "uptime": "500.00 100.00\n",
            "1/stat": INIT_STAT,
            "net/dev": NET_DEV,
            "self/cgroup": "0::/\n",
        },
    )
    write_tree(cg, cgroup)
    write_tree(etc, {"os-release": 'PRETTY_NAME="Ubuntu 24.04.1 LTS"\n'})
    return proc, cg, etc


UNLIMITED = {"cpu.max": "max 100000\n", "memory.max": "max\n", "cpu.stat": "usage_usec 0\n"}
LIMITED = {
    "cpu.max": "50000 100000\n",
    "cpu.stat": "usage_usec 0\n",
    "memory.max": "536870912\n",
    "memory.current": "300000000\n",
    "memory.stat": "inactive_file 0\n",
}


def make_collector(tmp_path: Path, cgroup: dict[str, str], mounts: tuple[str, ...]) -> Collector:
    proc, cg, etc = host_tree(tmp_path, cgroup=cgroup)
    ticks = iter([0.0, 1.0, 2.0, 3.0, 4.0])
    return Collector(
        mounts=mounts,
        proc_root=proc,
        cgroup_root=cg,
        etc_root=etc,
        clock=lambda: next(ticks),
        now=lambda: NOW,
        clk_tck=100,
    )


def test_host_scope_sample(tmp_path: Path) -> None:
    collector = make_collector(tmp_path, UNLIMITED, (str(tmp_path),))
    first = collector.collect()
    assert first.scope == "host"
    assert first.cpu_pct is None
    assert first.cpu_limit is None
    assert (first.cpu_limit_source, first.mem_limit_source) == (None, "host")
    assert (first.mem_used_bytes, first.mem_limit_bytes) == (768_000, 1_024_000)
    assert (first.net_rx_bytes, first.net_tx_bytes) == (300, 30)
    assert first.host_uptime_s == 500.0
    assert first.init_uptime_s == 499.0
    assert first.system.os_name == "Ubuntu 24.04.1 LTS"
    assert [d.mount for d in first.disks] == [str(tmp_path)]
    assert first.errors == {}

    (tmp_path / "proc/stat").write_text("cpu  600 0 50 1300 50 0 0 0 0 0\n")
    assert collector.collect().cpu_pct == 50.0


def test_cgroup_scope_sample(tmp_path: Path) -> None:
    collector = make_collector(tmp_path, LIMITED, ())
    collector.collect()
    (tmp_path / "cg/cpu.stat").write_text("usage_usec 250000\n")
    sample = collector.collect()
    assert sample.scope == "cgroup"
    assert sample.cpu_limit == 0.5
    assert sample.cpu_pct == 50.0
    assert (sample.mem_used_bytes, sample.mem_limit_bytes) == (300_000_000, 536_870_912)
    assert (sample.cpu_limit_source, sample.mem_limit_source) == ("cgroup", "cgroup")


def test_cpu_only_limit_marks_memory_limit_as_host(tmp_path: Path) -> None:
    collector = make_collector(tmp_path, {**LIMITED, "memory.max": "max\n"}, ())
    sample = collector.collect()
    assert sample.mem_limit_bytes == 1_024_000
    assert (sample.cpu_limit_source, sample.mem_limit_source) == ("cgroup", "host")


def test_collector_records_errors_and_continues(tmp_path: Path) -> None:
    collector = make_collector(tmp_path, UNLIMITED, (str(tmp_path), "/does-not-exist"))
    (tmp_path / "proc/net/dev").unlink()
    sample = collector.collect()
    assert sample.net_rx_bytes is None and sample.net_tx_bytes is None
    assert set(sample.errors) == {"network", "disk:/does-not-exist"}
    assert [d.mount for d in sample.disks] == [str(tmp_path)]
    assert sample.mem_used_bytes == 768_000


def test_missing_init_stat_reports_error(tmp_path: Path) -> None:
    collector = make_collector(tmp_path, UNLIMITED, ())
    (tmp_path / "proc/1/stat").unlink()
    sample = collector.collect()
    assert sample.init_uptime_s is None
    assert set(sample.errors) == {"init_uptime"}
    assert sample.host_uptime_s == 500.0


MEMORY_ONLY_NO_CPU_CONTROLLER = {
    "cpu.stat": "usage_usec 0\n",
    "memory.max": "536870912\n",
    "memory.current": "100000000\n",
    "memory.stat": "inactive_file 0\n",
    "cpuset.cpus.effective": "0-1\n",
}


def test_memory_limit_without_cpu_controller_does_not_crash(tmp_path: Path) -> None:
    collector = make_collector(tmp_path, MEMORY_ONLY_NO_CPU_CONTROLLER, ())
    sample = collector.collect()
    assert sample.scope == "cgroup"
    assert sample.cpu_limit == 2.0
    assert sample.mem_limit_bytes == 536_870_912
    assert (sample.cpu_limit_source, sample.mem_limit_source) == ("host", "cgroup")


def test_malformed_cgroup_files_fall_back_to_host_scope(tmp_path: Path) -> None:
    collector = make_collector(tmp_path, {**UNLIMITED, "cpu.max": "\n", "memory.max": "lots\n"}, ())
    sample = collector.collect()
    assert sample.scope == "host"
    assert "scope" in sample.errors


def test_collector_runs_checks(tmp_path: Path) -> None:
    from openops_agent.config import CheckConfig

    proc, cg, etc = host_tree(tmp_path, cgroup=UNLIMITED)
    (proc / "42").mkdir()
    (proc / "42/comm").write_text("nginx\n")
    (proc / "42/cmdline").write_text("nginx\0")
    collector = Collector(
        mounts=(),
        proc_root=proc,
        cgroup_root=cg,
        etc_root=etc,
        checks=(CheckConfig("web", "process", "nginx"), CheckConfig("db", "process", "postgres")),
    )
    results = {c.name: c.ok for c in collector.collect().checks}
    assert results == {"web": True, "db": False}


def test_collector_reports_its_interval(tmp_path: Path) -> None:
    proc, cg, etc = host_tree(tmp_path, cgroup=UNLIMITED)
    collector = Collector(mounts=(), proc_root=proc, cgroup_root=cg, etc_root=etc, interval_s=60)
    assert collector.collect().interval_s == 60
