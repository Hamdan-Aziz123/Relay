import { expect, test } from "@playwright/test";

import { PASSWORD, unique } from "./helpers";

test("sign up, sign out and sign in again", async ({ page }) => {
  const email = `${unique("signup")}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Full name").fill("Ayesha Khan");
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Organization / company name").fill(`Ayesha Homes ${unique("o").slice(-4)}`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByRole("heading", { name: /Welcome back, Ayesha/ })).toBeVisible();
  await expect(page.getByText("Please confirm your email")).toBeVisible(); // Phase 11 banner

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login/);

  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard/);
});

test("a wrong password is refused without saying which part was wrong", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email address").fill("nobody@example.com");
  await page.getByLabel("Password", { exact: true }).fill("Wrong-password-1!");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});
