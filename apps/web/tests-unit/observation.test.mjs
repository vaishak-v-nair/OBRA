/** All HTTP events here are explicitly synthetic EventEmitter/SDK fixtures. No network. */
import test from "node:test";
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { install } from "../tests/node-observer.mjs";
import dc from "node:diagnostics_channel";
import http from "node:http";
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import { contract, makeObservation, validateObservation, routeTemplate, createObservationWriter, publicationCategory, boundarySummary, parseFailureLine, createFailureCollector, ObservationSchemaError } from "../tests/observation.mjs";
import { PublicationError, parseEvidenceJSON } from "../tests/strict-json.mjs";
import { assertSafeEvidence } from "../tests/diagnostic-safety.mjs";
import { observeAPICall, observePolicyPOST } from "../tests/request-observation.mjs";
import { observationConfig } from "../tests/observation-config.mjs";
import { validateListenerSnapshot } from "../../../scripts/diagnostics/listener-schema.mjs";

const id = randomUUID(), project = randomUUID(), run = randomUUID();
const base = `/api/v1/projects/${project}/orchestration-runs/${run}`;
const fixture = t => { const dir = mkdtempSync(join(tmpdir(), "orba-observation-unit-")); t.after(() => rmSync(dir, { recursive: true, force: true })); return dir; };
const records = directory => readdirSync(directory).filter(n => n.startsWith("observation-")).map(n => parseEvidenceJSON(readFileSync(join(directory, n))).value).sort((a, b) => a.sequence - b.sequence);

for (const [method, suffix, index] of [["GET", "human-controls", 2], ["POST", "approval-policy", 3]]) {
  test(`safe route template for ${method}`, () => {
    assert.equal(routeTemplate(`${base}/${suffix}?session_token=synthetic`, method), contract.routes[index]);
    assert.equal(routeTemplate(`/api/v1/projects/not-an-id/orchestration-runs/${run}/${suffix}`, method), null);
    assert.equal(routeTemplate(`${base}/${suffix}`, method === "GET" ? "POST" : "GET"), null);
  });
}
for (const [field, bad] of [["sequence", true], ["status", true], ["request_id", "invalid"], ["at", "yesterday"], ["boundary", "chromium_network"], ["automatic_retries", 1], ["event", []]]) {
  test(`strict observation field ${field}`, () => {
    const value = makeObservation("node_api_client", "api_client_invoked", { [field]: bad });
    assert.throws(() => validateObservation(value), ObservationSchemaError);
  });
}
test("valid exact record and unknown boundaries retain their meaning", () => {
  const value = makeObservation("node_api_client", "api_client_invoked", { request_id: id, method: "GET", route: contract.routes[2] });
  validateObservation(value); assertSafeEvidence(value);
  assert.ok(value.at.endsWith("Z")); assert.ok(value.monotonic_ms >= 0);
  const summary = boundarySummary([value], id);
  assert.equal(summary.boundaries.node_playwright_api, "observed");
  assert.equal(summary.boundaries.fastapi_asgi, "not_observed");
  assert.match(summary.missing_observation_meaning, /unknown/);
  assert.equal(Object.hasOwn(summary.boundaries, "chromium_network"), false);
});
test("API SDK is called once and correlation/milestones are exact", async t => {
  const directory = fixture(t), writer = createObservationWriter(directory, "node_api_client");
  let calls = 0;
  const response = { status: () => 200 };
  assert.equal(await observeAPICall(async () => { calls++; return response; }, `${base}/human-controls`, id, writer), response);
  const values = records(directory); assert.equal(calls, 1);
  assert.deepEqual(values.map(v => v.event), ["api_client_invoked", "api_client_returned"]);
  assert.ok(values.every(v => v.request_id === id && v.automatic_retries === 0));
  assert.ok(values[1].elapsed_ms >= 0 && Date.parse(values[1].at) >= Date.parse(values[0].at));
});
test("HTTP error status is retained and never retried", async t => {
  const directory = fixture(t), writer = createObservationWriter(directory, "node_api_client"); let calls = 0;
  await observeAPICall(async () => { calls++; return { status: () => 503 }; }, `${base}/human-controls`, id, writer);
  assert.equal(calls, 1); assert.equal(records(directory)[1].status, 503); assert.equal(records(directory)[1].error_code, "http_error");
});
test("source cannot masquerade as a different observed boundary", () => {
  assert.throws(() => validateObservation(makeObservation("node_api_client", "api_body_sent")), ObservationSchemaError);
});
test("transport reset remains a failure without retry or raw exception disclosure", async t => {
  const directory = fixture(t), writer = createObservationWriter(directory, "node_api_client");
  const canary = randomUUID(), error = Object.assign(new Error(`Cookie: ${canary}`), { code: "ECONNRESET" }); let calls = 0;
  await assert.rejects(observeAPICall(async () => { calls++; throw error; }, `${base}/human-controls`, id, writer), e => e === error);
  const values = records(directory);
  assert.equal(calls, 1); assert.equal(values[1].event, "api_client_failed"); assert.equal(values[1].status, null);
  assert.equal(values[1].error_code, "ECONNRESET");
  assert.equal(JSON.stringify(values).includes(canary), false, "Synthetic exception must remain withheld");
});
test("browser POST observations do not alter headers, resend, or imply Node dispatch", async t => {
  const directory = fixture(t), writer = createObservationWriter(directory, "browser_page_observer"), page = new EventEmitter();
  const stop = observePolicyPOST(page, `${base}/approval-policy`, writer);
  const request = { method: () => "POST", url: () => `http://localhost:3001${base}/approval-policy` };
  page.emit("request", request);
  page.emit("response", { request: () => request, headerValue: async key => { assert.equal(key, "x-orba-request-id"); return id; }, status: () => 200 });
  await stop();
  const values = records(directory);
  assert.deepEqual(values.map(v => v.event), ["page_request_observed", "page_response_observed"]);
  assert.equal(values[0].request_id, null); assert.equal(values[1].request_id, id);
  assert.ok(values.every(v => v.boundary === "browser_page_event" && v.automatic_retries === 0));
  assert.equal(page.listenerCount("request"), 0);
});
for (const [code, expected] of [["protected_field", "secret_policy_rejected"], ["unsafe_content", "secret_policy_rejected"], ["duplicate_json_key", "duplicate_json_key"], ["invalid_encoding", "encoding_failed"], ["invalid_json", "schema_validation_failed"], ["unsupported_value", "unsupported_record"]]) {
  test(`publication classification ${code}`, () => assert.equal(publicationCategory(new PublicationError(code, "synthetic withheld"), "validation"), expected));
}
test("serialization, filesystem and unknown failures are distinct without exception messages", () => {
  const error = new Error("Authorization: synthetic-only");
  assert.equal(publicationCategory(error, "serialization"), "serialization_failed");
  assert.equal(publicationCategory(error, "filesystem"), "filesystem_write_failed");
  assert.equal(publicationCategory(error, "validation"), "unknown_publication_error");
});
for (const [name, wire] of [["top-level", '{"sequence":1,"sequence":2}'], ["escaped-nested", '{"nested":{"a":1,"\\u0061":2}}'], ["concealed-value", '{"event":"safe","event":"Bearer synthetic"}']]) {
  test(`duplicate decoded members fail before publication: ${name}`, t => {
    const directory = fixture(t), writer = createObservationWriter(directory, "node_api_client");
    assert.equal(writer.publishJSON(wire).error_category, "duplicate_json_key");
    assert.equal(records(directory).length, 0);
    const failure = JSON.parse(readFileSync(join(directory, readdirSync(directory)[0])));
    assert.equal(failure.publication_outcome, "withheld"); assert.equal(failure.error_category, "duplicate_json_key");
  });
}
test("malformed encoding is classified and never partly published", t => {
  const directory = fixture(t), writer = createObservationWriter(directory, "node_api_client");
  assert.equal(writer.publishJSON(Buffer.from([0xff])).error_category, "encoding_failed");
  assert.equal(writer.publishJSON('{"broken":').error_category, "schema_validation_failed");
  assert.equal(records(directory).length, 0);
});
test("schema rejection never serializes protected payload or invokes a getter", t => {
  const directory = fixture(t), writer = createObservationWriter(directory, "node_api_client"), canary = randomUUID();
  const result = writer.publish("api_client_invoked", { cookie: canary });
  assert.equal(result.error_category, "schema_validation_failed");
  for (const name of readdirSync(directory)) assert.equal(readFileSync(join(directory, name), "utf8").includes(canary), false);
  const raw = makeObservation("node_api_client", "api_client_invoked");
  Object.defineProperty(raw, "status", { get() { throw new Error("Synthetic credential must not execute"); } });
  assert.throws(() => validateObservation(raw), ObservationSchemaError);
});
test("filesystem failure falls back safely and boundedly, without paths or payloads", t => {
  const directory = fixture(t), lines = [], canary = randomUUID();
  const writer = createObservationWriter(join(directory, canary, "missing"), "node_api_client", { fallback: line => lines.push(line) });
  for (let count = 0; count < 14; count++) assert.equal(writer.publish("api_client_invoked").published, false);
  assert.equal(lines.length, 10); assert.equal(writer.state().failures, 14);
  for (const line of lines) { assert.equal(line.includes(canary), false); assert.equal(parseFailureLine(line).error_category, "filesystem_write_failed"); }
});
test("fallback consumer handles split chunks, duplicates, malformed lines and sink failure", t => {
  const directory = fixture(t), lines = [], received = [];
  const writer = createObservationWriter(join(directory, "missing"), "node_api_client", { fallback: line => lines.push(line) });
  writer.publish("api_client_invoked");
  const collector = createFailureCollector(value => received.push(value));
  const bytes = Buffer.from(lines[0]); collector.feed(bytes.subarray(0, 13)); collector.feed(bytes.subarray(13)); collector.feed(lines[0]); collector.feed('ORBA_OBSERVATION_FAILURE {"bad":1}\n'); collector.feed('x'.repeat(5000) + '\n'); collector.finish();
  assert.equal(received.length, 1); assert.equal(collector.state().invalid, 2); assert.equal(collector.state().overflow, 1);
  const badSink = createFailureCollector(() => { throw new Error("secret synthetic sink exception"); });
  assert.doesNotThrow(() => badSink.feed(lines[0])); assert.equal(badSink.state().invalid, 1);
});
test("safe publication preserves exact bytes and separate writer identities", t => {
  const directory = fixture(t), first = createObservationWriter(directory, "node_api_client"), second = createObservationWriter(directory, "node_api_client");
  first.publish("api_client_invoked"); second.publish("api_client_invoked");
  assert.equal(records(directory).length, 2); assert.notEqual(first.state().writer_id, second.state().writer_id);
  const value = makeObservation("node_api_client", "api_client_invoked"), wire = '  ' + JSON.stringify(value) + '\r\n';
  const before = new Set(readdirSync(directory)); assert.equal(first.publishJSON(wire).published, true);
  const name = readdirSync(directory).find(n => !before.has(n)); assert.equal(readFileSync(join(directory, name), "utf8"), wire);
});
test("capture volume is bounded and never reports suppressed records as published", t => {
  const directory = fixture(t), writer = createObservationWriter(directory, "node_api_client", { limit: 2 });
  assert.equal(writer.publish("api_client_invoked").published, true);
  assert.equal(writer.publish("api_client_invoked").published, true);
  for (let index = 0; index < 12; index++) assert.equal(writer.publish("api_client_invoked").published, false);
  assert.equal(records(directory).length, 2);
  assert.equal(readdirSync(directory).filter(name => name.startsWith("publication-failure-")).length, 1);
  assert.equal(writer.state().failures, 12);
});
test("prepared configuration retains guards, source working directories and no reuse", t => {
  const directory = fixture(t), original = { workers: 1, retries: 0, webServer: [{ command: "api", reuseExistingServer: false, env: { GENERATION: "denied" } }, { command: "web", reuseExistingServer: false }] };
  const value = observationConfig(original, directory);
  assert.match(value.webServer[0].cwd, /apps[\\/]api$/); assert.match(value.webServer[1].cwd, /apps[\\/]web$/);
  assert.match(value.webServer[0].command, /tests\.observed_no_generation_app:create_observed_app/);
  assert.match(value.webServer[0].command, /--no-proxy-headers/); assert.equal(value.webServer[0].env.GENERATION, "denied");
  assert.equal(value.workers, 1); assert.equal(value.retries, 0); assert.ok(value.webServer.every(s => s.reuseExistingServer === false));
  assert.throws(() => observationConfig({ ...original, retries: 1 }, directory));
});
const owner = () => ({ property_present: true, value_is_null: false, value_kind: "numeric", observed_pid: 123, pid: 123, attribution_state: "confirmed", error_category: null, observation_method: "Get-NetTCPConnection+Win32_Process", independent_process_confirmed: true, process_created_at: null });
for (const [name, mutation] of [["zero", o => { o.pid = o.observed_pid = 0; }], ["missing", o => { o.property_present = false; }], ["null", o => { o.value_is_null = true; }], ["boolean", o => { o.pid = true; }], ["unconfirmed", o => { o.independent_process_confirmed = false; }], ["different-process", o => { o.observed_pid = 124; }]]) {
  test(`listener consumer rejects fabricated confirmation: ${name}`, () => {
    const row = owner(); mutation(row);
    assert.throws(() => validateListenerSnapshot({ schema_version: 1, at: new Date().toISOString(), observation_method: row.observation_method, state: "observed", error_category: null, listeners: [{ port: 12345, owner: row }] }), /schema rejected/);
  });
}
test("listener consumer retains genuine zero as unresolved", () => {
  const row = { ...owner(), observed_pid: 0, pid: null, attribution_state: "unresolved", independent_process_confirmed: false, error_category: "owner_zero" };
  assert.equal(validateListenerSnapshot({ schema_version: 1, at: new Date().toISOString(), observation_method: row.observation_method, state: "observed", error_category: null, listeners: [{ port: 12345, owner: row }] }).listeners[0].owner.pid, null);
});
test("synthetic Node/Undici events cover Human Controls GET and policy POST without network", t => {
  const directory = fixture(t), original = http.request;
  http.request = () => Object.assign(new EventEmitter(), { method: "GET", path: `${base}/human-controls`, getHeader: key => key === "host" ? "localhost:3001" : id });
  const observer = install(directory);
  try {
    const req = http.request(); req.emit("finish");
    const reset = Object.assign(new Error("Synthetic-only request failure"), { code: "ECONNRESET" });
    assert.throws(() => req.emit("error", reset), error => error === reset, "Observer must not consume an otherwise unhandled error");
    const server = new http.Server(), incoming = Object.assign(new EventEmitter(), { method: "POST", url: `${base}/approval-policy`, headers: {}, socket: { localPort: 3001 } });
    const response = Object.assign(new EventEmitter(), { statusCode: 200, writableFinished: true, getHeader: () => id });
    server.emit("request", incoming, response); response.emit("finish");
    const upstream = { method: "POST", path: `${base}/approval-policy`, origin: "http://127.0.0.1:8001", headers: `x-orba-request-id: ${id}\r\n` };
    dc.channel("undici:request:create").publish({ request: upstream });
    dc.channel("undici:request:headers").publish({ request: upstream, response: { statusCode: 200 } });
    const values = records(directory);
    assert.ok(values.some(v => v.event === "server_request_received" && v.request_id === null));
    assert.ok(values.some(v => v.event === "server_response_finished" && v.request_id === id));
    assert.ok(values.some(v => v.event === "upstream_request_created" && v.method === "POST" && v.request_id === id));
    assert.ok(values.some(v => v.event === "client_request_error" && v.error_code === "ECONNRESET"));
    assert.equal(observer.writer.state().failures, 0);
  } finally { observer.uninstall(); http.request = original; }
});
