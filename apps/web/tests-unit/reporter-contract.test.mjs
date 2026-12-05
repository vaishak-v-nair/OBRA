/** Real child exits + actual production report reader, no application browser/DB. */
import test from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { writeEvidence, sanitizeDiagnostic } from "../tests/diagnostic-safety.mjs";

const web = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const python = resolve(web, "../api/.venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const cli = resolve(web, "node_modules/@playwright/test/cli.js");
function readReport(path) {
  return spawnSync(python, ["-c", "import sys;from pathlib import Path;from scripts.verification import playwright_report;playwright_report(Path(sys.argv[1]))", path], { cwd: resolve(web, "../api"), encoding: "utf8", timeout: 15000, windowsHide: true });
}
for (const scenario of ["pass", "fail", "skip", "publication-error", "unsafe-identity"]) {
  test(`real ${scenario} child preserves status and gate semantics without publishing credentials`, () => {
    const owned = mkdtempSync(join(tmpdir(), "orba-reporter-contract-"));
    const dir = process.env.ORBA_TEST_EVIDENCE_DIR ? join(process.env.ORBA_TEST_EVIDENCE_DIR, `reporter-${scenario}-${randomUUID()}`) : join(owned, "published");
    mkdirSync(dir, { recursive: true });
    const report = join(dir, "report.json"), canary = randomUUID().replaceAll("-", "");
    const child = spawnSync(process.execPath, [cli, "test", "--config", "playwright.reporter-test.config.ts"], {
      cwd: web, encoding: "utf8", timeout: 30000, windowsHide: true,
      env: { ...process.env, ORBA_REPORTER_SCENARIO: scenario, ORBA_REPORTER_SYNTHETIC_CANARY: canary,
        ORBA_REPORTER_PRIVATE_OUTPUT: join(owned, "private-output"), PLAYWRIGHT_JSON_OUTPUT_NAME: scenario === "publication-error" ? dir : report },
    });
    try {
      if ((child.stdout + child.stderr).includes(canary)) throw new Error("Synthetic credential escaped reporter stdio");
      for (const file of readdirSync(dir)) if (readFileSync(join(dir, file), "utf8").includes(canary)) throw new Error("Synthetic credential escaped published artifact");
      // Preserve genuine development failures too, before any assertion can abort.
      writeFileSync(join(dir, "child.log"), JSON.stringify({ stdout: sanitizeDiagnostic(child.stdout), stderr: sanitizeDiagnostic(child.stderr) }), { flag: "wx" });
      writeEvidence(join(dir, "native.json"), { scenario, child_exit: child.status, signal: child.signal, publication_scanned: true });
      assert.equal(child.error, undefined);
      assert.equal(child.status, ["fail", "publication-error", "unsafe-identity"].includes(scenario) ? 1 : 0);
      const reader = readReport(report);
      assert.equal(reader.status, scenario === "pass" ? 0 : 1);
      if (!["publication-error", "unsafe-identity"].includes(scenario)) {
        const parsed = JSON.parse(readFileSync(report, "utf8"));
        assert.equal(parsed.publication_complete, true);
        assert.equal(parsed.suites[0].specs[0].file, "failure.spec.ts");
        assert.equal(parsed.suites[0].specs[0].tests[0].results[0].retry, 0);
        if (scenario === "fail") assert.equal(parsed.stats.unexpected, 1);
      } else assert.equal(readdirSync(dir).includes("report.json"), false, "Rejected publication created a report.");
      // Record only already-scanned safe text and actual child/reader exits.
      writeEvidence(join(dir, "contract.json"), { execution_class: "synthetic_reporter_contract", scenario, child_exit: child.status, reader_exit: reader.status, browser_created: false, model_requests: 0, canary_absent: true });
    } finally {
      const absolute = resolve(owned);
      if (!absolute.startsWith(resolve(tmpdir()) + (process.platform === "win32" ? "\\" : "/")) || !absolute.includes("orba-reporter-contract-")) throw new Error("Unsafe synthetic-output cleanup target");
      rmSync(absolute, { recursive: true }); // Only this newly created, checked private fixture directory.
    }
  });
}
