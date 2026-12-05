import { ApiError, request } from "./api";
import type { Page } from "./pm";

export type ApprovalState = "pending" | "approved" | "rejected" | "revoked" | "expired";
export type HumanOperation = "project_policy" | "run_policy" | "request_approval" | "decide_approval" | "pause" | "resume" | "cancel" | "open_reconciliation" | "decide_reconciliation";
export type PolicyRules = { require_all: boolean; categories: string[]; priorities: string[]; task_ids: string[] };
export type ApprovalPolicy = { id: string; workspace_id: string; project_id: string; run_id: string | null; version: number; rules: PolicyRules; reviewer_role: "owner" | "owner_admin"; approval_ttl_seconds: number; created_by: string; created_at: string };
export type ApprovalDecision = { id: string; approval_id: string; run_id: string; project_id: string; decision: "approve" | "reject" | "revoke" | "expire"; actor_id: string | null; actor_role: "owner" | "admin" | "system"; justification: string; expected_revision: number; created_at: string };
export type DispatchApproval = { id: string; run_id: string; project_id: string; workspace_id: string; task_id: string; policy_id: string; policy_version: number; architecture_id: string; architecture_version: number; architecture_revision: number; snapshot_hash: string; task_hash: string; status: ApprovalState; effective_status: ApprovalState; revision: number; created_by: string; created_at: string; expires_at: string; decisions: ApprovalDecision[] };
export type ReconciliationDecision = { id: string; case_id: string; run_id: string; project_id: string; decision: "keep_blocked" | "cancel_remaining" | "authorize_redispatch"; actor_id: string; actor_role: "owner" | "admin"; justification: string; risk_acknowledged: boolean; recovery_attempt: number; expected_revision: number; created_at: string };
export type HumanLease = { id: string; dispatch_id: string; task_id: string; run_id: string; project_id: string; workspace_id: string; worker_id: string; credential_version: number; fence_epoch: number; state: "claimed" | "acknowledged" | "expired" | "released" | "revoked" | "cancelled"; created_at: string; acknowledge_by: string; expires_at: string; max_expires_at: string; acknowledged_at: string | null; last_heartbeat_at: string | null; ended_at: string | null; reason: string | null };
export type ReconciliationCase = { id: string; run_id: string; project_id: string; workspace_id: string; task_id: string; dispatch_id: string; lease_id: string; worker_id: string; original_fence_epoch: number; cause: string; status: "open" | "redispatch_authorized" | "cancelled"; revision: number; source_event_id: string; effects_unknown: boolean; created_at: string; updated_at: string; task_key: string; task_title: string; worker_name: string; lease: HumanLease; decisions: ReconciliationDecision[] };
export type TaskGate = { task_id: string; task_hash: string; required: boolean; reason: string; current_approval: DispatchApproval | null };
export type HumanPermissions = { configure_policy: boolean; request_approval: boolean; decide_approval: boolean; revoke_approval: boolean; reconcile: boolean; control_run: boolean };
export type HumanControlsState = { run_id: string; run_revision: number; status: "awaiting_executor" | "pause_requested" | "paused" | "cancelled"; snapshot_hash: string; observed_at: string; policy: ApprovalPolicy | null; task_gates: TaskGate[]; approvals: DispatchApproval[]; reconciliations: ReconciliationCase[]; permissions: HumanPermissions; approval_history_more: boolean; reconciliation_history_more: boolean; execution_performed: false };
export type HumanMutation = { request_id: string; project_id: string; run_id: string | null; run_revision: number | null; policy_version: number | null; operation: HumanOperation; resource_id: string | null; replayed: boolean; execution_performed: false };
export type HumanMutationInput = { client_request_id: string; expected_revision: number } & Record<string, unknown>;

const base = (project: string, run: string) => `/api/v1/projects/${project}/orchestration-runs/${run}`;
export const operationLabel = (operation: HumanOperation) => ({ project_policy: "project policy", run_policy: "dispatch policy", request_approval: "approval request", decide_approval: "approval decision", pause: "pause request", resume: "resume request", cancel: "cancellation", open_reconciliation: "uncertainty report", decide_reconciliation: "recovery decision" })[operation];

async function read<T>(path: string, signal?: AbortSignal): Promise<T> {
  try { return await request<T>(path, { signal }); }
  catch (error) {
    if (error instanceof ApiError && error.status === 0) throw new ApiError("Human-control records could not be loaded. Reconnect and refresh; this lookup submits no decision.", 0, "human_read_unavailable");
    throw error;
  }
}

export const humanControls = {
  get: (project: string, run: string, signal?: AbortSignal) => read<HumanControlsState>(`${base(project, run)}/human-controls`, signal),
  recover: (project: string, run: string, id: string, signal?: AbortSignal) => read<HumanMutation>(`${base(project, run)}/human-mutations/${id}`, signal),
  approvals: (project: string, run: string, offset: number, signal?: AbortSignal) => read<Page<DispatchApproval>>(`${base(project, run)}/approvals?limit=20&offset=${offset}`, signal),
  reconciliations: (project: string, run: string, offset: number, signal?: AbortSignal) => read<Page<ReconciliationCase>>(`${base(project, run)}/reconciliations?limit=20&offset=${offset}`, signal),
  mutate: async (project: string, run: string, suffix: string, operation: HumanOperation, input: HumanMutationInput, signal?: AbortSignal) => {
    try { return await request<HumanMutation>(`${base(project, run)}/${suffix}`, { method: "POST", body: JSON.stringify(input), signal }); }
    catch (error) {
      if (error instanceof ApiError && error.status === 0) throw new ApiError(error.code === "request_not_dispatched"
        ? `ORBA could not prepare the ${operationLabel(operation)}. No decision request was sent. Your input stays here.`
        : `The ${operationLabel(operation)} outcome is unconfirmed. Use Check saved decision before another action. Your input stays here; ORBA will not retry automatically.`, 0, error.code);
      if (error instanceof ApiError && error.status >= 500) throw new ApiError(`The ${operationLabel(operation)} could not be confirmed. Check saved decision before trying again. Your input stays here.`, error.status, error.code);
      throw error;
    }
  },
};
