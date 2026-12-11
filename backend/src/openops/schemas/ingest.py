"""Ingest payload: mirrors the agent's sample JSON (docs/reference/agent.md)."""

from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

Strict = ConfigDict(extra="forbid", allow_inf_nan=False)
BIGINT_MAX = 2**63 - 1
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

# Values must fit the database: bigint for byte counts, no NUL in text (PostgreSQL rejects it).
Bytes = Annotated[int, Field(ge=0, le=BIGINT_MAX)]
Seconds = Annotated[float, Field(ge=0)]
LimitSource = Literal["cgroup", "host"]


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("text must not contain NUL characters")
    return value


Text = Annotated[str, AfterValidator(_no_nul)]


class DiskIn(BaseModel):
    model_config = Strict
    mount: Text = Field(min_length=1, max_length=255)
    used_bytes: Bytes
    total_bytes: Bytes

    @model_validator(mode="after")
    def used_within_total(self) -> Self:
        if self.used_bytes > self.total_bytes:
            raise ValueError("used_bytes cannot exceed total_bytes")
        return self


class SystemIn(BaseModel):
    model_config = Strict
    hostname: Text = Field(max_length=255)
    os_name: Text = Field(max_length=255)
    kernel: Text = Field(max_length=255)
    agent_version: Text = Field(max_length=64)


class CheckIn(BaseModel):
    model_config = Strict
    name: Text = Field(min_length=1, max_length=64)
    kind: Literal["process", "tcp", "http", "systemd"]
    ok: bool
    latency_ms: Seconds | None
    detail: Text = Field(max_length=255)


class SampleIn(BaseModel):
    model_config = Strict
    ts: AwareDatetime
    scope: Literal["host", "cgroup"]
    cpu_pct: Annotated[float, Field(ge=0, le=100)] | None
    cpu_limit: Annotated[float, Field(gt=0)] | None
    cpu_limit_source: LimitSource | None
    mem_used_bytes: Bytes | None
    mem_limit_bytes: Bytes | None
    mem_limit_source: LimitSource | None
    net_rx_bytes: Bytes | None
    net_tx_bytes: Bytes | None
    host_uptime_s: Seconds | None
    init_uptime_s: Seconds | None
    agent_uptime_s: Seconds
    disks: list[DiskIn] = Field(max_length=32)
    system: SystemIn
    errors: dict[Text, Text]
    # Optional so samples from agents without service checks stay valid.
    checks: list[CheckIn] = Field(default_factory=list, max_length=32)
    # Optional so samples from agents that do not report their interval stay valid.
    interval_s: int | None = Field(default=None, ge=1, le=3600, strict=True)

    @field_validator("ts")
    @classmethod
    def after_epoch(cls, ts: datetime) -> datetime:
        # Also guarantees the value converts to UTC (year 1 with a positive offset does not).
        if ts.year < 1970 or ts.astimezone(UTC) < EPOCH:
            raise ValueError("timestamp must not be before 1970-01-01T00:00:00Z")
        return ts

    @field_validator("disks")
    @classmethod
    def unique_mounts(cls, disks: list[DiskIn]) -> list[DiskIn]:
        mounts = [d.mount for d in disks]
        if len(mounts) != len(set(mounts)):
            raise ValueError("each mount may appear only once per sample")
        return disks

    @field_validator("checks")
    @classmethod
    def unique_check_names(cls, checks: list[CheckIn]) -> list[CheckIn]:
        names = [c.name for c in checks]
        if len(names) != len(set(names)):
            raise ValueError("each check name may appear only once per sample")
        return checks


class IngestBatch(BaseModel):
    model_config = Strict
    samples: list[SampleIn] = Field(min_length=1)


class IngestResult(BaseModel):
    accepted: int
    duplicates: int
