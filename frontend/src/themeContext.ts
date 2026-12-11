import { createContext, useContext } from "react";
import type { Theme } from "./theme";

export interface ThemeValue {
  theme: Theme;
  toggle: () => void;
}

export const ThemeContext = createContext<ThemeValue>({ theme: "light", toggle: () => undefined });

export function useTheme(): ThemeValue {
  return useContext(ThemeContext);
}
