import { expect, test } from "@playwright/test";
import { scenario, signIn } from "./helpers.ts";

test("an administrator monitors the three demo servers", async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();

  // Agents report every 15 s; allow a few rounds for all three to be online.
  const online = page.getByRole("region", { name: "Servers online" });
  await expect(online).toContainText("3 / 3", { timeout: 60_000 });
  // Alert panels may link to servers too: look at the server table.
  const table = page.getByRole("region", { name: "Servers" });
  for (const name of ["web-01", "api-01", "db-01"]) {
    await expect(table.getByRole("link", { name })).toBeVisible();
  }

  await table.getByRole("link", { name: "api-01" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /api-01/ })).toBeVisible();
  const cpu = page.getByRole("region", { name: "CPU utilisation" });
  await expect(cpu.locator(".recharts-line-curve").first()).toBeVisible({ timeout: 30_000 });

  await cpu.getByRole("button", { name: "Show as table" }).click();
  await expect(cpu.getByRole("table")).toBeVisible();
  // The agent's first sample has no CPU value (it needs two readings), so look at the table.
  await expect(cpu.getByRole("table")).toContainText(/\d+(\.\d)?%/);

  await page.getByRole("tab", { name: "Service checks" }).click();
  await expect(page.getByRole("rowheader", { name: "api-health" })).toBeVisible();
  await expect(page.getByText("Failing")).toHaveCount(0);

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in to OpenOps" })).toBeVisible();
  await page.goto("/servers");
  await expect(page.getByRole("heading", { name: "Sign in to OpenOps" })).toBeVisible();
});

test("the sidebar stays in view while a long page scrolls", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 640 });
  await signIn(page);
  await expect(page.getByRole("region", { name: "Servers online" })).toContainText("3 / 3", {
    timeout: 60_000,
  });
  await page.getByRole("region", { name: "Servers" }).getByRole("link", { name: "api-01" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /api-01/ })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "CPU utilisation" }).locator(".recharts-line-curve").first(),
  ).toBeVisible({ timeout: 30_000 });
  // The server detail is taller than the window: its charts run below the fold.
  expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeGreaterThan(640);

  const theme = page.getByRole("button", { name: /theme$/ });
  const signOut = page.getByRole("button", { name: "Sign out" });
  for (const scrollY of [0, 10_000]) {
    await page.evaluate((y) => window.scrollTo(0, y), scrollY);
    await expect(theme).toBeInViewport({ ratio: 1 });
    await expect(signOut).toBeInViewport({ ratio: 1 });
    await expect(page.getByRole("link", { name: "Overview" })).toBeInViewport({ ratio: 1 });
  }
});

test("a wrong password is refused", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Username").fill("admin");
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Invalid username or password.");
});

test("a real service outage opens one alert, notifies once and resolves", async ({ page }) => {
  // Two failed checks 15 s apart, then the dashboard's 15 s refresh: allow two minutes.
  test.setTimeout(240_000);
  await signIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await page.getByRole("link", { name: /^Alerts/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Alerts" })).toBeVisible();
  const title = "Service check nginx-http failing";
  // Start from a healthy web-01: an earlier outage may still be open until its first passing
  // check (one sample later); a new outage would then continue it instead of opening a new
  // alert, and rightly notify nothing.
  await expect
    .poll(
      async () => {
        const open = await page.request.get("/api/v1/alerts?status=firing");
        const alerts = (await open.json()) as { subject: string | null }[];
        return alerts.filter((a) => a.subject?.startsWith("nginx")).length;
      },
      { timeout: 60_000, intervals: [2_000] },
    )
    .toBe(0);
  try {
    scenario("service-down", "web-01");
    const notices = page.getByRole("region", { name: "New alerts" });
    await expect(notices).toContainText(title, { timeout: 120_000 });
    // web-01 has two nginx checks (process and HTTP): two alerts, one notice each.
    await expect(notices.getByRole("article").filter({ hasText: title })).toHaveCount(1);
    const open = page.getByRole("table", { name: "Open alerts" });
    await expect(open.getByRole("row", { name: new RegExp(title) })).toHaveCount(1);
    await expect(page).toHaveTitle(/^\(\d+\) OpenOps$/);
  } finally {
    scenario("service-up", "web-01");
  }
  // Wait for this outage's alert to close: the Resolved tab may also list earlier ones.
  await expect(
    page.getByRole("table", { name: "Open alerts" }).getByRole("row", { name: new RegExp(title) }),
  ).toHaveCount(0, { timeout: 90_000 });
  await page.getByRole("tab", { name: "Resolved" }).click();
  const resolved = page.getByRole("table", { name: "Resolved alerts" });
  await expect(resolved.getByRole("row", { name: new RegExp(title) }).first()).toContainText(
    "recovered",
    {
      timeout: 90_000,
    },
  );
  await page.getByRole("link", { name: "Events" }).click();
  const log = page.getByRole("table", { name: "Events" });
  await expect(log.getByRole("row", { name: /Alert fired.*nginx-http/ }).first()).toBeVisible();
  await expect(log.getByRole("row", { name: /Alert resolved.*nginx-http/ }).first()).toBeVisible();
  // Announced to screen readers exactly once, despite the refreshes since.
  await expect(
    page.getByTestId("alert-announcements").locator("p", { hasText: title }),
  ).toHaveCount(1);
  // Each notice is shown once: still a single one for this alert after several refreshes.
  await expect(
    page
      .getByRole("region", { name: "New alerts" })
      .getByRole("article")
      .filter({ hasText: title }),
  ).toHaveCount(1);
});
