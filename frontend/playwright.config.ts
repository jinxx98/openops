import { defineConfig, devices } from "@playwright/test";

/** End-to-end tests against the running demo (`make demo`). */
export default defineConfig({
  testDir: "e2e",
  timeout: 90_000,
  retries: 0,
  // The specs change the shared demo (a server offline, nginx down, a rule created):
  // in CI they run one at a time so one never sees another's scenario.
  workers: process.env.CI ? 1 : undefined,
  reporter: [["list"]],
  use: {
    baseURL: process.env.OPENOPS_URL ?? "http://127.0.0.1:8080",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
      testIgnore: /(perf|screenshots)\.spec\.ts/,
    },
    // Measurements only (`npm run perf`): timings on shared CI runners are not comparable.
    { name: "perf", use: { ...devices["Desktop Chrome"] }, testMatch: /perf\.spec\.ts/ },
    // README images from the live demo (`npm run screenshots`): reviewed by eye, never in CI.
    { name: "screenshots", testMatch: /screenshots\.spec\.ts/ },
  ],
});
