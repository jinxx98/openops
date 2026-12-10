"""Ingest payload: mirrors the agent's sample JSON (docs/reference/agent.md)."""

from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Strict = ConfigDict(extra="forbid", allow_inf_nan=False)
Bytes = Annotated[int, Field(ge=0)]
Seconds = Annotated[float, Field(ge=0)]
LimitSource = Literal["cgroup", "host"]


class DiskIn(BaseModel):
    model_config = Strict
    mount: str = Field(min_length=1, max_length=255)
    used_bytes: Bytes
    total_bytes: Bytes

    @model_validator(mode="after")
    def used_within_total(self) -> Self:
        if self.used_bytes > self.total_bytes:
            raise ValueError("used_bytes cannot exceed total_bytes")
        return self


class SystemIn(BaseModel):
    model_config = Strict
    hostname: str = Field(max_length=255)
    os_name: str = Field(max_length=255)
    kernel: str = Field(max_length=255)
    agent_version: str = Field(max_length=64)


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
    errors: dict[str, str]


class IngestBatch(BaseModel):
    model_config = Strict
    samples: list[SampleIn] = Field(min_length=1)


class IngestResult(BaseModel):
    accepted: int
    duplicates: int
