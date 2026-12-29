import { useSyncExternalStore } from "react";

export const THEMES = ["light", "lunar", "dark"] as const;
export type Theme = (typeof THEMES)[number];

const STORED_AS = "paperlens-theme"; // public/theme.js uses the same name
const listeners = new Set<() => void>();

/** <html data-theme> is the only place that holds the theme while the page is open. The styles read it there too. */
export function currentTheme(): Theme {
  return THEMES.find((theme) => theme === document.documentElement.dataset.theme) ?? "lunar";
}

function change(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  listeners.forEach((listener) => listener());
}

export function chooseTheme(theme: Theme) {
  try {
    localStorage.setItem(STORED_AS, theme);
  } catch {
    // The browser doesn't allow storage, so the theme lasts until the page is closed.
  }
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!document.startViewTransition || still) return change(theme); // older browsers change at once
  // A second click during the fade skips the rest of it, which isn't an error.
  document.startViewTransition(() => change(theme)).ready.catch(() => {});
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export const useTheme = () => useSyncExternalStore(subscribe, currentTheme);
