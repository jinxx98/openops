import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from openops.models.base import Base


class Server(Base):
    __tablename__ = "servers"
    __table_args__ = (
        CheckConstraint("status IN ('unknown', 'online', 'offline')", name="servers_status"),
        CheckConstraint("expected_interval_s > 0", name="servers_interval_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    api_key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    hostname: Mapped[str | None] = mapped_column(String(255))
    os_name: Mapped[str | None] = mapped_column(String(255))
    kernel: Mapped[str | None] = mapped_column(String(255))
    agent_version: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Time of the last accepted request from the agent: liveness.
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Timestamp of the newest stored sample: guards metadata updates against old batches.
    last_sample_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), server_default="unknown")
    expected_interval_s: Mapped[int] = mapped_column(Integer, server_default="15")
