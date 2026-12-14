import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ME, fakeApi, renderAt } from "../../test/api";
import { expectAccessible } from "../../test/axe";
import { FLEET, METRICS, detail } from "../../test/fixtures";
import { CPU, DISK_STALE, EVENTS, OFFLINE, SERVICE_RESOLVED } from "../../test/alerting";

afterEach(() => vi.unstubAllGlobals());

/** What the dashboard does when the tab regains focus: refetch every query. */
async function refetch() {
  await act(async () => {
    focusManager.setFocused(false);
    focusManager.setFocused(true);
  });
}

const BUSY_FLEET = FLEET.map((s) =>
  s.name === "db-01"
    ? { ...s, firing_alerts: 2, stale_alerts: 1 }
    : s.name === "api-01"
      ? { ...s, firing_alerts: 1 }
      : s,
);

function api(extra: Record<string, unknown> = {}) {
  return fakeApi({
    ...ME,
    "GET /api/v1/servers": { status: 200, body: BUSY_FLEET },
    "GET /api/v1/alerts": { status: 200, body: [CPU, DISK_STALE, OFFLINE] },
    "GET /api/v1/events": { status: 200, body: { items: EVENTS, next: null } },
    ...extra,
  } as never);
}

test("the overview tile counts open alerts by severity and unverified", async () => {
  api();
  renderAt("/");
  const tile = await screen.findByRole("region", { name: "Open alerts" });
  expect(tile).toHaveTextContent("3");
  await waitFor(() => expect(tile).toHaveTextContent("2 critical · 1 warning · 1 unverified"));
});

test("the overview lists open alerts, most severe first, unverified ones marked", async () => {
  api();
  renderAt("/");
  const panel = await screen.findByRole("region", { name: "Open alerts panel" });
  const items = await within(panel).findAllByRole("listitem");
  expect(items[0]).toHaveTextContent("No data received");
  expect(items[1]).toHaveTextContent("Unverified — server offline since 14:36");
  expect(items[2]).toHaveTextContent("94.2 % at 14:40");
  expect(within(items[2]).getByRole("link", { name: "api-01" })).toHaveAttribute(
    "href",
    "/servers/id-api-01",
  );
  expect(within(panel).getByRole("link", { name: /All alerts/ })).toHaveAttribute(
    "href",
    "/alerts",
  );
});

test("recent activity reads events by recording time and marks late ones", async () => {
  const calls = api();
  renderAt("/");
  const panel = await screen.findByRole("region", { name: "Recent activity" });
  await within(panel).findByText(/stopped reporting/);
  expect(calls.some((c) => c.path === "/api/v1/events?order=recorded")).toBe(true);
  expect(within(panel).getByText(/Reported late/)).toHaveTextContent("received 14:10");
});

test("the server list shows each server's open and unverified alerts", async () => {
  api();
  renderAt("/servers");
  const row = (await screen.findByRole("link", { name: "db-01" })).closest("tr")!;
  expect(row).toHaveTextContent("2 open alerts · 1 unverified");
  const quiet = screen.getByRole("link", { name: "web-01" }).closest("tr")!;
  expect(quiet).not.toHaveTextContent("open alert");
});

const ID = detail().id;

function serveDetail(server = detail()) {
  return fakeApi({
    ...ME,
    "GET /api/v1/servers": { status: 200, body: BUSY_FLEET },
    [`GET /api/v1/servers/${ID}`]: { status: 200, body: server },
    [`GET /api/v1/servers/${ID}/metrics`]: { status: 200, body: METRICS },
    // Each view keeps only the status it asked for, whatever the order of the requests.
    "GET /api/v1/alerts": {
      status: 200,
      body: [CPU, { ...SERVICE_RESOLVED, server_id: ID, server_name: "api-01" }],
    },
  } as never);
}

test("the server detail has an Alerts tab with this server's alerts", async () => {
  const calls = serveDetail();
  renderAt(`/servers/${ID}`);
  await userEvent.click(await screen.findByRole("tab", { name: "Alerts" }));
  const panel = screen.getByRole("tabpanel", { name: "Alerts" });
  expect(await within(panel).findByRole("table", { name: "Open alerts" })).toHaveTextContent(
    "CPU above 90%",
  );
  expect(within(panel).getByRole("table", { name: "Resolved alerts" })).toHaveTextContent(
    "recovered",
  );
  const paths = calls.filter((c) => c.path.startsWith("/api/v1/alerts")).map((c) => c.path);
  expect(paths).toContain(`/api/v1/alerts?status=firing&server_id=${ID}`);
  expect(paths).toContain(`/api/v1/alerts?status=resolved&server_id=${ID}`);
});

test("an offline server explains why its alerts are unverified", async () => {
  serveDetail(detail({ status: "offline", firing_alerts: 2, stale_alerts: 1 }));
  renderAt(`/servers/${ID}`);
  const notice = await screen.findByRole("region", { name: "Server offline" });
  expect(notice).toHaveTextContent(/stopped reporting/);
  expect(notice).toHaveTextContent(/1 open alert cannot be verified/);
});

test("going offline is announced once; a changing unverified count is not", async () => {
  const offline = (stale: number) =>
    detail({ status: "offline", firing_alerts: 2, stale_alerts: stale });
  fakeApi({
    ...ME,
    "GET /api/v1/servers": { status: 200, body: BUSY_FLEET },
    [`GET /api/v1/servers/${ID}`]: [detail(), offline(1), offline(2)].map((body) => ({
      status: 200,
      body,
    })),
    [`GET /api/v1/servers/${ID}/metrics`]: { status: 200, body: METRICS },
    "GET /api/v1/alerts": { status: 200, body: [] },
  } as never);
  renderAt(`/servers/${ID}`);
  const live = await screen.findByTestId("server-state-announcement");
  expect(live.tagName).toBe("OUTPUT"); // implicit role=status, a polite live region
  expect(live).toHaveTextContent(/^$/);

  await refetch();
  const notice = await screen.findByRole("region", { name: "Server offline" });
  expect(notice).toHaveTextContent(/1 open alert cannot/);
  expect(notice.closest("[role=status], [aria-live], output")).toBeNull();
  const said = live.textContent;
  expect(said).toBe(`${detail().name} stopped reporting.`);

  await refetch();
  await waitFor(() => expect(notice).toHaveTextContent(/2 open alerts cannot/));
  expect(live.textContent).toBe(said);
  expect(screen.getByTestId("server-state-announcement")).toBe(live);
});

test("overview with alerts has no serious accessibility violations", async () => {
  api();
  renderAt("/");
  await screen.findByRole("region", { name: "Open alerts panel" });
  await screen.findByText(/stopped reporting/);
  await expectAccessible();
});

test("the tile shows no breakdown while the two sources disagree", async () => {
  api({ "GET /api/v1/alerts": { status: 200, body: [CPU] } }); // servers say 3, alerts say 1
  renderAt("/");
  const tile = await screen.findByRole("region", { name: "Open alerts" });
  expect(tile).toHaveTextContent("3");
  await waitFor(() => expect(tile).not.toHaveTextContent("…"));
  expect(tile).not.toHaveTextContent("critical");
});
