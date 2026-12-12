import { ArrowDown, ArrowUp, ChevronsUpDown, CircleX } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import type { ServerSummary } from "../../api/queries";
import { Meter } from "../../components/Meter";
import { StatusBadge } from "../../components/StatusBadge";
import { formatAge, formatRate, percent } from "../../format";

type Key = "name" | "status" | "cpu" | "memory" | "disk";
type Direction = "ascending" | "descending";

const current = (s: ServerSummary) => (s.status === "online" ? s.latest : null);

const VALUE: Record<Key, (s: ServerSummary) => string | number> = {
  name: (s) => s.name,
  status: (s) => ({ offline: 0, unknown: 1, online: 2 })[s.status],
  cpu: (s) => current(s)?.cpu_pct ?? -1,
  memory: (s) => percent(current(s)?.mem_used_bytes, current(s)?.mem_limit_bytes) ?? -1,
  disk: (s) => current(s)?.disk_root_pct ?? -1,
};

const COLUMNS: { key: Key; label: string; first: Direction }[] = [
  { key: "name", label: "Server", first: "ascending" },
  { key: "status", label: "Status", first: "ascending" },
  { key: "cpu", label: "CPU", first: "descending" },
  { key: "memory", label: "Memory", first: "descending" },
  { key: "disk", label: "Disk /", first: "descending" },
];

export function ServerTable({
  servers,
  sortable = false,
}: {
  servers: ServerSummary[];
  sortable?: boolean;
}) {
  const [sort, setSort] = useState<{ key: Key; direction: Direction }>({
    key: "name",
    direction: "ascending",
  });
  const rows = useMemo(() => {
    const factor = sort.direction === "ascending" ? 1 : -1;
    return [...servers].sort((a, b) => {
      const x = VALUE[sort.key](a);
      const y = VALUE[sort.key](b);
      return (x < y ? -1 : x > y ? 1 : 0) * factor;
    });
  }, [servers, sort]);

  function toggle(key: Key, first: Direction) {
    setSort((prev) =>
      prev.key === key
        ? { key, direction: prev.direction === "ascending" ? "descending" : "ascending" }
        : { key, direction: first },
    );
  }

  return (
    <div className="oo-table-wrap">
      <table className="oo-table">
        <thead>
          <tr>
            {COLUMNS.map(({ key, label, first }) => {
              const active = sortable && sort.key === key;
              const Icon = !active
                ? ChevronsUpDown
                : sort.direction === "ascending"
                  ? ArrowUp
                  : ArrowDown;
              return (
                <th key={key} scope="col" aria-sort={active ? sort.direction : undefined}>
                  {sortable ? (
                    <button type="button" className="oo-sort" onClick={() => toggle(key, first)}>
                      {label} <Icon aria-hidden="true" size={12} />
                    </button>
                  ) : (
                    label
                  )}
                </th>
              );
            })}
            <th scope="col">Network</th>
            <th scope="col">Checks</th>
            <th scope="col">Last seen</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((s) => {
            const latest = current(s);
            return (
              <tr key={s.id} className={s.status === "offline" ? "is-stale" : undefined}>
                <th scope="row">
                  <Link to={`/servers/${s.id}`} className="oo-server-link">
                    {s.name}
                  </Link>
                  <span className="oo-sub">{s.os_name ?? "—"}</span>
                </th>
                <td>
                  <StatusBadge status={s.status} />
                  {s.firing_alerts > 0 && (
                    <span className="oo-sub">
                      {s.firing_alerts} open alert{s.firing_alerts === 1 ? "" : "s"}
                      {s.stale_alerts ? ` · ${s.stale_alerts} unverified` : ""}
                    </span>
                  )}
                </td>
                <td>
                  <Meter label={`${s.name} CPU`} value={latest?.cpu_pct} />
                </td>
                <td>
                  <Meter
                    label={`${s.name} memory`}
                    value={percent(latest?.mem_used_bytes, latest?.mem_limit_bytes)}
                  />
                </td>
                <td>
                  <Meter label={`${s.name} disk`} value={latest?.disk_root_pct} />
                </td>
                <td className="oo-mono">
                  <div className="oo-net__pair">
                    <span>
                      <ArrowDown aria-hidden="true" size={12} />
                      <span className="oo-visually-hidden">Received </span>
                      {formatRate(latest?.net_rx_rate)}
                    </span>
                    <span>
                      <ArrowUp aria-hidden="true" size={12} />
                      <span className="oo-visually-hidden">Sent </span>
                      {formatRate(latest?.net_tx_rate)}
                    </span>
                  </div>
                </td>
                <td>
                  {s.checks.failing > 0 ? (
                    <span className="oo-badge oo-tone-crit">
                      <CircleX aria-hidden="true" size={14} strokeWidth={2.25} />
                      {s.checks.failing} failing
                    </span>
                  ) : (
                    <span className="oo-sub">{s.checks.passing} passing</span>
                  )}
                </td>
                <td className="oo-mono">{formatAge(s.last_seen_at)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
