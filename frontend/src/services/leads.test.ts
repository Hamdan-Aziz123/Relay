import { describe, expect, it } from "vitest";

import { exportUrl, toSearchParams } from "./leads";

describe("lead filters in the URL", () => {
  it("repeats list values and skips empty ones", () => {
    const params = toSearchParams({ view: "all", stage: ["a", "b"], q: "", owner: ["unassigned"], page: 2 });
    expect(params.toString()).toBe("view=all&stage=a&stage=b&owner=unassigned&page=2");
  });

  it("builds the CSV export link", () => {
    expect(exportUrl({ view: "archived", priority: ["high"] })).toBe(
      "/api/v1/leads/export.csv?view=archived&priority=high",
    );
  });
});
