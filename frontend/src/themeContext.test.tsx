import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { useTheme } from "./themeContext";
import { ThemeProvider } from "./ThemeProvider";

afterEach(() => localStorage.clear());

function Probe() {
  const { theme, toggle } = useTheme();
  return (
    <button type="button" onClick={toggle}>
      theme is {theme}
    </button>
  );
}

test("components using the theme re-render when it changes", async () => {
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "theme is light" }));
  expect(screen.getByRole("button", { name: "theme is dark" })).toBeInTheDocument();
  expect(document.documentElement.classList.contains("is-dark")).toBe(true);
  vi.unstubAllGlobals();
});
