import { describe, expect, it } from "vitest";

import { safeNextPath } from "./navigation";

describe("safeNextPath", () => {
  it("keeps internal paths", () => {
    expect(safeNextPath("/settings/team")).toBe("/settings/team");
    expect(safeNextPath("/leads?view=mine")).toBe("/leads?view=mine");
  });

  it.each(["https://evil.example", "//evil.example", "/\\evil.example", "", null, undefined])(
    "rejects %s",
    (value) => {
      expect(safeNextPath(value)).toBe("/dashboard");
    },
  );
});
