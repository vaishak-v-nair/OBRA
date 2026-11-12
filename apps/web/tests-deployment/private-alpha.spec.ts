/** Real production containers, TLS/auth/DB/scheduler and controlled Docker code. No AI. */
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import path from "node:path";
import { createHash } from "node:crypto";
import { createWorkspace } from "../tests/helpers";
import { writeEvidence } from "../tests/diagnostic-safety.mjs";
import { evidencePath } from "../tests/evidence";
import type { DeliveryRecord } from "../src/lib/delivery";
import type { RunDetail } from "../src/lib/orchestration";

const privateDir = process.env.ORBA_ALPHA_TEST_PRIVATE!;
function support(...args: string[]) {
  const result = execFileSync(process.env.ORBA_ALPHA_PYTHON!, ["-B", "-m", "tests.alpha_local_support", ...args], { cwd: path.resolve("../api"), encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], timeout: 100000 });
  return JSON.parse(result);
}
async function get(page: Page, route: string) {
  try {
    const response = await page.request.get(route, { maxRetries: 0 });
    if (response.status() !== 200) throw new Error(`HTTP ${response.status()}`);
    return await response.json();
  } catch { throw new Error("Alpha acceptance GET failed; no retry performed."); }
}

test("closed alpha onboarding through controlled delivery and reload", async ({ page, context }) => {
  await page.route("**/api/v1/projects/*/{pm-runs,architect-runs}", route => route.abort());
  await page.goto("/signup");
  await expect(page.getByRole("heading", { name: "Private alpha access" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Create account", exact: true })).toHaveCount(0);
  await page.goto("/signin");
  await page.getByLabel("Email", { exact: true }).fill("owner-alpha@example.com");
  await page.getByLabel("Password", { exact: true }).fill(readFileSync(path.join(privateDir, "owner-password"), "utf8").trim());
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === "/");
  const user = await get(page, "/api/v1/auth/me");
  const cookie = (await context.cookies()).find(c => c.name === "orba_session")!;
  expect(cookie.secure && cookie.httpOnly && cookie.sameSite === "Lax").toBe(true);
  await createWorkspace(page, "Private alpha local acceptance");
  await page.getByLabel("Project description", { exact: true }).fill("Controlled local release acceptance, not AI-generated delivery");
  const [created] = await Promise.all([
    page.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/v1/projects"),
    page.getByRole("button", { name: "Create project", exact: true }).click(),
  ]);
  expect(created.status()).toBe(201);
  const project = await created.json();
  await expect(page).toHaveURL(url => url.pathname === `/projects/${project.id}`);
  const plan = support("plan", "--project", project.id, "--actor", user.id);
  await page.reload();
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Product Plan", exact: true }).click();
  const product = page.getByRole("region", { name: "Product Plan", exact: true });
  await product.getByRole("button", { name: "Approve plan", exact: true }).click();
  await product.getByRole("button", { name: "Confirm approval", exact: true }).click();
  await expect(page.getByTestId("plan-state")).toHaveText("approved");
  const architecture = support("architecture", "--project", project.id, "--actor", user.id);
  await page.reload();
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Architecture", exact: true }).click();
  const architect = page.getByRole("region", { name: "Architecture workspace", exact: true });
  await architect.getByRole("button", { name: "Review architecture approval", exact: true }).click();
  await architect.getByRole("button", { name: "Confirm architecture approval", exact: true }).click();
  await expect(architect.getByTestId("architecture-state")).toHaveText("approved");
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  const [runResponse] = await Promise.all([
    page.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === `/api/v1/projects/${project.id}/orchestration-runs`),
    page.getByRole("button", { name: "Create orchestration run", exact: true }).click(),
  ]);
  expect(runResponse.status()).toBe(201);
  const run = await runResponse.json() as RunDetail;
  const panel = page.getByRole("region", { name: "Build a CLI artifact", exact: true });
  const task = run.tasks.find(t => t.eligibility === "eligible")!;
  await expect(panel.getByLabel("Compatible eligible task")).toBeEnabled();
  await panel.getByLabel("Compatible eligible task").selectOption(task.id);
  await panel.getByLabel("Standard input", { exact: true }).fill("hi\n");
  await panel.getByLabel("Expected standard output", { exact: true }).fill("HI\n");
  await panel.getByRole("checkbox").check();
  await panel.getByRole("button", { name: "Approve one delivery attempt", exact: true }).click();
  await expect(panel).toContainText("Approved · awaiting execution worker");
  const base = `/api/v1/projects/${project.id}/orchestration-runs/${run.id}/deliveries`;
  const spec = (await get(page, base)).items[0] as DeliveryRecord;
  const result = support("controlled-worker", "--spec", spec.id);
  expect(result).toMatchObject({ state: "checks_passed", model_requests: 0, revoked_worker_rejected: true });
  await panel.getByRole("button", { name: "Check delivery status", exact: true }).click();
  await expect(panel.getByRole("table")).toContainText("passed");
  const [download] = await Promise.all([
    page.waitForEvent("download"), panel.getByRole("button", { name: "Download untrusted source ZIP", exact: true }).click(),
  ]);
  await download.saveAs(evidencePath("controlled-deployment-not-ai-generated.zip"));
  const current = (await get(page, base)).items[0] as DeliveryRecord;
  expect(createHash("sha256").update(readFileSync(evidencePath("controlled-deployment-not-ai-generated.zip"))).digest("hex")).toBe(current.attempt!.artifact_sha256);
  await page.reload();
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  await expect(panel).toContainText("Broader task acceptance remains unassessed");
  await expect(panel.getByRole("button", { name: "Download untrusted source ZIP", exact: true })).toBeEnabled();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  writeEvidence(evidencePath("controlled-deployment-proof.json"), { project, user_id: user.id, plan_id: plan.id, architecture_id: architecture.id, run_id: run.id, spec_id: spec.id, artifact_id: current.attempt!.artifact_id, artifact_sha256: current.attempt!.artifact_sha256, worker_result: result, secure_cookie_flags_verified: true, authenticated_reload: true, model_requests: 0, source_class: "controlled_code_not_ai_generation" });
});
