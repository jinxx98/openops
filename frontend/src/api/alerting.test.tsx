import { QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";
import { createQueryClient } from "../queryClient";
import { fakeApi } from "../test/api";
import { useAlerts, useCreateRule, useDeleteRule, useEvents, useUpdateRule } from "./queries";

afterEach(() => vi.unstubAllGlobals());

function wrapper() {
  const client = createQueryClient();
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
}

const PAGE = (next: string | null, id: number) => ({
  status: 200,
  body: { items: [{ id }], next },
});

test("alerts are filtered by status, server and staleness", async () => {
  const calls = fakeApi({ "GET /api/v1/alerts": { status: 200, body: [] } });
  const { result } = renderHook(
    () => useAlerts({ status: "firing", serverId: "s1", stale: false }),
    { wrapper: wrapper() },
  );
  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(calls[0].path).toBe("/api/v1/alerts?status=firing&server_id=s1&stale=false");
});

test("events load older pages with the cursor and the same order", async () => {
  const calls = fakeApi({ "GET /api/v1/events": [PAGE("123_9", 10), PAGE(null, 9)] });
  const { result } = renderHook(() => useEvents({ order: "recorded" }), { wrapper: wrapper() });
  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(result.current.hasNextPage).toBe(true);
  await act(() => result.current.fetchNextPage());
  await waitFor(() => expect(result.current.data?.pages).toHaveLength(2));
  expect(calls.map((c) => c.path)).toEqual([
    "/api/v1/events?order=recorded",
    "/api/v1/events?order=recorded&before=123_9",
  ]);
  expect(result.current.hasNextPage).toBe(false);
});

test("rule changes send the CSRF header and the right method", async () => {
  const rule = { id: "r1" };
  const calls = fakeApi({
    "POST /api/v1/alert-rules": { status: 201, body: rule },
    "PATCH /api/v1/alert-rules/r1": { status: 200, body: rule },
    "DELETE /api/v1/alert-rules/r1": { status: 204 },
  });
  const create = renderHook(() => useCreateRule(), { wrapper: wrapper() });
  const update = renderHook(() => useUpdateRule(), { wrapper: wrapper() });
  const remove = renderHook(() => useDeleteRule(), { wrapper: wrapper() });
  const body = {
    name: "Busy CPU",
    metric: "cpu_pct",
    operator: ">",
    threshold: 70,
    clear_threshold: 60,
    for_samples: 2,
    severity: "warning",
    enabled: true,
  } as const;
  await act(() => create.result.current.mutateAsync(body));
  await act(() => update.result.current.mutateAsync({ id: "r1", patch: { enabled: false } }));
  await act(() => remove.result.current.mutateAsync("r1"));
  expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual([
    "POST /api/v1/alert-rules",
    "PATCH /api/v1/alert-rules/r1",
    "DELETE /api/v1/alert-rules/r1",
  ]);
  expect(calls.every((c) => c.headers.get("X-OpenOps-CSRF") === "1")).toBe(true);
  expect(JSON.parse(calls[0].body)).toEqual(body);
  expect(JSON.parse(calls[1].body)).toEqual({ enabled: false });
});
