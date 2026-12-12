"""Alert rules, alerts and events, with the default rules.

Revision ID: 0004
Revises: 0003
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TZ = sa.DateTime(timezone=True)
FINITE = "{c} > '-Infinity'::float8 AND {c} < 'Infinity'::float8"  # also rejects NaN

DEFAULT_RULES = [
    ("High CPU", "cpu_pct", ">", 90.0, 80.0, 3, "warning"),
    ("High memory", "mem_pct", ">", 90.0, 85.0, 3, "warning"),
    ("Disk almost full", "disk_pct", ">", 90.0, 85.0, 1, "critical"),
]


def upgrade() -> None:
    rules = op.create_table(
        "alert_rules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("metric", sa.String(16), nullable=False),
        sa.Column("operator", sa.String(1), nullable=False),
        sa.Column("threshold", sa.Double(), nullable=False),
        sa.Column("clear_threshold", sa.Double(), nullable=False),
        sa.Column("for_samples", sa.Integer(), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("server_id", sa.Uuid(), sa.ForeignKey("servers.id", ondelete="CASCADE")),
        sa.Column("mount", sa.String(255)),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", TZ, nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "metric IN ('cpu_pct', 'mem_pct', 'disk_pct', 'net_rx_rate', 'net_tx_rate')",
            name="rule_metric_valid",
        ),
        sa.CheckConstraint("operator IN ('>', '<')", name="rule_operator_valid"),
        sa.CheckConstraint("severity IN ('warning', 'critical')", name="rule_severity_valid"),
        sa.CheckConstraint("for_samples BETWEEN 1 AND 100", name="rule_for_samples_range"),
        sa.CheckConstraint(FINITE.format(c="threshold"), name="rule_threshold_finite"),
        sa.CheckConstraint(FINITE.format(c="clear_threshold"), name="rule_clear_finite"),
        # Hysteresis: the clear threshold lies on the healthy side of the threshold.
        sa.CheckConstraint(
            "(operator = '>' AND clear_threshold <= threshold)"
            " OR (operator = '<' AND clear_threshold >= threshold)",
            name="rule_clear_side",
        ),
        sa.CheckConstraint("mount IS NULL OR metric = 'disk_pct'", name="rule_mount_disk_only"),
    )
    op.create_table(
        "alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("rule_id", sa.Uuid(), sa.ForeignKey("alert_rules.id", ondelete="SET NULL")),
        sa.Column(
            "server_id", sa.Uuid(), sa.ForeignKey("servers.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("subject", sa.String(255)),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("started_at", TZ, nullable=False),
        sa.Column("resolved_at", TZ),
        sa.Column("resolved_reason", sa.String(100)),
        sa.Column("last_value", sa.Double()),
        # Measurement time of the last sample that reported this alert's value or check.
        sa.Column("last_value_at", TZ),
        sa.Column("description", sa.String(500), nullable=False),
        sa.CheckConstraint("kind IN ('threshold', 'offline', 'service')", name="alert_kind_valid"),
        sa.CheckConstraint("status IN ('firing', 'resolved')", name="alert_status_valid"),
        sa.CheckConstraint("severity IN ('warning', 'critical')", name="alert_severity_valid"),
        sa.CheckConstraint(
            "(status = 'firing') = (resolved_at IS NULL)", name="alert_resolved_at_matches_status"
        ),
        sa.CheckConstraint(
            "kind = 'offline' OR last_value_at IS NOT NULL", name="alert_last_value_at_required"
        ),
    )
    # One firing alert per problem (ADR-0004). NULLS NOT DISTINCT: built-in alerts have no
    # rule and server-wide alerts have no subject; plain NULL semantics would allow duplicates.
    op.execute(
        "CREATE UNIQUE INDEX alerts_one_firing_per_problem"
        " ON alerts (server_id, kind, rule_id, subject) NULLS NOT DISTINCT"
        " WHERE status = 'firing'"
    )
    op.create_index("ix_alerts_status_started", "alerts", ["status", sa.text("started_at DESC")])
    op.create_table(
        "events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("server_id", sa.Uuid(), sa.ForeignKey("servers.id", ondelete="CASCADE")),
        sa.Column("alert_id", sa.Uuid(), sa.ForeignKey("alerts.id", ondelete="SET NULL")),
        sa.Column("ts", TZ, nullable=False),  # when it happened (measurement or reception)
        sa.Column("recorded_at", TZ, nullable=False),  # when the backend learned of it
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.CheckConstraint(
            "type IN ('alert_fired', 'alert_resolved', 'check_missing',"
            " 'server_offline', 'server_online')",
            name="event_type_valid",
        ),
    )
    op.create_index("ix_events_ts_id", "events", [sa.text("ts DESC"), sa.text("id DESC")])
    op.create_index("ix_events_server_ts", "events", ["server_id", sa.text("ts DESC")])
    # Foreign keys with ON DELETE SET NULL: without these, deleting a rule or an alert scans.
    op.create_index("ix_events_alert_id", "events", ["alert_id"])
    op.create_index("ix_alerts_rule_id", "alerts", ["rule_id"])
    op.bulk_insert(
        rules,
        [
            {
                "id": uuid.uuid4(),
                "name": name,
                "metric": metric,
                "operator": operator,
                "threshold": threshold,
                "clear_threshold": clear,
                "for_samples": for_samples,
                "severity": severity,
            }
            for name, metric, operator, threshold, clear, for_samples, severity in DEFAULT_RULES
        ],
    )


def downgrade() -> None:
    op.drop_table("events")
    op.drop_table("alerts")
    op.drop_table("alert_rules")
