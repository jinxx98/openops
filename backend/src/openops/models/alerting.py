import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from openops.models.base import Base

METRICS = ("cpu_pct", "mem_pct", "disk_pct", "net_rx_rate", "net_tx_rate")
EVENT_TYPES = ("alert_fired", "alert_resolved", "check_missing", "server_offline", "server_online")

# Seeded by migration 0004 and re-seeded by the test fixtures after each truncation.
DEFAULT_RULES = (
    {
        "name": "High CPU",
        "metric": "cpu_pct",
        "operator": ">",
        "threshold": 90.0,
        "clear_threshold": 80.0,
        "for_samples": 3,
        "severity": "warning",
    },
    {
        "name": "High memory",
        "metric": "mem_pct",
        "operator": ">",
        "threshold": 90.0,
        "clear_threshold": 85.0,
        "for_samples": 3,
        "severity": "warning",
    },
    {
        "name": "Disk almost full",
        "metric": "disk_pct",
        "operator": ">",
        "threshold": 90.0,
        "clear_threshold": 85.0,
        "for_samples": 1,
        "severity": "critical",
    },
)


class AlertRule(Base):
    __tablename__ = "alert_rules"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    metric: Mapped[str] = mapped_column(String(16))
    operator: Mapped[str] = mapped_column(String(1))
    threshold: Mapped[float] = mapped_column(Double)
    clear_threshold: Mapped[float] = mapped_column(Double)
    for_samples: Mapped[int] = mapped_column(Integer)
    severity: Mapped[str] = mapped_column(String(16))
    server_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE")
    )
    mount: Mapped[str | None] = mapped_column(String(255))
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("alert_rules.id", ondelete="SET NULL")
    )
    server_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("servers.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))
    subject: Mapped[str | None] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_reason: Mapped[str | None] = mapped_column(String(100))
    last_value: Mapped[float | None] = mapped_column(Double)
    last_value_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    description: Mapped[str] = mapped_column(String(500))


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    server_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE")
    )
    alert_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("alerts.id", ondelete="SET NULL"))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    type: Mapped[str] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(String(500))
