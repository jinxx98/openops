import { useServers } from "../../api/queries";

export function ServerList() {
  const servers = useServers();
  return (
    <header className="oo-page-head">
      <h1 className="oo-title">Servers</h1>
      <p className="oo-sub">{servers.data ? `${servers.data.length} servers` : ""}</p>
    </header>
  );
}
