# Product blocker register

Stage05C remains PARTIAL. Historical failures and evidence are unchanged. This register is a product/release decision aid, not a new verification stage.

| ID | Known fact | Impact / trigger for renewed work | Next action |
|---|---|---|---|
| CONTROL-TRANSPORT | Intermittent Node API GET ECONNRESET remains unexplained; latest historical Gate A failed. | Investigate only if actual delivery workflow or an applicable release check fails. | Keep visible errors and explicit Check status; no automatic HTTP retries. |
| CONTROL-OWNERSHIP | Windows listener queries returned no matching row for known live listeners; positive OS ownership not verified. | Optional observability limitation; never treat PID 0 or missing rows as port availability proof. | No recurring ownership experiments. |
| CONTROL-ADMISSION | Historical 250ms probe returned 10035; private reporting repair has 35 passing synthetic tests, but live readiness remains unknown. | A prerequisite must be established before a real workflow starts. | Use actual local product startup/readiness when needed, fail closed; no diagnostic series. |
| EXECUTION-CONTRACT | Legacy workers/manifests remain explicitly protocol-only; a new implementation_cli worker and V2 contract are implemented in the isolated worktree. | Blocks coding under old contracts. | Focused V1 replay and V2 exact-binding tests pass; retain the boundary for future profiles. |
| EXECUTION-ISOLATION | Local Docker and the pinned Python image are available; real controlled-source execution/isolation checks pass. One development run failed while the daemon was unavailable. | Runtime availability remains mandatory; a missing daemon rejects work. Container isolation is not hostile multitenant VM certification. | Keep local runtime prerequisite and resource bounds; no host fallback. |
| REAL-AGENT-PROOF | No authorized new paid request has run. | Blocks claiming ORBA generated software or alpha acceptance. | Prepare a concrete one-request demonstration and ask approval after implementation checks. |
| ALPHA-RELEASE | No deployment is authorized; end-to-end delivery acceptance is absent. | Blocks externally accessible private-alpha verdict. | Complete real local journey, then approve private deployment separately. |


Release packaging note: the isolated worktree intentionally does not copy all uncommitted historical evidence. The 93 nested-projection tests read the original immutable Gate B fixture using a location-only pytest adapter; all production-validator assertions and receipt checks remain unchanged. A proposed wholesale historical-bundle copy was rejected by the current publication guard before any file copy. The original evidence remains intact. Include only reviewed required fixtures during a later authorized checkpoint/release preparation; do not weaken the guard or regenerate old data. This does not block the implemented runtime or justify restarting a Stage05C diagnostic loop.
