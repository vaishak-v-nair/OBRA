/** Controlled provider failures with real persisted worker/lease/API/UI behavior. */
import { expect, test } from "@playwright/test";
import { writeEvidence } from "../tests/diagnostic-safety.mjs";
import { evidencePath } from "../tests/evidence";
import { createRun, setupOrchestration, zeroGeneration } from "../tests/orchestration-setup";
import { jsonGet, reloadProject, testCommand } from "../tests/architect-preflight";
import type { DeliveryRecord } from "../src/lib/delivery";

for (const failure of [
  { code: "provider_failed", state: "failed", message: "The model request failed." },
  { code: "provider_outcome_unknown", state: "uncertain", message: "The model request timed out or its outcome is unknown." },
  { code: "provider_response_invalid", state: "failed", message: "The model response did not satisfy the implementation contract." },
]) {
  test(`controlled ${failure.code} persists without completion or artifact`, async ({ page, context }) => {
    const { project, boundary } = await setupOrchestration(page, context);
    const run = await createRun(page, project.id);
    const panel = page.getByRole("region", { name: "Build a CLI artifact", exact: true });
    await panel.getByLabel("Compatible eligible task").selectOption(run.tasks.find(task => task.eligibility === "eligible")!.id);
    await panel.getByRole("checkbox").check();
    await panel.getByRole("button", { name: "Approve one delivery attempt", exact: true }).click();
    await expect(panel).toContainText("Approved · awaiting execution worker");
    const url = `/api/v1/projects/${project.id}/orchestration-runs/${run.id}/deliveries`;
    const before = await jsonGet<{ items: DeliveryRecord[] }>(page, url);
    expect(before.items).toHaveLength(1);
    const result = JSON.parse(testCommand("tests.delivery_browser_worker", "--spec", before.items[0].id, "--provider-failure", failure.code));
    expect(result).toMatchObject({ state: failure.state, error_code: failure.code, input_class: "controlled_provider_failure", model_requests: 0, sql: { state: failure.state, error_code: failure.code, qa: null, artifact_id: null, task_execution_status: "awaiting_executor" } });
    await panel.getByRole("button", { name: "Check delivery status", exact: true }).click();
    await expect(panel.getByRole("alert")).toContainText(failure.message);
    await expect(panel.getByRole("alert")).toContainText("will not retry automatically");
    await expect(panel.getByRole("button", { name: "Download untrusted source ZIP", exact: true })).toHaveCount(0);
    await expect(panel.getByRole("table")).toHaveCount(0);
    const saved = await jsonGet<{ items: DeliveryRecord[] }>(page, url);
    expect(saved.items).toHaveLength(1);
    expect(saved.items[0].attempt).toMatchObject({ state: failure.state, error_code: failure.code, qa: null, artifact_id: null });
    expect(saved.items[0].attempt!.events.map(event => event.kind)).toEqual(["provider_reserved", failure.state]);
    await reloadProject(page, project);
    await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
    await expect(panel.getByRole("alert")).toContainText(failure.message);
    await expect(panel.getByRole("button", { name: "Download untrusted source ZIP", exact: true })).toHaveCount(0);
    const after = await jsonGet<{ items: DeliveryRecord[] }>(page, url);
    expect(after.items).toEqual(saved.items);
    const boundaryProof = await zeroGeneration(page, boundary.budget);
    writeEvidence(evidencePath(`${failure.code}-controlled-proof.json`), { execution_class: "controlled_provider_failure", model_requests: 0, result, record: after.items[0], boundary: boundaryProof, reload_equal: true });
  });
}
