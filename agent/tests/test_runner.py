import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from openops_agent.cli import main
from openops_agent.collector import Collector
from openops_agent.config import AgentConfig
from openops_agent.model import Sample
from openops_agent.runner import run
from openops_agent.sender import Sender

from .http_fixture import Recorder, http_server
from .test_collector import UNLIMITED, host_tree

KEY = "oo_" + "r" * 43
T0 = datetime(2026, 12, 10, 14, 0, 0, tzinfo=UTC)


def stop_after(stop: threading.Event, loops: int) -> Callable[[float], bool]:
    count = 0

    def sleep(_: float) -> bool:
        nonlocal count
        count += 1
        if count >= loops:
            stop.set()
        return stop.is_set()

    return sleep


def collector(tmp_path: Path, times: list[datetime]) -> Collector:
    proc, cg, etc = host_tree(tmp_path, cgroup=UNLIMITED)
    ticks: Iterator[datetime] = iter(times)
    return Collector(
        mounts=(), proc_root=proc, cgroup_root=cg, etc_root=etc, now=lambda: next(ticks)
    )


def delivered_ts(recorder: Recorder) -> list[str]:
    return [s["ts"] for r in recorder.requests for s in json.loads(r["body"])["samples"]]


def run_with(tmp_path: Path, recorder: Recorder, source: object, loops: int) -> int:
    with http_server(recorder) as url:
        config = AgentConfig(backend_url=url, api_key=KEY, interval_s=0.01)
        stop = threading.Event()
        return run(config, source, Sender(config), stop, sleep=stop_after(stop, loops))  # type: ignore[arg-type]


def test_run_collects_and_sends_each_interval(tmp_path: Path) -> None:
    recorder = Recorder(statuses=[200])
    times = [T0 + timedelta(seconds=15 * i) for i in range(3)]
    assert run_with(tmp_path, recorder, collector(tmp_path, times), loops=3) == 0
    assert len(recorder.requests) == 3
    assert delivered_ts(recorder) == [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in times]


def test_collect_error_does_not_stop_loop(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    real = collector(tmp_path, [T0, T0 + timedelta(seconds=15)])
    calls = 0

    class Flaky:
        def collect(self) -> Sample:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("boom")
            return real.collect()

    recorder = Recorder(statuses=[200])
    run_with(tmp_path, recorder, Flaky(), loops=3)
    assert len(delivered_ts(recorder)) == 2
    assert "collection failed" in caplog.text


def test_clock_step_back_does_not_create_duplicate_ts(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    times = [
        T0,
        T0 + timedelta(seconds=15),
        T0 + timedelta(seconds=15),
        T0 + timedelta(seconds=5),
        T0 + timedelta(seconds=30),
    ]
    recorder = Recorder(statuses=[200])
    run_with(tmp_path, recorder, collector(tmp_path, times), loops=5)
    sent = delivered_ts(recorder)
    assert sent == sorted(set(sent))
    assert len(sent) == 3
    assert caplog.text.count("not later than the previous sample") == 2


def test_stop_event_ends_loop_promptly(tmp_path: Path) -> None:
    recorder = Recorder(statuses=[200])
    with http_server(recorder) as url:
        config = AgentConfig(backend_url=url, api_key=KEY, interval_s=30)
        stop = threading.Event()
        source = collector(tmp_path, [T0 + timedelta(seconds=i) for i in range(10)])
        thread = threading.Thread(target=run, args=(config, source, Sender(config), stop))
        thread.start()
        time.sleep(0.3)
        started = time.monotonic()
        stop.set()
        thread.join(timeout=2)
    assert not thread.is_alive()
    assert time.monotonic() - started < 1


def test_config_error_exit_code(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    proc, _, _ = host_tree(tmp_path, cgroup=UNLIMITED)
    bad = tmp_path / "agent.toml"
    bad.write_text('[agent]\nbackend_url = "http://remote.example.com"\napi_key = "x"\n')
    assert main(["run", "--config", str(bad), "--proc-root", str(proc)]) == 78
    assert "https" in capsys.readouterr().err


@pytest.mark.skipif(sys.platform != "linux", reason="the run command needs Linux /proc")
def test_sigterm_stops_loop(tmp_path: Path) -> None:
    config = tmp_path / "agent.toml"
    config.write_text(f'[agent]\nbackend_url = "http://127.0.0.1:9"\napi_key = "{KEY}"\n')
    process = subprocess.Popen(
        [sys.executable, "-m", "openops_agent.cli", "run", "--config", str(config)],
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ},
    )
    time.sleep(1.5)
    process.send_signal(signal.SIGTERM)
    assert process.wait(timeout=5) == 0
    assert process.stderr is not None and "Traceback" not in process.stderr.read()


def test_sub_second_samples_in_same_second_are_not_both_sent(tmp_path: Path) -> None:
    base = T0.replace(microsecond=50_000)
    times = [base, base.replace(microsecond=980_000), base + timedelta(seconds=1)]
    recorder = Recorder(statuses=[200])
    run_with(tmp_path, recorder, collector(tmp_path, times), loops=3)
    sent = delivered_ts(recorder)
    assert sent == ["2026-12-10T14:00:00Z", "2026-12-10T14:00:01Z"]


def test_unexpected_delivery_error_does_not_stop_loop(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    class Exploding(Sender):
        calls = 0

        def flush(self, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
            Exploding.calls += 1
            raise RuntimeError("unexpected")

    config = AgentConfig(backend_url="http://127.0.0.1:9", api_key=KEY, interval_s=0.01)
    stop = threading.Event()
    source = collector(tmp_path, [T0 + timedelta(seconds=i) for i in range(5)])
    assert run(config, source, Exploding(config), stop, sleep=stop_after(stop, 3)) == 0
    assert Exploding.calls == 3
    assert "delivery failed unexpectedly" in caplog.text


def test_stop_during_hanging_send_exits_within_timeout(tmp_path: Path) -> None:
    hang = socket.socket()
    hang.bind(("127.0.0.1", 0))
    hang.listen()  # accepts connections but never answers
    port = hang.getsockname()[1]
    config = AgentConfig(
        backend_url=f"http://127.0.0.1:{port}", api_key=KEY, interval_s=30, read_timeout_s=0.5
    )
    stop = threading.Event()
    source = collector(tmp_path, [T0 + timedelta(seconds=i) for i in range(5)])
    thread = threading.Thread(target=run, args=(config, source, Sender(config), stop))
    thread.start()
    time.sleep(0.2)  # the first send is now waiting for a response
    started = time.monotonic()
    stop.set()
    thread.join(timeout=3)
    hang.close()
    assert not thread.is_alive()
    assert time.monotonic() - started < 1.5
