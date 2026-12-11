/** Test helpers: a scripted fake API at the fetch boundary, and the app rendered at a path. */

import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { AppRoutes } from "../App";
import { createQueryClient } from "../queryClient";
import { ThemeProvider } from "../ThemeProvider";

export type Reply = { status: number; body?: unknown };
export type Routes = Record<string, Reply | Reply[]>;

export function problem(status: number, detail: string): Reply {
  return { status, body: { type: "about:blank", title: "Error", status, detail } };
}

/** Each key is "METHOD /path"; an array replies in order and repeats its last element. */
export function fakeApi(routes: Routes) {
  const calls: { method: string; path: string; headers: Headers; body: string }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const key = `${request.method} ${url.pathname}`;
      calls.push({
        method: request.method,
        path: url.pathname + url.search,
        headers: request.headers,
        body: await request.clone().text(),
      });
      const entry = routes[key];
      if (entry === undefined) return new Response(null, { status: 404 });
      const reply = Array.isArray(entry) ? (entry.length > 1 ? entry.shift()! : entry[0]) : entry;
      const isProblem = reply.status >= 400;
      return new Response(reply.body === undefined ? null : JSON.stringify(reply.body), {
        status: reply.status,
        headers: { "Content-Type": isProblem ? "application/problem+json" : "application/json" },
      });
    }),
  );
  return calls;
}

export function renderAt(path: string) {
  const client = createQueryClient();
  return render(
    <ThemeProvider>
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

export const ME = { "GET /api/v1/auth/me": { status: 200, body: { username: "admin" } } };
