"""Service check results per sample.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "service_checks",
        sa.Column("server_id", sa.Uuid(), primary_key=True),
        sa.Column("ts", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("name", sa.String(64), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("latency_ms", sa.Double()),
        sa.Column("detail", sa.String(255), nullable=False),
        sa.ForeignKeyConstraint(
            ["server_id", "ts"],
            ["metric_samples.server_id", "metric_samples.ts"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "kind IN ('process', 'tcp', 'http', 'systemd')", name="check_kind_valid"
        ),
        sa.CheckConstraint(
            "latency_ms >= 0 AND latency_ms < 'Infinity'::float8",
            name="latency_ms_finite_non_negative",
        ),
    )


def downgrade() -> None:
    op.drop_table("service_checks")
