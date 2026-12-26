import path from "node:path";

import { expect, test } from "@playwright/test";

import { newLead, newOrganization } from "./helpers";

test("⌘K finds a lead and opens it", async ({ page }) => {
  await newOrganization(page);
  const lead = await newLead(page, "Zainab");
  await page.goto("/dashboard");
  await page.keyboard.press("ControlOrMeta+K");
  await page.getByRole("combobox", { name: "Search" }).fill("zainab");
  await expect(page.getByRole("option", { name: /Zainab/ })).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(new RegExp(`/leads/${lead.id}`));
});

test("import the sample CSV: preview numbers, then the report", async ({ page }) => {
  await newOrganization(page);
  await page.goto("/leads/import");
  const file = path.resolve(__dirname, "../../docs/samples/sample_leads_50.csv");
  await page.locator('input[type="file"]').setInputFiles(file);
  await expect(page.getByText(/Match the columns of sample_leads_50\.csv/)).toBeVisible();
  await page.getByRole("button", { name: "Check rows" }).click();

  await expect(page.getByText("New leads", { exact: true }).locator("..")).toContainText("44");
  await expect(page.getByText("Will be skipped", { exact: true }).locator("..")).toContainText("3");
  await page.getByRole("button", { name: /Import 47 rows/ }).click();

  // The worker imports in the background; the page follows its progress.
  await expect(page.getByText("Import finished")).toBeVisible({ timeout: 45_000 });
});
