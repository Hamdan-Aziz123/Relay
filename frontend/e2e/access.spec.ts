import { expect, test } from "@playwright/test";

import { inviteAndJoin, newLead, newOrganization } from "./helpers";

test("another organization can't open our lead", async ({ page, browser }) => {
  await newOrganization(page, "Skyline");
  const lead = await newLead(page, "Private");

  const other = await (await browser.newContext()).newPage();
  await newOrganization(other, "Brightline");
  await other.goto(`/leads/${lead.id}`);
  await expect(other.getByText("Lead not found")).toBeVisible();
});

test("a Sales Agent sees only their leads and no team settings", async ({ page, browser }) => {
  await newOrganization(page);
  await newLead(page, "Unassigned");
  const agent = await inviteAndJoin(page, browser, "sales_agent", "Bilal Agent");

  await agent.goto("/leads");
  await expect(agent.getByText("No leads yet")).toBeVisible();
  await agent.goto("/settings/team");
  await expect(agent.getByText("Only Owners and Admins manage the team")).toBeVisible();
});
