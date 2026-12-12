import { History } from "lucide-react";
import type { AlertEvent, EventType } from "../../api/queries";
import { EVENT_TYPES } from "./types";
import { clock, fullTime } from "../alerts/format";

export function EventKind({ type }: { type: EventType }) {
  const { label, Icon, tone } = EVENT_TYPES.find((t) => t.id === type)!;
  return (
    <span className={`oo-badge oo-tone-${tone}`}>
      <Icon aria-hidden="true" size={14} strokeWidth={2.25} />
      {label}
    </span>
  );
}

export function EventTime({ event }: { event: AlertEvent }) {
  return (
    <time dateTime={event.ts} title={fullTime(event.ts)} className="oo-mono">
      {clock(event.ts)}
    </time>
  );
}

/** Shown when the event was decided by data that reached the backend late. */
export function LateLabel({ event }: { event: AlertEvent }) {
  if (!event.late) return null;
  return (
    <span className="oo-late" title={`Received ${fullTime(event.recorded_at)}`}>
      <History aria-hidden="true" size={12} />
      Reported late, received {clock(event.recorded_at)}
    </span>
  );
}
