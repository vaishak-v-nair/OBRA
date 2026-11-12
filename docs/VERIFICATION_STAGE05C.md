# Stage05C verification record

Current verdict: **VERIFIED**,2026-10-27. Fresh Gate A and independent local
Gate B passed; Gate C validated their matching implementation and contract.
Overall Stage05: **IN PROGRESS**. No paid generation or engineering execution.

Preserved starting checkpoint: `79b88e22231b184c93385783eecdc27ecc904831`.
Historical05B fingerprint: `d47cf1fe3478c7877dd7cda342e56c94fdc16a517be7964f5cfefd4244f20b6f`.
Historical receipts are immutable and are not applicable acceptance for05C.

## Development attempts

- Initial prior-turn baseline:33 setup errors, exit1, Docker stopped; after actual
  isolated database startup the focused05B baseline passed33 tests, exit0.
- Resumed integrated attempt:33 setup errors, exit1, Docker stopped again.
  Actual `docker compose -f infra/compose.yaml --profile test up -d --wait test-postgres`
  exited0 after hidden Docker Desktop startup; no development database reset.
- First new integrated PostgreSQL run:38passed/3failed, exit1. The three new
  approval-expiry lock fixtures exceeded the existing one-second lock budget.
  The fixture now observes the real database expiry before dispatching within
  that budget; no runtime limit or immutable timestamp was changed. All eight new
  race scenarios subsequently passed in the focused run.
- Human-control attempt:69passed/13failed, exit1. New fixtures incorrectly
  expected409 for Stage05B's legitimate204 no-offer response, sent premature
  heartbeats and expected401 before the existing CSRF403 guard. Fixtures now
  preserve these contracts and independently assert no lease/handoff/claim/fence
  publication. No security assertion or runtime guard was removed.
- Updated focused run:353passed/2failed, exit1. The module loaded before operator
  uncertainty gained its persisted keep-blocked decision; tests now inspect the
  actual last decision and require exactly one redispatch authorization.
  Both repaired cases plus the migration preservation test passed3, exit0.
- Gate A attempt `20261027T052847Z-A-67a53ae7`: backend1151passed/1failed, exit1.
  The historical gate-runner test's real Python child exceeded its5s startup
  allowance and returned124 before its deliberate assertion. That single test's
  finite child supervision is15s; exact underlying exit1 and stop-before-followup
  assertions remain unchanged. Targeted rerun passed1, exit0. No provider deadline
  changed. Six preceding commands exited0; unreached commands were not passed.
- Gate A attempt `20261027T101707Z-A-278dfe5d` was deliberately stopped for a
  newly reviewed history-pagination defect. Its raw backend exit4294967295 and
  PowerShell exit-1 remain recorded; this was interrupted verification, not a
  passing suite or a concealed application assertion failure.
- Pagination reproduced against real PostgreSQL:106 persisted requests yielded
  only105 unique visible records, pytest exit1. Aligning summary/history ordering
  made the unchanged stronger uniqueness/completeness assertion pass, exit0.
- Gate A `20261027T102219Z-A-13aafc64`, source
  `df68cd0cdd859bf795ac389e1a1427523520c897f4dcb58d53d7adfa068fac21`:
  all1152 backend tests passed, as did Ruff, formatting, TypeScript, ESLint, build
  and60 core browser cases. Controlled-PM browser supervision stopped at600s with
  exit124 after32 cases passed. No later commands were reached; Gate A FAIL.
  Only that full-command budget is now1200s; all case/assertion deadlines and zero
  retries remain. The five gate-runner unit cases passed after this change.
- New browser diagnostics preserve separate outcomes: missing root script aliases
  (exit1, zero tests); unavailable Docker/PostgreSQL during fixture setup (exit1,
  zero tests); exact label lookup failed despite a real accessible combobox
  (exit1/interrupted diagnostic). Root script aliases and exact accessible-role
  select locators were repaired without removing assertions.
- Targeted timing now records only method/path/status/elapsed time and human
  run/approval IDs, never bodies, headers or credentials. One cold run hit the
  aggregate240s deadline at a saved approval request. The multi-process recovery
  journey has a finite480s aggregate allowance with30s actions/5s assertions.
- `20261027T153346Z-human-targeted-72fd765e` failed in58.7s after actual pending
  and approved state appeared at46–48s. The newly provisioned test worker had not
  authenticated before the scheduler tick; no dispatch existed. Test setup now
  makes a real scoped worker-authentication request first. Runtime liveness rules
  are unchanged; absent dispatch is asserted explicitly before indexing records.

These development attempts required the fresh final A/B runs recorded below.

## Final focused checks before full rerun

- Targeted recovery browser `20261027T153659Z-human-targeted-ed029b2c`:1passed,
  native exit0,52.421s, matching start/end source. Real approval, worker protocol,
  pause, explicit uncertain-outcome report, risk-accepted decision and reload.
- Actual two-process API restart regression:1passed, exit0,6.79s. The same
  persisted case/decision/source records survived termination and a second
  separately started API process; no provider dependency was entered.
- Full new human-control browser diagnostic
  `20261027T154039Z-human-browser-diagnostic-88b742d4`:18passed, exit0,489.962s,
  zero retries/skips and matching source. Desktop/mobile/tablet all exercised
  real frontend/backend/PostgreSQL and the protocol-only worker where needed.
- The production strict race-artifact validator accepted all8 actual PostgreSQL
  artifacts from the prior full backend run, exit0. This does not turn that
  earlier timed-out full gate into a pass.
- Fresh Gate A `20261027T155109Z-A-2839334f` began on final source
  `61bde6ebc1f3c5ef14c09ee891feea6e03e7ff60d3c15c7624c789b1d39f6108`
  (273files). Its complete result and subsequent local B are recorded below.
- Frontend TypeScript and ESLint passed current scoped work.18 new browser cases
  collected (6scenarios×3devices); collection is not browser execution evidence.

Raw focused logs/JUnit reports are preserved in the local stage05c work directory;
fresh gate receipts will bind their own complete command artifacts.

An externally created README-only commit `fbf73afb164282e93a00cbc35bca330b2d6f5eab`
was observed during this work. Its parent is the preserved05B checkpoint. No agent
commit was made; the new README body was preserved with a current05C status note.
README is outside the established implementation fingerprint inputs.

Actual preservation checks passed:73 historical receipts/2322 bound artifacts,
2800 existing evidence files,161 excluded files and4 existing credential files.
Credential paths/content are not published in the verification report.

## Required commands

```powershell
docker compose -f infra/compose.yaml --profile test up -d --wait test-postgres
pwsh -NoProfile -File scripts/verify.ps1
pwsh -NoProfile -File scripts/verify-human-controls-local.ps1
uv run --directory apps/api python -m scripts.human_control_verification C
```

Gate A retains every existing backend/browser identity and adds policy, permission,
state, strict proof and real PostgreSQL race tests. Backend and browser suites must
run sequentially against guarded `orba_test`. Gate B uses actual frontend/backend,
PostgreSQL, scheduler and authenticated protocol client. It must independently
verify approval→claim/ack→pause→expiry→case→riskdecision→fencedrecovery→cancel,
SQL/event/source identity, reload and isolation. It is not coding-agent execution.
Gate C requires genuine matching source/profile receipts. False-success assertions
remain outside normal discovery and must actually exit1; an incomplete proof must
fail the production validator. Missing or contradictory records cannot become PASS.

## Final applicable gates

Source fingerprint: `61bde6ebc1f3c5ef14c09ee891feea6e03e7ff60d3c15c7624c789b1d39f6108`
(273 implementation/test/configuration files). Both gates captured identical start
and end manifests. Documentation, README and AGENTS are outside the established
implementation manifest; updating this report does not rebind historical receipts.

| Gate / command | Actual exit | Evidence |
| --- | --- | --- |
| `pwsh -NoProfile -File scripts/verify.ps1` | 0 | [A receipt](evidence/stage05c/20261027T155109Z-A-2839334f/receipt.json) |
| `pwsh -NoProfile -File scripts/verify-human-controls-local.ps1` | 0 | [B receipt](evidence/stage05c/20261027T163954Z-B-12a8d547/receipt.json) |
| `uv run --directory apps/api python -m scripts.human_control_verification C` | 0 | [C summary](evidence/stage05c/summary-0feea08e600242778c9966d9cb8f9ff1.json) |

Gate A executed all19 required commands. Every command exited0. In the following
table, `pnpm` means the exact pinned invocation
`npm exec --yes --package=pnpm@12.14.0 -- pnpm`; the receipt preserves full argv,
timestamps, duration and hashes for each native command and its reports.

| Check | Command | Result |
| --- | --- | --- |
| Database | `docker compose -f infra/compose.yaml --profile test up -d --wait test-postgres` | exit0 |
| Python lock | `uv sync --locked --directory apps/api` | exit0 |
| Frontend lock | `pnpm install --frozen-lockfile` | exit0 |
| Peer dependencies | `pnpm peers check` | exit0 |
| Migration | `uv run --directory apps/api alembic upgrade head` | exit0 |
| Schema drift | `uv run --directory apps/api alembic check` | exit0 |
| Backend | `uv run --directory apps/api pytest -q --junitxml=<attempt>/backend.xml` | 1152passed,exit0 |
| Ruff | `uv run --directory apps/api ruff check .` | exit0 |
| Formatting | `uv run --directory apps/api ruff format --check .` | exit0 |
| TypeScript | `pnpm typecheck` | exit0 |
| ESLint | `pnpm lint` | exit0 |
| Production build | `pnpm build` | exit0 |
| Core browser | `pnpm test:e2e` | 60passed,exit0 |
| Controlled PM browser | `pnpm test:e2e:controlled` | 33passed,exit0 |
| Controlled Architect browser | `pnpm test:e2e:architect` | 33passed,exit0 |
| Navigation browser | `pnpm test:e2e:navigation` | 39passed,exit0 |
| Orchestration browser | `pnpm test:e2e:orchestration` | 21passed,exit0 |
| Scheduler browser | `pnpm test:e2e:scheduler` | 15passed,exit0 |
| Human-control browser | `pnpm test:e2e:human-controls` | 18passed,exit0 |

Total219 Gate A browser cases across the retained device profiles. No mandatory
skips, xfails, flaky outcomes or retries. All prior792 backend/201 browser identities
remain mandatory;05C adds360 backend and18 browser cases. The backend report retains
one installed Google SDK deprecation warning; it is not a model request.

## Actual local control-plane evidence

Gate B passed one independently started real-services browser workflow in150.448s
including process supervision. Its10 native process commands all exited0. It used
human-authored PRD/architecture fixtures approved through the real UI, not an AI
response or executor simulation. The strict production validator accepted the
complete [SQL/API/browser proof](evidence/stage05c/20261027T163954Z-B-12a8d547/human-control-proof.json).

- Run `765d528c-738e-4fd7-b1a3-d7dedac0d3cf`, project
  `e89757ee-4320-4349-bba9-a746455d05bc`, workspace
  `dc8a1394-2a8b-46e5-8c33-e817477ba4a3`.
- Approved architecture `990e20f0-9406-4c4a-b50c-fc4d1e22f1a3`,version1/revision1;
  exact source PRD `a754fbcd-48a1-495d-a084-eb2257ce60ac`.
- Independent read-only SQL observed2 task snapshots,1 dependency,25 ordered
  events,1 policy/assignment/approval/approval decision,2 reconciliation cases,
  1 human recovery decision,2 lease-approval bindings and7 mutation receipts.
- Actual approval actor `b8029c8a-964f-4ece-ba3d-05018908ff74`; the proof checks
  current membership, exact task/source/policy and real decision timestamps.
- Real authenticated claim/acknowledgment and heartbeat preceded pause_requested.
  Expiry opened uncertainty. Explicit risk acceptance authorized redispatch,
  followed by separate Resume and another scheduler/worker process. Ownership
  advanced from epoch1 to3; the stale heartbeat returned409.
- Missing approval and unsafe recovery returned204/no offer. Unrelated human and
  worker access returned404. After cancellation a new claim returned204/no offer.
- Final run was cancelled,revision23. Both cases retain effects_unknown=true:
  one records redispatch authorization; cancellation of later acknowledged ownership
  leaves another open case. No task became running or verified-complete.
- Browser rendering, event count, reload persistence and protected-content hiding
  agree with the independently queried PostgreSQL records. Model requests0;
  engineering tasks executed0.

Eight new typed real PostgreSQL contention artifacts in Gate A cover approval
expiry behind workspace/approval/task-FK locks, revocation/pause/cancellation
against a waiting claim, concurrent Resume/Cancel and duplicate recovery with a
stale worker. They require actual separate backend PIDs/wait events/DB timestamps
and SQL publication audits. The prior credential-expiration race artifacts remain
mandatory. An actual two-process API restart test also retained case/decision data.

## Isolated negative experiments and additional SQL recheck

[Final negative receipt](evidence/stage05c/20261027T164519Z-negative-audit-9c192005/receipt.json)
records the actual commands separately from the mandatory green suite:

| Experiment | Actual native exit | Observation |
| --- | --- | --- |
| `python -m scripts.inspect_human_controls --run <run-id>` | 0 | Independent read-only SQL records unchanged after Gate B |
| `python -m pytest tests/human_control_completion_experiment.py -q --junitxml=<attempt>/false-completion.xml` | 1 | Actual assertion `awaiting_executor == verified_complete` failed after real human approval |
| `python -m scripts.check_human_control_proof --file <attempt>/empty-proof.json` | 1 | Production validator rejected `{}` |

These Python commands used `uv run --directory apps/api` and the same guarded
deterministic environment. The audit wrapper exited0 only after verifying both
underlying failures. It does not count either assertion as a passing production
test or executed engineering task. Existing false-success experiments are preserved.
The normal suite also rejects missing approval/reconciliation SQL rows, forged
actors, malformed identifiers/counters, contradictory source data and fabricated
completion through the actual production validators.

Two earlier extra-audit harness attempts exited1 after successful read-only SQL:
`20261027T164408Z-negative-audit-1b863168` compared raw datetime text with the typed
receipt's equivalent UTC serialization; `20261027T164505Z-negative-audit-1885cc88`
incorrectly used strict Python-object validation on JSON UUID/datetime strings.
Neither reached the false-completion test. The corrected private audit uses the
production JSON validation entry point and compares the hash-bound raw SQL records,
excluding only the deliberately new observation timestamps. No application or
gate implementation changed and both failed audit receipts remain immutable.

The first final integrity audit preserved73 historical receipts,2322 bound
artifacts,2800 historical evidence files,161 excluded files and4 existing credential
files, with zero missing/changed hashes. Its ordinary CRLF-aware diff check found
one extra blank line at the end of mutable `docs/ROADMAP.md`; that audit remains
recorded as FAIL. Only that final blank-line terminator was removed. The direct
CRLF-aware check then exited0. No historical file or source-manifest input changed.

[Final integrity audit](evidence/stage05c/20261027T165026Z-final-integrity-eb5ab2fa.json)
exited0: all73 historical receipts/2322 bound artifacts/2800 historical evidence
files/161 excluded files/4 original credential files are hash-identical. It also
revalidated423 new05C artifact bindings and the applicable A/B/C evidence. Current
HEAD remains the externally created README-only commit documented above;79b88e2
is its preserved ancestor. Index empty,23 modified tracked files; Stage05C work
is intentionally uncommitted. No files were staged or discarded by this work.

## Remaining boundaries

Approval grants permission; acknowledgment/heartbeat/recovery never proves code
execution or side-effect absence. Redispatch remains explicitly duplicative risk,
max2 human authorizations inside max3 claims, with separate Resume. Cancellation
does not prove remote processes stopped. PostgreSQL fencing cannot guarantee
exactly-once external effects. Legacy runs without an assigned policy retain05B
admission behavior; policy adoption is explicit. Project default policies have an
API; the minimal UI configures the selected run. No coding/QA agent, Mission
Control05D, Stage06, paid generation, commit or push was introduced by this work.
This local verification is not production security certification.
