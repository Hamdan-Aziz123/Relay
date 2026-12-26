import { describe, expect, it } from "vitest";

import { formatDuration, formatPkrFull, formatPkrShort } from "./format";
import { initials } from "./utils";

describe("formatPkrShort", () => {
  it("shows crore for 1 crore and above", () => {
    expect(formatPkrShort(20_000_000)).toBe("PKR 2 Cr");
    expect(formatPkrShort(18_000_000)).toBe("PKR 1.8 Cr");
    expect(formatPkrShort(2_849_000_000)).toBe("PKR 284.9 Cr");
  });

  it("shows lakh between 1 lakh and 1 crore", () => {
    expect(formatPkrShort(4_500_000)).toBe("PKR 45 Lakh");
    expect(formatPkrShort(8_500_000)).toBe("PKR 85 Lakh");
  });

  it("shows the plain amount below 1 lakh", () => {
    expect(formatPkrShort(85_000)).toBe("PKR 85,000");
  });

  it("handles missing values", () => {
    expect(formatPkrShort(null)).toBe("PKR —");
    expect(formatPkrShort(undefined)).toBe("PKR —");
  });
});

describe("formatPkrFull", () => {
  it("uses South Asian digit grouping", () => {
    expect(formatPkrFull(20_000_000)).toBe("PKR 2,00,00,000");
  });
});

describe("formatDuration", () => {
  it("formats milliseconds and seconds", () => {
    expect(formatDuration(12)).toBe("12 ms");
    expect(formatDuration(8400)).toBe("8.4 s");
    expect(formatDuration(null)).toBe("—");
  });
});

describe("initials", () => {
  it("takes first and last initials", () => {
    expect(initials("Ali Raza")).toBe("AR");
    expect(initials("Sarah Javed Khan")).toBe("SK");
    expect(initials("zara")).toBe("ZA");
    expect(initials("  ")).toBe("?");
  });
});

describe("cn (class merging with Relay tokens)", () => {
  it("keeps a custom font size and a text colour together", async () => {
    const { cn } = await import("./utils");
    expect(cn("text-body text-ink")).toBe("text-body text-ink");
  });

  it("lets a later colour override an earlier one", async () => {
    const { cn } = await import("./utils");
    expect(cn("bg-primary", "bg-ai")).toBe("bg-ai");
    expect(cn("text-table", "text-body")).toBe("text-body");
  });
});
