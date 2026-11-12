/** Actual application/SQL reads with explicitly labeled test-only transport faults. */
import { defineConfig, devices } from "@playwright/test";
import { noGenerationServers } from "./tests/no-generation-config";
const servers = Array.isArray(noGenerationServers) ? noGenerationServers : [noGenerationServers];

export default defineConfig({
  testDir: "./tests-transport", workers: 1, retries: 0, forbidOnly: true, timeout: 180000,
  reporter: "./tests/safe-reporter.ts",
  use: { baseURL: "http://localhost:3001", actionTimeout: 30000, navigationTimeout: 30000, trace: "off", screenshot: "off", video: "off", serviceWorkers: "block" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }, { name: "mobile", use: { ...devices["iPhone 13"] } }, { name: "tablet", use: { ...devices["iPad (gen 7)"] } }],
  webServer: servers.map((server, index) => index === 0 ? { ...server, command: "uv run --directory ../api uvicorn --app-dir . tests.transport_app:create_transport_app --factory --host 127.0.0.1 --port 8001 --no-proxy-headers" } : server),
});
