import test from "node:test";
import assert from "node:assert/strict";
import { completeJsonRead, SAVED_PLAN_MAX_BYTES } from "../src/lib/complete-json-read.mjs";

test("finite JSON bytes are preserved exactly", async () => {
  const body = JSON.stringify({ text: "Unicode \u0915\u00e9", revision: 2 });
  const bytes = await completeJsonRead(new Response(body));
  assert.equal(new TextDecoder().decode(bytes), body);
});
test("body failure after successful response headers is rejected", async () => {
  let reads = 0;
  const stream = new ReadableStream({ pull(controller) { if (!reads++) controller.enqueue(new TextEncoder().encode('{"partial":')); else controller.error(new Error("controlled transport cut")); } });
  const response = new Response(stream, { status: 200 });
  assert.equal(response.status, 200);
  await assert.rejects(completeJsonRead(response), /controlled transport cut/);
});
test("invalid or empty JSON cannot be published as a complete saved read", async () => {
  await assert.rejects(completeJsonRead(new Response('{"partial":')), SyntaxError);
  await assert.rejects(completeJsonRead(new Response("")), SyntaxError);
});
test("invalid UTF8 is rejected before success publication", async () => {
  await assert.rejects(completeJsonRead(new Response(new Uint8Array([0xff, 0xfe]))), TypeError);
});
test("exact response byte boundary passes and the next byte fails", async () => {
  assert.equal(new TextDecoder().decode(await completeJsonRead(new Response('"ok"'), 4)), '"ok"');
  await assert.rejects(completeJsonRead(new Response('"ok" '), 4), /size_limit/);
  assert.equal(SAVED_PLAN_MAX_BYTES, 2 * 1024 * 1024);
});
test("overflow cancels the underlying stream without publishing a partial prefix", async () => {
  let cancelled = false;
  const stream = new ReadableStream({ start(c) { c.enqueue(new Uint8Array(17)); }, cancel() { cancelled = true; } });
  await assert.rejects(completeJsonRead(new Response(stream), 16), /size_limit/);
  assert.equal(cancelled, true);
});
