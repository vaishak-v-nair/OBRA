import { request } from "./api";

export type DeliveryCheck = { name: string; stdin: string; stdout: string; exit_code: number };
export type DeliveryRecord = {
  id: string; request_id: string; spec_hash: string;
  contract: { task_id: string; run_id: string; snapshot_hash: string; model: string; actor_id: string; approved_at: string; expires_at: string; checks: DeliveryCheck[]; profile: string };
  attempt: null | { id: string; state: string; error_code: string | null; artifact_id: string | null; artifact_sha256: string | null; artifact_download_available: boolean; artifact_download_expires_at: string | null;
    qa: null | { all_checks_passed: boolean; broader_acceptance: "unassessed"; results: { name: string; status: string; observed_exit_code: number | null; duration_ms: number; container_started: boolean }[] };
    events: { sequence: number; kind: string; occurred_at: string }[] };
};
const base = (project: string, run: string) => `/api/v1/projects/${project}/orchestration-runs/${run}/deliveries`;
export const delivery = {
  list: (project: string, run: string, signal?: AbortSignal) => request<{ items: DeliveryRecord[] }>(base(project, run), { signal }),
  capability: (project: string, signal?: AbortSignal) => request<{ model: string | null; configured: boolean; scope: string }>(`/api/v1/projects/${project}/delivery-capability`, { signal }),
  approve: (project: string, run: string, input: { request_id: string; task_id: string; expected_revision: number; model: string; checks: DeliveryCheck[]; acknowledge_scope: true }, signal?: AbortSignal) => request<DeliveryRecord>(base(project, run), { method: "POST", body: JSON.stringify(input), signal }),
};
