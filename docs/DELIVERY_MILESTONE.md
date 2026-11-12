# Local delivery milestone

Status: first local slice implemented; controlled-input workflow verified. **Real model-backed generation is not yet verified. Private-alpha and production readiness are not established.** Stage05C remains PARTIAL; overall Stage05 remains IN PROGRESS. No old diagnostic substage was continued.

Worktree: `E:/BrosKi/OBRA-private-alpha-214d0293`, branch `product/private-alpha-214d0293`. Original HEAD and the external README-only commit remain `fbf73afb164282e93a00cbc35bca330b2d6f5eab`, parent `79b88e22231b184c93385783eecdc27ecc904831`. Both indexes are empty; no commit, push or deployment occurred.

## Delivered

One exact approved Python CLI task can receive a V2 execution handoff, reserve one provider allowance durably, generate a strict bounded code bundle through the real SDK adapter, materialize actual files in Docker, run independent human-approved input/output checks in fresh containers, and publish an immutable authenticated source ZIP. The model is not allowed to author its QA verdict or mark the task complete. Legacy protocol workers and idempotency remain compatible; existing approval/credential/fencing/reconciliation protections are reused.

The UI includes exact-task approval, selected examples, actual attempt/QA history, explicit unknown outcomes, SHA-256-checked download and reload persistence. Refresh preserves the selected run and clears stale consent. Passing selected checks does not unblock dependent tasks or claim complete acceptance.

## Actual focused verification

| Command/scope | Result and native exit |
|---|---|
| `python -B -m pytest tests/test_delivery_alpha.py tests/test_scheduler_credential_races.py tests/test_human_control_races.py tests/test_verification_registry.py -q --tb=short` (with JUnit destination) | 132 passed, 0 failed/skipped; exit 0. Includes 36 delivery, 16 credential races, 8 human-control races and 72 registry regressions. |
| `pytest tests/test_human_control_projection.py` through a location-only read-only historical-fixture plugin | All 93 passed, including the original three corruptions and the PostgreSQL case; exit 0. No validator assertion changed and no historical artifact was republished. |
| Boundary development suite: delivery + legacy human proof + publication safety + diagnostic safety | 179 passed, exit 0: 31 delivery identities at that iteration, 41 legacy proof, 65 publication and 42 redaction tests. This is a separate scoped development result, not an additional 179 distinct current delivery tests. |
| `node --test --test-reporter=spec apps/web/tests-unit/publication-guard.test.mjs apps/web/tests-unit/diagnostic-safety.test.mjs` | 74 passed, no skips; exit 0. |
| `pnpm --filter @orba/web exec playwright test --config playwright.delivery.config.ts` | 3 Chromium product cases passed, 0 retries/skips, exit 0; 60.037 seconds. Real UI/API/PostgreSQL/worker/Docker/QA/ZIP/reload and mobile-width check; controlled source input, zero model calls. |
| Focused real Docker tests after adding bounded daemon logs | 2 passed, 34 intentionally unselected; exit 0. No mandatory full-suite claim. |
| Alembic `command.check(Config("alembic.ini"))` against guarded isolated PostgreSQL | No schema drift; exit 0. Additive revision `da140001alpha`. |
| Ruff / formatting / TypeScript / affected-file ESLint / production build / CRLF-aware unstaged source whitespace | Exit 0 for each. No whitespace or scanner exemption was added. |

The independent follow-up review found three defects in this new slice; all were corrected with regressions: Docker attachment/inspect failures cannot certify empty output, a missing final QA report remains unknown rather than no execution, and refresh cannot substitute a different task under retained consent. The runner now separates native transport and process exits, validates typed terminal state, checks complete input/output and cross-checks terminal logs. Real nonzero program exits remain supported.

Previous development failures are retained: unavailable Docker daemon (11 passed/6 failed), initial browser module-load failure before any body, a TypeScript configuration union error, and rejection of a proposed historical bundle copy by the publication guard before any file copy. The web package now declares ESM, matching its existing module imports; collection and the real product browser workflow subsequently passed. None establishes the cause of historical ECONNRESET.

## Evidence and preservation

Current delivery source: `28dc4cf70117a495d53fb2ea32b89a09f633e624005508342edf5d69f9761bf3` (331 source files; 16 added and 23 modified relative to the current Stage05C source overlay). Original source remains `9f86f9c691b0cf9a3589c88e2477f2ceacdc8d4a015f3994283c4e1ad62c95d8`.

The read-only preservation audit found zero changes across 2,947 tracked, 8,617 untracked, 11,857 historical evidence and 161 deliberately excluded files. All 107 canonical historical receipts and 9,509 artifact bindings resolved and matched. The root `.env` and credential inventory are unchanged: one present, three historically absent (cause remains unknown). The coordination lock retains its exact 29 ASCII zero bytes and hash. No old receipt, fingerprint or failed evidence was rewritten.

New immutable evidence is in:
`C:/Users/vaish/.gstack/projects/OBRA/product-alpha/20261109T171217Z-214d0293/product-delivery-receipt.json`.
It binds 13 artifacts, including focused JUnit results, sanitized browser reports, the source manifest, preservation audit, and a clearly labeled controlled-source ZIP/mobile capture. All new bound hashes revalidated. That ZIP is **not AI-generated proof**. Test-owned containers were removed, the test database container was stopped, and Playwright-owned app services ended.

## Remaining minimum work

Approve and execute the [one-request real agent demonstration](LIVE_DELIVERY_PROPOSAL.md), retaining any genuine failure without retry. Then run applicable product release checks, package reviewed required fixtures, and obtain separate authorization for a private deployment with TLS/cookie/origin/access/backup and dedicated execution-host configuration. Full Gate A/B/C and external deployment were not run for this source; focused checks do not substitute for them. The historical transport and Windows ownership uncertainties stay in [PRODUCT_BLOCKERS.md](PRODUCT_BLOCKERS.md), without another diagnostic loop.


Final worktree hygiene: 663 checkout-derived history/review copies had CRLF expansion relative to both Git and the authoritative originals. A reviewed path/hash plan was recorded before correcting only those derived copies to exact authoritative bytes. No original, source file or index was changed. There are now zero modified history/review copies in the worktree. Raw worktree status is 235 modified tracked and 96 untracked: 208 tracked paths are byte-identical to the inherited original overlay; 27 are implementation/documentation differences. The implementation-only source delta remains 16 added/23 modified paths relative to the current source intake, not the entire raw Git diff. No files were staged.

The closure receipt is `C:/Users/vaish/.gstack/projects/OBRA/product-alpha/20261109T171217Z-214d0293/product-delivery-closure.json`; its five bindings, the original milestone receipt's 13 bindings and the unchanged current source manifest all revalidated. This closes local implementation/controlled validation only. Paid demonstration approval is still pending.
