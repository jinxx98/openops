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
    firing_alerts: 0,
    stale_alerts: 0,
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

import type { Metrics, ServerDetail } from "../api/queries";

export function detail(overrides: Partial<ServerDetail> = {}): ServerDetail {
  const summary = FLEET[0];
  return {
    id: summary.id,
    name: summary.name,
    hostname: summary.hostname,
    os_name: summary.os_name,
    status: "online",
    last_seen_at: summary.last_seen_at,
    latest: summary.latest,
    check_counts: { passing: 1, failing: 1 },
    firing_alerts: 0,
    stale_alerts: 0,
    checks: [
      {
        name: "api-health",
        kind: "http",
        ok: false,
        latency_ms: 2.1,
        detail: "status 503",
        ts: summary.last_seen_at!,
      },
      {
        name: "api-process",
        kind: "process",
        ok: true,
        latency_ms: null,
        detail: "pid 8",
        ts: summary.last_seen_at!,
      },
    ],
    kernel: "6.8.0-49-generic",
    agent_version: "0.1.0",
    scope: "cgroup",
    expected_interval_s: 15,
    host_uptime_s: 300_000,
    init_uptime_s: 120,
    disks: [
      { mount: "/", used_bytes: 30, total_bytes: 100 },
      { mount: "/data", used_bytes: 1, total_bytes: 100 },
    ],
    ...overrides,
  };
}

export const METRICS: Metrics = {
  step_s: 15,
  points: [
    {
      t: "2026-12-10T14:00:00Z",
      cpu_pct: 20.4,
      mem_pct: 41.2,
      net_rx_rate: 1500,
      net_tx_rate: 300,
    },
    {
      t: "2026-12-10T14:00:15Z",
      cpu_pct: 93.6,
      mem_pct: 42.8,
      net_rx_rate: 1700,
      net_tx_rate: 320,
    },
  ],
  disks: {
    "/": [{ t: "2026-12-10T14:00:00Z", used_pct: 30 }],
    "/data": [{ t: "2026-12-10T14:00:00Z", used_pct: 1 }],
  },
};
