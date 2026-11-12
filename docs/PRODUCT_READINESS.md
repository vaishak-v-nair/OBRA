# Product readiness: first delivery slice

Status: development in progress; not private-alpha-ready or production-ready. Stage05C remains PARTIAL. The original checkout and historical evidence are preserved.

Current deployment preparation and host-specific acceptance requirements: [PRIVATE_ALPHA_DEPLOYMENT.md](PRIVATE_ALPHA_DEPLOYMENT.md). The earlier release/delivery results below retain their original scope.

Current release-preparation assessment: [PRIVATE_ALPHA_RELEASE.md](PRIVATE_ALPHA_RELEASE.md). The approval-state UX repair and fresh controlled-code acceptance are recorded there. The [single genuine delivery attempt](REAL_DELIVERY_DEMO.md) returned HTTP 504; its allowance is consumed and real AI-generated delivery remains unverified.

| Capability | Source-backed finding |
|---|---|
| Accounts, workspaces and project persistence | Implemented in `apps/api/orba/auth.py`, `security.py`, `workspaces.py`, `models.py`; existing session/CSRF/current-membership checks must be reused. Historical verification is not fresh product acceptance. |
| PM and Architect | Real official SDK adapters, approved version-bound plans and DAGs exist in `pm_provider.py`, `architect_provider.py`, `task_graph.py` and orchestration snapshot services. No new paid generation is authorized. |
| Orchestration/human controls | Durable leases, post-lock credential guards, human approval, pause/cancel and reconciliation exist in `scheduler_service.py:206`, `human_control_service.py:176`. Stage05C full verification remains PARTIAL. |
| Actual engineering execution | Legacy V1/protocol-only workers remain unchanged. A separate `implementation_cli` worker and V2 contract now drive real Docker execution (`delivery_worker.py`, `delivery_sandbox.py`). Controlled-input tests pass; actual model-backed generation is not yet verified. Planning task status is not manufactured into completion. |
| Independent QA and useful output | Implemented in `delivery_sandbox.py`, `delivery_service.py`, `delivery.py` and `delivery-panel.tsx`: actual process exits/output checks, immutable source ZIP, authentication and reload persistence. Selected-case results are not whole-task acceptance. |
| Private alpha | Three controlled-input browser flows passed with real services/DB/worker/Docker/QA/ZIP. A genuine one-request agent demonstration, applicable release checks and separately authorized private deployment remain outstanding. Current code is not alpha-ready. |

At the reset, engineering execution, QA and artifact delivery were missing. The table now distinguishes the implemented first slice from its pending genuine model proof. Focused results do not replace release checks or change historical Stage05C verdicts.

## Shortest complete vertical slice

One explicitly approved compatible root task produces a dependency-free Python CLI package. Owner/Admin reviews an immutable execution contract containing exact source/task hashes, entrypoint and black-box input/output cases. An operator-provisioned execution worker receives a new versioned execution-capable handoff, never an old protocol-only handoff. The Implementation Agent uses one explicit bounded provider request; code is materialized in a locked-down container. Trusted host-side QA runs actual isolated code against the independently approved cases. The UI shows real attempts, failures and selected-check results; authorized users download a ZIP and hashes. Selected checks passing is not unrestricted task completion.

Order: (1) explicit execution contract and schema versioning; (2) isolated runner and independent QA; (3) real bounded agent adapter; (4) fenced durable worker/artifact integration; (5) Execution Plan request/reload/download UI; (6) focused regression/integration; (7) separately authorized genuine paid demonstration and private-alpha release decision.

## Genuine blockers and deferred scope

Isolation must work; no host-execution fallback. Docker initially failed because its local engine pipe was absent. Local Docker now runs and controlled-source materialization, isolation and actual QA have passed; a runtime interruption remains recorded as a failed development attempt. A paid model-backed demonstration requires separate approval. Existing protocol-only state/contracts cannot be repurposed silently. External private-alpha deployment needs explicit authorization and TLS/cookie/origin/backup configuration. Email verification/recovery and broader identity hardening remain production concerns, not claimed capabilities.

Defer Mission Control, GitHub OAuth/PR automation, repository cloning, arbitrary shell/dependency installation, multi-profile execution, automatic whole-DAG completion, multi-provider routing and optional dashboards. Preserve real existing security guards. Do not restart Stage05C diagnostic substages.


## Implemented in the isolated delivery branch

- [delivery_contract.py](../apps/api/orba/delivery_contract.py) and [delivery_service.py](../apps/api/orba/delivery_service.py): immutable exact-task approval and one-shot durable provider reservation; existing human approval and post-lock credential/fencing boundaries remain enforced.
- [implementation_agent.py](../apps/api/orba/implementation_agent.py): real official SDK adapter with explicit paid opt-in, model/prompt binding, one attempt and bounded output/deadline. Actual provider success remains unverified.
- [delivery_sandbox.py](../apps/api/orba/delivery_sandbox.py): actual file materialization and fresh-container independent selected-case QA. Real Docker positive, wrong-output, nonzero, timeout/output-limit and isolation tests pass; a transport failure cannot masquerade as passing empty output.
- [delivery.py](../apps/api/orba/delivery.py) and [delivery-panel.tsx](../apps/web/src/components/delivery-panel.tsx): authenticated approval/read/download, consent tied to exact selection, actual results/history and truthful unknown outcomes. Controlled-input browser tests passed; no real agent-generation claim is made.

Next minimum milestone: the [one-request real agent proposal](LIVE_DELIVERY_PROPOSAL.md), followed by applicable private-alpha release checks and a separately approved private deployment. Broad repository automation and dashboards stay deferred.
