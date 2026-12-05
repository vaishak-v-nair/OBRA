/** UTF8 evidence wire contract. Parsing must not silently discard object members. */
export class PublicationError extends Error {
  /** @param {string} code @param {string} message */
  constructor(code, message) { super(message); this.name = "PublicationError"; this.code = code; }
}

/** @param {string} value */
export function wellFormed(value) { return Buffer.from(value, "utf8").toString("utf8") === value; }

/** Native JSON grammar plus a linear decoded-member uniqueness scan.
 * Return the owned bytes that were checked, never a replacement serialization.
 * @param {string | Uint8Array} input */
export function parseEvidenceJSON(input) {
  let bytes, text, value;
  try {
    if (typeof input === "string") {
      if (!wellFormed(input)) throw new Error();
      bytes = Buffer.from(input, "utf8");
    } else if (input instanceof Uint8Array) bytes = Buffer.from(input);
    else throw new Error();
    // Keep a BOM so the JSON grammar rejects it instead of silently dropping it.
    text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
  } catch { throw new PublicationError("invalid_encoding", "Evidence has invalid or unsupported UTF8 encoding."); }
  try { value = JSON.parse(text); }
  catch { throw new PublicationError("invalid_json", "Evidence is malformed JSON."); }

  /** @type {Array<{ keys: Set<string> | null, keyExpected: boolean }>} */
  const stack = [];
  // The native parser has already checked escapes, separators and nesting grammar.
  for (const match of text.matchAll(/"(?:[^"\\]|\\[\s\S])*"|[{}\[\],]/g)) {
    const token = match[0], scope = stack.at(-1);
    if (token[0] === '"' && scope?.keys && scope.keyExpected) {
      const key = JSON.parse(token);
      if (scope.keys.has(key)) throw new PublicationError("duplicate_json_key", "Evidence contains duplicate JSON object keys.");
      scope.keys.add(key); scope.keyExpected = false;
    } else if (token === "{" || token === "[") {
      stack.push({ keys: token === "{" ? new Set() : null, keyExpected: true });
      if (stack.length > 81) throw new PublicationError("excessive_depth", "Evidence exceeds the safe publication depth.");
    } else if (token === "}" || token === "]") stack.pop();
    else if (token === "," && scope?.keys) scope.keyExpected = true;
  }
  return { bytes, value };
}

/** JSON-shaped attachments are inspected as JSON, not as escaped free text.
 * Bracketed diagnostic placeholders such as [REDACTED] are ordinary strings.
 * @param {string} text */
export function looksLikeJSON(text) { return /^\s*(?:\{\s*(?:["}]|$)|\[\s*(?:["{\[\]0-9-]|true\b|false\b|null\b|$))/.test(text); }
