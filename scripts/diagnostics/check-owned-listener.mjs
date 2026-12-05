/** Exactly one isolated owned loopback listener. No HTTP or ORBA service is started. */
import net from "node:net";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { once } from "node:events";
import { fileURLToPath } from "node:url";
import { parseEvidenceJSON } from "../../apps/web/tests/strict-json.mjs";
import { writeEvidence } from "../../apps/web/tests/diagnostic-safety.mjs";
import { validateListenerSnapshot } from "./listener-schema.mjs";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

if (process.argv.length !== 3) throw new Error("One new output path required.");
const server = net.createServer(socket => socket.destroy());
let result, port;
try {
  server.listen({ host: "127.0.0.1", port: 0, exclusive: true });
  await once(server, "listening");
  port = server.address().port;
  const { stdout } = await promisify(execFile)("C:\\Program Files\\PowerShell\\7\\pwsh.exe", ["-NoProfile", "-NonInteractive", "-File", fileURLToPath(new URL("collect-listeners.ps1", import.meta.url)), "-Ports", String(port)], { timeout: 30000, maxBuffer: 65536, windowsHide: true, encoding: "utf8" });
  const observed = validateListenerSnapshot(parseEvidenceJSON(stdout.trim()).value);
  const matches = observed.listeners.filter(row => row.port === port && row.owner.attribution_state === "confirmed");
  if (matches.some(row => row.owner.pid !== process.pid)) throw new Error("Owned listener attribution contradicted real process identity.");
  const confirmed = matches.some(row => row.owner.pid === process.pid && row.owner.independent_process_confirmed === true);
  const code_hashes = Object.fromEntries(["check-owned-listener.mjs", "listener-observation.ps1", "collect-listeners.ps1", "listener-schema.mjs"].map(name => [name, createHash("sha256").update(readFileSync(new URL(name, import.meta.url))).digest("hex")]));
  result = { schema_version: 1, test_class: "known_owned_loopback_listener", at: new Date().toISOString(), test_pid: process.pid, port, bound_address: "127.0.0.1", listeners_started: 1, code_hashes,
    owner_confirmed: confirmed, result: confirmed ? "PASS" : "LIMITATION", limitation: confirmed ? null : "Platform did not provide independently confirmed ownership; no PID was invented.", observation: observed };
} catch {
  result = { schema_version: 1, test_class: "known_owned_loopback_listener", at: new Date().toISOString(), test_pid: process.pid, port: port ?? null, listeners_started: 1, result: "FAIL", error_category: "owned_listener_validation_failed" };
  process.exitCode = 1;
} finally {
  if (server.listening) await new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
  if (result) { result.listener_closed = !server.listening; writeEvidence(process.argv[2], result); }
}
console.log(JSON.stringify({ result: result.result, owner_confirmed: result.owner_confirmed ?? false, listener_closed: result.listener_closed, listeners_started: 1 }));
