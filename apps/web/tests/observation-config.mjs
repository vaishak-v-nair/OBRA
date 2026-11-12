/** Pure configuration adapter. Importing it never launches a service or browser. */
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
const here = dirname(fileURLToPath(import.meta.url)), web = resolve(here, ".."), api = resolve(web, "../api");
const quoted = value => { if (/["\r\n]/.test(value)) throw new Error("Unsafe diagnostic configuration component."); return `"${value}"`; };
export function observationConfig(original, directory) {
  if (typeof directory !== "string" || !directory || resolve(directory) !== directory) throw new Error("Absolute owned diagnostic directory required.");
  const servers = Array.isArray(original.webServer) ? original.webServer : [original.webServer];
  if (servers.length !== 2 || servers.some(server => !server || server.reuseExistingServer !== false)) throw new Error("Owned original two-service lifecycle required.");
  if (original.retries !== 0 || original.workers !== 1) throw new Error("Single worker and zero retries required.");
  const python = join(api, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  return { ...original, testDir: join(web, "tests-human-controls"), outputDir: join(directory, "test-output"), reporter: join(here, "observed-reporter.ts"),
    webServer: servers.map((server, index) => index === 0 ? { ...server, cwd: api, stdout: "pipe", stderr: "pipe",
      command: `${quoted(python)} -B -m uvicorn --app-dir ${quoted(api)} tests.observed_no_generation_app:create_observed_app --factory --host 127.0.0.1 --port 8001 --no-proxy-headers`,
      env: { ...server.env, PYTHONPATH: api, ORBA_OBSERVATION_DIR: directory } } : { ...server, cwd: web, stdout: "pipe", stderr: "pipe",
      env: { ...server.env, ORBA_OBSERVATION_DIR: directory, NODE_OPTIONS: `--import=${quoted(pathToFileURL(join(here, "node-observer.mjs")).href)}` } }) };
}
