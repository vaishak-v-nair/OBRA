/** Real human-control application services and PostgreSQL. Authored source fixtures are not AI evidence. */
import { expect, test, type Page } from "@playwright/test";
import { publishEvidenceFile as writeFileSync } from "../tests/diagnostic-safety.mjs";
import { createRun, post, setupOrchestration, sqlRun, zeroGeneration } from "../tests/orchestration-setup";
import { jsonGet, reloadProject } from "../tests/architect-preflight";
import { approveSensitiveTask, authenticateProtocolWorker, configureSensitiveRoot, confirmHuman, humanBase, humanPanel, readHuman } from "../tests/human-controls-setup";
import { protocol, provisionWorker, schedulerState, workerArgs } from "../tests/scheduler-setup";
import { createWorkspace, signup, signout } from "../tests/helpers";
import { evidencePath } from "../tests/evidence";
import type { RunDetail } from "../src/lib/orchestration";
import type { HumanControlsState } from "../src/lib/human-controls";

// Observe real request timing without bodies, headers, queries or credentials.
// These are diagnostics, never substitutes for API/SQL acceptance assertions.
const timelines = new WeakMap<Page, { start: number; rows: Record<string, unknown>[]; pending: Promise<void>[] }>();
test.beforeEach(async ({ page }) => {
  const timeline = { start: Date.now(), rows: [] as Record<string, unknown>[], pending: [] as Promise<void>[] };
  timelines.set(page, timeline);
  page.on("response", response => {
    const path = new URL(response.url()).pathname;
    if (!path.startsWith("/api/v1/") || timeline.rows.length >= 500) return;
    const row: Record<string, unknown> = { elapsed_ms: Date.now() - timeline.start, path, method: response.request().method(), status: response.status() };
    timeline.rows.push(row);
    if (path.endsWith("/human-controls") && response.status() === 200) timeline.pending.push(response.json().then((value: HumanControlsState) => {
      row.run_id = value.run_id; row.run_revision = value.run_revision;
      row.approval_ids = value.approvals.map(item => item.id);
    }).catch(() => { row.body_unavailable = true; }));
  });
});
test.afterEach(async ({ page }, info) => {
  const timeline = timelines.get(page);
  if (!timeline) return;
  await Promise.allSettled(timeline.pending);
  writeFileSync(evidencePath(`human-timing-${info.project.name}-${info.title.replace(/[^a-z0-9]+/gi, "-").slice(0, 110)}.json`), JSON.stringify({ status: info.status, elapsed_ms: Date.now() - timeline.start, requests: timeline.rows }, null, 2), { flag: "wx" });
});

test("exact task approval, pause and resume persist without engineering execution", async ({ page, context }) => {
  const { project, boundary } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id), root = await configureSensitiveRoot(page, run);
  const worker = await provisionWorker("human-ui-provision", project.workspace_id, project.id);
  await authenticateProtocolWorker(page, worker);
  await protocol("human-ui-denied-tick", "scripts.scheduler");
  await protocol("human-ui-no-approval", "scripts.worker_client", ...workerArgs(worker, run.id));
  expect((await schedulerState(page, run)).dispatches).toEqual([]);
  const approval = await approveSensitiveTask(page, run, root.id);
  expect(approval.architecture_id).toBe(run.architecture_id);
  expect(approval.architecture_version).toBe(run.architecture_version);
  expect(approval.architecture_revision).toBe(run.architecture_revision);
  const panel = humanPanel(page);
  await panel.getByRole("button", { name: "Pause run", exact: true }).click();
  await confirmHuman(page, "Pause run", "pause", run);
  await expect(panel.getByTestId("human-run-state")).toHaveText("Scheduling state: paused");
  const paused = await readHuman(page, run);
  expect(sqlRun(run.id)).toMatchObject({ status: "paused", snapshot_hash: run.snapshot_hash, execution_performed: false });
  await reloadProject(page, project);
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  await expect(panel.getByTestId("human-run-state")).toHaveText("Scheduling state: paused");
  const reloaded = await readHuman(page, run);
  expect(reloaded.run_revision).toBe(paused.run_revision);
  expect(reloaded.approvals).toEqual(paused.approvals);
  await panel.getByRole("button", { name: "Resume dispatch", exact: true }).click();
  await confirmHuman(page, "Resume dispatch", "resume", run);
  await expect(panel.getByTestId("human-run-state")).toHaveText("Scheduling state: awaiting executor");
  const persisted = await jsonGet<RunDetail>(page, humanBase(run));
  expect(persisted.tasks.every(task => task.execution_status === "awaiting_executor")).toBe(true);
  const ledger = await jsonGet<{ items: { sequence: number; event_type: string }[] }>(page, `${humanBase(run)}/events`);
  expect(ledger.items.some(event => event.event_type === "approval_granted")).toBe(true);
  expect(ledger.items.some(event => event.event_type === "run_paused")).toBe(true);
  expect(ledger.items.some(event => event.event_type === "run_resumed")).toBe(true);
  expect(ledger.items.map(event => event.sequence)).toEqual(ledger.items.map((_, i) => i + 1));
  await page.getByRole("button", { name: "Toggle color theme", exact: true }).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const boundaryProof = await zeroGeneration(page, boundary.budget);
  writeFileSync(evidencePath(`human-controls-${test.info().project.name}.json`), JSON.stringify({ execution_class: "real_local_human_control_plane", run_id: run.id, approval, paused, reloaded, persisted, ledger, audit: sqlRun(run.id), boundary: boundaryProof, model_requests: 0, execution_performed: false }, null, 2), { flag: "wx" });
});

test("unknown committed pause recovers the exact receipt without repeating POST", async ({ page, context }) => {
  const { project, boundary } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id), panel = humanPanel(page);
  await expect(panel.getByRole("button", { name: "Pause run", exact: true })).toBeEnabled();
  let posts = 0;
  await page.route(`**${humanBase(run)}/pause`, async route => {
    posts++;
    const response = await route.fetch(); expect(response.status()).toBe(200);
    await route.abort("connectionfailed"); // Actual commit; only its response is lost.
  });
  await panel.getByRole("button", { name: "Pause run", exact: true }).click();
  await panel.getByRole("dialog", { name: "Confirm human control decision", exact: true }).getByRole("button", { name: "Confirm pause run", exact: true }).click();
  await expect(panel.getByRole("alert")).toContainText("unconfirmed");
  await expect(page.getByRole("button", { name: "Cancel orchestration run", exact: true })).toBeDisabled();
  await panel.getByRole("button", { name: "Check saved decision", exact: true }).click();
  await expect(panel.getByRole("status").filter({ hasText: "original saved decision" })).toBeVisible();
  await expect(panel.getByTestId("human-run-state")).toHaveText("Scheduling state: paused");
  expect(posts).toBe(1);
  const ledger = await jsonGet<{ items: { event_type: string }[] }>(page, `${humanBase(run)}/events`);
  expect(ledger.items.filter(event => event.event_type === "run_pause_requested")).toHaveLength(1);
  await zeroGeneration(page, boundary.budget);
});

test("acknowledged ownership stays uncertain until explicit attributed recovery with risk acceptance", async ({ page, context }) => {
  // The measured cold fixture reached its approval request at the old240s
  // aggregate limit. Bound this multi-process journey separately; action30s
  // and assertion5s limits stay unchanged and still expose a stale UI promptly.
  test.setTimeout(480000);
  const { project, boundary } = await test.step("Create and approve authored source", () => setupOrchestration(page, context));
  const run = await test.step("Create exact orchestration snapshot", () => createRun(page, project.id));
  const root = await test.step("Bind sensitive task policy", () => configureSensitiveRoot(page, run));
  await test.step("Request and approve exact task", () => approveSensitiveTask(page, run, root.id));
  const worker = await provisionWorker("human-case-provision", project.workspace_id, project.id);
  await authenticateProtocolWorker(page, worker);
  await protocol("human-case-tick", "scripts.scheduler");
  await protocol("human-case-ack", "scripts.worker_client", ...workerArgs(worker, run.id));
  const scheduled = await schedulerState(page, run);
  expect(scheduled.dispatches).toHaveLength(1);
  expect(scheduled.dispatches[0].leases).toHaveLength(1);
  const lease = scheduled.dispatches[0].leases[0];
  expect(lease.state).toBe("acknowledged");
  const panel = humanPanel(page);
  await panel.getByRole("button", { name: "Refresh human controls", exact: true }).click();
  await expect(panel.getByText("Report uncertain acknowledged ownership", { exact: true })).toBeVisible();
  await panel.getByRole("button", { name: "Pause run", exact: true }).click();
  await confirmHuman(page, "Pause run", "pause", run);
  await expect(panel.getByTestId("human-run-state")).toHaveText("Scheduling state: pause requested");
  await expect(panel).toContainText("ORBA has not confirmed that a worker stopped");
  await panel.getByText("Report uncertain acknowledged ownership", { exact: true }).click();
  const report = panel.getByRole("form", { name: "Report ownership uncertainty", exact: true });
  await report.getByRole("combobox", { name: "Acknowledged lease", exact: true }).selectOption(lease.id);
  await report.getByLabel("Uncertainty justification", { exact: true }).fill("Human reports uncertain acknowledged ownership; no execution outcome is known.");
  await report.getByRole("button", { name: "Review uncertainty report", exact: true }).click();
  await confirmHuman(page, "Record ownership uncertainty", "reconciliations", run);
  const saved = await readHuman(page, run), record = saved.reconciliations.find(item => item.lease_id === lease.id);
  expect(record?.effects_unknown).toBe(true); expect(record?.status).toBe("open");
  const row = panel.locator(`[data-case-id="${record!.id}"]`);
  await expect(row).toContainText("New dispatch for this task is blocked");
  const form = row.getByRole("form", { name: `Recovery decision for ${root.key}`, exact: true });
  await form.getByRole("combobox", { name: "Recovery action", exact: true }).selectOption("authorize_redispatch");
  await form.getByLabel("Recovery justification", { exact: true }).fill("Authorize one bounded control-plane redispatch while explicitly accepting unknown earlier effects.");
  await expect(form.getByRole("button", { name: "Review recovery decision", exact: true })).toBeDisabled();
  await form.getByRole("checkbox", { name: "I acknowledge that redispatch may duplicate external side effects.", exact: true }).check();
  await form.getByRole("button", { name: "Review recovery decision", exact: true }).click();
  await expect(panel.getByRole("dialog")).toContainText("previous execution outcome remains unknown");
  await confirmHuman(page, "Record recovery decision", `reconciliations/${record!.id}/decide`, run);
  const resolved = await readHuman(page, run), caseAfter = resolved.reconciliations.find(item => item.id === record!.id);
  expect(caseAfter?.effects_unknown).toBe(true); expect(caseAfter?.status).toBe("redispatch_authorized");
  expect(caseAfter?.decisions.at(-1)).toMatchObject({ decision: "authorize_redispatch", risk_acknowledged: true, recovery_attempt: 1 });
  await expect(panel.getByTestId("human-run-state")).toHaveText("Scheduling state: paused");
  await expect(row).toContainText("earlier execution outcome remains unknown");
  await reloadProject(page, project);
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  await expect(panel.locator(`[data-case-id="${record!.id}"]`)).toContainText("authorize redispatch");
  expect((await jsonGet<RunDetail>(page, humanBase(run))).tasks.every(task => task.execution_status === "awaiting_executor")).toBe(true);
  await zeroGeneration(page, boundary.budget);
});

test("failed approval-policy save preserves the human draft and never shows saved success", async ({ page, context }) => {
  const { project, boundary } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id), panel = humanPanel(page);
  await expect(panel.getByRole("button", { name: "Pause run", exact: true })).toBeEnabled();
  await panel.getByText("Configure dispatch approval policy", { exact: true }).click();
  const form = panel.getByRole("form", { name: "Dispatch approval policy", exact: true });
  await form.getByRole("checkbox").first().check();
  await form.getByLabel("Approval lifetime in seconds", { exact: true }).fill("4800");
  await page.route(`**${humanBase(run)}/approval-policy`, route => route.abort("connectionfailed"));
  await form.getByRole("button", { name: "Apply dispatch approval policy", exact: true }).click();
  await panel.getByRole("dialog", { name: "Confirm human control decision", exact: true }).getByRole("button", { name: "Confirm apply dispatch approval policy", exact: true }).click();
  await expect(panel.getByRole("alert")).toContainText("unconfirmed");
  await expect(form.getByRole("checkbox").first()).toBeChecked();
  await expect(form.getByLabel("Approval lifetime in seconds", { exact: true })).toHaveValue("4800");
  expect((await readHuman(page, run)).policy).toBeNull();
  await expect(panel.getByRole("status").filter({ hasText: "was recorded" })).toHaveCount(0);
  await panel.getByRole("button", { name: "Check saved decision", exact: true }).click();
  await expect(panel.getByRole("button", { name: "Retry original decision", exact: true })).toBeEnabled();
  await zeroGeneration(page, boundary.budget);
});

test("viewer reads human controls but cannot mutate them; unrelated workspace stays isolated", async ({ page, context }) => {
  const { project, boundary } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id);
  await configureSensitiveRoot(page, run);
  const email = `human-viewer-${Date.now()}@example.com`;
  const invite = await post(page, `/api/v1/workspaces/${project.workspace_id}/invitations`, { email, role: "viewer" });
  expect(invite.status()).toBe(201);
  const invitation = await invite.json();
  await signout(page); await signup(page, email);
  const token = new URL(invitation.invitation_link).hash.slice("#token=".length);
  expect((await post(page, "/api/v1/invitations/accept", { token })).status()).toBe(200);
  await page.goto(`/projects/${project.id}`);
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  const panel = humanPanel(page);
  await expect(panel.getByTestId("human-run-state")).toHaveText("Scheduling state: awaiting executor");
  await expect(panel.getByRole("button", { name: "Pause run", exact: true })).toHaveCount(0);
  await expect(panel.getByText("Configure dispatch approval policy", { exact: true })).toHaveCount(0);
  const current = await readHuman(page, run);
  expect(Object.values(current.permissions).every(value => value === false)).toBe(true);
  const denied = await post(page, `${humanBase(run)}/pause`, { client_request_id: crypto.randomUUID(), expected_revision: current.run_revision });
  expect(denied.status()).toBe(403);
  await signout(page); await signup(page, `human-outsider-${Date.now()}@example.com`); await createWorkspace(page, "Unrelated human controls");
  for (const suffix of ["human-controls", "approvals", "reconciliations"]) {
    const response = await page.request.get(`${humanBase(run)}/${suffix}`);
    expect(response.status()).toBe(404); expect(await response.text()).not.toContain(run.snapshot_hash);
  }
  expect(sqlRun(run.id).status).toBe("awaiting_executor");
  await zeroGeneration(page, boundary.budget);
});

test("unknown committed cancellation recovers its receipt and preserves terminal state", async ({ page, context }) => {
  const { project, execution, boundary } = await setupOrchestration(page, context);
  const run = await createRun(page, project.id);
  await expect(humanPanel(page).getByRole("button", { name: "Pause run", exact: true })).toBeEnabled();
  let posts = 0;
  await page.route(`**${humanBase(run)}/cancel`, async route => { posts++; const response = await route.fetch(); expect(response.status()).toBe(200); await route.abort("connectionfailed"); });
  await execution.getByRole("button", { name: "Cancel orchestration run", exact: true }).click();
  await execution.getByRole("dialog", { name: "Confirm orchestration cancellation", exact: true }).getByRole("button", { name: "Confirm cancellation", exact: true }).click();
  await expect(execution.getByRole("alert").filter({ hasText: "cancellation outcome" })).toBeVisible();
  await expect(humanPanel(page).getByRole("button", { name: "Pause run", exact: true })).toBeDisabled();
  await execution.getByRole("button", { name: "Check saved cancellation", exact: true }).click();
  await expect(execution.getByTestId("orchestration-state")).toHaveText("cancelled");
  expect(posts).toBe(1); expect(sqlRun(run.id).status).toBe("cancelled");
  await expect(humanPanel(page).getByRole("button", { name: "Resume dispatch", exact: true })).toHaveCount(0);
  await zeroGeneration(page, boundary.budget);
});
