# OBRA

A local development workspace for turning a project brief into reviewed requirements, an approved architecture, and a bounded software delivery attempt.

**Status: working local prototype, unfinished product.** Accounts, workspaces, project persistence and planning controls are implemented. The delivery profile supports one dependency-free Python CLI with independently checked examples and a source ZIP. Controlled-source delivery is verified; successful genuine AI-generated delivery and external private-alpha readiness remain unverified.

## Start locally on Windows

Prerequisites: PowerShell 7+, Node.js 22+, Docker Desktop running Linux containers. First setup also needs `uv` and `pnpm` (the repository pins its preferred version in `package.json`).

```powershell
# In your checkout:
.\Start-OBRA.cmd -Setup -OpenBrowser
```

For later starts:

```powershell
.\Start-OBRA.cmd -OpenBrowser
```

Open [localhost:3000](http://localhost:3000). Create an account and workspace, then save a project brief. Keep the launcher running. Closing it stops its API/web processes; PostgreSQL and project data remain. No model request or execution worker starts automatically.

The launcher checks local prerequisites and occupied ports, starts persistent development PostgreSQL, applies forward migrations, and waits for API/schema and web readiness. It does not reset data or overwrite environment files. See [local setup and troubleshooting](docs/LOCAL_PROTOTYPE.md).

## Configure Gemini

Keys stay on the API server. A key in a different checkout is not loaded automatically.

For a new checkout, create a local `.env` from `.env.example` if it does not already exist, then edit it locally. Configure `GEMINI_API_KEY` (or `ORBA_PM_API_KEY`) and an explicit `ORBA_PM_MODEL`. Architect and Implementation use their own explicit model settings; inspect `.env.example` and the provider configuration guides before enabling them.

To use an existing environment file without copying its secrets:

```powershell
.\Start-OBRA.cmd -ProviderEnvFile "C:\private\obra.env" -OpenBrowser
```

Use an absolute path to your real file. The selected file is local-only; the launcher retains its fixed development database and origin. Restart after configuration changes. Never commit `.env`, paste keys into a project brief, or upload credentials as attachments.

### Troubleshooting "Set GEMINI_API_KEY and ORBA_PM_MODEL in the root .env"

This message means the **running API** found no key or model. It does not mean your key is wrong. Check three things:

1. **Which checkout started the API.** Each checkout (including a nested git worktree) only reads the `.env` in its own root and `apps/api`. If your keys live in another checkout, start with `-ProviderEnvFile "<that checkout>\.env"`, as shown above.
2. **The variable names.** The code's internal name is ORBA, so settings are `ORBA_*`: `ORBA_PM_MODEL`, `ORBA_ARCHITECT_MODEL`, `ORBA_IMPLEMENTATION_MODEL`. `GEMINI_API_KEY` is accepted as the PM key.
3. **Each step's model.** Product Plan, Architecture and Implementation each need their own model setting. An unset model keeps that step disabled.

Supported models are `gemini-3.8-flash`, `gemini-3.6-flash` and `gemini-3.5-flash-lite`. On 2026-12-05, with one real key, `gemini-3.6-flash` answered in about 1 s and produced a validated product plan in 13.6 s. `gemini-3.8-flash` returned `504 DEADLINE_EXCEEDED` even for a two-word prompt. If you see provider timeouts, try:

```dotenv
ORBA_PM_MODEL=gemini-3.6-flash
ORBA_ARCHITECT_MODEL=gemini-3.6-flash
```

Current production adapters use the official Google GenAI SDK. NVIDIA credentials do not enable an NVIDIA adapter; multi-provider routing is not implemented. Configuration enables the relevant UI controls but does not establish access, quota or successful generation. Generation may incur provider charges and requires the applicable explicit authorization. No automatic retries or fallback models are used.

## Use the workspace

1. **Save a brief.** Describe who the software is for, what it should do and how you will judge a useful first version. Saving a project does not call AI.
2. **Review the Product Plan.** Explicitly generate requirements, review provenance and blocking questions, and approve the exact saved version.
3. **Review Architecture and Task Graph.** Generate a proposal from the approved requirements. Review its design, dependencies, source coverage and human dispositions before approval.
4. **Create an Execution Plan.** Save an immutable snapshot from the approved architecture. Review the task's dispatch permissions and delivery examples.
5. **Start a separately authorized delivery attempt.** The local operator provisions and starts the execution worker. Actual accepted source runs in Docker; independent checks determine whether a ZIP is deliverable.
6. **Inspect results.** Review real failure/history/QA records and verify an authenticated download. Approval, worker acknowledgment and passing selected examples do not establish complete task acceptance.

See [the bounded delivery profile](docs/PRIVATE_ALPHA.md) and [trusted delivery evidence](docs/TRUSTED_DELIVERY.md). There is no general autonomous whole-project executor.

## Supported and unfinished capabilities

| Area | Current scope |
|---|---|
| Identity and teams | Argon2id passwords, opaque sessions, CSRF/Origin checks, current workspace membership and roles; new passwords are 6–128 Unicode code points |
| Projects | PostgreSQL-backed creation, listing, detail, editing and reload persistence |
| Product planning | Structured Gemini proposals, editable requirements, human provenance and exact-version approval |
| Architecture | Approved-PRD binding, relational tasks, dependency graph, structural traceability and review |
| Ownership and control | PostgreSQL scheduling, scoped worker credentials, leases, fencing, human approval, pause/cancel and reconciliation |
| Delivery | One standard-library Python stdin/stdout CLI, one bounded provider allowance, isolated Docker execution, independent examples and authenticated ZIP |
| Skills, Activity and Contribute | Clearly labeled planned areas; no pretend connections |
| Wider product vision | Multiplayer, general repository/PR automation, Skills/MCP execution, arbitrary dependencies and general application delivery remain unfinished |

## Architecture

```text
Browser -> Next.js same-origin proxy -> FastAPI -> PostgreSQL / Alembic
                                           |
                         explicit Gemini planning requests
                                           |
                     approved snapshots and worker ownership
                                           |
                     separate operator execution worker
                                           |
                       Docker -> independent QA -> source ZIP
```

- `apps/web`: Next.js App Router, React, strict TypeScript, Tailwind and Lucide.
- `apps/api/orba`: FastAPI, Pydantic, SQLAlchemy, planning and control services.
- `apps/api/migrations`: additive PostgreSQL migrations and immutable-history protections.
- `apps/api/tests`, `apps/web/tests*`: real-service integration, browser and explicitly labeled controlled-provider tests.
- `infra`: local PostgreSQL and separate private-alpha deployment preparation.
- `scripts`: local startup and bounded verification/operator entry points.
- `docs`: architecture, current status, preserved failures and source-bound evidence.

## Verification

[Current verification](docs/VERIFICATION.md) and [prototype progress](docs/PROTOTYPE_STATUS.md) distinguish executed checks, historical results and remaining blockers.

```powershell
# Static/build checks
pnpm --dir apps/web lint
pnpm --dir apps/web typecheck
pnpm --dir apps/web build

# Isolated PostgreSQL; never run backend/browser suites concurrently.
docker compose -f infra/compose.yaml --profile test up -d --wait test-postgres
# From apps/api:
.\.venv\Scripts\python.exe -B -m pytest tests/test_password_policy.py tests/test_readiness.py tests/test_projects.py -q

# From apps/web, after a production build and guarded test DB preparation:
pnpm exec playwright test --config playwright.prototype.config.ts
pnpm exec playwright test --config playwright.prototype-delivery.config.ts
```

The delivery browser configuration uses controlled source, real services and Docker, with zero model requests. It cannot certify genuine model-generated delivery. Full historical verification gates are separately bounded; do not launch them or paid tests merely because a command exists.

## Limits and preservation

This is local development functionality, not production security certification or an externally accepted alpha deployment. Stage05C remains **PARTIAL**; historical transport failures and the failed real HTTP504 generation attempt remain preserved. Use the [blocker register](docs/PRODUCT_BLOCKERS.md) and [deployment requirements](docs/PRIVATE_ALPHA_DEPLOYMENT.md) before external use.

Historical stage material from the previous README is preserved verbatim in [README_HISTORY.md](docs/README_HISTORY.md). It describes its original source and outcomes, not automatic acceptance of this checkout.
