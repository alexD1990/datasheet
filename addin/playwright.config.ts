// Playwright: nettleservarianten (nettleser.html) mot compose-miljøet med Keycloak og ekte API.
// Start miljøet først: docker compose -f deploy/docker-compose.yml up -d --build
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3000",
    locale: "nb-NO",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1400, height: 900 } } }],
  webServer: {
    command: "npx vite --port 3000",
    url: "http://localhost:3000/nettleser.html",
    reuseExistingServer: true,
    timeout: 60_000,
  },
});
