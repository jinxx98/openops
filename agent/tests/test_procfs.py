from pathlib import Path

import pytest

from openops_agent.procfs import (
    CpuTimes,
    read_host_cpu_times,
    read_host_memory,
    read_init_uptime,
    read_net_bytes,
    read_os_name,
    read_uptime,
)

from .fixtures import write_tree

NET_DEV = """Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo:     999       9    0    0    0     0          0         0      999       9    0    0    0     0       0          0
  eth0:     100       1    0    0    0     0          0         0       10       1    0    0    0     0       0          0
  eth1:     200       2    0    0    0     0          0         0       20       2    0    0    0     0       0          0
"""


def test_host_cpu_times(tmp_path: Path) -> None:
    write_tree(tmp_path, {"stat": "cpu  100 0 50 800 50 0 0 0 0 0\ncpu0 1 2 3 4 5 6 7 8 0 0\n"})
    assert read_host_cpu_times(tmp_path) == CpuTimes(busy=150, total=1000)


def test_host_memory(tmp_path: Path) -> None:
    meminfo = "MemTotal:        1000 kB\nMemFree:          100 kB\nMemAvailable:     250 kB\n"
    write_tree(tmp_path, {"meminfo": meminfo})
    assert read_host_memory(tmp_path) == (768_000, 1_024_000)


def test_uptime(tmp_path: Path) -> None:
    write_tree(tmp_path, {"uptime": "12345.67 4000.00\n"})
    assert read_uptime(tmp_path) == 12345.67


def test_init_uptime(tmp_path: Path) -> None:
    fields_after_comm = "S 0 1 1 0 -1 4194560 0 0 0 0 0 0 0 0 20 0 1 0 1234000 1000 100"
    write_tree(tmp_path, {"1/stat": f"1 (my init) {fields_after_comm}\n"})
    assert read_init_uptime(tmp_path, host_uptime_s=12345.67, clk_tck=100) == pytest.approx(5.67)


def test_init_uptime_never_negative(tmp_path: Path) -> None:
    write_tree(
        tmp_path, {"1/stat": "1 (init) S 0 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 999999 0 0\n"}
    )
    assert read_init_uptime(tmp_path, host_uptime_s=1.0, clk_tck=100) == 0.0


def test_net_bytes_excludes_loopback(tmp_path: Path) -> None:
    write_tree(tmp_path, {"net/dev": NET_DEV})
    assert read_net_bytes(tmp_path) == (300, 30)


def test_os_name(tmp_path: Path) -> None:
    write_tree(tmp_path, {"os-release": 'NAME="Ubuntu"\nPRETTY_NAME="Ubuntu 24.04.1 LTS"\n'})
    assert read_os_name(tmp_path) == "Ubuntu 24.04.1 LTS"


def test_os_name_missing_file(tmp_path: Path) -> None:
    assert read_os_name(tmp_path) == "Linux"
