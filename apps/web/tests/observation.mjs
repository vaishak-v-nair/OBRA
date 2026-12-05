/** Diagnostic-only contract and checked writer. No HTTP client, retries or raw logs. */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import { performance } from "node:perf_hooks";
import { types } from "node:util";
import { StringDecoder } from "node:string_decoder";
import { assertSafeEvidence, publishEvidenceFile } from "./diagnostic-safety.mjs";
import { parseEvidenceJSON, PublicationError } from "./strict-json.mjs";

export const contract = parseEvidenceJSON(readFileSync(new URL("../../../scripts/diagnostics/observation-contract.json", import.meta.url))).value;
export const FAILURE_PREFIX = "ORBA_OBSERVATION_FAILURE ";
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const observationKeys = ["schema_version", "writer_id", "sequence", "source", "pid", "at", "monotonic_ms", "event", "boundary", "request_id", "local_request_id", "method", "route", "status", "elapsed_ms", "error_code", "automatic_retries", "socket_id", "reused_socket", "complete", "port", "exit_code"];
const failureKeys = ["schema_version", "writer_id", "sequence", "source", "pid", "at", "failed_event", "event", "phase", "error_category", "publication_outcome", "metadata_publication", "request_id"];
const integer = value => Number.isSafeInteger(value);
const nonnegative = value => typeof value === "number" && Number.isFinite(value) && value >= 0;
export const requestId = value => typeof value === "string" && uuid.test(value) ? value.toLowerCase() : null;
const timestamp = value => typeof value === "string" && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(value) && Number.isFinite(Date.parse(value));

export class ObservationSchemaError extends Error {
  constructor() { super("Observation schema rejected; record withheld."); }
}
function requireSchema(condition) { if (!condition) throw new ObservationSchemaError(); }
function exactRecord(value, keys) {
  requireSchema(value !== null && typeof value === "object" && !types.isProxy(value) && Object.getPrototypeOf(value) === Object.prototype);
  const descriptors = Object.getOwnPropertyDescriptors(value);
  requireSchema(Reflect.ownKeys(descriptors).length === keys.length && keys.every(key => Object.hasOwn(descriptors, key) && Object.hasOwn(descriptors[key], "value") && descriptors[key].enumerable));
}
function identity(value) {
  requireSchema(value.schema_version === 1 && requestId(value.writer_id) !== null && integer(value.sequence) && value.sequence > 0
    && contract.sources.includes(value.source) && integer(value.pid) && value.pid > 0 && timestamp(value.at));
}
export function validateObservation(value) {
  exactRecord(value, observationKeys); identity(value);
  requireSchema(typeof value.event === "string" && Object.hasOwn(contract.events, value.event) && contract.events[value.event] === value.boundary);
  requireSchema(contract.source_boundaries[value.source].includes(value.boundary));
  requireSchema(nonnegative(value.monotonic_ms) && (value.elapsed_ms === null || nonnegative(value.elapsed_ms)));
  for (const key of ["request_id", "local_request_id"]) requireSchema(value[key] === null || requestId(value[key]) !== null);
  requireSchema([null, "GET", "POST"].includes(value.method) && (value.route === null || contract.routes.includes(value.route)));
  requireSchema(value.status === null || integer(value.status) && value.status >= 100 && value.status <= 599);
  requireSchema(value.error_code === null || contract.errors.includes(value.error_code));
  requireSchema(value.automatic_retries === 0);
  for (const key of ["reused_socket", "complete"]) requireSchema(value[key] === null || typeof value[key] === "boolean");
  requireSchema(value.socket_id === null || integer(value.socket_id) && value.socket_id > 0);
  requireSchema(value.port === null || integer(value.port) && value.port > 0 && value.port <= 65535);
  requireSchema(value.exit_code === null || integer(value.exit_code));
  return value;
}
export function validatePublicationFailure(value) {
  exactRecord(value, failureKeys); identity(value);
  requireSchema(value.event === "observer_publication_failed" && (value.failed_event === "unsupported_record" || Object.hasOwn(contract.events, value.failed_event)));
  requireSchema(contract.phases.includes(value.phase) && contract.publication_errors.includes(value.error_category));
  requireSchema(value.publication_outcome === "withheld" && ["published", "fallback"].includes(value.metadata_publication));
  requireSchema(value.request_id === null || requestId(value.request_id) !== null);
  assertSafeEvidence(value);
  return value;
}
export function publicationCategory(error, phase) {
  if (error instanceof PublicationError) {
    return ({ protected_field: "secret_policy_rejected", unsafe_content: "secret_policy_rejected", duplicate_json_key: "duplicate_json_key", invalid_encoding: "encoding_failed", unsupported_value: "unsupported_record", excessive_depth: "unsupported_record", invalid_json: "schema_validation_failed" })[error.code] ?? "unknown_publication_error";
  }
  if (error instanceof ObservationSchemaError) return "schema_validation_failed";
  if (phase === "serialization") return "serialization_failed";
  if (phase === "filesystem") return "filesystem_write_failed";
  return "unknown_publication_error";
}
/** Only these method/path combinations are observed; never retain query or host. */
export function routeTemplate(input, method = "GET") {
  if (typeof input !== "string" || !["GET", "POST"].includes(method)) return null;
  let path;
  try { path = new URL(input, "http://localhost").pathname; } catch { return null; }
  if (method === "GET" && path === "/api/v1/auth/me") return path;
  const pieces = path.split("/");
  if (pieces.slice(0, 4).join("/") !== "/api/v1/projects" || requestId(pieces[4]) === null) return null;
  if (method === "GET" && pieces.length === 7 && pieces[5] === "architectures" && requestId(pieces[6])) return contract.routes[1];
  if (pieces.length !== 8 || pieces[5] !== "orchestration-runs" || requestId(pieces[6]) === null) return null;
  if (method === "GET" && pieces[7] === "human-controls") return contract.routes[2];
  if (method === "POST" && pieces[7] === "approval-policy") return contract.routes[3];
  return null;
}
export function transportCode(error) {
  // Inspect only codes, never publish exception messages or arbitrary properties.
  const code = error instanceof Error ? error.code ?? error.cause?.code : null;
  return contract.errors.includes(code) ? code : error instanceof SyntaxError ? "invalid_response_body" : "other";
}
export function makeObservation(source, event, fields = {}, context = {}) {
  return { schema_version: 1, writer_id: context.writer_id ?? randomUUID(), sequence: context.sequence ?? 1, source, pid: process.pid,
    at: new Date().toISOString(), monotonic_ms: performance.now(), event, boundary: contract.events[event],
    request_id: null, local_request_id: null, method: null, route: null, status: null, elapsed_ms: null, error_code: null, automatic_retries: 0,
    socket_id: null, reused_socket: null, complete: null, port: null, exit_code: null, ...fields };
}
/** Exclusive publication; exact checked bytes. Failure payload is never recovered. */
export function createObservationWriter(directory, source, options = {}) {
  requireSchema(typeof directory === "string" && contract.sources.includes(source));
  const limit = options.limit ?? 20000;
  requireSchema(integer(limit) && limit > 0 && limit <= 20000);
  const writer_id = randomUUID();
  let sequence = 0, failures = 0, fallbacks = 0;
  const fallback = options.fallback ?? (line => process.stderr.write(line));
  function publish(event, fields = {}, rawJSON) {
    const serial = ++sequence;
    if (serial > limit + 1) { failures++; return { published: false, sequence: serial, error_category: "unsupported_record" }; }
    let phase = "schema";
    try {
      if (serial > limit) throw new PublicationError("unsupported_value", "Observation capture limit reached.");
      let value, bytes;
      if (rawJSON !== undefined) { phase = "validation"; const parsed = parseEvidenceJSON(rawJSON); value = parsed.value; bytes = parsed.bytes; }
      else value = makeObservation(source, event, fields, { writer_id, sequence: serial });
      phase = "schema"; validateObservation(value);
      phase = "validation"; assertSafeEvidence(value);
      if (bytes === undefined) { phase = "serialization"; bytes = JSON.stringify(value); }
      phase = "filesystem";
      publishEvidenceFile(join(directory, `observation-${writer_id}-${String(serial).padStart(6, "0")}.json`), bytes);
      return { published: true, sequence: serial };
    } catch (error) {
      failures++;
      const metadata = { schema_version: 1, writer_id, sequence: serial, source, pid: process.pid, at: new Date().toISOString(),
        event: "observer_publication_failed", failed_event: typeof event === "string" && Object.hasOwn(contract.events, event) ? event : "unsupported_record", phase,
        error_category: publicationCategory(error, phase), publication_outcome: "withheld", metadata_publication: "published", request_id: null };
      // Only a validated UUID descriptor may cross from the rejected record.
      if (fields && typeof fields === "object" && !types.isProxy(fields)) metadata.request_id = requestId(Object.getOwnPropertyDescriptor(fields, "request_id")?.value);
      try {
        validatePublicationFailure(metadata);
        publishEvidenceFile(join(directory, `publication-failure-${writer_id}-${serial}.json`), JSON.stringify(metadata));
      } catch {
        metadata.metadata_publication = "fallback";
        // Bounded safe-only channel, no recursion, paths, payload or exception text.
        if (fallbacks++ < 10) {
          try { validatePublicationFailure(metadata); fallback(FAILURE_PREFIX + JSON.stringify(metadata) + "\n"); }
          catch { /* No arbitrary exception or rejected value is ever printed. */ }
        }
      }
      return { published: false, sequence: serial, error_category: metadata.error_category };
    }
  }
  return { publish, publishJSON: bytes => publish("unsupported_record", {}, bytes), state: () => ({ writer_id, sequence, failures, fallback_attempts: fallbacks }) };
}
export function parseFailureLine(line) {
  if (typeof line !== "string" || line.length > 4096 || !line.startsWith(FAILURE_PREFIX)) return null;
  try { return validatePublicationFailure(parseEvidenceJSON(line.slice(FAILURE_PREFIX.length).trim()).value); } catch { return null; }
}
/** Chunk boundaries are not record boundaries. Only complete, validated fallback
 * lines reach the consumer; all other service output is discarded in memory. */
export function createFailureCollector(consume) {
  const decoder = new StringDecoder("utf8");
  let buffer = "", dropping = false, accepted = 0, invalid = 0, overflow = 0;
  const seen = new Set();
  function feed(chunk) {
    const text = typeof chunk === "string" ? chunk : decoder.write(chunk);
    for (const part of text.split(/(?<=\n)/)) {
      if (dropping) { if (part.endsWith("\n")) dropping = false; continue; }
      buffer += part;
      if (buffer.length > 4096) { overflow++; buffer = ""; dropping = !part.endsWith("\n"); continue; }
      if (!buffer.endsWith("\n")) continue;
      if (buffer.startsWith(FAILURE_PREFIX)) {
        const value = parseFailureLine(buffer);
        const key = value && `${value.writer_id}:${value.sequence}`;
        if (value && !seen.has(key) && accepted < 1000) { seen.add(key); accepted++; try { consume(value); } catch { invalid++; } }
        else invalid++;
      }
      buffer = "";
    }
  }
  return { feed, finish() { feed(decoder.end()); if (buffer.startsWith(FAILURE_PREFIX)) invalid++; buffer = ""; }, state: () => ({ accepted, invalid, overflow }) };
}
export function boundarySummary(records, id) {
  requireSchema(requestId(id) !== null);
  const result = Object.fromEntries(["node_playwright_api", "browser_page_event", "node_http_client", "next_http_server", "proxy_undici", "fastapi_asgi"].map(boundary => [boundary, "not_observed"]));
  for (const record of records) { validateObservation(record); if (record.request_id === id && Object.hasOwn(result, record.boundary)) result[record.boundary] = "observed"; }
  return { request_id: id, boundaries: result, missing_observation_meaning: "unknown; absence does not establish non-arrival" };
}
