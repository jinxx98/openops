import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test, type Page } from "@playwright/test";

/** Sign-in details written by deploy/scripts/bootstrap-admin.sh. */
function credentials() {
  const text = readFileSync(
    fileURLToPath(new URL("../../deploy/.demo/admin.txt", import.meta.url)),
    "utf8",
  );
  const value = (key: string) => text.match(new RegExp(`^${key}: (.+)$`, "m"))?.[1] ?? "";
  return { username: value("username"), password: value("password") };
}

async function signIn(page: Page) {
  const { username, password } = credentials();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in to OpenOps" })).toBeVisible();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("an administrator monitors the three demo servers", async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();

  // Agents report every 15 s; allow a few rounds for all three to be online.
  const online = page.getByRole("region", { name: "Servers online" });
  await expect(online).toContainText("3 / 3", { timeout: 60_000 });
  for (const name of ["web-01", "api-01", "db-01"]) {
    await expect(page.getByRole("link", { name })).toBeVisible();
  }

  await page.getByRole("link", { name: "api-01" }).click();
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

test("a wrong password is refused", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Username").fill("admin");
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toHaveText("Invalid username or password.");
});
