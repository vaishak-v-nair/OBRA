"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, downloadArtifact } from "@/lib/api";
import { delivery, deliveryLabel, type DeliveryCheck, type DeliveryRecord } from "@/lib/delivery";
import type { RunDetail } from "@/lib/orchestration";
import { useSession } from "@/components/session";
import { Button } from "@/components/ui/button";

function failureMessage(code: string) {
  if (code === "provider_http_504") return "The provider returned HTTP 504. No source was accepted from that request. Its internal processing outcome is unknown; no automatic retry or replacement request occurs.";
  if (code === "provider_authentication_failed") return "The provider rejected authentication or access. Ask the operator to check configuration. No automatic retry occurs.";
  if (code === "provider_failed") return "The model request failed. No generated source was accepted, no code was executed, and no artifact was created for this attempt. Its one-request allowance is consumed; ORBA will not retry automatically.";
  if (code === "provider_outcome_unknown") return "The model request timed out or its outcome is unknown. The provider may have processed it, but ORBA accepted no source and executed no code for this attempt. No artifact is available. Its one-request allowance is consumed; ORBA will not retry automatically.";
  if (code === "provider_response_invalid") return "The model response did not satisfy the implementation contract. No source was accepted, no code was executed, and no artifact was created for this attempt. Its one-request allowance is consumed; ORBA will not retry automatically.";
  return `Attempt stopped: ${code}. Code may have run; inspect ownership, actual results and reconciliation before further action. No task completion is certified.`;
}

export function DeliveryPanel({ run, blocked = false, onObserved }: { run: RunDetail; blocked?: boolean; onObserved: (records: DeliveryRecord[]) => void }) {
  const { user, workspace } = useSession();
  const reviewer = workspace?.role === "owner" || workspace?.role === "admin";
  const storage = `orba-delivery:${user?.id}:${workspace?.id}:${run.project_id}:${run.id}`;
  const [records, setRecords] = useState<DeliveryRecord[]>([]);
  const [model, setModel] = useState("");
  const [configured, setConfigured] = useState(false);
  const [task, setTask] = useState("");
  const [checks, setChecks] = useState<DeliveryCheck[]>([{ name: "Example 1", stdin: "", stdout: "", exit_code: 0 }]);
  const [accepted, setAccepted] = useState(false);
  const [pending, setPending] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const life = useRef<AbortController | null>(null), lock = useRef(false);
  const eligible = run.tasks.filter(item => item.eligibility === "eligible" && item.execution_status === "awaiting_executor" && !records.some(record => record.contract.task_id === item.id));
  const selected = eligible.find(item => item.id === task);
  const load = useCallback(async (signal: AbortSignal) => {
    setLoading(true);
    try {
      const [saved, capability] = await Promise.all([delivery.list(run.project_id, run.id, signal), delivery.capability(run.project_id, signal)]);
      if (signal.aborted) return;
      if (saved.items.some(item => item.contract.run_id !== run.id || item.contract.snapshot_hash !== run.snapshot_hash)) throw new Error("Delivery source binding did not match. Refresh before proceeding.");
      setRecords(saved.items); onObserved(saved.items); setModel(capability.model ?? ""); setConfigured(capability.configured); setError("");
      setAccepted(false);
      setTask(previous => run.tasks.some(item => item.id === previous && item.eligibility === "eligible" && !saved.items.some(record => record.contract.task_id === item.id)) ? previous : "");
      const unresolved = sessionStorage.getItem(storage);
      if (unresolved && saved.items.some(item => item.request_id === unresolved)) { sessionStorage.removeItem(storage); setPending(""); setNotice("The original approval was found. No request was repeated."); }
      else if (unresolved) { setPending(unresolved); setNotice("No receipt for the unconfirmed request is visible yet. Keep its ID and ask the operator before another approval."); }
    } catch (failure) {
      if (!signal.aborted) { setRecords([]); onObserved([]); }
      throw failure;
    } finally { if (!signal.aborted) setLoading(false); }
  }, [run.project_id, run.id, run.snapshot_hash, run.tasks, storage, onObserved]);
  useEffect(() => {
    const controller = new AbortController(); life.current = controller;
    void Promise.resolve().then(() => load(controller.signal)).catch(e => { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Delivery information could not load."); });
    return () => controller.abort();
  }, [load]);
  async function action(operation: () => Promise<void>) {
    if (lock.current) return; lock.current = true; setBusy(true); setError("");
    try { await operation(); } catch (e) { if (!life.current?.signal.aborted) setError(e instanceof Error ? e.message : "The operation could not be confirmed."); }
    finally { lock.current = false; if (!life.current?.signal.aborted) setBusy(false); }
  }
  async function approve() {
    if (!selected || !accepted || pending || blocked || loading || !reviewer || !configured) return;
    const id = crypto.randomUUID(); setPending(id); sessionStorage.setItem(storage, id);
    try {
      await delivery.approve(run.project_id, run.id, { request_id: id, task_id: selected.id, expected_revision: run.revision, model, checks, acknowledge_scope: true }, life.current?.signal);
      sessionStorage.removeItem(storage); setPending(""); setAccepted(false);
      setNotice("Exact task and selected checks approved. The local operator must explicitly start the execution worker. No model request was made by this approval.");
      if (life.current) await load(life.current.signal);
    } catch (e) {
      if (e instanceof ApiError && ((e.status >= 400 && e.status < 500) || e.code === "request_not_dispatched")) { sessionStorage.removeItem(storage); setPending(""); }
      throw e;
    }
  }
  const disabled = busy || loading || !!pending || blocked || !!error;
  return <section className="delivery-panel" aria-label="Build a CLI artifact">
    <div className="pm-heading"><h3>Build a CLI artifact</h3><span className="status-badge">Local alpha · Python</span></div>
    <p>Turn one compatible, approved root task into <code>main.py</code>, a README and a downloadable ZIP. The execution worker uses an isolated container; independent QA checks the examples you approve.</p>
    <p className="form-note">This profile supports Python 3.12 standard library and stdin/stdout only. No dependencies, network, repository access or arbitrary commands. Selected checks do not establish complete task acceptance.</p>
    {error && <p role="alert" className="architect-error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <Button variant="outline" disabled={loading || busy} onClick={() => void action(async () => { if (life.current) await load(life.current.signal); })}>Check delivery status</Button>
    {loading && <p role="status">Loading approved deliveries…</p>}
    {pending && <p className="architect-warning">Approval outcome unconfirmed. Request ID: {pending}. Use Check delivery status; no automatic retry occurs.</p>}
    {!configured && !loading && <p className="architect-warning">Implementation model is not configured. The local operator must set an explicit model and server-side key. No generation is available yet.</p>}
    {reviewer && eligible.length > 0 && <form onSubmit={event => { event.preventDefault(); void action(approve); }}>
      <fieldset disabled={disabled || !configured || run.status !== "awaiting_executor" || !run.source_current}>
        <legend>Approve one exact delivery attempt</legend>
        <label htmlFor={`delivery-task-${run.id}`}>Compatible eligible task</label>
        <select id={`delivery-task-${run.id}`} required value={selected?.id ?? ""} onChange={event => { setTask(event.target.value); setAccepted(false); }}><option value="">Choose the exact task</option>{eligible.map(item => <option key={item.id} value={item.id}>{item.key}: {item.definition.title}</option>)}</select>
        {selected && <div><p>{selected.definition.description}</p><p>Architecture v{run.architecture_version} / r{run.architecture_revision} · snapshot <code>{run.snapshot_hash}</code></p><ul>{selected.definition.acceptance_criteria.map((criterion, index) => <li key={index}>{criterion}</li>)}</ul></div>}
        <p>Model: <strong>{model || "Not configured"}</strong> · fixed entry point: <code>python main.py</code></p>
        <p className="form-note">The exact task snapshot and selected examples will be sent to this model. Do not include secrets or private data without permission.</p>
        <p>Enter independent expected results. Whitespace and newlines are compared exactly.</p>
        {checks.map((check, index) => <fieldset key={index}><legend>Selected check {index + 1}</legend>
          <label>Name<input required maxLength={60} pattern="[a-zA-Z0-9 _-]+" value={check.name} onChange={event => setChecks(old => old.map((c, i) => i === index ? { ...c, name: event.target.value } : c))} /></label>
          <label>Standard input<textarea maxLength={8192} rows={3} value={check.stdin} onChange={event => setChecks(old => old.map((c, i) => i === index ? { ...c, stdin: event.target.value } : c))} /></label>
          <label>Expected standard output<textarea maxLength={8192} rows={3} value={check.stdout} onChange={event => setChecks(old => old.map((c, i) => i === index ? { ...c, stdout: event.target.value } : c))} /></label>
          <label>Expected exit code<input type="number" required min={0} max={125} value={check.exit_code} onChange={event => setChecks(old => old.map((c, i) => i === index ? { ...c, exit_code: Number(event.target.value) } : c))} /></label>
          {checks.length > 1 && <Button type="button" variant="outline" onClick={() => setChecks(old => old.filter((_, i) => i !== index))}>Remove check {index + 1}</Button>}
        </fieldset>)}
        {checks.length < 5 && <Button type="button" variant="outline" onClick={() => setChecks(old => [...old, { name: `Example ${old.length + 1}`, stdin: "", stdout: "", exit_code: 0 }])}>Add check</Button>}
        <label className="delivery-consent"><input type="checkbox" checked={accepted} onChange={event => setAccepted(event.target.checked)} />I reviewed this task and these checks. This grants one bounded model attempt; selected checks do not prove the whole task complete. Operator paid-call authorization is separate.</label>
        <Button type="submit" disabled={!accepted || !selected}>Approve one delivery attempt</Button>
      </fieldset>
    </form>}
    {!reviewer && <p>Owner or Admin approval is required. You can inspect authorized delivery records.</p>}
    {records.map(record => <article key={record.id} className="delivery-record">
      <h4>{run.tasks.find(item => item.id === record.contract.task_id)?.definition.title ?? record.contract.task_id}</h4>
      <p role="status">{deliveryLabel(record)}</p>
      <p className="form-note">Delivery {record.id} · approved by {record.contract.actor_id} · {new Date(record.contract.approved_at).toLocaleString()}</p>
      <p>Selected checks only. Broader task acceptance remains unassessed.</p>
      {record.attempt?.source && <p>{record.attempt.source.origin === "controlled_source" ? "CONTROLLED-SOURCE TESTING — no AI generation is certified." : "Gemini response accepted. Generation alone does not prove correctness."}</p>}
      {record.attempt && <p className="form-note">Assigned implementation worker: {record.attempt.worker.id}. Independent QA uses the approved examples, not the model’s completion claims.</p>}
      {record.attempt && <ul aria-label="Persisted delivery facts">
        <li>Generation adapter invoked: {record.attempt.facts.generation_requested ? "Observed; provider outcome is separate" : "Not confirmed"}</li>
        <li>Source accepted: {record.attempt.facts.source_accepted ? "Yes" : "Not confirmed"}</li>
        <li>Files materialized: {record.attempt.facts.files_materialized ? "Observed" : "Not confirmed"}</li>
        <li>Execution started: {record.attempt.facts.execution_started ? "Observed" : "Not confirmed"}</li>
        <li>Execution finished: {record.attempt.facts.execution_finished ? "Observed" : "Not confirmed"}</li>
        <li>Independent QA completed: {record.attempt.facts.qa_completed ? "Yes" : "Not confirmed"}</li>
        <li>Artifact integrity verified: {record.attempt.facts.artifact_verified ? "Yes" : "Not confirmed"}</li>
      </ul>}
      {record.attempt?.error_code && <p role="alert">{failureMessage(record.attempt.error_code)}</p>}
      {record.attempt?.qa && <div className="delivery-table"><table><caption>Actual independent QA results</caption><thead><tr><th>Check</th><th>Result</th><th>Process exit</th><th>Duration</th></tr></thead><tbody>{record.attempt.qa.results.map(result => <tr key={result.name}><td>{result.name}</td><td>{result.status}</td><td>{result.observed_exit_code ?? "Unknown"}</td><td>{result.duration_ms} ms</td></tr>)}</tbody></table></div>}
      {record.attempt?.facts.artifact_verified && record.attempt.artifact_id && <><p className="form-note">ZIP SHA-256: <code>{record.attempt.artifact_sha256}</code></p><p className="form-note">{record.attempt.artifact_download_available ? `Download window ends ${record.attempt.artifact_download_expires_at}.` : "The artifact download window has ended. Delivery history is retained; contact your operator."}</p><Button variant="outline" disabled={busy || !record.attempt.artifact_download_available} onClick={() => void action(async () => {
        const hash = await downloadArtifact(run.project_id, record.attempt!.artifact_id!, record.attempt!.artifact_sha256!, life.current?.signal);
        await delivery.confirmDownload(run.project_id, record.attempt!.artifact_id!, hash, life.current?.signal);
        if (life.current) await load(life.current.signal);
      })}>Download untrusted source ZIP</Button></>}
      {record.attempt && <details><summary>Recorded attempt history</summary><ol>{record.attempt.events.map(event => <li key={event.sequence}>#{event.sequence} {event.kind.replaceAll("_", " ")} · <time dateTime={event.occurred_at}>{new Date(event.occurred_at).toLocaleString()}</time></li>)}</ol></details>}
    </article>)}
  </section>;
}
