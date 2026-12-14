/** Light/dark theme: the system preference unless the user chose one. */

export type Theme = "light" | "dark";
export const THEME_KEY = "openops-theme";

export function initialTheme(): Theme {
  const stored = localStorage.getItem(THEME_KEY);
  if (stored === "light" || stored === "dark") return stored;
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function storeTheme(theme: Theme): void {
  localStorage.setItem(THEME_KEY, theme);
}

/** The styles read these classes: Vanilla's is-light/is-dark and the OpenOps token scope. */
export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  root.classList.add("oo-root", "oo-dir-a");
  root.classList.toggle("is-dark", theme === "dark");
  root.classList.toggle("is-light", theme === "light");
  root.style.colorScheme = theme;
}
