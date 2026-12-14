import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { applyTheme, initialTheme, storeTheme, THEME_KEY } from "./theme";

function prefersDark(dark: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({ matches: dark && query.includes("dark"), media: query })),
  );
}

beforeEach(() => localStorage.clear());
afterEach(() => vi.unstubAllGlobals());

test("follows the system preference when the user has not chosen", () => {
  prefersDark(true);
  expect(initialTheme()).toBe("dark");
  prefersDark(false);
  expect(initialTheme()).toBe("light");
});

test("a stored choice wins over the system preference", () => {
  prefersDark(true);
  storeTheme("light");
  expect(localStorage.getItem(THEME_KEY)).toBe("light");
  expect(initialTheme()).toBe("light");
});

test("an invalid stored value is ignored", () => {
  prefersDark(false);
  localStorage.setItem(THEME_KEY, "purple");
  expect(initialTheme()).toBe("light");
});

test("applying a theme sets the root classes used by the styles", () => {
  applyTheme("dark");
  const root = document.documentElement;
  expect(root.classList.contains("is-dark")).toBe(true);
  expect(root.classList.contains("oo-root")).toBe(true);
  applyTheme("light");
  expect(root.classList.contains("is-dark")).toBe(false);
  expect(root.classList.contains("is-light")).toBe(true);
  expect(root.style.colorScheme).toBe("light");
});
