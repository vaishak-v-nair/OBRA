# Private-alpha deployment readiness results

2026-11-11. **Verdict: PARTIAL.** Portable deployment and controlled-code local acceptance work. No external user should be invited until the host-specific and genuine-delivery blockers below are resolved. Stage05C remains **PARTIAL**; overall Stage05 remains **IN PROGRESS**. No paid request, public deployment, staging, commit or push occurred.

Architecture, exact startup/operator commands, secret files and restore procedure: [PRIVATE_ALPHA_DEPLOYMENT.md](PRIVATE_ALPHA_DEPLOYMENT.md). The original [real Gemini demonstration](REAL_DELIVERY_DEMO.md) remains HTTP504, with its one-request allowance exhausted. This acceptance used explicitly controlled uppercase CLI code, not a generated CSV application or verified engineering-task completion.

## Actual evidence

| Acceptance | Result |
|---|---|
| Current-source backend/config/auth/delivery tests | **81 passed**, zero skipped, native0; one existing Google SDK deprecation warning. Includes secure/closed deployment configuration, secret-file conflict protection, operator recovery/session revocation, real PostgreSQL recovery-vs-login contention, artifact expiry and existing real Docker/auth/delivery negatives. |
| Publication/redaction regressions | **74 passed**, zero failed/skipped, native0. No guard weakening or scanner exemption. |
| HTTPS Chromium workflow | **1 passed**, zero retries/skips, native0: closed registration, operator-created account login, real workspace/project creation, PRD/architecture human approvals, delivery consent, real scheduler/worker/lease, actual Docker execution/QA, authenticated ZIP, desktop/mobile-width layout and reload. Human-authored plans and controlled source are explicitly labeled. |
| Earlier browser attempt | Native1: same workflow correctly blocked at delivery because a generic credential-free check runner blanked the configured model. Preserved separately; not counted as passing. No model or task execution occurred in that attempt. |
| Artifact | Authenticated controlled ZIP SHA-256 `11b3ecffd33358348383b1f66ada0fd834138635084d5ee7c550ff5d35f7edf4`; SQL and download agree. Planning tasks remain `awaiting_executor`; broader acceptance remains unassessed. |
| Isolation/access negatives | Anonymous artifact401; foreign workspace artifact/history404; missing CSRF403; forged Origin/forwarding headers403; revoked worker rejected. Six actual database privilege/immutability attempts were rejected and rolled back. Runtime roles own no tables and cannot create/alter/truncate schema objects. |
| Provider failure | An explicitly controlled `provider_outcome_unknown` fault persisted with no accepted QA or artifact. Zero provider requests. This is failure-path testing, not a new real provider attempt. |
| Backup/restore | Native `pg_dump` and `pg_restore` both0. A **212,343-byte** private archive was restored into a new empty isolated database. **All 43 complete table row sets matched**, including identities, immutable source, lease/fencing, event history and artifact data. Archive SHA-256 `99693effbf72067a711b1ad8c6712902f4c177dae04609219e9f8062a0cdb5f1`. Raw dump stays private outside Git. |
| Persistence/restart | PostgreSQL and app services stopped/restarted; an existing viewer session remained authenticated, history and identical ZIP persisted, and the unknown-provider state stayed unknown. Volumes retained. No live user database was restored over. |
| Current-source follow-up | The final login/recovery serialization change has fresh PostgreSQL regression coverage and a fresh production-image HTTPS login/history/ZIP smoke. The full Chromium workflow preceded that small backend guard; no fresh whole-browser-suite claim is made. |
| Static/package | Ruff/formatting, strict TypeScript, affected-file ESLint and digest-pinned Linux production image builds exited0. Final service startup/readiness and owned teardown passed. No new migration or schema reset. |

Native commands, timestamps, failures, test reports, independent SQL, hash bindings and sanitized evidence are in:

`C:/Users/vaish/.gstack/projects/OBRA/deployment/20261111-alpha-01/deployment-readiness-receipt.json`

Principal passing commands are the focused four-file pytest selection, Node publication tests, `playwright test --config playwright.alpha.config.ts`, production Compose builds/start/restart, and `scripts.database_archive`'s native PostgreSQL tools. This is not Gate A/B/C and does not change Stage05C's verdict. Container flags/local TLS do not establish a host vulnerability assessment, normal external-browser certificate trust or physically separate worker hosting.

Development failures remain recorded: missing initial Compose inputs; copied host dependency links; a database loopback binding unavailable on its internal-only network; synthetic reserved-email rejection; unquoted tmpfs options; an incorrect API image directory depth; the initial local certificate profile; the blank model override; duplicate upstream/edge security headers; missing backup-role sequence SELECT; the exact immutable-event SQLSTATE expectation; and a cached/statistics-query-based race observer. These were corrected within local deployment/test scope. The race now uses a separate autocommit observer tied to the actual PostgreSQL lock holder, with no timing assumption or assertion removal. No automatic HTTP retries were added.

## Source, preservation and reviewed changes

Branch `product/private-alpha-214d0293`, HEAD/base `fbf73afb164282e93a00cbc35bca330b2d6f5eab`, parent `79b88e22231b184c93385783eecdc27ecc904831`. Current source fingerprint:

`21d3c5841cbfcc54664f2b0f8a0591bfcbce16ac75929a63654389d4a06b2a2b` — **346 files**.

Delta from intake `17d27846…`: **9 changed and 13 added source/config/test files**, none removed. Additional reviewed inputs are root `.dockerignore` and documentation; the established source-manifest policy excludes root `.dockerignore` and docs, so the receipt binds them separately.

Changed: API settings/auth/artifact read/history; Next standalone configuration; account access, artifact expiry and project onboarding UI. Added: operator account/database/archive commands; focused tests and controlled acceptance helper; one explicit alpha browser configuration/case; five deployment files. No scheduler, worker-authentication, fencing, human-control engine, proof-validator or schema redesign occurred.

Preservation checks matched **11,857 historical evidence files**, **107 canonical receipts/9,509 artifact bindings**, plus **five product/demo/release receipts/272 bindings**; all **161 excluded files**, original root `.env`, credential inventory and 29 ASCII-zero lock bytes were unchanged. One original credential remains present; three historically absent Temp files remain absent with unknown cause. The original checkout and failed-demo bytes were not edited. Both indexes remain empty. New test-owned service credentials stay in a restricted external directory; worker credentials were revoked. Owned services were shut down, preserving the test volume/restore copy.

## Remaining blockers and first-user sequence

**P0:** No confirmed unresolved runtime/security defect from this focused acceptance. This is a scoped finding, not certification or proof of absence.

**P1 — before external invitations:**

1. Choose application and **separate execution** hosts/VMs, private ingress/DNS, trusted HTTPS certificates and firewall/tunnel rules. Validate patching/images, resource behavior, no Docker exposure from web/API and no generated code on the public-service host. Same-machine local tests do not prove this separation.
2. Configure real secrets and an explicit operating/model budget through protected files. Authorize deployment/spending separately. Then obtain fresh permission for one genuine AI delivery; the consumed HTTP504 request cannot be retried. Require actual returned source, real independent QA and authenticated artifact/reload evidence. Real AI-created delivery is still unverified.
3. Define and validate encrypted off-host backups, restore/failover/RPO/RTO, storage monitoring, backup/data retention and an authorized erasure policy. The local download window is access expiry, not deletion of immutable historical bytes. The completed restore is same-host isolated-data recovery, not disaster recovery.
4. Agree closed-cohort onboarding, identity verification, secure initial-password delivery, operator recovery/support and whether the selected private gateway needs MFA. No email verification/self-service reset/first-login password rotation is claimed.

**P2:** Full current-branch regression and dependency/container/host vulnerability reviews, broader browsers/devices and longer operational soak remain unperformed. Defer dashboards, MCP, new agent profiles, arbitrary shell/dependencies, repository/PR automation and broad autonomous repair.

Before the first external user: resolve the four P1 items; review the complete dependent source/evidence inventory; authorize a local checkpoint and chosen-host deployment separately; run host-specific controlled acceptance and isolated restore; complete a newly authorized genuine delivery; then operator-provision the first user and verify that user's workspace/invitation/approval/download flow. No invitations or external deployment were performed here.

## Proposed checkpoint

Use an explicit path review for the **complete required private-alpha source overlay**, including the earlier uncommitted Stage05C/product dependencies, migrations and proof protections. The latest 22-path source delta alone would omit required earlier work. Review sanitized receipt-bound evidence and docs separately; exclude all credentials/DSNs/cert keys, private dumps, raw authenticated reports, machine-local directories, dependencies/build outputs and the original exclusions. Run fresh staged secret/CRLF checks only after staging is separately authorized. Preserve the external README commit and honest PARTIAL verdict.

Proposed future message: `chore: checkpoint private-alpha delivery and deployment preparation`. No staging or commit is authorized or performed by this report.
