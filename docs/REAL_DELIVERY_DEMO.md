# First paid CSV delivery demonstration: provider failure

2026-11-10. **Demonstration FAILED / delivery BLOCKED.** The single authorized generation request returned HTTP 504. No implementation was accepted, executed, independently checked or delivered. No replacement request, fallback model, paid QA or manual source substitution occurred.

Stage05C remains **PARTIAL**. Overall Stage05 remains **IN PROGRESS**. This is a product delivery attempt, not another Stage05C diagnostic substage or a passing release gate.

## A. Source and scope

Worktree: `E:/BrosKi/OBRA-private-alpha-214d0293`, branch `product/private-alpha-214d0293`. HEAD/base: `fbf73afb164282e93a00cbc35bca330b2d6f5eab`, preserving parent `79b88e22231b184c93385783eecdc27ecc904831`. Application fingerprint: `28dc4cf70117a495d53fb2ea32b89a09f633e624005508342edf5d69f9761bf3` (331 source files), unchanged during the demonstration. No application, agent, proxy or authorization code was changed for this attempt. Private, versioned capture helpers add observation and a one-dispatch guard around the real adapter; they do not supply model output.

Evidence root: `C:/Users/vaish/.gstack/projects/OBRA/real-delivery/20261110T070406Z-9bc48382`. The paid workflow is in its `explicit-human-mutation-refresh` directory. The root `generation-dispatch.json` is the exclusive budget marker shared across capture attempts. `real-delivery-receipt.json` binds sanitized evidence and its validation audit.

## B. Exact approval and consent

An isolated synthetic account created a real workspace and project through the production UI/API. Human-authored PRD and architecture drafts described only the reviewed CSV expense summary CLI; neither was represented as model-generated planning. Their exact persisted versions were approved through the authenticated UI. A real orchestration run and Owner-only task dispatch policy were created. The task's approval request and Owner decision were saved through the UI with normal CSRF/session/revision checks.

Project: `9277ae10-31fd-48b4-90d9-778e26149a43`; run: `90629691-b3fc-4002-a181-6892cfe6f53d`; task: `46d2e0bc-9aad-49b1-826a-f57d1ce09c33`; delivery spec: `597e6317-e1d2-4615-9ae8-55e0cdec9b75`. Exact consent bound the immutable task, architecture/snapshot, actor, model and four approved checks. Spec hash: `ede456ba4e8eaf62bc3da9f35a2d09cfae36b114fac597acb672a8fa08df6685`. Run snapshot hash: `7a5ef279e3b3360c6fc173c20742639cbc9f3834e178dc4c2f0c54beba0a8bd6`.

Independent read-only PostgreSQL projections confirmed the current Owner, approval decision, exact SQL task definition, snapshot checksum and delivery contract checksum before dispatch. See `ui-approval.json`, `ui-human-approval.json`, `sql-before-paid.json` and `independent-sql-verdict.json` in the paid workflow directory.

## C. Actual provider request

Exactly **one** generation POST was dispatched to the official Gemini endpoint using the production `GeminiImplementationAgent` and installed official Google GenAI SDK 2.31.0. Model: `gemini-3.8-flash`. Dispatch: `2026-11-10T11:57:18.757623Z`; completion: `11:57:57.445337Z`; observed duration: **38.688 seconds**. Actual HTTP response: **504**. This was an observed HTTP failure response, not a claimed local 45-second timeout. The endpoint's internal failure cause is unknown.

Limits enforced: one exclusive dispatch, SDK attempts 1, transport retries 0, no fallback, one candidate, 6,000 maximum output tokens, 45-second adapter envelope and 40-second HTTP timeout. Input budget: 8,192 tokens, conservatively admitted using 4,044 ASCII wire bytes plus a 1,024-token protocol margin (5,068 bound). This is not an exact provider tokenizer measurement. Actual input/output token usage and billing amount were not returned and remain unknown. One earlier official metadata GET succeeded; it generated nothing and did not establish generation availability.

The one-request allowance is consumed. Do not rerun the worker or issue a replacement generation under this authorization.

## D-H. Generated files, execution, QA and delivery

| Claim | Actual result |
|---|---|
| Gemini generated an accepted implementation | No; HTTP 504, no accepted source |
| Model-generated source files and hashes | None |
| Generated files materialized in Docker | Not reached |
| Generated code executed or compiled | Not reached |
| Four approved checks passed on generated code | Not reached |
| Additional malformed-input QA accepted | Not reached |
| ZIP created | No; zero artifact records |
| Authenticated download/isolation verified for this generated artifact | Not reached; no artifact existed |

Docker's local Linux daemon and pinned Python image passed preflight. The real sandbox's no-network, nonprivileged, read-only-root, no-host-mount, resource-limited behavior was covered by focused tests. The demonstration's worker only ran Docker metadata checks; it never created an execution container. Earlier controlled-source test execution is not AI-generated delivery evidence. The private demonstration wrapper vetoed archive publication unless the approved checks, compile and additional malformed-input checks genuinely passed; none was reached.

## I. Persisted failure and UI observations

The production worker obtained one actual claim receipt and V2 handoff, acknowledged lease `ff960b39-b696-4d3d-8fc8-8bdbc82e7381` at fencing epoch **1**, and recorded **three real heartbeats**. Delivery attempt `957f578b-0be2-4f83-9888-f31486249daa` persisted as `failed`, error `provider_failed`, with ordered events `provider_reserved`, `failed`. SQL contained no QA, artifact, code-received, QA-running or completion evidence. The engineering task remained `awaiting_executor`.

Failure-history persistence was independently confirmed through separate read-only PostgreSQL connections. The paid browser workflow exited **1**, so successful delivery-history UI reload and authenticated artifact download were not verified. Do not substitute SQL persistence for those unreached UI requirements.

Two earlier UI capture attempts also exited **1 before any model request**. A policy save committed but the Human Controls UI reported that refreshed records could not load and disabled further mutation. An explicit Refresh human controls action recovered that state; a later approval-request mutation encountered the same refresh requirement. The paid capture used the existing explicit refresh action after each human mutation. Each run is preserved separately, with zero Playwright and HTTP retries. No application fix or historical ECONNRESET root cause is claimed. These are genuine UX limitations to address before release, not passing browser runs.

## J. Verification, safety and preservation

The fresh focused command `python -B -m pytest tests/test_delivery_alpha.py -q --junitxml=<evidence>/preflight-delivery-fresh-native.xml`, from `apps/api`, passed **36 tests**, zero failures/errors/skips, native exit **0**, 28.521 seconds at the wrapper. It includes real PostgreSQL and Docker negative paths, output/timeout/resource restrictions, role loss, revocation, exact approval, V2 fencing, artifact authentication and a labeled controlled SDK adapter test. No paid request was used by that suite.

Earlier failed setup and development attempts remain preserved: the initial root-cwd pytest run had 27 passes and nine fixture errors; the corrected-cwd report had 36 passes but its outer native exit was not recovered, so the fresh native run above supplies the exit evidence. An initial local preflight failed because Docker's Linux engine was unavailable; after starting the local runtime and isolated test database, the prerequisite preflight exited 0. No prerequisite was reclassified as success. Two read-only postflight audit development errors (an unused model import and a nonexistent claim-request filter field) were corrected before the successful independent SQL audit; they did not make generation requests or mutate data.

Only the newly provisioned project-scoped capacity-one implementation worker was disabled and its credential revoked; its private credential file outside the repositories was removed. Acknowledged ownership was revoked with an open reconciliation case retaining explicit outcome uncertainty. No redispatch was authorized. Test-owned API/web/browser services ended. The isolated test database was stopped only after SQL projections were retained; its ephemeral storage does not prove database-restart persistence.

Byte audits preserved all 2,947 original tracked files, 8,617 original untracked files, 11,857 historical evidence files and 161 exclusions. All **107 historical receipts / 9,509 artifact bindings** remained intact. Existing root `.env`, credential inventory (one present, three historically absent), 29-byte lock, original HEAD and empty indexes remain protected. Missing historical credentials were not recreated. Publishable reports contain safe projections; raw browser error-context artifacts remain private and excluded from publication. No staging, commit, push, deployment or extra model call occurred.

## K-L. Verdict and next blockers

**FAILED demonstration / BLOCKED real delivery.** The provider endpoint returned HTTP 504; genuine generation, execution, independent QA and authenticated delivery remain unproven for this task. The request cannot be repeated without new paid authorization and an appropriately reviewed fresh task/consent path; it must not silently consume the same approval again.

Private-alpha release still requires a genuine successful generated delivery, reliable human-control UI refresh behavior, applicable release checks, and a separately approved private deployment with execution-host isolation, TLS/cookies/origins, access restrictions and backup/operations. Historical ECONNRESET and Windows ownership limitations remain unresolved; this attempt did not investigate or fix them. No public or production-readiness claim is made.
