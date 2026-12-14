import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, test, type Browser, type Page } from "@playwright/test";
import { credentials, scenario, signIn } from "./helpers.ts";

/**
 * Screenshots for the README, taken from the running demo with real data
 * (`npm run screenshots`, then `npm run gif`). Not part of `npm run e2e`: it changes the demo
 * for several minutes and its output is reviewed by eye before it is committed.
 */

const IMAGES = fileURLToPath(new URL("../../docs/images/", import.meta.url));
const FRAMES = fileURLToPath(new URL("../test-results/frames/", import.meta.url));
// The demo's history starts when it is started: pick a range the data already fills.
const RANGE = process.env.OPENOPS_SHOT_RANGE ?? "1 h";
const TITLE = "Service check nginx-http failing";

/** Fail rather than publish an image that shows a password or an agent key. */
async function expectNoSecrets(page: Page) {
  const { password } = credentials();
  // innerText leaves out what is typed into fields: read their values too.
  const values = await page
    .locator("input, textarea")
    .evaluateAll((fields) => fields.map((f) => (f as HTMLInputElement).value).join("\n"));
  const text = `${page.url()}\n${await page.locator("body").innerText()}\n${values}`;
  expect(text, "visible text contains an agent key").not.toContain("oo_");
  expect(text.includes(password), "visible text contains the admin password").toBe(false);
}

async function settle(page: Page) {
  // No focus ring or hover left over from the clicks that got here; then let the colour
  // transitions that leaving them starts finish before the picture is taken.
  await page.mouse.move(0, 0);
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await page.waitForFunction(() =>
    document.getAnimations().every((a) => a.playState !== "running"),
  );
}

async function still(page: Page, name: string) {
  await settle(page);
  await expectNoSecrets(page);
  await page.screenshot({ path: `${IMAGES}${name}.png` });
}

let frameNo = 0;
async function frame(page: Page) {
  await settle(page);
  await expectNoSecrets(page);
  frameNo += 1;
  await page.screenshot({ path: `${FRAMES}${String(frameNo).padStart(2, "0")}.png` });
}

async function open(
  browser: Browser,
  options: { width: number; height: number; colorScheme: "light" | "dark" },
) {
  const context = await browser.newContext({
    viewport: { width: options.width, height: options.height },
    colorScheme: options.colorScheme,
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();
  await signIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Servers online" })).toContainText("3 / 3", {
    timeout: 60_000,
  });
  return page;
}

async function serverDetail(page: Page, server: string) {
  await page.goto("/servers");
  await page.getByRole("region", { name: "Servers" }).getByRole("link", { name: server }).click();
  await expect(page.getByRole("heading", { level: 1, name: new RegExp(server) })).toBeVisible();
}

async function charts(page: Page) {
  await page.getByRole("button", { name: RANGE, exact: true }).click();
  for (const name of ["CPU utilisation", "Memory"]) {
    await expect(
      page
        .getByRole("region", { name: new RegExp(name) })
        .locator(".recharts-line-curve")
        .first(),
    ).toBeVisible({ timeout: 30_000 });
  }
}

test("README screenshots and the demo tour", async ({ browser }) => {
  test.setTimeout(600_000);
  mkdirSync(IMAGES, { recursive: true });
  mkdirSync(FRAMES, { recursive: true });

  const light = await open(browser, { width: 1440, height: 780, colorScheme: "light" });
  const dark = await open(browser, { width: 1440, height: 780, colorScheme: "dark" });
  const mobile = await open(browser, { width: 390, height: 844, colorScheme: "light" });
  const tour = await open(browser, { width: 1280, height: 720, colorScheme: "light" });

  // A healthy fleet.
  await still(light, "overview-light");
  await still(dark, "overview-dark");
  await still(mobile, "overview-mobile");
  await frame(tour);

  await serverDetail(light, "api-01");
  await charts(light);
  await still(light, "server-detail");
  await serverDetail(tour, "api-01");
  await charts(tour);
  await frame(tour);

  await light.getByRole("link", { name: /^Alerts/ }).click();
  await light.getByRole("button", { name: "New rule" }).click();
  await expect(light.getByRole("dialog")).toBeVisible();
  await still(light, "rule-dialog");
  await light.keyboard.press("Escape");

  // A real outage: nginx stops on web-01.
  await tour.getByRole("link", { name: "Overview" }).click();
  try {
    scenario("service-down", "web-01");
    await expect(tour.getByRole("region", { name: "New alerts" })).toContainText(TITLE, {
      timeout: 120_000,
    });
    await frame(tour);

    await tour.getByRole("link", { name: /^Alerts/ }).click();
    const openAlerts = tour.getByRole("table", { name: "Open alerts" });
    await expect(openAlerts.getByRole("row", { name: new RegExp(TITLE) })).toHaveCount(1);
    await frame(tour);

    await dark.getByRole("link", { name: /^Alerts/ }).click();
    await expect(
      dark
        .getByRole("table", { name: "Open alerts" })
        .getByRole("row", { name: new RegExp(TITLE) }),
    ).toHaveCount(1, { timeout: 30_000 });
    await still(dark, "alerts-dark");

    await serverDetail(tour, "web-01");
    await tour.getByRole("tab", { name: "Service checks" }).click();
    await expect(tour.getByText("Failing").first()).toBeVisible();
    await frame(tour);
  } finally {
    scenario("service-up", "web-01");
  }

  // Recovery: the next passing checks resolve the alerts.
  await tour.getByRole("link", { name: /^Alerts/ }).click();
  await expect(
    tour.getByRole("table", { name: "Open alerts" }).getByRole("row", { name: new RegExp(TITLE) }),
  ).toHaveCount(0, { timeout: 120_000 });
  await tour.getByRole("tab", { name: "Resolved" }).click();
  await expect(
    tour
      .getByRole("table", { name: "Resolved alerts" })
      .getByRole("row", { name: new RegExp(TITLE) })
      .first(),
  ).toContainText("recovered", { timeout: 90_000 });
  await frame(tour);

  for (const page of [tour, light]) {
    await page.getByRole("link", { name: "Events" }).click();
    await expect(
      page
        .getByRole("table", { name: "Events" })
        .getByRole("row", { name: /Alert resolved.*nginx-http/ })
        .first(),
    ).toBeVisible({ timeout: 30_000 });
  }
  await frame(tour);
  // The notices about the outage are real but crowd the event log: close them first.
  const dismiss = light.getByRole("button", { name: /^Dismiss notice/ });
  while ((await dismiss.count()) > 0) await dismiss.first().click();
  await still(light, "events");

  // The tour ends by switching to the dark theme with its button, as a user would.
  await tour.getByRole("button", { name: "Dark theme" }).click();
  await expect(tour.getByRole("button", { name: "Light theme" })).toBeVisible();
  // The theme button sits at the foot of the sidebar; clicking it scrolls the page down.
  await tour.evaluate(() => window.scrollTo(0, 0));
  await frame(tour);
  await tour.getByRole("link", { name: "Overview" }).click();
  await expect(tour.getByRole("region", { name: "Servers online" })).toContainText("3 / 3");
  await frame(tour);
});
