/** Actual bounded native processes. No model/executor and no synthetic process receipts. */
import { expect, test, type Page } from "@playwright/test";
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { existsSync, mkdtempSync, readFileSync, rmdirSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { evidencePath } from "./evidence";
import { jsonGet, testCommand } from "./architect-preflight";
import type { RunDetail } from "../src/lib/orchestration";
import type { SchedulerState } from "../src/components/scheduler-status";
import { redactText, writeEvidence } from "./diagnostic-safety.mjs";

export type ProcessReceipt = { receipt_id: string; name: string; argv: string[]; pid: number; exit_code: number | null; signal: string | null; expected_termination: boolean; started_at: string; completed_at: string };
export function startProtocol(name: string, module: string, args: string[] = [], terminate = false) {
  const python = resolve("../api/.venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  const argv = [python, "-m", module, ...args];
  const started = new Date().toISOString();
  const child = spawn(python, argv.slice(1), { cwd: resolve("../api"), windowsHide: true, stdio: ["ignore", "pipe", "pipe"], env: {
    ...process.env, DATABASE_URL: "postgresql+psycopg://orba_test:orba_test_local@127.0.0.1:54330/orba_test",
    TEST_DATABASE_URL: "postgresql+psycopg://orba_test:orba_test_local@127.0.0.1:54330/orba_test",
    ORBA_PM_API_KEY: "", GEMINI_API_KEY: "", ORBA_PM_MODEL: "", ORBA_ARCHITECT_API_KEY: "", ORBA_ARCHITECT_MODEL: "", PYTHONIOENCODING: "utf-8",
  } });
  let output = "", errors = "";
  let capturedBytes = 0, overflow = false;
  child.stdout.setEncoding("utf8"); child.stderr.setEncoding("utf8");
  const capture = (value: string, stderr: boolean) => {
    capturedBytes += Buffer.byteLength(value, "utf8");
    if (capturedBytes > 4 * 1024 * 1024) { overflow = true; child.kill(); return; }
    if (stderr) errors += value; else output += value;
  };
  child.stdout.on("data", value => capture(value, false));
  child.stderr.on("data", value => capture(value, true));
  const completed = new Promise<{ receipt: ProcessReceipt; output: string }>((accept, reject) => {
    const deadline = setTimeout(() => { child.kill(); reject(new Error(`Bounded protocol process ${name} exceeded its60s deadline`)); }, 60000);
    child.once("error", error => { clearTimeout(deadline); reject(error); });
    child.once("close", (code, signal) => {
      clearTimeout(deadline);
      const receipt: ProcessReceipt = { receipt_id: randomUUID(), name, argv, pid: child.pid ?? 0, exit_code: code, signal, expected_termination: terminate, started_at: started, completed_at: new Date().toISOString() };
      writeEvidence(evidencePath(`${receipt.receipt_id}-process.json`), receipt);
      writeFileSync(evidencePath(`${receipt.receipt_id}-process.log`), overflow ? "[protocol diagnostics withheld: output size limit]\n" : redactText(output+errors), { flag: "wx" });
      if (overflow) reject(new Error(`Protocol process ${name} exceeded its4MiB output limit; no result was accepted`));
      else if (!terminate && code !== 0) reject(new Error(`Protocol process ${name} exited ${code}; see its sanitized receipt/log`));
      else accept({ receipt, output });
    });
  });
  return { child, completed };
}
export async function protocol(name: string, module: string, ...args: string[]) { return startProtocol(name, module, args).completed; }
const ownedWorkers: { worker_id: string; credential: string; state: string }[] = [];
test.afterEach(async () => {
  // Proofs describe the preceding observation interval. Teardown is a separate
  // chronological operation and NEVER rewrites their API/SQL snapshots.
  for (const worker of ownedWorkers.splice(0)) {
    const revoked = await protocol("test-owned-worker-revoke", "scripts.worker_admin", "revoke", "--worker", worker.worker_id);
    for (const path of [worker.credential, worker.state]) if (existsSync(path)) unlinkSync(path);
    rmdirSync(resolve(worker.credential, "..")); // This exact, newly owned directory only; never recursive.
    writeEvidence(evidencePath(`${randomUUID()}-credential-teardown.json`), { phase: "after_test_proof", worker_id: worker.worker_id, revoked_at: revoked.receipt.completed_at, revocation_receipt_id: revoked.receipt.receipt_id, revocation_exit: revoked.receipt.exit_code, owned_files_removed: true, execution_performed: false });
  }
});
export function privateWorkerFiles() {
  const dir = mkdtempSync(join(tmpdir(), "orba-protocol-"));
  return { credential: join(dir, "worker.credential"), state: join(dir, "claim-state.json") };
}
export async function provisionWorker(name: string, workspace: string, project?: string) {
  const files = privateWorkerFiles();
  const result = await protocol(name, "scripts.worker_admin", "provision", "--workspace", workspace, ...(project ? ["--project", project] : []), "--name", "Local protocol verifier", "--capability", "backend", "--credential-file", files.credential);
  const worker = { ...files, receipt: result.receipt, worker_id: JSON.parse(result.output.trim()).worker_id as string };
  ownedWorkers.push(worker);
  return worker;
}
export const workerArgs = (files: { credential: string; state: string }, run: string) => ["--api-url", "http://127.0.0.1:8001", "--credential-file", files.credential, "--state-file", files.state, "--run", run, "--cycles", "1"];
export const workerHeaders = (credential: string) => ({ Authorization: `Bearer ${readFileSync(credential, "ascii").trim()}` });
export const sqlScheduler = (run: string) => JSON.parse(testCommand("scripts.inspect_scheduler", "--run", run));
export const schedulerState = (page: Page, run: RunDetail) => jsonGet<SchedulerState>(page, `/api/v1/projects/${run.project_id}/orchestration-runs/${run.id}/scheduler`);
export async function expectScheduling(page: Page, run: RunDetail, text: string) {
  const panel = page.getByRole("region", { name: "Scheduling and handoffs", exact: true });
  await panel.getByRole("button", { name: "Refresh scheduling state", exact: true }).click();
  await expect(panel).toContainText(text);
  await expect(panel.getByTestId("dispatch-task")).toHaveCount(run.tasks.length);
  return panel;
}
