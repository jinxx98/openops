import { afterEach, expect, test, vi } from "vitest";
import { ApiError, api, call } from "./client";

type Seen = { url: string; method: string; headers: Headers };

function stubFetch(status: number, body: unknown, contentType = "application/json") {
  const seen: Seen[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: Request) => {
      seen.push({ url: input.url, method: input.method, headers: input.headers });
      const text = body === undefined ? null : JSON.stringify(body);
      return new Response(text, { status, headers: { "Content-Type": contentType } });
    }),
  );
  return seen;
}

afterEach(() => vi.unstubAllGlobals());

test("problem details become a typed ApiError", async () => {
  stubFetch(
    422,
    {
      type: "about:blank",
      title: "Unprocessable Content",
      status: 422,
      detail: "The request is not valid.",
    },
    "application/problem+json",
  );
  const error = await call(api.GET("/api/v1/servers")).catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect((error as ApiError).status).toBe(422);
  expect((error as ApiError).message).toBe("The request is not valid.");
});

test("401 surfaces as ApiError(401)", async () => {
  stubFetch(
    401,
    { title: "Unauthorized", status: 401, detail: "Sign in to continue." },
    "application/problem+json",
  );
  const error = (await call(api.GET("/api/v1/auth/me")).catch((e: unknown) => e)) as ApiError;
  expect(error.status).toBe(401);
});

test("logout sends the CSRF header, login and reads do not", async () => {
  const seen = stubFetch(204, undefined);
  await call(api.POST("/api/v1/auth/logout"));
  await call(api.POST("/api/v1/auth/login", { body: { username: "admin", password: "x" } }));
  stubFetch(200, []);
  const reads = stubFetch(200, []);
  await call(api.GET("/api/v1/servers"));
  expect(seen[0].headers.get("X-OpenOps-CSRF")).toBe("1");
  expect(seen[1].headers.get("X-OpenOps-CSRF")).toBeNull();
  expect(reads[0].headers.get("X-OpenOps-CSRF")).toBeNull();
});

test("all requests stay under /api/v1 on the same origin", async () => {
  const seen = stubFetch(200, []);
  await call(api.GET("/api/v1/servers"));
  const url = new URL(seen[0].url);
  expect(url.origin).toBe(window.location.origin);
  expect(url.pathname).toBe("/api/v1/servers");
});
