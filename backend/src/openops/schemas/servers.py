"""Read models for the dashboard API."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Status = Literal["unknown", "online", "offline"]
Range = Literal["1h", "6h", "24h", "7d"]


class LatestSample(BaseModel):
    ts: datetime
    cpu_pct: float | None
    cpu_limit: float | None
    mem_used_bytes: int | None
    mem_limit_bytes: int | None
    mem_limit_source: str | None
    disk_root_pct: float | None
    net_rx_rate: float | None
    net_tx_rate: float | None


class CheckCounts(BaseModel):
    passing: int
    failing: int


class ServerBase(BaseModel):
    id: uuid.UUID
    name: str
    hostname: str | None
    os_name: str | None
    status: Status
    last_seen_at: datetime | None
    latest: LatestSample | None


class ServerSummary(ServerBase):
    checks: CheckCounts
    firing_alerts: int  # all open alerts, stale ones included
    stale_alerts: int  # open alerts that cannot be verified while the server is offline


class DiskOut(BaseModel):
    mount: str
    used_bytes: int
    total_bytes: int


class CheckOut(BaseModel):
    name: str
    kind: str
    ok: bool
    latency_ms: float | None
    detail: str
    ts: datetime


class ServerDetail(ServerBase):
    check_counts: CheckCounts
    firing_alerts: int
    stale_alerts: int
    checks: list[CheckOut]
    kernel: str | None
    agent_version: str | None
    scope: str | None
    expected_interval_s: int
    host_uptime_s: float | None
    init_uptime_s: float | None
    disks: list[DiskOut]


class MetricPoint(BaseModel):
    t: datetime
    cpu_pct: float | None
    mem_pct: float | None
    net_rx_rate: float | None
    net_tx_rate: float | None


class DiskPoint(BaseModel):
    t: datetime
    used_pct: float | None


class Metrics(BaseModel):
    step_s: int
    points: list[MetricPoint]
    disks: dict[str, list[DiskPoint]]
