import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from openops.models.base import Base


def finite_non_negative(column: str) -> CheckConstraint:
    # In PostgreSQL 'NaN' sorts above 'Infinity', so one comparison rejects both.
    return CheckConstraint(
        f"{column} >= 0 AND {column} < 'Infinity'::float8", name=f"{column}_finite_non_negative"
    )


def non_negative(column: str) -> CheckConstraint:
    return CheckConstraint(f"{column} >= 0", name=f"{column}_non_negative")


class MetricSample(Base):
    __tablename__ = "metric_samples"
    __table_args__ = (
        CheckConstraint("scope IN ('host', 'cgroup')", name="scope_valid"),
        CheckConstraint("cpu_pct BETWEEN 0 AND 100", name="cpu_pct_range"),
        CheckConstraint(
            "cpu_limit > 0 AND cpu_limit < 'Infinity'::float8", name="cpu_limit_positive"
        ),
        CheckConstraint("cpu_limit_source IN ('cgroup', 'host')", name="cpu_limit_source_valid"),
        CheckConstraint("mem_limit_source IN ('cgroup', 'host')", name="mem_limit_source_valid"),
        non_negative("mem_used_bytes"),
        non_negative("mem_limit_bytes"),
        non_negative("net_rx_bytes"),
        non_negative("net_tx_bytes"),
        finite_non_negative("host_uptime_s"),
        finite_non_negative("init_uptime_s"),
        finite_non_negative("agent_uptime_s"),
        Index("ix_metric_samples_ts", "ts"),
    )

    server_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("servers.id", ondelete="CASCADE"), primary_key=True
    )
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    scope: Mapped[str] = mapped_column(String(8))
    cpu_pct: Mapped[float | None] = mapped_column(Double)
    cpu_limit: Mapped[float | None] = mapped_column(Double)
    cpu_limit_source: Mapped[str | None] = mapped_column(String(8))
    mem_used_bytes: Mapped[int | None] = mapped_column(BigInteger)
    mem_limit_bytes: Mapped[int | None] = mapped_column(BigInteger)
    mem_limit_source: Mapped[str | None] = mapped_column(String(8))
    net_rx_bytes: Mapped[int | None] = mapped_column(BigInteger)
    net_tx_bytes: Mapped[int | None] = mapped_column(BigInteger)
    host_uptime_s: Mapped[float | None] = mapped_column(Double)
    init_uptime_s: Mapped[float | None] = mapped_column(Double)
    agent_uptime_s: Mapped[float] = mapped_column(Double)
    interval_s: Mapped[int | None] = mapped_column(Integer)
    collector_errors: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )


class DiskSample(Base):
    __tablename__ = "disk_samples"
    __table_args__ = (
        ForeignKeyConstraint(
            ["server_id", "ts"],
            ["metric_samples.server_id", "metric_samples.ts"],
            ondelete="CASCADE",
        ),
        non_negative("used_bytes"),
        CheckConstraint("used_bytes <= total_bytes", name="disk_used_within_total"),
    )

    server_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    mount: Mapped[str] = mapped_column(String(255), primary_key=True)
    used_bytes: Mapped[int] = mapped_column(BigInteger)
    total_bytes: Mapped[int] = mapped_column(BigInteger)


class ServiceCheck(Base):
    __tablename__ = "service_checks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["server_id", "ts"],
            ["metric_samples.server_id", "metric_samples.ts"],
            ondelete="CASCADE",
        ),
        CheckConstraint("kind IN ('process', 'tcp', 'http', 'systemd')", name="check_kind_valid"),
        finite_non_negative("latency_ms"),
    )

    server_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    ok: Mapped[bool]
    latency_ms: Mapped[float | None] = mapped_column(Double)
    detail: Mapped[str] = mapped_column(String(255))
