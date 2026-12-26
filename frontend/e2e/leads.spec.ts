import { expect, test } from "@playwright/test";

import { api, newOrganization, unique } from "./helpers";

test("a website inquiry becomes one lead, and a second one doesn't duplicate it", async ({ page, browser }) => {
  const org = await newOrganization(page);
  const email = `${unique("ahmed")}@example.com`;

  const visitor = await (await browser.newContext()).newPage();
  for (const message of ["Looking for a 3-bed apartment in DHA.", "Also interested in a plot."]) {
    await visitor.goto(`/f/${org.slug}`);
    await visitor.getByLabel("Full name").fill("Ahmed Raza");
    await visitor.getByLabel("Email", { exact: true }).fill(email);
    await visitor.getByLabel("Phone", { exact: true }).fill("0300 1234567");
    await visitor.getByLabel("Message / requirements").fill(message);
    await visitor.getByRole("checkbox").check();
    await visitor.getByRole("button", { name: "Submit Inquiry" }).click();
    await expect(visitor.getByText(/Reference/)).toBeVisible();
  }

  await page.goto("/leads");
  await expect(page.getByRole("link", { name: /Ahmed Raza/ }).first()).toBeVisible();
  const counts = await api<{ all: number }>(page, "GET", "/leads/counts");
  expect(counts.all).toBe(1); // matched by email, no duplicate
});

test("add a lead by hand and open it", async ({ page }) => {
  await newOrganization(page);
  await page.goto("/leads");
  await page.getByRole("button", { name: "Add Lead" }).click();
  const drawer = page.getByRole("dialog");
  await drawer.getByLabel("First name").fill("Fatima");
  await drawer.getByLabel("Email", { exact: true }).fill(`${unique("fatima")}@example.com`);
  await drawer.getByRole("button", { name: "Save lead" }).click();
  await expect(page.getByRole("link", { name: /Fatima/ }).first()).toBeVisible();
  await page.getByRole("link", { name: /Fatima/ }).first().click();
  await expect(page.getByRole("heading", { name: /Fatima/ })).toBeVisible();
});
