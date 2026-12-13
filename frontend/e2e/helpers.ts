import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { expect, type Page } from "@playwright/test";

/** Sign-in details written by deploy/scripts/bootstrap-admin.sh. */
export function credentials() {
  const text = readFileSync(
    fileURLToPath(new URL("../../deploy/.demo/admin.txt", import.meta.url)),
    "utf8",
  );
  const value = (key: string) => text.match(new RegExp(`^${key}: (.+)$`, "m"))?.[1] ?? "";
  return { username: value("username"), password: value("password") };
}

export async function signIn(page: Page) {
  const { username, password } = credentials();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in to OpenOps" })).toBeVisible();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Run a demo scenario (real conditions on a demo server) from the repository root. */
export function scenario(name: string, server: string) {
  execFileSync("make", [`scenario-${name}`, `SERVER=${server}`], {
    cwd: fileURLToPath(new URL("../..", import.meta.url)),
    stdio: "inherit",
  });
}

const AXE = createRequire(import.meta.url).resolve("axe-core/axe.min.js");

type Violation = {
  id: string;
  impact: string | null;
  help: string;
  nodes: { target: string[]; failureSummary?: string }[];
};

/**
 * Run axe in the real browser and fail on serious or critical violations, naming the rule,
 * the elements and the screen. Unlike jsdom, Chromium computes colour contrast. The spec
 * must set `bypassCSP: true`: the dashboard's Content-Security-Policy rightly blocks the
 * injected script.
 */
export async function expectNoSeriousViolations(page: Page, screen: string) {
  // Let CSS transitions finish: a colour caught half-way is not what anyone reads.
  await page.waitForFunction(() =>
    document.getAnimations().every((a) => a.playState !== "running"),
  );
  await page.addScriptTag({ path: AXE });
  const violations = await page.evaluate(async () => {
    const browser = globalThis as unknown as {
      document: unknown;
      axe: { run: (context: unknown, options: unknown) => Promise<{ violations: Violation[] }> };
    };
    const result = await browser.axe.run(browser.document, {
      runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"],
    });
    return result.violations;
  });
  const serious = violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map(
      (v) =>
        `${v.id} (${v.impact}): ${v.help} — ${v.nodes.map((n) => `${n.target.join(" ")} [${n.failureSummary ?? ""}]`).join(", ")}`,
    );
  expect(serious, `axe on ${screen}`).toEqual([]);
}
