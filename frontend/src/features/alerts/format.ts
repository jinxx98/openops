/** Wording and units for alerts and rules. */

import type { Alert, Rule } from "../../api/queries";
import { ApiError } from "../../api/client";
import { formatRate } from "../../format";

export type Metric = Rule["metric"];

export const METRICS: { id: Metric; label: string }[] = [
  { id: "cpu_pct", label: "CPU" },
  { id: "mem_pct", label: "Memory" },
  { id: "disk_pct", label: "Disk" },
  { id: "net_rx_rate", label: "Received traffic" },
  { id: "net_tx_rate", label: "Sent traffic" },
];

export const metricLabel = (metric: Metric) => METRICS.find((m) => m.id === metric)!.label;
export const isRate = (metric: Metric) => metric === "net_rx_rate" || metric === "net_tx_rate";
export const unitOf = (metric: Metric) => (isRate(metric) ? "B/s" : "%");

export function formatValue(metric: Metric | null | undefined, value: number): string {
  if (metric && isRate(metric)) return formatRate(value);
  return `${Math.round(value * 10) / 10} %`;
}

/** Local clock time; the date is added when it is not today. */
export function clock(iso: string, now = new Date()): string {
  const at = new Date(iso);
  const time = at.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  if (at.toDateString() === now.toDateString()) return time;
  return `${at.toLocaleDateString(undefined, { day: "numeric", month: "short" })}, ${time}`;
}

export function fullTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { hourCycle: "h23" });
}

const RANK = { critical: 0, warning: 1 } as const;

/** Most severe first; within a severity, verified before unverified, then newest. */
export function sortOpen(alerts: Alert[]): Alert[] {
  return [...alerts].sort(
    (a, b) =>
      RANK[a.severity] - RANK[b.severity] ||
      Number(a.stale) - Number(b.stale) ||
      b.started_at.localeCompare(a.started_at),
  );
}

/** "94.2 % at 14:40", "failing at 14:40", or "—". */
export function lastValue(alert: Alert): string {
  if (!alert.last_value_at) return "—";
  const at = clock(alert.last_value_at);
  const value =
    alert.last_value != null
      ? `${formatValue(alert.metric, alert.last_value)} at ${at}`
      : `${alert.status === "firing" ? "failing" : "last result"} at ${at}`;
  return alert.stale ? `last value ${value}` : value;
}

export function describeCondition(rule: Rule): string {
  const value = (v: number) => (isRate(rule.metric) ? formatRate(v) : `${v} %`);
  const where = rule.mount ? ` ${rule.mount}` : "";
  const samples = rule.for_samples === 1 ? "1 sample" : `${rule.for_samples} samples`;
  return (
    `${metricLabel(rule.metric)}${where} ${rule.operator} ${value(rule.threshold)} ` +
    `for ${samples}, clears at ${value(rule.clear_threshold)}`
  );
}

export const RULE_FIELDS = [
  "name",
  "metric",
  "operator",
  "threshold",
  "clear_threshold",
  "for_samples",
  "severity",
  "server_id",
  "mount",
  "enabled",
] as const;
export type RuleField = (typeof RULE_FIELDS)[number];

const isField = (value: unknown): value is RuleField =>
  typeof value === "string" && (RULE_FIELDS as readonly string[]).includes(value);

/** Map an API error to messages per form field, plus one for the whole form. */
export function fieldErrors(error: unknown): {
  fields: Partial<Record<RuleField, string>>;
  form?: string;
} {
  if (!(error instanceof ApiError)) {
    return { fields: {}, form: error instanceof Error ? error.message : "Something went wrong." };
  }
  const fields: Partial<Record<RuleField, string>> = {};
  if (error.status === 409) fields.name = error.message;
  const prefixed = /^([a-z_]+): (.*)$/.exec(error.message);
  if (prefixed && isField(prefixed[1])) fields[prefixed[1]] = prefixed[2];
  const unmatched: string[] = [];
  for (const item of (error.problem.errors ?? []) as { loc?: unknown[]; msg?: string }[]) {
    const message = (item.msg ?? "").replace(/^Value error, /, "");
    const located = [...(item.loc ?? [])].reverse().find(isField);
    const named = RULE_FIELDS.find(
      (f) => message.startsWith(`${f}:`) || message.startsWith(`${f} `),
    );
    const field = located ?? named;
    if (field) fields[field] = message.replace(new RegExp(`^${field}: `), "");
    else if (message) unmatched.push(message);
  }
  const form = unmatched.length
    ? unmatched.join(" ")
    : Object.keys(fields).length
      ? undefined
      : error.message;
  return { fields, form };
}
