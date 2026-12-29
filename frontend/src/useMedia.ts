import { useCallback, useSyncExternalStore } from "react";

/** Tells a component if a CSS media query matches, and when that changes. */
export function useMedia(query: string) {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const list = window.matchMedia(query);
      list.addEventListener("change", onChange);
      return () => list.removeEventListener("change", onChange);
    },
    [query],
  );
  return useSyncExternalStore(subscribe, () => window.matchMedia(query).matches);
}

export const useReducedMotion = () => useMedia("(prefers-reduced-motion: reduce)");
