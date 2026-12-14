"""Sampling interval stored with each sample.

Revision ID: 0005
Revises: 0004

Two samples are contiguous when the second follows within three intervals of the first, using
the first one's interval (ADR-0009). Older rows and older agents have none: readers fall back to
the server's interval.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A nullable column without a default is a catalogue change only. The CHECK is added
    # NOT VALID: validating it would scan the whole table under an exclusive lock (blocking
    # ingest), and every existing row is NULL, so it holds already. New rows are checked.
    op.add_column("metric_samples", sa.Column("interval_s", sa.Integer()))
    op.execute(
        "ALTER TABLE metric_samples ADD CONSTRAINT metric_interval_range"
        " CHECK (interval_s BETWEEN 1 AND 3600) NOT VALID"
    )


def downgrade() -> None:
    op.drop_constraint("metric_interval_range", "metric_samples")
    op.drop_column("metric_samples", "interval_s")
