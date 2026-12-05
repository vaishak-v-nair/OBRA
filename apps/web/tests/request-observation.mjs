/** Playwright metadata adapters. No browser creation, header mutation or retry. */
import { performance } from "node:perf_hooks";
import { randomUUID } from "node:crypto";
import { createObservationWriter, requestId, routeTemplate, transportCode } from "./observation.mjs";

let apiWriter, pageWriter;
export function configuredWriter(source) {
  const directory = process.env.ORBA_OBSERVATION_DIR;
  if (!directory) return null;
  if (source === "node_api_client") return apiWriter ??= createObservationWriter(directory, source);
  return pageWriter ??= createObservationWriter(directory, "browser_page_observer");
}
export async function observeAPICall(invoke, path, id, writer = configuredWriter("node_api_client")) {
  const route = routeTemplate(path, "GET"), started = performance.now(), local_request_id = randomUUID();
  const info = { request_id: requestId(id), local_request_id, method: "GET", route };
  if (route) writer?.publish("api_client_invoked", info);
  try {
    const response = await invoke(); // Exactly one SDK invocation, no automatic retry.
    if (route) writer?.publish("api_client_returned", { ...info, status: response.status(), error_code: response.status() >= 400 ? "http_error" : null, elapsed_ms: performance.now() - started });
    return response;
  } catch (error) {
    if (route) writer?.publish("api_client_failed", { ...info, error_code: transportCode(error), elapsed_ms: performance.now() - started });
    throw error; // Existing caller replaces unsafe SDK call logs before reporting.
  }
}
/** UI POST remains a browser-page observation, never a Node API dispatch claim.
 * Its server-generated correlation ID becomes known only if headers return. */
export function observePolicyPOST(page, path, writer = configuredWriter("browser_page_observer")) {
  if (!writer) return async () => {};
  const local = new WeakMap(), pending = new Set();
  const target = request => request.method() === "POST" && routeTemplate(request.url(), "POST") === routeTemplate(path, "POST") && new URL(request.url()).pathname === path;
  const started = request => {
    if (!target(request)) return;
    const value = { local_request_id: randomUUID(), request_id: null, method: "POST", route: routeTemplate(path, "POST"), start: performance.now() };
    local.set(request, value);
    writer.publish("page_request_observed", { local_request_id: value.local_request_id, request_id: null, method: "POST", route: value.route });
  };
  const finished = response => {
    const entry = local.get(response.request()); if (!entry) return;
    const task = (async () => {
      let id = null;
      try { id = requestId(await response.headerValue("x-orba-request-id")); } catch { /* unavailable, not invented */ }
      const { start, ...info } = entry;
      writer.publish("page_response_observed", { ...info, request_id: id, status: response.status(), elapsed_ms: performance.now() - start });
    })().catch(() => writer.publish("page_request_failed", { local_request_id: entry.local_request_id, method: "POST", route: entry.route, error_code: "other", elapsed_ms: performance.now() - entry.start }));
    pending.add(task); void task.finally(() => pending.delete(task));
  };
  const failed = request => {
    const entry = local.get(request); if (!entry) return;
    const { start, ...info } = entry;
    writer.publish("page_request_failed", { ...info, elapsed_ms: performance.now() - start, error_code: "other" });
  };
  page.on("request", started); page.on("response", finished); page.on("requestfailed", failed);
  return async () => {
    page.off("request", started); page.off("response", finished); page.off("requestfailed", failed);
    await Promise.all(pending);
  };
}
