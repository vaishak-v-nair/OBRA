import { defineConfig } from "@playwright/test";
import prototype from "./playwright.prototype.config";

// Controlled-source acceptance only: real Docker/QA/downloads, zero provider calls.
// Existing operator helpers inherit the runner environment, separately from webServer.env.
// Bind them to the guarded test database too; never inherit a developer database.
Object.assign(process.env, {
  DATABASE_URL: "postgresql+psycopg://orba_test:orba_test_local@127.0.0.1:54330/orba_test",
  ORBA_PM_API_KEY: "", GEMINI_API_KEY: "", ORBA_PM_MODEL: "",
  ORBA_ARCHITECT_API_KEY: "", ORBA_ARCHITECT_MODEL: "",
  ORBA_IMPLEMENTATION_API_KEY: "", ORBA_IMPLEMENTATION_MODEL: "",
});
const servers = Array.isArray(prototype.webServer) ? prototype.webServer : [];
export default defineConfig({
  ...prototype, testDir: "./tests-delivery", testMatch: "evidence-contract.spec.ts", timeout: 180000,
  webServer: servers.map((server, index) => index === 0 ? {
    ...server, command: server.command.replace("tests.no_generation_app:create_no_generation_app", "tests.delivery_browser_app:create_delivery_browser_app"),
  } : server),
});
