/** Safe diagnostic projections. Authoritative proof is checked, never redacted. */
import { writeFileSync } from "node:fs";
import { types } from "node:util";
import { looksLikeJSON, parseEvidenceJSON, PublicationError, wellFormed } from "./strict-json.mjs";

export const REDACTED = "[REDACTED]";
const protectedField = /^(?:cookie|set[-_]?cookie|authorization|proxy[-_]?authorization|x[-_]?csrf[-_]?token|csrf[-_]?token|session[-_]?token|session[-_]?cookie|access[-_]?token|refresh[-_]?token|invitation[-_]?token|invite[-_]?token|worker[-_]?credential|api[-_]?key|gemini[-_]?api[-_]?key|orba[-_].*api[-_]?key|password|new[-_]?password|old[-_]?password|confirm[-_]?password)$/i;

/** @param {string} value */
export function redactText(value) {
  return value
    .replace(/^(\s*(?:[-*>]\s*)?(?:cookie|set-cookie|authorization|proxy-authorization|x-csrf-token|x-api-key)\s*:\s*).*$/gim, `$1${REDACTED}`)
    .replace(/(["']?(?:password|new_password|old_password|confirm_password|api_key|gemini_api_key|orba_pm_api_key|orba_architect_api_key|csrf_token|session_token|access_token|refresh_token|invitation_token|worker_credential|cookie|set-cookie|authorization|x-csrf-token)["']?\s*[:=]\s*)(["'])(.*?)\2/gi, `$1$2${REDACTED}$2`)
    .replace(/\b(password|api[_-]?key|csrf[_-]?token|session[_-]?token|invite(?:ation)?[_-]?token|worker[_-]?credential)=([^\s&;"'<>]+)/gi, `$1=${REDACTED}`)
    .replace(/orba_wkr_[0-9a-fA-F-]{36}\.[A-Za-z0-9_-]{40,}|\bAIza[A-Za-z0-9_-]{20,}|\bBearer\s+(?!\[REDACTED\])[^\s"'<>]+|\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+/g, REDACTED)
    .replace(/\bBasic\s+([A-Za-z0-9+/]{4,}={0,2})/g, (match, token) => {
      const bytes = Buffer.from(token, "base64");
      return bytes.toString("base64").replace(/=+$/, "") === token.replace(/=+$/, "") && bytes.includes(58) ? REDACTED : match;
    })
    .replace(/([?&][A-Za-z0-9_.%~-]+=)[^\s&#"'<>]+/g, `$1${REDACTED}`)
    .replace(/(\/(?:invite|invitations|reset-password)\/)(?!accept\b)[^/?\s"'<>]+/g, `$1${REDACTED}`);
}

/** Route-only projection: no query, fragment, userinfo or external hostname.
 * @param {string} input */
export function safeRoute(input) {
  try { return redactText(new URL(input, "http://localhost").pathname); }
  catch { return "[invalid route]"; }
}

/** @param {unknown} input @returns {string} */
export function errorCategory(input) {
  const message = input instanceof Error ? input.message : String(input ?? "");
  if (/duplicate JSON object keys/i.test(message)) return "ambiguous_evidence_json";
  if (/Evidence.*(?:UTF8|encoding)/i.test(message)) return "invalid_evidence_encoding";
  if (/Evidence.*(?:credential|unsafe|unsupported|publication|malformed JSON)/i.test(message)) return "evidence_publication_rejected";
  if (/No tests found|project.*not found/i.test(message)) return "test_selection_failed";
  if (/webServer|health\/ready|service.*start/i.test(message)) return "service_startup_failed";
  if (/ECONNRESET|socket hang up|connection.*reset/i.test(message)) return "connection_reset";
  if (/timeout|timed out|deadline/i.test(message)) return "request_timeout";
  if (/JSON|Unexpected token|Unexpected end/i.test(message)) return "invalid_response_body";
  if (/abort|cancel/i.test(message)) return "request_cancelled";
  if (/expect\(|Assertion|Expected:|Received:/i.test(message)) return "assertion_failed";
  return "request_or_test_failure";
}

/** Arbitrary exception text/call logs can embed unlabelled secrets. Do not publish them.
 * @param {unknown} error */
export function safeError(error) {
  const category = errorCategory(error);
  return { message: `Operation failed (${category}). See the safe request timeline and test location.`, category };
}

/** Field-aware diagnostics, bounded and without invoking getters.
 * @param {unknown} value @param {Set<object>} [seen] @param {number} [depth]
 * @returns {unknown} */
export function sanitizeDiagnostic(value) {
  try { return sanitizeValue(value, new Set(), 0, collectProtectedValues(value)); }
  catch { return { diagnostic: "Structured diagnostic withheld: ambiguous or unsupported content.", ...safeStatus(value) }; }
}

/** @param {unknown} value */
function safeStatus(value) {
  if (!value || typeof value !== "object" || types.isProxy(value)) return {};
  const status = Object.getOwnPropertyDescriptor(value, "status")?.value;
  return (typeof status === "number" && Number.isInteger(status) && status >= 100 && status <= 599)
    || ["failed", "passed", "skipped", "timedOut", "interrupted"].includes(status) ? { status } : {};
}

/** @param {unknown} value @param {Set<object>} seen @param {number} depth @param {Set<string>} secrets
 * @returns {unknown} */
function sanitizeValue(value, seen, depth, secrets, headers = false) {
  if (depth > 16) return "[diagnostic depth withheld]";
  if (typeof value === "string") {
    if (value.length > 65536) return "[diagnostic record withheld: size limit]";
    if (looksLikeJSON(value)) return JSON.stringify(sanitizeValue(parseEvidenceJSON(value).value, seen, depth + 1, secrets, headers));
    for (const secret of secrets) value = value.replaceAll(secret, REDACTED);
    return redactText(value);
  }
  if (value === null || typeof value === "number" || typeof value === "boolean") return value;
  if (value instanceof Error) return safeError(value);
  if (typeof value !== "object" || types.isProxy(value)) return "[unsupported diagnostic value]";
  if (seen.has(value)) return "[circular diagnostic withheld]";
  seen.add(value);
  try {
    const headerKeys = headerValueKeys(value, headers);
    if (Array.isArray(value)) return value.slice(0, 2000).map((item, index) => headerKeys.has(String(index)) ? REDACTED : sanitizeValue(item, seen, depth + 1, secrets, headers));
    const result = {};
    for (const [key, descriptor] of Object.entries(Object.getOwnPropertyDescriptors(value)).slice(0, 2000)) {
      Object.defineProperty(result, key, { enumerable: true, value: protectedField.test(key) || headerKeys.has(key) ? REDACTED : !Object.hasOwn(descriptor, "value") ? "[getter withheld]" : sanitizeValue(descriptor.value, seen, depth + 1, secrets, headers || headerContainer.test(key)) });
    }
    return result;
  } finally { seen.delete(value); }
}

/** Collect known protected values without executing getters or raw serialization.
 * @param {unknown} value @param {Set<object>} [seen] @param {number} [depth]
 * @param {Set<string>} [values] @returns {Set<string>} */
function collectProtectedValues(value, seen = new Set(), depth = 0, values = new Set(), headers = false) {
  if (depth > 16) throw new PublicationError("excessive_depth", "Evidence exceeds the safe publication depth.");
  if (typeof value === "string" && looksLikeJSON(value)) return collectProtectedValues(parseEvidenceJSON(value).value, seen, depth + 1, values, headers);
  if (!value || typeof value !== "object" || depth > 16 || seen.has(value)) return values;
  if (types.isProxy(value)) throw new PublicationError("unsupported_value", "Evidence contains an unsupported value.");
  seen.add(value);
  const headerKeys = headerValueKeys(value, headers);
  for (const [key, descriptor] of Object.entries(Object.getOwnPropertyDescriptors(value)).slice(0, 2000)) {
    if (!Object.hasOwn(descriptor, "value")) continue;
    const item = descriptor.value;
    if (protectedField.test(key) || headerKeys.has(key)) collectSecretStrings(item, values, depth + 1);
    else collectProtectedValues(item, seen, depth + 1, values, headers || headerContainer.test(key));
  }
  return values;
}

/** @param {unknown} value @param {Set<string>} values @param {number} depth */
function collectSecretStrings(value, values, depth) {
  if (depth > 16 || (value && typeof value === "object" && types.isProxy(value))) throw new Error("Unsupported diagnostic structure.");
  if (typeof value === "string") {
    if (value && value !== REDACTED) values.add(value);
    if (looksLikeJSON(value)) collectSecretStrings(parseEvidenceJSON(value).value, values, depth + 1);
  } else if (value && typeof value === "object") {
    for (const descriptor of Object.values(Object.getOwnPropertyDescriptors(value))) if (Object.hasOwn(descriptor, "value")) collectSecretStrings(descriptor.value, values, depth + 1);
  }
}

/** @param {unknown} value @param {boolean} headers @returns {Set<string>} */
function headerValueKeys(value, headers) {
  if (!value || typeof value !== "object" || types.isProxy(value)) return new Set();
  const d = Object.getOwnPropertyDescriptors(value);
  if (headers && Array.isArray(value) && value.length === 2 && typeof d[0]?.value === "string" && protectedField.test(d[0].value)) return new Set(["1"]);
  const sensitiveName = Object.entries(d).some(([k, entry]) => /^(name|key)$/i.test(k) && typeof entry.value === "string" && protectedField.test(entry.value));
  return new Set(sensitiveName ? Object.keys(d).filter(k => /^value$/i.test(k)) : []);
}

const headerContainer = /^(?:(?:request|response|http)[-_]?)?headers?$|^(?:credentials?|cookies)$/i;
const endpointFields = ["key", "status", "method", "route", "purpose", "request_contract", "response_contract", "authentication", "authorization", "error_behavior"];
/** @param {unknown} value */
function plainRecord(value) { return value !== null && typeof value === "object" && !types.isProxy(value) && [Object.prototype, null].includes(Object.getPrototypeOf(value)); }
/** Only classify a strict proposed Endpoint; never normalize its publication data.
 * Constraints mirror Endpoint and are checked against that production schema in tests.
 * @param {unknown} value */
function proposedEndpoint(value) {
  if (!plainRecord(value)) return false;
  const d = Object.getOwnPropertyDescriptors(value);
  if (Object.keys(d).length !== endpointFields.length || endpointFields.some(k => !d[k] || !Object.hasOwn(d[k], "value"))) return false;
  const text = (/** @type {unknown} */ s, max = 2000) => typeof s === "string" && wellFormed(s) && Array.from(s.trim()).length >= 1 && Array.from(s.trim()).length <= max;
  return text(d.key.value, 64) && /^[a-zA-Z][a-zA-Z0-9_-]*$/.test(d.key.value.trim())
    && d.status.value === "proposed" && ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"].includes(d.method.value)
    && text(d.route.value, 200) && /^\/[^\s]*$/.test(d.route.value.trim())
    && ["purpose", "request_contract", "response_contract", "authentication", "authorization"].every(k => text(d[k].value))
    && Array.isArray(d.error_behavior.value) && d.error_behavior.value.length <= 20 && d.error_behavior.value.every(s => text(s));
}
/** @param {string} role @param {string} key @param {unknown} child @param {boolean} headers */
function childRole(role, key, child, headers) {
  if (headers) return "";
  if (key === "architecture" && plainRecord(child)) return "architecture";
  if (role === "architecture" && key === "document" && plainRecord(child) && Object.getOwnPropertyDescriptor(child, "schema_version")?.value === 1) return "document";
  if (role === "document" && key === "api_design") return "api_design";
  if (role === "api_design" && key === "endpoints" && Array.isArray(child)) return "endpoints";
  return role === "endpoints" && /^(0|[1-9][0-9]*)$/.test(key) && proposedEndpoint(child) ? "endpoint" : "";
}

/** Reject unsafe proof; no normalization of identities/checksums/decisions.
 * @param {unknown} value */
export function assertSafeEvidence(value) { assertValue(value, new Set(), 0, "", false); }

/** @param {unknown} value @param {Set<object>} seen @param {number} depth @param {string} role @param {boolean} headers */
function assertValue(value, seen, depth, role, headers) {
  if (depth > 80) throw new Error("Evidence exceeds the safe publication depth.");
  if (typeof value === "string") {
    if (!wellFormed(value)) throw new PublicationError("invalid_encoding", "Evidence has invalid UTF8 string content.");
    if (looksLikeJSON(value)) assertValue(parseEvidenceJSON(value).value, seen, depth + 1, "", true);
    else if (redactText(value) !== value) throw new PublicationError("unsafe_content", "Evidence contains unsafe diagnostic content.");
    return;
  }
  if (value === null || typeof value === "boolean") return;
  if (typeof value === "number" && Number.isFinite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value))) return;
  if (typeof value !== "object" || types.isProxy(value) || (!Array.isArray(value) && !plainRecord(value))) throw new PublicationError("unsupported_value", "Evidence contains an unsupported JSON value.");
  if (seen.has(value)) throw new Error("Evidence contains a circular value.");
  if (Object.getOwnPropertySymbols(value).length || (Array.isArray(value) && Object.getOwnPropertyNames(value).length !== value.length + 1)) throw new PublicationError("unsupported_value", "Evidence contains an unsupported JSON structure.");
  seen.add(value);
  try {
    const headerKeys = headerValueKeys(value, headers);
    for (const [key, descriptor] of Object.entries(Object.getOwnPropertyDescriptors(value))) {
      if (Array.isArray(value) && key === "length") continue;
      if (!Object.hasOwn(descriptor, "value")) throw new Error("Evidence contains an unsupported getter.");
      if (!wellFormed(key)) throw new PublicationError("invalid_encoding", "Evidence has invalid UTF8 member content.");
      if (!descriptor.enumerable) throw new PublicationError("unsupported_value", "Evidence contains an unsupported JSON member.");
      const domainProse = role === "endpoint" && key === "authorization" && !headers;
      if (((protectedField.test(key) && !domainProse) || headerKeys.has(key)) && ![null, "", REDACTED].includes(descriptor.value)) throw new PublicationError("protected_field", "Evidence contains a protected credential field.");
      const nextHeaders = headers || headerContainer.test(key);
      assertValue(descriptor.value, seen, depth + 1, childRole(role, key, descriptor.value, nextHeaders), nextHeaders);
    }
  } finally { seen.delete(value); }
}

/** @param {string} path @param {unknown} value */
export function writeEvidence(path, value) {
  assertSafeEvidence(value);
  publishEvidenceFile(path, JSON.stringify(value, null, 2));
}

/** Existing evidence writers retain original bytes; unsafe proof is rejected.
 * @param {string} path @param {string | Uint8Array} data @param {import("node:fs").WriteFileOptions} [options] */
export function publishEvidenceFile(path, data, options = { flag: "wx" }) {
  const encoding = typeof options === "string" ? options : options?.encoding;
  if (encoding && !/^utf-?8$/i.test(encoding)) throw new PublicationError("invalid_encoding", "Evidence output encoding must be UTF8.");
  const checked = parseEvidenceJSON(data);
  assertSafeEvidence(checked.value);
  writeFileSync(path, checked.bytes, typeof options === "string" ? { flag: "wx" } : { ...options, flag: "wx" });
}

/** @param {string} path @param {unknown} value */
export function writeDiagnostic(path, value) {
  writeEvidence(path, sanitizeDiagnostic(value));
}
