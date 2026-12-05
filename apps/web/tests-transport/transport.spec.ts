/** Real auth/UI/API/PostgreSQL. Faults are controlled, not real provider evidence. */
import { expect, test, type Page, type BrowserContext } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { architectBoundary } from "../tests/architect-boundary";
import { approveDraft, expectPlan, expectProject, jsonGet, preflightProof, prepareDraft, reloadProject, sqlSource, testCommand } from "../tests/architect-preflight";
import { post, zeroGeneration } from "../tests/orchestration-setup";
import { evidencePath } from "../tests/evidence";
import { writeEvidence } from "../tests/diagnostic-safety.mjs";
import type { Plan } from "../src/lib/pm";

async function setup(page: Page, context: BrowserContext) {
  testCommand("scripts.prepare_tests");
  const boundary = await architectBoundary(context), proof = preflightProof();
  const source = await prepareDraft(page, proof);
  const path = `/api/v1/projects/${source.project.id}/pm-plans/${source.authored.plan_id}`;
  const draft = await jsonGet<Plan>(page, path);
  await reloadProject(page, source.project); await expectPlan(page, draft);
  return { ...source, path, draft, proof, boundary };
}
async function fault(page: Page, path: string, mode: string) {
  const response = await page.request.post("http://127.0.0.1:8001/__test/transport", { data: { path, mode }, maxRetries: 0 });
  expect(response.status()).toBe(200);
}
const state = (page: Page) => jsonGet<{ observed: number; mutations: number }>(page, "http://127.0.0.1:8001/__test/transport");
test.afterEach(async ({ page }) => { await page.request.post("http://127.0.0.1:8001/__test/transport/release", { maxRetries: 0 }); });

test("independent saved PRD read recovery preserves identity and exact approval", async ({ page, context }) => {
  const { project, user, authored, draft, proof, path, boundary } = await setup(page, context);
  await fault(page, path, "http503");
  await reloadProject(page, project);
  const panel = page.getByRole("region", { name: "Product Plan", exact: true });
  await expect(panel.getByRole("alert")).toContainText("read failure");
  await expect(panel.getByTestId("saved-product-plan")).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Approve plan", exact: true })).toHaveCount(0);
  const failed = await state(page);
  expect(failed.mutations).toBe(0);
  const sqlBefore = sqlSource(project, draft.id, user.id);
  expect(sqlBefore).toMatchObject({ state: "draft", plan_id: draft.id, version: draft.version, revision: draft.revision });
  // Restore only the test transport. No application recovery occurs until the click.
  await fault(page, path, "none");
  await expect(panel.getByRole("alert")).toBeVisible();
  await panel.getByRole("button", { name: "Check status", exact: true }).click();
  await expectPlan(page, draft);
  await expectProject(page, project);
  const approved = await approveDraft(page, project, user, authored.plan_id, proof);
  const sqlAfter = sqlSource(project, approved.id, user.id);
  expect(sqlAfter).toMatchObject({ state: "approved", approved_by: user.id, content_hash: approved.content_hash, version: draft.version, revision: draft.revision });
  await reloadProject(page, project); await expectPlan(page, approved);
  const generation = await zeroGeneration(page, boundary.budget);
  writeEvidence(evidencePath(`transport-independent-${test.info().project.name}.json`), { execution_class: "real_local_transport_recovery_with_controlled_fault", project_id: project.id, workspace_id: project.workspace_id, actor_id: user.id, source_plan_id: approved.id, version: approved.version, revision: approved.revision, failed_read: failed, sql_before: sqlBefore, sql_after: sqlAfter, source_hash: approved.content_hash, explicit_recovery: true, automatic_retries: 0, generation, model_requests: 0 });
});

for (const mode of ["truncated", "invalid_json", "http503"]) {
  test(`controlled ${mode} PRD failure stops API setup without approval or pause`, async ({ page, context }) => {
    const { project, user, draft, path, boundary } = await setup(page, context);
    await fault(page, path, mode);
    await expect(jsonGet(page, path)).rejects.toThrow(/Preflight stopped/);
    const observed = await state(page);
    expect(observed.observed).toBe(1); expect(observed.mutations).toBe(0);
    expect(sqlSource(project, draft.id, user.id)).toMatchObject({ state: "draft", approved_by: null, content_hash: draft.content_hash });
    await zeroGeneration(page, boundary.budget);
  });
}

test("explicit failed refresh retains brief and draft revision", async ({ page, context }) => {
  const { draft, path, boundary } = await setup(page, context);
  const panel = page.getByRole("region", { name: "Product Plan", exact: true });
  await panel.getByRole("button", { name: "Edit draft", exact: true }).click();
  const summary = panel.getByLabel("Summary", { exact: true });
  await summary.fill("Unsaved transport recovery draft");
  // The existing generator stays editable local state; it is never auto-submitted.
  await panel.locator("details.pm-generator > summary").click();
  const brief = panel.getByLabel("Product brief", { exact: true });
  await brief.fill("My brief survives a failed saved-plan read.");
  await fault(page, path, "http503");
  await panel.getByRole("button", { name: "Check status", exact: true }).click();
  await expect(panel.getByRole("alert")).toBeVisible();
  await expect(summary).toHaveValue("Unsaved transport recovery draft");
  await expect(brief).toHaveValue("My brief survives a failed saved-plan read.");
  await expect(panel.getByTestId("saved-product-plan")).toHaveAttribute("data-revision", String(draft.revision));
  await fault(page, path, "none");
  await panel.getByRole("button", { name: "Check status", exact: true }).click();
  await expect(panel.getByRole("status").filter({ hasText: "Status refreshed" })).toBeVisible();
  await expect(summary).toHaveValue("Unsaved transport recovery draft");
  await expect(brief).toHaveValue("My brief survives a failed saved-plan read.");
  await zeroGeneration(page, boundary.budget);
});

test("slow successful PRD read keeps restored project and workspace identity", async ({ page, context }) => {
  const { project, draft, path } = await setup(page, context);
  await fault(page, path, "delay");
  await page.reload(); await expectProject(page, project);
  await expect.poll(async () => (await state(page)).observed).toBeGreaterThan(0);
  await expect(page.getByRole("status").filter({ hasText: "Loading saved plans" })).toBeVisible();
  await page.request.post("http://127.0.0.1:8001/__test/transport/release", { maxRetries: 0 });
  await expectPlan(page, draft); await expectProject(page, project);
});

test("browser connection interruption recovers only after explicit Check status", async ({ page, context }) => {
  const { project, draft, path, boundary } = await setup(page, context);
  let intercepted = 0;
  await page.route(`**${path}`, async route => { intercepted++; await route.fetch({ maxRetries: 0 }); await route.abort("connectionfailed"); });
  await reloadProject(page, project);
  const panel = page.getByRole("region", { name: "Product Plan", exact: true });
  await expect(panel.getByRole("alert")).toContainText("could not be loaded");
  expect(intercepted).toBeGreaterThan(0);
  await page.unroute(`**${path}`);
  await expect(panel.getByRole("alert")).toBeVisible();
  await panel.getByRole("button", { name: "Check status", exact: true }).click();
  await expectPlan(page, draft); await expectProject(page, project);
  await zeroGeneration(page, boundary.budget);
});

test("a late PRD response cannot substitute a different project's details", async ({ page, context }) => {
  const { project, path, draft, boundary } = await setup(page, context);
  await fault(page, path, "delay");
  await page.reload(); await expectProject(page, project);
  await expect.poll(async () => (await state(page)).observed).toBeGreaterThan(0);
  const created = await post(page, "/api/v1/projects", { title: "Separate transport project", description: "Independent source identity", workspace_id: project.workspace_id });
  expect(created.status()).toBe(201);
  const next = await created.json();
  await page.goto(`/projects/${next.id}`); await expectProject(page, next);
  await page.request.post("http://127.0.0.1:8001/__test/transport/release", { maxRetries: 0 });
  await expect(page.getByRole("heading", { name: "Your requirements start here", exact: true })).toBeVisible();
  await expect(page.locator(`[data-plan-id="${draft.id}"]`)).toHaveCount(0);
  await expectProject(page, next); await zeroGeneration(page, boundary.budget);
});

test("expired authentication cannot fabricate a saved PRD approval", async ({ page, context }) => {
  const { project, user, draft, path } = await setup(page, context);
  expect(Number(testCommand("scripts.expire_transport_test_session", "--actor", user.id).trim())).toBeGreaterThan(0);
  const denied = await page.request.get(path, { maxRetries: 0, headers: { "x-orba-request-id": randomUUID() } });
  expect(denied.status()).toBe(401);
  expect(sqlSource(project, draft.id, user.id)).toMatchObject({ state: "draft", approved_by: null });
  await page.goto(`/projects/${project.id}`);
  await expect(page.getByTestId("saved-product-plan")).toHaveCount(0);
});
