import { Table2 } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Loading } from "../States";
import type { ChartProps } from "./TimeSeriesChart";

const TimeSeriesChart = lazy(() => import("./TimeSeriesChart"));

interface PanelProps extends ChartProps {
  title: string;
  subtitle?: string;
}

/** A chart with a legend for several series and an accessible table alternative. */
export function ChartPanel({ title, subtitle, ...chart }: PanelProps) {
  const [asTable, setAsTable] = useState(false);
  const empty = chart.data.length === 0;
  return (
    <section className="oo-panel oo-chart-panel" aria-label={title}>
      <div className="oo-panel__head">
        <div>
          <h2 className="oo-h2">{title}</h2>
          {subtitle && <p className="oo-sub">{subtitle}</p>}
        </div>
        <button
          type="button"
          className="oo-icon-btn"
          aria-pressed={asTable}
          onClick={() => setAsTable((v) => !v)}
        >
          <Table2 aria-hidden="true" size={14} /> Show as table
        </button>
      </div>
      {chart.series.length > 1 && (
        <ul className="oo-legend" aria-label="Legend">
          {chart.series.map((s) => (
            <li key={s.key}>
              <span className="oo-legend__swatch" style={{ background: `var(${s.colorToken})` }} />
              {s.label}
            </li>
          ))}
        </ul>
      )}
      {empty ? (
        <p className="oo-sub">No samples in this time range.</p>
      ) : asTable ? (
        // It scrolls: focusable and named so keyboard users can reach and scroll it
        // (the W3C pattern for scrollable regions, WCAG 2.1.1).
        // oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex
        <section className="oo-data-table" tabIndex={0} aria-label={`${title} data`}>
          <table className="oo-table">
            <caption className="oo-visually-hidden">{title}</caption>
            <thead>
              <tr>
                <th scope="col">Time</th>
                {chart.series.map((s) => (
                  <th scope="col" key={s.key}>
                    {s.label} ({chart.unit})
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {chart.data.map((row) => (
                <tr key={row.t}>
                  <th scope="row" className="oo-mono">
                    {new Date(row.t).toLocaleString()}
                  </th>
                  {chart.series.map((s) => {
                    const value = row[s.key];
                    return (
                      <td key={s.key} className="oo-mono">
                        {typeof value === "number" ? chart.format(value) : "—"}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : (
        <Suspense fallback={<Loading label="Loading chart" />}>
          <TimeSeriesChart {...chart} />
        </Suspense>
      )}
    </section>
  );
}
