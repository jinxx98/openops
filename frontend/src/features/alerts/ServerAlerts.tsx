import { useAlerts } from "../../api/queries";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { OpenAlertsTable, ResolvedAlertsTable } from "./AlertTables";

/** The Alerts tab of a server: its open alerts and the ten most recently resolved. */
export function ServerAlerts({ serverId }: { serverId: string }) {
  const open = useAlerts({ status: "firing", serverId });
  const resolved = useAlerts({ status: "resolved", serverId });
  if (open.isPending || resolved.isPending) return <Loading label="Loading alerts" />;
  const error = open.error ?? resolved.error;
  if (error)
    return (
      <ErrorState
        error={error}
        onRetry={() => {
          void open.refetch();
          void resolved.refetch();
        }}
      />
    );
  const firing = (open.data ?? []).filter((a) => a.status === "firing");
  const closed = (resolved.data ?? []).filter((a) => a.status === "resolved").slice(0, 10);
  return (
    <>
      <h3 className="oo-h3">Open</h3>
      {firing.length ? (
        <OpenAlertsTable alerts={firing} showServer={false} />
      ) : (
        <EmptyState title="No open alerts">
          <p>Nothing is wrong on this server right now.</p>
        </EmptyState>
      )}
      <h3 className="oo-h3">Recently resolved</h3>
      {closed.length ? (
        <ResolvedAlertsTable alerts={closed} showServer={false} />
      ) : (
        <EmptyState title="No resolved alerts">
          <p>Alerts of this server appear here once their problem has ended.</p>
        </EmptyState>
      )}
    </>
  );
}
