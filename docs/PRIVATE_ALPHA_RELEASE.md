# Private-alpha release preparation

2026-11-10. **Not ready for deployment to alpha users yet.** The operator-assisted local workflow passes focused controlled-code acceptance. A successful real AI-generated delivery and acceptance of an actual private deployment remain outstanding. No model request was authorized or dispatched during this work.

Stage05C stays **PARTIAL**; overall Stage05 stays **IN PROGRESS**. The previous paid HTTP 504, consumed allowance, source bindings and all failed-demo evidence remain unchanged. This work is not a new Stage05C verification substage.

## A. Approval-state UX correction

`HumanControls.observed()` used to refresh the parent run before reading the saved human-control state. Updating the parent's run revision runs the child's effect cleanup and replaces its AbortController. The continuation could then use the replaced controller or report a stale operation's error against the current controller. A saved decision was consequently shown alongside a refresh error, with the next approval buttons disabled.

The correction completes the authoritative persisted human-state/ownership read before refreshing the parent. Each mutation and action checks the signal that started it. Explicit **Refresh human controls** refreshes both the human records and the parent run, so its expected revision also reflects persisted state. Snapshot/identity checks, authorization, CSRF, pending-request recovery and optimistic concurrency remain enforced. No backend authorization, credential, lease, fencing, proof-validator, publication-guard or migration code changed.

The new regression failed on the old production build and passed after the repair. It retains actual FastAPI/PostgreSQL responses and delivers them across a browser render turn; it supplies no fake application response. Another test deliberately fails the follow-up read after a real policy commit: the UI stays blocked, exactly one failed read is observed, and the policy POST is not repeated. Only the explicit refresh restores the current state and enables approval. No automatic GET/POST retries, sleeps or browser retries were added. This does not establish the historical ECONNRESET cause. See [React's effect cleanup contract](https://react.dev/reference/react/useEffect).

## B. Controlled-code delivery acceptance

The browser suite runs the production Next.js build, real FastAPI behavior, migrated guarded PostgreSQL, real worker/lease services and real resource-limited Docker execution. The test-only application denies planning-provider dispatch and has no real provider credentials. Test-only workers explicitly receive controlled source or a controlled failure; they never construct the real Implementation Agent.

**8 browser cases passed**, native exit **0**, no skipped/flaky/retried cases:

- Existing controlled-source execution, QA, authenticated ZIP and reload.
- Concurrent approval keeps exact-task consent.
- Withheld QA publication preserves an unknown execution outcome.
- Sensitive-task policy/request/Owner approval proceeds without manual-refresh workarounds, then controlled execution, ZIP and reload work.
- A genuinely failed follow-up read requires explicit recovery.
- Controlled provider failure, unknown/timeout outcome and rejected response each persist, reload and expose no artifact or fabricated completion.

Controlled source is the existing uppercase stdin/stdout fixture, **not model-generated CSV software** and not implementation of the broader planning fixture. A separate read-only SQL connection checks the spec checksum, real lease/fence, attempt, QA, artifact hash and unchanged planning-task state. The downloaded ZIP independently matches its SQL hash, contains exactly `main.py`, `README.md`, `orba-manifest.json`, and its manifest hashes match the actual source bytes. Selected example acceptance remains separate from whole-task completion.

Controlled sensitive-task test artifact: `controlled-delivery/sensitive-controlled-source-not-ai-generated.zip`, SHA-256 `ce5c34846abaae71eaaf07e11e1215bee35503c8a933eca7546ab80bcaa952c7`. This is controlled-code evidence only. The original genuine Gemini attempt produced no artifact and remains failed.

## C. Essential release checks and actual results

| Check | Result and practical limit |
|---|---|
| Authentication, CSRF/Origin, current membership and roles | Focused real PostgreSQL tests passed; no client-only authority or authorization bypass added. Registration/workspace/project onboarding is exercised through the real UI. |
| Delivery and worker security | Exact consent, scope, source binding, one-shot reservation, current credentials, revocation and fencing are exercised. No engineering-completion endpoint was introduced. |
| PostgreSQL concurrency | Existing credential-expiration and human-control race groups passed with real transactions, including post-lock authorization. |
| Docker isolation | Actual positive/negative execution tests passed: nonroot, no network or host mounts, read-only root, bounded CPU/memory/PIDs/output/time, actual container exit/log agreement. A Docker container is not a production security certification. |
| Provider errors | Clear failed/unknown/rejected-response wording, consumed one-attempt allowance, no automatic retry, no accepted source/execution claim and no downloadable artifact. Unknown outcomes retain uncertainty. |
| Artifact access | Actual authenticated retrieval and SHA-256 validation; separate-user access returns 404 in backend acceptance. Artifact reads require current authentication/project membership, use attachment/no-store/nosniff headers and do not execute source in the browser. |
| Reporting security | **74 publication/redaction tests passed**, including duplicate-key rejection and safe diagnostics. Raw authenticated failure logs remain withheld; no broad exceptions were introduced. |
| Backend acceptance | **103 passed**, zero failures/errors/skips, native **0**. One existing Google SDK deprecation warning remains recorded. |
| Schema | `alembic check` native **0**, no new schema operations. No migration or production reset was needed. |
| Static/build | Ruff, formatting, TypeScript, ESLint and production build exited **0**. |
| Dependencies | Complete checked `pnpm audit --prod --json` reported **0 advisories** across 114 production/optional dependency entries; `uv pip check` exited **0** for compatibility. This is not a Python/container/host vulnerability assessment. |
| Deployment | No deployment, TLS endpoint, private-access gateway or backup/restore acceptance was performed. Local loopback HTTP tests do not certify those requirements. |

Focused backend command:

```powershell
uv run --directory apps/api python -m pytest tests/test_delivery_alpha.py tests/test_auth_workspaces.py tests/test_scheduler_security.py tests/test_scheduler_credential_races.py tests/test_human_control_races.py -q
```

It must run with guarded `orba_test` at loopback port 54330 and `WEB_ORIGIN=http://localhost:3000`, matching TestClient fixtures. Browser services use origin `http://localhost:3001`. Never run those suites concurrently against this database.

The local convenience command `pnpm --dir apps/web test:e2e:delivery` uses the existing credential-free test factory. The recorded acceptance used an equivalent native Playwright configuration with explicit service working directories/import root and `next start` after the production build. Native commands, timestamps, exits and sanitized outputs are retained in the receipt.

Development failures are preserved separately: an initially over-anchored test-selection expression ran no test bodies; the old-build approval regression failed; the first backend invocation used the browser origin and was correctly rejected by CSRF/Origin guards; the corrected invocation passed. Ruff initially rejected import ordering and passed after correction. The first dependency-audit stream withheld its JSON opening line under the line-oriented guard; a separate complete strict-JSON capture retained valid audit evidence. None of these earlier results was rewritten or counted as a passing check.

## D. Remaining blockers by priority

1. **P1 — Real product outcome unverified.** The only genuine generation request returned HTTP 504. No real model-generated source, execution, independent QA, artifact or delivery-history reload was accepted for that attempt. Its cause and token/billing usage remain unknown. Its allowance cannot be reused.
2. **P1 — Actual private deployment not prepared/accepted.** Choose the host and closed cohort; restrict ingress before exposing registration. Require HTTPS and an exact `WEB_ORIGIN`, `COOKIE_SECURE=true`, private API/database bindings, unique protected non-development database credentials and least-privilege application access. The sample Compose database credentials are local development configuration. Prove backup/restore and restart/ownership recovery on that target. No changes to real credentials or external infrastructure were made here.
3. **P1 — Execution-host acceptance outstanding.** Run untrusted generated code on an approved dedicated worker environment, with the pinned image and existing restrictions, no host secrets/mounts/Docker socket inside tasks, and tightly restricted access to the daemon. Assess patching, image/host exposure and operational cleanup on the chosen host. Docker's security boundary includes the daemon and kernel, beyond container flags: [Docker Engine security](https://docs.docker.com/engine/security/). HTTPS termination must be explicitly configured: [FastAPI HTTPS deployment](https://fastapi.tiangolo.com/deployment/https/).
4. **P2 — Broader product release coverage.** The full backend/browser regression pipeline, all-device/browser acceptance and chosen-host operational smoke were not run for this source. Focused checks are genuine but do not substitute for those unperformed checks. Stage05C remains PARTIAL; historical gates cannot certify this source. Package any required reviewed verification fixtures for reproducibility before a full release run.
5. **P2 — Operator-assisted onboarding/recovery.** No email verification, password-reset delivery or self-service operations are claimed. A closed trusted cohort needs an explicit operator support/account-access procedure. Expired/revoked acknowledged ownership requires reconciliation; no automatic retry or whole-task completion is promised. Explain that task/examples go to the configured external model before consent.

Deferred scope: Mission Control, MCP, new agents, repository cloning/PR automation, arbitrary shell/dependencies, broad multi-task completion and autonomous repair. The supported delivery profile is one dependency-free Python 3.12 stdin/stdout CLI and a source ZIP with selected-case QA. Historical Windows listener attribution and ECONNRESET stay unexplained; these passing product tests do not prove their cause or global transport reliability. Do not resume that diagnostic loop absent a directly blocking product failure.

## E. One future genuine AI delivery — NEW AUTHORIZATION REQUIRED

**Do not execute these generation steps now. No new paid allowance exists.**

1. Obtain explicit authorization for exactly one new billable request, including exact model, output/input limits, deadline and zero retries/fallbacks. Proposed scope remains the reviewed CSV-summary CLI, `gemini-3.8-flash`, at most 6,000 output tokens and 45 seconds. Confirm the explicit input budget against the new approved task's actual request before spending; the current adapter also caps the UTF8 serialized spec at 65,536 bytes. Metadata/configuration readiness alone is not execution evidence.
2. Bind fresh evidence to the current branch/source fingerprint. Use production application settings and real authentication, **not** the controlled test factory, sentinel model/key or controlled worker module. Preflight Docker, pinned image/resources, deterministic independent checks, safe reporting, SQL and authenticated artifact access without generating anything.
3. Create a fresh isolated demonstration project/run/task using the exact reviewed human-authored CSV PRD/architecture (or separately approved genuine plans). Approve the precise immutable sources through the UI. Apply the human dispatch policy, request/approve the exact task and approve its four CSV input/output/exit checks with explicit external-model consent. Independently verify source/task/policy/actor/revision/hash bindings in SQL. Do not reuse the consumed spec, old approvals, request marker or historical receipts.
4. Provision one new project-scoped capacity-one `implementation_cli` worker through the existing operator mechanism. Store its credential in a new restricted private file outside the repository. Keep model credentials server/operator-side and out of the prompt, container, command output and artifacts. Do not rotate real account credentials merely for the demonstration.
5. Only with that new paid authorization, execute exactly once:

   ```powershell
   uv run --directory apps/api python -m scripts.implementation_worker run-once --spec <NEW_APPROVED_SPEC_UUID> --credential-file <NEW_PRIVATE_WORKER_FILE> --allow-paid
   ```

   Configure the real model/key through the approved local secret mechanism. Preserve actual dispatch, response/usage when available, timings and native exit. A failure or timeout consumes the allowance; stop generation without a replacement call. Do not reuse the old private capture helper, whose source binding belongs to the previous demonstration.
6. Accept only the actual returned source satisfying the implementation contract. Preserve exact source bytes/hashes and provenance; no manually substituted implementation. Execute it under the existing Docker restrictions and independent approved/negative checks, retaining actual exits/stdout/stderr/hashes. A failed QA result is not verified software.
7. Verify any successful artifact against independent SQL, source/manifest hashes and authenticated download, then reload the actual UI and check unrelated/anonymous access denial. Revoke/remove only the newly owned worker credential and preserve reconciliation/teardown history. Report generation, execution, selected-check acceptance and delivery separately. Stop after the bounded attempt.

## F. Verdict, source and evidence

**Controlled-code local acceptance: PASS. Limited private-alpha deployment: NOT READY YET. Production readiness: NOT CLAIMED.**

Current application fingerprint: `17d278466838a9cfee0b12eaeabf245dc3f1412abee6c5b6f4995a0f7e3c1ffd` (333 files). Branch `product/private-alpha-214d0293`; HEAD/base remains `fbf73afb164282e93a00cbc35bca330b2d6f5eab`. Source delta from intake: two new browser test files and six changed implementation/test/package paths; documentation is additionally hash-bound in the new receipt. No backend runtime authorization, scheduler, model adapter or migration change occurred.

New immutable evidence: `C:/Users/vaish/.gstack/projects/OBRA/release-prep/20261110-release-prep-01/release-prep-receipt.json`. It records applicable commands, preserved development failures, fresh source bindings, controlled-code proofs, artifact checks, preservation results and remaining limitations. Historical and failed-demo receipts remain applicable only to their original source/outcomes. No staging, commit, push, external deployment, paid request or credential rotation occurred.
