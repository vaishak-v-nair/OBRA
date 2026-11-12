// Opt-in diagnostic preload. Original HTTP operations/headers/bodies are unchanged.
import http from 'node:http';
import dc from 'node:diagnostics_channel';
import { performance } from 'node:perf_hooks';
import { randomUUID } from 'node:crypto';
import { errorMonitor } from 'node:events';
import { createObservationWriter, routeTemplate, requestId, transportCode } from './observation.mjs';

export function install(directory) {
  const writer = createObservationWriter(directory, 'node_http_observer');
  const originalRequest = http.request, originalEmit = http.Server.prototype.emit;
  const upstream = new WeakMap(), subscriptions = [];
  function info(method, path, id) {
    const route = routeTemplate(path, method);
    return route ? { method, route, request_id: requestId(id), local_request_id: randomUUID() } : null;
  }
  const elapsed = started => performance.now() - started;
  http.request = function (...args) {
    const req = Reflect.apply(originalRequest, this, args);
    let url;
    try { url = new URL(`http://${req.getHeader('host')}`); } catch { return req; }
    if (!['localhost', '127.0.0.1'].includes(url.hostname) || !['3001', '8001'].includes(url.port)) return req;
    const row = info(req.method, req.path, req.getHeader('x-orba-request-id'));
    if (!row) return req;
    const started = performance.now();
    writer.publish('client_request_created', row);
    req.once('finish', () => writer.publish('client_request_sent', { ...row, elapsed_ms: elapsed(started), reused_socket: req.reusedSocket === true }));
    // Monitor without consuming an otherwise unhandled error or changing its semantics.
    req.once(errorMonitor, error => writer.publish('client_request_error', { ...row, error_code: transportCode(error), elapsed_ms: elapsed(started) }));
    req.once('response', response => {
      const fields = { ...row, status: response.statusCode ?? null };
      writer.publish('client_response_headers', { ...fields, elapsed_ms: elapsed(started) });
      response.once('end', () => writer.publish('client_body_end', { ...fields, complete: response.complete, elapsed_ms: elapsed(started) }));
      response.once('aborted', () => writer.publish('client_body_aborted', { ...fields, complete: response.complete, elapsed_ms: elapsed(started) }));
      response.once(errorMonitor, error => writer.publish('client_body_error', { ...fields, error_code: transportCode(error), elapsed_ms: elapsed(started) }));
    });
    return req;
  };
  http.Server.prototype.emit = function (event, ...args) {
    if (event === 'listening') {
      const address = this.address();
      if (address && typeof address === 'object' && address.port === 3001) writer.publish('server_listening', { port: address.port });
    }
    if (event === 'request') {
      const [req, res] = args;
      const row = req.socket.localPort === 3001 ? info(req.method, req.url, req.headers['x-orba-request-id']) : null;
      if (row) {
        const started = performance.now();
        writer.publish('server_request_received', row);
        const responseFields = () => ({ ...row, request_id: requestId(res.getHeader('x-orba-request-id')) ?? row.request_id, status: res.statusCode, elapsed_ms: elapsed(started), complete: res.writableFinished });
        res.once('finish', () => writer.publish('server_response_finished', responseFields()));
        res.once('close', () => writer.publish('server_response_closed', responseFields()));
        req.once('aborted', () => writer.publish('server_request_aborted', { ...row, elapsed_ms: elapsed(started) }));
      }
    }
    return Reflect.apply(originalEmit, this, [event, ...args]);
  };
  function upstreamInfo(request) {
    if (upstream.has(request)) return upstream.get(request);
    let origin;
    try { origin = new URL(String(request.origin)); } catch { return null; }
    if (origin.hostname !== '127.0.0.1' || origin.port !== '8001') return null;
    let id = null;
    if (typeof request.headers === 'string') {
      const match = /(?:^|\r\n)x-orba-request-id: ([0-9a-f-]{36})(?:\r\n|$)/i.exec(request.headers);
      id = match ? requestId(match[1]) : null;
    } else if (Array.isArray(request.headers)) {
      for (let index = 0; index < request.headers.length; index += 2) if (String(request.headers[index]).toLowerCase() === 'x-orba-request-id') id = requestId(request.headers[index + 1]);
    }
    const row = info(request.method, request.path, id);
    if (row) upstream.set(request, { row, started: performance.now() });
    return upstream.get(request) ?? null;
  }
  for (const [channel, event] of [['undici:request:create', 'upstream_request_created'], ['undici:request:bodySent', 'upstream_request_sent'], ['undici:request:headers', 'upstream_response_headers'], ['undici:request:trailers', 'upstream_body_complete'], ['undici:request:error', 'upstream_error']]) {
    const subscriber = message => {
      const observed = message?.request ? upstreamInfo(message.request) : null;
      if (observed) writer.publish(event, { ...observed.row, elapsed_ms: elapsed(observed.started), status: message.response?.statusCode ?? null, error_code: message.error ? transportCode(message.error) : null });
    };
    dc.subscribe(channel, subscriber); subscriptions.push([channel, subscriber]);
  }
  writer.publish('process_started');
  const exiting = code => writer.publish('process_exit', { exit_code: code });
  process.once('exit', exiting);
  return { writer, uninstall() { http.request = originalRequest; http.Server.prototype.emit = originalEmit; process.off('exit', exiting); for (const [channel, subscriber] of subscriptions) dc.unsubscribe(channel, subscriber); } };
}
if (process.env.ORBA_OBSERVATION_DIR) install(process.env.ORBA_OBSERVATION_DIR);
