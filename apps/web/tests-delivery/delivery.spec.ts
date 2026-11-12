/** Controlled source input, real UI/API/PostgreSQL/worker/Docker/QA/ZIP. No paid model. */
import { expect, test } from "@playwright/test";
import { createRun, setupOrchestration, post } from "../tests/orchestration-setup";
import { jsonGet, reloadProject, testCommand } from "../tests/architect-preflight";
import type { DeliveryRecord } from "../src/lib/delivery";
import { evidencePath } from "../tests/evidence";

test("approved exact task produces a real checked ZIP and survives reload", async ({ page, context }) => {
  const { project } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id);
  const panel = page.getByRole("region", { name: "Build a CLI artifact", exact: true });
  await expect(panel.getByLabel("Compatible eligible task")).toBeEnabled();
  await panel.getByLabel("Compatible eligible task").selectOption(run.tasks.find(task => task.eligibility === "eligible")!.id);
  await panel.getByLabel("Standard input", { exact: true }).fill("hi\n");
  await panel.getByLabel("Expected standard output", { exact: true }).fill("HI\n");
  await panel.getByRole("checkbox").check();
  await panel.getByRole("button", { name: "Check delivery status", exact: true }).click();
  await expect(panel.getByRole("checkbox")).not.toBeChecked();
  await expect(panel.getByRole("button", { name: "Approve one delivery attempt", exact: true })).toBeDisabled();
  await panel.getByRole("checkbox").check();
  await panel.getByRole("button", { name: "Approve one delivery attempt", exact: true }).click();
  await expect(panel).toContainText("Approved · awaiting execution worker");
  const saved = await jsonGet<{items: DeliveryRecord[]}>(page, `/api/v1/projects/${project.id}/orchestration-runs/${run.id}/deliveries`);
  expect(saved.items).toHaveLength(1);
  // Explicit test dependency input; the real adapter is not invoked or certified.
  const result = JSON.parse(testCommand("tests.delivery_browser_worker", "--spec", saved.items[0].id));
  expect(result).toMatchObject({ state: "checks_passed", input_class: "controlled_test_code", model_requests: 0 });
  await panel.getByRole("button", { name: "Check delivery status", exact: true }).click();
  await expect(panel.getByRole("table")).toContainText("passed");
  const downloaded = page.waitForEvent("download");
  await panel.getByRole("button", { name: "Download untrusted source ZIP", exact: true }).click();
  const download = await downloaded;
  expect(download.suggestedFilename()).toMatch(/^orba-[0-9a-f-]+\.zip$/);
  expect(await download.failure()).toBeNull();
  await download.saveAs(evidencePath("controlled-source-not-agent-generated.zip"));
  await reloadProject(page, project);
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  await expect(panel.getByRole("table")).toContainText("passed");
  await expect(panel).toContainText("Broader task acceptance remains unassessed");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: evidencePath("controlled-delivery-mobile.png"), fullPage: true });
});

test("concurrent approval never substitutes a different task under old consent", async ({ page, context }) => {
  const { project } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id);
  const root = run.tasks.find(task => task.eligibility === "eligible")!;
  const panel = page.getByRole("region", { name: "Build a CLI artifact", exact: true });
  await expect(panel.getByLabel("Compatible eligible task")).toBeEnabled();
  await panel.getByLabel("Compatible eligible task").selectOption(root.id);
  await panel.getByRole("checkbox").check();
  const response = await post(page, `/api/v1/projects/${project.id}/orchestration-runs/${run.id}/deliveries`, {
    request_id: crypto.randomUUID(), task_id: root.id, expected_revision: run.revision,
    profile: "python_cli_stdio_v1", model: "gemini-test-explicit", checks: [{ name: "concurrent", stdin: "", stdout: "", exit_code: 0 }], acknowledge_scope: true,
  });
  expect(response.status()).toBe(200);
  await panel.getByRole("button", { name: "Check delivery status", exact: true }).click();
  await expect(panel.getByRole("button", { name: "Approve one delivery attempt", exact: true })).toHaveCount(0);
  const saved = await jsonGet<{items: DeliveryRecord[]}>(page, `/api/v1/projects/${project.id}/orchestration-runs/${run.id}/deliveries`);
  expect(saved.items).toHaveLength(1);
  expect(saved.items[0].contract.task_id).toBe(root.id);
});

test("missing QA publication preserves an unknown execution outcome", async ({ page, context }) => {
  const { project } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id);
  const panel = page.getByRole("region", { name: "Build a CLI artifact", exact: true });
  await expect(panel.getByLabel("Compatible eligible task")).toBeEnabled();
  await panel.getByLabel("Compatible eligible task").selectOption(run.tasks.find(task => task.eligibility === "eligible")!.id);
  await panel.getByRole("checkbox").check();
  await panel.getByRole("button", { name: "Approve one delivery attempt", exact: true }).click();
  await expect(panel).toContainText("Approved · awaiting execution worker");
  const saved = await jsonGet<{items: DeliveryRecord[]}>(page, `/api/v1/projects/${project.id}/orchestration-runs/${run.id}/deliveries`);
  const fault = JSON.parse(testCommand("tests.delivery_browser_worker", "--spec", saved.items[0].id, "--withhold-qa"));
  expect(fault).toMatchObject({ state: "execution_outcome_unknown", qa_published: false, model_requests: 0 });
  await page.getByRole("button", { name: "Refresh execution plans", exact: true }).click();
  await expect(page.getByText("Execution outcome unknown", { exact: true })).toBeVisible();
  await expect(page.getByRole("article", { name: "Selected orchestration task" })).toContainText("Outcome unknown");
  await expect(panel.getByRole("button", { name: "Download untrusted source ZIP", exact: true })).toHaveCount(0);
});
