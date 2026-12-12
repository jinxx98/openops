import { CircleOff } from "lucide-react";
import type { ServerDetail } from "../../api/queries";
import { clock } from "../alerts/format";

/** Absolute times only: relative ones would change on every refresh and be re-announced. */
export function OfflineNotice({ server }: { server: ServerDetail }) {
  const n = server.stale_alerts;
  return (
    <output aria-label="Server offline" className="oo-banner oo-tone-crit">
      <CircleOff aria-hidden="true" size={16} />
      <p>
        {server.name} stopped reporting
        {server.last_seen_at ? ` after ${clock(server.last_seen_at)}` : ""}.{" "}
        {n
          ? `${n} open alert${n === 1 ? "" : "s"} cannot be verified until data arrives again; ${n === 1 ? "it stays" : "they stay"} open meanwhile.`
          : "Its alerts will be checked again when data arrives."}
      </p>
    </output>
  );
}
