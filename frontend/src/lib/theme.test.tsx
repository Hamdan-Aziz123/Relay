import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ThemeToggle } from "@/components/layout/theme-toggle";

import { ThemeProvider, applyTheme, readStoredChoice, resolveTheme } from "./theme";
import { THEME_SCRIPT, THEME_STORAGE_KEY } from "./theme-script";

afterEach(() => {
  window.localStorage.clear();
  document.documentElement.classList.remove("dark");
  document.documentElement.style.colorScheme = "";
});

describe("theme", () => {
  it("resolves the choice, following the system only for 'system'", () => {
    expect(resolveTheme("light", true)).toBe("light");
    expect(resolveTheme("dark", false)).toBe("dark");
    expect(resolveTheme("system", true)).toBe("dark");
    expect(resolveTheme("system", false)).toBe("light");
  });

  it("reads only valid stored values", () => {
    expect(readStoredChoice()).toBe("system");
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    expect(readStoredChoice()).toBe("dark");
    window.localStorage.setItem(THEME_STORAGE_KEY, "purple");
    expect(readStoredChoice()).toBe("system");
  });

  it("switches the dark class on <html>", () => {
    applyTheme("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    applyTheme("light");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });

  it("the head script applies a saved choice and never throws", () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, "dark");
    // eslint-disable-next-line no-new-func -- runs the exact string the layout puts in <head>
    new Function(THEME_SCRIPT)();
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    window.localStorage.setItem(THEME_STORAGE_KEY, "light");
    new Function(THEME_SCRIPT)();
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });

  it("the toggle switches light ↔ dark and remembers it", async () => {
    const user = userEvent.setup();
    render(
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>,
    );
    await act(async () => {});
    // Light (no system preference in tests): the moon offers dark mode.
    await user.click(screen.getByRole("button", { name: "Switch to dark mode" }));
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    // Dark: now the sun offers light mode.
    await user.click(screen.getByRole("button", { name: "Switch to light mode" }));
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });
});
