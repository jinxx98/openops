import { focusManager } from "@tanstack/react-query";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ME, fakeApi, renderAt } from "../../test/api";
import { expectAccessible } from "../../test/axe";
import { FLEET } from "../../test/fixtures";
import { CPU, DISK_STALE, alert } from "../../test/alerting";
import { newAlerts } from "./notices";

afterEach(() => {
  vi.unstubAllGlobals();
  document.title = "OpenOps";
});

/** What the dashboard does when the tab regains focus: refetch every query. */
async function refetch() {
  await act(async () => {
    focusManager.setFocused(false);
    focusManager.setFocused(true);
  });
}

function api(firing: unknown[][], fleet = FLEET) {
  return fakeApi({
    ...ME,
    "GET /api/v1/servers": { status: 200, body: fleet },
    "GET /api/v1/alerts": firing.map((body) => ({ status: 200, body })),
  } as never);
}

const notices = () => screen.queryByRole("region", { name: "New alerts" });
const announcements = () => screen.getByTestId("alert-announcements").querySelectorAll("p");

test("new alerts are those not seen before", () => {
  const seen = new Set(["a-cpu"]);
  expect(newAlerts(seen, [CPU, DISK_STALE]).map((a) => a.id)).toEqual(["a-disk"]);
  expect(newAlerts(seen, [{ ...DISK_STALE, status: "resolved" }])).toEqual([]);
});

test("alerts already open when the dashboard loads do not notify", async () => {
  api([[CPU]]);
  renderAt("/");
  await screen.findByRole("link", { name: "web-01" });
  await refetch();
  expect(notices()).toBeNull();
  expect(announcements()).toHaveLength(0);
});

test("a new alert is shown and announced once, however often the data refreshes", async () => {
  api([[CPU], [CPU, DISK_STALE]]);
  renderAt("/");
  await screen.findByRole("link", { name: "web-01" });
  await refetch();
  const region = await screen.findByRole("region", { name: "New alerts" });
  const [notice] = within(region).getAllByRole("article");
  expect(notice).toHaveTextContent("Critical");
  expect(notice).toHaveTextContent("Disk on /data above 90% (Disk almost full)");
  expect(notice).toHaveTextContent("db-01");
  expect(within(notice).getByRole("link", { name: /View alerts/ })).toHaveAttribute(
    "href",
    "/alerts",
  );
  await refetch();
  await refetch();
  expect(within(region).getAllByRole("article")).toHaveLength(1);
  expect(announcements()).toHaveLength(1);
  expect(announcements()[0]).toHaveTextContent(
    "New critical alert on db-01: Disk on /data above 90% (Disk almost full)",
  );
  expect(region).not.toHaveAttribute("aria-live");
});

test("a dismissed notice stays dismissed; a problem that opens again notifies again", async () => {
  const reopened = alert({ id: "a-cpu-2", started_at: "2026-12-12T15:00:00Z" });
  api([[], [CPU], [CPU], [], [reopened]]);
  renderAt("/");
  await screen.findByRole("link", { name: "web-01" });
  await refetch();
  await userEvent.click(await screen.findByRole("button", { name: /Dismiss/ }));
  expect(notices()).toBeNull();
  await refetch(); // still open: no new notice
  expect(notices()).toBeNull();
  await refetch(); // resolved
  await refetch(); // the same problem opens again as a new alert
  expect(await screen.findByRole("region", { name: "New alerts" })).toHaveTextContent(
    "CPU above 90%",
  );
  expect(announcements()).toHaveLength(2);
});

test("the tab title shows how many alerts are open", async () => {
  const busy = FLEET.map((s) => (s.name === "db-01" ? { ...s, firing_alerts: 2 } : s));
  api([[CPU]], busy);
  renderAt("/");
  await waitFor(() => expect(document.title).toBe("(2) OpenOps"));
});

test("the tab title is plain when nothing is open", async () => {
  api([[]]);
  renderAt("/");
  await screen.findByRole("link", { name: "web-01" });
  expect(document.title).toBe("OpenOps");
});

test("a notice has no serious accessibility violations", async () => {
  api([[], [DISK_STALE]]);
  renderAt("/");
  await screen.findByRole("link", { name: "web-01" });
  await refetch();
  await screen.findByRole("region", { name: "New alerts" });
  await expectAccessible();
});

test("a notice says when its alert has since resolved", async () => {
  const replies = [
    { status: 200, body: [] },
    { status: 200, body: [DISK_STALE] },
  ];
  fakeApi({
    ...ME,
    "GET /api/v1/servers": { status: 200, body: FLEET },
    "GET /api/v1/alerts": replies,
  } as never);
  renderAt("/");
  await screen.findByRole("link", { name: "web-01" });
  await refetch();
  const region = await screen.findByRole("region", { name: "New alerts" });
  replies.push({ status: 200, body: [] }); // from now on the alert is resolved
  await refetch();
  await refetch();
  await waitFor(() => expect(region).toHaveTextContent("Resolved since"));
  expect(announcements()).toHaveLength(1);
});
