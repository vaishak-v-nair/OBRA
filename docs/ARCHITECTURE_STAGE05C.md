# Stage05C human-control contract

Stage05C extends the existing PostgreSQL scheduler. It adds permission and
recovery decisions, not an executor. Every task still has execution status
`awaiting_executor` or `cancelled`. Approval, a handoff, heartbeat, recovery
authorization or cancellation is never code execution or independent verification.

## Persistence and compatibility

Additive Alembic revision `a034a3b720fc` follows `5a28ca29f8df`. Eight tables hold
immutable policy versions, run policy assignments, exact-task approval requests,
immutable approval decisions, uncertain-ownership cases, immutable recovery
decisions, scoped request receipts and lease-admission approval bindings.
Composite foreign keys enforce project/run/task/lease ownership. Database triggers
protect historical sources and audit rows; approval/case changes require the next
revision and an allowed transition. No destructive reset or audit downgrade exists.

Legacy runs without a policy assignment retain Stage05B admission behavior.
An existing acknowledged terminal lease is backfilled into an open case referencing
its actual historical termination event. Missing original evidence aborts migration;
it does not invent an event. Project policy versions affect future runs only.
An existing run is rebound only by an explicit Owner operation. That revokes old
requests and withdraws queued or unacknowledged ownership; invalidated acknowledged
ownership retains an uncertain-outcome case.

## Deterministic policies and roles

Rules OR together `require_all`, category selectors, priority selectors and exact
task IDs. Empty selectors protect no tasks. Task IDs are permitted only on a run
policy and must exist in that run. These are human selections, not AI-certified
risk scores. Owners configure policy; Members can request approval. Owners approve,
reject and revoke. Admins approve/reject and reconcile only under delegated
`owner_admin` policy; Owner-only policies deny Admin decisions. Viewers inspect.
Workers have no human privileges. Existing Member+ run controls remain available.

Approval binds workspace/project/run/task, exact architecture version/revision,
canonical snapshot hash, canonical task hash and policy ID/version. The task hash
is SHA256 of the same canonical JSON algorithm used by05A over workspace/project/
run/task/source_task IDs, snapshot hash and the immutable task definition. These
checksums establish integrity relative to authoritative records, not signatures.

Requests are pending, approved, rejected, revoked or expired. Pending can become
any terminal decision or approved; approved can only become revoked/expired.
Terminal requests never revive. Replacement is explicit. TTL is2–86400 seconds.
PostgreSQL `clock_timestamp()` is authoritative. Natural expiry blocks new leases
and initial acknowledgment, while a previously acknowledged lease can still send
bounded liveness receipts. Explicit revocation invalidates ownership and opens
reconciliation where acknowledgment occurred.

## Publication and concurrency

All scheduler/human mutations acquire PostgreSQL coordination, workspace/project/
run, policy/approval and then worker/credential locks in that order. Approval is
checked at selection and again after contention at final publication. Tentative
writes flush first; current policy/approval and exact credential are locked and
reloaded, then a fresh database clock fences validity before commit. No ORM
mutation follows the final guard. HTTP arrival later is not the linearization
point. Existing one-second lock/two-second statement limits remain bounded.

Human mutations also recheck original session and current membership under locks.
Requests carry expected revisions and UUIDs. Unique project+actor+request receipts
bind operation/run/target and exact payload hash. Exact authorized replay returns
the prior receipt; differing inputs conflict. GET recovery never executes a write.
The browser retains only nonsecret scoped UUID references. Unknown POST outcomes
are inspected before an explicitly requested same-key retry, never retried silently.

## State and uncertainty

Run states add `pause_requested` and `paused`. Pause first blocks all new queue,
claim and initial acknowledgment. Queued/unacknowledged offers are withdrawn or
invalidated. Existing acknowledged ownership remains a fact; its exact liveness
may continue within the original hard deadline. Only absence of active acknowledged
leases and open cases permits `paused`. A UI pause never asserts a remote process
stopped. Resume requires paused state, current source, valid protected-root
approvals and no open uncertainty. Cancelled is terminal and cannot resume.

Cancellation uses the existing guarded transition and invalidates outstanding
dispatch/lease ownership. Acknowledged outcomes get cases even when cancelled.
It cannot establish that external effects stopped or were reversed.

A reconciliation case binds actual terminal acknowledged lease, worker and fencing
epoch to its source event. `effects_unknown` remains true permanently. Keep-blocked
records a decision but leaves the case open. Cancel-remaining stops scheduling.
Authorize-redispatch requires Owner/delegatedAdmin, exact case/run revisions and
previous lease/epoch, nonblank justification and explicit duplicate-effect risk
acceptance. Old ownership must be terminal, source and approval current and the run
noncancelled. Max2 human authorizations fit inside the existing max3 claim attempts.
Counters/fences never reset. Redispatch first reaches paused; Resume is separate.
A later claim advances ownership epoch. Human statements are attributed claims,
not proof that side effects were absent. Database fencing does not guarantee
exactly-once effects at an external resource boundary.

## API and UI

Authenticated project/run routes add `/human-controls`, `/approval-policy`,
`/approvals`, `/approvals/{id}/decide`, `/pause`, `/resume`, `/reconciliations`,
`/reconciliations/{id}/decide` and own `/human-mutations/{request_id}` recovery.
Project `/approval-policy` configures future-run defaults. Mutation schemas forbid
extra status/event fields and require revisions. Every cookie write uses existing
Origin/CSRF checks. The existing cancel route retains its RunDetail response and
accepts an optional durable request UUID; legacy revision behavior is preserved.
History endpoints are paginated; credentials and internal diagnostics are absent.

Execution Plan adds role-scoped approval controls, pause/resume, exact source and
policy references, truthful acknowledged-outcome uncertainty, previous worker/
lease/epoch, risk acknowledgment, justification and recovery history. The existing
cancel control remains singular. Native confirmation, keyboard focus, responsive
layout and both existing themes remain. State comes from actual services, never
an invented progress stream. Mission Control and executors remain future work.
