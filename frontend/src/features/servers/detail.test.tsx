import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ME, fakeApi, problem, renderAt } from "../../test/api";
import { METRICS, detail } from "../../test/fixtures";

afterEach(() => vi.unstubAllGlobals());

const ID = detail().id;

function serve(server = detail()) {
  return fakeApi({
    ...ME,
    [`GET /api/v1/servers/${ID}`]: { status: 200, body: server },
    [`GET /api/v1/servers/${ID}/metrics`]: { status: 200, body: METRICS },
  });
}

test("shows the server's facts with the source of each limit", async () => {
  serve(
    detail({
      latest: { ...detail().latest!, mem_limit_source: "host", mem_limit_bytes: 8 * 2 ** 30 },
    }),
  );
  renderAt(`/servers/${ID}`);
  expect(await screen.findByRole("heading", { level: 1, name: /api-01/ })).toBeInTheDocument();
  const facts = screen.getByRole("list", { name: "Server facts" });
  expect(facts).toHaveTextContent("cgroup");
  expect(within(facts).getByText(/8 GiB/)).toHaveTextContent("host total");
});

test("tabs are keyboard operable", async () => {
  serve();
  renderAt(`/servers/${ID}`);
  const metrics = await screen.findByRole("tab", { name: "Metrics" });
  expect(metrics).toHaveAttribute("aria-selected", "true");
  metrics.focus();
  await userEvent.keyboard("{ArrowRight}");
  const checks = screen.getByRole("tab", { name: "Service checks" });
  expect(checks).toHaveAttribute("aria-selected", "true");
  expect(checks).toHaveFocus();
  expect(screen.getByRole("tabpanel", { name: "Service checks" })).toBeInTheDocument();
  await userEvent.keyboard("{End}");
  expect(screen.getByRole("tab", { name: "Info" })).toHaveAttribute("aria-selected", "true");
  await userEvent.keyboard("{Home}");
  expect(metrics).toHaveAttribute("aria-selected", "true");
});

test("failing checks show their detail", async () => {
  serve();
  renderAt(`/servers/${ID}`);
  await userEvent.click(await screen.findByRole("tab", { name: "Service checks" }));
  const row = screen.getByRole("rowheader", { name: "api-health" }).closest("tr")!;
  expect(within(row).getByText("Failing")).toBeInTheDocument();
  expect(within(row).getByText("status 503")).toBeInTheDocument();
});

test("the checks table, which may scroll on narrow screens, is reachable by keyboard", async () => {
  serve();
  renderAt(`/servers/${ID}`);
  await userEvent.click(await screen.findByRole("tab", { name: "Service checks" }));
  const scroller = screen.getByRole("region", { name: "Service checks table" });
  expect(scroller).toHaveAttribute("tabindex", "0");
  expect(within(scroller).getByRole("table", { name: "Service checks" })).toBeInTheDocument();
});

test("changing the time range requests that range", async () => {
  const calls = serve();
  renderAt(`/servers/${ID}`);
  await userEvent.click(await screen.findByRole("button", { name: "6 h" }));
  expect(screen.getByRole("button", { name: "6 h" })).toHaveAttribute("aria-pressed", "true");
  await vi.waitFor(() =>
    expect(calls.some((c) => c.path === `/api/v1/servers/${ID}/metrics?range=6h`)).toBe(true),
  );
});

test("each chart can be shown as a table with the same values", async () => {
  serve();
  renderAt(`/servers/${ID}`);
  const panel = await screen.findByRole("region", { name: "CPU utilisation" });
  const toggle = within(panel).getByRole("button", { name: "Show as table" });
  expect(toggle).toHaveAttribute("aria-pressed", "false");
  await userEvent.click(toggle);
  expect(toggle).toHaveAttribute("aria-pressed", "true");
  const table = within(panel).getByRole("table");
  expect(table).toHaveTextContent("20.4");
  expect(table).toHaveTextContent("93.6");
  // The table scrolls inside the panel: keyboard users must be able to reach and scroll it.
  const scroller = within(panel).getByRole("region", { name: "CPU utilisation data" });
  expect(scroller).toContainElement(table);
  await userEvent.tab();
  expect(scroller).toHaveFocus();
});

test("an unknown server shows a not-found message", async () => {
  fakeApi({ ...ME, [`GET /api/v1/servers/${ID}`]: problem(404, "No server with this id.") });
  renderAt(`/servers/${ID}`);
  expect(await screen.findByRole("alert")).toHaveTextContent("No server with this id.");
});
