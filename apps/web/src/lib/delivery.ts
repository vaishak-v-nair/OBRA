import { request } from "./api";

export type DeliveryCheck = { name: string; stdin: string; stdout: string; exit_code: number };
export type DeliveryRecord = {
  id: string; request_id: string; spec_hash: string;
  contract: { task_id: string; run_id: string; snapshot_hash: string; model: string; actor_id: string; approved_at: string; expires_at: string; checks: DeliveryCheck[]; profile: string };
  attempt: null | { id: string; state: string; error_code: string | null; artifact_id: string | null; artifact_sha256: string | null; artifact_download_available: boolean; artifact_download_expires_at: string | null;
    worker: { id: string; lease_id: string; fence_epoch: number };
    source: null | { origin: "gemini_response" | "controlled_source"; hashes: Record<string, string> };
    facts: { source_accepted: boolean; generation_requested: boolean; files_materialized: boolean; execution_started: boolean; execution_finished: boolean; qa_completed: boolean; artifact_verified: boolean; download_verified: boolean };
    evidence_status: "complete" | "not_verified";
    qa: null | { all_checks_passed: boolean; broader_acceptance: "unassessed"; results: { name: string; status: string; observed_exit_code: number | null; duration_ms: number; container_started: boolean }[] };
    events: { sequence: number; kind: string; occurred_at: string }[] };
};

function checkedRecords(value: { items: DeliveryRecord[] }) {
  const invalid = () => { throw new Error("Saved delivery evidence is missing or incomplete. No successful delivery was confirmed. Use Check delivery status to recover explicitly."); };
  if (!value || !Array.isArray(value.items)) invalid();
  for (const record of value.items) {
    if (!record || typeof record.id !== "string" || !record.contract || typeof record.contract.task_id !== "string" || typeof record.contract.snapshot_hash !== "string") invalid();
    const attempt = record.attempt;
    if (attempt === null) continue;
    if (!attempt || !attempt.facts || !Array.isArray(attempt.events) || typeof attempt.state !== "string") invalid();
    if (!attempt.worker || typeof attempt.worker.id !== "string" || !Number.isInteger(attempt.worker.fence_epoch) || attempt.worker.fence_epoch < 1) invalid();
    for (const key of ["source_accepted", "generation_requested", "files_materialized", "execution_started", "execution_finished", "qa_completed", "artifact_verified", "download_verified"] as const) {
      if (typeof attempt.facts[key] !== "boolean") invalid();
    }
    if (attempt.qa && (!Array.isArray(attempt.qa.results) || !attempt.qa.results.length)) invalid();
    if (attempt.facts.artifact_verified && (!attempt.qa?.all_checks_passed || !attempt.source || !attempt.artifact_id || !attempt.artifact_sha256)) invalid();
  }
  return value;
}

export function deliveryLabel(record: DeliveryRecord) {
  const attempt = record.attempt;
  if (!attempt) return "Approved · awaiting execution worker";
  if (attempt.facts.download_verified) return "Delivered · authenticated browser reported a checksum-verified download";
  if (attempt.facts.artifact_verified) return "Verified and deliverable · approved examples only";
  if (attempt.state === "checks_passed") return "Outcome unknown · saved verification evidence is incomplete";
  if (attempt.state === "checks_failed") return "Verification failed · no deliverable artifact";
  if (attempt.state === "uncertain") return "Outcome unknown · inspect evidence before recovery";
  if (attempt.state === "failed") return attempt.error_code?.startsWith("provider_") ? "Provider failed · no deliverable artifact" : "Verification incomplete · no deliverable artifact";
  if (attempt.state === "code_received") return "Generated but unverified";
  if (attempt.state === "qa_running") return "In progress · independent verification requested";
  return "In progress · one request allowance reserved; generation is not yet confirmed";
}
const base = (project: string, run: string) => `/api/v1/projects/${project}/orchestration-runs/${run}/deliveries`;
export const delivery = {
  list: async (project: string, run: string, signal?: AbortSignal) => checkedRecords(await request<{ items: DeliveryRecord[] }>(base(project, run), { signal })),
  capability: (project: string, signal?: AbortSignal) => request<{ model: string | null; configured: boolean; scope: string }>(`/api/v1/projects/${project}/delivery-capability`, { signal }),
  approve: (project: string, run: string, input: { request_id: string; task_id: string; expected_revision: number; model: string; checks: DeliveryCheck[]; acknowledge_scope: true }, signal?: AbortSignal) => request<DeliveryRecord>(base(project, run), { method: "POST", body: JSON.stringify(input), signal }),
  confirmDownload: (project: string, artifact: string, sha256: string, signal?: AbortSignal) => request(`/api/v1/projects/${project}/delivery-artifacts/${artifact}/receipt`, { method: "POST", body: JSON.stringify({ request_id: crypto.randomUUID(), sha256 }), signal }),
};
