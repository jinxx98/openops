// Bundle budget (spec §8, M6): gzip sizes of the built dashboard, checked after `vite build`.
// Fonts are excluded: they are cached and loaded with font-display: swap.
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync } from "node:zlib";

export const BUDGET_KB = { entry: 125, chunk: 130, css: 15 };

const gzipKb = (file) => gzipSync(readFileSync(file), { level: 9 }).length / 1024;

/** Measure `dist`: the entry script named by index.html, every other script, all CSS. */
export function measure(dist, budget = BUDGET_KB) {
  const html = readFileSync(join(dist, "index.html"), "utf8");
  const entry = html.match(/<script[^>]+src="\/?assets\/([^"]+\.js)"/)?.[1];
  if (!entry) throw new Error("no entry script in index.html");
  // Chunks the entry imports statically are preloaded and loaded on every page: they count
  // towards the entry budget, not as lazy chunks.
  const preloaded = [
    ...html.matchAll(/rel="modulepreload"[^>]+href="\/?assets\/([^"]+\.js)"/g),
  ].map((m) => m[1]);
  const initial = [entry, ...preloaded];
  const assets = readdirSync(join(dist, "assets"));
  const scripts = assets.filter((f) => f.endsWith(".js"));
  const rows = [
    {
      file: initial.join(" + "),
      kind: "entry",
      kb: initial.reduce((sum, f) => sum + gzipKb(join(dist, "assets", f)), 0),
      limit: budget.entry,
    },
  ];
  for (const name of scripts.filter((f) => !initial.includes(f))) {
    rows.push({
      file: name,
      kind: "chunk",
      kb: gzipKb(join(dist, "assets", name)),
      limit: budget.chunk,
    });
  }
  const cssKb = assets
    .filter((f) => f.endsWith(".css"))
    .reduce((sum, f) => sum + gzipKb(join(dist, "assets", f)), 0);
  rows.push({ file: "all CSS", kind: "css", kb: cssKb, limit: budget.css });
  return { rows, ok: rows.every((r) => r.kb <= r.limit) };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { rows, ok } = measure(process.argv[2] ?? "dist");
  for (const r of rows) {
    const mark = r.kb <= r.limit ? "ok  " : "OVER";
    console.log(
      `${mark} ${r.kind.padEnd(5)} ${r.kb.toFixed(1).padStart(6)} / ${r.limit} kB gzip  ${r.file}`,
    );
  }
  if (!ok) {
    console.error("Bundle budget exceeded.");
    process.exit(1);
  }
}
