import { ChevronRight } from "lucide-react";
import { Link } from "react-router";
import { useAlerts, useServers } from "../../api/queries";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { formatAge } from "../../format";
import { OpenAlertsPanel, RecentActivity } from "../alerts/OverviewPanels";
import { ServerTable } from "./ServerTable";

export function NoServers() {
  return (
    <EmptyState title="No servers yet">
      <p>
        Register a server with <code>openops-admin create-server NAME</code>, then start the agent
        on it with the key that command prints.
      </p>
    </EmptyState>
  );
}

function Tile({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <section className="oo-tile" aria-label={label}>
      <p className="oo-tile__label">{label}</p>
      <p className="oo-tile__value">{value}</p>
      <p className="oo-tile__note">{note}</p>
    </section>
  );
}

export function Overview() {
  const servers = useServers();
  return (
    <>
      <header className="oo-page-head">
        <div>
          <p className="oo-eyebrow">
            Fleet overview
            {servers.dataUpdatedAt
              ? ` · updated ${new Date(servers.dataUpdatedAt).toLocaleTimeString()}`
              : ""}
          </p>
          <h1 className="oo-title">Overview</h1>
        </div>
      </header>
      {servers.isPending ? (
        <Loading label="Loading servers" />
      ) : servers.error ? (
        <ErrorState error={servers.error} onRetry={() => void servers.refetch()} />
      ) : servers.data.length === 0 ? (
        <NoServers />
      ) : (
        <OverviewContent servers={servers.data} />
      )}
    </>
  );
}

function OverviewContent({
  servers,
}: {
  servers: NonNullable<ReturnType<typeof useServers>["data"]>;
}) {
  const online = servers.filter((s) => s.status === "online");
  const offline = servers.filter((s) => s.status === "offline");
  const busiest = online
    .filter((s) => s.latest?.cpu_pct != null)
    .sort((a, b) => (b.latest!.cpu_pct ?? 0) - (a.latest!.cpu_pct ?? 0))[0];
  const open = servers.reduce((sum, s) => sum + s.firing_alerts, 0);
  const unverified = servers.reduce((sum, s) => sum + s.stale_alerts, 0);
  const alerts = useAlerts({ status: "firing" });
  const firing = (alerts.data ?? []).filter((a) => a.status === "firing");
  const critical = firing.filter((a) => a.severity === "critical").length;
  const breakdown = [
    `${critical} critical`,
    `${firing.length - critical} warning`,
    ...(unverified ? [`${unverified} unverified`] : []),
  ].join(" · ");
  const newest = servers
    .map((s) => s.latest?.ts)
    .filter(Boolean)
    .sort()
    .at(-1);
  return (
    <>
      <section aria-label="Summary" className="oo-tiles">
        <Tile
          label="Servers online"
          value={`${online.length} / ${servers.length}`}
          note={
            offline.length ? `${offline.map((s) => s.name).join(", ")} offline` : "all reporting"
          }
        />
        <Tile
          label="Open alerts"
          value={String(open)}
          note={
            open === 0
              ? "none open"
              : !alerts.data && !alerts.error
                ? "…"
                : firing.length === open
                  ? breakdown
                  : unverified
                    ? `${unverified} unverified`
                    : "open now"
          }
        />
        <Tile
          label="Highest CPU"
          value={busiest ? `${Math.round(busiest.latest!.cpu_pct!)}%` : "—"}
          note={busiest ? busiest.name : "no data"}
        />
        <Tile
          label="Last sample"
          value={newest ? formatAge(newest).replace(" ago", "") : "—"}
          note="expected every 15 s"
        />
      </section>
      <section className="oo-panel" aria-labelledby="servers-h">
        <div className="oo-panel__head">
          <h2 id="servers-h" className="oo-h2">
            Servers
          </h2>
          <Link to="/servers" className="oo-link-more">
            All servers <ChevronRight aria-hidden="true" size={14} />
          </Link>
        </div>
        <ServerTable servers={servers} />
      </section>
      <div className="oo-grid-2">
        <OpenAlertsPanel />
        <RecentActivity />
      </div>
    </>
  );
}
