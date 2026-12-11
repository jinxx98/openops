import { useState } from "react";
import { useServers } from "../../api/queries";
import { ErrorState, Loading } from "../../components/States";
import { NoServers } from "./Overview";
import { ServerTable } from "./ServerTable";

export function ServerList() {
  const servers = useServers();
  const [filter, setFilter] = useState("");
  const shown = servers.data?.filter((s) =>
    `${s.name} ${s.hostname ?? ""}`.toLowerCase().includes(filter.trim().toLowerCase()),
  );
  return (
    <>
      <header className="oo-page-head">
        <div>
          <p className="oo-eyebrow">
            {servers.data ? `${servers.data.length} registered` : "Servers"}
          </p>
          <h1 className="oo-title">Servers</h1>
        </div>
        <input
          type="search"
          className="oo-search"
          aria-label="Filter servers"
          placeholder="Filter by name"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      </header>
      {servers.isPending ? (
        <Loading label="Loading servers" />
      ) : servers.error ? (
        <ErrorState error={servers.error} onRetry={() => void servers.refetch()} />
      ) : servers.data.length === 0 ? (
        <NoServers />
      ) : (
        <section className="oo-panel" aria-label="Servers">
          <ServerTable servers={shown ?? []} sortable />
        </section>
      )}
    </>
  );
}
