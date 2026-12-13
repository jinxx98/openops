import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { measure } from "./check-bundle.mjs";

function dist(files) {
  const dir = mkdtempSync(join(tmpdir(), "bundle-"));
  mkdirSync(join(dir, "assets"));
  writeFileSync(
    join(dir, "index.html"),
    '<script type="module" src="/assets/index-a.js"></script>',
  );
  for (const [name, bytes] of Object.entries(files))
    writeFileSync(join(dir, "assets", name), bytes);
  return dir;
}

test("a small build is within budget", () => {
  const { rows, ok } = measure(dist({ "index-a.js": "x", "chart-b.js": "y", "a.css": "z" }));
  assert.equal(ok, true);
  assert.deepEqual(
    rows.map((r) => [r.file, r.kind]),
    [
      ["chart-b.js", "chunk"],
      ["index-a.js", "entry"],
      ["all CSS", "css"],
    ],
  );
});

test("an oversized lazy chunk fails the budget", () => {
  // Random bytes do not compress: 200 kB stays about 200 kB gzipped.
  const { ok, rows } = measure(dist({ "index-a.js": "x", "chart-b.js": randomBytes(200_000) }));
  assert.equal(ok, false);
  assert.ok(rows.find((r) => r.file === "chart-b.js").kb > 130);
});

test("CSS files are budgeted together", () => {
  const big = randomBytes(10_000);
  const { ok } = measure(dist({ "index-a.js": "x", "a.css": big, "b.css": big }));
  assert.equal(ok, false);
});
