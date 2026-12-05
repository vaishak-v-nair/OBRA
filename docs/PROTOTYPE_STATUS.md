# Local prototype progress — 2026-12-05

The complete OBRA product is **not finished**. This milestone improves the existing
local prototype; it does not certify private-alpha release, production readiness,
or genuine AI-generated delivery. Stage05C remains PARTIAL and its historical
transport failures remain unexplained.

The latest messages in **Plan ORBA foundation** were reviewed before continuation.
They record the completed controlled-source delivery milestone and the missing
live-model configuration/authorization. Work continues in this nested alpha tree;
the protected original checkout and historical evidence were not edited.

## What changed

- `Start-OBRA.cmd` and `scripts/start-local.ps1`: explicit first setup, ordinary
  startup without package synchronization, fixed local development migrations,
  local Docker endpoint checks, bounded readiness, private logs, and owned child
  process cleanup. No automatic worker or model request.
- Project UI: clear brief creation, a Product Plan → Architecture → Execution Plan
  guide, next-step actions tied to actual saved approvals, and visible planned-tool
  labels. No fabricated agent activity, progress, generated plans, or result cards.
- API readiness: zero-row SQL probes cover every mapped table and column, including
  human-control and delivery schema. Missing schema returns 503; liveness survives.
- Next.js and eslint-config-next: exact patch upgrade 16.4.2 → 16.4.5, with updated
  lockfile. The original build exited 1 with a security warning. The production
  dependency audit initially reported seven moderate Next.js advisories; after the
  upgrade it reported zero. This is not a host/container/Python security audit.
- New scoped browser configurations use explicit API/web working directories and
  generation-denying test factories, with one worker and zero retries.

## Fresh executed checks

| Check | Result |
|---|---|
| `pytest tests/test_delivery_evidence.py tests/test_delivery_alpha.py tests/test_private_alpha_security.py -q --tb=short -p no:cacheprovider` | 65 passed, native 0; real isolated PostgreSQL/Docker plus explicitly controlled provider inputs |
| `pytest tests/test_readiness.py tests/test_projects.py -q --tb=short -p no:cacheprovider` | 40 passed, native 0; includes 25 readiness cases using rollback-only isolated schemas |
| `pnpm --dir apps/web build` on 16.4.5 | Native 0, compilation and TypeScript checks passed |
| Changed UI/test/config ESLint | Native 0 |
| `node --test tests-unit/publication-guard.test.mjs tests-unit/diagnostic-safety.test.mjs` | 74 passed, native 0, no skips |
| `pnpm audit --prod --json` after patch | Native 0, zero advisories |
| Final `pwsh -NoProfile -File scripts/start-local.ps1 -SmokeTest` | Native 0; real dev PostgreSQL/migrations/API/web startup and owned shutdown |
| `playwright test --config playwright.prototype.config.ts` | One Chromium case passed, native 0, zero retries: real account/workspace/project creation, invalid brief, reload/list persistence, missing-model and approval prerequisites, mobile-width overflow, zero generation attempts |
| `playwright test --config playwright.prototype-delivery.config.ts` | One controlled CSV Chromium case passed, native 0, zero retries: actual approvals, PostgreSQL scheduling/worker leases, Docker execution, five independent checks, authenticated ZIP/download integrity and reload; zero model requests |

The Python commands used the existing API virtual environment, empty provider
settings, and guarded `orba_test`. Backend and browser suites ran sequentially.
One installed Google SDK/Python deprecation warning remains. No full historical
Gate A/B/C or whole-backend/browser-suite acceptance is claimed.

Development failures remain separate: the first launcher smoke failed while
reading an open output file; stream disposal was corrected before passing smokes.
The first onboarding test used an ambiguous alert locator (Next.js also supplies
a route-announcement alert); its exact assertion was scoped to the real form and
passed. The first controlled-delivery browser command stopped because the worker
helper lacked the runner's guarded database environment; the test configuration
now binds that environment explicitly. No failed attempt is counted as passing.
Safe browser reports are retained under `%LOCALAPPDATA%/OBRA/prototype-20261205-*`.

## What users can run

Follow [LOCAL_PROTOTYPE.md](LOCAL_PROTOTYPE.md). From this checkout:

```powershell
.\Start-OBRA.cmd -OpenBrowser
# First setup on another machine:
.\Start-OBRA.cmd -Setup -OpenBrowser
```

Actual runtime configuration inspection found PM, Architect, and Implementation
models unconfigured. Accounts, workspaces, projects and the planning interface can
be used locally; model-backed generation needs secure operator configuration.
Keep credentials in the approved local/server mechanism, never chat or artifacts.

## Work still required

1. Securely configure the chosen explicit models and keys. Obtain fresh permission
   for the exact bounded paid verification; the historical HTTP504 allowance is
   consumed. Do not substitute controlled source for an actual model response.
2. Verify the real generation → execution → independent QA → download journey.
   The delivery profile remains one standard-library Python stdin/stdout CLI;
   selected checks do not prove complete task acceptance or whole-DAG delivery.
3. Run applicable broader regressions and chosen-host/private-alpha acceptance
   before external use. Hosting, separate execution-host isolation, identity and
   recovery procedures, and off-host backup policy remain release work.
4. Broad original-vision features such as multiplayer collaboration, repository/PR
   automation, Skills/MCP execution and general project delivery remain unfinished.

No paid request, deployment, staging or commit was performed in this milestone.
