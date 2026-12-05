/** Synthetic report-contract children only: no browser, database or provider. */
import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests-reporter-fixtures", workers: 1, retries: 0, forbidOnly: true,
  reporter: "./tests/safe-reporter.ts", timeout: 10000,
  use: { trace: "off", screenshot: "off", video: "off" },
  outputDir: process.env.ORBA_REPORTER_PRIVATE_OUTPUT,
  projects: [{ name: process.env.ORBA_REPORTER_SCENARIO === "unsafe-identity" ? `Authorization: Bearer ${process.env.ORBA_REPORTER_SYNTHETIC_CANARY}` : "synthetic-reporter-contract" }],
});
