import type { ServerSummary } from "../api/queries";

const ago = (seconds: number) => new Date(Date.now() - seconds * 1000).toISOString();

function server(overrides: Partial<ServerSummary> & Pick<ServerSummary, "name">): ServerSummary {
  return {
    id: `id-${overrides.name}`,
    hostname: overrides.name,
    os_name: "Ubuntu 24.04.1 LTS",
    status: "online",
    last_seen_at: ago(5),
    latest: {
      ts: ago(5),
      cpu_pct: 20,
      cpu_limit: 1,
      mem_used_bytes: 100 * 2 ** 20,
      mem_limit_bytes: 512 * 2 ** 20,
      mem_limit_source: "cgroup",
      disk_root_pct: 30,
      net_rx_rate: 1200,
      net_tx_rate: 3_400_000,
    },
    checks: { passing: 2, failing: 0 },
    ...overrides,
  };
}

export const FLEET: ServerSummary[] = [
  server({ name: "api-01", latest: { ...server({ name: "x" }).latest!, cpu_pct: 94.2 } }),
  server({
    name: "db-01",
    status: "offline",
    last_seen_at: ago(240),
    checks: { passing: 0, failing: 2 },
  }),
  server({ name: "web-01" }),
];
