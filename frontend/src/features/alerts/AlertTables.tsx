import { Link } from "react-router";
import type { Alert } from "../../api/queries";
import { SeverityBadge, UnverifiedNote } from "./badges";
import { clock, fullTime, lastValue, sortOpen } from "./format";

function Time({ iso }: { iso: string | null }) {
  if (!iso) return <>—</>;
  return (
    <time dateTime={iso} title={fullTime(iso)}>
      {clock(iso)}
    </time>
  );
}

function ServerCell({ alert }: { alert: Alert }) {
  return (
    <Link to={`/servers/${alert.server_id}`} className="oo-server-link">
      {alert.server_name}
    </Link>
  );
}

export function OpenAlertsTable({
  alerts,
  showServer = true,
}: {
  alerts: Alert[];
  showServer?: boolean;
}) {
  return (
    <div className="oo-table-wrap">
      <table className="oo-table">
        <caption className="oo-visually-hidden">Open alerts</caption>
        <thead>
          <tr>
            <th scope="col">Severity</th>
            <th scope="col">Alert</th>
            {showServer && <th scope="col">Server</th>}
            <th scope="col">Since</th>
            <th scope="col">Last value</th>
          </tr>
        </thead>
        <tbody>
          {sortOpen(alerts).map((a) => (
            <tr key={a.id} className={a.stale ? "is-stale" : undefined}>
              <td>
                <SeverityBadge severity={a.severity} />
              </td>
              <td>
                <span className="oo-list__title">{a.description}</span>
                {a.stale && (
                  <>
                    <br />
                    <UnverifiedNote since={a.stale_since} />
                  </>
                )}
              </td>
              {showServer && (
                <td>
                  <ServerCell alert={a} />
                </td>
              )}
              <td>
                <Time iso={a.started_at} />
              </td>
              <td className="oo-mono">{lastValue(a)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ResolvedAlertsTable({
  alerts,
  showServer = true,
}: {
  alerts: Alert[];
  showServer?: boolean;
}) {
  return (
    <div className="oo-table-wrap">
      <table className="oo-table">
        <caption className="oo-visually-hidden">Resolved alerts</caption>
        <thead>
          <tr>
            <th scope="col">Severity</th>
            <th scope="col">Alert</th>
            {showServer && <th scope="col">Server</th>}
            <th scope="col">Started</th>
            <th scope="col">Resolved</th>
            <th scope="col">Reason</th>
          </tr>
        </thead>
        <tbody>
          {alerts.map((a) => (
            <tr key={a.id}>
              <td>
                <SeverityBadge severity={a.severity} />
              </td>
              <td>{a.description}</td>
              {showServer && (
                <td>
                  <ServerCell alert={a} />
                </td>
              )}
              <td>
                <Time iso={a.started_at} />
              </td>
              <td>
                <Time iso={a.resolved_at} />
              </td>
              <td>{a.resolved_reason ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
