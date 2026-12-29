import { expect, test } from "@playwright/test";

import { newLead, newOrganization } from "./helpers";

test("phones: the menu opens as a drawer and leads show as cards", async ({ page }) => {
  await newOrganization(page);
  await newLead(page, "Hira");
  await page.goto("/dashboard");
  await expect(page.getByRole("navigation", { name: "Main" })).toBeHidden();
  // The breadcrumb leaves the crowded header and sits at the top of the page.
  await expect(page.getByRole("main").getByRole("navigation", { name: "Breadcrumb" })).toBeVisible();
  await expect(page.getByRole("banner").getByRole("navigation", { name: "Breadcrumb" })).toBeHidden();

  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("dialog").getByRole("link", { name: "Leads" }).click();
  await expect(page).toHaveURL(/\/leads/);
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(page.getByRole("list", { name: "Leads" }).getByText("Hira")).toBeVisible();
});
