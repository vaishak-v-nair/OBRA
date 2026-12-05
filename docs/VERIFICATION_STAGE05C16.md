# Stage05C.16 — Private admission reporting repair

**Focused non-browser checks: PASS. Stage05C: PARTIAL. Overall Stage05: IN PROGRESS.**
This repair preserves diagnostic evidence. It does not establish port availability,
explain the historical ECONNRESET or certify application transport reliability.
No live probe, PostgreSQL connection, ORBA service, full preflight, browser or Gate A/B/C ran.

## A–B. Corrected functions and files

The historical C14 harness and C15 investigation remain unchanged. The new version is:
`C:/Users/vaish/.gstack/projects/OBRA/stage05c16/20261109T144053Z-reporting-95b8235e`.

| Private file | Focused change |
| --- | --- |
| `service_owner.py` | `ports_clear()` retains typed observations and an exact rejecting target, including a native result already returned before a socket-close error. Rejections carry safe structured data. The existing service error event includes the validated port projection. |
| `control.py` | Extracts only the existing admission phase into `read_only_ports_and_database()`. `preflight()` preserves its structured rejection; publication errors remain failed. The existing execution consumer requires complete passing admission metadata. |
| `admission_reporting.py` | Private typed extension of the existing admission report, fixed safe error projection and a wrapper around ORBA's existing checked writer and publication-error taxonomy. No separate publication pipeline or application framework. |
| `test_admission_reporting.py` | 35 synthetic non-browser tests of the actual repaired reporting code. Real network, PostgreSQL and service subprocesses are denied by test tripwires. |
| `run_publication_tests.py` | Runs only two existing synthetic publication/redaction modules, with network/PostgreSQL denied, application conftest disabled and pytest cache disabled. |

Six other copied harness assets are byte-identical. Three new private browser import
adapters were regenerated for the new folder; original test bodies/assertions were
reversibly checked byte-for-byte. Their provenance and a generated reporting schema are
bound. This preparation parsed imports only; it did not collect or execute Playwright.
No application, proxy, authentication, scheduler, approval, fencing or shared guard code changed.

The static audit confirms six non-reporting function ASTs are unchanged. The service
`main()` body is unchanged apart from error projection. Formatting affects only the new
private copies. Three exact broad-catch lint annotations document fail-closed error
boundaries; no security rule, scanner directory or publication protection was exempted.

## C. Structured admission contract

The existing top-level preflight verdict, phase and zero-execution fields remain. Its
new typed `admission` member records all fixed subchecks and an ordered four-target port
report. Each port observation retains:

- Stable subcheck ID, required-loopback classification and an allowlisted endpoint.
- Observation method `socket.connect_ex`, configured 0.25-second timeout, UTC observation
  time and measured monotonic duration.
- Strict integer native result where returned, result-kind classification, and safe
  numeric OS errors when available. Boolean values cannot impersonate numeric results.
- State `passed`, `failed`, `unresolved` or `not_run`; admission decision `continue`,
  `reject` or `not_run`; and a fixed error category.

Missing, duplicated, contradictory or malformed collections cannot certify PASS. A PASS
requires all four explicit-refusal observations plus every mandatory admission step to
pass. Later database steps remain `not_run` when a port blocks admission; absent data is
never interpreted as success. Schema versions are strict integers. See the receipt-bound
`admission-schema.json` for the exact structure.

## D. Unchanged admission policy and compatibility

| Synthetic input | Actual repaired behavior |
| --- | --- |
| Integer 10035 | `unresolved`, numeric 10035 retained, reject, exit 1 |
| Integer 0 | Confirmed connection, `failed` / in-use, reject, exit 1 |
| Explicit refusal under the existing contract | Continue to the next required target; full admission still requires every other prerequisite |
| Missing or unsupported native result | Unresolved or schema rejection; cannot produce PASS |
| Probe exception or timeout | Reject; safe classification and available numeric error retained |
| Earlier port rejection | No later probe or database operation; later records explicitly `not_run` |
| Missing admission metadata or forged top-level PASS | Consumer rejects before execution |
| Metadata publication failure | Native exit 1, caller verdict FAIL, fixed checked fallback marked withheld |

For real integer socket results, the original branch conditions, target ordering and
0.25-second deadline remain. No new socket attempt, retry or timeout increase was added.
Malformed test observations are rejected as invalid metadata, not accepted as socket proof.
No Windows ownership result is used to infer port availability.

Successful `ports_clear()` still returns `None` for existing callers. Returned-code
rejections remain catchable as `RuntimeError`; probe `OSError`/`TimeoutError` instances
retain their original types. Raw exception messages are never included in reports.

## E–F. Actual focused verification and publication safety

All final commands use the same frozen private fingerprint. Exact argv, timestamps,
process IDs, durations and native exits are retained in the evidence command journal.

| Final command | Result | Native exit |
| --- | --- | --- |
| API venv Python `-B -m unittest discover -s <private-version> -p test_admission_reporting.py -v` | **35 unique tests passed** | **0** |
| API venv Python `-B <private-version>/run_publication_tests.py` | **107 existing synthetic publication/redaction tests passed** | **0** |
| Ruff check of the five affected Python files, repository configuration, no cache | Passed | **0** |
| Ruff format check of the same five files, no cache | Five files already formatted | **0** |
| Static syntax/schema/provenance/AST audit | Passed; no live entrypoint invoked | **0** |

The pytest driver invokes only `test_publication_safety.py` and
`test_diagnostic_safety.py`, using `--noconftest -p no:cacheprovider -q` and a newly owned
private temporary directory. No full backend or producer suite ran. The 142 final focused
cases had no skips, xfails or automatic retries. Positive database outcomes are expressly
mocked; they do not prove PostgreSQL readiness or real persistence.

Tests cover every authorized case: 10035, occupied/refused ports, missing/invalid native
results, exceptions/timeouts, short-circuiting, precise subcheck/numeric preservation,
publication exits, failed publication, credential-safe errors and caller compatibility.
They additionally cover strict numeric/schema types, identity-set integrity, existing-file
preservation and rejection of forged PASS data. The repaired preflight uses the same
helpers exercised by tests; full-preflight wiring was checked statically, not executed.

The real checked publication guard rejects secret-bearing synthetic records before file
creation. Duplicate decoded JSON keys remain rejected, including escaped equivalents.
Validated-byte publication, redaction and narrowly scoped endpoint prose protections
remain unchanged. Published logs and metadata were checked for the injected synthetic
value before publication; it is absent. No rejected payload or sensitive exception string
was recovered to improve observability. Genuine safe synthetic reports publish successfully.

Development outcomes remain separately preserved:

- Initial two-test reproduction: two failures, native 1, both proving lost structured data.
- First expanded run: 38 collected tests, three failures, native 1. They exposed loss of an
  observed result on socket close and two cases retaining a caller PASS after reporting
  failure. All were corrected. Eight accidentally inherited duplicate scenarios were
  removed from collection without dropping assertions; strict-schema/consumer cases were added.
- Intermediate focused run: 32 passed, native 0; not substituted for final frozen-source evidence.
- Initial lint: 17 findings, native 1; corrections and final passing lint/format are retained.

Only the final **35 + 107** passing cases certify this focused repaired version. Earlier
unfrozen development passes and failing assertions are not represented as fresh gates or
engineering-task execution.

## G. Fingerprints

Application fingerprint remains unchanged, **315 files**:
`9f86f9c691b0cf9a3589c88e2477f2ceacdc8d4a015f3994283c4e1ad62c95d8`.

New private harness fingerprint, **16 bound files** including schema and tests:
`54b787bad551fd3de1078089fb1f838493514435857a2858c258f504e37e16f2`.

Historical C14 private fingerprint remains unchanged:
`f1fcd119ab778392c11b87d56564ac197ff27d78d74391404ccc462484326abb`.
Its 19 historical private files were independently hash-checked. The new binding explicitly
records zero authorized live probes, database connections, full-preflight or browser
invocations under C16. Private source remains private and hash-bound; it is not published
as a diagnostic payload.

## H. Historical integrity and Git preservation

Preservation passed for **11,819** pre-existing evidence files, **2,947** original tracked
files, **8,590** original untracked files and **161** exclusions. Four recent C12/C13/C14/C15
receipts and **127 bound artifacts** were independently rechecked. Prior failures, false-
success experiments, fingerprints and receipts were not rewritten. Recorded credential
inventory and root `.env` are unchanged; three historically missing temporary credentials
remain absent and were not reconstructed. The lock retains its original hash and **29 bytes**.

HEAD remains `fbf73afb164282e93a00cbc35bca330b2d6f5eab`, branch `main`; index empty.
The **56** pre-existing modified tracked files remain byte-identical to intake. Only new
C16 documentation/evidence was added to the repository. Twelve sanitized command logs are
ignored by the existing Git rules but remain present and receipt-bound; none was staged.
Final inventory and artifact checks are recorded in the receipt and preservation evidence.

No staging, commit, push, paid model request, application-data mutation, executor,
Stage05D or Stage06 work occurred. The coordination function was mocked in unit tests;
no real lock acquisition or application workflow was needed for focused verification.

## I–K. Remaining limitations, next step and verdict

Port availability is still **UNKNOWN**. The actual C15 10035 observation was not repeated;
C14's exact historical numeric result remains unavailable. The historical ECONNRESET
remains unexplained. No live reporter integration, real PostgreSQL readiness, complete
preflight, contextual browser or full Gate A/B/C acceptance is established by these tests.

The smallest next validation, only with separate owner authorization, is **one bounded
isolated read-only admission-phase execution using the new reporting**, with no services,
full preflight, browser or retries. Its purpose is to verify the actual failure metadata
and prerequisite state; it must stop honestly if availability remains unresolved.
A reporting repair alone cannot authorize contextual Chromium execution. Reliable
prerequisites and a passing mandatory preflight are still required before that separate step.

**Stage05C: PARTIAL. Overall Stage05: IN PROGRESS.**
