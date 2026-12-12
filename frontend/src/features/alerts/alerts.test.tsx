import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ME, fakeApi, problem, renderAt } from "../../test/api";
import { expectAccessible } from "../../test/axe";
import { FLEET } from "../../test/fixtures";
import { CPU, DISK_STALE, OFFLINE, RULES, SERVICE_RESOLVED } from "../../test/alerting";

afterEach(() => vi.unstubAllGlobals());

function api(extra: Record<string, unknown> = {}) {
  return fakeApi({
    ...ME,
    "GET /api/v1/servers": { status: 200, body: FLEET },
    "GET /api/v1/alerts": { status: 200, body: [CPU, DISK_STALE, OFFLINE, SERVICE_RESOLVED] },
    "GET /api/v1/alert-rules": { status: 200, body: RULES },
    ...extra,
  } as never);
}

async function openTable() {
  renderAt("/alerts");
  return screen.findByRole("table", { name: "Open alerts" });
}

test("open alerts: critical first, verified before unverified, values with units", async () => {
  api();
  const table = await openTable();
  const rows = within(table).getAllByRole("row").slice(1);
  expect(rows.map((r) => within(r).getAllByRole("cell")[0].textContent)).toEqual([
    "Critical",
    "Critical",
    "Warning",
  ]);
  expect(rows[0]).toHaveTextContent("No data received");
  expect(rows[1]).toHaveTextContent("Disk on /data above 90%");
  expect(rows[2]).toHaveTextContent("94.2 % at 14:40");
  expect(within(table).queryByText(/Service check nginx/)).toBeNull(); // resolved
});

test("an unverified alert says so in words, with when its server went offline", async () => {
  api();
  const table = await openTable();
  const row = within(table)
    .getByText(/Disk on \/data/)
    .closest("tr")!;
  expect(row).toHaveClass("is-stale");
  expect(row).toHaveTextContent("Unverified — server offline since 14:36");
  expect(row).toHaveTextContent("last value 95 % at 14:35");
  expect(row).not.toHaveTextContent("Resolved");
});

test("unverified alerts can be hidden", async () => {
  api();
  const table = await openTable();
  await userEvent.click(screen.getByRole("checkbox", { name: "Hide unverified alerts" }));
  expect(within(table).queryByText(/Disk on \/data/)).toBeNull();
  expect(within(table).getByText(/CPU above 90%/)).toBeInTheDocument();
});

test("resolved alerts show when and why they closed", async () => {
  api();
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("tab", { name: "Resolved" }));
  const table = screen.getByRole("table", { name: "Resolved alerts" });
  const row = within(table).getByText(/nginx/).closest("tr")!;
  expect(row).toHaveTextContent("13:58");
  expect(row).toHaveTextContent("recovered");
});

test("no open alerts is stated plainly", async () => {
  api({ "GET /api/v1/alerts": { status: 200, body: [] } });
  renderAt("/alerts");
  expect(await screen.findByText("No open alerts")).toBeInTheDocument();
});

test("rules are listed with their condition and scope", async () => {
  api();
  renderAt("/alerts");
  const table = await screen.findByRole("table", { name: "Alert rules" });
  const cpu = within(table).getByText("High CPU").closest("tr")!;
  expect(cpu).toHaveTextContent("CPU > 90 % for 3 samples, clears at 80 %");
  expect(cpu).toHaveTextContent("All servers");
  const quiet = within(table).getByText("Quiet db memory").closest("tr")!;
  expect(quiet).toHaveTextContent("db-01");
  expect(
    within(quiet).getByRole("checkbox", { name: "Quiet db memory enabled" }),
  ).not.toBeChecked();
});

test("a new rule is created from the dialog", async () => {
  const calls = api({ "POST /api/v1/alert-rules": { status: 201, body: RULES[0] } });
  renderAt("/alerts");
  const opener = await screen.findByRole("button", { name: "New rule" });
  await userEvent.click(opener);
  const dialog = screen.getByRole("dialog", { name: "New alert rule" });
  await userEvent.type(within(dialog).getByLabelText("Name"), "Busy memory");
  await userEvent.selectOptions(within(dialog).getByLabelText("Metric"), "mem_pct");
  await userEvent.clear(within(dialog).getByLabelText(/^Threshold/));
  await userEvent.type(within(dialog).getByLabelText(/^Threshold/), "80");
  await userEvent.clear(within(dialog).getByLabelText(/^Clears at/));
  await userEvent.type(within(dialog).getByLabelText(/^Clears at/), "70");
  await userEvent.selectOptions(within(dialog).getByLabelText("Servers"), "id-web-01");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create rule" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  const post = calls.find((c) => c.method === "POST")!;
  expect(post.headers.get("X-OpenOps-CSRF")).toBe("1");
  expect(JSON.parse(post.body)).toEqual({
    name: "Busy memory",
    metric: "mem_pct",
    operator: ">",
    threshold: 80,
    clear_threshold: 70,
    for_samples: 3,
    severity: "warning",
    server_id: "id-web-01",
    mount: null,
    enabled: true,
  });
  expect(opener).toHaveFocus();
});

test("the mount field appears only for disk rules", async () => {
  api();
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: "New rule" }));
  const dialog = screen.getByRole("dialog");
  expect(within(dialog).queryByLabelText(/Mount/)).toBeNull();
  await userEvent.selectOptions(within(dialog).getByLabelText("Metric"), "disk_pct");
  expect(within(dialog).getByLabelText(/Mount/)).toBeInTheDocument();
});

test("validation errors from the API appear next to their field", async () => {
  api({
    "POST /api/v1/alert-rules": {
      status: 422,
      body: {
        type: "about:blank",
        title: "Unprocessable Content",
        status: 422,
        detail: "The request is not valid.",
        errors: [
          {
            loc: ["body"],
            msg: "Value error, clear_threshold must be on the healthy side of threshold",
            type: "value_error",
          },
        ],
      },
    },
  });
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: "New rule" }));
  const dialog = screen.getByRole("dialog");
  await userEvent.type(within(dialog).getByLabelText("Name"), "x");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create rule" }));
  const field = await within(dialog).findByLabelText(/^Clears at/);
  expect(field).toHaveAttribute("aria-invalid", "true");
  expect(field).toHaveAccessibleDescription(/healthy side of threshold/);
  expect(screen.getByRole("dialog")).toBeInTheDocument(); // stays open
});

test("a duplicate name is reported on the name field", async () => {
  api({ "POST /api/v1/alert-rules": problem(409, "An alert rule with this name already exists.") });
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: "New rule" }));
  const dialog = screen.getByRole("dialog");
  await userEvent.type(within(dialog).getByLabelText("Name"), "High CPU");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create rule" }));
  expect(await within(dialog).findByLabelText("Name")).toHaveAccessibleDescription(
    /already exists/,
  );
});

test("editing sends the changed rule and warns that open alerts will close", async () => {
  const calls = api({ "PATCH /api/v1/alert-rules/rule-cpu": { status: 200, body: RULES[0] } });
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: "Edit High CPU" }));
  const dialog = screen.getByRole("dialog", { name: "Edit High CPU" });
  expect(dialog).toHaveTextContent(/open alerts of this rule will be resolved/i);
  await userEvent.clear(within(dialog).getByLabelText(/^Threshold/));
  await userEvent.type(within(dialog).getByLabelText(/^Threshold/), "95");
  await userEvent.click(within(dialog).getByRole("button", { name: "Save changes" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  const patch = calls.find((c) => c.method === "PATCH")!;
  expect(JSON.parse(patch.body)).toMatchObject({ threshold: 95, clear_threshold: 80 });
});

test("the enabled switch updates the rule", async () => {
  const calls = api({ "PATCH /api/v1/alert-rules/rule-quiet": { status: 200, body: RULES[2] } });
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("checkbox", { name: "Quiet db memory enabled" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  expect(JSON.parse(calls.find((c) => c.method === "PATCH")!.body)).toEqual({ enabled: true });
});

test("deleting asks for confirmation first", async () => {
  const calls = api({ "DELETE /api/v1/alert-rules/rule-cpu": { status: 204 } });
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: "Delete High CPU" }));
  const confirm = screen.getByRole("dialog", { name: "Delete High CPU?" });
  await userEvent.click(within(confirm).getByRole("button", { name: "Cancel" }));
  expect(calls.some((c) => c.method === "DELETE")).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Delete High CPU" }));
  await userEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", { name: "Delete rule" }),
  );
  await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
});

test("Escape closes the rule dialog and returns focus", async () => {
  api();
  renderAt("/alerts");
  const opener = await screen.findByRole("button", { name: "New rule" });
  await userEvent.click(opener);
  expect(within(screen.getByRole("dialog")).getByLabelText("Name")).toHaveFocus();
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(opener).toHaveFocus();
});

test("alerts page has no serious accessibility violations", async () => {
  api();
  await openTable();
  await screen.findByRole("table", { name: "Alert rules" });
  await expectAccessible();
  await userEvent.click(screen.getByRole("button", { name: "New rule" }));
  await expectAccessible();
});

test("the navigation counts open alerts and says how many are unverified", async () => {
  const fleet = FLEET.map((s) =>
    s.name === "db-01"
      ? { ...s, firing_alerts: 2, stale_alerts: 1 }
      : s.name === "api-01"
        ? { ...s, firing_alerts: 1 }
        : s,
  );
  api({ "GET /api/v1/servers": { status: 200, body: fleet } });
  renderAt("/alerts");
  const link = await screen.findByRole("link", { name: /^Alerts/ });
  await waitFor(() => expect(link).toHaveAccessibleName("Alerts, 3 open, 1 unverified"));
  expect(within(link).getByText("3")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Events" })).toHaveAttribute("href", "/events");
});

test("an empty number is a field error and nothing is sent", async () => {
  const calls = api({ "POST /api/v1/alert-rules": { status: 201, body: RULES[0] } });
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: "New rule" }));
  const dialog = screen.getByRole("dialog");
  await userEvent.type(within(dialog).getByLabelText("Name"), "x");
  await userEvent.clear(within(dialog).getByLabelText(/^Clears at/));
  await userEvent.click(within(dialog).getByRole("button", { name: "Create rule" }));
  const field = within(dialog).getByLabelText(/^Clears at/);
  expect(field).toHaveAttribute("aria-invalid", "true");
  expect(field).toHaveAccessibleDescription("Enter a number.");
  expect(field).toHaveFocus();
  expect(calls.some((c) => c.method === "POST")).toBe(false);
});

test("after an API error the first invalid field gets focus and a summary is announced", async () => {
  api({ "POST /api/v1/alert-rules": problem(409, "An alert rule with this name already exists.") });
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: "New rule" }));
  const dialog = screen.getByRole("dialog");
  await userEvent.type(within(dialog).getByLabelText("Name"), "High CPU");
  await userEvent.click(within(dialog).getByRole("button", { name: "Create rule" }));
  await waitFor(() => expect(within(dialog).getByLabelText("Name")).toHaveFocus());
  expect(within(dialog).getByRole("alert")).toHaveTextContent("Check the highlighted field: Name.");
});

test("after deleting a rule, focus goes to the New rule button", async () => {
  const remaining = RULES.slice(1);
  api({
    "DELETE /api/v1/alert-rules/rule-cpu": { status: 204 },
    "GET /api/v1/alert-rules": [
      { status: 200, body: RULES },
      { status: 200, body: remaining },
    ],
  });
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("button", { name: "Delete High CPU" }));
  await userEvent.click(
    within(screen.getByRole("dialog")).getByRole("button", { name: "Delete rule" }),
  );
  await waitFor(() => expect(screen.queryByText("High CPU")).toBeNull());
  expect(screen.getByRole("button", { name: "New rule" })).toHaveFocus();
});

test("hiding unverified alerts when all are unverified says so", async () => {
  api({ "GET /api/v1/alerts": { status: 200, body: [DISK_STALE] } });
  renderAt("/alerts");
  await userEvent.click(await screen.findByRole("checkbox", { name: "Hide unverified alerts" }));
  expect(screen.getByText("All open alerts are unverified and hidden.")).toBeInTheDocument();
  expect(screen.queryByRole("table", { name: "Open alerts" })).toBeNull();
});
