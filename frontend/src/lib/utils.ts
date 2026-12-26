import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/**
 * tailwind-merge removes conflicting classes (e.g. "px-2 px-4" → "px-4").
 * It must know Relay's custom design tokens (globals.css), otherwise it can't
 * tell a font size like `text-body` from a colour like `text-ink` and would
 * wrongly drop one of them.
 */
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: ["page-title", "section", "card-title", "body", "table", "label"],
      radius: ["badge", "control", "card", "modal"],
      shadow: ["raised", "overlay", "modal"],
      color: [
        "navy",
        "primary",
        "primary-hover",
        "primary-soft",
        "ai",
        "ai-hover",
        "ai-tint",
        "ai-border",
        "ai-ink",
        "teal",
        "canvas",
        "surface",
        "subtle",
        "hover",
        "border",
        "border-strong",
        "ink",
        "ink-label",
        "ink-secondary",
        "ink-muted",
        "ink-disabled",
        "success",
        "success-bg",
        "success-ink",
        "warning",
        "warning-bg",
        "warning-ink",
        "danger",
        "danger-hover",
        "danger-bg",
        "danger-border",
        "danger-ink",
        "info",
        "info-bg",
        "info-ink",
      ],
    },
  },
});

/**
 * Combine CSS class names. Later classes win over earlier ones when they
 * conflict, e.g. cn("px-2", isWide && "px-4") → "px-4".
 */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/** "Ali Raza" → "AR", "zara" → "ZA" (used by avatars). */
export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0]!.slice(0, 2).toUpperCase();
  return (parts[0]![0]! + parts[parts.length - 1]![0]!).toUpperCase();
}
