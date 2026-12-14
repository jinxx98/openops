import { CircleAlert, CircleCheck, CircleOff, CircleX } from "lucide-react";

const STATUS = {
  online: { label: "Online", Icon: CircleCheck, tone: "ok" },
  offline: { label: "Offline", Icon: CircleOff, tone: "crit" },
  unknown: { label: "Waiting for data", Icon: CircleAlert, tone: "muted" },
} as const;

/** Colour always comes with an icon and a word. */
export function StatusBadge({ status }: { status: keyof typeof STATUS }) {
  const { label, Icon, tone } = STATUS[status];
  return (
    <span className={`oo-badge oo-tone-${tone}`}>
      <Icon aria-hidden="true" size={14} strokeWidth={2.25} />
      {label}
    </span>
  );
}

export function CheckBadge({ ok }: { ok: boolean }) {
  const Icon = ok ? CircleCheck : CircleX;
  return (
    <span className={`oo-badge oo-tone-${ok ? "ok" : "crit"}`}>
      <Icon aria-hidden="true" size={14} strokeWidth={2.25} />
      {ok ? "Passing" : "Failing"}
    </span>
  );
}
