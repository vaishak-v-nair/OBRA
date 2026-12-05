import { defineConfig, devices } from "@playwright/test";

// Operator-started production containers only. No webServer/fake API/model factory.
if (process.env.ORBA_ALPHA_ORIGIN !== "https://localhost:8443" || !process.env.ORBA_ALPHA_TEST_PRIVATE || !process.env.ORBA_ALPHA_CERT_SPKI) throw new Error("Explicit local alpha acceptance configuration required");
export default defineConfig({
  testDir: "./tests-deployment", workers: 1, fullyParallel: false, retries: 0,
  timeout: 180000, expect: { timeout: 15000 },
  reporter: [["./tests/safe-reporter.ts"]],
  use: { ...devices["Desktop Chrome"], baseURL: process.env.ORBA_ALPHA_ORIGIN,
    trace: "off", screenshot: "off", video: "off", ignoreHTTPSErrors: false,
    launchOptions: { args: [`--ignore-certificate-errors-spki-list=${process.env.ORBA_ALPHA_CERT_SPKI}`] } },
  projects: [{ name: "private-alpha-chromium" }],
});
