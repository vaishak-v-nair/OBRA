import { defineConfig } from "@playwright/test";
import prototype from "./playwright.prototype.config";

export default defineConfig({
  ...prototype, testDir: "./tests", testMatch: "password-policy.spec.ts",
});
