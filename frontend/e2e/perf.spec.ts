import { expect, test } from "@playwright/test";
import { signIn } from "./helpers.ts";

/**
 * Measurements against the running demo (`npm run perf`), not a CI gate: runner speed varies.
 * Targets (docs/reference/quality.md): LCP < 2.5 s, CLS < 0.1, 7-day chart redraw < 500 ms,
 * no long task over 200 ms during a refresh.
 */

test("overview: largest contentful paint and layout shift", async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("region", { name: "Servers online" })).toContainText("/ 3");
  await page.waitForLoadState("networkidle");
  const vitals = await page.evaluate(
    () =>
      new Promise<{ lcp: number; cls: number }>((resolve) => {
        let lcp = 0;
        let cls = 0;
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) lcp = e.startTime;
        }).observe({ type: "largest-contentful-paint", buffered: true });
        new PerformanceObserver((list) => {
          for (const e of list.getEntries() as (PerformanceEntry & {
            value: number;
            hadRecentInput: boolean;
          })[])
            if (!e.hadRecentInput) cls += e.value;
        }).observe({ type: "layout-shift", buffered: true });
        setTimeout(() => resolve({ lcp, cls }), 1000);
      }),
  );
  console.log(`overview LCP ${vitals.lcp.toFixed(0)} ms, CLS ${vitals.cls.toFixed(3)}`);
  expect(vitals.lcp).toBeLessThan(2500);
  expect(vitals.cls).toBeLessThan(0.1);
});

test("server detail: time to redraw the 7-day charts", async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await page.goto("/servers");
  await page.getByRole("table").first().getByRole("link", { name: "api-01" }).click();
  const cpu = page.getByRole("region", { name: "CPU utilisation" });
  await expect(cpu.locator(".recharts-line-curve").first()).toBeVisible({ timeout: 30_000 });
  const timings: number[] = [];
  for (const range of ["7 d", "1 h", "7 d", "1 h", "7 d"]) {
    const line = cpu.locator(".recharts-line-curve").first();
    const before = await line.getAttribute("d");
    const started = Date.now();
    const response = page.waitForResponse((r) => r.url().includes("/metrics?range="));
    await page.getByRole("button", { name: range }).click();
    const served = (await response).request().timing().responseEnd;
    await expect(line).not.toHaveAttribute("d", before ?? "");
    if (range === "7 d") timings.push(Date.now() - started);
    console.log(`${range}: response ${served.toFixed(0)} ms after request start`);
  }
  timings.sort((a, b) => a - b);
  const median = timings[Math.floor(timings.length / 2)];
  console.log(`7-day redraw (click to new line): median ${median} ms of ${timings.join(", ")}`);
  expect(median).toBeLessThan(500);
});

test("overview: long tasks during a 15 s refresh", async ({ page }) => {
  test.setTimeout(60_000);
  await signIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  const longest = await page.evaluate(
    () =>
      new Promise<{ count: number; max: number }>((resolve) => {
        const tasks: number[] = [];
        new PerformanceObserver((list) => {
          for (const e of list.getEntries()) tasks.push(e.duration);
        }).observe({ type: "longtask" });
        setTimeout(() => resolve({ count: tasks.length, max: Math.max(0, ...tasks) }), 20_000);
      }),
  );
  console.log(`refresh: ${longest.count} long tasks, longest ${longest.max.toFixed(0)} ms`);
  expect(longest.max).toBeLessThan(200);
});
