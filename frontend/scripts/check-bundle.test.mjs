import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { measure } from "./check-bundle.mjs";

function dist(files, html = '<script type="module" src="/assets/index-a.js"></script>') {
  const dir = mkdtempSync(join(tmpdir(), "bundle-"));
  mkdirSync(join(dir, "assets"));
  writeFileSync(join(dir, "index.html"), html);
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
      ["index-a.js", "entry"],
      ["chart-b.js", "chunk"],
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

test("a chunk the entry preloads counts towards the entry budget", () => {
  const html =
    '<script type="module" src="/assets/index-a.js"></script>' +
    '<link rel="modulepreload" crossorigin href="/assets/vendor-c.js">';
  // Two files of 70 kB each: both within the lazy-chunk budget, together over the entry one.
  const { ok, rows } = measure(
    dist({ "index-a.js": randomBytes(70_000), "vendor-c.js": randomBytes(70_000) }, html),
  );
  assert.equal(ok, false);
  assert.equal(rows[0].file, "index-a.js + vendor-c.js");
});

test("a build without an entry script is an error", () => {
  assert.throws(() => measure(dist({ "a.js": "x" }, "<html></html>")), /no entry script/);
});
