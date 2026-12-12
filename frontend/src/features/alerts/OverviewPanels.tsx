import { ChevronRight } from "lucide-react";
import { Link } from "react-router";
import { useAlerts, useEvents } from "../../api/queries";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { EventTime, LateLabel } from "../events/EventKind";
import { timelineKind } from "../events/types";
import { SeverityBadge, UnverifiedNote } from "./badges";
import { clock, lastValue, sortOpen } from "./format";

export function OpenAlertsPanel() {
  const alerts = useAlerts({ status: "firing" });
  const open = sortOpen((alerts.data ?? []).filter((a) => a.status === "firing"));
  return (
    <section className="oo-panel" aria-label="Open alerts panel">
      <div className="oo-panel__head">
        <h2 className="oo-h2">Open alerts</h2>
        <Link to="/alerts" className="oo-link-more">
          All alerts <ChevronRight aria-hidden="true" size={14} />
        </Link>
      </div>
      {alerts.isPending ? (
        <Loading label="Loading alerts" />
      ) : alerts.error ? (
        <ErrorState error={alerts.error} onRetry={() => void alerts.refetch()} />
      ) : open.length === 0 ? (
        <EmptyState title="No open alerts">
          <p>Every rule and check is within its limits.</p>
        </EmptyState>
      ) : (
        <ul className="oo-list">
          {open.slice(0, 5).map((a) => (
            <li key={a.id} className={`oo-list__item${a.stale ? " is-stale" : ""}`}>
              <SeverityBadge severity={a.severity} />
              <div>
                <p className="oo-list__title">
                  {a.description} — <Link to={`/servers/${a.server_id}`}>{a.server_name}</Link>
                </p>
                <p className="oo-sub">
                  since {clock(a.started_at)}
                  {a.last_value_at ? ` · ${lastValue(a)}` : ""}
                </p>
                {a.stale && <UnverifiedNote since={a.stale_since} />}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** What is new, by when the backend recorded it, so late data is never missed. */
export function RecentActivity() {
  const events = useEvents({ order: "recorded" });
  const items = (events.data?.pages[0]?.items ?? []).slice(0, 10);
  return (
    <section className="oo-panel" aria-labelledby="activity-h">
      <div className="oo-panel__head">
        <h2 id="activity-h" className="oo-h2">
          Recent activity
        </h2>
        <Link to="/events" className="oo-link-more">
          Event log <ChevronRight aria-hidden="true" size={14} />
        </Link>
      </div>
      {events.isPending ? (
        <Loading label="Loading events" />
      ) : events.error ? (
        <ErrorState error={events.error} onRetry={() => void events.refetch()} />
      ) : items.length === 0 ? (
        <EmptyState title="No events yet">
          <p>Alerts and servers going offline or online appear here.</p>
        </EmptyState>
      ) : (
        <ol className="oo-timeline">
          {items.map((e) => (
            <li key={e.id} className={`oo-timeline__item is-${timelineKind(e.type)}`}>
              <EventTime event={e} />
              <span>
                {e.message}
                <LateLabel event={e} />
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
