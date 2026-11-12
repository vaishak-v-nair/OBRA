# First delivery slice

This is local development functionality, not private-alpha acceptance or production readiness. The original Stage05C verdict is PARTIAL and overall Stage05 remains IN PROGRESS. No historical transport cause has been established or repaired by this work.

The initial profile supports **one approved, eligible Python CLI task**, Python 3.12 standard library, `main.py` and `README.md`, with one to five human-approved stdin/stdout/exit examples. It produces a source ZIP with an immutable manifest and actual selected-check results. It does not operate on arbitrary repositories, install dependencies, run model-supplied commands or complete the entire task DAG.

## Local process setup

Use the isolated branch `product/private-alpha-214d0293`. No root `.env` or real credentials were copied from the original checkout. Keep secrets server-side and outside version control.

```powershell
uv sync --frozen --directory apps/api
pnpm install --frozen-lockfile
# A separate Compose project preserves the original project's volume.
# An occupied port is a real startup failure; do not kill unrelated services.
docker compose -f infra/compose.yaml -p orba-alpha up -d --wait postgres
if ($LASTEXITCODE -ne 0) { throw "Alpha database startup failed; do not run migrations." }
uv run --directory apps/api alembic upgrade head
uv run --directory apps/api uvicorn orba.main:create_app --factory --host 127.0.0.1 --port 8000 --no-proxy-headers
# In another terminal:
pnpm --filter @orba/web dev
```

Explicitly confirm the intended `DATABASE_URL` before migrations. Development and guarded test databases are distinct; test cleanup only permits the existing loopback `orba_test` database/role on port 54330. Never reset development projects. For an external private alpha, TLS, secure cookies, origins, backups, invitation/access policy and a dedicated execution host still need a deployment review and authorization.

Set an explicit `ORBA_IMPLEMENTATION_MODEL` and `ORBA_IMPLEMENTATION_API_KEY` in the trusted operator's private environment. There is no implementation-model/key fallback. These are not sent to the browser or Docker. Existing PM/Architect configuration and credentials are unchanged.

```powershell
# This check performs no claim and no model request.
uv run --directory apps/api python -m scripts.implementation_worker check
```

The runner requires a local Linux Docker daemon and cached image:
`python@sha256:dddfd7e07f9d15aeeca61529320492139d21cac7f0070c00609243e51e4e0016`.
It never pulls implicitly or falls back to host execution. Pulling/preloading that exact image is a separate ordinary prerequisite if absent.

## User and operator journey

1. Sign in, select a workspace/project, and open an approved Architecture and its Execution Plan. Real PM/Architect generation still requires the existing provider configuration and any applicable paid-call authorization.
2. Select a compatible eligible root under **Build a CLI artifact**. Owner/Admin reviews its exact source and enters independently chosen expected results. Newlines and whitespace compare exactly.
3. Approve one immutable delivery specification. This is permission, not generation or completion. Existing sensitive-task approval gates must also be valid. The contract expires in 30 minutes and binds model, prompt hash, source, actor and fixed profile.
4. The local operator provisions a scoped execution worker. Default provisioning remains protocol-only; existing workers cannot gain coding authority through capability strings.

```powershell
uv run --directory apps/api python -m scripts.worker_admin provision --workspace WORKSPACE_UUID --project PROJECT_UUID --name "Local implementation worker" --capability backend --worker-type implementation_cli --credential-file C:\private\new-worker.credential
# Inspect is read-only and does not call a model.
uv run --directory apps/api python -m scripts.implementation_worker inspect --spec SPEC_UUID
```

The credential destination must be a new private file outside the repository. Only a trusted local operator with database authority runs this worker; it is not an untrusted remote executor. Match capability to the source task category. Keep capacity one for this alpha.

5. **Only after explicit paid authorization**, the operator can run the following one-job command. It uses an exact spec/task, at most one SDK request, 6,000 output tokens, a 45-second provider envelope and no HTTP retry. There is no automatic background spending loop.

```powershell
# NOT executed during unpaid development verification:
uv run --directory apps/api python -m scripts.implementation_worker run-once --spec SPEC_UUID --credential-file C:\private\new-worker.credential --allow-paid
```

6. Check delivery status in the UI. Actual QA results and a checksum-verified ZIP survive reload. ZIP downloads require current workspace access. Generated code is untrusted; selected checks passing means **broader task acceptance remains unassessed**.

## Durable execution and honest recovery

`DeliverySpec` is immutable and unique per task. `DeliveryAttempt` consumes the provider allowance durably before the external call; restart, missing response or repeated run-once cannot mint another call for that spec. Attempt and artifact publication reuse coordination, source/human approval, current worker credential, fresh database-time and fencing guards. Spec/reviewer validity is checked at claim, initial acknowledgment and protected execution/publication boundaries. No database transaction spans a model request or container execution.

The worker renews authenticated liveness, stops future phases after loss of authority, and has a 95-second local attempt bound within the existing hard lease. The profile requires at least 100 seconds of hard lease budget at reservation. A bounded authorization phase precedes each container start; cancellation does not prove an already-started process stopped. Cleanup targets the exact newly created container ID, never unrelated host processes/ports.

Acknowledged lease termination retains existing reconciliation and fencing. This first profile never automatically spends again, even after an old lease is reconciled. A changed contract/new attempt needs an explicitly reviewed new run; broad automated recovery is deferred. Lease/approval/heartbeat/reconciliation never manufacture completion. Planning task status and dependencies remain unchanged. Failed attachment, incomplete input/output or malformed inspect results cannot become passing empty-output checks. Run reads separately report observed execution as true, false (no execution stage recorded), or null (outcome unknown); legacy no-execution proof validators continue rejecting genuine execution evidence.

## Isolation and independent QA

Fixed trusted bootstrap code materializes bounded UTF-8 `main.py` and `README.md` in Docker and independently reports actual file hashes. Source never executes on the API/worker host. Each case runs in a fresh container with no network or host mounts, nonroot UID, read-only root filesystem, dropped capabilities, no-new-privileges, PID/CPU/memory/file/output/time limits and bounded tmpfs. The host validates Docker attachment and terminal-state transport separately, cross-checks complete terminal logs, and compares the actual process exit and stdout bytes against human-approved cases; model text or program-authored success reports cannot decide QA.

Small immutable ZIP bytes and SHA-256 are stored transactionally in PostgreSQL (maximum 128 KiB), avoiding a dangling filesystem artifact reference. The ZIP contains exact source plus provenance and QA scope. Source is an untrusted user artifact, not a diagnostic log; it is not silently redacted into different code. Diagnostic exceptions expose fixed categories, never provider bodies or credentials.

Container isolation and fencing do **not** promise exactly-once external effects, hostile multitenant VM security or production certification. Keep this local alpha on a trusted dedicated execution host before inviting users. Repository checkout/patching, package installation, arbitrary shell, GitHub PR delivery, full acceptance QA and whole-DAG completion are deferred.

## Verification scope

Focused real PostgreSQL and Docker tests cover actual execution and honest positive/negative QA, immutable artifacts, scope checks, revocation, legacy replay and one-shot spending. The browser workflow uses **controlled test code**, real services/auth/DB/worker/Docker/QA/download/reload, with zero paid requests. Neither that fixture nor Codex's implementation is evidence that the real Implementation Agent generated software. A genuine one-request model-backed demonstration and meaningful private-alpha release checks remain mandatory before alpha acceptance.


## API surface

| Method and project-scoped route | Authority and effect |
|---|---|
| `GET /api/v1/projects/{project}/delivery-capability` | Current workspace membership; safe configuration state only, no key values or model request. |
| `POST /api/v1/projects/{project}/orchestration-runs/{run}/deliveries` | Real user session, CSRF, Owner/Admin, exact task/source and expected run revision; creates an immutable idempotent permission, no execution. |
| `GET /api/v1/projects/{project}/orchestration-runs/{run}/deliveries` | Current membership; source-bound permission, actual attempts, selected QA and artifact metadata. Also GET-only recovery for an unconfirmed approval UUID. |
| `GET /api/v1/projects/{project}/delivery-artifacts/{artifact}` | Current membership and artifact project scope; hash-checked binary attachment, no public static storage. |

There is no worker-facing success, arbitrary event or verified-complete endpoint. The trusted local implementation worker derives results from actual bounded execution and publishes them under current ownership. Small artifact bytes reside in PostgreSQL; model credentials never do.
