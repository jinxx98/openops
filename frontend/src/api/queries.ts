/** Data hooks. Data refreshes every 15 s (the agents' interval) while the tab is visible. */

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, call } from "./client";
import type { components } from "./schema";

export type ServerSummary = components["schemas"]["ServerSummary"];
export type ServerDetail = components["schemas"]["ServerDetail"];
export type Metrics = components["schemas"]["Metrics"];
export type TimeRange = "1h" | "6h" | "24h" | "7d";
export type Alert = components["schemas"]["AlertOut"];
export type AlertEvent = components["schemas"]["EventOut"];
export type Rule = components["schemas"]["RuleOut"];
export type RuleInput = components["schemas"]["RuleIn"];
export type RulePatch = components["schemas"]["RulePatch"];
export type EventType = AlertEvent["type"];

export const REFRESH_MS = 15_000;
const live = { refetchInterval: REFRESH_MS, refetchIntervalInBackground: false } as const;

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: () => call(api.GET("/api/v1/auth/me")),
    retry: false,
    staleTime: 60_000,
  });
}

export function useServers() {
  return useQuery({
    queryKey: ["servers"],
    queryFn: () => call(api.GET("/api/v1/servers")),
    ...live,
  });
}

export function useServer(id: string) {
  return useQuery({
    queryKey: ["server", id],
    queryFn: () =>
      call(api.GET("/api/v1/servers/{server_id}", { params: { path: { server_id: id } } })),
    ...live,
  });
}

export function useMetrics(id: string, range: TimeRange) {
  return useQuery({
    queryKey: ["metrics", id, range],
    queryFn: () =>
      call(
        api.GET("/api/v1/servers/{server_id}/metrics", {
          params: { path: { server_id: id }, query: { range } },
        }),
      ),
    ...live,
    placeholderData: (previous) => previous,
  });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { username: string; password: string }) =>
      call(api.POST("/api/v1/auth/login", { body })),
    // Drop every cached result from the previous session (including its 401 errors), so
    // the pages load fresh instead of bouncing back to sign-in.
    onSuccess: () => client.resetQueries(),
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => call(api.POST("/api/v1/auth/logout")),
    // Only a confirmed sign-out clears the data; on failure the session is still valid.
    onSuccess: () => client.clear(),
  });
}

export interface AlertFilters {
  status?: "firing" | "resolved";
  serverId?: string;
  stale?: boolean;
}

export function useAlerts({ status, serverId, stale }: AlertFilters = {}) {
  return useQuery({
    queryKey: ["alerts", status ?? "all", serverId ?? "all", stale ?? "all"],
    queryFn: () =>
      call(
        api.GET("/api/v1/alerts", {
          params: { query: { status, server_id: serverId, stale } },
        }),
      ),
    ...live,
  });
}

export interface EventFilters {
  serverId?: string;
  type?: EventType;
  /** "occurred": history by when things happened; "recorded": what is new, late events too. */
  order?: "occurred" | "recorded";
}

export function useEvents({ serverId, type, order = "occurred" }: EventFilters = {}) {
  return useInfiniteQuery({
    queryKey: ["events", serverId ?? "all", type ?? "all", order],
    queryFn: ({ pageParam }) =>
      call(
        api.GET("/api/v1/events", {
          params: {
            query: { server_id: serverId, type, order, before: pageParam ?? undefined },
          },
        }),
      ),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next,
    ...live,
  });
}

export function useRules() {
  return useQuery({
    queryKey: ["rules"],
    queryFn: () => call(api.GET("/api/v1/alert-rules")),
  });
}

/** A rule change can open or close alerts, which also changes the server counts. */
function useInvalidateAlerting() {
  const client = useQueryClient();
  return () =>
    Promise.all(
      ["rules", "alerts", "events", "servers", "server"].map((key) =>
        client.invalidateQueries({ queryKey: [key] }),
      ),
    );
}

export function useCreateRule() {
  const invalidate = useInvalidateAlerting();
  return useMutation({
    mutationFn: (body: RuleInput) => call(api.POST("/api/v1/alert-rules", { body })),
    onSuccess: invalidate,
  });
}

export function useUpdateRule() {
  const invalidate = useInvalidateAlerting();
  return useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: RulePatch }) =>
      call(
        api.PATCH("/api/v1/alert-rules/{rule_id}", {
          params: { path: { rule_id: id } },
          body: patch,
        }),
      ),
    onSuccess: invalidate,
  });
}

export function useDeleteRule() {
  const invalidate = useInvalidateAlerting();
  return useMutation({
    mutationFn: (id: string) =>
      call(api.DELETE("/api/v1/alert-rules/{rule_id}", { params: { path: { rule_id: id } } })),
    onSuccess: invalidate,
  });
}
