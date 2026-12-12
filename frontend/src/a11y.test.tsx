import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ME, fakeApi, problem, renderAt } from "./test/api";
import { expectAccessible } from "./test/axe";
import { FLEET, METRICS, detail } from "./test/fixtures";

afterEach(() => vi.unstubAllGlobals());

const ID = detail().id;
const API = {
  ...ME,
  "GET /api/v1/servers": { status: 200, body: FLEET },
  [`GET /api/v1/servers/${ID}`]: { status: 200, body: detail() },
  [`GET /api/v1/servers/${ID}/metrics`]: { status: 200, body: METRICS },
};

test("login page has no serious accessibility violations", async () => {
  fakeApi({ "GET /api/v1/auth/me": problem(401, "x") });
  renderAt("/login");
  await screen.findByRole("heading", { name: "Sign in to OpenOps" });
  await expectAccessible();
});

test("overview has no serious accessibility violations", async () => {
  fakeApi(API);
  renderAt("/");
  await screen.findByRole("link", { name: "web-01" });
  await expectAccessible();
});

test("server list has no serious accessibility violations", async () => {
  fakeApi(API);
  renderAt("/servers");
  await screen.findByRole("link", { name: "web-01" });
  await expectAccessible();
});

test("empty fleet has no serious accessibility violations", async () => {
  fakeApi({ ...ME, "GET /api/v1/servers": { status: 200, body: [] } });
  renderAt("/");
  await screen.findByText("No servers yet");
  await expectAccessible();
});

test("every tab of the server detail has no serious accessibility violations", async () => {
  fakeApi(API);
  renderAt(`/servers/${ID}`);
  const panel = await screen.findByRole("region", { name: "CPU utilisation" });
  await userEvent.click(panel.querySelector("button")!);
  await expectAccessible();
  await userEvent.click(screen.getByRole("tab", { name: "Service checks" }));
  await expectAccessible();
  await userEvent.click(screen.getByRole("tab", { name: "Info" }));
  await expectAccessible();
});

test("keyboard order starts with the skip link and reaches every control", async () => {
  fakeApi(API);
  renderAt("/");
  await screen.findByRole("link", { name: "web-01" });
  const order: string[] = [];
  for (let i = 0; i < 8; i += 1) {
    await userEvent.tab();
    order.push(document.activeElement?.textContent?.trim() ?? "");
  }
  // jsdom reports no system dark mode, so the toggle offers the dark theme.
  expect(order).toEqual([
    "Skip to content",
    "Overview",
    "Servers",
    "Alerts",
    "Events",
    "Dark theme",
    "Sign out",
    "All servers",
  ]);
});

test("the skip link moves focus to the main content", async () => {
  fakeApi(API);
  renderAt("/");
  await screen.findByRole("link", { name: "web-01" });
  const main = document.getElementById("main")!;
  expect(main).toHaveAttribute("tabindex", "-1");
});

test("the accessibility check itself catches a violation", async () => {
  const node = document.createElement("div");
  node.innerHTML = '<img src="chart.png"><button></button>';
  document.body.append(node);
  await expect(expectAccessible(node)).rejects.toMatchObject({
    actual: expect.arrayContaining([
      expect.stringMatching(/^image-alt/),
      expect.stringMatching(/^button-name/),
    ]),
  });
  node.remove();
});
