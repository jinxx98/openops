import socket
import time
from pathlib import Path

from openops_agent.checks import run_check
from openops_agent.config import CheckConfig

from .fixtures import write_tree
from .http_fixture import Recorder, http_server


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
    return port


def test_tcp_check_open_port() -> None:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        result = run_check(CheckConfig("db", "tcp", f"127.0.0.1:{port}"))
    assert result.ok and result.latency_ms is not None and result.detail == "connected"


def test_tcp_check_refused() -> None:
    result = run_check(CheckConfig("db", "tcp", f"127.0.0.1:{free_port()}"))
    assert not result.ok
    assert "refused" in result.detail


def test_tcp_check_times_out() -> None:
    started = time.monotonic()
    result = run_check(CheckConfig("db", "tcp", "10.255.255.1:9", timeout_s=0.3))
    assert time.monotonic() - started < 1.5
    assert not result.ok
    assert result.latency_ms is None


def test_http_check_status() -> None:
    with http_server(Recorder(statuses=[200, 503, 404])) as url:
        ok = run_check(CheckConfig("web", "http", url + "/"))
        failing = run_check(CheckConfig("web", "http", url + "/"))
        expected_404 = run_check(CheckConfig("web", "http", url + "/", expect_status=404))
    assert ok.ok and ok.detail == "status 200"
    assert not failing.ok and failing.detail == "status 503"
    assert expected_404.ok


def test_http_check_unreachable() -> None:
    result = run_check(CheckConfig("web", "http", f"http://127.0.0.1:{free_port()}/"))
    assert not result.ok and "refused" in result.detail


def test_process_check_on_fixture_proc(tmp_path: Path) -> None:
    write_tree(
        tmp_path,
        {
            "1/comm": "tini\n",
            "1/cmdline": "/usr/bin/tini\0--\0",
            "42/comm": "nginx\n",
            "42/cmdline": "nginx: master process /usr/sbin/nginx\0",
            "77/comm": "python3\n",
            "77/cmdline": "/usr/bin/python3\0/opt/api/app.py\0",
            "self/comm": "ignored\n",
        },
    )
    assert run_check(CheckConfig("nginx", "process", "nginx"), proc_root=tmp_path).ok
    missing = run_check(CheckConfig("pg", "process", "postgres"), proc_root=tmp_path)
    assert not missing.ok and missing.detail == "no process named postgres"


def test_systemd_unavailable(tmp_path: Path) -> None:
    result = run_check(CheckConfig("ssh", "systemd", "ssh.service"), run_root=tmp_path)
    assert not result.ok and result.detail == "systemd not available"


def test_process_check_ignores_zombies(tmp_path: Path) -> None:
    write_tree(
        tmp_path,
        {
            "8/comm": "demo-api\n",
            "8/cmdline": "",
            "8/stat": "8 (demo-api) Z 7 8 8 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 100 0 0\n",
        },
    )
    result = run_check(CheckConfig("api", "process", "demo-api"), proc_root=tmp_path)
    assert not result.ok
    assert result.detail == "no process named demo-api"


def test_process_check_accepts_running_process_with_stat(tmp_path: Path) -> None:
    write_tree(
        tmp_path,
        {
            "9/comm": "demo-api\n",
            "9/cmdline": "demo-api\0/opt/api/app.py\0",
            "9/stat": "9 (demo-api) S 1 9 9 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 100 0 0\n",
        },
    )
    assert run_check(CheckConfig("api", "process", "demo-api"), proc_root=tmp_path).ok


def test_long_detail_is_truncated(tmp_path: Path) -> None:
    result = run_check(CheckConfig("p", "process", "x" * 400), proc_root=tmp_path)
    assert not result.ok and len(result.detail) <= 255
