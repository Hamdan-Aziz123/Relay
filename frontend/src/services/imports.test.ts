import { describe, expect, it } from "vitest";

import { csvProblem, MAX_CSV_BYTES, TEMPLATE_CSV } from "./imports";

function file(name: string, size: number): File {
  return { name, size, type: "text/csv" } as File;
}

describe("csvProblem", () => {
  it("accepts a small .csv file", () => {
    expect(csvProblem(file("expo.csv", 1200))).toBeNull();
    expect(csvProblem(file("EXPO.CSV", 1200))).toBeNull();
  });

  it("explains what is wrong", () => {
    expect(csvProblem(file("leads.xlsx", 1200))).toMatch(/Save As → CSV/);
    expect(csvProblem(file("leads.csv", 0))).toBe("The file is empty.");
    expect(csvProblem(file("leads.csv", MAX_CSV_BYTES + 1))).toMatch(/2 MB/);
  });

  it("ships a template whose header the importer recognises", () => {
    expect(TEMPLATE_CSV.split("\n")[0]).toBe("Name,Email,Phone,City,Interest,Budget,Notes");
  });
});
