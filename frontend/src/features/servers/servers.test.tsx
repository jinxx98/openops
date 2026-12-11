import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ME, fakeApi, problem, renderAt } from "../../test/api";
import { FLEET } from "../../test/fixtures";

afterEach(() => vi.unstubAllGlobals());

function fleet(body: unknown = FLEET) {
  return fakeApi({ ...ME, "GET /api/v1/servers": { status: 200, body } });
}

test("overview tiles summarise the fleet", async () => {
  fleet();
  renderAt("/");
  const online = await screen.findByRole("region", { name: "Servers online" });
  expect(online).toHaveTextContent("2 / 3");
  expect(online).toHaveTextContent("db-01 offline");
  expect(screen.getByRole("region", { name: "Highest CPU" })).toHaveTextContent("94%");
  expect(screen.getByRole("region", { name: "Highest CPU" })).toHaveTextContent("api-01");
  expect(screen.getByRole("region", { name: "Failing checks" })).toHaveTextContent("2");
});

test("an offline server shows no current values", async () => {
  fleet();
  renderAt("/");
  const row = (await screen.findByRole("link", { name: "db-01" })).closest("tr")!;
  expect(within(row).getByText("Offline")).toBeInTheDocument();
  expect(within(row).getAllByText("No data").length).toBeGreaterThanOrEqual(3);
  expect(within(row).queryByRole("meter")).toBeNull();
});

test("meters expose their value to assistive technology", async () => {
  fleet();
  renderAt("/");
  const meter = await screen.findByRole("meter", { name: "api-01 CPU" });
  expect(meter).toHaveAttribute("value", "94");
});

test("an empty fleet explains how to register a server", async () => {
  fleet([]);
  renderAt("/");
  expect(await screen.findByText("No servers yet")).toBeInTheDocument();
  expect(screen.getByText(/openops-admin create-server/)).toBeInTheDocument();
});

test("an error offers a retry that refetches", { timeout: 15_000 }, async () => {
  const failure = problem(500, "The database is not reachable.");
  const calls = fakeApi({
    ...ME,
    // Server errors are retried twice automatically before the error is shown.
    "GET /api/v1/servers": [failure, failure, failure, { status: 200, body: FLEET }],
  });
  renderAt("/");
  const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 8_000 });
  expect(screen.getByRole("alert")).toHaveTextContent("The database is not reachable.");
  await userEvent.click(retry);
  expect(await screen.findByRole("link", { name: "web-01" })).toBeInTheDocument();
  expect(calls.filter((c) => c.path === "/api/v1/servers")).toHaveLength(4);
});

test("the server list sorts by column and reports it with aria-sort", async () => {
  fleet();
  renderAt("/servers");
  const cpu = await screen.findByRole("button", { name: /CPU/ });
  await userEvent.click(cpu);
  const header = cpu.closest("th")!;
  expect(header).toHaveAttribute("aria-sort", "descending");
  const names = screen
    .getAllByRole("link")
    .map((a) => a.textContent)
    .filter((t) => /-01$/.test(t ?? ""));
  expect(names[0]).toBe("api-01");
});

test("the server list can be filtered by name", async () => {
  fleet();
  renderAt("/servers");
  await userEvent.type(await screen.findByRole("searchbox", { name: "Filter servers" }), "web");
  expect(screen.getByRole("link", { name: "web-01" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "api-01" })).toBeNull();
});

test("failing checks and network directions are announced in words with icons", async () => {
  fleet();
  renderAt("/");
  const row = (await screen.findByRole("link", { name: "db-01" })).closest("tr")!;
  const failing = within(row).getByText(/2 failing/);
  expect(failing.querySelector("svg")).not.toBeNull();
  const apiRow = screen.getByRole("link", { name: "api-01" }).closest("tr")!;
  expect(within(apiRow).getByText("Sent", { exact: false })).toHaveClass("oo-visually-hidden");
  expect(within(apiRow).getByText("Received", { exact: false })).toHaveClass("oo-visually-hidden");
});
