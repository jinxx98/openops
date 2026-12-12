"""Index for listing events by recording time.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_events_recorded_id", "events", [sa.text("recorded_at DESC"), sa.text("id DESC")]
    )


def downgrade() -> None:
    op.drop_index("ix_events_recorded_id", "events")
