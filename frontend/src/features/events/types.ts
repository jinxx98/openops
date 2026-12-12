import { BellRing, CircleCheck, CircleHelp, CircleOff, Plug } from "lucide-react";
import type { EventType } from "../../api/queries";

export const EVENT_TYPES: { id: EventType; label: string; Icon: typeof BellRing; tone: string }[] =
  [
    { id: "alert_fired", label: "Alert fired", Icon: BellRing, tone: "crit" },
    { id: "alert_resolved", label: "Alert resolved", Icon: CircleCheck, tone: "ok" },
    { id: "check_missing", label: "Check missing", Icon: CircleHelp, tone: "muted" },
    { id: "server_offline", label: "Server offline", Icon: CircleOff, tone: "crit" },
    { id: "server_online", label: "Server online", Icon: Plug, tone: "ok" },
  ];

/** Timeline dot colour in the design: fired red, resolved green, the rest neutral. */
export const timelineKind = (type: EventType) =>
  type === "alert_fired" || type === "server_offline"
    ? "fired"
    : type === "alert_resolved" || type === "server_online"
      ? "resolved"
      : "other";
