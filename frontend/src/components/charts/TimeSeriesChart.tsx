/** Recharts line chart. Loaded lazily, so the charting library is fetched only for the
 *  detail page. Colours come from the theme's CSS tokens. */

import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Row, Series } from "./types";

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

const time = (iso: string) =>
  new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

export interface ChartProps {
  data: Row[];
  series: Series[];
  unit: string;
  format: (value: number) => string;
  domain?: [number, number];
  threshold?: { value: number; label: string };
  /** Axis labels; defaults to `format` (values in tooltips and tables keep full precision). */
  tickFormat?: (value: number) => string;
}

export default function TimeSeriesChart({
  data,
  series,
  unit,
  format,
  domain,
  threshold,
  tickFormat,
}: ChartProps) {
  const grid = token("--oo-grid");
  const muted = token("--oo-text-muted");
  const tick = { fill: muted, fontSize: 11, fontFamily: token("--oo-font-mono") };
  return (
    <ResponsiveContainer width="100%" height={180}>
      <LineChart data={data} margin={{ top: 8, right: 28, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={grid} vertical={false} />
        <XAxis
          dataKey="t"
          tickFormatter={time}
          tick={tick}
          tickLine={false}
          axisLine={{ stroke: grid }}
          minTickGap={40}
        />
        <YAxis
          tick={tick}
          tickLine={false}
          axisLine={false}
          width={56}
          domain={domain ?? [0, "auto"]}
          tickFormatter={(v: number) => (tickFormat ?? format)(v)}
        />
        <Tooltip
          isAnimationActive={false}
          labelFormatter={(label) => new Date(String(label)).toLocaleString()}
          formatter={(value) => (typeof value === "number" ? format(value) : "—")}
          contentStyle={{
            background: token("--oo-surface"),
            border: `1px solid ${token("--oo-border")}`,
            color: token("--oo-text"),
            fontSize: 12,
          }}
        />
        {threshold && (
          <ReferenceLine
            y={threshold.value}
            stroke={token("--oo-warn")}
            strokeDasharray="4 3"
            label={{ value: threshold.label, position: "insideTopLeft", fill: muted, fontSize: 11 }}
          />
        )}
        {series.map((s) => (
          <Line
            key={s.key}
            type="monotone"
            dataKey={s.key}
            name={`${s.label} (${unit})`}
            stroke={token(s.colorToken)}
            strokeWidth={2}
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
