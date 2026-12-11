import axe from "axe-core";
import { expect } from "vitest";

/** Fails on serious or critical WCAG violations. Colour contrast cannot be computed in
 *  jsdom (no layout); it is checked on the token palette and in the browser instead. */
export async function expectAccessible(node: Element = document.body) {
  const result = await axe.run(node, {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
    rules: { "color-contrast": { enabled: false } },
  });
  const serious = result.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(", ")})`);
  expect(serious).toEqual([]);
}
