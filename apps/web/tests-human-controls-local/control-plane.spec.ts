/** Actual human-control Gate B. Protocol-only workers never implement tasks. */
import { test, expect, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { publishEvidenceFile as writeFileSync } from "../tests/diagnostic-safety.mjs";
import { join } from "node:path";
import { createRun, expectSavedRun, post, setupOrchestration, sqlRun, zeroGeneration } from "../tests/orchestration-setup";
import { jsonGet, reloadProject, testCommand } from "../tests/architect-preflight";
import { createWorkspace, signout, signup } from "../tests/helpers";
import { evidencePath } from "../tests/evidence";
import { protocol, provisionWorker, schedulerState, workerArgs, workerHeaders, type ProcessReceipt } from "../tests/scheduler-setup";
import type { RunDetail } from "../src/lib/orchestration";
import type { HumanControlsState } from "../src/lib/human-controls";

type Handoff = { lease: { id: string; state: string; task_id: string; fence_epoch: number; acknowledged_at: string; last_heartbeat_at: string | null; expires_at: string }; manifest: { checksum: string } };
const controls = (page: Page, run: RunDetail) => jsonGet<HumanControlsState>(page, `/api/v1/projects/${run.project_id}/orchestration-runs/${run.id}/human-controls`);
const sqlHuman = (run: string) => JSON.parse(testCommand("scripts.inspect_human_controls", "--run", run));
async function confirm(page: Page, title: string, suffix: string, run: RunDetail) {
  const dialog = page.getByRole("dialog", { name: "Confirm human control decision", exact: true });
  await expect(dialog).toBeVisible();
  const [response] = await Promise.all([
    page.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === `/api/v1/projects/${run.project_id}/orchestration-runs/${run.id}/${suffix}`),
    dialog.getByRole("button", { name: `Confirm ${title.toLowerCase()}`, exact: true }).click(),
  ]);
  expect(response.status()).toBe(200);
  await expect(dialog).not.toBeVisible();
}
async function refresh(page: Page) {
  const panel = page.getByRole("region", { name: "Human controls", exact: true });
  const [response] = await Promise.all([
    page.waitForResponse(r => r.request().method() === "GET" && new URL(r.url()).pathname.endsWith("/human-controls")),
    panel.getByRole("button", { name: "Refresh human controls", exact: true }).click(),
  ]);
  expect(response.status()).toBe(200);
  return panel;
}
async function savedClaim(page: Page, worker: { credential: string; state: string }): Promise<Handoff> {
  const request = JSON.parse(readFileSync(worker.state, "utf8")).request_id;
  const response = await page.request.get(`http://127.0.0.1:8001/api/v1/workers/claims/${request}`, { headers: workerHeaders(worker.credential) });
  expect(response.status()).toBe(200);
  return response.json();
}

test("real human approval, pause, uncertain ownership, explicit recovery, fencing and cancellation", async ({ page, context }) => {
  const started = new Date().toISOString(), commands: ProcessReceipt[] = [];
  const { project, boundary } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id);
  await expectSavedRun(page, project, run);
  const initial = sqlRun(run.id);
  const base = `/api/v1/projects/${project.id}/orchestration-runs/${run.id}`;
  const replay = await post(page, `/api/v1/projects/${project.id}/orchestration-runs`, {
    client_request_id: run.client_request_id, architecture_id: run.architecture_id,
    architecture_version: run.architecture_version, architecture_revision: run.architecture_revision,
  }); expect(replay.status()).toBe(200);
  const forged = await post(page, `${base}/tasks/${run.tasks[0].id}/complete`, { status: "verified_complete" });
  expect([404, 405]).toContain(forged.status());
  await reloadProject(page, project);
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  await expectSavedRun(page, project, run);
  const reloaded = sqlRun(run.id); expect(reloaded).toEqual(initial);
  const root = run.tasks.find(task => task.key === run.graph.roots[0]); expect(root).toBeTruthy();
  const human = page.getByRole("region", { name: "Human controls", exact: true });
  await expect(human).toHaveAttribute("data-run-id", run.id);
  await human.getByText("Configure dispatch approval policy", { exact: true }).click();
  await human.getByRole("checkbox", { name: `Require approval for ${root!.definition.title}`, exact: true }).check();
  await human.getByRole("button", { name: "Apply dispatch approval policy", exact: true }).click();
  await confirm(page, "Apply dispatch approval policy", "approval-policy", run);
  const gate = human.locator(`[data-task-id="${root!.id}"]`);
  await expect(gate).toContainText("Human dispatch approval required");
  await gate.getByRole("button", { name: `Request approval for ${root!.key}`, exact: true }).click();
  await expect(gate).toContainText("Pending approval");
  const pending = await controls(page, run);
  const worker = await provisionWorker("provision", project.workspace_id, project.id); commands.push(worker.receipt);
  const headers = workerHeaders(worker.credential);
  const workerResponse = await page.request.get("http://127.0.0.1:8001/api/v1/workers/me", { headers });
  expect(workerResponse.status()).toBe(200); const workerInfo = await workerResponse.json();
  commands.push((await protocol("scheduler-before-approval", "scripts.scheduler")).receipt);
  const missing = await page.request.post("http://127.0.0.1:8001/api/v1/workers/claim", { headers, data: { request_id: crypto.randomUUID(), run_id: run.id } });
  expect(missing.status()).toBe(204); expect((await schedulerState(page, run)).dispatches).toHaveLength(0);
  await gate.getByRole("button", { name: "Approve dispatch", exact: true }).click();
  await confirm(page, "Approve dispatch", `approvals/${pending.approvals[0].id}/decide`, run); await expect(gate).toContainText("Dispatch approval: approved");
  const approved = await controls(page, run);
  commands.push((await protocol("scheduler-start", "scripts.scheduler")).receipt);
  commands.push((await protocol("worker-claim", "scripts.worker_client", ...workerArgs(worker, run.id))).receipt);
  const ack = await savedClaim(page, worker); expect(ack.lease.state).toBe("acknowledged");
  await expect.poll(async () => Date.parse((await schedulerState(page, run)).observed_at) - Date.parse(ack.lease.acknowledged_at), { timeout: 20000, intervals: [250, 500, 1000] }).toBeGreaterThanOrEqual(10000);
  commands.push((await protocol("worker-heartbeat", "scripts.worker_client", ...workerArgs(worker, run.id))).receipt);
  const heartbeat = await savedClaim(page, worker); expect(heartbeat.lease.last_heartbeat_at).toBeTruthy();
  await refresh(page);
  await human.getByRole("button", { name: "Pause run", exact: true }).click(); await confirm(page, "Pause run", "pause", run);
  await expect(human.getByTestId("human-run-state")).toHaveText("Scheduling state: pause requested");
  const paused = await controls(page, run); expect(paused.status).toBe("pause_requested");
  await expect.poll(async () => Date.parse((await schedulerState(page, run)).observed_at) - Date.parse(heartbeat.lease.expires_at), { timeout: 40000, intervals: [500, 1000] }).toBeGreaterThanOrEqual(0);
  commands.push((await protocol("scheduler-expiration", "scripts.scheduler")).receipt);
  await refresh(page);
  const uncertain = await controls(page, run); expect(uncertain.reconciliations).toHaveLength(1);
  const previous = uncertain.reconciliations[0]; expect(previous.effects_unknown).toBe(true);
  const unsafe = await page.request.post("http://127.0.0.1:8001/api/v1/workers/claim", { headers, data: { request_id: crypto.randomUUID(), run_id: run.id } });
  expect(unsafe.status()).toBe(204);
  const record = human.locator(`[data-case-id="${previous.id}"]`);
  await expect(record).toContainText("New dispatch for this task is blocked");
  await record.getByRole("combobox", { name: "Recovery action", exact: true }).selectOption("authorize_redispatch");
  await record.getByLabel("Recovery justification", { exact: true }).fill("Local protocol verification accepts duplicate-effect risk; the earlier execution outcome remains unknown.");
  await record.getByRole("checkbox", { name: "I acknowledge that redispatch may duplicate external side effects.", exact: true }).check();
  await record.getByRole("button", { name: "Review recovery decision", exact: true }).click(); await confirm(page, "Record recovery decision", `reconciliations/${previous.id}/decide`, run);
  await expect(human.getByTestId("human-run-state")).toHaveText("Scheduling state: paused");
  const reconciled = await controls(page, run);
  await human.getByRole("button", { name: "Resume dispatch", exact: true }).click(); await confirm(page, "Resume dispatch", "resume", run);
  await expect(human.getByTestId("human-run-state")).toHaveText("Scheduling state: awaiting executor");
  const resumed = await controls(page, run);
  commands.push((await protocol("scheduler-restart", "scripts.scheduler")).receipt);
  const recoveryWorker = { ...worker, state: join(worker.state, "..", "recovery-claim-state.json") };
  commands.push((await protocol("worker-recovery", "scripts.worker_client", ...workerArgs(recoveryWorker, run.id))).receipt);
  const recovered = await savedClaim(page, recoveryWorker);
  expect(recovered.lease.fence_epoch).toBeGreaterThan(ack.lease.fence_epoch);
  const stale = await page.request.post(`http://127.0.0.1:8001/api/v1/workers/leases/${ack.lease.id}/heartbeat`, { headers, data: { fence_epoch: ack.lease.fence_epoch, contract_version: 1, manifest_checksum: ack.manifest.checksum, request_id: crypto.randomUUID() } });
  expect(stale.status()).toBe(409);
  await refresh(page);
  await page.getByRole("region", { name: "Execution Plan", exact: true }).getByRole("button", { name: "Refresh execution plans", exact: true }).click();
  await page.getByRole("button", { name: "Cancel orchestration run", exact: true }).click();
  await page.getByRole("dialog", { name: "Confirm orchestration cancellation", exact: true }).getByRole("button", { name: "Confirm cancellation", exact: true }).click();
  await expect(human.getByTestId("human-run-state")).toHaveText("Scheduling state: cancelled");
  const final = await controls(page, run);
  const cancelledClaim = await page.request.post("http://127.0.0.1:8001/api/v1/workers/claim", { headers, data: { request_id: crypto.randomUUID(), run_id: run.id } });
  expect([204, 409]).toContain(cancelledClaim.status());
  await reloadProject(page, project);
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  await expect(human.getByTestId("human-run-state")).toHaveText("Scheduling state: cancelled");
  const afterReload = await controls(page, run), finalScheduler = await schedulerState(page, run), independent = sqlHuman(run.id);
  expect(afterReload.run_revision).toBe(final.run_revision);
  expect(independent.scheduler.orchestration.tasks.every((task: { execution_status: string }) => task.execution_status === "cancelled")).toBe(true);
  await expect(page.getByRole("region", { name: "Orchestration event history" }).locator("li")).toHaveCount(independent.scheduler.orchestration.events.length);
  const boundaryProof = await zeroGeneration(page, boundary.budget);
  await page.screenshot({ path: evidencePath("human-control-plane.png"), fullPage: true });
  await signout(page); await signup(page, `human-controls-outsider-${Date.now()}@example.com`); await createWorkspace(page, "Human-controls outsider");
  const denial = await page.request.get(`${base}/human-controls`); expect(denial.status()).toBe(404);
  const humanDenial = await post(page, `${base}/reconciliations/${previous.id}/decide`, { client_request_id: crypto.randomUUID(), expected_revision: final.run_revision, expected_case_revision: previous.revision, previous_lease_id: previous.lease_id, previous_fence_epoch: previous.original_fence_epoch, decision: "authorize_redispatch", justification: "Unauthorized operation must fail", risk_acknowledged: true });
  expect(humanDenial.status()).toBe(404);
  const spaces = await jsonGet<{ id: string }[]>(page, "/api/v1/workspaces");
  const foreign = await provisionWorker("foreign-provision", spaces[0].id); commands.push(foreign.receipt);
  const foreignClaim = await page.request.post("http://127.0.0.1:8001/api/v1/workers/claim", { headers: workerHeaders(foreign.credential), data: { request_id: crypto.randomUUID(), run_id: run.id } }); expect(foreignClaim.status()).toBe(404);
  await page.goto(`/projects/${project.id}`); await expect(page.getByRole("main").getByRole("alert")).toContainText("Project not found");
  await expect(page.getByRole("region", { name: "Human controls", exact: true })).toHaveCount(0);
  const incomplete = await protocol("incomplete-proof", "scripts.check_human_control_proof", "--reject-empty"); commands.push(incomplete.receipt);
  const foundation = { proof_version: 2, stage: "stage05a-orchestration", result: "PASS", execution_class: "real_local_control_plane", source_origin: "human_authored_test_fixture_approved_through_real_UI", provider_double: false, executor_available: false,
    started_at: started, completed_at: new Date().toISOString(), run_id: run.id, project_id: project.id, workspace_id: project.workspace_id,
    model_generation_budget: boundary.budget, server_boundary: boundaryProof, model_generation_requests: 0, browser_create_posts: 1,
    explicit_idempotency_replay_status: replay.status(), forged_completion_status: forged.status(), unauthorized_status: denial.status(), protected_ui_hidden: true, reload_persisted: true,
    run_api: run, initial_sql: initial, reloaded_sql: reloaded };
  const proof = { proof_version: 1, stage: "stage05c-human-controls", result: "PASS", execution_class: "real_local_human_control_plane", started_at: started, completed_at: new Date().toISOString(), foundation,
    worker: workerInfo, protected_task_id: root!.id, pending_api: pending, approved_api: approved, pause_api: paused, reconciled_api: reconciled, resumed_api: resumed, final_api: final, reloaded_api: afterReload,
    acknowledged_api: ack, heartbeat_api: heartbeat, recovery_claim_api: recovered, final_scheduler: finalScheduler, independent_sql: independent, process_commands: commands,
    missing_approval_status: missing.status(), unsafe_recovery_status: unsafe.status(), unauthorized_human_status: humanDenial.status(), stale_epoch_status: stale.status(), foreign_worker_status: foreignClaim.status(), unauthorized_user_status: denial.status(), cancelled_claim_status: cancelledClaim.status(),
    model_generation_requests: 0, executed_tasks: 0, browser_rendered: true, reload_persisted: true, protected_ui_hidden: true, incomplete_proof_rejected: true };
  writeFileSync(evidencePath("human-control-proof.json"), JSON.stringify(proof, null, 2), { flag: "wx" });
  expect(JSON.parse(testCommand("scripts.check_human_control_proof", "--file", evidencePath("human-control-proof.json"))).result).toBe("PASS");
});
