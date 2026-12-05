"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, request } from "@/lib/api";
import type { RunDetail } from "@/lib/orchestration";
import { humanControls, operationLabel, type DispatchApproval, type HumanControlsState, type HumanMutation, type HumanMutationInput, type HumanOperation, type ReconciliationCase } from "@/lib/human-controls";
import { useSession } from "@/components/session";
import { Button } from "@/components/ui/button";
import type { SchedulerState } from "@/components/scheduler-status";

type DraftAction = { operation: HumanOperation; suffix: string; fields: Record<string, unknown>; title: string; explanation: string; expectedRevision: number };
type Pending = { requestId: string; operation: HumanOperation };
type Retry = DraftAction & { input: HumanMutationInput };
type RecoveryDraft = { decision: "keep_blocked" | "cancel_remaining" | "authorize_redispatch"; justification: string; risk: boolean };
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const operations: HumanOperation[] = ["run_policy", "request_approval", "decide_approval", "pause", "resume", "cancel", "open_reconciliation", "decide_reconciliation"];
const label = (value: string) => value.replaceAll("_", " ");
const stamp = (value: string) => <time dateTime={value}>{new Date(value).toLocaleString()}</time>;

export function HumanControls({ run, onChanged, mutationBlocked = false, onPendingChange }: { run: RunDetail; onChanged: () => Promise<void>; mutationBlocked?: boolean; onPendingChange: (value: boolean) => void }) {
  const { user, workspace } = useSession();
  const identity = `${user?.id}:${workspace?.id}:${run.project_id}:${run.id}`;
  return <HumanControlsBody key={identity} identity={identity} run={run} onChanged={onChanged} mutationBlocked={mutationBlocked} onPendingChange={onPendingChange} />;
}

function HumanControlsBody({ identity, run, onChanged, mutationBlocked, onPendingChange }: { identity: string; run: RunDetail; onChanged: () => Promise<void>; mutationBlocked: boolean; onPendingChange: (value: boolean) => void }) {
  const storage = `orba-human-request:${identity}`;
  const [saved, setSaved] = useState<HumanControlsState>();
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState(false);
  const [error, setError] = useState(""), [notice, setNotice] = useState("");
  const [pending, setPending] = useState<Pending | null>(null), [canRetry, setCanRetry] = useState(false);
  const [selectedTasks, setSelectedTasks] = useState<string[]>([]);
  const [reviewerRole, setReviewerRole] = useState<"owner" | "owner_admin">("owner_admin");
  const [ttl, setTtl] = useState("3600");
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [recoveries, setRecoveries] = useState<Record<string, RecoveryDraft>>({});
  const [ownership, setOwnership] = useState<SchedulerState>();
  const [flagLease, setFlagLease] = useState("");
  const [flagCause, setFlagCause] = useState<"operator_uncertainty" | "evidence_conflict">("operator_uncertainty");
  const [flagJustification, setFlagJustification] = useState("");
  const [confirmation, setConfirmation] = useState<DraftAction | null>(null);
  const [olderApprovals, setOlderApprovals] = useState<DispatchApproval[]>([]);
  const [olderCases, setOlderCases] = useState<ReconciliationCase[]>([]);
  const [approvalOffset, setApprovalOffset] = useState(20), [caseOffset, setCaseOffset] = useState(20);
  const [moreApprovals, setMoreApprovals] = useState(false), [moreCases, setMoreCases] = useState(false);
  const policyDirty = useRef(false), lock = useRef(false), life = useRef<AbortController | null>(null);
  const retry = useRef<Retry | null>(null), dialog = useRef<HTMLDialogElement>(null);
  const restoreFocus = useRef<HTMLElement | null>(null), errorFocus = useRef<HTMLDivElement>(null);
  const signal = () => life.current?.signal;
  const load = useCallback(async (abort?: AbortSignal) => {
    const value = await humanControls.get(run.project_id, run.id, abort);
    if (value.run_id !== run.id || value.snapshot_hash !== run.snapshot_hash || value.execution_performed !== false) throw new Error("Human-control records do not match this run. Refresh before any decision.");
    if (abort?.aborted) return;
    const leases = await request<SchedulerState>(`/api/v1/projects/${run.project_id}/orchestration-runs/${run.id}/scheduler`, { signal: abort });
    if (leases.run_id !== run.id || leases.snapshot_hash !== run.snapshot_hash || leases.execution_performed !== false) throw new Error("Ownership records did not match this run. Refresh before reporting uncertainty.");
    if (abort?.aborted) return;
    setSaved(value); setMoreApprovals(value.approval_history_more); setMoreCases(value.reconciliation_history_more);
    setOwnership(leases);
    setOlderApprovals([]); setOlderCases([]); setApprovalOffset(value.approvals.length); setCaseOffset(value.reconciliations.length);
    if (!policyDirty.current) {
      setSelectedTasks(value.task_gates.filter(gate => gate.required).map(gate => gate.task_id));
      setReviewerRole(value.policy?.reviewer_role ?? "owner_admin"); setTtl(String(value.policy?.approval_ttl_seconds ?? 3600));
    }
  }, [run.id, run.project_id, run.snapshot_hash]);
  useEffect(() => {
    const controller = new AbortController(); life.current = controller;
    void Promise.resolve().then(async () => {
      if (controller.signal.aborted) return;
      const raw = sessionStorage.getItem(storage);
      if (raw) { try { const value = JSON.parse(raw) as Pending; if (!uuid.test(value.requestId) || !operations.includes(value.operation)) throw new Error("Invalid reference"); setPending({ requestId: value.requestId, operation: value.operation }); } catch { sessionStorage.removeItem(storage); } }
      await load(controller.signal);
    }).catch((e: unknown) => { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Human controls could not load."); }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [load, run.revision, storage]);
  useEffect(() => { if (error) errorFocus.current?.focus(); }, [error]);
  useEffect(() => { onPendingChange(busy || !!pending); return () => onPendingChange(false); }, [busy, pending, onPendingChange]);
  useEffect(() => { if (confirmation) dialog.current?.showModal(); else dialog.current?.close(); }, [confirmation]);
  function clearPending() { sessionStorage.removeItem(storage); retry.current = null; setPending(null); setCanRetry(false); }
  function verifiedResult(result: HumanMutation, reference: Pending) {
    if (result.request_id !== reference.requestId || result.operation !== reference.operation || result.project_id !== run.project_id || result.run_id !== run.id || result.execution_performed !== false || !Number.isSafeInteger(result.run_revision) || (result.run_revision ?? 0) < 1) throw new Error("The saved decision receipt did not match this request. Keep its ID and refresh; no decision is certified here.");
  }
  async function observed() {
    const abort = signal();
    // Read persisted human state before the parent revision replaces our controller.
    // Failed reads remain blocked until the user explicitly requests recovery.
    await load(abort);
    if (!abort?.aborted) await onChanged();
  }
  async function action(operation: () => Promise<void>) {
    if (lock.current) return; lock.current = true; setBusy(true); setError(""); setNotice("");
    const abort = signal();
    try { await operation(); } catch (e) { if (!abort?.aborted) setError(e instanceof Error ? e.message : "The control action could not be confirmed. Your input stays here."); }
    finally { lock.current = false; if (!signal()?.aborted) setBusy(false); }
  }
  async function dispatch(spec: DraftAction, input?: HumanMutationInput) {
    if (mutationBlocked) return;
    if (!input && pending) return;
    const payload = input ?? { ...spec.fields, client_request_id: crypto.randomUUID(), expected_revision: spec.expectedRevision };
    const reference: Pending = { requestId: payload.client_request_id, operation: spec.operation };
    // Only account/workspace/project/run-scoped nonsecret IDs. Never persist justification or payload.
    retry.current = { ...spec, input: payload }; sessionStorage.setItem(storage, JSON.stringify(reference)); setPending(reference); setCanRetry(false);
    let committed = false;
    const abort = signal();
    try {
      const result = await humanControls.mutate(run.project_id, run.id, spec.suffix, spec.operation, payload, abort);
      if (abort?.aborted) return;
      verifiedResult(result, reference); committed = true; clearPending();
      setNotice(`${spec.title} was recorded at run revision ${result.run_revision}. This is a control-plane decision, not execution evidence.`);
      if (spec.operation === "run_policy") policyDirty.current = false;
      await observed();
    } catch (e) {
      if (abort?.aborted) return;
      if (!committed && e instanceof ApiError && ((e.status >= 400 && e.status < 500) || e.code === "request_not_dispatched")) clearPending();
      if (committed) throw new Error("The decision receipt was saved, but refreshed records could not be loaded. Refresh human controls before another action.");
      throw e;
    }
  }
  async function recover() {
    if (!pending) return;
    try {
      const result = await humanControls.recover(run.project_id, run.id, pending.requestId, signal());
      if (signal()?.aborted) return;
      verifiedResult(result, pending); clearPending(); setNotice("The original saved decision was recovered. No decision request was repeated."); await observed();
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) { setCanRetry(!!retry.current); setNotice(retry.current ? "No saved decision was found. You may explicitly retry the original payload with its original request ID; a later original commit will be deduplicated." : "No saved decision was found. The original payload was deliberately not stored in this browser. Keep the request ID and inspect the original tab or ask the local operator before another decision."); }
      else throw e;
    }
  }
  function confirm(spec: DraftAction) { if (pending || busy || mutationBlocked) return; restoreFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null; setConfirmation(spec); }
  function closeConfirmation() { setConfirmation(null); restoreFocus.current?.focus(); }
  function spec(operation: HumanOperation, suffix: string, fields: Record<string, unknown>, title: string, explanation: string): DraftAction {
    return { operation, suffix, fields, title, explanation, expectedRevision: saved?.run_revision ?? run.revision };
  }
  function decideApproval(approval: DispatchApproval, decision: "approve" | "reject" | "revoke") {
    const title = decision === "approve" ? "Approve dispatch" : decision === "reject" ? "Reject dispatch" : "Revoke dispatch approval";
    confirm(spec("decide_approval", `approvals/${approval.id}/decide`, { expected_approval_revision: approval.revision, decision, justification: notes[approval.id] ?? "" }, title, decision === "approve" ? "This authorizes future dispatch of this exact task snapshot under the saved policy. It does not execute or verify the task." : "This blocks future dispatch. Invalidating acknowledged ownership may require reconciliation; external effects are not reversed."));
  }
  function recoveryDraft(record: ReconciliationCase) { return recoveries[record.id] ?? { decision: "keep_blocked", justification: "", risk: false }; }
  function setRecovery(record: ReconciliationCase, value: Partial<RecoveryDraft>) { setRecoveries(previous => ({ ...previous, [record.id]: { ...recoveryDraft(record), ...value } })); }
  const disabled = busy || loading || !!error || !saved || !ownership || !!pending || mutationBlocked;
  const terminal = saved?.status === "cancelled";
  const approvals = [...(saved?.approvals ?? []), ...olderApprovals].filter((item, index, all) => all.findIndex(other => other.id === item.id) === index);
  const cases = [...(saved?.reconciliations ?? []), ...olderCases].filter((item, index, all) => all.findIndex(other => other.id === item.id) === index);
  const flaggable = (ownership?.dispatches ?? []).flatMap(dispatch => dispatch.leases.filter(lease => lease.acknowledged_at && !cases.some(record => record.lease_id === lease.id)).map(lease => ({ ...lease, task_id: dispatch.task_id, worker_name: dispatch.worker_name })));
  return <section className="human-controls" aria-label="Human controls" data-run-id={run.id}>
    <div className="pm-heading"><h3>Human controls</h3><span className="status-badge">Permission, not execution</span></div>
    <p>Human approval permits dispatch. Pause and cancellation govern this control plane; they do not prove a remote process stopped or external effects were reversed.</p>
    {loading && <p role="status">Loading saved human-control records…</p>}
    {error && <div role="alert" tabIndex={-1} ref={errorFocus} className="architect-error">{error}</div>}
    {notice && <p role="status" className="human-notice">{notice}</p>}
    <Button variant="outline" disabled={busy || loading} onClick={() => void action(observed)}>Refresh human controls</Button>
    {pending && <div className="architect-warning" aria-label="Unconfirmed human decision"><p>The {operationLabel(pending.operation)} outcome is unconfirmed. Another human mutation is blocked until it is resolved.</p><p>Request ID: <code>{pending.requestId}</code></p><Button variant="outline" disabled={busy} onClick={() => void action(recover)}>Check saved decision</Button>{canRetry && <Button variant="outline" disabled={busy} onClick={() => void action(async () => { if (retry.current) await dispatch(retry.current, retry.current.input); })}>Retry original decision</Button>}</div>}
    {saved && <>
      <p className="form-note">Observed by the server: {stamp(saved.observed_at)} · run revision {saved.run_revision}. Dates shown in your local time do not grant authority.</p>
      <section aria-label="Run controls" className="human-section">
        <h4>Run controls</h4><p data-testid="human-run-state">Scheduling state: {label(saved.status)}</p>
        {saved.status === "pause_requested" && <p className="architect-warning">Pause requested. New dispatch is blocked. Acknowledged ownership or unresolved effects remain; ORBA has not confirmed that a worker stopped.</p>}
        {saved.status === "paused" && <p>Dispatch is paused. Resume is a separate action after approvals and reconciliation allow it.</p>}
        {terminal && <p>Cancellation is terminal. No further dispatch is permitted; possible external effects and their history remain.</p>}
        {saved.permissions.control_run && !terminal && <div className="pm-actions">{saved.status === "awaiting_executor" && <Button variant="outline" disabled={disabled} onClick={() => confirm(spec("pause", "pause", {}, "Pause run", "Block new dispatch and acknowledgments. Existing acknowledged ownership may remain active or uncertain; a pause request is not proof that external work stopped."))}>Pause run</Button>}{saved.status === "paused" && <Button disabled={disabled} onClick={() => confirm(spec("resume", "resume", {}, "Resume dispatch", "Allow future scheduling only if current approvals, source bindings and reconciliation checks pass. No engineering work is started by this action."))}>Resume dispatch</Button>}</div>}
      </section>
      <section aria-label="Approval Center" className="human-section">
        <h4>Approval Center</h4>
        {saved.policy ? <p>Policy v{saved.policy.version} · {saved.policy.reviewer_role === "owner" ? "Owner review only" : "Owner or Admin review"}. Bound to this run and its immutable task snapshots.</p> : <p>No dispatch approval policy is bound to this run. Legacy-compatible scheduling applies. An Owner can explicitly designate sensitive tasks; ORBA does not infer trusted risk labels from AI text.</p>}
        {saved.permissions.configure_policy && !terminal && <details className="human-policy"><summary>Configure dispatch approval policy</summary><form className="standard-form" aria-label="Dispatch approval policy" onSubmit={event => {
          event.preventDefault(); const seconds = Number(ttl);
          if (!Number.isInteger(seconds) || seconds < 2 || seconds > 86400) { setError("Approval lifetime must be a whole number from 2 to 86400 seconds."); return; }
          confirm(spec("run_policy", "approval-policy", { rules: { require_all: false, categories: [], priorities: [], task_ids: selectedTasks }, reviewer_role: reviewerRole, approval_ttl_seconds: seconds }, "Apply dispatch approval policy", "This explicitly replaces the policy binding for this run only. Earlier approvals will not transfer. Outstanding ownership may be invalidated and acknowledged outcomes may need reconciliation. Project defaults and other runs are not changed."));
        }}><fieldset disabled={disabled}><legend>Tasks requiring human dispatch approval</legend><p className="form-note">Choose exact tasks. Empty selection protects none; it does not classify the plan as safe.</p>{run.tasks.map(task => <label className="human-checkbox" key={task.id}><input type="checkbox" checked={selectedTasks.includes(task.id)} onChange={event => { policyDirty.current = true; setSelectedTasks(old => event.target.checked ? [...old, task.id] : old.filter(id => id !== task.id)); }} />Require approval for {task.definition.title}</label>)}<label>Review authority<select value={reviewerRole} onChange={event => { policyDirty.current = true; setReviewerRole(event.target.value as typeof reviewerRole); }}><option value="owner_admin">Owner or Admin</option><option value="owner">Owner only</option></select></label><label>Approval lifetime in seconds<input type="number" min={2} max={86400} step={1} required value={ttl} onChange={event => { policyDirty.current = true; setTtl(event.target.value); }} /></label><Button type="submit">Apply dispatch approval policy</Button></fieldset></form></details>}
        <ul className="human-task-gates">{saved.task_gates.map(gate => {
          const task = run.tasks.find(item => item.id === gate.task_id), approval = gate.current_approval;
          return <li key={gate.task_id} data-testid="task-approval-gate" data-task-id={gate.task_id}>
            <h5>{task?.definition.title ?? gate.task_id}</h5><p>{gate.required ? approval ? approval.effective_status === "pending" ? "Pending approval" : `Dispatch approval: ${approval.effective_status}` : "Human dispatch approval required" : "No approval required by the bound policy"}</p><p className="form-note">{gate.reason}</p>
            {approval && <><p className="form-note">Request {approval.id} · revision {approval.revision} · policy v{approval.policy_version}. Expires {stamp(approval.expires_at)}.</p><details><summary>Exact approval source</summary><p>Architecture {approval.architecture_id} · v{approval.architecture_version} / r{approval.architecture_revision}</p><p>Run snapshot: <code>{approval.snapshot_hash}</code></p><p>Task snapshot: <code>{approval.task_hash}</code></p></details></>}
            {gate.required && !terminal && ((!approval || ["rejected", "revoked", "expired"].includes(approval.effective_status)) && saved.permissions.request_approval) && <Button disabled={disabled} variant="outline" onClick={() => void action(() => dispatch(spec("request_approval", "approvals", { task_id: gate.task_id }, "Request dispatch approval", "")))}>Request approval for {task?.key ?? gate.task_id}</Button>}
            {approval && !terminal && ((approval.effective_status === "pending" && saved.permissions.decide_approval) || (approval.effective_status === "approved" && saved.permissions.revoke_approval)) && <div className="human-decision"><label>Approval note for {task?.definition.title ?? gate.task_id}<textarea value={notes[approval.id] ?? ""} maxLength={2000} rows={2} disabled={disabled} onChange={event => setNotes(old => ({ ...old, [approval.id]: event.target.value }))} /></label><div className="pm-actions">{approval.effective_status === "pending" ? <><Button disabled={disabled} onClick={() => decideApproval(approval, "approve")}>Approve dispatch</Button><Button disabled={disabled} variant="outline" onClick={() => decideApproval(approval, "reject")}>Reject dispatch</Button></> : <Button disabled={disabled} variant="outline" onClick={() => decideApproval(approval, "revoke")}>Revoke dispatch approval</Button>}</div></div>}
          </li>;
        })}</ul>
        <details><summary>Approval decision history</summary>{approvals.length ? <ol className="human-history">{approvals.map(approval => <li key={approval.id} data-approval-id={approval.id}><strong>{label(approval.effective_status)}</strong> · task {run.tasks.find(task => task.id === approval.task_id)?.key ?? approval.task_id} · policy v{approval.policy_version}<p>Request {approval.id} · {stamp(approval.created_at)}</p>{approval.decisions.map(decision => <p key={decision.id}>{label(decision.decision)} by {decision.actor_id ?? "system"} ({decision.actor_role}) · {stamp(decision.created_at)}{decision.justification ? ` · ${decision.justification}` : ""}</p>)}</li>)}</ol> : <p>No dispatch approval decisions have been recorded. Architecture approval alone does not approve sensitive task dispatch.</p>}{moreApprovals && <Button variant="outline" disabled={busy} onClick={() => void action(async () => { const page = await humanControls.approvals(run.project_id, run.id, approvalOffset, signal()); if (!signal()?.aborted) { setOlderApprovals(old => [...old, ...page.items]); setApprovalOffset(page.next_offset ?? approvalOffset + page.items.length); setMoreApprovals(page.next_offset !== null); } })}>Load older approvals</Button>}</details>
      </section>
      <section aria-label="Reconciliation Panel" className="human-section"><h4>Reconciliation Panel</h4><p>Worker acknowledgment was received, but execution outcomes may be unknown. A recovery decision cannot manufacture implementation or verification evidence.</p>
        {saved.permissions.reconcile && flaggable.length > 0 && <details><summary>Report uncertain acknowledged ownership</summary><form className="standard-form" aria-label="Report ownership uncertainty" onSubmit={event => { event.preventDefault(); const lease = flaggable.find(item => item.id === flagLease); if (!lease || !flagJustification.trim()) return; confirm(spec("open_reconciliation", "reconciliations", { lease_id: lease.id, cause: flagCause, justification: flagJustification }, "Record ownership uncertainty", `This records a human report for lease ${lease.id}, fencing epoch ${lease.fence_epoch}. Ownership may be invalidated and future dispatch blocked. It does not prove a remote process stopped or establish an execution outcome.`)); }}><fieldset disabled={disabled}><label>Acknowledged lease<select required value={flagLease} onChange={event => setFlagLease(event.target.value)}><option value="">Choose exact acknowledged ownership</option>{flaggable.map(lease => <option key={lease.id} value={lease.id}>{run.tasks.find(task => task.id === lease.task_id)?.key ?? lease.task_id} · {lease.worker_name ?? lease.worker_id} · epoch {lease.fence_epoch} · {lease.id}</option>)}</select></label><label>Uncertainty cause<select value={flagCause} onChange={event => setFlagCause(event.target.value as typeof flagCause)}><option value="operator_uncertainty">Operator reports uncertainty</option><option value="evidence_conflict">Conflicting evidence reported</option></select></label><label>Uncertainty justification<textarea required maxLength={2000} rows={3} value={flagJustification} onChange={event => setFlagJustification(event.target.value)} /></label><Button type="submit" disabled={!flagLease || !flagJustification.trim()}>Review uncertainty report</Button></fieldset></form></details>}
        {!cases.length && <p>No uncertain acknowledged ownership has been recorded for this run. This does not establish that engineering work was executed.</p>}
        {cases.map(record => {
          const draft = recoveryDraft(record);
          return <article key={record.id} aria-label={`Reconciliation case ${record.id}`} data-case-id={record.id} className="human-case"><h5>{record.task_title}</h5><p>Case: {label(record.status)} · revision {record.revision}</p><p className="architect-warning">{record.status === "open" ? "New dispatch for this task is blocked until an authorized reconciliation decision." : "A human decision was recorded; the earlier execution outcome remains unknown."}</p><dl><dt>Previous worker</dt><dd>{record.worker_name} · {record.worker_id}</dd><dt>Previous lease</dt><dd>{record.lease_id}</dd><dt>Original fencing epoch</dt><dd>{record.original_fence_epoch}</dd><dt>Ownership state</dt><dd>{record.lease.state} · {record.lease.reason ?? record.cause}</dd><dt>Last accepted heartbeat</dt><dd>{record.lease.last_heartbeat_at ? stamp(record.lease.last_heartbeat_at) : "No heartbeat was recorded"}</dd><dt>Lease expiration</dt><dd>{stamp(record.lease.expires_at)}</dd></dl>
            <p>Known: a handoff was acknowledged. Unknown: whether any external effects occurred. Redispatch may duplicate external side effects.</p>
            {saved.permissions.reconcile && record.status === "open" && <form className="standard-form" aria-label={`Recovery decision for ${record.task_key}`} onSubmit={event => { event.preventDefault(); confirm(spec("decide_reconciliation", `reconciliations/${record.id}/decide`, { expected_case_revision: record.revision, previous_lease_id: record.lease_id, previous_fence_epoch: record.original_fence_epoch, decision: draft.decision, justification: draft.justification, risk_acknowledged: draft.risk }, "Record recovery decision", draft.decision === "authorize_redispatch" ? "Redispatch may duplicate external side effects. The previous execution outcome remains unknown. This records risk acceptance, preserves fencing and attempt limits, and requires a separate Resume before scheduling." : draft.decision === "cancel_remaining" ? "Cancel further scheduling without claiming external effects stopped or were reversed. The uncertainty and audit history remain." : "Keep this case unresolved and block redispatch. Your attributed justification is not proof of an execution outcome.")); }}><fieldset disabled={disabled}><label>Recovery action<select value={draft.decision} onChange={event => setRecovery(record, { decision: event.target.value as RecoveryDraft["decision"] })}><option value="keep_blocked">Keep blocked</option><option value="cancel_remaining">Cancel remaining work</option>{!terminal && <option value="authorize_redispatch">Authorize controlled redispatch</option>}</select></label><label>Recovery justification<textarea required maxLength={2000} minLength={1} rows={3} value={draft.justification} onChange={event => setRecovery(record, { justification: event.target.value })} /></label>{draft.decision === "authorize_redispatch" && <label className="human-checkbox"><input type="checkbox" required checked={draft.risk} onChange={event => setRecovery(record, { risk: event.target.checked })} />I acknowledge that redispatch may duplicate external side effects.</label>}<Button type="submit" disabled={!draft.justification.trim() || (draft.decision === "authorize_redispatch" && !draft.risk)}>Review recovery decision</Button></fieldset></form>}
            <details><summary>Recovery history and risk acceptance</summary>{record.decisions.length ? <ol className="human-history">{record.decisions.map(decision => <li key={decision.id}><strong>{label(decision.decision)}</strong> by {decision.actor_id} ({decision.actor_role}) · {stamp(decision.created_at)}<p>{decision.justification}</p><p>Recovery attempt {decision.recovery_attempt} · duplicate-effect risk acknowledged: {decision.risk_acknowledged ? "yes" : "no"}. This is not completion evidence.</p></li>)}</ol> : <p>No human recovery decision has been recorded.</p>}</details>
          </article>;
        })}{moreCases && <Button variant="outline" disabled={busy} onClick={() => void action(async () => { const page = await humanControls.reconciliations(run.project_id, run.id, caseOffset, signal()); if (!signal()?.aborted) { setOlderCases(old => [...old, ...page.items]); setCaseOffset(page.next_offset ?? caseOffset + page.items.length); setMoreCases(page.next_offset !== null); } })}>Load older reconciliation cases</Button>}
      </section>
    </>}
    <dialog ref={dialog} aria-label="Confirm human control decision" onCancel={closeConfirmation} onClose={closeConfirmation}><h4>{confirmation?.title}</h4><p>{confirmation?.explanation}</p><p className="form-note">Run {run.id} · expected revision {confirmation?.expectedRevision}. No engineering execution is certified.</p><div className="pm-actions"><Button autoFocus variant="outline" disabled={busy} onClick={closeConfirmation}>Keep current state</Button><Button disabled={busy || !!pending} onClick={() => { const selected = confirmation; closeConfirmation(); if (selected) void action(() => dispatch(selected)); }}>Confirm {confirmation?.title.toLowerCase()}</Button></div></dialog>
  </section>;
}
