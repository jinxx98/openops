import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import {
  type Metrics,
  type ServerDetail,
  type TimeRange,
  useMetrics,
  useServer,
} from "../../api/queries";
import { ChartPanel } from "../../components/charts/ChartPanel";
import type { Row } from "../../components/charts/types";
import { ErrorState, Loading } from "../../components/States";
import { ChecksTable } from "./ChecksTable";
import { StatusBadge } from "../../components/StatusBadge";
import { Tabs } from "../../components/Tabs";
import { ServerAlerts } from "../alerts/ServerAlerts";
import { OfflineNotice, ServerStateAnnouncement } from "./OfflineNotice";
import { formatAge, formatBytes, formatDuration, formatRate } from "../../format";

const RANGES: { id: TimeRange; label: string }[] = [
  { id: "1h", label: "1 h" },
  { id: "6h", label: "6 h" },
  { id: "24h", label: "24 h" },
  { id: "7d", label: "7 d" },
];
const pct = (v: number) => `${v.toFixed(1)}%`;
const pctTick = (v: number) => `${Math.round(v)}%`;

function limitText(server: ServerDetail): string {
  const latest = server.latest;
  if (!latest) return "—";
  const cpu = latest.cpu_limit == null ? "all CPUs" : `${latest.cpu_limit} CPU`;
  const memory = formatBytes(latest.mem_limit_bytes);
  const source = latest.mem_limit_source === "host" ? " (host total)" : "";
  return `${server.scope ?? "—"} · ${cpu} · ${memory}${source}`;
}

function Facts({ server }: { server: ServerDetail }) {
  const facts: [string, string][] = [
    ["Hostname", server.hostname ?? "—"],
    ["Operating system", server.os_name ?? "—"],
    ["Resource scope", limitText(server)],
    ["Agent", server.agent_version ?? "—"],
    ["Uptime", formatDuration(server.init_uptime_s)],
    ["Last contact", formatAge(server.last_seen_at)],
  ];
  return (
    <ul className="oo-facts" aria-label="Server facts">
      {facts.map(([label, value]) => (
        <li key={label}>
          <span className="oo-facts__label">{label}</span>
          <span className="oo-mono">{value}</span>
        </li>
      ))}
    </ul>
  );
}

function MetricsTab({ metrics }: { metrics: Metrics }) {
  const stepS = metrics.step_s;
  const rows = metrics.points as unknown as Row[];
  const disks = Object.keys(metrics.disks).slice(0, 2);
  const diskRows: Row[] = [];
  const byTime = new Map<string, Row>();
  disks.forEach((mount, i) =>
    metrics.disks[mount].forEach((p) => {
      const row: Row = byTime.get(p.t) ?? { t: p.t };
      row[`d${i}`] = p.used_pct;
      byTime.set(p.t, row);
    }),
  );
  diskRows.push(...[...byTime.values()].sort((a, b) => a.t.localeCompare(b.t)));
  return (
    <div className="oo-grid-2">
      <ChartPanel
        title="CPU utilisation"
        subtitle="% of the CPU available to this server"
        data={rows}
        series={[{ key: "cpu_pct", label: "CPU", colorToken: "--oo-series-1" }]}
        stepS={stepS}
        unit="%"
        format={pct}
        tickFormat={pctTick}
        domain={[0, 100]}
      />
      <ChartPanel
        title="Memory used"
        subtitle="% of the memory limit"
        data={rows}
        series={[{ key: "mem_pct", label: "Memory", colorToken: "--oo-series-1" }]}
        stepS={stepS}
        unit="%"
        format={pct}
        tickFormat={pctTick}
        domain={[0, 100]}
      />
      <ChartPanel
        title="Network throughput"
        subtitle="bytes per second"
        data={rows}
        series={[
          { key: "net_rx_rate", label: "Received", colorToken: "--oo-series-1" },
          { key: "net_tx_rate", label: "Sent", colorToken: "--oo-series-2" },
        ]}
        stepS={stepS}
        unit="B/s"
        format={formatRate}
      />
      <ChartPanel
        title="Disk used"
        subtitle="% per mount point"
        data={diskRows}
        series={disks.map((mount, i) => ({
          key: `d${i}`,
          label: mount,
          colorToken: i === 0 ? "--oo-series-1" : "--oo-series-2",
        }))}
        stepS={stepS}
        unit="%"
        format={pct}
        tickFormat={pctTick}
        domain={[0, 100]}
      />
    </div>
  );
}

function InfoTab({ server }: { server: ServerDetail }) {
  const rows: [string, string][] = [
    ["Kernel", server.kernel ?? "—"],
    ["Host uptime", formatDuration(server.host_uptime_s)],
    ["Expected interval", `${server.expected_interval_s} s`],
    ...server.disks.map((d): [string, string] => [
      `Disk ${d.mount}`,
      `${formatBytes(d.used_bytes)} of ${formatBytes(d.total_bytes)}`,
    ]),
  ];
  return (
    <table className="oo-table">
      <tbody>
        {rows.map(([k, v]) => (
          <tr key={k}>
            <th scope="row">{k}</th>
            <td className="oo-mono">{v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function ServerDetailPage() {
  const { id = "" } = useParams();
  const [range, setRange] = useState<TimeRange>("1h");
  const [tab, setTab] = useState("metrics");
  const server = useServer(id);
  const metrics = useMetrics(id, range);

  if (server.isPending) return <Loading label="Loading server" />;
  if (server.error)
    return <ErrorState error={server.error} onRetry={() => void server.refetch()} />;
  const s = server.data;

  return (
    <>
      <nav aria-label="Breadcrumb" className="oo-breadcrumb">
        <Link to="/servers">Servers</Link> <ChevronRight aria-hidden="true" size={12} />
        <span aria-current="page">{s.name}</span>
      </nav>
      <header className="oo-page-head">
        <div>
          <p className="oo-eyebrow">{s.os_name ?? "Server"}</p>
          <h1 className="oo-title">
            {s.name} <StatusBadge status={s.status} />
          </h1>
        </div>
        <fieldset className="oo-segmented">
          <legend className="oo-visually-hidden">Time range</legend>
          {RANGES.map((r) => (
            <button
              key={r.id}
              type="button"
              aria-pressed={r.id === range}
              onClick={() => setRange(r.id)}
            >
              {r.label}
            </button>
          ))}
        </fieldset>
      </header>
      <ServerStateAnnouncement server={s} />
      {s.status === "offline" && <OfflineNotice server={s} />}
      <Facts server={s} />
      <Tabs
        label="Server sections"
        selected={tab}
        onSelect={setTab}
        tabs={[
          {
            id: "metrics",
            title: "Metrics",
            content: metrics.error ? (
              <ErrorState error={metrics.error} onRetry={() => void metrics.refetch()} />
            ) : metrics.data ? (
              <MetricsTab metrics={metrics.data} />
            ) : (
              <Loading label="Loading metrics" />
            ),
          },
          { id: "checks", title: "Service checks", content: <ChecksTable checks={s.checks} /> },
          { id: "alerts", title: "Alerts", content: <ServerAlerts serverId={s.id} /> },
          { id: "info", title: "Info", content: <InfoTab server={s} /> },
        ]}
      />
    </>
  );
}
