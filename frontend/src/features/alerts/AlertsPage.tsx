import { useState } from "react";
import { useAlerts, useServers } from "../../api/queries";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { Tabs } from "../../components/Tabs";
import { OpenAlertsTable, ResolvedAlertsTable } from "./AlertTables";
import { RulesPanel } from "./RulesPanel";

function OpenTab() {
  const alerts = useAlerts({ status: "firing" });
  const [hideUnverified, setHideUnverified] = useState(false);
  if (alerts.isPending) return <Loading label="Loading alerts" />;
  if (alerts.error)
    return <ErrorState error={alerts.error} onRetry={() => void alerts.refetch()} />;
  const open = alerts.data.filter((a) => a.status === "firing");
  const shown = hideUnverified ? open.filter((a) => !a.stale) : open;
  if (!open.length)
    return (
      <EmptyState title="No open alerts">
        <p>Alerts open when a rule's condition holds, a server stops reporting or a check fails.</p>
      </EmptyState>
    );
  return (
    <>
      <label className="oo-check">
        <input
          type="checkbox"
          checked={hideUnverified}
          onChange={(e) => setHideUnverified(e.target.checked)}
        />
        Hide unverified alerts
      </label>
      {shown.length ? (
        <OpenAlertsTable alerts={shown} />
      ) : (
        <p className="oo-state">All open alerts are unverified and hidden.</p>
      )}
    </>
  );
}

function ResolvedTab() {
  const alerts = useAlerts({ status: "resolved" });
  if (alerts.isPending) return <Loading label="Loading alerts" />;
  if (alerts.error)
    return <ErrorState error={alerts.error} onRetry={() => void alerts.refetch()} />;
  const resolved = alerts.data.filter((a) => a.status === "resolved");
  if (!resolved.length)
    return (
      <EmptyState title="No resolved alerts">
        <p>Alerts appear here once their problem has ended.</p>
      </EmptyState>
    );
  return <ResolvedAlertsTable alerts={resolved} />;
}

export function AlertsPage() {
  const [tab, setTab] = useState("open");
  const servers = useServers();
  return (
    <>
      <header className="oo-page-head">
        <div>
          <p className="oo-eyebrow">Alerting</p>
          <h1 className="oo-title">Alerts</h1>
        </div>
      </header>
      <section className="oo-panel" aria-label="Alerts">
        <Tabs
          label="Alert state"
          selected={tab}
          onSelect={setTab}
          tabs={[
            { id: "open", title: "Open", content: <OpenTab /> },
            { id: "resolved", title: "Resolved", content: <ResolvedTab /> },
          ]}
        />
      </section>
      <RulesPanel servers={servers.data ?? []} />
    </>
  );
}
