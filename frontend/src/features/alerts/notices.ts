import type { Alert } from "../../api/queries";

/** Open alerts whose id has not been seen yet. Ids are never reused: a problem that opens
 *  again is a new alert and counts as new; staleness or a refresh never does. */
export function newAlerts(seen: ReadonlySet<string>, alerts: Alert[]): Alert[] {
  return alerts.filter((a) => a.status === "firing" && !seen.has(a.id));
}

export function announcement(alert: Alert): string {
  return `New ${alert.severity} alert on ${alert.server_name}: ${alert.description}`;
}
