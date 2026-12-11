import type { Row } from "./types";

export type TimedRow = Row & { x: number };

/** Numeric time for a to-scale axis, plus an empty point wherever samples are missing
 *  for more than one and a half steps, so lines break across outages instead of
 *  joining the values on either side. */
export function withGaps(rows: Row[], stepS: number): TimedRow[] {
  const sorted = [...rows].sort((a, b) => a.t.localeCompare(b.t));
  const step = stepS * 1000;
  const out: TimedRow[] = [];
  for (const row of sorted) {
    const x = Date.parse(row.t);
    const previous = out.at(-1);
    if (previous && x - previous.x > 1.5 * step) {
      const gap: TimedRow = { t: new Date(previous.x + step).toISOString(), x: previous.x + step };
      for (const key of Object.keys(row)) if (key !== "t") gap[key] = null;
      gap.x = previous.x + step;
      out.push(gap);
    }
    out.push({ ...row, x });
  }
  return out;
}
