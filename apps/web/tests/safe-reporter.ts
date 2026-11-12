/** Public Reporter API; no raw list/JSON/HTML reporter receives credential-bearing errors. */
import type { FullConfig, FullResult, Reporter, Suite, TestCase, TestError, TestResult } from "@playwright/test/reporter";
import { mkdirSync } from "node:fs";
import { basename, dirname } from "node:path";
import { safeError, sanitizeDiagnostic, writeEvidence } from "./diagnostic-safety.mjs";

function safeTestError(error: TestError) {
  const locations = [...(error.stack ?? "").matchAll(/apps[\\/]web[\\/]([^\n:]+\.(?:tsx?|mjs)):(\d+):(\d+)/g)]
    .map(match => ({ file: match[1].replaceAll("\\", "/"), line: Number(match[2]), column: Number(match[3]) }))
    .filter(item => /^[a-z0-9_./[\]-]+\.(?:tsx?|mjs)$/i.test(item.file)).slice(0, 8);
  return { ...safeError(new Error(error.message ?? "test failure")), locations };
}

export default class SafeReporter implements Reporter {
  private config?: FullConfig;
  private suite?: Suite;
  private errors: ReturnType<typeof safeTestError>[] = [];
  private publicationFailed = false;
  private started = new Date();
  printsToStdio() { return true; }
  onBegin(config: FullConfig, suite: Suite) { this.config = config; this.suite = suite; this.started = new Date(); }
  onError(error: TestError) { const safe = safeTestError(error); this.errors.push(safe); process.stderr.write(JSON.stringify({ event: "browser_runner_error", ...safe }) + "\n"); }
  // Raw stdout/stderr may contain arbitrary user content or split credentials.
  // Publish safe per-test summaries only; subprocess journals have their own sanitizer.
  onStdOut() { /* Withheld by policy, not forwarded to a fallback reporter. */ }
  onStdErr() { /* Withheld by policy; actual errors/outcomes remain in results. */ }
  onTestEnd(test: TestCase, result: TestResult) {
    process.stdout.write(JSON.stringify({ event: "browser_test_result", title: sanitizeDiagnostic(test.title), project: sanitizeDiagnostic(test.parent.project()?.name), status: result.status, retry: result.retry, duration_ms: result.duration, ...(result.status !== "passed" ? { errors: result.errors.map(safeTestError) } : {}) }) + "\n");
  }
  async onEnd(result: FullResult): Promise<{ status: FullResult["status"] }> {
    try {
      if (!this.suite || !this.config) throw new Error("Reporter initialization missing");
      const tests = this.suite.allTests();
      const report = {
        diagnostic_policy: "credential-safe-projections-v1", publication_complete: true,
        config: { projects: this.config.projects.map(p => ({ name: p.name, retries: p.retries })) },
        stats: { startTime: this.started.toISOString(), duration: result.duration,
          expected: tests.filter(t => t.outcome() === "expected").length,
          unexpected: tests.filter(t => t.outcome() === "unexpected").length,
          flaky: tests.filter(t => t.outcome() === "flaky").length,
          skipped: tests.filter(t => t.outcome() === "skipped").length },
        errors: this.errors,
        suites: tests.map(test => ({ title: "", suites: [], specs: [{ file: basename(test.location.file), title: test.title,
          line: test.location.line, column: test.location.column, tests: [{ projectName: test.parent.project()?.name,
            expectedStatus: test.expectedStatus, status: test.outcome(), results: test.results.map(r => ({ status: r.status, retry: r.retry, duration: r.duration, startTime: r.startTime.toISOString(),
              errors: r.errors.map(safeTestError),
              attachments: r.attachments.map(() => ({ name: "withheld", contentType: "application/octet-stream", withheld: true })) })) }] }] })),
      };
      const path = process.env.PLAYWRIGHT_JSON_OUTPUT_NAME;
      if (path) { mkdirSync(dirname(path), { recursive: true }); writeEvidence(path, report); }
      process.stdout.write(JSON.stringify({ event: "browser_run_result", status: result.status, ...report.stats, diagnostic_policy: report.diagnostic_policy }) + "\n");
    } catch {
      this.publicationFailed = true;
      process.stderr.write("Safe browser report publication failed. No complete report was certified.\n");
    }
    return { status: this.publicationFailed ? "failed" : result.status };
  }
}
