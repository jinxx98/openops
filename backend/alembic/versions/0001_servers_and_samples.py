"""Servers, metric samples and disk samples.

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TZ = sa.DateTime(timezone=True)


def finite_non_negative(column: str) -> sa.CheckConstraint:
    # 'NaN' sorts above 'Infinity' in PostgreSQL, so one comparison rejects both.
    return sa.CheckConstraint(
        f"{column} >= 0 AND {column} < 'Infinity'::float8", name=f"{column}_finite_non_negative"
    )


def non_negative(column: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(f"{column} >= 0", name=f"{column}_non_negative")


def upgrade() -> None:
    op.create_table(
        "servers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False, unique=True),
        sa.Column("api_key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("hostname", sa.String(255)),
        sa.Column("os_name", sa.String(255)),
        sa.Column("kernel", sa.String(255)),
        sa.Column("agent_version", sa.String(64)),
        sa.Column("created_at", TZ, nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", TZ),
        sa.Column("last_sample_at", TZ),
        sa.Column("status", sa.String(16), nullable=False, server_default="unknown"),
        sa.Column("expected_interval_s", sa.Integer(), nullable=False, server_default="15"),
        sa.CheckConstraint("status IN ('unknown', 'online', 'offline')", name="servers_status"),
        sa.CheckConstraint("expected_interval_s > 0", name="servers_interval_positive"),
    )
    op.create_table(
        "metric_samples",
        sa.Column(
            "server_id",
            sa.Uuid(),
            sa.ForeignKey("servers.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("ts", TZ, primary_key=True),
        sa.Column("received_at", TZ, nullable=False),
        sa.Column("scope", sa.String(8), nullable=False),
        sa.Column("cpu_pct", sa.Double()),
        sa.Column("cpu_limit", sa.Double()),
        sa.Column("cpu_limit_source", sa.String(8)),
        sa.Column("mem_used_bytes", sa.BigInteger()),
        sa.Column("mem_limit_bytes", sa.BigInteger()),
        sa.Column("mem_limit_source", sa.String(8)),
        sa.Column("net_rx_bytes", sa.BigInteger()),
        sa.Column("net_tx_bytes", sa.BigInteger()),
        sa.Column("host_uptime_s", sa.Double()),
        sa.Column("init_uptime_s", sa.Double()),
        sa.Column("agent_uptime_s", sa.Double(), nullable=False),
        sa.Column(
            "collector_errors",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.CheckConstraint("scope IN ('host', 'cgroup')", name="scope_valid"),
        sa.CheckConstraint("cpu_pct BETWEEN 0 AND 100", name="cpu_pct_range"),
        sa.CheckConstraint(
            "cpu_limit > 0 AND cpu_limit < 'Infinity'::float8", name="cpu_limit_positive"
        ),
        sa.CheckConstraint("cpu_limit_source IN ('cgroup', 'host')", name="cpu_limit_source_valid"),
        sa.CheckConstraint("mem_limit_source IN ('cgroup', 'host')", name="mem_limit_source_valid"),
        non_negative("mem_used_bytes"),
        non_negative("mem_limit_bytes"),
        non_negative("net_rx_bytes"),
        non_negative("net_tx_bytes"),
        finite_non_negative("host_uptime_s"),
        finite_non_negative("init_uptime_s"),
        finite_non_negative("agent_uptime_s"),
    )
    # The primary key (server_id, ts) serves per-server history queries; this index
    # serves retention, which deletes by age across all servers.
    op.create_index("ix_metric_samples_ts", "metric_samples", ["ts"])
    op.create_table(
        "disk_samples",
        sa.Column("server_id", sa.Uuid(), primary_key=True),
        sa.Column("ts", TZ, primary_key=True),
        sa.Column("mount", sa.String(255), primary_key=True),
        sa.Column("used_bytes", sa.BigInteger(), nullable=False),
        sa.Column("total_bytes", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["server_id", "ts"],
            ["metric_samples.server_id", "metric_samples.ts"],
            ondelete="CASCADE",
        ),
        non_negative("used_bytes"),
        sa.CheckConstraint("used_bytes <= total_bytes", name="disk_used_within_total"),
    )


def downgrade() -> None:
    op.drop_table("disk_samples")
    op.drop_index("ix_metric_samples_ts", table_name="metric_samples")
    op.drop_table("metric_samples")
    op.drop_table("servers")
