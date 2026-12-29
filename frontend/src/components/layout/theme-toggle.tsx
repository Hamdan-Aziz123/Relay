"use client";

import { Moon, Sun } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useTheme } from "@/lib/theme";

/**
 * One click switches light ↔ dark (top bar and sign-in pages).
 *
 * The icon shows where a click takes you: in dark mode a sun ("switch to
 * light"), in light mode a moon ("switch to dark"). Until the person clicks,
 * the theme follows the computer's setting ("system").
 */
export function ThemeToggle({ className }: { className?: string }) {
  const { resolved, setChoice } = useTheme();
  const next = resolved === "dark" ? "light" : "dark";
  const label = next === "light" ? "Switch to light mode" : "Switch to dark mode";
  const Icon = next === "light" ? Sun : Moon;

  return (
    <Button
      variant="ghost"
      size="icon"
      className={className}
      aria-label={label}
      title={label}
      onClick={() => setChoice(next)}
    >
      <Icon aria-hidden="true" />
    </Button>
  );
}
