import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ME, fakeApi, renderAt } from "../../test/api";
import { expectAccessible } from "../../test/axe";
import { FLEET } from "../../test/fixtures";
import { EVENTS, T, event } from "../../test/alerting";

afterEach(() => vi.unstubAllGlobals());

function api(pages: unknown = { status: 200, body: { items: EVENTS, next: null } }) {
  return fakeApi({
    ...ME,
    "GET /api/v1/servers": { status: 200, body: FLEET },
    "GET /api/v1/events": pages,
  } as never);
}

async function table() {
  renderAt("/events");
  return screen.findByRole("table", { name: "Events" });
}

test("events are listed newest first with time, server, kind and message", async () => {
  api();
  const rows = within(await table())
    .getAllByRole("row")
    .slice(1);
  expect(rows).toHaveLength(3);
  expect(rows[0]).toHaveTextContent("14:36");
  expect(rows[0]).toHaveTextContent("db-01");
  expect(rows[0]).toHaveTextContent("Server offline");
  expect(rows[0]).toHaveTextContent("db-01 stopped reporting");
  expect(rows[1]).toHaveTextContent("Alert fired");
});

test("an event from late data is labelled with when it was received", async () => {
  api();
  const row = within(await table())
    .getByText(/nginx failing/)
    .closest("tr")!;
  expect(row).toHaveTextContent("13:58");
  expect(within(row).getByText(/Reported late/)).toHaveTextContent("Reported late, received 14:10");
  const onTime = within(await table())
    .getByText(/stopped reporting/)
    .closest("tr")!;
  expect(onTime).not.toHaveTextContent("Reported late");
});

test("filters by server and type reach the API", async () => {
  const calls = api();
  await table();
  await userEvent.selectOptions(screen.getByLabelText("Server"), "id-db-01");
  await userEvent.selectOptions(screen.getByLabelText("Type"), "server_offline");
  await waitFor(() =>
    expect(calls.at(-1)!.path).toBe(
      "/api/v1/events?server_id=id-db-01&type=server_offline&order=occurred",
    ),
  );
});

test("older events load below the current ones", async () => {
  const calls = api([
    { status: 200, body: { items: EVENTS, next: "100_2" } },
    { status: 200, body: { items: [event({ id: 1, ts: T("12:05") })], next: null } },
  ]);
  const list = await table();
  await userEvent.click(screen.getByRole("button", { name: "Load older events" }));
  await waitFor(() => expect(within(list).getAllByRole("row")).toHaveLength(5));
  expect(within(list).getAllByRole("row").at(-1)).toHaveTextContent("12:05");
  expect(calls.at(-1)!.path).toContain("before=100_2");
  expect(screen.queryByRole("button", { name: "Load older events" })).toBeNull();
});

test("no events is stated plainly", async () => {
  api({ status: 200, body: { items: [], next: null } });
  renderAt("/events");
  expect(await screen.findByText("No events yet")).toBeInTheDocument();
});

test("event log has no serious accessibility violations", async () => {
  api();
  await table();
  await expectAccessible();
});
