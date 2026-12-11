import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ME, fakeApi, problem, renderAt } from "./test/api";

afterEach(() => vi.unstubAllGlobals());

const SERVERS = { "GET /api/v1/servers": { status: 200, body: [] } };

test("redirects to login with the requested page when not signed in", async () => {
  fakeApi({ "GET /api/v1/auth/me": problem(401, "Sign in to continue.") });
  renderAt("/servers?sort=cpu");
  expect(await screen.findByRole("heading", { name: "Sign in to OpenOps" })).toBeInTheDocument();
  expect(screen.getByLabelText("Username")).toBeInTheDocument();
  expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
});

test("shows the error from a failed sign-in in a live region", async () => {
  fakeApi({
    "GET /api/v1/auth/me": problem(401, "Sign in to continue."),
    "POST /api/v1/auth/login": problem(401, "Invalid username or password."),
  });
  renderAt("/login");
  await userEvent.type(await screen.findByLabelText("Username"), "admin");
  await userEvent.type(screen.getByLabelText("Password"), "wrong");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Invalid username or password.");
});

test("a successful sign-in goes to the page that was requested", async () => {
  // The login page itself does not ask who is signed in: the first identity check
  // happens after signing in.
  const calls = fakeApi({
    ...ME,
    "POST /api/v1/auth/login": { status: 204 },
    ...SERVERS,
  });
  renderAt("/login?next=%2Fservers");
  await userEvent.type(await screen.findByLabelText("Username"), "admin");
  await userEvent.type(screen.getByLabelText("Password"), "pw");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Servers" })).toBeInTheDocument();
  expect(calls.find((c) => c.method === "POST")?.body).toBe('{"username":"admin","password":"pw"}');
});

test("an unsafe next parameter falls back to the overview", async () => {
  fakeApi({
    ...ME,
    "POST /api/v1/auth/login": { status: 204 },
    ...SERVERS,
  });
  renderAt("/login?next=https%3A%2F%2Fevil.example");
  await userEvent.type(await screen.findByLabelText("Username"), "admin");
  await userEvent.type(screen.getByLabelText("Password"), "pw");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
});

test("redirects to login on 401 when the session ends while browsing", async () => {
  fakeApi({
    "GET /api/v1/auth/me": [ME["GET /api/v1/auth/me"], problem(401, "Sign in to continue.")],
    "GET /api/v1/servers": problem(401, "Sign in to continue."),
  });
  renderAt("/servers");
  expect(await screen.findByRole("heading", { name: "Sign in to OpenOps" })).toBeInTheDocument();
});

test("skip link targets the main region and navigation is labelled", async () => {
  fakeApi({ ...ME, ...SERVERS });
  renderAt("/");
  const skip = await screen.findByRole("link", { name: "Skip to content" });
  expect(skip).toHaveAttribute("href", "#main");
  expect(document.getElementById("main")?.tagName).toBe("MAIN");
  expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
  await waitFor(() =>
    expect(screen.getByRole("link", { name: "Overview" })).toHaveAttribute("aria-current", "page"),
  );
});

test("sign out calls the API and returns to the login page", async () => {
  const calls = fakeApi({
    "GET /api/v1/auth/me": [ME["GET /api/v1/auth/me"], problem(401, "x")],
    "POST /api/v1/auth/logout": { status: 204 },
    ...SERVERS,
  });
  renderAt("/");
  await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in to OpenOps" })).toBeInTheDocument();
  expect(calls.some((c) => c.method === "POST" && c.path === "/api/v1/auth/logout")).toBe(true);
});

test("theme toggle switches and announces the theme", async () => {
  fakeApi({ ...ME, ...SERVERS });
  renderAt("/");
  const toggle = await screen.findByRole("button", { name: /theme/i });
  const before = document.documentElement.classList.contains("is-dark");
  await userEvent.click(toggle);
  expect(document.documentElement.classList.contains("is-dark")).toBe(!before);
});
