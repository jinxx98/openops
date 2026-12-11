/** Data hooks. Data refreshes every 15 s (the agents' interval) while the tab is visible. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, call } from "./client";
import type { components } from "./schema";

export type ServerSummary = components["schemas"]["ServerSummary"];
export type ServerDetail = components["schemas"]["ServerDetail"];
export type Metrics = components["schemas"]["Metrics"];
export type TimeRange = "1h" | "6h" | "24h" | "7d";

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
