import { expect, test, type Page } from "@playwright/test";
import { expectNoSeriousViolations, scenario, signIn } from "./helpers.ts";

// axe is injected into the page; the dashboard's CSP would (rightly) block it.
test.use({ bypassCSP: true });

/** Every screen of the dashboard, checked by axe in a real browser. */
async function everyScreen(page: Page, label: string) {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in to OpenOps" })).toBeVisible();
  await expectNoSeriousViolations(page, `login ${label}`);
  await page.getByLabel("Username").fill("admin");
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expectNoSeriousViolations(page, `login error ${label}`);

  await signIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Servers online" })).toContainText("/ 3");
  await expect(page.getByRole("region", { name: "Recent activity" })).toBeVisible();
  await expectNoSeriousViolations(page, `overview ${label}`);

  await page.goto("/servers");
  const table = page.getByRole("table").first();
  await expect(table.getByRole("link", { name: "api-01" })).toBeVisible();
  await expectNoSeriousViolations(page, `server list ${label}`);

  await table.getByRole("link", { name: "api-01" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /api-01/ })).toBeVisible();
  const cpu = page.getByRole("region", { name: "CPU utilisation" });
  await expect(cpu.locator(".recharts-line-curve").first()).toBeVisible({ timeout: 30_000 });
  await expectNoSeriousViolations(page, `detail metrics ${label}`);
  await cpu.getByRole("button", { name: "Show as table" }).click();
  await expect(cpu.getByRole("table")).toBeVisible();
  await expectNoSeriousViolations(page, `detail metrics table ${label}`);
  for (const tab of ["Service checks", "Alerts", "Info"]) {
    await page.getByRole("tab", { name: tab }).click();
    await expect(page.getByRole("tabpanel", { name: tab })).toBeVisible();
    await page.waitForLoadState("networkidle");
    await expectNoSeriousViolations(page, `detail ${tab} ${label}`);
  }

  await page.goto("/alerts");
  await expect(page.getByRole("heading", { level: 1, name: "Alerts" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  await expectNoSeriousViolations(page, `alerts open ${label}`);
  await page.getByRole("tab", { name: "Resolved" }).click();
  await page.waitForLoadState("networkidle");
  await expectNoSeriousViolations(page, `alerts resolved ${label}`);
  await page.getByRole("button", { name: "New rule" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expectNoSeriousViolations(page, `rule dialog ${label}`);
  await dialog.getByLabel("Name").fill("");
  await dialog.getByRole("button", { name: /Create|Save/ }).click();
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expectNoSeriousViolations(page, `rule dialog with errors ${label}`);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();

  await page.goto("/events");
  await expect(page.getByRole("table", { name: "Events" })).toBeVisible();
  await page.getByLabel("Type").selectOption({ index: 1 });
  await page.waitForLoadState("networkidle");
  await expectNoSeriousViolations(page, `events filtered ${label}`);
}

for (const colorScheme of ["light", "dark"] as const) {
  for (const [device, viewport] of [
    ["desktop", { width: 1440, height: 900 }],
    ["360 px", { width: 360, height: 740 }],
  ] as const) {
    test.describe(`${colorScheme}, ${device}`, () => {
      test.use({ colorScheme, viewport });
      test(`every screen has no serious accessibility violations`, async ({ page }) => {
        test.setTimeout(180_000);
        await everyScreen(page, `(${colorScheme}, ${device})`);
      });
    });
  }
}

test("an offline server and its unverified alerts have no serious violations", async ({ page }) => {
  // Three missed 15 s intervals, then the dashboard's refresh.
  test.setTimeout(240_000);
  scenario("offline", "db-01");
  try {
    await signIn(page);
    await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
    await page.goto("/servers");
    const row = page.getByRole("row", { name: /db-01/ });
    await expect(row).toContainText(/Offline/i, { timeout: 120_000 });
    await expectNoSeriousViolations(page, "server list with an offline server");
    await row.getByRole("link", { name: "db-01" }).click();
    await expect(page.getByRole("region", { name: "Server offline" })).toBeVisible();
    await expectNoSeriousViolations(page, "offline server detail");
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    await expectNoSeriousViolations(page, "overview with an offline server");
  } finally {
    scenario("online", "db-01");
  }
});

test("reduced motion turns transitions off (beyond AA: WCAG 2.3.3 is AAA)", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/login");
  const button = page.getByRole("button", { name: "Sign in" });
  await expect(button).toBeVisible();
  const duration = await button.evaluate((el) => getComputedStyle(el).transitionDuration);
  expect(parseFloat(duration)).toBeLessThan(0.01);
});

test.describe("320 px wide (WCAG 1.4.10 reflow, also 400 % zoom)", () => {
  test.use({ viewport: { width: 320, height: 640 } });
  test("no page scrolls sideways", async ({ page }) => {
    test.setTimeout(120_000);
    await signIn(page);
    await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
    const sideways = () =>
      page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
    for (const path of ["/", "/servers", "/alerts", "/events"]) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      expect(await sideways(), `horizontal scroll on ${path}`).toBeLessThanOrEqual(0);
    }
    await page.goto("/servers");
    await page.getByRole("table").first().getByRole("link", { name: "api-01" }).click();
    await expect(page.locator(".recharts-line-curve").first()).toBeVisible({ timeout: 30_000 });
    expect(await sideways(), "horizontal scroll on the server detail").toBeLessThanOrEqual(0);
  });
});

/** WCAG relative-luminance contrast of two computed `rgb(...)` colours. */
function contrast(a: string, b: string) {
  const lum = (c: string) => {
    const [r, g, bl] = c
      .match(/[\d.]+/g)!
      .slice(0, 3)
      .map((v) => {
        const s = Number(v) / 255;
        return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
      });
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

for (const colorScheme of ["light", "dark"] as const) {
  test.describe(`form fields, ${colorScheme}`, () => {
    test.use({ colorScheme });
    // axe has no rule for non-text contrast (WCAG 1.4.11): measure field borders directly.
    test("input and select borders reach 3:1 against their surface", async ({ page }) => {
      await page.goto("/login");
      const login = page.getByLabel("Username");
      const card = await login.evaluate(
        (el) => getComputedStyle(el.closest("form")!.parentElement!).backgroundColor,
      );
      const border = await login.evaluate((el) => getComputedStyle(el).borderBottomColor);
      expect(contrast(border, card), "sign-in field").toBeGreaterThanOrEqual(3);

      await signIn(page);
      await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
      await page.goto("/alerts");
      await page.getByRole("button", { name: "New rule" }).click();
      const dialog = page.getByRole("dialog");
      const surface = await dialog.evaluate((el) => getComputedStyle(el).backgroundColor);
      for (const label of ["Name", "Metric"]) {
        const field = dialog.getByLabel(label);
        const color = await field.evaluate((el) => getComputedStyle(el).borderBottomColor);
        expect(contrast(color, surface), `rule dialog ${label}`).toBeGreaterThanOrEqual(3);
      }
    });
  });
}
