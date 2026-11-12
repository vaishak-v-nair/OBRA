/** Authored approved source fixture; real auth, human UI, API and PostgreSQL. No generation. */
import { expect, type Page } from "@playwright/test";
import { jsonGet } from "./architect-preflight";
import type { HumanControlsState } from "../src/lib/human-controls";
import type { RunDetail } from "../src/lib/orchestration";
import { workerHeaders } from "./scheduler-setup";
import { observePolicyPOST } from "./request-observation.mjs";

export const humanBase = (run: RunDetail) => `/api/v1/projects/${run.project_id}/orchestration-runs/${run.id}`;
export const readHuman = (page: Page, run: RunDetail) => jsonGet<HumanControlsState>(page, `${humanBase(run)}/human-controls`);
export const humanPanel = (page: Page) => page.getByRole("region", { name: "Human controls", exact: true });

export async function authenticateProtocolWorker(page: Page, worker: { credential: string; worker_id: string }) {
  const response = await page.request.get("http://127.0.0.1:8001/api/v1/workers/me", { headers: workerHeaders(worker.credential) });
  expect(response.status()).toBe(200);
  expect((await response.json()).id).toBe(worker.worker_id);
}

export async function confirmHuman(page: Page, title: string, suffix: string, run: RunDetail) {
  const dialog = humanPanel(page).getByRole("dialog", { name: "Confirm human control decision", exact: true });
  await expect(dialog.getByRole("button", { name: "Keep current state", exact: true })).toBeFocused();
  const stopObserving = suffix === "approval-policy" ? observePolicyPOST(page, `${humanBase(run)}/${suffix}`) : async () => {};
  try {
    const [response] = await Promise.all([
      page.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === `${humanBase(run)}/${suffix}`),
      dialog.getByRole("button", { name: `Confirm ${title.toLowerCase()}`, exact: true }).click(),
    ]);
    expect(response.status()).toBe(200);
    await expect(dialog).not.toBeVisible();
    return response.json();
  } finally { await stopObserving(); }
}

export async function configureSensitiveRoot(page: Page, run: RunDetail, reviewer: "owner" | "owner_admin" = "owner_admin") {
  const root = run.tasks.find(task => task.eligibility === "eligible");
  expect(root).toBeDefined();
  const panel = humanPanel(page);
  await expect(panel.getByTestId("human-run-state")).toHaveText("Scheduling state: awaiting executor");
  await panel.getByText("Configure dispatch approval policy", { exact: true }).click();
  const form = panel.getByRole("form", { name: "Dispatch approval policy", exact: true });
  await form.getByRole("checkbox", { name: `Require approval for ${root!.definition.title}`, exact: true }).check();
  await form.getByRole("combobox", { name: "Review authority", exact: true }).selectOption(reviewer);
  await form.getByRole("button", { name: "Apply dispatch approval policy", exact: true }).click();
  await confirmHuman(page, "Apply dispatch approval policy", "approval-policy", run);
  const saved = await readHuman(page, run);
  expect(saved.run_id).toBe(run.id); expect(saved.snapshot_hash).toBe(run.snapshot_hash);
  expect(saved.policy?.reviewer_role).toBe(reviewer);
  expect(saved.task_gates.find(gate => gate.task_id === root!.id)?.required).toBe(true);
  return root!;
}

export async function requestSensitiveApproval(page: Page, run: RunDetail, taskId: string) {
  const row = humanPanel(page).locator(`[data-testid="task-approval-gate"][data-task-id="${taskId}"]`);
  await expect(row).toContainText(/Human dispatch approval required|Pending approval/);
  const request = row.getByRole("button", { name: /^Request approval for / });
  if (await request.count()) {
    const [response] = await Promise.all([
      page.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === `${humanBase(run)}/approvals`),
      request.click(),
    ]);
    expect(response.status()).toBe(200);
  }
  await expect(row).toContainText("Pending approval");
  const saved = await readHuman(page, run), approval = saved.task_gates.find(item => item.task_id === taskId)?.current_approval;
  expect(approval?.effective_status).toBe("pending");
  return approval!;
}

export async function approveSensitiveTask(page: Page, run: RunDetail, taskId: string) {
  const approval = await requestSensitiveApproval(page, run, taskId);
  const row = humanPanel(page).locator(`[data-testid="task-approval-gate"][data-task-id="${taskId}"]`);
  await row.getByRole("button", { name: "Approve dispatch", exact: true }).click();
  await confirmHuman(page, "Approve dispatch", `approvals/${approval.id}/decide`, run);
  await expect(row).toContainText("Dispatch approval: approved");
  const saved = await readHuman(page, run), approved = saved.task_gates.find(item => item.task_id === taskId)?.current_approval;
  expect(approved?.effective_status).toBe("approved");
  expect(approved?.snapshot_hash).toBe(run.snapshot_hash); expect(approved?.task_id).toBe(taskId);
  expect(approved?.decisions.some(decision => decision.decision === "approve" && decision.actor_id !== null)).toBe(true);
  return approved!;
}
