# ORBA product delivery alpha

**Run locally:** `Start-OBRA.cmd -OpenBrowser` (first setup: add `-Setup`).
See [local setup](docs/LOCAL_PROTOTYPE.md) and the [2026-12-05 prototype status](docs/PROTOTYPE_STATUS.md)
for verified behavior, commands, failures and remaining model/release prerequisites.

Current delivery work is isolated on `product/private-alpha-214d0293`. Stage05C remains **PARTIAL**, overall Stage05 **IN PROGRESS**. No new Stage05C diagnostic series is being run.

Start with [product readiness](docs/PRODUCT_READINESS.md), [delivery quickstart](docs/PRIVATE_ALPHA.md) and the [concise blocker register](docs/PRODUCT_BLOCKERS.md). The first slice targets one approved Python CLI task, a bounded implementation worker, actual isolated QA and an authenticated source ZIP. Model-backed delivery and external private-alpha readiness require their own applicable evidence; historical planning receipts do not establish them.

The historical reports below remain available.

Private-alpha deployment configuration, operator startup, execution-host boundaries, backup/restore and the current release decision are in [PRIVATE_ALPHA_DEPLOYMENT.md](docs/PRIVATE_ALPHA_DEPLOYMENT.md). This remains local preparation; no external deployment or new model request is authorized.

---

# OBRA (Orchestrated Bounded Reasoning Agents)

**Stage05C.5 investigation: INCONCLUSIVE;Stage05C remains PARTIAL.**
Both authorized targeted attempts stopped during diagnostic service startup,with
zero browser test bodies or target GETs. The original saved-architecture reset
remains unexplained. No application/proxy repair or fresh gates were justified;
no third attempt or five-run series was launched. Source96a8a6e5/298 is unchanged.
[Investigation record](docs/VERIFICATION_STAGE05C5.md). Overall Stage05 IN PROGRESS.

**Preceding Stage05C.4 outcome below is historical.**

**Stage05C.4 registry repair: PARTIAL,Gate A failed on a browser connection reset.**
Strict registry and collection checks now precede the21 original Gate A commands.
The65 malformed entries and2 unsafe parameter labels are corrected while their
test inputs/assertions remain intact. Focused354 backend,85 producer and3 browser
tests passed;1,449 required IDs match actual collection. The new298-file source
remains frozen. All5 independent diagnostics passed;the allowance is exhausted.
Full A passed1,449 backend,85 producer and125 browser tests,then stopped with one
Architect browser connection reset. Native A exited1;B was not run,C PARTIAL/1.
No automatic retry or source change followed. Existing lock bytes remain unchanged.
[Current registry repair record](docs/VERIFICATION_STAGE05C4.md).

**Preceding Stage05C.3 outcome below is historical.**

**Stage05C.3 publication repair: PARTIAL, Gate A aggregation failed.**
Owner approved strict UTF8/duplicate-member publication checks and a typed endpoint
prose exception while preserving header/credential protection. Focused checks
passed200 backend and85 producer tests;the3 original browser cases passed on all
viewports. The five new frozen-source diagnostics passed. Full Gate A passed all
21 child commands (1,377 backend,85 producer,246 browser tests),then exited1:
65 new baseline entries have an incorrect array format. A read-only diagnosis
also found2 existing synthetic-header test IDs rejected by the publication guard.
Gate B did not run;Gate C remains PARTIAL. Source is frozen and the five-run
allowance is exhausted;correction requires fresh authorization. No automatic
retries,paid model,executor,staging or commit.
See [current publication repair record](docs/VERIFICATION_STAGE05C3.md).

**Preceding Stage05C.2 result below is historical.**
**Stage05C.2 transport/reporting repair: PARTIAL, stopped for a publication-security finding.**
D1 approved explicit Check status recovery with no automatic GET/POST retries.
The five additional independent diagnostics passed on corrected source d00a1813.
Fresh Gate A passed1,312 backend,27 producer and183 browser tests, then failed3
browser cases because proof publication rejects a legitimate design field.
Investigation also confirmed a duplicate-JSON-member publication guard bypass
using a synthetic canary only. D1 requires a new owner decision before repairing
this security finding. Gate B did not run; Gate C remains PARTIAL. Both five-run
allowances are exhausted and all historical results are preserved.
The historical reset cause remains unknown. See the
[current transport and credential-safe reporting record](docs/VERIFICATION_STAGE05C2.md).
No paid model, engineering executor, staging or commit is involved.

**Historical preceding verification: Stage05C validator repair, PARTIAL.**
The checkpoint audit reproduced missing API/SQL nested-history comparisons.
The repaired validator passed all1,245 backend tests. Gate A failed one of219
browser cases on a setup GET connection reset (218 passed); Gate B refused to
start and Gate C remained PARTIAL. Checkpoint preparation is paused. Prior
acceptance below remains historical. See [repair verification](docs/VERIFICATION_STAGE05C_REPAIR.md).
No engineering task execution or paid model call is involved.

**Historical Stage05C acceptance before validator repair: VERIFIED.** Its A/B/C evidence covers1152 backend
tests,219 regression browser cases and1 independent real local human/worker flow.
Stage05B's checkpoint and historical receipts remain preserved. Approvals,
pause/resume and reconciliation are permission/control, never task execution.
[Stage05C design](docs/ARCHITECTURE_STAGE05C.md) ·
[actual verification record](docs/VERIFICATION_STAGE05C.md).
**Overall Stage05: IN PROGRESS.** Protocol workers do not execute engineering tasks.

```powershell
pwsh -NoProfile -File scripts/verify.ps1
pwsh -NoProfile -File scripts/verify-human-controls-local.ps1
```

These deterministic and real local control-plane commands require no paid AI
request. Browser/backend suites run sequentially against guarded PostgreSQL.

[![Verification Status](https://img.shields.io/badge/Verification-PARTIAL-orange?style=for-the-badge&logo=shield)](docs/VERIFICATION.md)
[![Python](https://img.shields.io/badge/Python-3.12%2B-blue?style=for-the-badge&logo=python)](apps/api)
[![Next.js](https://img.shields.io/badge/Next.js-15%20App%20Router-black?style=for-the-badge&logo=next.dot.js)](apps/web)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=for-the-badge&logo=fastapi)](apps/api)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%7C%2018-4169E1?style=for-the-badge&logo=postgresql)](infra/compose.yaml)
[![TypeScript](https://img.shields.io/badge/TypeScript-Strict-3178C6?style=for-the-badge&logo=typescript)](apps/web)
[![Google Gemini](https://img.shields.io/badge/Google%20GenAI-SDK%20v2.31-8E75C2?style=for-the-badge&logo=google)](https://ai.google.dev/)

> **A deterministic AI orchestration control plane and multi-agent software engineering platform.**
> OBRA bridges frontier LLM reasoning with mathematical control theory: structured requirements generation, directed acyclic graph (DAG) task compilation, PostgreSQL-fenced distributed worker leasing, and immutable human governance.

---

## 🌟 Executive Overview

Most "autonomous agent" frameworks fail in production due to stochastic loop runaway, state desynchronization, unverified hallucinations, and lack of deterministic execution guarantees.

**OBRA replaces uncontrolled agent autonomy with a bounded, relational control plane:**
1. **Bounded Reasoning**: LLMs are restricted to drafting pure, structured artifacts (Product Requirements Documents and Architecture DAGs) validated against strict Pydantic schemas. They cannot execute shell scripts, run arbitrary migrations, or silently alter production databases.
2. **Deterministic Task DAG Compilation**: The System Architect compiles high-level requirements into a topologically sorted Directed Acyclic Graph (DAG) with explicit prerequisite $\rightarrow$ dependent edges, cycle prevention, and structural coverage guarantees.
3. **Relational State Machine & Monotonic Fencing**: The orchestration engine manages task dispatch through PostgreSQL advisory transaction locks, monotonic fencing tokens, leased worker heartbeats, and immutable append-only event ledgers.
4. **Human-in-the-Loop Governance**: Every major state transition (PRD approval, Architecture freeze, dispatch policy configuration, emergency run pause/resume, and reconciliation) requires cryptographic or session-bound human authority.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    subgraph UI ["Client Layer (Next.js 15 App Router)"]
        Browser["Desktop / Mobile / Tablet Browser"]
        Proxy["Same-Origin /api/v1 Proxy\n(Strict Origin, CSRF & HttpOnly Cookie Forwarding)"]
    end

    subgraph API ["Backend Control Plane (FastAPI)"]
        AuthGate["Auth & RBAC Gate\n(Argon2id, Session Hashes, Workspace Isolation)"]
        PMAgent["Product Manager Agent\n(Gemini 3.8 / 3.6 Flash · Structured PRD)"]
        ArchAgent["System Architect Agent\n(Task DAG Compiler · Cycle Detection)"]
        StateMachine["Orchestration Engine\n(Advisory Locks · Immutable Event Ledger)"]
        Scheduler["Distributed Scheduler\n(Fenced Leases · Cooperative Heartbeats)"]
    end

    subgraph Data ["Storage & Coordination (PostgreSQL)"]
        DB_Auth["Users, Workspaces, Memberships, Invitations"]
        DB_Plans["Product Plans, Epics, Stories, Criteria"]
        DB_DAG["Architectures, Tasks, Dependencies"]
        DB_Runs["Runs, Task Snapshots, Audit Events, Revisions"]
        DB_Leases["Worker Credentials, Leases, Fencing Tokens"]
    end

    subgraph Workers ["Worker Protocol & External Agents"]
        WorkerPool["Scoped Protocol Workers\n(Hashed Bearer Credentials)"]
    end

    Browser <--> Proxy
    Proxy <--> AuthGate
    AuthGate --> PMAgent
    AuthGate --> ArchAgent
    AuthGate --> StateMachine
    AuthGate --> Scheduler

    PMAgent <--> DB_Plans
    ArchAgent <--> DB_DAG
    StateMachine <--> DB_Runs
    Scheduler <--> DB_Leases
    Scheduler <==> |Fenced Claim & Heartbeat| WorkerPool
```

---

## 🚀 Core Pillars & Capabilities

### 1. Product Manager Planning Agent (PRD)
- **Grounded Structured Specifications**: Ingests user project briefs and produces formal PRDs containing Epics, User Stories, and Given/When/Then acceptance criteria.
- **Strict Budget Controls**: Explicit token bounds, thinking levels (`minimal`, `low`, `medium`, `high`), content-byte caps, and hourly account rate-limits.
- **Collaborative Human Authoring**: Versioned draft copying, conflict-free revision history, and explicit Owner/Admin approval gates.
- **Provider Readiness Tripwires**: Offline validation tooling (`scripts.check_pm_config`) to verify model availability without spending quota or triggering generation.

### 2. System Architect & Task DAG Engine
- **Relational Task Decomposition**: Transforms approved PRDs into typed engineering tasks with explicit dependencies ($A \rightarrow B$).
- **Topological & Cycle Validation**: Enforces directed acyclic properties, detecting self-references, circular dependencies, and cross-project leaks before persistence.
- **Structural Coverage Matrix**: Validates that every story and acceptance criterion from the PRD is structurally mapped to corresponding architectural tasks.
- **Immutable Proposals**: Approved architectural proposals are cryptographically frozen; any proposed edits fork into distinct, revision-tracked human drafts.

### 3. Deterministic Orchestration Engine
- **Snapshot Isolation**: When an execution run is triggered, OBRA takes an immutable snapshot of all tasks, dependencies, and PRD references. Subsequent planning changes never mutate active runs.
- **Monotonic Revision Sequence**: State transitions are serialized under PostgreSQL advisory locks with strictly incrementing revision counters.
- **Tamper-Evident Event Ledger**: Every state change (run creation, task eligibility, claim, heartbeat, pause, cancellation) writes to an append-only event log protected by database triggers.
- **Root Task Resolution**: The engine dynamically evaluates prerequisite completion to calculate root task eligibility while isolating unexecuted tasks in `awaiting_executor`.

### 4. Distributed Scheduler & Monotonic Fencing
- **Dedicated Scoped Credentials**: Workers authenticate via hashed, opaque Bearer tokens provisioned locally by operators (no public self-registration).
- **Leased Ownership**: Tasks are claimed with time-bounded leases and cooperative heartbeats. Stale workers lose ownership deterministically upon lease expiry.
- **Fencing Tokens**: Prevents split-brain races from delayed or revived workers through monotonically incrementing lease fencing numbers.
- **Pre-Ack Recovery & Reconciliation**: Distinguishes between unacknowledged dispatches (safely recovered) and acknowledged in-flight operations (reconciled through explicit human risk review).

### 5. Multi-Tenant Workspace & Security Hardening
- **RBAC Matrix**: Enforces four strict roles: **Owner**, **Admin**, **Member**, and **Viewer**. Final workspace owners cannot be demoted without ownership transfer.
- **Argon2id Authentication**: Password verification uses memory-hard Argon2id salts with 15–128 Unicode code point passphrase constraints.
- **CSRF & Origin Enforcement**: Double-submit protection combining SameSite cookies, session-bound HMAC CSRF tokens, and verified HTTP Origin headers.
- **Quarantined Legacy Migration**: Pre-existing data is held in an inaccessible, restricted workspace accessible only via offline CLI (`scripts.claim_legacy`).

---

## 📂 Repository Structure

```text
OBRA/
├── apps/
│   ├── api/                           # Backend Control Plane (FastAPI + SQLAlchemy 2)
│   │   ├── migrations/                # Alembic schema migrations (0001 -> Stage05C)
│   │   ├── orba/                      # Core application modules
│   │   │   ├── auth.py                # Session management & Argon2id verification
│   │   │   ├── config.py              # Pydantic Settings & environment validation
│   │   │   ├── pm.py / pm_service.py  # Product Manager agent & prompt orchestration
│   │   │   ├── architect.py           # System Architect agent & task graph compiler
│   │   │   ├── orchestration*.py      # State machine, snapshotting & event ledger
│   │   │   ├── scheduler*.py          # Worker dispatch, fencing & lease management
│   │   │   └── human_control*.py      # Human dispatch policy & pause/resume gates
│   │   ├── scripts/                   # CLI tools, verification harnesses & proofs
│   │   └── tests/                     # 800+ deterministic unit, race & contract tests
│   └── web/                           # Frontend Dashboard (Next.js 15 App Router)
│       ├── src/
│       │   ├── app/                   # App Router pages & API proxy route handler
│       │   ├── components/            # UI components (Radix / Tailwind / Lucide)
│       │   │   ├── execution-plan.tsx # Live DAG execution & state viewer
│       │   │   ├── architecture*.tsx  # Task graph visualizer & editor
│       │   │   ├── product-plan.tsx   # PRD review, editing & approval
│       │   │   └── human-controls.tsx # Human dispatch governance & run controls
│       │   └── lib/                   # Typed API clients & state utilities
│       └── tests/                     # Playwright cross-device browser test suites
├── docs/                              # Technical specifications & stage records
│   ├── ARCHITECTURE.md                # System topology & security contracts
│   ├── ROADMAP.md                     # Progressive stage milestones & history
│   ├── VERIFICATION.md                # Latest verification evidence & verdicts
│   └── evidence/                      # Cryptographic receipts & test logs
├── infra/                             # Infrastructure & Docker configurations
│   └── compose.yaml                   # PostgreSQL 16 development & test instances
└── scripts/                           # Quality gate verification scripts (PowerShell)
    ├── verify.ps1                     # Universal deterministic Gate A harness
    ├── verify-orchestration-local.ps1 # Local Gate B orchestration verifier
    └── verify-scheduler-local.ps1     # Local Gate B scheduler & worker verifier
```

---

## 🛠️ Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend UI** | Next.js 15 (App Router), React 19, TypeScript (Strict), Tailwind CSS, Radix UI, Lucide Icons |
| **API Backend** | FastAPI, Pydantic v2, SQLAlchemy 2.0 (Mapped Typing), Alembic, Uvicorn |
| **Database** | PostgreSQL 16 / 18, Raw Advisory Locks, Trigger-Enforced Append-Only Tables |
| **AI / Reasoning** | Google GenAI SDK (`google-genai`), Gemini 3.8 Flash, Gemini 3.6 Flash |
| **Package Managers** | `pnpm` (Node.js workspaces), `uv` (Fast Python dependency resolution) |
| **Testing & QA** | Pytest, Pytest-Asyncio, Playwright (Chromium, Mobile Chrome, Tablet Safari), Ruff, ESLint |

---

## ⚡ Quickstart & Local Setup

### Prerequisites
- **Node.js**: v22+ (verified on 22.x / 26.x)
- **Python**: v3.12+ (managed through `uv`)
- **Package Managers**: `pnpm` 12+ and `uv`
- **Docker**: Docker Desktop or Linux Docker Engine

### 1. Clone & Install Dependencies

```powershell
# Clone the repository
git clone https://github.com/vaishak-v-nair/OBRA.git
cd OBRA

# Install frontend dependencies (frozen lockfile)
pnpm install --frozen-lockfile
pnpm --filter @orba/web exec playwright install chromium webkit

# Install backend Python virtualenv & locked dependencies
uv sync --locked --directory apps/api
```

### 2. Configure Environment Files

```powershell
# Copy environment templates if not present
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path apps/api/.env)) { Copy-Item apps/api/.env.example apps/api/.env }
if (!(Test-Path apps/web/.env.local)) { Copy-Item apps/web/.env.example apps/web/.env.local }
```

Configure your ignored `.env` with a Gemini API key:
```dotenv
GEMINI_API_KEY=your-gemini-api-key
ORBA_PM_MODEL=gemini-3.8-flash
ORBA_ARCHITECT_MODEL=gemini-3.8-flash
```

### 3. Start Database & Run Migrations

```powershell
# Start local development PostgreSQL container
docker compose -f infra/compose.yaml up -d --wait postgres

# Run database migrations to head
uv run --directory apps/api alembic upgrade head

# Verify zero schema drift between SQLAlchemy models and PostgreSQL
uv run --directory apps/api alembic check
```

### 4. Launch Services

Run the API and Web Frontend in two separate terminals:

**Terminal 1 — FastAPI Backend:**
```powershell
uv run --directory apps/api uvicorn orba.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

**Terminal 2 — Next.js Frontend:**
```powershell
pnpm dev
```

Navigate to **http://localhost:3000** to create your initial account and workspace.

---

## 🧪 Deterministic Quality Gates (The Three-Tier Verification Model)

OBRA rejects "hope-based engineering." Every release and stage transition must pass three independent verification gates:

```text
┌────────────────────────────────────────────────────────────────────────┐
│  Gate A: Universal Regression Suite (100% Deterministic & Unpaid)     │
│  - Pytest unit, boundary & concurrency race tests (800+ assertions)    │
│  - Playwright cross-device browser testing (Desktop, Mobile, Tablet)   │
│  - Ruff format & lint, TypeScript strict typecheck, ESLint             │
│  - Alembic forward-migration & schema drift verification               │
├────────────────────────────────────────────────────────────────────────┤
│  Gate B: Independent Local Protocol Flow                              │
│  - Standalone protocol runner verifies end-to-end orchestration        │
│  - Independent SQL transaction audits verify persisted event ledger    │
│  - Asserts lease fencing, heartbeat expirations, and recovery flows    │
├────────────────────────────────────────────────────────────────────────┤
│  Gate C: Cryptographic Source & Receipt Binding                        │
│  - Computes SHA-256 fingerprint over all relevant source files        │
│  - Reconciles receipts against immutable evidence baselines            │
└────────────────────────────────────────────────────────────────────────┘
```

### Executing Verification Locally

```powershell
# Run the complete Gate A suite (uses isolated test database on port 54330)
pwsh -NoProfile -File scripts/verify.ps1

# Run local Gate B scheduler verification
pwsh -NoProfile -File scripts/verify-scheduler-local.ps1

# Check offline model & admission configuration
uv run --directory apps/api python -m scripts.check_pm_config
uv run --directory apps/api python -m scripts.check_architect_config
```

---

## 🗺️ Progressive Roadmap

- [x] **Stage 01: Core Workspace & Relational Foundation** — PostgreSQL persistence, project creation, Next.js UI.
- [x] **Stage 02: Multi-Tenant RBAC & Security Isolation** — Argon2id, workspace roles (Owner/Admin/Member/Viewer), CSRF protection.
- [x] **Stage 03: Product Manager Agent (PRD Engine)** — Gemini integration, structured epics/stories/criteria, versioned approval locks.
- [x] **Stage 04: System Architect Agent (Task DAG)** — Topological task graph compiler, cycle detection, structural coverage validation.
- [x] **Stage 05A: Deterministic Orchestration Engine** — Snapshot-isolated runs, monotonic revisions, append-only event ledger.
- [x] **Stage 05B: Fenced Worker Scheduling** — Hashed Bearer authentication, cooperative heartbeats, leased ownership, fencing tokens.
- [ ] **Stage 05C: Human Dispatch Governance & Controls** — Implemented; current verdict **PARTIAL**. Historical passing receipts remain preserved and do not certify the changed private-alpha source. See [current product readiness](docs/PRODUCT_READINESS.md).
- [ ] **Stage 06: Worker Sandboxes & Engineering Execution** — Isolated sandbox execution, tool integration, and automated verification.

---

## 🔒 Security & Operational Invariants

- **Zero Unfenced Mutations**: All workspace, membership, run, and task transitions acquire row-level or advisory transaction locks before reading state.
- **No Production Secrets in Storage**: Passwords use salted Argon2id; session and worker tokens are stored as SHA-256 hashes; secrets never touch browser storage (`localStorage` or `sessionStorage`).
- **Never Auto-Retry Model Requests**: Network disconnections or provider 503s transition runs to honest failure states. OBRA never automatically retries model calls or executes unapproved duplicate writes.
- **No Code Execution in Planning**: Product Manager and Architect models generate structured data specifications only; they have zero tool execution or shell execution privileges.

---

## 📄 License & Audit Notice

This project is licensed under the terms described in [LICENSE](LICENSE) (or repository owner terms).
All verification receipts, security proofs, and architectural decisions are archived in the [`docs/`](docs/) directory.
