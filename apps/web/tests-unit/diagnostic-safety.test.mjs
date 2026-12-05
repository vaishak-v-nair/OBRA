/** Pure synthetic canaries; failures never print their values. */
import test from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { mkdtempSync, readFileSync, rmdirSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { redactText, sanitizeDiagnostic, safeError, safeRoute, assertSafeEvidence, publishEvidenceFile } from "../tests/diagnostic-safety.mjs";

function absent(canary, value) { if (JSON.stringify(value).includes(canary)) throw new Error("Synthetic credential escaped redaction"); }
for (const field of ["Cookie", "Set-Cookie", "Authorization", "X-CSRF-Token", "password", "api_key", "session_token", "worker_credential", "invitation_token"]) {
  test(`nested protected ${field} is redacted without suppressing failure`, () => {
    const canary = randomUUID();
    const value = sanitizeDiagnostic({ status: "failed", nested: [{ [field]: canary }], exit_code: 1 });
    absent(canary, value); assert.equal(value.status, "failed"); assert.equal(value.exit_code, 1);
    assert.throws(() => assertSafeEvidence({ [field]: canary }), /protected credential field/);
  });
}
test("raw exception call logs are projected, not published", () => {
  const canary = randomUUID(), error = new Error(`ECONNRESET Cookie: ${canary}`);
  const value = safeError(error); absent(canary, value); assert.equal(value.category, "connection_reset");
  assert.match(value.message, /failed/);
});
test("safe routes remove invitation/query tokens", () => {
  const canary = randomUUID(); absent(canary, safeRoute(`http://user:${canary}@localhost/invitations/${canary}?token=${canary}`));
});
test("source hashes, fence epochs, task keys and human decisions remain exact", () => {
  const proof = { id: randomUUID(), snapshot_hash: "a".repeat(64), task_key: "backend", fence_epoch: 3, risk_acknowledged: false, decisions: [] };
  const before = JSON.stringify(proof); assertSafeEvidence(proof); assert.equal(JSON.stringify(proof), before);
  assert.deepEqual(sanitizeDiagnostic(proof), proof);
});
test("cyclic diagnostics, getters and unsupported values cannot expose content", () => {
  const value = {}; value.cycle = value;
  Object.defineProperty(value, "raw", { enumerable: true, get() { throw new Error("must not execute"); } });
  const result = JSON.stringify(sanitizeDiagnostic(value)); assert.match(result, /getter withheld/); assert.match(result, /circular/);
});
test("supported worker and API credential forms in free text are removed", () => {
  const canary = `orba_wkr_${randomUUID()}.` + randomUUID().replaceAll("-", "").repeat(2);
  absent(canary, redactText(canary));
});
test("oversize diagnostic is withheld and remains structurally valid", () => {
  const result = sanitizeDiagnostic({ message: "x".repeat(70000), status: 503 });
  assert.match(result.message, /withheld/); assert.equal(JSON.parse(JSON.stringify(result)).status, 503);
});
test("a protected value echoed in another nested field is also removed", () => {
  const canary = randomUUID();
  absent(canary, sanitizeDiagnostic({ nested: { session_token: canary }, message: `echo ${canary}`, details: [canary] }));
});
test("an existing immutable artifact cannot be replaced even with an override flag", () => {
  const dir = mkdtempSync(join(tmpdir(), "orba-immutable-test-")), file = join(dir, "history.json");
  writeFileSync(file, '{"result":"FAIL"}\r\n');
  try {
    const before = readFileSync(file);
    assert.throws(() => publishEvidenceFile(file, '{"result":"PASS"}', { flag: "w" }), { code: "EEXIST" });
    assert.deepEqual(readFileSync(file), before);
  } finally { unlinkSync(file); rmdirSync(dir); }
});
