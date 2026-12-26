import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests (Phase 11): a real browser against the real app on your Mac.
 *
 * Needs the stack running: `make up` (API, workers, Mailpit). The frontend is
 * started for you if it isn't running yet. Run with `make e2e`.
 *
 * Every test creates its own organization, so tests don't depend on each other
 * or on demo data. One worker at a time: Relay runs on a laptop.
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] }, testIgnore: /mobile\.spec\.ts/ },
    {
      name: "phone",
      use: { ...devices["Desktop Chrome"], viewport: { width: 390, height: 844 }, hasTouch: true },
      testMatch: /mobile\.spec\.ts/,
    },
  ],
  webServer: {
    command: "npm run dev",
    url: baseURL,
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
