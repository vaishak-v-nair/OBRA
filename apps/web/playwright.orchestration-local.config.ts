import { defineConfig, devices } from "@playwright/test";
import { noGenerationServers } from "./tests/no-generation-config";
export default defineConfig({
  testDir: "./tests-orchestration-local", workers: 1, retries: 0, forbidOnly: true, timeout: 120000,
  reporter: "./tests/safe-reporter.ts",
  use: { baseURL: "http://localhost:3001", trace: "off", screenshot: "off", serviceWorkers: "block" },
  projects: [{ name: "chromium-local-control-plane", use: { ...devices["Desktop Chrome"] } }],
  webServer: noGenerationServers,
});
