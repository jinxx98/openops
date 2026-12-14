/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  css: {
    preprocessorOptions: {
      scss: {
        loadPaths: [resolve(import.meta.dirname, "node_modules/vanilla-framework/scss")],
        quietDeps: true,
        silenceDeprecations: ["import", "global-builtin", "color-functions", "if-function"],
      },
    },
  },
  server: {
    // Same origin for the session cookie: the browser talks only to Vite, Vite to the API.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    // Clock times in assertions are written in UTC.
    env: { TZ: "UTC" },
    // UI tests with dialogs and typing take a few seconds on a busy or slow machine (CI).
    testTimeout: 15_000,
    css: false,
    // scripts/ are Node tools tested with node --test (npm run test:scripts).
    exclude: ["e2e/**", "node_modules/**", "tools/**", "scripts/**"],
  },
});
