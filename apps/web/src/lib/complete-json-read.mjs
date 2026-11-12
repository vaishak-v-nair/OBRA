/** Saved PRD detail is finite JSON, not a streaming API.
 * ProductDocument <=512KiB; the complete generation input <=48,000 characters
 * (including bounded context nodes), plus metadata fit conservatively in2MiB.
 * Never applies to generation POSTs or arbitrary proxy streams. */
export const SAVED_PLAN_MAX_BYTES = 2 * 1024 * 1024;

/** Read and validate the entire body before publishing successful HTTP headers.
 * @param {Response} response @param {number} [limit] */
export async function completeJsonRead(response, limit = SAVED_PLAN_MAX_BYTES) {
  if (!response.body) throw new Error("saved_plan_response_body_missing");
  const reader = response.body.getReader();
  const chunks = []; let length = 0;
  try {
    while (true) {
      const part = await reader.read();
      if (part.done) break;
      length += part.value.byteLength;
      if (length > limit) { await reader.cancel(); throw new Error("saved_plan_response_size_limit"); }
      chunks.push(part.value);
    }
  } finally { reader.releaseLock(); }
  const bytes = new Uint8Array(length); let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
  JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  return bytes.buffer;
}
