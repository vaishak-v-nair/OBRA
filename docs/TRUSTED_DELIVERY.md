# Trustworthy delivery: bounded CLI milestone

2026-11-13. **PARTIAL**: the controlled-source delivery chain passes; genuine AI-generated delivery remains unverified. No paid model request, deployment, staging, commit or push occurred. Stage05C remains PARTIAL; overall Stage05 remains IN PROGRESS.

## A. Actual implementation map

| Boundary | Existing authority / persisted evidence | This milestone |
|---|---|---|
| User request → PM | `pm_service.reserve/generate`, `pm_provider`: authenticated, snapshot-bound provider attempts and relational Product Plans | Inspected; no new PM model call. The browser used a clearly human-authored CSV fixture. |
| PRD approval → Architect | `architect_service.reserve/generate`: exact approved PRD IDs/version/revision/hash, current original-session checks and relational architecture/tasks | Real approval UI/API/SQL exercised with human-authored fixtures; no Architect generation. |
| Architecture → run/tasks | `orchestration_service.snapshot_source/create_run`: immutable source/task snapshots and DAG | One actual CSV root task created through the application. |
| Scheduling → claim/ack | `scheduler_service.tick/claim/lease_operation/publication_guard`: PostgreSQL dispatch, credential, scope, approval and fencing | The separate worker process invoked the production bounded scheduler/claim services. It did not use a separate perpetual scheduler process. |
| Generation | `GeminiImplementationAgent`: explicit model/key/paid opt-in, one attempt, no tools/retry/fallback | Only the controlled-source dependency ran. Its provenance is explicitly `controlled_source`, not Gemini. |
| Source acceptance | `delivery_service.publish_step`, `delivery_evidence`: exact two-file body, immutable hashes, contract/provider binding | Persisted before materialization/QA; incomplete or ambiguous source rejected. |
| Materialization/execution | `DockerSandbox`: trusted fixed bootstrap, source hashes before exec, actual Docker state/exit/transport observations | Real resource-limited Linux containers; no generated source execution on the host. |
| Independent QA | Frozen human-approved input/output/exit cases, host-side comparison and complete persisted observations | Five CSV cases / ten assertions passed. Model text and program output claiming success have no authority. |
| Artifact | `make_archive`, `artifact_is_verified`: canonical source/manifest/QA ZIP, immutable PostgreSQL bytes and checksum | Actual archive, SQL and downloaded file hashes agree. |
| Delivery/reload | Current workspace authorization, CSRF-protected download receipt, browser hash check against both history and response header | Authenticated download and UI reload observed; unrelated workspace denied. The receipt is explicitly an authenticated browser report, not proof of installation or task completion. |

## B–D. Confirmed gaps and focused repairs

The pre-repair tests genuinely failed: a terminal `checks_passed` transition accepted no QA; a real Docker run that failed QA still created an artifact. The first reproduction also retained a test setup error before its contention-independent publication boundary; correcting that setup then reproduced the missing-QA acceptance directly.

The repair adds no new execution profile, agent, dashboard or general verification framework:

- `delivery_contract.py`, `delivery_evidence.py`: strict typed process/source/QA records; complete ordered mandatory-check comparison; exact input/source/check hashes; observed exit/output assertions; rejection of missing, skipped, contradictory or differently bound evidence.
- `delivery_models.py`, migration `ea150001`: additive nullable accepted-source and event-detail columns, expanded observation kinds, and a database trigger forbidding replacement of accepted source. Existing history is not backfilled or rewritten. Downgrade remains intentionally non-destructive.
- `delivery_service.py`, `delivery_worker.py`: persist accepted source first, publish actual phase observations under existing ownership guards, require complete matching QA for success, and produce no deliverable on failed QA. Canonical ZIP bytes must match the exact source and report. Reads/downloads reject incomplete or inconsistent persisted evidence.
- `delivery_sandbox.py`: freeze validated input, verify materialized hashes before exec in each container, and retain real container identity/start/terminal state, fixed command, image, limits, stdin hash, exits and output hashes. An unconfirmed terminal state does not emit a finished observation.
- `implementation_agent.py`: reject duplicate decoded JSON members and empty/whitespace-only files; distinguish observed HTTP 504, provider access denial, local/transport unknown outcomes and malformed responses. Input admission uses an explicit conservative 8,192-token wire-byte bound; this is not an exact provider tokenizer measurement.
- Delivery API/UI: a verified artifact requires source, QA, history and ZIP integrity together. The UI distinguishes allowance reservation, accepted source, execution observations, failed verification, provider failure, unknown outcome, verified deliverable and browser-reported delivery. Incomplete reads clear stale result cards until explicit **Check delivery status** recovery. No automatic GET/POST retry was added.

The changes comprise 20 source/config/test paths: eight backend runtime files, one migration, seven backend test/fixture paths, three frontend files and one browser case. The exact inventory and hashes are recorded outside the repository in `reviewed-change-inventory.json`.

## E–F. Evidence contract and QA limits

`provider_reserved` proves allowance reservation, not an HTTP request. `generation_requested` records the adapter invocation boundary; a crash/network interruption can still leave the actual provider outcome unknown. `code_received` requires accepted content and provider/source binding. Materialization, per-case start/finish, QA completion and terminal publication are separate ordered observations. All protected worker publications retain current approval, credential, run, scope, lease and fencing guards.

The server recomputes the QA verdict against the immutable contract; it does not trust `all_checks_passed` alone. Every mandatory case must appear exactly once, in order, with actual matching source/input/process evidence. Actual exit and stdout hash must match the preapproved expected values. Raw arbitrary program output is not promoted into trusted diagnostic text; bounded process outcomes and stdout/stderr hashes are retained.

The immutable source ZIP contains only `main.py`, `README.md` and the canonical provenance/QA manifest. `download_verified` is an authenticated browser's checksum-verified-download report. It cannot grant QA success, ownership, or completion. The independent browser acceptance additionally saved and hashed the actual file and reloaded the real UI/SQL history. No claim is made that the user installed or subsequently ran it.

Passing the selected examples does **not** establish complete requirement coverage, safe behavior on all inputs, dependency completion or production security. All engineering task rows remain `awaiting_executor`. Legacy terminal rows lacking the stronger evidence remain visible but do not qualify as verified downloads; no historical evidence is invented to upgrade them.

## G. Focused adversarial coverage

| Attack / failure | Executed protection |
|---|---|
| Model claims completion; missing/empty/partial source; duplicate fields/escaped duplicate paths | Production adapter/CodeBundle regressions reject the response; no model-controlled completion field is accepted. |
| HTTP 504, provider access denial, timeout/network interruption | SDK doubles exercise safe categories; the actual installed SDK also used an in-process synthetic HTTP transport to prove one POST and 40-second propagation. These are not real provider requests. Existing persisted failure tests prove no artifact/repeat allowance. |
| Source executed differs from source accepted/materialized | Actual Docker mismatch rejected despite otherwise matching stdout; persisted attempt fails with no artifact. |
| Program prints SUCCESS or exits unsuccessfully | Real Docker QA compares actual output/exit, not success-looking prose. |
| QA never runs, returns no report, omits cases, claims skipped/passed, uses wrong check/source hashes or boolean exits | Real PostgreSQL publication tests reject the targeted contradiction and leave no successful state/artifact. |
| Artifact differs from verified source/report | Transaction rejects tampered ZIP; authenticated reads/downloads independently revalidate the canonical bytes and checksum. |
| Stale approval, expired lease, revoked worker or forged fencing | Fresh-source/expiry tests plus existing real PostgreSQL credential/protocol regressions reject ownership/publication. No auth guard was weakened. |
| Workspace failure | Actual unrelated-browser-context history/download requests return 404. |
| Missing/incomplete persisted proof or incomplete UI read | Real PostgreSQL malformed-terminal fixture is not deliverable. An explicitly identified browser read fault clears success/download UI; one read occurs, followed by user-triggered recovery. |

## H. Actual commands and results

| Scope | Result / native exit |
|---|---|
| `pytest tests/test_delivery_evidence.py tests/test_delivery_alpha.py tests/test_private_alpha_security.py tests/test_human_control_projection.py -q` | **158 passed / 0**: 23 new evidence cases, 38 delivery, four private-alpha security, 93 nested-proof regressions. No skips/xfails/retries. |
| Earlier focused delivery + credential-race/protocol run | 95 passed / two test-setup expectation failures, **exit 1**, retained. The corrected stale-approval/lease cases pass in the 158-test run. The passing credential/protocol results are not relabeled as a passing whole command. |
| `node --test tests-unit/publication-guard.test.mjs tests-unit/diagnostic-safety.test.mjs` | **74 passed / 0**, no skips. A previous console-rendering helper exit 1 after native Node 0 is retained separately. |
| Ruff / format on all 15 affected Python files; strict TypeScript; affected-file ESLint | **0** for each final command. |
| `alembic check` against guarded real `orba_test` | **0**, no new upgrade operations. New migration was applied by normal isolated-test migration setup. |
| `playwright test --config playwright.delivery.config.ts evidence-contract.spec.ts --workers=1 --retries=0` | One contextual CSV case **passed / native 0**, all real service boundaries above, zero skips/retries/model requests. |
| Reviewed changed-source Gitleaks / whitespace | **0 / 0**; zero findings, credential matches or scanner exceptions. |

One earlier execution of the same browser workflow passed its application assertions and retained its ZIP/proof/report, but the outer collector rejected the NDJSON stream before retaining the native exit. That collector failure remains exit 1 / native browser exit unavailable. The collector now publishes individually checked structured reporter records; the explicitly repeated acceptance invocation recorded native 0, two safe records and zero withheld stdout/stderr. Neither invocation retried HTTP requests or paid generation. Collection-only `--list` is recorded separately and is not test execution evidence.

## I–J. Unpaid provider assessment and remaining prerequisites

[Google's model documentation](https://aistudio.google.com/docs/models/gemini-3.8-flash) lists `gemini-3.8-flash` and structured output. This does not establish current account access, quota, latency or successful generation. The installed official SDK is 2.31.0. The real SDK synthetic-transport test confirmed one request, no SDK retry, and a 40-second HTTP/server-timeout setting within the 45-second adapter envelope; no fallback/continuation/tool execution is enabled.

The [historical real attempt](REAL_DELIVERY_DEMO.md) returned actual HTTP 504 after 38.688 seconds, before the local 45-second envelope. Its internal cause remains unknown. It accepted no code and produced no artifact. Its paid allowance is consumed and was not reused.

The new [frozen CSV task](../apps/api/tests/fixtures/csv-summary.json) has five deterministic, independently authored cases: aggregation, header-only input, quoted category, invalid amount and wrong header. Its actual prepared spec fits a conservative **5,525 input-token wire-byte bound** including prompt/protocol margin, below 8,192. It requests at most 6,000 output tokens, one candidate/request, 45 seconds, no retries and no paid QA. A 45-second request can still fail; no historical timeout fix is claimed.

**Live prerequisite still missing:** the ordinary runtime in this worktree has neither an implementation model nor its key configured. No credential was copied into it. An operator must inject protected configuration, review provider availability/pricing and obtain fresh explicit permission for the new request/spending budget. Token/request caps are not a certified currency accounting system; actual billing, thinking-token usage and generation availability remain unverified.

## K–L. Source, preservation and smallest next step

Base/head remains `0b010792b4446b272c61e5103bbb3f694a923dc1` on `product/private-alpha-214d0293`; index is empty. Initial fingerprint `fcbdc1b0bb71c1881464fccbd22d219062b798a1e75384ca10b4b14b99eab86b` / 346 files is preserved historically. New canonical fingerprint:

`2e246397523138cc8fc25ec1d885921e6f0d2cabef58d59a5461224802d29505` — **353 source files**. Documentation/evidence are separately hash-bound, following the unchanged source-manifest policy.

Preservation revalidated 11,857 original evidence files, 107 historical receipts/9,509 bindings, 62 indexed receipts/1,886 bindings, all 27 restored fixture files/26 bindings, all 161 exclusions, credential state, original root `.env`, the 29-byte lock and prior private product/demo/checkpoint receipts. The three known machine-local authorization records remain untouched. Next dev regenerated the excluded `next-env.d.ts` type imports; only that generated side effect was reversed, restoring the exact pre-existing bytes and SHA-256, rather than discarding the owner's existing change.

New command/proof/SQL/source/preservation records are retained under `C:/Users/vaish/.gstack/projects/OBRA/trusted-delivery/20261112-evidence-contract-01/`. Failed development attempts and capture failures remain separate; no historical receipt or verdict is restamped. No full Stage05C gate, historical transport diagnostic cycle or new checkpoint was run.

Next: securely configure the adapter and approve exactly one **new** live request for the frozen CSV task and budget. Use a fresh exact approved task/spec, real `GeminiImplementationAgent`, current lease/fencing and the same independent Docker/QA/artifact path. Accept no manually substituted source, automatic repair request or replacement request after failure. Require persisted `gemini_response` provenance, real execution, mandatory QA, authenticated ZIP and reload evidence before claiming genuine AI-generated delivery.

Host-specific execution-host separation, private HTTPS deployment acceptance, off-host recovery and broader release/security checks remain separate release work. Nothing here establishes production readiness or fixes the historical ECONNRESET.
