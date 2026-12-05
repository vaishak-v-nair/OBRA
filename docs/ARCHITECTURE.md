## Product delivery reset

The current local vertical slice is documented in [PRIVATE_ALPHA.md](PRIVATE_ALPHA.md) and [PRODUCT_READINESS.md](PRODUCT_READINESS.md). It adds an explicit implementation worker, isolated single-file CLI execution, independent selected-case QA and authenticated artifact delivery. Genuine model-backed delivery and private-alpha release acceptance remain pending. Stage05C remains PARTIAL; historical stage reports below are retained unchanged. Optional dashboards and broad execution profiles are deferred.

# ORBA architecture: planning and orchestration foundation

Stage05C.4 adds a shared strict registry/identity contract and bounded collection
preflight before expensive verification. Final aggregation reconciles its bound
registry hashes and exact collected identities with actual JUnit results;native
child success cannot substitute for successful aggregation. Existing gate locks
initialize only when empty and retain their bytes thereafter. Runtime approval,
scheduler,worker and strict SQL-proof services remain unchanged.
See [registry contract and evidence](VERIFICATION_STAGE05C4.md).

Stage05C.3 publication uses strict UTF8 JSON and decoded-member uniqueness before
writing the validated bytes. Object receipts finish serialization before opening
exclusive destinations. A strict canonical proposed-Endpoint role permits
authorization requirements prose without exempting real headers or credentials.
Nested attachments,header records/pairs and diagnostic echoes remain protected.
SafeReporter preserves exact identities or fails publication through the shared
writer. Runtime approval,scheduler,fencing and SQL-proof services are unchanged.
See [publication contract and verification](VERIFICATION_STAGE05C3.md).

Stage05C.2 adds a narrow saved-PRD response-completion boundary and credential-safe
diagnostic producers, with explicit read recovery and unchanged human/worker
authorization. See [transport and reporting contract](VERIFICATION_STAGE05C2.md).
An initial history-read failure keeps the brief form visible with generation
disabled. Only a successful explicit Check status restores admission. Previously
loaded content remains identified as unconfirmed until its read succeeds.

The focused05C verification repair makes API/SQL nested projections explicit;
it changes no execution or ownership behavior. See
[the projection contract and verification record](VERIFICATION_STAGE05C_REPAIR.md).

Stage05C adds version-bound human dispatch permission, scheduling pause/resume,
terminal cancellation and explicit reconciliation of uncertain acknowledged
ownership. See [the human-control state and security contract](ARCHITECTURE_STAGE05C.md).
These controls neither execute tasks nor certify their outcomes. Prior approved
sources and append-only histories remain authoritative.

Stage05B extends the existing foundation with durable PostgreSQL dispatch, scoped
worker credentials, atomic leases, monotonic fencing and versioned handoff receipts.
See [scheduler architecture](ARCHITECTURE_STAGE05B.md). Engineering task definitions
and approved source snapshots remain immutable. Acknowledgment and heartbeats are
control-plane facts, never task execution or completion evidence. There is no
coding/QA agent, completion endpoint or exactly-once external-effects guarantee.

Public authentication forms remain disabled until client initialization and the
initial session lookup finish. Their native method is POST; delayed or missing
client scripts must not send credential fields through a GET. This readiness
guard changes no FastAPI password, session, CSRF or authorization rule.

Stage05A's local verification uses a strict evidence-only proof-v2 contract. It
requires actual SQL task/edge/event records from a separate read-only repeatable-read
transaction and reconciles API identities, DAG evaluation and the raw canonical
source checksum. Missing/null/coerced/normalized evidence fails closed. Tasks must
be nonempty; zero edges are valid. Public application behavior is unchanged. See
[validator repair](VERIFICATION_STAGE05A_REPAIR.md) for source/history boundaries.

Stage05A adds a deterministic orchestration control plane, described in
[ARCHITECTURE_STAGE05A.md](ARCHITECTURE_STAGE05A.md). It preserves approved source
artifacts, snapshots their tasks and DAG, records transactional events and
separates eligibility from execution. No executor or scheduler was implemented in
that stage; the scheduler extension is described above.
The Stage04 sections below remain the planning-agent architecture baseline.

The existing Next.js/FastAPI/PostgreSQL monorepo, authentication, workspace authorization and Product Manager remain. Stage04 adds an Architect proposal and task dependency engine; it executes no tasks. [Stage04 data model, algorithms, API and lifecycle](ARCHITECTURE_STAGE04.md) describes the additive extension. The Stage03 sections below retain their historical design context. Current verification is in VERIFICATION.md; no production security certification is claimed.

```text
Browser localhost:3000
  ThemeProvider -> SessionProvider -> Shell -> AuthGate -> protected page
  Session cookie (HttpOnly) | CSRF header | selected workspace preference
       |
Next /api/v1/[...path] proxy (API_URL, server-only)
  forwards Cookie/Origin/Content-Type/X-CSRF-Token; preserves Set-Cookie
  no authentication database, no claim/session authority, no credential logs
       |
FastAPI 127.0.0.1:8000 --no-proxy-headers
  auth: Argon2id, opaque sessions, CSRF+Origin, DB attempt buckets
  projects/workspaces: authenticated identity -> membership -> role -> transaction
       |
PostgreSQL 18.6 / Alembic 0001 -> 0febbe526f54 -> ab3987da8961
  users <- sessions
  users <-> workspace_members <-> workspaces <- projects
  workspace_invitations (email/role/token hash/expiry/terminal state)
  login_attempts (hashed account/IP keys + timestamps)
  projects <- product_manager_runs <- product_plans
  product_plans <- product_epics <- product_stories <- product_acceptance_criteria
  API only -> one official Gemini generateContent call (no tools/orchestrator)

Tests: separate web:3001 -> API:8001 -> orba_test:54330
Dev:   web:3000 -> API:8000 -> orba:54329 (named persistent volume)
```

## Data and migration

Users have UUID, normalized unique email, salted Argon2id password hash, display name, status and aware timestamps. Sessions have UUID, user FK, unique token hash, created/expiration/revocation timestamps. Workspaces have UUID, name, unique readable slug with random suffix, creator FK, timestamps and a restricted-legacy flag. Memberships have unique workspace/user pairs, checked roles and joined timestamp. Invitations have unique token hashes, partial unique pending workspace/email index, checked role/status, inviter/email/expiry and terminal timestamps. Appropriate FK, membership/session/project lookup indexes are in the migration. SQLAlchemy models match Alembic (`alembic check`).

Projects retain UUID/title/description/created status/timestamps and gain a nonnull workspace FK plus nullable creator FK. New projects always use the validated session's user and an authorized supplied workspace. Existing rows are backfilled into the fixed restricted workspace `00000000-0000-0000-0000-000000000001`, with creator null and no members. No default signup membership is created there. The migration adds the workspace column nullable, inserts/backfills ownership, then enforces not-null; original values are untouched. Repeat upgrade is a no-op through the Alembic revision record. Before the ownership upgrade, a native loopback listener probe rejects a running local API at port 8000 (ORBA_API_PORT selects a custom port). The known isolated orba_test database/role is exempt; no application authentication check is bypassed. Operators must independently stop remote/custom deployments. Downgrade deliberately fails instead of re-exposing private data or dropping auth state.

The terminal-only claim command requires explicit target workspace, existing Owner and selected project UUIDs. It checks all rows under lock before making any transfer. Default is dry run; --apply changes only ownership/creator, preserving original updated_at explicitly. It refuses already-claimed rows. Local operator/database access is its authority; no HTTP claim route exists.

## Authentication, cookies and CSRF

FastAPI validates every protected request against a stored SHA-256 hash of a 32-byte random opaque token, unrevoked/unexpired session and active User. Login/register revokes the presented valid old session and creates a new one. Logout persists revocation and expires the cookie. The UI clears local protected state on every logout attempt and distinguishes an unconfirmed server revocation after network failure. Password verification uses maintained argon2-cffi Argon2id with unique salts; unknown users receive comparable dummy hash work. Passwords are not trimmed or Unicode-normalized. User response schemas omit hashes/tokens. NewPassword is a reusable Pydantic annotated type with15-128-code-point bounds and the existing whitespace-only guard. RegisterInput uses it; LoginInput remains1-128 and does not apply the new-credential minimum during verification or eligible hash upgrades. OpenAPI exposes both contracts. Future change/reset schemas must reuse NewPassword, but those workflows are not implemented. The policy rollout performs no migration, hash rewrite, forced reset or session invalidation. The form counts code points before locking/submitting, removes native UTF-16 maxlength clipping in both modes, retains autocomplete/pasting, and associates invalid-field help/errors without storing credentials.

Cookie: host-only, Path=/, HttpOnly, SameSite=Lax, explicit max-age. COOKIE_SECURE is configurable for local HTTP and required true when WEB_ORIGIN is HTTPS. Session lifetime is bounded and enforced server-side. Session cookie names and lifetimes are API configuration, not frontend claims.

GET /auth/csrf returns a token derived by HMAC from the currently validated opaque session credential; it is not stored in browser persistence. The client sends it on every POST/PUT/PATCH/DELETE. Before authentication, the endpoint creates a random HttpOnly SameSite=Strict cookie and returns its matching token. The exact configured Origin is independently required on all writes, including login/register, and no cross-origin read permission is granted. Tokens are compared as bytes so malformed non-ASCII headers produce 403 rather than TypeError. Responses are no-store. Invitation links use fragments and the root page declares no-referrer.

The same-origin Next handler forwards only required headers and preserves multiple Set-Cookie values. It does not trust browser-supplied forwarded IP headers and does not create a competing session. API_URL is server-only and read at request time. Upstream failure produces a truthful 503. The frontend never automatically retries a write; unknown outcomes retain drafts and warn about possible duplicates.

## Brute-force limits and concurrency

PostgreSQL stores attempt timestamps under SHA-256 account and peer-IP keys. Each request locks both bucket keys in sorted order using transaction advisory locks, checks a rolling window, persists attempts and commits before password verification. Failed and successful attempts count. Defaults: 5 per account / 15 minutes, 100 per shared peer IP / 15 minutes. Expired attempt rows are removed on future attempts. Uvicorn must run --no-proxy-headers; otherwise its loopback proxy defaults can trust forged X-Forwarded-For values. The Next proxy strips those headers regardless. This local limiter has shared-IP lockout/throughput limitations and is not a full internet abuse-control system.

All membership mutations, invitations and project writes first lock the workspace row, then read the caller's current role. Invitation acceptance locks workspace before invitation, refreshes the invite under lock, verifies pending/unexpired/email match, rechecks inviter privilege and inserts the unique membership and consumed state in one transaction. Consistent lock order prevents the obvious invite/role deadlock. Concurrent owner demotions preserve one Owner; concurrent accepts produce one membership. Reads use current membership joins. No frontend role control substitutes for backend enforcement.

## Roles and API contracts

Owner: read/write/invite/manage roles; cannot demote/remove final Owner. Admin: read/write, invite and manage only Member/Viewer; cannot promote self, affect Admin/Owner or issue Owner/Admin invitations. Member: read/write projects. Viewer: read only. Only an Owner can promote an existing member to Owner. Invitation creation never grants Owner.

Existing routes are retained: POST/GET /api/v1/projects and GET /api/v1/projects/{id}. Create and list now require workspace_id; create forbids creator_id/status injection. PATCH /projects/{id} edits bounded title/description after write-role enforcement. List remains newest-first with deterministic UUID tie-break and 50-row UI pagination. Unauthorized resources use the same 404 response as absent ones. Expected validation, unauthenticated, forbidden, missing, duplicate, throttled and DB failures use structured 422/401/403/404/409/429/503 envelopes. Readiness checks the new tables/columns, not only network connectivity. Liveness remains DB-independent.

Auth routes: register/login/logout/me/csrf. Workspace routes: create/list/detail/members, invitation create/list/revoke, role PATCH, membership DELETE. Invitation acceptance requires authentication and CSRF; no unauthenticated resource preview exposes workspace data. The invitation link is returned only from authorized creation and never reconstructed by listing. Expired is a derived read status; accepted/revoked timestamps and statuses are persisted. No email is sent.

## Frontend state and preserved design

Existing semantic palette, Button, navigation, ProjectForm, project list/detail, theme and responsive layouts are retained. Added auth forms, account menu, native workspace selector, creation page, member/invite settings and acceptance page. AuthGate blocks protected children while session checks are pending and clears component state on account/workspace/route changes. Request generations prevent stale session refresh responses overwriting newer identity. A workspace ID in sessionStorage is only a preference and is matched against authorized server workspaces. No password, session token or invitation token is stored there. CSRF tokens live per request; invitation fragments stay in URL/in-memory flow until consumed.

Mobile navigation includes native select/summary controls in its visibility-aware focus trap and restores focus on Escape. Destructive membership/role actions use confirmations and only update server state on real success. Viewer project creation and editing controls reflect the returned role, with backend checks independently enforcing it. Permission revocation is enforced on subsequent requests; no real-time push is claimed.

## Verification, observability and limits

Stage 01 test scenarios remain with real registration/workspace setup. Integration tests use the guarded PostgreSQL test database and fresh migration schema for old-record preservation. No SQLite/mock auth substitutes. Playwright exercises real UI/backend/database in Chromium desktop/mobile/tablet. Auth network traces are off because they contain credentials; safe home screenshots remain. An explicit-only pytest experiment intentionally expects unauthorized success and must fail independently of the passing suite.

Sanitized security event logs contain event codes and non-secret actor/workspace UUIDs only. DB errors log exception type only and SQL engines hide parameters. There is no durable audit store, production TLS/SSO/MFA/recovery, verified email ownership, full penetration test, multi-agent orchestration or public deployment. Legacy backups/production operations require an operator; no rollback/reset shortcut is authorized.

Dependencies: existing Next 16.4.2/React 19.3.1 stack and PostgreSQL 18.6 retained; argon2-cffi 25.1.0 and email-validator 2.3.0 added through uv.lock. TypeScript 6.0.3 is required by the present parser; ESLint 9.39.5 satisfies current Next plugin peer ranges although npm marks it deprecated. Upgrade when compatible, do not disable checks.

References checked during implementation: [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html), [argon2-cffi API](https://argon2-cffi.readthedocs.io/en/stable/api.html), [Next rewrites/proxy documentation](https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites) and installed Next route-handler documentation. These inform the design; they do not certify the implementation.

## Product Manager contract and persistence

`pm_schemas.ProductDocument` is the sole authoritative output/edit contract. Pydantic forbids unknown fields and wrong scalar types. It bounds all text/collections and validates stable unique node keys, story format, nonempty Given/When/Then criteria, valid requirement/dependency references and an acyclic story dependency graph. Limits are eight epics, forty stories, 160 criteria, 80,000 document characters / 512 KiB. Root overview/scope/uncertainty nodes live once in `ProductPlan.content` JSONB; epics, stories and criteria live in relational tables and are assembled with three ordered bounded queries. The API does not persist a second full-PRD JSON copy. Stable child UUIDs are retained on unchanged keys across edits.

Each attributed node records brief/title/description/context/suggested/assumption/human provenance. Provider-supplied quotes must be literal substrings of the selected input; source claims of human authority are rejected. Context stores exact version/revision/hash and bounded source-node snapshots, including transitive origin and blocker dispositions. The server carries unresolved blocking confirmations forward even if a later model omits them. Editing compares semantic content and parent keys, disregards client provenance and records the actual session actor for changed nodes. Blocking original wording cannot be erased or downgraded; human resolve/defer needs a reason and recorded actor/time. Textual matching does not establish semantic entailment or business truth; approval requires human review.

`ProductManagerRun` stores actual initiating user/session, workspace/project, executor fencing UUID, client request UUID, versioned canonical request/snapshot hashes, immutable input snapshot, provider/requested model, prompt version/hash, start/deadline/completion times, returned identifiers/usage and safe error/diagnostic references. Internal diagnostics retain exception type, validation locations and allowlisted provider status/request ID/Retry-After, not raw bodies/headers/stack traces or credentials. Raw reasoning text is neither persisted nor exposed. No dollar estimate is fabricated.

`ProductPlan` has monotonically increasing per-project version, optimistic revision, draft/approved/superseded state, root content hash, generating run or human-copy source, editor and approval evidence. Same-project composite FKs bind runs, sources and child ownership; unique constraints prevent duplicate request/copy IDs and duplicate version/run results. A partial unique index permits one current approval/project and another one active run/project. Workspace locks serialize version allocation, edits and approvals. The Stage03 migration is additive, forward-only and never rewrites existing project/auth records. Migration probes seed populated Stage01/02 schemas in the guarded test DB and compare original values exactly after real upgrades.

Plan detail holds a shared lock on its root while assembling the relational graph, keeping root revision/hash and children coherent during a concurrent save. Run reads similarly hold shared locks while joining resulting plan references. A forced real PostgreSQL reader/writer schedule verifies that an editor waits, the first read returns its original coherent revision, and the next read returns the saved revision.

## Provider and execution lifecycle

Stage03.2 adds an operator-only readiness report, not a new application endpoint or generation authority. `scripts.check_pm_config` remains offline; explicit --check-model runs one official SDK models.get GET against the fixed Google endpoint with10s server/HTTP and12s outer deadlines, no retries/pagination/proxy/redirects and the existing bounded response transport. It touches no database or user/project context. Typed statuses preserve missing/invalid config, unsupported metadata/operation/account access, credentials, unavailability,429, timeout and unknown. Only complete exact metadata with generateContent/compatible output limits and the selected model's reviewed structured-output documentation can be ready_for_attempt; unreviewed models remain unknown. No selection or credential is changed. Safe validation/errors omit private inputs, headers and bodies; generation_requests0/live_generation_verified=false are invariant.

The actual account metadata list includes models/gemini-3.8-flash with generateContent, input1048576/output65536, using installed SDK2.31.0. Official Google documentation confirms structured outputs and LOW thinking. This is point-in-time metadata/documentation evidence, not proof of live generation, schema grammar acceptance, billing tier or remaining quota. Historical upstream503/UNAVAILABLE after1537.654ms and upstream504/DEADLINE_EXCEEDED remain failed runs. Generation90/95/100s budgets are unchanged; no local availability fix is claimed.

Gate B captures a native provider-readiness command/log and strict timestamp/attempt/source/profile/exact-A-receipt-hash artifact before its single live browser command. Nested paid preflight and Gate C validate that stored artifact without network. A non-ready report stops before generation. A test-only browser route allowance forwards the original first PM POST and aborts subsequent POSTs before dispatch; attempted/forwarded/blocked counts must be1/1/0 for B to pass. This does not replace application idempotency/authorization or constitute a provider-wide quota. The same actual generated plan is independently audited as a draft, edited, approved/reloaded and denied to an unrelated user. A passing readiness artifact alone never qualifies as B or VERIFIED.

One official maintained Google GenAI SDK adapter implements the typed provider protocol. This matches the owner's Gemini credential; OpenAI/Model Hub routing is out of scope. Settings load the ignored root `.env`, then API `.env`, with process environment highest precedence. `GEMINI_API_KEY` or `ORBA_PM_API_KEY` is a SecretStr. `ORBA_PM_MODEL` has no default and must be an explicit Gemini identifier. No credential is inferred from the development assistant. Configuration capability reports presence only; it does not claim connectivity or successful generation.

On 2026-10-19 the owner explicitly selected `gemini-3.8-flash` and requested restrained quota use. Local settings choose one active request, three attempts/account/hour, six globally/hour, a 90-second provider timeout and 6000 output tokens. The timeout was raised from60 after an actual provider504 DEADLINE_EXCEEDED; that failed run is preserved and no automatic retry occurs. Code defaults remain configurable (two/five/twenty and60 seconds respectively). Google documents native structured output support and a 65,536 output-token ceiling for the selected model; ORBA uses the lower local cap. Actual RPM/TPM/RPD depend on the provider project/tier and are not exposed by the model metadata endpoint. Application budgets are not estimates of that quota. The historical Stage03 Full workflow used at most two small sequential positive requests per run; six actual generation attempts were recorded across its manual repairs and verification. Stage03.1 replaces that mixed workflow with deterministic Gate A and a separately authorized Gate B that performs only one real browser generation. One explicitly authorized Stage03.1 request later received upstream HTTP503 UNAVAILABLE; its failed run/no-plan state and nonzero gate receipt are preserved, without a retry. No account billing changes occur. See [selected model](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash) and [provider quotas](https://ai.google.dev/gemini-api/docs/rate-limits).

The current prompt is `prompts/product_manager_v2.txt`, version `pm-v2`; version1 remains unchanged for historical audit. Prompt version/hash are stored on each run. It requires proportional scope, explicit assumptions/questions, testable stories/criteria and exact-source traceability, treats brief/context as untrusted data, forbids tool execution and returns only the schema. Version2 explicitly omits model-inappropriate human-owned metadata and permits proportional single-epic scope. The SDK receives schema-constrained JSON output, but the server independently validates the actual response and graph/source invariants. It requires one complete STOP candidate and rejects refusals, truncation, unexpected tool/code parts or malformed JSON. The fixed official endpoint uses a capped 1 MiB uncompressed response transport, no redirects/environment proxy, one SDK attempt, no automatic continuation and no function calling. Every request has an outer timeout; no unbounded SDK retries.

The provider grammar is projected from the authoritative Pydantic schema: constants become enums; unsupported string constraints, defaults/titles and nested maximum-array hints are omitted to fit Gemini's supported grammar/state budget. Version2 also removes optional human/inherited attribution and confirmation-disposition metadata from generation hints and excludes human source kind. The full edit/output schema, defaults, length/array/key/type limits, graph checks, source validation and persistence bounds remain unchanged and mandatory after the response. A model still cannot assert human authority or resolve confirmations. The adapter uses normal parsed responses; raw-only mode is deliberately disabled. Isolated synthetic-HTTP tests exercise the actual SDK's model/usage extraction, explicit thinking, one-attempt errors and strict validation; they are not live model evidence. Upstream504, transport and local-envelope timeout origins remain distinct. Every reviewed model receives the explicit validated thinking level; no provider-default fallback is used.

### Stage03.3 configuration and request identity

`pm_models_policy` holds three reviewed stable Gemini identifiers and model-specific thinking support. It is a small policy table, not a router or Model Hub. Settings, read-only readiness and adapter share it. LOW is the default;3.8 rejects minimal, while3.6/3.5 Flash-Lite permit it. Missing provider remains a setup state; invalid configured values fail closed, including at startup, with input-hidden validation diagnostics. The runtime model stays explicit and historical requested/returned model strings are not revalidated against today's list.

The new content bound sums UTF8(prompt), UTF8(canonical provider hint) and UTF8(canonical authorized snapshot). Default48000bytes, configurable8192-96000. It supplements existing character/context/body bounds and accepts equality. For a new UUID it runs after membership/session/replay checks and before insertion/dispatch. Raw request hashing rejects invalid Unicode without exposing it. Exact replay returns the original run despite current lower caps/model/prompt changes; different payload with the same UUID still conflicts. The adapter independently checks copied settings and the same size formula before creating a client. Counts/hint hash/thinking/output/input limits are stored as the run's original safe generation_configuration and retained when terminal timing/error diagnostics merge.

Gate B's profile additionally binds thinking, content cap and provider-hint hash, separately from authoritative-schema hash. Readiness checks the exact chosen model's capability URL and limits; C/nested preflight validate stored artifacts without a request. No schema migration, credential change, history rewrite, live latency improvement or provider-availability fix follows from these changes. See [the dated investigation](STAGE033_PROVIDER_RELIABILITY.md) and [test plan](STAGE033_TEST_PLAN.md).

```text
Authenticate + Origin/CSRF + body/input validation
  capture scalar actor/session UUIDs; CLOSE the dependency DB session
  reserve pending (global advisory admission -> workspace -> project -> session locks; COMMIT)
  pending -> running (recheck original authority/executor/deadline; COMMIT confirmed)
  RELEASE all DB connections -> ONE bounded provider request
  validate actual JSON / graph / provenance / context blockers
  workspace -> project -> run -> original session locks, fresh authority + deadline
  persist entire graph + actual metadata -> recheck clock/session -> succeeded (ONE COMMIT)
  response uses a fresh persisted read
```

Provider/schema errors persist failed status and no plan. Expired leases become interrupted; their actual provider failure cause can remain recorded separately. Terminal success is never replaced by a late failure. A final commit acknowledgement can be lost after success: the service reconciles by fresh read and otherwise returns `run_outcome_unknown`, never blindly retries execution or labels it failed. Exact idempotency-key/payload replay returns its persisted run; mismatched input is 409. Replay never resumes pending/interrupted work. Global local defaults are two active requests, one/project and five attempts/user/twenty globally per hour (including failed/missing-config attempts). Admission uses PostgreSQL locks, not an in-memory/distributed claim.

Each DB phase uses pool timeout 2s, connection timeout 3s, lock timeout 1s, statement timeout 2s and transaction timeout 10s (PostgreSQL18). Pending lease is 20s; running lease is provider timeout +45s; startup dispatch budget is 60s and overall publication fence 285s. PM POST/PUT bodies have a five-second streamed-read deadline and 256/512 KiB limits before JSON parsing. The proxy preserves ordinary 15s upstream behavior and permits 290s only for generation POST; the browser generation bound is 300s and caller AbortSignals are retained. A client disconnect can leave its bounded synchronous server thread running, so usage may still occur. This is best effort continuation, not cancellation, resume, a job queue or an exactly-once billing guarantee.

On startup and every five seconds a bounded sweep locks at most 100 expired runs with SKIP LOCKED and marks them interrupted. Project run GET/admission also reconciles expired leases. No provider request is recovered/replayed. Database outages are reported and reconciliation retries its read/update on the next sweep; no imaginary recovery work is displayed.

## PM APIs, authorization and UI

All routes below are under `/api/v1/projects/{project_id}` and require current project/workspace membership. Cross-workspace IDs return private 404, including run diagnostics. Writes also require Origin/CSRF and the original active session. Viewers read; Member/Admin/Owner generate/edit/copy drafts; only Owner/Admin approve. Publication checks current authority twice (including after graph flush) using fresh database time and the initiating session. Logout/role changes serialize against finalization via locks; if authority changes first, no plan commits. Once a valid publication commits, a later logout does not retroactively erase it.

| Method/path | Contract |
|---|---|
| POST /pm-runs | client_request_id UUID, brief, optional instructions and exact context_plan_id/context_revision; 201 genuine success, 202 existing active, safe failure otherwise |
| GET /pm-runs | paginated actual runs + configuration capability; optional own client_request_id recovery filter |
| GET /pm-runs/{id} | safe metadata and authorized input snapshot; internal diagnostics stay server-side |
| GET /pm-plans | paginated version summaries; optional own copy_request_id filter |
| GET /pm-plans/{id} | validated complete relational document, provenance/input and actual generation evidence |
| PUT /pm-plans/{id} | expected_revision + whole validated document; draft-only optimistic edit; 409 preserves client draft |
| POST /pm-plans/{id}/approve | exact version + expected_revision; explicit Owner/Admin, no unresolved blocking confirmations; atomic supersession |
| POST /pm-plans/{id}/draft | exact source version/revision + durable client_request_id; free human copy, no model call |

Project detail integrates `ProductPlan` and native-control `PlanEditor`, preserving the shell, ProjectForm, auth/workspace switcher and theme tokens. Overview/backlog/provenance, uncertainty, actual model/usage, exact input snapshots, saved version selector and run history are readable. The editor persists important fields, collection additions/removals, epic/story priorities/references/dependencies and criteria, plus reasoned blocker dispositions. Approval uses a visible exact-version confirmation and cannot operate on unsaved changes. History remains immutable; copies identify their source. Recovery performs GET only; account/project-scoped UUID preferences are nonsecret and grant no authority. An auth epoch prevents an old request's 401 from clearing a newer login. Protected state is cleared on account/workspace/route changes; backend checks remain authoritative.

## Stage03.1 reliability and verification boundaries

The historical Full/Core workflow and its actual results are preserved in VERIFICATION_STAGE03.md. Current verification has three independent gates. `scripts/verify.ps1` invokes fixed deterministic Gate A commands through one shared Python runner. Explicit empty key/model overrides defeat dotenv fallback; migrations and drift target guarded orba_test. All old backend and desktop/mobile/tablet tests remain, with labeled controlled-provider API/browser recovery tests added. Production selects only official Gemini via FastAPI dependency injection; only a guarded test-owned factory overrides it.

`verify-live.ps1 -AllowPaid` requires applicable passing A, explicit opt-in and runtime configuration. One real browser generation validates actual API output, fresh relational draft/hash, human editing and reload, exact approval and reload, fresh approval/hash/actor/time, and unrelated-user denial. Receipts bind source paths/bytes and nonsecret effective provider configuration to command/artifact/result evidence. Gate C recomputes those checks and refuses stale, incomplete, modified, skipped, retried, controlled or missing live evidence. Receipts are local operational records, not cryptographic proof against a machine owner. Frozen package/image acquisition may require ordinary network access; Gate A has no external AI dependency.

The SDK server deadline is T, transport T+5 and asyncio T+10, inside existing lease/publication/proxy/browser fences. Existing JSONB run diagnostics store finite phase timings known before terminal commit; actual acknowledged publication/failure is logged after its transaction exits. Logs never include briefs, credentials or arbitrary provider bodies. Expired leases remain interrupted, and uncertain commits remain GET-reconciled; no new success inference, queue, takeover or resumability exists. See STAGE031_TIMEOUT.md for actual historical504 evidence and its limits.

A browser/proxy disconnect can leave bounded synchronous provider work running. Unknown requests retain a scoped nonsecret UUID, with GET-only status checks. A fresh exact own failed/interrupted run permits one new deliberate request; authoritative pre-admission rejection is separate from unknown outcomes. Input stays in page memory, with explicit authorized snapshot restoration after reload. Saved-result/copy references are cleared only after required result reads succeed. An open editor retains its exact original revision even before local changes; status refresh cannot attach a newer revision to older draft content. An active-project rejection identifies an existing run and clears only the rejected new request reference. Setup/empty states require successful reads; uncertainty notices are neutral. Existing approval, provenance, authorization and revision checks remain authoritative.

Official references: [Google GenAI SDK](https://googleapis.github.io/python-genai/) and [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output). The locked SDK is2.31.0; its source was inspected for timeout/retry behavior. No Architect Agent, tool execution, orchestration, other provider or production-security certification has been added.
# Stage04.1 browser verification boundary

Project POST persistence and Next router commitment are separate events. Browser
setup awaits `/projects/{exact UUID}`, the loaded server-returned project/workspace
identity and selected authorized workspace before reload. Product Plan approval
binds the saved version/revision; approval itself does not increment the content
revision. UI state is checked against the exact API response and a fresh PostgreSQL
repeatable-read, read-only transaction after approval and reload. Existing AuthGate
remounts on account/workspace/path changes; the repair does not replace that guard.

The shared Architect Phase1 performs actual registration/workspace/project/source
setup and human approval without generation. Its human-authored test draft has no
fake PM run. The unpaid-only factory lives in tests, refuses any database except
loopback54330/orba_test and refuses live opt-in. It reads no dotenv/key. A labeled
non-runtime sentinel enables control inspection, while both model-generation POST
routes are rejected before dependency construction. Dependency tripwires and safe
counters provide another check; SQL independently verifies zero runs/artifacts.
It does not return a controlled model response or establish provider readiness.

The future production live browser flow shares Phase1. A context-wide transport
boundary starts closed, opens only after exact approval/reload/source verification
and explicit live opt-in, forwards at most one Architect request, then closes for
all post-generation checks. PM generation remains forbidden. Direct API denial is
tested separately in the unpaid factory. No production bypass flag is introduced.
Receipts distinguish unpaid navigation proof from real-model Gate B. Safe milestone
timelines record paths/status/UUIDs/timestamps; full secret-bearing network traces
remain off. Missing/failed live Architect B keeps Stage04 PARTIAL.
