import type { ServerDetail } from "../../api/queries";
import { CheckBadge } from "../../components/StatusBadge";
import { EmptyState } from "../../components/States";
import { formatAge } from "../../format";

export function ChecksTable({ checks }: { checks: ServerDetail["checks"] }) {
  if (checks.length === 0) {
    return (
      <EmptyState title="No service checks">
        <p>Add [[checks]] entries to the agent configuration to monitor services on this server.</p>
      </EmptyState>
    );
  }
  return (
    // Scrolls on narrow screens and holds nothing focusable: make the region itself
    // reachable by keyboard (W3C scrollable-region pattern, WCAG 2.1.1).
    // oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex
    <section className="oo-table-wrap" tabIndex={0} aria-label="Service checks table">
      <table className="oo-table">
        <caption className="oo-visually-hidden">Service checks</caption>
        <thead>
          <tr>
            <th scope="col">Check</th>
            <th scope="col">Type</th>
            <th scope="col">Result</th>
            <th scope="col">Detail</th>
            <th scope="col">Latency</th>
            <th scope="col">Checked</th>
          </tr>
        </thead>
        <tbody>
          {checks.map((c) => (
            <tr key={c.name}>
              <th scope="row">{c.name}</th>
              <td>{c.kind}</td>
              <td>
                <CheckBadge ok={c.ok} />
              </td>
              <td className="oo-mono">{c.detail}</td>
              <td className="oo-mono">
                {c.latency_ms == null ? "—" : `${c.latency_ms.toFixed(1)} ms`}
              </td>
              <td className="oo-mono">{formatAge(c.ts)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
