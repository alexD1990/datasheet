// Playwright: porten for fase 3 mot compose-miljøet (API med admin-web, Keycloak, demodata).
// Start miljøet først: docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:8000/admin/",
    locale: "nb-NO",
    trace: "retain-on-failure",
    acceptDownloads: true,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1500, height: 950 } } }],
});
