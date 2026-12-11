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
import { useTheme } from "../../themeContext";
import { withGaps } from "./gaps";
import type { Row, Series } from "./types";

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

const DAY_MS = 86_400_000;

function timeTick(spanMs: number) {
  const withDate = spanMs > DAY_MS;
  return (value: number) =>
    new Date(value).toLocaleString([], {
      ...(withDate ? { day: "numeric", month: "short" } : {}),
      hour: "2-digit",
      minute: "2-digit",
    });
}

interface DotProps {
  rows: Row[];
  dataKey: string;
  color: string;
  cx?: number;
  cy?: number;
  index?: number;
  value?: unknown;
}

/** Recharts clones this for every point; only points with no neighbours are drawn. */
function IsolatedDot({ rows, dataKey, color, cx, cy, index = -1, value }: DotProps) {
  const alone = rows[index - 1]?.[dataKey] == null && rows[index + 1]?.[dataKey] == null;
  if (value == null || !alone || cx == null || cy == null) return <g />;
  return <circle cx={cx} cy={cy} r={3} fill={color} />;
}

export interface ChartProps {
  data: Row[];
  series: Series[];
  unit: string;
  format: (value: number) => string;
  domain?: [number, number];
  threshold?: { value: number; label: string };
  /** Bucket size of the data, used to detect missing samples. */
  stepS: number;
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
  stepS,
}: ChartProps) {
  useTheme(); // re-render with the new token colours when the theme changes
  const rows = withGaps(data, stepS);
  const span = rows.length > 1 ? rows[rows.length - 1].x - rows[0].x : 0;

  const grid = token("--oo-grid");
  const muted = token("--oo-text-muted");
  const tick = { fill: muted, fontSize: 11, fontFamily: token("--oo-font-mono") };
  return (
    <ResponsiveContainer width="100%" height={180}>
      <LineChart data={rows} margin={{ top: 8, right: 28, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={grid} vertical={false} />
        <XAxis
          dataKey="x"
          type="number"
          scale="time"
          domain={["dataMin", "dataMax"]}
          tickFormatter={timeTick(span)}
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
          labelFormatter={(label) => new Date(Number(label)).toLocaleString()}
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
            // A lone point between gaps would be invisible as a line: show it as a dot.
            dot={<IsolatedDot rows={rows} dataKey={s.key} color={token(s.colorToken)} />}
            connectNulls={false}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
