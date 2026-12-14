import json
import math
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from openops.schemas.ingest import IngestBatch, SampleIn

DOC = Path(__file__).resolve().parents[2] / "docs" / "reference" / "agent.md"


def documented_example() -> dict[str, Any]:
    """The JSON example from the agent reference: the contract between agent and backend."""
    match = re.search(r"## Example\s+```json\n(.*?)```", DOC.read_text(), re.S)
    assert match, "agent reference example not found"
    data: dict[str, Any] = json.loads(match.group(1))
    return data


def test_schema_accepts_agent_output() -> None:
    sample = SampleIn.model_validate(documented_example())
    assert sample.scope == "cgroup"
    assert sample.disks[0].mount == "/"


def test_schema_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "unexpected": 1})


@pytest.mark.parametrize("value", [-0.1, 100.1])
def test_cpu_pct_out_of_range_rejected(value: float) -> None:
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "cpu_pct": value})


@pytest.mark.parametrize("field", ["cpu_pct", "host_uptime_s", "cpu_limit", "agent_uptime_s"])
@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_nan_and_infinity_rejected(field: str, value: float) -> None:
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), field: value})


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
def test_non_standard_json_numbers_rejected(literal: str) -> None:
    text = json.dumps({"samples": [documented_example()]}).replace(
        '"cpu_pct": 97.8', f'"cpu_pct": {literal}'
    )
    assert literal in text
    with pytest.raises(ValidationError):
        IngestBatch.model_validate_json(text)


@pytest.mark.parametrize(
    "field", ["mem_used_bytes", "mem_limit_bytes", "net_rx_bytes", "host_uptime_s", "init_uptime_s"]
)
def test_negative_values_rejected(field: str) -> None:
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), field: -1})


def test_zero_cpu_limit_rejected() -> None:
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "cpu_limit": 0})


def test_disk_used_above_total_rejected() -> None:
    disks = [{"mount": "/", "used_bytes": 11, "total_bytes": 10}]
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "disks": disks})


def test_naive_timestamp_rejected() -> None:
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "ts": "2026-12-10T14:40:12"})


def test_empty_batch_rejected() -> None:
    with pytest.raises(ValidationError):
        IngestBatch.model_validate({"samples": []})


def test_duplicate_mount_in_sample_rejected() -> None:
    disk = {"mount": "/", "used_bytes": 1, "total_bytes": 2}
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "disks": [disk, disk]})


def test_integer_above_bigint_rejected() -> None:
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "mem_used_bytes": 10**20})


@pytest.mark.parametrize(
    "patch",
    [
        {"system": {"hostname": "a\x00b", "os_name": "x", "kernel": "x", "agent_version": "x"}},
        {"disks": [{"mount": "/\x00", "used_bytes": 1, "total_bytes": 2}]},
        {"errors": {"cpu": "bad\x00value"}},
        {"errors": {"cp\x00u": "bad"}},
    ],
)
def test_nul_characters_rejected(patch: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), **patch})


@pytest.mark.parametrize("ts", ["0001-01-01T00:00:00+01:00", "1969-12-31T23:59:59Z"])
def test_timestamps_before_1970_rejected(ts: str) -> None:
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "ts": ts})


def test_checks_optional_for_older_agents() -> None:
    data = documented_example()
    del data["checks"]
    assert SampleIn.model_validate(data).checks == []


def test_documented_checks_are_parsed() -> None:
    check = SampleIn.model_validate(documented_example()).checks[0]
    assert (check.name, check.kind, check.ok) == ("api-health", "http", True)


def test_duplicate_check_names_rejected() -> None:
    check = {"name": "a", "kind": "tcp", "ok": True, "latency_ms": 1.0, "detail": "connected"}
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "checks": [check, check]})


@pytest.mark.parametrize(
    "patch",
    [{"kind": "ping"}, {"latency_ms": -1}, {"latency_ms": math.inf}, {"detail": "x\x00"}],
)
def test_invalid_check_rejected(patch: dict[str, Any]) -> None:
    check = {"name": "a", "kind": "tcp", "ok": True, "latency_ms": 1.0, "detail": "ok", **patch}
    with pytest.raises(ValidationError):
        SampleIn.model_validate({**documented_example(), "checks": [check]})
