import { defineConfig, devices } from "@playwright/test";
import path from "node:path";

const web = import.meta.dirname;
const api = path.resolve(web, "../api");
const python = path.join(api, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");

// Real auth/API/PostgreSQL. This test-only factory rejects generation before dispatch.
export default defineConfig({
  testDir: "./tests-prototype", workers: 1, retries: 0, forbidOnly: true,
  timeout: 90000, reporter: "./tests/safe-reporter.ts",
  use: { baseURL: "http://localhost:3001", trace: "off", screenshot: "off", serviceWorkers: "block" },
  projects: [{ name: "chromium", use: devices["Desktop Chrome"] }],
  webServer: [
    {
      command: `"${python}" -m uvicorn --app-dir "${api}" tests.no_generation_app:create_no_generation_app --factory --host 127.0.0.1 --port 8001 --no-proxy-headers --no-access-log`,
      cwd: api, url: "http://127.0.0.1:8001/health/ready", reuseExistingServer: false, timeout: 60000,
      env: { DATABASE_URL: "postgresql+psycopg://orba_test:orba_test_local@127.0.0.1:54330/orba_test", WEB_ORIGIN: "http://localhost:3001", ORBA_PM_API_KEY: "", GEMINI_API_KEY: "", ORBA_PM_MODEL: "", ORBA_ARCHITECT_API_KEY: "", ORBA_ARCHITECT_MODEL: "", ORBA_IMPLEMENTATION_API_KEY: "", ORBA_IMPLEMENTATION_MODEL: "", ORBA_ARCHITECT_LIVE_OPT_IN: "" },
    },
    { command: "pnpm exec next start --hostname 127.0.0.1 --port 3001", cwd: web,
      url: "http://localhost:3001", reuseExistingServer: false, timeout: 90000,
      env: { API_URL: "http://127.0.0.1:8001" } },
  ],
});
