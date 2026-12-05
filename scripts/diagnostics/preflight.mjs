/** Non-browser validation only. Never invokes a test runner, listener or app factory. */
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { resolve, join } from "node:path";
import { existsSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { contract, makeObservation, validateObservation, boundarySummary, createObservationWriter, parseFailureLine } from "../../apps/web/tests/observation.mjs";
import { observationConfig } from "../../apps/web/tests/observation-config.mjs";
import { writeEvidence } from "../../apps/web/tests/diagnostic-safety.mjs";
import { parseEvidenceJSON } from "../../apps/web/tests/strict-json.mjs";
import { validateListenerSnapshot } from "./listener-schema.mjs";
import { randomUUID } from "node:crypto";
import { Script } from "node:vm";

const root = resolve(fileURLToPath(new URL("../..", import.meta.url))), api = join(root, "apps/api"), web = join(root, "apps/web");
const python = join(api, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const require = createRequire(join(web, "package.json"));
const checks = [], assertCheck = (condition, code) => { if (!condition) throw new Error(`Instrumentation preflight rejected (${code}).`); checks.push(code); };
if (process.argv.length !== 4) throw new Error("Existing owned-listener receipt and new output file required.");
const output = resolve(process.argv[3]);
let result;
try {
  assertCheck(!process.env.ORBA_OBSERVATION_DIR && !process.env.ORBA_C10_MODE && !process.env.ORBA_C10_ACTIVE, "no_active_preload_or_service_context");
  for (const module of ["@playwright/test", "typescript", "next"]) assertCheck(existsSync(require.resolve(module)), `node_module_${module.replaceAll(/[^a-z]/g, "_")}`);
  const imported = await import(new URL("../../apps/web/tests/node-observer.mjs", import.meta.url));
  assertCheck(typeof imported.install === "function", "node_observer_import_without_activation");
  const code = "import json,sys,importlib.util,pathlib;import scripts.observation as o;import tests.observed_no_generation_app as w;print(json.dumps({'contract':o.CONTRACT,'python':sys.executable,'cwd':str(pathlib.Path.cwd()),'observer':o.__file__,'factory_wrapper':w.__file__,'application_not_imported':'orba.main' not in sys.modules,'uvicorn_available':importlib.util.find_spec('uvicorn') is not None}))";
  const py = parseEvidenceJSON(execFileSync(python, ["-B", "-c", code], { cwd: api, encoding: "utf8", timeout: 15000, windowsHide: true, env: { ...process.env, PYTHONPATH: api } }).trim()).value;
  assertCheck(resolve(py.python) === resolve(python) && resolve(py.cwd) === resolve(api), "python_environment_and_api_cwd");
  assertCheck(resolve(py.observer) === resolve(api, "scripts/observation.py") && resolve(py.factory_wrapper) === resolve(api, "tests/observed_no_generation_app.py"), "python_observer_import_roots");
  assertCheck(py.application_not_imported === true && py.uvicorn_available === true, "no_application_start_required_dependency_available");
  assertCheck(JSON.stringify(py.contract) === JSON.stringify(contract), "python_node_contract_identity");
  const id = randomUUID(), record = makeObservation("node_api_client", "api_client_invoked", { request_id: id });
  validateObservation(record);
  const validation = "import json,sys;from scripts.observation import validate_observation;validate_observation(json.load(sys.stdin));print('valid')";
  assertCheck(execFileSync(python, ["-B", "-c", validation], { cwd: api, input: JSON.stringify(record), encoding: "utf8", timeout: 15000, windowsHide: true, env: { ...process.env, PYTHONPATH: api } }).trim() === "valid", "node_producer_python_consumer");
  assertCheck(boundarySummary([record], id).boundaries.fastapi_asgi === "not_observed", "missing_boundary_remains_unknown");
  const configured = observationConfig({ workers: 1, retries: 0, webServer: [{ reuseExistingServer: false }, { reuseExistingServer: false }] }, resolve(output, ".."));
  assertCheck(configured.webServer[0].cwd === api && configured.webServer[1].cwd === web && configured.webServer.every(s => s.reuseExistingServer === false), "explicit_service_directories_and_ownership");
  const ts = require("typescript");
  for (const name of ["playwright.observation.config.ts", "tests/observed-reporter.ts", "tests/architect-preflight.ts", "tests/human-controls-setup.ts"]) {
    const compiled = ts.transpileModule(readFileSync(join(web, name), "utf8"), { fileName: name, reportDiagnostics: true, compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } });
    assertCheck(!compiled.diagnostics.some(d => d.category === ts.DiagnosticCategory.Error), `syntax_${name.replaceAll(/[^a-z]/g, "_")}`);
  }
  // Evaluate only the three actual configuration modules, in memory with an exact
  // import allowlist. No Playwright CLI/test collection/global setup is invoked.
  const allowed = new Set(["playwright.observation.config.ts", "playwright.human-controls.config.ts", "tests/no-generation-config.ts"]);
  function loadConfiguration(name) {
    if (!allowed.has(name)) throw new Error("Unapproved configuration import.");
    const source = ts.transpileModule(readFileSync(join(web, name), "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText;
    const module = { exports: {} };
    const localRequire = specifier => {
      if (specifier === "@playwright/test") return require(specifier); // metadata/defineConfig only
      if (specifier === "./tests/observation-config.mjs") return { observationConfig };
      if (specifier === "./playwright.human-controls.config") return loadConfiguration("playwright.human-controls.config.ts");
      if (specifier === "./tests/no-generation-config") return loadConfiguration("tests/no-generation-config.ts");
      throw new Error("Unapproved configuration dependency.");
    };
    new Script(source, { filename: name }).runInNewContext({ module, exports: module.exports, require: localRequire, process: { env: { ORBA_OBSERVATION_DIR: resolve(output, "..") } } }, { timeout: 5000 });
    return module.exports;
  }
  const loaded = loadConfiguration("playwright.observation.config.ts").default;
  assertCheck(loaded.workers === 1 && loaded.retries === 0 && loaded.projects.length === 3 && loaded.webServer[0].cwd === api && loaded.webServer[1].cwd === web, "actual_configuration_loaded_without_test_execution");
  assertCheck(loaded.webServer[0].url === "http://127.0.0.1:8001/health/ready" && loaded.webServer[1].url === "http://localhost:3001" && loaded.webServer[0].env.ORBA_ARCHITECT_API_KEY === "" && loaded.webServer[0].env.ORBA_PM_API_KEY === "", "actual_readiness_and_generation_denial_preserved");
  const fallback = [];
  const writer = createObservationWriter(join(output, "nonexistent"), "node_api_client", { fallback: line => fallback.push(line) });
  assertCheck(writer.publish("api_client_invoked").published === false && fallback.length === 1 && parseFailureLine(fallback[0]).error_category === "filesystem_write_failed", "safe_failure_metadata_and_fallback");
  const fixture = parseEvidenceJSON(readFileSync(process.argv[2])).value;
  validateListenerSnapshot(fixture.observation);
  assertCheck(fixture.test_class === "known_owned_loopback_listener" && fixture.listeners_started === 1 && fixture.listener_closed === true && ["PASS", "LIMITATION"].includes(fixture.result), "owned_listener_receipt_and_cleanup");
  for (const name of ["check-owned-listener.mjs", "listener-observation.ps1", "collect-listeners.ps1", "listener-schema.mjs"]) assertCheck(fixture.code_hashes?.[name] === createHash("sha256").update(readFileSync(new URL(name, import.meta.url))).digest("hex"), `owned_listener_source_${name.replaceAll(/[^a-z]/g, "_")}`);
  result = { result: "PASS", test_class: "non_browser_instrumentation_preflight", checks, owner_attribution_verified: fixture.owner_confirmed, limitations: fixture.limitation ? [fixture.limitation] : [], application_services_started: 0, browsers_started: 0, transport_reproductions: 0, historical_transport_cause: "UNKNOWN", automatic_http_retries: 0 };
} catch {
  result = { result: "FAIL", test_class: "non_browser_instrumentation_preflight", checks, error_category: "instrumentation_preflight_failed", application_services_started: 0, browsers_started: 0, transport_reproductions: 0 };
  process.exitCode = 1;
}
writeEvidence(output, result);
console.log(JSON.stringify({ result: result.result, checks_passed: checks.length, owner_attribution_verified: result.owner_attribution_verified ?? false }));
