import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { newLead, newOrganization } from "./helpers";

/**
 * axe checks (WCAG 2.1 A/AA) on the main pages, in light and in dark mode. Serious and critical problems
 * fail the test; the list printed on failure says what and where.
 */
async function audit(page: import("@playwright/test").Page, label: string) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const blocking = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  const summary = blocking.map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`);
  expect(summary, `${label}\n${summary.join("\n")}`).toEqual([]);
}

for (const theme of ["light", "dark"] as const) {
  test(`sign-in pages (${theme} mode)`, async ({ page }) => {
    // The theme menu saves the choice in localStorage; setting it before each page load is the same.
    await page.addInitScript((value) => window.localStorage.setItem("relay-theme", value), theme);
    for (const url of ["/login", "/signup", "/forgot-password"]) {
      await page.goto(url);
      await page.waitForLoadState("networkidle");
      await audit(page, `${url} (${theme})`);
    }
  });

  test(`app pages (${theme} mode)`, async ({ page }) => {
    await page.addInitScript((value) => window.localStorage.setItem("relay-theme", value), theme);
    const org = await newOrganization(page);
    const lead = await newLead(page, "Accessible");
    const pages = [
      "/dashboard",
      "/leads",
      `/leads/${lead.id}`,
      "/pipeline",
      "/inbox",
      "/calendar",
      "/automations",
      "/ai-agent",
      "/settings",
      "/settings/team",
      "/settings/profile",
      "/leads/import",
      `/f/${org.slug}`,
    ];
    for (const url of pages) {
      await page.goto(url);
      await page.waitForLoadState("networkidle");
      await audit(page, `${url} (${theme})`);
    }
  });
}

test("theme menu switches light and dark and remembers it", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: /^Theme:/ }).click();
  await page.getByRole("menuitemradio", { name: "Dark" }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.reload();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.getByRole("button", { name: /^Theme:/ }).click();
  await page.getByRole("menuitemradio", { name: "Light" }).click();
  await expect(page.locator("html")).not.toHaveClass(/dark/);
});
