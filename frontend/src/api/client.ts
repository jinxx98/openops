/** Typed client for the OpenOps API, generated from the backend's OpenAPI schema. */

import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./schema";

export type Problem = components["schemas"]["Problem"];

export class ApiError extends Error {
  readonly status: number;
  readonly problem: Partial<Problem>;

  constructor(status: number, problem: Partial<Problem>) {
    super(problem.detail ?? problem.title ?? `Request failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.problem = problem;
  }
}

const LOGIN_PATH = "/api/v1/auth/login";

/** State-changing requests made with a session carry a header a cross-site form cannot set.
 *  Login has no session yet and is protected by the backend's Origin check instead. */
const csrf: Middleware = {
  onRequest({ request }) {
    const mutation = !["GET", "HEAD", "OPTIONS"].includes(request.method);
    if (mutation && new URL(request.url).pathname !== LOGIN_PATH) {
      request.headers.set("X-OpenOps-CSRF", "1");
    }
    return request;
  },
};

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  credentials: "same-origin",
  // Resolve fetch at call time (tests replace it).
  fetch: (request: Request) => globalThis.fetch(request),
});
api.use(csrf);

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Await an API call and return its data, or throw an ApiError with the problem details. */
export async function call<T>(promise: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await promise;
  if (!response.ok) {
    const problem = (error && typeof error === "object" ? error : {}) as Partial<Problem>;
    throw new ApiError(response.status, problem);
  }
  return data as T;
}
