import { expect, test, type Locator, type Page } from "@playwright/test";
import { credentials } from "./helpers.ts";

/**
 * Keyboard only: after the page loads, every step uses the keyboard, and every control
 * reached shows a visible focus indicator.
 */

async function expectFocusVisible(target: Locator) {
  await expect(target).toBeFocused();
  const indicator = await target.evaluate((el) => {
    const style = getComputedStyle(el);
    return {
      outline: style.outlineStyle !== "none" && parseFloat(style.outlineWidth) > 0,
      shadow: style.boxShadow !== "none",
    };
  });
  expect(indicator.outline || indicator.shadow, "focus indicator").toBe(true);
}

/** Press Tab until `target` has focus (at most `max` presses), then check its indicator. */
async function tabTo(page: Page, target: Locator, max = 40) {
  for (let i = 0; i < max; i++) {
    const focused = await target
      .evaluate((el) => el === document.activeElement, undefined, { timeout: 1000 })
      .catch(() => false);
    if (focused) break;
    await page.keyboard.press("Tab");
  }
  await expectFocusVisible(target);
}

async function type(page: Page, text: string) {
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type(text);
}

async function signInByKeyboard(page: Page) {
  const { username, password } = credentials();
  await page.goto("/login");
  await tabTo(page, page.getByLabel("Username"));
  await page.keyboard.type(username);
  await page.keyboard.press("Tab");
  await expectFocusVisible(page.getByLabel("Password"));
  await page.keyboard.type(password);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
}

test("sign in, skip to content, open a server and use its tabs and charts", async ({ page }) => {
  await signInByKeyboard(page);

  // A fresh page load: the skip link is the first stop and moves focus to the content.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Overview" })).toBeVisible();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to content" });
  await expectFocusVisible(skip);
  await page.keyboard.press("Enter");
  await expect(page.locator("#main")).toBeFocused();

  await tabTo(page, page.getByRole("link", { name: "Servers", exact: true }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Servers" })).toBeVisible();
  await tabTo(page, page.getByRole("link", { name: "api-01" }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: /api-01/ })).toBeVisible();

  // 6 h, not 7 d: a demo started minutes ago (as in CI) has one 35-minute 7-day step,
  // a single point and so no line to draw.
  const range = page.getByRole("button", { name: "6 h" });
  await tabTo(page, range);
  await page.keyboard.press("Enter");
  await expect(range).toHaveAttribute("aria-pressed", "true");

  const metrics = page.getByRole("tab", { name: "Metrics" });
  await tabTo(page, metrics);
  await page.keyboard.press("ArrowRight");
  await expectFocusVisible(page.getByRole("tab", { name: "Service checks" }));
  await expect(page.getByRole("tab", { name: "Service checks" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.keyboard.press("End");
  await expect(page.getByRole("tab", { name: "Info" })).toBeFocused();
  await page.keyboard.press("Home");
  await expect(metrics).toBeFocused();
  await expect(metrics).toHaveAttribute("aria-selected", "true");

  const cpu = page.getByRole("region", { name: "CPU utilisation" });
  await expect(cpu.locator(".recharts-line-curve").first()).toBeVisible({ timeout: 30_000 });
  const asTable = cpu.getByRole("button", { name: "Show as table" });
  await tabTo(page, asTable);
  await page.keyboard.press("Space");
  await expect(asTable).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Tab");
  await expectFocusVisible(cpu.getByRole("region", { name: "CPU utilisation data" }));
});

test("rule dialog by keyboard only: create, edit and delete a rule", async ({ page }) => {
  const name = `Keyboard rule ${Date.now()}`;
  await signInByKeyboard(page);
  await tabTo(page, page.getByRole("link", { name: /^Alerts/ }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Alerts" })).toBeVisible();

  const open = page.getByRole("tab", { name: "Open" });
  await tabTo(page, open);
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Resolved" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.keyboard.press("ArrowLeft");
  // The filter exists only while alerts are open.
  const hide = page.getByLabel("Hide unverified alerts");
  if (await hide.isVisible()) {
    await tabTo(page, hide);
    await page.keyboard.press("Space");
    await expect(hide).toBeChecked();
    await page.keyboard.press("Space");
  }

  // Open, check that Tab stays inside, close with Escape: focus returns to the opener.
  const newRule = page.getByRole("button", { name: "New rule" });
  await tabTo(page, newRule);
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "New alert rule" });
  await expect(dialog).toBeVisible();
  let outside = 0;
  for (let i = 0; i < 25; i++) {
    await page.keyboard.press("Tab");
    const inDialog = await dialog.evaluate((d) => d.contains(document.activeElement));
    outside = inDialog ? 0 : outside + 1;
    expect(outside, "focus comes straight back into the dialog").toBeLessThanOrEqual(1);
    // A native modal dialog makes the page behind it inert: after the last control focus
    // goes to the browser's own interface (the document body here), then back inside.
    const inside = await dialog.evaluate(
      (d) => d.contains(document.activeElement) || document.activeElement === document.body,
    );
    expect(inside, `focus never behind the dialog after ${i + 1} Tab presses`).toBe(true);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expectFocusVisible(newRule);

  try {
    // Create.
    await page.keyboard.press("Enter");
    await expect(dialog).toBeVisible();
    await tabTo(page, dialog.getByLabel("Name"));
    await type(page, name);
    await tabTo(page, dialog.getByLabel(/^Threshold/));
    await type(page, "99");
    await tabTo(page, dialog.getByLabel(/^Clears at/));
    await type(page, "95");
    await tabTo(page, dialog.getByLabel("Consecutive samples"));
    await type(page, "3");
    await tabTo(page, dialog.getByRole("button", { name: "Create rule" }));
    await page.keyboard.press("Enter");
    await expect(dialog).toBeHidden();
    const rules = page.getByRole("table", { name: /rules/i });
    await expect(rules.getByRole("row", { name: new RegExp(name) })).toBeVisible();

    // Edit.
    await tabTo(page, page.getByRole("button", { name: `Edit ${name}` }));
    await page.keyboard.press("Enter");
    const edit = page.getByRole("dialog", { name: `Edit ${name}` });
    await tabTo(page, edit.getByLabel(/^Threshold/));
    await type(page, "98");
    await tabTo(page, edit.getByRole("button", { name: "Save changes" }));
    await page.keyboard.press("Enter");
    await expect(edit).toBeHidden();
    await expect(rules.getByRole("row", { name: new RegExp(name) })).toContainText("98");

    // Delete (this also removes what the test created).
    await tabTo(page, page.getByRole("button", { name: `Delete ${name}` }));
    await page.keyboard.press("Enter");
    const confirm = page.getByRole("dialog", { name: `Delete ${name}?` });
    await tabTo(page, confirm.getByRole("button", { name: "Delete rule" }));
    await page.keyboard.press("Enter");
    await expect(rules.getByRole("row", { name: new RegExp(name) })).toHaveCount(0);
  } finally {
    // Remove the rule even if a step failed, so a local demo is left as it was.
    const left = await page.request.get("/api/v1/alert-rules");
    for (const rule of (await left.json()) as { id: string; name: string }[]) {
      if (rule.name === name) {
        await page.request.delete(`/api/v1/alert-rules/${rule.id}`, {
          headers: { "X-OpenOps-CSRF": "1", Origin: new URL(page.url()).origin },
        });
      }
    }
  }
  // Focus is not lost: it lands on a control of the page.
  await expect(page.locator(":focus")).toHaveCount(1);
});

test("filter the event log, switch theme and sign out", async ({ page }) => {
  await signInByKeyboard(page);
  await tabTo(page, page.getByRole("link", { name: "Events", exact: true }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("table", { name: "Events" })).toBeVisible();

  const typeFilter = page.getByLabel("Type");
  await tabTo(page, typeFilter);
  // Typing selects the matching option of a focused select on every platform.
  await page.keyboard.type("Server off");
  await expect(typeFilter).toHaveValue("server_offline");

  const older = page.getByRole("button", { name: "Load older events" });
  if (await older.isVisible()) {
    await tabTo(page, older);
    await page.keyboard.press("Enter");
  }

  const dark = await page.evaluate(() => document.documentElement.classList.contains("is-dark"));
  // Every event row links to its server: many stops before the sidebar controls.
  await tabTo(page, page.getByRole("button", { name: /theme$/ }), 200);
  await page.keyboard.press("Enter");
  await expect
    .poll(() => page.evaluate(() => document.documentElement.classList.contains("is-dark")))
    .toBe(!dark);

  await tabTo(page, page.getByRole("button", { name: "Sign out" }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Sign in to OpenOps" })).toBeVisible();
});
