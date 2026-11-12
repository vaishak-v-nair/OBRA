/** Synthetic publication-boundary tests; no model, browser, SQL or credentials. */
import test from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { mkdtempSync, existsSync, readFileSync, unlinkSync, rmdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { assertSafeEvidence, errorCategory, publishEvidenceFile, safeError, writeDiagnostic, writeEvidence } from "../tests/diagnostic-safety.mjs";
import { parseEvidenceJSON, PublicationError } from "../tests/strict-json.mjs";

const fixture = () => JSON.parse(readFileSync(new URL("../tests-fixtures/publication-endpoint.json", import.meta.url), "utf8"));
function owned(check) {
  const dir = mkdtempSync(join(tmpdir(), "orba-publication-test-")), path = join(dir, "proof.json");
  try { check(path); } finally { if (existsSync(path)) unlinkSync(path); rmdirSync(dir); }
}
function rejected(raw, code) {
  owned(path => {
    let error;
    try { publishEvidenceFile(path, raw); } catch (caught) { error = caught; }
    assert.ok(error instanceof PublicationError, "Expected the real production publication rejection.");
    assert.equal(error.code, code);
    assert.equal(existsSync(path), false, "Rejected payload created an artifact.");
  });
}
for (const [name, make] of [
  ["top-level", () => '{"revision":1,"revision":2}'],
  ["nested", () => '{"a":[{"b":{"epoch":1,"epoch":2}}]}'],
  ["escaped equivalent", () => '{"Cookie":"[REDACTED]","\\u0043ookie":"[REDACTED]"}'],
  ["surrogate equivalent", () => '{"😀":1,"\\ud83d\\ude00":2}'],
  ["earlier secret", () => '{"Cookie":'+JSON.stringify(randomUUID())+',"Cookie":"[REDACTED]"}'],
  ["later secret", () => '{"Cookie":"[REDACTED]","Cookie":'+JSON.stringify(randomUUID())+'}'],
  ["deeply nested", () => '['.repeat(30)+'{"id":1,"id":2}'+']'.repeat(30)],
]) test(`duplicate decoded JSON members rejected: ${name}`, () => rejected(make(), "duplicate_json_key"));

for (const [name, raw, code] of [
  ["truncated", '{"status":', "invalid_json"], ["trailing data", '{} false', "invalid_json"],
  ["trailing comma", '{"id":1,}', "invalid_json"], ["invalid escape", '{"x":"\\q"}', "invalid_json"],
  ["invalid UTF8", Buffer.from([0x7b,0x22,0x78,0x22,0x3a,0x22,0xc3,0x28,0x22,0x7d]), "invalid_encoding"],
  ["BOM", Buffer.from([0xef,0xbb,0xbf,0x7b,0x7d]), "invalid_json"],
  ["raw surrogate", '"'+String.fromCharCode(0xd800)+'"', "invalid_encoding"],
  ["escaped surrogate", '"\\ud800"', "invalid_encoding"],
  ["escaped surrogate key", '{"\\ud800":1}', "invalid_encoding"],
  ["non-finite", '{"duration":1e999}', "unsupported_value"],
  ["unsafe integer", '{"revision":9007199254740993}', "unsupported_value"],
]) test(`malformed or unsupported wire rejected: ${name}`, () => rejected(raw, code));

test("unique siblings, escaped punctuation and Unicode preserve exact valid bytes", () => owned(path => {
  const raw = Buffer.from('{\r\n "a":{"id":1}, "b":[{"id":2}], "text":"😀 { \\\"id\\\": 9 }"\r\n}\r\n');
  publishEvidenceFile(path, raw);
  assert.deepEqual(readFileSync(path), raw);
}));
test("alternate output encodings cannot change validated bytes", () => owned(path => {
  assert.throws(() => publishEvidenceFile(path, '{"status":"failed"}', { encoding: "utf16le" }), { code: "invalid_encoding" });
  assert.equal(existsSync(path), false);
}));
test("safe proposed Endpoint specification is publishable and unchanged", () => owned(path => {
  const value = fixture(), raw = JSON.stringify(value, null, 2);
  publishEvidenceFile(path, raw);
  assert.equal(readFileSync(path, "utf8"), raw);
  assert.deepEqual(JSON.parse(raw), value);
}));
for (const [name, mutate] of [
  ["bool version", v => { v.architecture.document.schema_version = true; }],
  ["wrong version", v => { v.architecture.document.schema_version = 2; }],
  ["missing member", v => { delete v.architecture.document.api_design.endpoints[0].purpose; }],
  ["extra member", v => { v.architecture.document.api_design.endpoints[0].extra = "unexpected"; }],
  ["wrong method", v => { v.architecture.document.api_design.endpoints[0].method = 1; }],
  ["wrong status", v => { v.architecture.document.api_design.endpoints[0].status = "implemented"; }],
  ["invalid key", v => { v.architecture.document.api_design.endpoints[0].key = "missing key"; }],
  ["invalid route", v => { v.architecture.document.api_design.endpoints[0].route = "/bad route"; }],
  ["invalid prose", v => { v.architecture.document.api_design.endpoints[0].purpose = null; }],
  ["oversize prose", v => { v.architecture.document.api_design.endpoints[0].purpose = "a".repeat(2001); }],
  ["invalid errors", v => { v.architecture.document.api_design.endpoints[0].error_behavior = [false]; }],
  ["oversize errors", v => { v.architecture.document.api_design.endpoints[0].error_behavior = Array(21).fill("Error"); }],
]) test(`domain exception rejects invalid Endpoint context: ${name}`, () => {
  const value=fixture(); mutate(value); rejected(JSON.stringify(value), "protected_field");
});
test("endpoint shape cannot exempt a header or credential container", () => {
  rejected(JSON.stringify({ headers: fixture() }), "protected_field");
  rejected(JSON.stringify({ credentials: fixture() }), "protected_field");
  rejected(JSON.stringify(fixture().architecture.document.api_design.endpoints[0]), "protected_field");
});
test("harmless authorization and authentication prose remain publishable", () => owned(path => {
  writeEvidence(path, { description: "Authorization limits edits. Authentication and access-control behavior are proposed requirements.", uncertainty: "[not yet implemented]" });
  assert.equal(JSON.parse(readFileSync(path, "utf8")).uncertainty, "[not yet implemented]");
}));
test("prose bounds count Unicode code points", () => owned(path => {
  const value=fixture(); value.architecture.document.api_design.endpoints[0].purpose="😀".repeat(2000);
  writeEvidence(path,value); assert.equal(existsSync(path),true);
}));
for (const field of ["Authorization","Cookie","Set-Cookie","session_token","csrf_token","worker_credential","api_key"]) {
  test(`actual protected nested field is rejected: ${field}`, () => rejected(JSON.stringify({ nested:[{[field]:randomUUID()}] }), "protected_field"));
}
test("real credential forms remain forbidden inside the domain prose exception", () => {
  for (const make of [() => `Bearer ${randomUUID()}`, () => `Basic ${Buffer.from('user:'+randomUUID()).toString('base64')}`, () => `orba_wkr_${randomUUID()}.`+randomUUID().replaceAll('-','').repeat(2), () => 'AIza'+randomUUID().replaceAll('-','')]) {
    const value=fixture(); value.architecture.document.api_design.endpoints[0].authorization=make();
    rejected(JSON.stringify(value),"unsafe_content");
  }
});
test("nested JSON attachments reject ambiguity, escaped secrets and invented ancestry", () => {
  rejected(JSON.stringify({ attachment:'{"id":1,"id":2}' }),"duplicate_json_key");
  rejected(JSON.stringify({ attachment:'{"\\u0043ookie":'+JSON.stringify(randomUUID())+'}' }),"protected_field");
  rejected(JSON.stringify({ attachment:JSON.stringify(fixture()) }),"protected_field");
});
test("safe nested JSON attachments preserve their original representation", () => owned(path => {
  const proof={attachment:'{ "revision" : 3, "status":"failed" }'}, raw=JSON.stringify(proof);
  publishEvidenceFile(path,raw); assert.equal(readFileSync(path,"utf8"),raw);
}));
test("object serialization hooks, getters and dropped data never open an artifact", () => {
  let invoked=false;
  const getter={}; Object.defineProperty(getter,"data",{enumerable:true,get(){invoked=true;return randomUUID();}});
  const bad=[{toJSON(){invoked=true;return {password:randomUUID()};}}, getter, {x:undefined}, {x:Infinity}, {x:BigInt(1)}, new Date(), new Proxy({},{}), Array(1), Object.assign([], {extra:1})];
  for(const value of bad) owned(path=>{assert.throws(()=>writeEvidence(path,value));assert.equal(existsSync(path),false);});
  assert.equal(invoked,false);
});
test("a rejection message and category never echo a synthetic canary", () => {
  const canary=randomUUID(); let error;
  try { parseEvidenceJSON('{"Cookie":'+JSON.stringify(canary)+','); } catch(caught){ error=caught; }
  if(String(error).includes(canary)) throw new Error("Rejected content escaped error projection");
  assert.equal(errorCategory(error),"evidence_publication_rejected");
  assert.equal(safeError(error).category,"evidence_publication_rejected");
});
test("nested diagnostics redact known secrets and preserve failed HTTP status", () => owned(path=>{
  const canary=randomUUID(); writeDiagnostic(path,{status:503,attachment:JSON.stringify({Cookie:canary}),echo:canary});
  const raw=readFileSync(path,"utf8"); if(raw.includes(canary)) throw new Error("Synthetic credential escaped diagnostic");
  assert.equal(JSON.parse(raw).status,503);
}));
test("ambiguous nested diagnostics withhold the complete record and preserve failure", () => owned(path=>{
  const canary=randomUUID(); writeDiagnostic(path,{status:"failed",attachment:'{"Cookie":'+JSON.stringify(canary)+',"Cookie":"[REDACTED]"}',echo:canary});
  const raw=readFileSync(path,"utf8"); if(raw.includes(canary)) throw new Error("Synthetic credential escaped withheld diagnostic");
  assert.equal(JSON.parse(raw).status,"failed"); assert.match(raw,/withheld/);
}));
test("depth is bounded without rejecting the root-zero boundary", () => {
  assertSafeEvidence(JSON.parse('['.repeat(80)+'[]'+']'.repeat(80)));
  rejected('['.repeat(81)+'[]'+']'.repeat(81),"excessive_depth");
});
for (const format of ["name-value", "capital-key-value", "pair", "response-header", "multiple-values"]) {
  test(`header representation protects values and echoes: ${format}`, () => owned(path => {
    const canary=randomUUID();
    const forms={"name-value":{name:"Authorization",value:canary},"capital-key-value":{Key:"Cookie",Value:canary},pair:{headers:[["Authorization",canary]]},"response-header":{response_headers:[{name:"Set-Cookie",value:canary}]},"multiple-values":{headers:{"Set-Cookie":[canary]}}};
    const input={status:"failed",payload:forms[format],echo:canary};
    assert.throws(()=>writeEvidence(path,input),{code:"protected_field"}); assert.equal(existsSync(path),false);
    writeDiagnostic(path,input);
    const raw=readFileSync(path,"utf8"); if(raw.includes(canary)) throw new Error("Synthetic header credential escaped diagnostic");
    assert.equal(JSON.parse(raw).status,"failed");
  }));
}
test("ordinary prose pairs do not become headers without a header container", () => owned(path=>{
  writeEvidence(path,["Authorization","Require an owning user for access."]);
  assert.equal(JSON.parse(readFileSync(path,"utf8"))[0],"Authorization");
}));
