import { Link } from "react-router";
import { useState } from "react";
import { type EventType, useEvents, useServers } from "../../api/queries";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { EventKind, EventTime, LateLabel } from "./EventKind";
import { EVENT_TYPES } from "./types";

export function EventsPage() {
  const servers = useServers();
  const [serverId, setServerId] = useState("");
  const [type, setType] = useState<EventType | "">("");
  const events = useEvents({ serverId: serverId || undefined, type: type || undefined });
  const items = events.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <>
      <header className="oo-page-head">
        <div>
          <p className="oo-eyebrow">History, newest first</p>
          <h1 className="oo-title">Events</h1>
        </div>
      </header>
      <section className="oo-panel" aria-label="Event log">
        <div className="oo-toolbar">
          <div className="oo-field">
            <label htmlFor="events-server">Server</label>
            <select
              id="events-server"
              value={serverId}
              onChange={(e) => setServerId(e.target.value)}
            >
              <option value="">All servers</option>
              {(servers.data ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
          <div className="oo-field">
            <label htmlFor="events-type">Type</label>
            <select
              id="events-type"
              value={type}
              onChange={(e) => setType(e.target.value as EventType | "")}
            >
              <option value="">All types</option>
              {EVENT_TYPES.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        {events.isPending ? (
          <Loading label="Loading events" />
        ) : events.error ? (
          <ErrorState error={events.error} onRetry={() => void events.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState title="No events yet">
            <p>Alerts opening and closing and servers going offline or online appear here.</p>
          </EmptyState>
        ) : (
          <>
            <div className="oo-table-wrap">
              <table className="oo-table">
                <caption className="oo-visually-hidden">Events</caption>
                <thead>
                  <tr>
                    <th scope="col">Time</th>
                    <th scope="col">Server</th>
                    <th scope="col">Event</th>
                    <th scope="col">Message</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((e) => (
                    <tr key={e.id}>
                      <td>
                        <EventTime event={e} />
                      </td>
                      <td>
                        {e.server_id ? (
                          <Link to={`/servers/${e.server_id}`} className="oo-server-link">
                            {e.server_name}
                          </Link>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <EventKind type={e.type} />
                      </td>
                      <td>
                        {e.message}
                        <LateLabel event={e} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {events.hasNextPage && (
              <button
                type="button"
                className="oo-button oo-load-more"
                disabled={events.isFetchingNextPage}
                onClick={() => void events.fetchNextPage()}
              >
                {events.isFetchingNextPage ? "Loading…" : "Load older events"}
              </button>
            )}
          </>
        )}
      </section>
    </>
  );
}
