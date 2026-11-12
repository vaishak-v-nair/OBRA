import { defineConfig, devices } from "@playwright/test";
import { noGenerationServers } from "./tests/no-generation-config";

export default defineConfig({
  testDir: "./tests-delivery", workers: 1, retries: 0, forbidOnly: true, timeout: 180000,
  reporter: "./tests/safe-reporter.ts",
  use: { baseURL: "http://localhost:3001", actionTimeout: 20000, navigationTimeout: 30000, trace: "off", screenshot: "off", serviceWorkers: "block" },
  projects: [{ name: "chromium", use: devices["Desktop Chrome"] }],
  webServer: (Array.isArray(noGenerationServers) ? noGenerationServers : [noGenerationServers]).map((server, index) => index === 0 ? {
    ...server, command: server.command.replace("tests.no_generation_app:create_no_generation_app", "tests.delivery_browser_app:create_delivery_browser_app"),
  } : server),
});
