"""Alert rules, alerts and events as exposed to the dashboard."""

import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Metric = Literal["cpu_pct", "mem_pct", "disk_pct", "net_rx_rate", "net_tx_rate"]
Severity = Literal["warning", "critical"]
Finite = Annotated[float, Field(allow_inf_nan=False)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RuleIn(BaseModel):
    """Mirrors the database CHECK constraints so errors name the field."""

    model_config = ConfigDict(extra="forbid")
    name: Name
    metric: Metric
    operator: Literal[">", "<"]
    threshold: Finite
    clear_threshold: Finite
    for_samples: int = Field(ge=1, le=100)
    severity: Severity
    server_id: uuid.UUID | None = None
    mount: str | None = Field(default=None, min_length=1, max_length=255)
    enabled: bool = True

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.mount is not None and self.metric != "disk_pct":
            raise ValueError("mount: only disk rules can target a mount")
        wrong_side = (
            self.clear_threshold > self.threshold
            if self.operator == ">"
            else self.clear_threshold < self.threshold
        )
        if wrong_side:
            raise ValueError(
                "clear_threshold must be on the healthy side of threshold "
                "(not above it for '>', not below it for '<')"
            )
        return self


class RulePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    metric: Metric | None = None
    operator: Literal[">", "<"] | None = None
    threshold: Finite | None = None
    clear_threshold: Finite | None = None
    for_samples: int | None = Field(default=None, ge=1, le=100)
    severity: Severity | None = None
    server_id: uuid.UUID | None = None
    mount: str | None = Field(default=None, min_length=1, max_length=255)
    enabled: bool | None = None


class RuleOut(RuleIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime


class AlertOut(BaseModel):
    id: uuid.UUID
    kind: Literal["threshold", "offline", "service"]
    severity: Severity
    status: Literal["firing", "resolved"]
    subject: str | None
    description: str
    started_at: datetime
    resolved_at: datetime | None
    resolved_reason: str | None
    last_value: float | None
    # Measurement time of last_value (or of the check's last result); null for offline alerts.
    last_value_at: datetime | None
    # Firing while its server is offline: the problem can no longer be verified. Never true
    # for the offline alert itself. stale_since is when the server was declared offline.
    stale: bool
    stale_since: datetime | None
    server_id: uuid.UUID
    server_name: str
    rule_id: uuid.UUID | None
    rule_name: str | None
    metric: Metric | None  # the rule's metric, for units; null for built-in alerts


EventType = Literal[
    "alert_fired", "alert_resolved", "check_missing", "server_offline", "server_online"
]


class EventOut(BaseModel):
    id: int
    # When it happened: the sample's time when samples decided it (alert fired or resolved,
    # check missing), otherwise the backend's time (reachability, rule changed or removed).
    ts: datetime
    recorded_at: datetime  # when the backend learned of it; later than ts for late samples
    # Recorded more than three of the server's intervals after it happened (late samples).
    late: bool
    type: EventType
    message: str
    server_id: uuid.UUID | None
    server_name: str | None
    alert_id: uuid.UUID | None


class EventsPage(BaseModel):
    items: list[EventOut]
    # Pass as `before` to get the next (older) page; null on the last page.
    next: str | None
