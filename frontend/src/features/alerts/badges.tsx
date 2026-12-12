import { CircleAlert, CircleDashed, TriangleAlert } from "lucide-react";
import type { Alert } from "../../api/queries";
import { clock } from "./format";

const SEVERITY = {
  critical: { label: "Critical", Icon: CircleAlert, tone: "crit" },
  warning: { label: "Warning", Icon: TriangleAlert, tone: "warn" },
} as const;

/** Colour always comes with an icon and a word. */
export function SeverityBadge({ severity }: { severity: Alert["severity"] }) {
  const { label, Icon, tone } = SEVERITY[severity];
  return (
    <span className={`oo-badge oo-tone-${tone}`}>
      <Icon aria-hidden="true" size={14} strokeWidth={2.25} />
      {label}
    </span>
  );
}

/** An open alert whose server is offline: not resolved, just impossible to check. */
export function UnverifiedNote({ since }: { since: string | null }) {
  return (
    <span className="oo-unverified">
      <CircleDashed aria-hidden="true" size={13} strokeWidth={2.25} />
      Unverified — server offline{since ? ` since ${clock(since)}` : ""}
    </span>
  );
}
