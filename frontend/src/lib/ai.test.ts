import { describe, expect, it } from "vitest";

import { DEFAULT_WEIGHTS, formatBudget, formatTimeline, isAnalyzing, weightsTotal } from "@/services/ai";

describe("AI helpers", () => {
  it("default weights add up to 100", () => {
    expect(weightsTotal(DEFAULT_WEIGHTS)).toBe(100);
    expect(weightsTotal({ ...DEFAULT_WEIGHTS, intent: 40 })).toBe(110);
  });

  it("formats budgets for the qualification card", () => {
    expect(formatBudget(20_000_000, "PKR")).toBe("PKR 20,000,000");
    expect(formatBudget(null, "PKR")).toBe("—");
  });

  it("shows a timeline even when the AI only gave months", () => {
    expect(formatTimeline("within 3 months", 3)).toBe("within 3 months");
    expect(formatTimeline(null, 3)).toBe("Within 3 months");
    expect(formatTimeline(null, 1)).toBe("Within 1 month");
    expect(formatTimeline(null, null)).toBe("—");
  });

  it("knows when a lead is still being analyzed", () => {
    expect(isAnalyzing("pending")).toBe(true);
    expect(isAnalyzing("processing")).toBe(true);
    expect(isAnalyzing("completed")).toBe(false);
    expect(isAnalyzing("failed")).toBe(false);
  });
});
