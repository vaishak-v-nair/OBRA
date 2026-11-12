/** Real approval UI/API/PostgreSQL. Controlled code is not AI generation. */
import { expect, test } from "@playwright/test";
import { writeEvidence } from "../tests/diagnostic-safety.mjs";
import { evidencePath } from "../tests/evidence";
import { createRun, setupOrchestration, zeroGeneration } from "../tests/orchestration-setup";
import { approveSensitiveTask, configureSensitiveRoot, humanBase, humanPanel, readHuman } from "../tests/human-controls-setup";
import { jsonGet, reloadProject, testCommand } from "../tests/architect-preflight";
import type { DeliveryRecord } from "../src/lib/delivery";

test("sensitive task decisions stay usable through controlled delivery and reload", async ({ page, context }) => {
  const { project, boundary } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id), human = humanPanel(page);
  let committed = false, held = 0, cancelled = 0;
  page.on("response", response => {
    if (response.request().method() === "POST" && new URL(response.url()).pathname === `${humanBase(run)}/approval-policy` && response.status() === 200) committed = true;
  });
  // Retain real server responses, delivering them across a browser render turn.
  // This exposes cancellation of the mutation's own follow-up read; no sleep or retry.
  await page.route(`**${humanBase(run)}/human-controls`, async route => {
    if (!committed || held >= 2) { await route.continue(); return; }
    held++;
    const response = await route.fetch({ maxRetries: 0 });
    await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => resolve())));
    try { await route.fulfill({ response }); } catch { cancelled++; }
  });
  try {
    const root = await configureSensitiveRoot(page, run, "owner");
    await expect(human.getByRole("alert")).toHaveCount(0);
    const gate = human.locator(`[data-testid="task-approval-gate"][data-task-id="${root.id}"]`);
    await expect(gate.getByRole("button", { name: /^Request approval for / })).toBeEnabled();
    const approval = await approveSensitiveTask(page, run, root.id);
    await expect(human.getByRole("alert")).toHaveCount(0);
    await expect(gate.getByRole("button", { name: "Revoke dispatch approval", exact: true })).toBeEnabled();
    const panel = page.getByRole("region", { name: "Build a CLI artifact", exact: true });
    await panel.getByLabel("Compatible eligible task").selectOption(root.id);
    await panel.getByLabel("Standard input", { exact: true }).fill("hi\n");
    await panel.getByLabel("Expected standard output", { exact: true }).fill("HI\n");
    await panel.getByRole("checkbox").check();
    await panel.getByRole("button", { name: "Approve one delivery attempt", exact: true }).click();
    await expect(panel).toContainText("Approved · awaiting execution worker");
    const saved = await jsonGet<{ items: DeliveryRecord[] }>(page, `${humanBase(run)}/deliveries`);
    expect(saved.items).toHaveLength(1);
    expect(saved.items[0].contract.task_id).toBe(root.id);
    const worker = JSON.parse(testCommand("tests.delivery_browser_worker", "--spec", saved.items[0].id));
    expect(worker).toMatchObject({ state: "checks_passed", input_class: "controlled_test_code", model_requests: 0 });
    expect(worker.sql).toMatchObject({ spec_id: saved.items[0].id, task_id: root.id, state: "checks_passed", task_execution_status: "awaiting_executor", qa: { all_checks_passed: true } });
    await panel.getByRole("button", { name: "Check delivery status", exact: true }).click();
    await expect(panel.getByRole("table")).toContainText("passed");
    const downloaded = page.waitForEvent("download");
    await panel.getByRole("button", { name: "Download untrusted source ZIP", exact: true }).click();
    const zip = await downloaded; expect(await zip.failure()).toBeNull();
    await zip.saveAs(evidencePath("sensitive-controlled-source-not-ai-generated.zip"));
    await reloadProject(page, project);
    await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
    await expect(panel.getByRole("table")).toContainText("passed");
    const reloaded = await readHuman(page, run);
    expect(reloaded.approvals.find(item => item.id === approval.id)?.decisions).toEqual(approval.decisions);
    const boundaryProof = await zeroGeneration(page, boundary.budget);
    writeEvidence(evidencePath("sensitive-controlled-delivery.json"), { input_class: "controlled_test_code", model_requests: 0, run_id: run.id, approval_id: approval.id, spec_id: saved.items[0].id, worker, boundary: boundaryProof });
  } finally { writeEvidence(evidencePath("approval-render-boundary.json"), { actual_server_responses_held: held, cancelled_response_deliveries: cancelled, automatic_retries: 0 }); }
});

test("a failed approval read blocks mutation until explicit authoritative refresh", async ({ page, context }) => {
  const { project, boundary } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id), human = humanPanel(page);
  let committed = false, failRead = true, failedReads = 0, policyPosts = 0;
  page.on("response", response => {
    if (response.request().method() === "POST" && new URL(response.url()).pathname === `${humanBase(run)}/approval-policy`) { policyPosts++; if (response.status() === 200) committed = true; }
  });
  await page.route(`**${humanBase(run)}/human-controls`, async route => {
    if (committed && failRead) { failedReads++; await route.abort("connectionfailed"); } else await route.continue();
  });
  const root = await configureSensitiveRoot(page, run, "owner");
  await expect(human.getByRole("alert")).toContainText("saved, but refreshed records could not be loaded");
  await expect(human.getByRole("button", { name: "Pause run", exact: true })).toBeDisabled();
  await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
  expect(policyPosts).toBe(1); expect(failedReads).toBe(1);
  const persisted = await readHuman(page, run);
  expect(persisted.policy?.reviewer_role).toBe("owner");
  failRead = false;
  await human.getByRole("button", { name: "Refresh human controls", exact: true }).click();
  await expect(human.getByRole("alert")).toHaveCount(0);
  const gate = human.locator(`[data-testid="task-approval-gate"][data-task-id="${root.id}"]`);
  await expect(gate.getByRole("button", { name: /^Request approval for / })).toBeEnabled();
  const approval = await approveSensitiveTask(page, run, root.id);
  expect(approval.effective_status).toBe("approved");
  await expect(human.getByRole("alert")).toHaveCount(0);
  expect(policyPosts).toBe(1); expect(failedReads).toBe(1);
  await zeroGeneration(page, boundary.budget);
  writeEvidence(evidencePath("explicit-approval-read-recovery.json"), { model_requests: 0, policy_posts: policyPosts, failed_reads: failedReads, explicit_refresh: true, approval_id: approval.id, automatic_get_retries: 0, automatic_post_retries: 0 });
});
