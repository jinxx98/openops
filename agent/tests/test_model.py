import json
from datetime import UTC, datetime

import pytest

from openops_agent.model import DiskUsage, Sample, SystemInfo

SYSTEM = SystemInfo(
    hostname="web-01", os_name="Ubuntu 24.04.1 LTS", kernel="6.8.0", agent_version="0.1.0"
)


def make_sample(**overrides: object) -> Sample:
    fields: dict[str, object] = {
        "ts": datetime(2026, 12, 10, 14, 40, 12, tzinfo=UTC),
        "scope": "cgroup",
        "cpu_pct": 93.46,
        "cpu_limit": 0.5,
        "cpu_limit_source": "cgroup",
        "mem_used_bytes": 300,
        "mem_limit_bytes": 1000,
        "mem_limit_source": "host",
        "net_rx_bytes": 1,
        "net_tx_bytes": 2,
        "host_uptime_s": 100.0,
        "init_uptime_s": 10.0,
        "agent_uptime_s": 5.0,
        "disks": (DiskUsage(mount="/", used_bytes=10, total_bytes=100),),
        "system": SYSTEM,
        "errors": {},
    }
    fields.update(overrides)
    return Sample(**fields)  # type: ignore[arg-type]


def test_to_dict_is_json_serialisable() -> None:
    data = json.loads(json.dumps(make_sample().to_dict()))
    assert data["ts"] == "2026-12-10T14:40:12Z"
    assert data["cpu_pct"] == 93.5
    assert data["cpu_limit"] == 0.5
    assert (data["cpu_limit_source"], data["mem_limit_source"]) == ("cgroup", "host")
    assert data["disks"] == [{"mount": "/", "used_bytes": 10, "total_bytes": 100}]
    assert data["system"]["hostname"] == "web-01"
    assert data["errors"] == {}


def test_missing_cpu_stays_null() -> None:
    assert make_sample(cpu_pct=None).to_dict()["cpu_pct"] is None


def test_naive_timestamp_rejected() -> None:
    with pytest.raises(ValueError, match="timezone"):
        make_sample(ts=datetime(2026, 12, 10, 14, 40, 12))


def test_uptimes_rounded_to_two_decimals() -> None:
    data = make_sample(
        host_uptime_s=90.38000001, init_uptime_s=12.170000000000002, agent_uptime_s=3.0105
    ).to_dict()
    assert (data["host_uptime_s"], data["init_uptime_s"], data["agent_uptime_s"]) == (
        90.38,
        12.17,
        3.01,
    )


def test_sample_serialises_checks() -> None:
    from openops_agent.model import CheckResult

    sample = make_sample(checks=(CheckResult("web", "http", False, 3.2, "status 503"),))
    assert json.loads(json.dumps(sample.to_dict()))["checks"] == [
        {"name": "web", "kind": "http", "ok": False, "latency_ms": 3.2, "detail": "status 503"}
    ]


def test_interval_is_serialised() -> None:
    assert make_sample(interval_s=60).to_dict()["interval_s"] == 60
    assert make_sample().to_dict()["interval_s"] is None
