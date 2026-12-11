"""Data model for one metrics sample and its JSON form."""

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Literal

Scope = Literal["host", "cgroup"]
# Where a limit comes from: the cgroup's own setting, or the host total used as a fallback.
LimitSource = Literal["cgroup", "host"]


@dataclass(frozen=True)
class DiskUsage:
    mount: str
    used_bytes: int
    total_bytes: int


@dataclass(frozen=True)
class CheckResult:
    name: str
    kind: str
    ok: bool
    latency_ms: float | None
    detail: str


@dataclass(frozen=True)
class SystemInfo:
    hostname: str
    os_name: str
    kernel: str
    agent_version: str


@dataclass(frozen=True)
class Sample:
    """One reading of a server's resources.

    Values are expressed in the sample's scope: the whole host, or the cgroup the
    agent runs in when that cgroup has CPU or memory limits.
    """

    ts: datetime
    scope: Scope
    cpu_pct: float | None
    cpu_limit: float | None
    cpu_limit_source: LimitSource | None
    mem_used_bytes: int | None
    mem_limit_bytes: int | None
    mem_limit_source: LimitSource | None
    net_rx_bytes: int | None
    net_tx_bytes: int | None
    host_uptime_s: float | None
    init_uptime_s: float | None
    agent_uptime_s: float
    disks: tuple[DiskUsage, ...]
    system: SystemInfo
    errors: dict[str, str] = field(default_factory=dict)
    checks: tuple[CheckResult, ...] = ()
    # Seconds between samples in `run`; the backend uses it to detect offline servers.
    interval_s: int | None = None

    def __post_init__(self) -> None:
        if self.ts.tzinfo is None:
            raise ValueError("Sample timestamp must carry a timezone")

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["ts"] = self.ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        data["cpu_pct"] = None if self.cpu_pct is None else round(self.cpu_pct, 1)
        for key in ("host_uptime_s", "init_uptime_s", "agent_uptime_s"):
            value = data[key]
            data[key] = None if value is None else round(value, 2)
        data["disks"] = [asdict(d) for d in self.disks]
        data["checks"] = [asdict(c) for c in self.checks]
        return data
