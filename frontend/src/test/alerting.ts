import type { Alert, AlertEvent, Rule } from "../api/queries";

/** Times are fixed and the tests run in UTC (see setup.ts), so clock times are stable. */
export const T = (hhmm: string) => `2026-12-12T${hhmm}:00Z`;

export function alert(overrides: Partial<Alert> & Pick<Alert, "id">): Alert {
  return {
    kind: "threshold",
    severity: "warning",
    status: "firing",
    subject: null,
    description: "CPU above 90% (High CPU)",
    started_at: T("14:23"),
    resolved_at: null,
    resolved_reason: null,
    last_value: 94.2,
    last_value_at: T("14:40"),
    stale: false,
    stale_since: null,
    server_id: "id-api-01",
    server_name: "api-01",
    rule_id: "rule-cpu",
    rule_name: "High CPU",
    metric: "cpu_pct",
    ...overrides,
  };
}

export const CPU = alert({ id: "a-cpu" });
export const DISK_STALE = alert({
  id: "a-disk",
  severity: "critical",
  subject: "/data",
  description: "Disk on /data above 90% (Disk almost full)",
  started_at: T("14:30"),
  last_value: 95,
  last_value_at: T("14:35"),
  stale: true,
  stale_since: T("14:36"),
  server_id: "id-db-01",
  server_name: "db-01",
  rule_id: "rule-disk",
  rule_name: "Disk almost full",
  metric: "disk_pct",
});
export const OFFLINE = alert({
  id: "a-off",
  kind: "offline",
  severity: "critical",
  description: "No data received for 45 s",
  started_at: T("14:36"),
  last_value: null,
  last_value_at: null,
  server_id: "id-db-01",
  server_name: "db-01",
  rule_id: null,
  rule_name: null,
  metric: null,
});
export const SERVICE_RESOLVED = alert({
  id: "a-svc",
  kind: "service",
  subject: "nginx",
  description: "Service check nginx failing",
  status: "resolved",
  started_at: T("13:41"),
  resolved_at: T("13:58"),
  resolved_reason: "recovered",
  last_value: null,
  last_value_at: T("13:58"),
  server_id: "id-web-01",
  server_name: "web-01",
  rule_id: null,
  rule_name: null,
  metric: null,
});

export function rule(overrides: Partial<Rule> & Pick<Rule, "id" | "name">): Rule {
  return {
    metric: "cpu_pct",
    operator: ">",
    threshold: 90,
    clear_threshold: 80,
    for_samples: 3,
    severity: "warning",
    server_id: null,
    mount: null,
    enabled: true,
    created_at: T("12:00"),
    ...overrides,
  };
}

export const RULES: Rule[] = [
  rule({ id: "rule-cpu", name: "High CPU" }),
  rule({
    id: "rule-disk",
    name: "Disk almost full",
    metric: "disk_pct",
    threshold: 90,
    clear_threshold: 85,
    for_samples: 1,
    severity: "critical",
  }),
  rule({
    id: "rule-quiet",
    name: "Quiet db memory",
    metric: "mem_pct",
    threshold: 99,
    clear_threshold: 95,
    server_id: "id-db-01",
    enabled: false,
  }),
];

export function event(overrides: Partial<AlertEvent> & Pick<AlertEvent, "id">): AlertEvent {
  return {
    ts: T("14:23"),
    recorded_at: T("14:23"),
    late: false,
    type: "alert_fired",
    message: "api-01: CPU above 90% (High CPU)",
    server_id: "id-api-01",
    server_name: "api-01",
    alert_id: "a-cpu",
    ...overrides,
  };
}

export const EVENTS: AlertEvent[] = [
  event({
    id: 4,
    ts: T("14:36"),
    recorded_at: T("14:36"),
    type: "server_offline",
    message: "db-01 stopped reporting",
    server_id: "id-db-01",
    server_name: "db-01",
    alert_id: "a-off",
  }),
  event({ id: 3 }),
  event({
    id: 2,
    ts: T("13:58"),
    recorded_at: T("14:10"),
    late: true,
    type: "alert_resolved",
    message: "web-01: Service check nginx failing — recovered",
    server_id: "id-web-01",
    server_name: "web-01",
    alert_id: "a-svc",
  }),
];
