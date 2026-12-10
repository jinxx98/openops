import json
import logging
import socket
from typing import Any

import pytest

from openops_agent.buffer import SampleBuffer
from openops_agent.config import AgentConfig
from openops_agent.sender import Sender

from .http_fixture import Recorder, http_server

KEY = "oo_" + "s" * 43


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def samples(n: int) -> list[dict[str, Any]]:
    return [{"ts": f"2026-12-10T14:{i // 60:02}:{i % 60:02}Z", "n": i} for i in range(n)]


def filled(n: int, capacity: int = 1000) -> SampleBuffer:
    buffer = SampleBuffer(capacity)
    for sample in samples(n):
        buffer.add(sample)
    return buffer


def make_sender(url: str, clock: FakeClock | None = None, rng: float = 0.5) -> Sender:
    config = AgentConfig(backend_url=url, api_key=KEY, batch_size=100)
    return Sender(config, clock=clock or FakeClock(), rng=lambda: rng)


def delivered(recorder: Recorder) -> list[int]:
    return [
        s["n"]
        for r in recorder.requests
        if 200 <= r["status"] < 300
        for s in json.loads(r["body"])["samples"]
    ]


def test_buffer_drops_oldest_when_full() -> None:
    buffer = filled(5, capacity=3)
    assert [s["n"] for s in buffer.peek(10)] == [2, 3, 4]
    assert buffer.dropped_total == 2


def test_successful_flush_empties_buffer_in_batches() -> None:
    recorder = Recorder(statuses=[200])
    buffer = filled(250)
    with http_server(recorder) as url:
        result = make_sender(url).flush(buffer)
    assert (result.sent, result.rejected, result.status) == (250, 0, "ok")
    assert len(buffer) == 0
    assert [len(json.loads(r["body"])["samples"]) for r in recorder.requests] == [100, 100, 50]
    request = recorder.requests[0]
    assert request["path"] == "/api/v1/ingest"
    assert request["headers"]["Authorization"] == f"Bearer {KEY}"
    assert request["headers"]["Content-Type"] == "application/json"


def test_202_counts_as_success() -> None:
    recorder = Recorder(statuses=[202])
    buffer = filled(250)
    with http_server(recorder) as url:
        result = make_sender(url).flush(buffer)
    assert result.status == "ok" and len(buffer) == 0 and len(recorder.requests) == 3


def test_rejected_batch_is_dropped_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    recorder = Recorder(statuses=[422, 200])
    buffer = filled(150)
    with http_server(recorder) as url, caplog.at_level(logging.ERROR):
        result = make_sender(url).flush(buffer)
    assert (result.sent, result.rejected) == (50, 100)
    assert delivered(recorder) == list(range(100, 150))
    assert "rejected a batch of 100 samples" in caplog.text


def test_too_large_batch_is_split() -> None:
    recorder = Recorder(statuses=[200], max_samples=25)
    buffer = filled(100)
    with http_server(recorder) as url:
        result = make_sender(url).flush(buffer)
    assert result.sent == 100 and len(buffer) == 0
    assert delivered(recorder) == list(range(100))


def test_single_oversized_sample_is_dropped(caplog: pytest.LogCaptureFixture) -> None:
    recorder = Recorder(statuses=[200], too_large=lambda batch: any(s["n"] == 3 for s in batch))
    buffer = filled(8)
    with http_server(recorder) as url, caplog.at_level(logging.ERROR):
        result = make_sender(url).flush(buffer)
    assert (result.sent, result.rejected) == (7, 1)
    assert delivered(recorder) == [0, 1, 2, 4, 5, 6, 7]
    assert "2026-12-10T14:00:03Z" in caplog.text


def test_unauthorised_keeps_samples_and_backs_off(caplog: pytest.LogCaptureFixture) -> None:
    clock = FakeClock()
    recorder = Recorder(statuses=[401])
    buffer = filled(10)
    with http_server(recorder) as url, caplog.at_level(logging.WARNING):
        sender = make_sender(url, clock)
        assert sender.flush(buffer).status == "retry"
        assert len(buffer) == 10
        assert not sender.ready()
        clock.now += 5
        assert sender.ready()
        sender.flush(buffer)
    assert caplog.text.count("API key rejected") == 1


@pytest.mark.parametrize(("rng", "factor"), [(0.5, 1.0), (0.0, 0.8), (1.0, 1.2)])
def test_server_error_backs_off_exponentially_with_jitter(rng: float, factor: float) -> None:
    clock = FakeClock()
    recorder = Recorder(statuses=[503])
    buffer = filled(1)
    with http_server(recorder) as url:
        sender = make_sender(url, clock, rng)
        waits = []
        for _ in range(8):
            sender.flush(buffer)
            waits.append(round(sender.next_attempt - clock.now, 3))
            clock.now = sender.next_attempt
    expected = [min(300, 5 * 2**i) * factor for i in range(8)]
    assert waits == pytest.approx(expected)


def test_network_error_is_retryable() -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    buffer = filled(3)
    result = make_sender(f"http://127.0.0.1:{port}").flush(buffer)
    assert result.status == "retry" and len(buffer) == 3


def test_backlog_delivered_after_outage() -> None:
    clock = FakeClock()
    recorder = Recorder(statuses=[503, 503, 200])
    buffer = filled(120)
    with http_server(recorder) as url:
        sender = make_sender(url, clock)
        assert sender.flush(buffer).status == "retry"
        clock.now = sender.next_attempt
        assert sender.flush(buffer).status == "retry"
        clock.now = sender.next_attempt
        assert sender.flush(buffer).status == "ok"
    assert delivered(recorder) == list(range(120))
    assert sender.ready()


def test_key_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    clock = FakeClock()
    recorder = Recorder(statuses=[401, 422, 413, 503, 200])
    with http_server(recorder) as url, caplog.at_level(logging.DEBUG):
        sender = make_sender(url, clock)
        for _ in range(5):
            sender.flush(filled(2))
            clock.now = sender.next_attempt
    assert KEY not in caplog.text
    assert "Bearer" not in caplog.text


def garbage_server(reply: bytes) -> tuple[socket.socket, int]:
    """A raw TCP server that answers any request with bytes that are not HTTP."""
    import threading

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()

    def serve() -> None:
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return
            with conn:
                conn.recv(65536)
                conn.sendall(reply)

    threading.Thread(target=serve, daemon=True).start()
    return server, server.getsockname()[1]


@pytest.mark.parametrize(
    "reply",
    [b"HELLO\r\n\r\n", b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\npartial"],
    ids=["bad-status-line", "incomplete-body"],
)
def test_malformed_response_is_retryable(reply: bytes) -> None:
    server, port = garbage_server(reply)
    buffer = filled(3)
    try:
        result = make_sender(f"http://127.0.0.1:{port}").flush(buffer)
    finally:
        server.close()
    assert result.status == "retry"
    assert len(buffer) == 3


def test_flush_stops_between_batches_when_asked() -> None:
    import threading

    recorder = Recorder(statuses=[200])
    buffer = filled(250)
    stop = threading.Event()
    stop.set()
    with http_server(recorder) as url:
        result = make_sender(url).flush(buffer, stop)
    assert result.sent == 0 and len(recorder.requests) == 0 and len(buffer) == 250
