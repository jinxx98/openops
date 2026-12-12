import { CircleOff } from "lucide-react";
import type { ServerDetail } from "../../api/queries";
import { clock } from "../alerts/format";

/**
 * Not a live region: its text changes with the unverified count and the date,
 * which are not changes of state. The transition itself is announced by
 * ServerStateAnnouncement.
 */
export function OfflineNotice({ server }: { server: ServerDetail }) {
  const n = server.stale_alerts;
  return (
    <section aria-label="Server offline" className="oo-banner oo-tone-crit">
      <CircleOff aria-hidden="true" size={16} />
      <p>
        {server.name} stopped reporting
        {server.last_seen_at ? ` after ${clock(server.last_seen_at)}` : ""}.{" "}
        {n
          ? `${n} open alert${n === 1 ? "" : "s"} cannot be verified until data arrives again; ${n === 1 ? "it stays" : "they stay"} open meanwhile.`
          : "Its alerts will be checked again when data arrives."}
      </p>
    </section>
  );
}

/**
 * Always rendered, so screen readers track it; its text depends only on the
 * status, so it speaks when the server goes offline and at no other refresh.
 */
export function ServerStateAnnouncement({ server }: { server: ServerDetail }) {
  return (
    <output className="oo-visually-hidden" data-testid="server-state-announcement">
      {server.status === "offline" ? `${server.name} stopped reporting.` : ""}
    </output>
  );
}
