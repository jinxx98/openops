import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { type Alert, useAlerts } from "../../api/queries";
import { SeverityBadge } from "./badges";
import { announcement, newAlerts } from "./notices";

const SHOWN = 3;
const KEPT_ANNOUNCEMENTS = 5;

/** Notices for alerts that open while the dashboard is in use, each shown and announced
 *  exactly once. Alerts already open when it loads are the starting point, not news. */
export function NewAlertNotices() {
  const alerts = useAlerts({ status: "firing" });
  const seen = useRef<Set<string> | null>(null);
  const [notices, setNotices] = useState<Alert[]>([]);
  const [spoken, setSpoken] = useState<Alert[]>([]);

  useEffect(() => {
    if (!alerts.data) return;
    if (seen.current === null) {
      seen.current = new Set(alerts.data.map((a) => a.id));
      return;
    }
    const fresh = newAlerts(seen.current, alerts.data);
    if (!fresh.length) return;
    for (const a of fresh) seen.current.add(a.id);
    setNotices((current) => [...fresh, ...current]);
    // Only additions are announced; older lines are dropped silently.
    setSpoken((current) => [...current, ...fresh].slice(-KEPT_ANNOUNCEMENTS));
  }, [alerts.data]);

  const stillFiring = new Set((alerts.data ?? []).map((a) => a.id));
  const dismiss = (id: string) => setNotices((current) => current.filter((a) => a.id !== id));

  return (
    <>
      <div
        data-testid="alert-announcements"
        className="oo-visually-hidden"
        aria-live="polite"
        aria-atomic="false"
      >
        {spoken.map((a) => (
          <p key={a.id}>{announcement(a)}</p>
        ))}
      </div>
      {notices.length > 0 && (
        <section aria-label="New alerts" className="oo-notices">
          {notices.slice(0, SHOWN).map((a) => (
            <article key={a.id} className={`oo-notice oo-notice--${a.severity}`}>
              <SeverityBadge severity={a.severity} />
              <p>
                <strong>New alert:</strong> {a.description} on{" "}
                <Link to={`/servers/${a.server_id}`}>{a.server_name}</Link>
                {alerts.data && !stillFiring.has(a.id) && (
                  <span className="oo-sub"> Resolved since.</span>
                )}
              </p>
              <Link to="/alerts" className="oo-link-more">
                View alerts
              </Link>
              <button
                type="button"
                className="oo-icon-btn"
                aria-label={`Dismiss notice: ${a.description} on ${a.server_name}`}
                onClick={() => dismiss(a.id)}
              >
                <X aria-hidden="true" size={14} />
              </button>
            </article>
          ))}
          {notices.length > SHOWN && (
            <p className="oo-sub">
              and {notices.length - SHOWN} more new alert{notices.length - SHOWN === 1 ? "" : "s"} —{" "}
              <Link to="/alerts">see all</Link>
            </p>
          )}
        </section>
      )}
    </>
  );
}
