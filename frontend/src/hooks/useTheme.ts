import { useSyncExternalStore } from "react";

export type Theme = "dark" | "light";
const KEY = "agentiq-theme";

let chosen: Theme = "dark"; // used when the browser blocks storage
const listeners = new Set<() => void>();

export function savedTheme(): Theme {
  try {
    return localStorage.getItem(KEY) === "light" ? "light" : "dark";
  } catch {
    return chosen;
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export function applyTheme(theme: Theme): void {
  document.documentElement.classList.toggle("dark", theme === "dark");
}

export function useTheme() {
  // Shared, so the header button and the Settings page always agree.
  const theme = useSyncExternalStore(subscribe, savedTheme);
  const toggle = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    chosen = next;
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // The choice then lasts only for this visit.
    }
    listeners.forEach((listener) => listener());
  };
  return { theme, toggle };
}
