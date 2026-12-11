import { type ReactNode, useCallback, useState } from "react";
import { applyTheme, initialTheme, storeTheme, type Theme } from "./theme";
import { ThemeContext } from "./themeContext";

/** Shares the theme so components that read colour tokens in JavaScript (charts)
 *  re-render when it changes. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    const value = initialTheme();
    applyTheme(value);
    return value;
  });
  const toggle = useCallback(() => {
    setTheme((current) => {
      const next: Theme = current === "dark" ? "light" : "dark";
      applyTheme(next);
      storeTheme(next);
      return next;
    });
  }, []);
  return <ThemeContext.Provider value={{ theme, toggle }}>{children}</ThemeContext.Provider>;
}
