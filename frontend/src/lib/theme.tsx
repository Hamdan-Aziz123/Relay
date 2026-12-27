"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { THEME_STORAGE_KEY } from "./theme-script";

/**
 * Light / dark mode.
 *
 * - The choice ("light", "dark" or "system") is kept in this browser
 *   (localStorage), so it works on every page, including sign-in, before the
 *   person is signed in.
 * - THEME_SCRIPT runs in <head> before the page is painted, so a dark page
 *   never flashes white on load.
 * - "system" follows the computer's setting and changes when it changes.
 * - Every colour comes from CSS variables in globals.css; the `dark` class on
 *   <html> switches them all at once.
 */
export type ThemeChoice = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

function isChoice(value: unknown): value is ThemeChoice {
  return value === "light" || value === "dark" || value === "system";
}

export function readStoredChoice(): ThemeChoice {
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return isChoice(stored) ? stored : "system";
  } catch {
    return "system"; // storage blocked (private mode, embedded form): just follow the system
  }
}

function systemPrefersDark(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-color-scheme: dark)").matches
    : false;
}

export function resolveTheme(choice: ThemeChoice, prefersDark: boolean): ResolvedTheme {
  if (choice === "system") return prefersDark ? "dark" : "light";
  return choice;
}

export function applyTheme(resolved: ResolvedTheme): void {
  const root = document.documentElement;
  root.classList.toggle("dark", resolved === "dark");
  root.style.colorScheme = resolved;
}

interface ThemeState {
  choice: ThemeChoice;
  resolved: ResolvedTheme;
  setChoice: (choice: ThemeChoice) => void;
}

const ThemeContext = createContext<ThemeState>({
  choice: "system",
  resolved: "light",
  setChoice: () => {},
});

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  // Start with what the head script already applied (no change on first render).
  const [choice, setChoiceState] = useState<ThemeChoice>("system");
  const [prefersDark, setPrefersDark] = useState(false);
  // False until the stored choice is read: before that, the head script's work stays as it is.
  const [ready, setReady] = useState(false);

  useEffect(() => {
    setChoiceState(readStoredChoice());
    setPrefersDark(systemPrefersDark());
    setReady(true);
    if (typeof window.matchMedia !== "function") return;
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onSystemChange = (event: MediaQueryListEvent) => setPrefersDark(event.matches);
    media.addEventListener?.("change", onSystemChange);
    // Another tab changed the theme: follow it.
    const onStorage = (event: StorageEvent) => {
      if (event.key === THEME_STORAGE_KEY) setChoiceState(isChoice(event.newValue) ? event.newValue : "system");
    };
    window.addEventListener("storage", onStorage);
    return () => {
      media.removeEventListener?.("change", onSystemChange);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const resolved = resolveTheme(choice, prefersDark);

  useEffect(() => {
    if (ready) applyTheme(resolved);
  }, [ready, resolved]);

  const setChoice = useCallback((next: ThemeChoice) => {
    setChoiceState(next);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Not saved (storage blocked) — it still applies until the page is reloaded.
    }
  }, []);

  const value = useMemo(() => ({ choice, resolved, setChoice }), [choice, resolved, setChoice]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeState {
  return useContext(ThemeContext);
}
