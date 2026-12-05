/** CONTROLLED-SOURCE TESTING. Real auth/API/DB/scheduler/worker/Docker/QA/ZIP. Zero AI. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { signup, createWorkspace } from "../tests/helpers";
import { approveDraft, createProject, jsonGet, preflightProof, reloadProject, testCommand } from "../tests/architect-preflight";
import { architectBoundary } from "../tests/architect-boundary";
import { createRun, zeroGeneration } from "../tests/orchestration-setup";
import { evidencePath } from "../tests/evidence";
import { writeEvidence } from "../tests/diagnostic-safety.mjs";
import type { User } from "../src/lib/api";
import type { DeliveryRecord } from "../src/lib/delivery";

const task = JSON.parse(readFileSync("../api/tests/fixtures/csv-summary.json", "utf8"));

test("controlled CSV delivery keeps source execution QA download and reload distinct", async ({ page, context }) => {
  testCommand("scripts.prepare_tests");
  const boundary = await architectBoundary(context);
  await signup(page, `csv-evidence-${Date.now()}@example.com`);
  await createWorkspace(page, "Controlled CSV delivery evidence");
  const project = await createProject(page, task.requirements);
  const user = await jsonGet<User>(page, "/api/v1/auth/me");
  const plan = JSON.parse(testCommand("tests.csv_delivery_fixture", "plan", "--project", project.id, "--actor", user.id));
  const approved = await approveDraft(page, project, user, plan.id, preflightProof());
  const architecture = JSON.parse(testCommand("tests.csv_delivery_fixture", "architecture", "--project", project.id, "--actor", user.id));
  await reloadProject(page, project);
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Architecture", exact: true }).click();
  const architect = page.getByRole("region", { name: "Architecture workspace", exact: true });
  await architect.getByRole("button", { name: "Review architecture approval", exact: true }).click();
  await architect.getByRole("button", { name: "Confirm architecture approval", exact: true }).click();
  await expect(architect.getByTestId("architecture-state")).toHaveText("approved");
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  const run = await createRun(page, project.id);
  expect(run.tasks).toHaveLength(1);
  expect(run.tasks[0].definition.description).toBe(task.requirements);
  const panel = page.getByRole("region", { name: "Build a CLI artifact", exact: true });
  await expect(panel.getByLabel("Compatible eligible task")).toBeEnabled();
  await panel.getByLabel("Compatible eligible task").selectOption(run.tasks[0].id);
  for (const [i, check] of task.checks.entries()) {
    if (i) await panel.getByRole("button", { name: "Add check", exact: true }).click();
    const field = panel.getByRole("group", { name: `Selected check ${i + 1}`, exact: true });
    await field.getByLabel("Name", { exact: true }).fill(check.name);
    await field.getByLabel("Standard input", { exact: true }).fill(check.stdin);
    await field.getByLabel("Expected standard output", { exact: true }).fill(check.stdout);
    await field.getByLabel("Expected exit code", { exact: true }).fill(String(check.exit_code));
  }
  await panel.getByRole("checkbox").check();
  await panel.getByRole("button", { name: "Approve one delivery attempt", exact: true }).click();
  await expect(panel).toContainText("Approved · awaiting execution worker");
  const base = `/api/v1/projects/${project.id}/orchestration-runs/${run.id}/deliveries`;
  const spec = (await jsonGet<{items: DeliveryRecord[]}>(page, base)).items[0];
  expect(spec.contract.checks).toEqual(task.checks);
  const result = JSON.parse(testCommand("tests.delivery_browser_worker", "--spec", spec.id, "--csv"));
  expect(result).toMatchObject({ state: "checks_passed", input_class: "controlled_test_code", model_requests: 0 });
  expect(result.sql.qa.results).toHaveLength(5);
  expect(result.sql.task_execution_status).toBe("awaiting_executor");
  expect(result.sql.source_origin).toBe("controlled_source");
  await panel.getByRole("button", { name: "Check delivery status", exact: true }).click();
  await expect(panel).toContainText("Verified and deliverable · approved examples only");
  await expect(panel).toContainText("CONTROLLED-SOURCE TESTING");
  await expect(panel.getByLabel("Persisted delivery facts")).toContainText("Execution finished: Observed");
  const beforeDownload = (await jsonGet<{items: DeliveryRecord[]}>(page, base)).items[0];
  expect(beforeDownload.attempt!.facts.download_verified).toBe(false);
  const [download] = await Promise.all([
    page.waitForEvent("download"), panel.getByRole("button", { name: "Download untrusted source ZIP", exact: true }).click(),
  ]);
  await download.saveAs(evidencePath("controlled-csv-not-ai-generated.zip"));
  expect(createHash("sha256").update(readFileSync(evidencePath("controlled-csv-not-ai-generated.zip"))).digest("hex")).toBe(beforeDownload.attempt!.artifact_sha256);
  await expect(panel).toContainText("Delivered · authenticated browser reported a checksum-verified download");
  await reloadProject(page, project);
  await page.getByRole("navigation", { name: "Project planning views" }).getByRole("button", { name: "Execution Plan", exact: true }).click();
  await expect(panel).toContainText("Delivered · authenticated browser reported a checksum-verified download");
  const reloaded = (await jsonGet<{items: DeliveryRecord[]}>(page, base)).items[0];
  const independent = JSON.parse(testCommand("tests.delivery_browser_worker", "--spec", spec.id, "--audit-only"));
  expect(independent.read_only).toBe(true);
  expect(independent.sql.source_hashes).toEqual(reloaded.attempt!.source!.hashes);
  expect(independent.sql.artifact_sha256).toBe(reloaded.attempt!.artifact_sha256);
  expect(independent.sql.events.at(-1).kind).toBe("download_verified");
  expect(independent.sql.qa.all_checks_passed).toBe(true);

  // Explicit malformed-read fault; no hardcoded response participates in the delivery flow above.
  let badReads = 0;
  const corrupt = async (route: import("@playwright/test").Route) => {
    if (route.request().method() !== "GET") return route.continue();
    badReads++;
    const response = await route.fetch({ maxRetries: 0 });
    const payload = await response.json();
    delete payload.items[0].attempt.facts;
    await route.fulfill({ response, json: payload });
  };
  await page.route(`**${base}`, corrupt);
  await panel.getByRole("button", { name: "Check delivery status", exact: true }).click();
  await expect(panel.getByRole("alert")).toContainText("missing or incomplete");
  await expect(panel.getByRole("button", { name: "Download untrusted source ZIP", exact: true })).toHaveCount(0);
  expect(badReads).toBe(1);
  await page.unroute(`**${base}`, corrupt);
  await panel.getByRole("button", { name: "Check delivery status", exact: true }).click();
  await expect(panel).toContainText("Delivered · authenticated browser reported a checksum-verified download");
  expect(badReads).toBe(1);

  const outsider = await context.browser()!.newContext();
  const outsidePage = await outsider.newPage();
  await signup(outsidePage, `csv-outsider-${Date.now()}@example.com`);
  expect((await outsidePage.request.get(base, { maxRetries: 0 })).status()).toBe(404);
  expect((await outsidePage.request.get(`/api/v1/projects/${project.id}/delivery-artifacts/${reloaded.attempt!.artifact_id}`, { maxRetries: 0 })).status()).toBe(404);
  await outsider.close();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const guard = await zeroGeneration(page, boundary.budget);
  writeEvidence(evidencePath("controlled-csv-proof.json"), { input_class: "CONTROLLED-SOURCE TESTING", model_requests: 0, project_id: project.id, user_id: user.id, approved_prd_id: approved.id, architecture_id: architecture.id, run_id: run.id, spec, reloaded, worker: result, independent_sql: independent.sql, browser_download_sha256_verified: true, reloaded_successfully: true, incomplete_read_rejected: true, explicit_recovery_succeeded: true, workspace_denial: true, generation_guard: guard, task_verified_complete: false });
});
