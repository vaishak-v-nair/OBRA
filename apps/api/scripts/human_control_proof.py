"""Strict Stage05C evidence reconciliation; human permission is never execution proof."""

import json
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool, ValidationError

from orba.human_control_schemas import (
    ApprovalDecisionRead,
    ApprovalRead,
    ApprovalRecord,
    AssignmentRead,
    HumanControlsRead,
    LeaseApprovalRead,
    MutationRead,
    PolicyRead,
    ReconciliationDecisionRead,
    ReconciliationRead,
    ReconciliationRecord,
)
from orba.orchestration_graph import evaluate
from orba.orchestration_service import checksum
from orba.scheduler_schemas import validate_control_event
from scripts.orchestration_proof import SHA256, Count, EvidenceModel, LocalProof, Positive
from scripts.orchestration_proof import validate_proof as validate_foundation
from scripts.scheduler_proof import (
    Event,
    FinalSource,
    Handoff,
    IndependentSQL,
    ProcessCommand,
    Status,
    Worker,
)
from scripts.verification import EvidenceError


class HumanSource(FinalSource):
    status: Literal["cancelled"]
    cancelled_at: AwareDatetime
    events: Annotated[list[Event], Field(min_length=1)]


class SchedulerSQL(IndependentSQL):
    orchestration: HumanSource


class Policy(PolicyRead, EvidenceModel):
    pass


class Assignment(AssignmentRead, EvidenceModel):
    pass


class Approval(ApprovalRecord, EvidenceModel):
    pass


class Decision(ApprovalDecisionRead, EvidenceModel):
    pass


class Reconciliation(ReconciliationRecord, EvidenceModel):
    pass


class Recovery(ReconciliationDecisionRead, EvidenceModel):
    pass


class Admission(LeaseApprovalRead, EvidenceModel):
    pass


class ReceiptResponse(MutationRead, EvidenceModel):
    execution_performed: StrictBool


class Receipt(EvidenceModel):
    id: UUID
    project_id: UUID
    run_id: UUID
    actor_id: UUID
    client_request_id: UUID
    operation: str
    request_hash: SHA256
    response: ReceiptResponse
    created_at: AwareDatetime


class Reviewer(EvidenceModel):
    user_id: UUID
    workspace_id: UUID
    role: Literal["owner", "admin", "member", "viewer"]


class HumanSQL(EvidenceModel):
    scheduler: SchedulerSQL
    policies: Annotated[list[Policy], Field(min_length=1)]
    assignments: Annotated[list[Assignment], Field(min_length=1)]
    approvals: Annotated[list[Approval], Field(min_length=1)]
    approval_decisions: Annotated[list[Decision], Field(min_length=1)]
    reconciliations: Annotated[list[Reconciliation], Field(min_length=1)]
    recovery_decisions: Annotated[list[Recovery], Field(min_length=1)]
    lease_approvals: Annotated[list[Admission], Field(min_length=2)]
    mutation_receipts: Annotated[list[Receipt], Field(min_length=1)]
    reviewer_memberships: Annotated[list[Reviewer], Field(min_length=1)]
    run_revision_rechecked: Positive
    inspected_at: AwareDatetime


class Observation(HumanControlsRead, EvidenceModel):
    execution_performed: StrictBool


class HumanControlsProof(EvidenceModel):
    proof_version: Literal[1]
    stage: Literal["stage05c-human-controls"]
    result: Literal["PASS"]
    execution_class: Literal["real_local_human_control_plane"]
    started_at: AwareDatetime
    completed_at: AwareDatetime
    foundation: LocalProof
    worker: Worker
    protected_task_id: UUID
    pending_api: Observation
    approved_api: Observation
    pause_api: Observation
    reconciled_api: Observation
    resumed_api: Observation
    final_api: Observation
    reloaded_api: Observation
    acknowledged_api: Handoff
    heartbeat_api: Handoff
    recovery_claim_api: Handoff
    final_scheduler: Status
    independent_sql: HumanSQL
    process_commands: Annotated[list[ProcessCommand], Field(min_length=5)]
    missing_approval_status: Positive
    unsafe_recovery_status: Positive
    unauthorized_human_status: Positive
    stale_epoch_status: Positive
    foreign_worker_status: Positive
    unauthorized_user_status: Positive
    cancelled_claim_status: Positive
    model_generation_requests: Count
    executed_tasks: Count
    browser_rendered: StrictBool
    reload_persisted: StrictBool
    protected_ui_hidden: StrictBool
    incomplete_proof_rejected: StrictBool


def require(condition, message):
    if not condition:
        raise EvidenceError("Human-control proof: " + message)


def unique(rows, label, key="id"):
    values = [getattr(row, key) for row in rows]
    require(len(values) == len(set(values)), "Duplicate " + label + " identities.")


def history(rows, parent, key):
    """Chronological API history uses the runtime's (created_at, UUID) order."""
    return sorted(
        (row for row in rows if getattr(row, key) == parent),
        key=lambda row: (row.created_at, row.id),
    )


def validate_api_records(proof, source, leases):
    """Reconstruct typed API projections from independent SQL, never API defaults.

    Final/reloaded records must match every SQL field. Earlier observations use
    their exact ledger revision; terminal leases and immutable decision records
    remain fully comparable. Historical case updated_at is bounded by its actual
    decision/event only when a later SQL revision superseded that timestamp.
    """
    sql = proof.independent_sql
    tasks = {row.id: row for row in source.tasks}
    workers = {row.id: row for row in sql.scheduler.workers}
    events = source.events
    require(
        [row.run_revision for row in events] == sorted(row.run_revision for row in events)
        and [row.occurred_at for row in events] == sorted(row.occurred_at for row in events),
        "Event revision/timestamp ordering is contradictory.",
    )
    for rows, label in (
        (sql.approval_decisions, "approval decision"),
        (sql.recovery_decisions, "recovery decision"),
    ):
        require(
            rows == sorted(rows, key=lambda row: (row.created_at, row.id)),
            label + " SQL ordering differs from the chronological contract.",
        )

    def decision_event(decision, task_id, parent_key, parent_id, kinds):
        matches = [row for row in events if row.details.get("decision_id") == str(decision.id)]
        require(len(matches) == 1, "Decision has no unique persisted event.")
        event = matches[0]
        require(
            event.event_type in kinds
            and event.task_id == task_id
            and event.actor_id == decision.actor_id
            and event.actor_type == ("system" if decision.actor_id is None else "user")
            and event.details.get(parent_key) == str(parent_id)
            and decision.created_at <= event.occurred_at,
            "Decision event identity/type/time contradicts SQL.",
        )
        return event

    approval_events, decision_events, recovery_events = {}, {}, {}
    for approval in sql.approvals:
        requests = [
            row
            for row in events
            if row.event_type == "approval_requested"
            and row.details.get("approval_id") == str(approval.id)
        ]
        require(
            len(requests) == 1
            and requests[0].task_id == approval.task_id
            and requests[0].actor_id == approval.created_by
            and requests[0].details.get("policy_id") == str(approval.policy_id)
            and approval.created_at <= requests[0].occurred_at,
            "Approval request lacks its exact source/actor event.",
        )
        approval_events[approval.id] = requests[0]
        state, revision, previous = "pending", 1, requests[0]
        for decision in history(sql.approval_decisions, approval.id, "approval_id"):
            kind = {
                "approve": "approval_granted",
                "reject": "approval_rejected",
                "revoke": "approval_revoked",
                "expire": "approval_expired",
            }[decision.decision]
            event = decision_event(decision, approval.task_id, "approval_id", approval.id, {kind})
            require(
                event.details.get("policy_id") == str(approval.policy_id)
                and decision.expected_revision == revision
                and decision.created_at >= approval.created_at
                and event.sequence > previous.sequence
                and (
                    state == "pending"
                    or (state == "approved" and decision.decision in {"revoke", "expire"})
                ),
                "Approval decision history/state/revision contradicts SQL.",
            )
            if decision.decision == "expire":
                require(
                    decision.created_at >= approval.expires_at,
                    "Approval expired before its SQL deadline.",
                )
            state = {
                "approve": "approved",
                "reject": "rejected",
                "revoke": "revoked",
                "expire": "expired",
            }[decision.decision]
            revision += 1
            previous = event
            decision_events[decision.id] = event
        require(
            (approval.status, approval.revision) == (state, revision),
            "Approval SQL status/revision contradicts its complete decision history.",
        )

    attempts = {}
    cases = {row.id: row for row in sql.reconciliations}
    for decision in sql.recovery_decisions:
        case = cases[decision.case_id]
        kinds = (
            {"redispatch_authorized"}
            if decision.decision == "authorize_redispatch"
            else {"reconciliation_decided", "reconciliation_opened"}
        )
        event = decision_event(decision, case.task_id, "case_id", case.id, kinds)
        require(
            event.details.get("lease_id") == str(case.lease_id)
            and (
                event.event_type == "reconciliation_opened"
                or event.details.get("dispatch_id") == str(case.dispatch_id)
            )
            and decision.created_at >= case.created_at,
            "Recovery event lease/dispatch/time contradicts SQL.",
        )
        count = attempts.get(case.task_id, 0)
        if decision.decision == "authorize_redispatch":
            count += 1
            attempts[case.task_id] = count
        require(
            decision.recovery_attempt
            == (0 if event.event_type == "reconciliation_opened" else count)
            and count <= 2,
            "Recovery attempt lineage contradicts persisted authorizations.",
        )
        recovery_events[decision.id] = event

    for case in sql.reconciliations:
        state, revision = "open", 1
        previous = next(row for row in events if row.id == case.source_event_id)
        for decision in history(sql.recovery_decisions, case.id, "case_id"):
            event = recovery_events[decision.id]
            require(
                state == "open"
                and decision.expected_revision == revision
                and event.sequence > previous.sequence,
                "Reconciliation history/state/revision contradicts SQL.",
            )
            state = {
                "keep_blocked": "open",
                "authorize_redispatch": "redispatch_authorized",
                "cancel_remaining": "cancelled",
            }[decision.decision]
            revision += 1
            previous = event
        require(
            (case.status, case.revision) == (state, revision),
            "Reconciliation SQL contradicts its complete decision history.",
        )

    observations = (
        proof.pending_api,
        proof.approved_api,
        proof.pause_api,
        proof.reconciled_api,
        proof.resumed_api,
        proof.final_api,
        proof.reloaded_api,
    )
    for observed in observations:
        unique(observed.approvals, "API approval")
        unique(observed.reconciliations, "API reconciliation")
        require(
            not observed.approval_history_more and not observed.reconciliation_history_more,
            "A partial API history cannot certify the complete local verification flow.",
        )

        def visible(event, observed=observed):
            return (
                event.run_revision <= observed.run_revision
                and event.occurred_at <= observed.observed_at
            )

        assignments = [row for row in sql.assignments if row.run_revision <= observed.run_revision]
        require(assignments, "Observation has no persisted policy assignment.")
        assignment = max(assignments, key=lambda row: row.run_revision)
        policy = next(row for row in sql.policies if row.id == assignment.policy_id)
        require(
            observed.policy is not None and observed.policy.model_dump() == policy.model_dump(),
            "Observation policy contradicts the SQL assignment at its revision.",
        )
        expected_approvals = {}
        for stored in sql.approvals:
            if not visible(approval_events[stored.id]):
                continue
            decisions = history(sql.approval_decisions, stored.id, "approval_id")
            decisions = [row for row in decisions if visible(decision_events[row.id])]
            state = (
                "pending"
                if not decisions
                else {
                    "approve": "approved",
                    "reject": "rejected",
                    "revoke": "revoked",
                    "expire": "expired",
                }[decisions[-1].decision]
            )
            expected_approvals[stored.id] = ApprovalRead.model_validate(
                {
                    **stored.model_dump(),
                    "status": state,
                    "revision": len(decisions) + 1,
                    "effective_status": "expired"
                    if state in {"pending", "approved"}
                    and stored.expires_at <= observed.observed_at
                    else state,
                    "decisions": [row.model_dump() for row in decisions],
                }
            )
        require(
            {row.id for row in observed.approvals} == set(expected_approvals),
            "API approval identity set differs from independent SQL at this revision.",
        )
        for approval in observed.approvals:
            unique(approval.decisions, "API approval decision")
            require(
                approval == expected_approvals[approval.id],
                "API approval decision/source/status projection contradicts independent SQL.",
            )
        ordered_approvals = sorted(
            expected_approvals.values(),
            key=lambda row: (row.status in {"pending", "approved"}, row.created_at, row.id),
            reverse=True,
        )
        require(
            [row.id for row in observed.approvals] == [row.id for row in ordered_approvals],
            "API approval collection ordering contradicts SQL.",
        )
        unique(observed.task_gates, "API task gate", "task_id")
        require(
            [row.task_id for row in observed.task_gates]
            == [row.id for row in sorted(source.tasks, key=lambda row: row.display_order)],
            "API task-gate identities/order contradict SQL tasks.",
        )
        for gate in observed.task_gates:
            task = tasks[gate.task_id]
            rules = policy.rules
            required = bool(
                rules.require_all
                or task.id in rules.task_ids
                or task.definition.category in rules.categories
                or task.definition.priority in rules.priorities
            )
            expected_current = next(
                (
                    row
                    for row in ordered_approvals
                    if row.task_id == task.id
                    and row.policy_id == policy.id
                    and row.effective_status in {"pending", "approved"}
                ),
                None,
            )
            require(
                gate.required is required
                and gate.task_hash
                == checksum(
                    {
                        "workspace_id": str(source.workspace_id),
                        "project_id": str(source.project_id),
                        "run_id": str(source.run_id),
                        "task_id": str(task.id),
                        "source_task_id": str(task.source_task_id),
                        "snapshot_hash": source.snapshot_hash,
                        "definition": task.definition.model_dump(mode="json"),
                    }
                )
                and gate.current_approval == expected_current
                and gate.reason
                == (
                    "Selected by the exact run policy"
                    if required
                    else "No dispatch approval required by this run policy"
                ),
                "API task gate/current approval contradicts independent SQL.",
            )

        expected_cases = {}
        for stored in sql.reconciliations:
            cause = next(row for row in events if row.id == stored.source_event_id)
            if not visible(cause) or stored.created_at > observed.observed_at:
                continue
            decisions = history(sql.recovery_decisions, stored.id, "case_id")
            visible_decisions = [row for row in decisions if visible(recovery_events[row.id])]
            state = (
                "open"
                if not visible_decisions
                else {
                    "keep_blocked": "open",
                    "authorize_redispatch": "redispatch_authorized",
                    "cancel_remaining": "cancelled",
                }[visible_decisions[-1].decision]
            )
            expected_cases[stored.id] = ReconciliationRead.model_validate(
                {
                    **stored.model_dump(),
                    "status": state,
                    "revision": len(visible_decisions) + 1,
                    "task_key": tasks[stored.task_id].key,
                    "task_title": tasks[stored.task_id].definition.title,
                    "worker_name": workers[stored.worker_id].display_name,
                    "lease": leases[stored.lease_id].model_dump(),
                    "decisions": [row.model_dump() for row in visible_decisions],
                }
            )
        require(
            {row.id for row in observed.reconciliations} == set(expected_cases),
            "API reconciliation identity set differs from independent SQL at this revision.",
        )
        for case in observed.reconciliations:
            unique(case.decisions, "API recovery decision")
            expected = expected_cases[case.id]
            require(
                case.model_dump(exclude={"updated_at"})
                == expected.model_dump(exclude={"updated_at"}),
                "API recovery decision/lease/source projection contradicts independent SQL.",
            )
            all_decisions = history(sql.recovery_decisions, case.id, "case_id")
            if len(case.decisions) == len(all_decisions):
                require(
                    case.updated_at == expected.updated_at,
                    "API case update timestamp contradicts SQL.",
                )
            elif not case.decisions:
                require(
                    case.updated_at == case.created_at, "Initial case timestamp contradicts SQL."
                )
            else:
                last = case.decisions[-1]
                require(
                    last.created_at <= case.updated_at <= recovery_events[last.id].occurred_at,
                    "Historical case update timestamp is outside its actual decision/event interval.",
                )
        require(
            [row.id for row in observed.reconciliations]
            == [
                row.id
                for row in sorted(
                    expected_cases.values(),
                    key=lambda row: (row.status == "open", row.created_at, row.id),
                    reverse=True,
                )
            ],
            "API reconciliation ordering contradicts SQL.",
        )


def validate_sources(proof, raw):
    source, initial = proof.independent_sql.scheduler.orchestration, proof.foundation.initial_sql
    run = proof.foundation.run_api
    require(source.run_id == run.id == proof.final_api.run_id, "Run identity mismatch.")
    for field in (
        "project_id",
        "workspace_id",
        "architecture_id",
        "architecture_version",
        "architecture_revision",
        "architecture_hash",
        "source_plan_id",
        "source_version",
        "source_revision",
        "source_hash",
        "snapshot_hash",
        "creator_id",
        "client_request_id",
    ):
        require(getattr(source, field) == getattr(run, field), "Source binding differs: " + field)
    require(source.source_snapshot == initial.source_snapshot, "Immutable source changed.")
    require(
        checksum(raw["independent_sql"]["scheduler"]["orchestration"]["source_snapshot"])
        == source.snapshot_hash,
        "Independent canonical source checksum differs.",
    )
    require(
        source.counts.tasks == len(source.tasks) > 0
        and source.counts.dependencies == len(source.dependencies)
        and source.counts.events == len(source.events),
        "Persisted records/counts disagree.",
    )
    require(
        {task.id for task in source.tasks} == {task.id for task in initial.tasks},
        "SQL task identities changed or disappeared.",
    )
    before = {task.id: task for task in initial.tasks}
    for task in source.tasks:
        old = before[task.id]
        for field in (
            "run_id",
            "project_id",
            "architecture_id",
            "key",
            "source_task_id",
            "display_order",
            "definition",
            "created_at",
        ):
            require(getattr(task, field) == getattr(old, field), "Immutable task snapshot changed.")
        require(task.execution_status == "cancelled", "Unexecuted task has a false terminal state.")
    require(source.dependencies == initial.dependencies, "Dependency snapshots changed.")
    require(
        source.graph.model_dump(mode="json")
        == evaluate([task.definition for task in source.tasks], cancelled=True),
        "Graph is not the server dependency evaluation.",
    )
    require(
        not source.execution_performed
        and not source.audit_model_requests
        and not source.generation_records.product_manager_runs
        and not source.generation_records.architect_runs,
        "False execution/model evidence.",
    )
    require(
        [event.sequence for event in source.events] == list(range(1, len(source.events) + 1)),
        "Persisted event sequence is incomplete.",
    )
    require(
        source.revision
        == proof.independent_sql.run_revision_rechecked
        == proof.independent_sql.scheduler.run_revision_rechecked
        == source.events[-1].run_revision
        == proof.final_api.run_revision,
        "Independent SQL/run revision observation is inconsistent.",
    )
    require(
        all(validate_control_event(event) for event in source.events),
        "Invalid lifecycle event or fabricated execution.",
    )
    require(
        {
            "approval_policy_bound",
            "approval_requested",
            "approval_granted",
            "lease_claimed",
            "handoff_acknowledged",
            "lease_renewed",
            "run_pause_requested",
            "lease_expired",
            "task_requires_reconciliation",
            "redispatch_authorized",
            "run_paused",
            "run_resumed",
            "run_cancelled",
        }
        <= {event.event_type for event in source.events},
        "Required persisted human-control lifecycle events are missing.",
    )
    for event in source.events:
        require(
            event.run_id == run.id and event.project_id == run.project_id,
            "Event crossed project/run scope.",
        )
    return source


def validate_human_records(proof, source):
    sql, run = proof.independent_sql, proof.foundation.run_api
    policies = {row.id: row for row in sql.policies}
    tasks = {row.id: row for row in source.tasks}
    memberships = {row.user_id: row for row in sql.reviewer_memberships}
    approvals = {row.id: row for row in sql.approvals}
    cases = {row.id: row for row in sql.reconciliations}
    leases = {lease.id: lease for dispatch in sql.scheduler.dispatches for lease in dispatch.leases}
    events = {row.id: row for row in source.events}
    for rows, label in (
        (sql.policies, "policy"),
        (sql.assignments, "assignment"),
        (sql.approvals, "approval"),
        (sql.approval_decisions, "decision"),
        (sql.reconciliations, "case"),
        (sql.recovery_decisions, "recovery"),
        (sql.mutation_receipts, "mutation"),
        (source.tasks, "task"),
        (source.events, "event"),
        (sql.scheduler.dispatches, "dispatch"),
        (sql.scheduler.workers, "worker"),
        (sql.scheduler.credentials, "credential"),
        (sql.scheduler.handoffs, "handoff"),
        (sql.scheduler.heartbeats, "heartbeat"),
    ):
        unique(rows, label)
    unique([lease for dispatch in sql.scheduler.dispatches for lease in dispatch.leases], "lease")
    unique(sql.lease_approvals, "lease admission", "lease_id")
    for membership in sql.reviewer_memberships:
        require(membership.workspace_id == run.workspace_id, "Reviewer membership crossed scope.")
    for row in (*sql.policies, *sql.assignments, *sql.approvals, *sql.reconciliations):
        require(
            row.project_id == run.project_id and row.workspace_id == run.workspace_id,
            "Human record crossed workspace/project.",
        )
        require(row.run_id in (None, run.id), "Human record crossed run.")
    for row in sql.assignments:
        require(
            row.policy_id in policies and policies[row.policy_id].version == row.policy_version,
            "Policy assignment references an absent policy/version.",
        )
    latest = max(sql.assignments, key=lambda row: row.run_revision)
    current = policies[latest.policy_id]
    require(
        proof.final_api.policy is not None
        and proof.final_api.policy.model_dump(mode="json") == current.model_dump(mode="json")
        and current.reviewer_role in ("owner", "owner_admin"),
        "API current policy contradicts SQL assignment.",
    )
    for approval in sql.approvals:
        policy = policies.get(approval.policy_id)
        require(
            policy is not None and policy.version == approval.policy_version,
            "Approval policy identity/version is absent.",
        )
        require(
            approval.task_id in tasks
            and approval.snapshot_hash == source.snapshot_hash
            and approval.architecture_id == source.architecture_id
            and approval.architecture_version == source.architecture_version
            and approval.architecture_revision == source.architecture_revision,
            "Approval does not bind the exact persisted task/source.",
        )
        task = tasks[approval.task_id]
        require(
            approval.task_hash
            == checksum(
                {
                    "workspace_id": str(run.workspace_id),
                    "project_id": str(run.project_id),
                    "run_id": str(run.id),
                    "task_id": str(task.id),
                    "source_task_id": str(task.source_task_id),
                    "snapshot_hash": run.snapshot_hash,
                    "definition": task.definition.model_dump(mode="json"),
                }
            ),
            "Approval task checksum differs from actual SQL task definition.",
        )
        require(approval.created_at < approval.expires_at, "Approval expiration is invalid.")
        rules = policy.rules
        require(
            rules.require_all
            or approval.task_id in rules.task_ids
            or task.definition.category in rules.categories
            or task.definition.priority in rules.priorities,
            "Approval is unrelated to any configured protected condition.",
        )
    for decision in sql.approval_decisions:
        approval = approvals.get(decision.approval_id)
        require(
            approval is not None
            and decision.run_id == run.id
            and decision.project_id == run.project_id,
            "Approval decision references absent source.",
        )
        if decision.decision == "expire":
            require(
                decision.actor_id is None and decision.actor_role == "system",
                "Expiration impersonates a human.",
            )
            continue
        member = memberships.get(decision.actor_id)
        require(
            member is not None
            and member.role == decision.actor_role
            and member.role in ("owner", "admin"),
            "Forged human reviewer authority.",
        )
        require(
            member.role == "owner" or policies[approval.policy_id].reviewer_role == "owner_admin",
            "Policy does not delegate this reviewer.",
        )
        require(decision.created_at < approval.expires_at, "An expired approval was granted.")
        matching = [
            event for event in source.events if event.details.get("decision_id") == str(decision.id)
        ]
        require(
            len(matching) == 1
            and matching[0].actor_type == "user"
            and matching[0].actor_id == decision.actor_id
            and matching[0].task_id == approval.task_id
            and matching[0].details.get("approval_id") == str(approval.id)
            and matching[0].event_type
            == {
                "approve": "approval_granted",
                "reject": "approval_rejected",
                "revoke": "approval_revoked",
            }[decision.decision],
            "Human approval has no matching actual ledger transition.",
        )
    require(
        any(row.decision == "approve" for row in sql.approval_decisions),
        "Actual human approval SQL decision is missing.",
    )
    for case in sql.reconciliations:
        lease = leases.get(case.lease_id)
        require(
            lease is not None
            and lease.task_id == case.task_id
            and lease.worker_id == case.worker_id
            and lease.fence_epoch == case.original_fence_epoch
            and lease.dispatch_id == case.dispatch_id
            and lease.acknowledged_at is not None
            and lease.ended_at is not None,
            "Reconciliation does not bind terminal acknowledged ownership.",
        )
        require(
            case.source_event_id in events and events[case.source_event_id].task_id == case.task_id,
            "Case has no actual persisted cause event.",
        )
        cause = events[case.source_event_id]
        require(
            cause.event_type in {"lease_expired", "lease_released", "lease_revoked"}
            and cause.details.get("lease_id") == str(lease.id)
            and cause.details.get("worker_id") == str(lease.worker_id)
            and type(cause.details.get("fence_epoch")) is int
            and cause.details["fence_epoch"] == lease.fence_epoch,
            "Case cause event does not identify uncertain acknowledged ownership.",
        )
        require(case.effects_unknown, "Human decision falsely established absence of side effects.")
    authorized = [row for row in sql.recovery_decisions if row.decision == "authorize_redispatch"]
    require(len(authorized) == 1, "One explicit recovery decision is required for this local flow.")
    for decision in sql.recovery_decisions:
        case = cases.get(decision.case_id)
        member = memberships.get(decision.actor_id)
        require(
            case is not None
            and decision.run_id == run.id
            and decision.project_id == run.project_id,
            "Recovery decision references missing/cross-scope case.",
        )
        require(
            member is not None
            and member.role == decision.actor_role
            and member.role in ("owner", "admin"),
            "Forged recovery reviewer authority.",
        )
        require(
            member.role == "owner" or current.reviewer_role == "owner_admin",
            "Recovery reviewer is not delegated by policy.",
        )
        require(
            bool(decision.justification.strip()) and 0 <= decision.recovery_attempt <= 2,
            "Recovery is unbounded or lacks human justification.",
        )
        if decision.decision == "authorize_redispatch":
            require(
                decision.risk_acknowledged
                and 1 <= decision.recovery_attempt <= 2
                and case.status == "redispatch_authorized",
                "Risk acceptance/recovery lineage missing.",
            )
        matches = [
            event for event in source.events if event.details.get("decision_id") == str(decision.id)
        ]
        require(
            len(matches) == 1
            and matches[0].actor_type == "user"
            and matches[0].actor_id == decision.actor_id
            and matches[0].details.get("case_id") == str(case.id)
            and matches[0].task_id == case.task_id,
            "Recovery decision has no matching attributed ledger transition.",
        )
    for row in sql.lease_approvals:
        lease, approval = leases.get(row.lease_id), approvals.get(row.approval_id)
        require(
            lease is not None
            and approval is not None
            and row.run_id == run.id
            and row.project_id == run.project_id
            and row.task_id == lease.task_id == approval.task_id
            and row.worker_id == lease.worker_id
            and row.fence_epoch == lease.fence_epoch
            and row.policy_id == approval.policy_id
            and row.policy_version == approval.policy_version,
            "Lease admission is not linked to actual approval/ownership.",
        )
        grants = [
            decision
            for decision in sql.approval_decisions
            if decision.approval_id == approval.id and decision.decision == "approve"
        ]
        require(
            len(grants) == 1 and grants[0].created_at <= lease.created_at < approval.expires_at,
            "Lease publication lacked a current human approval.",
        )
    require(
        set(leases) == {row.lease_id for row in sql.lease_approvals},
        "A protected lease lacks an actual SQL approval admission record.",
    )
    for receipt in sql.mutation_receipts:
        require(
            receipt.run_id == run.id
            and receipt.project_id == run.project_id
            and receipt.actor_id in memberships
            and receipt.response.request_id == receipt.client_request_id
            and receipt.response.run_id == run.id
            and receipt.response.project_id == run.project_id
            and receipt.response.operation == receipt.operation
            and not receipt.response.execution_performed,
            "Human idempotency receipt identity contradicts SQL.",
        )
    return leases, authorized[0]


def validate_proof(raw):
    try:
        proof = HumanControlsProof.model_validate_json(json.dumps(raw))
        validate_foundation(raw["foundation"])
        require(type(raw["proof_version"]) is int, "Invalid proof version type.")
        source = validate_sources(proof, raw)
        leases, recovery = validate_human_records(proof, source)
        validate_api_records(proof, source, leases)
        run, sql = proof.foundation.run_api, proof.independent_sql.scheduler
        require(
            proof.protected_task_id in {task.id for task in source.tasks},
            "Protected task does not exist in SQL.",
        )
        require(len(leases) == 2, "The local flow must preserve two exact ownership epochs.")
        first, second = sorted(leases.values(), key=lambda lease: lease.fence_epoch)
        require(
            first.state == "expired"
            and first.acknowledged_at
            and first.last_heartbeat_at
            and second.state == "cancelled"
            and second.acknowledged_at
            and first.task_id == second.task_id == proof.protected_task_id
            and second.fence_epoch > first.fence_epoch
            and recovery.created_at < second.created_at,
            "Controlled recovery/fencing/cancellation ownership is inconsistent.",
        )
        for received, lease in (
            (proof.acknowledged_api, first),
            (proof.heartbeat_api, first),
            (proof.recovery_claim_api, second),
        ):
            require(
                received.lease.id == lease.id
                and received.lease.worker_id == lease.worker_id
                and received.lease.fence_epoch == lease.fence_epoch
                and received.lease.state == "acknowledged"
                and not received.execution_performed,
                "API handoff contradicts SQL ownership.",
            )
            manifest = received.manifest
            require(
                manifest.lease_id == lease.id
                and manifest.task_id == lease.task_id
                and manifest.run_id == run.id
                and manifest.project_id == run.project_id
                and manifest.workspace_id == run.workspace_id
                and manifest.snapshot_hash == run.snapshot_hash
                and manifest.worker_id == lease.worker_id
                and manifest.fence_epoch == lease.fence_epoch,
                "Manifest identity/source mismatch.",
            )
            require(
                manifest.checksum
                == checksum(manifest.model_dump(mode="json", exclude={"checksum"})),
                "Manifest checksum mismatch.",
            )
            task = next(row for row in source.tasks if row.id == lease.task_id)
            require(
                manifest.source_task_id == task.source_task_id
                and manifest.source_task_key == task.key
                and manifest.title == task.definition.title
                and manifest.description == task.definition.description
                and manifest.acceptance_criteria == task.definition.acceptance_criteria
                and manifest.required_capability == task.definition.category
                and not manifest.dependencies,
                "Handoff is not the actual eligible immutable root task.",
            )
            require(
                manifest.architecture.id == source.architecture_id
                and manifest.architecture.version == source.architecture_version
                and manifest.architecture.revision == source.architecture_revision
                and manifest.architecture.hash == source.architecture_hash
                and manifest.product_plan.id == source.source_plan_id
                and manifest.product_plan.version == source.source_version
                and manifest.product_plan.revision == source.source_revision
                and manifest.product_plan.hash == source.source_hash,
                "Handoff approved source identities differ from SQL.",
            )
            expected_traces = [
                row.model_dump(mode="json")
                for row in source.source_snapshot.traces
                if row.task_key == task.key
            ]
            require(
                [row.model_dump(mode="json") for row in manifest.requirement_traces]
                == expected_traces,
                "Handoff traceability differs from the source snapshot.",
            )
            saved = [row for row in sql.handoffs if row.lease_id == lease.id]
            require(
                len(saved) == 1
                and saved[0].manifest == manifest
                and saved[0].checksum == manifest.checksum
                and saved[0].id == manifest.handoff_id,
                "API handoff was not independently persisted unchanged.",
            )
        require(
            proof.heartbeat_api.lease.last_heartbeat_at == first.last_heartbeat_at,
            "Real heartbeat was not independently persisted.",
        )
        credential = [
            row
            for row in sql.credentials
            if row.worker_id == proof.worker.id and row.version == first.credential_version
        ]
        require(
            len(credential) == 1
            and credential[0].revoked_at is None
            and credential[0].expires_at > second.created_at,
            "The real worker credential was absent, revoked or expired.",
        )
        worker = [row for row in sql.workers if row.id == proof.worker.id]
        require(
            len(worker) == 1
            and worker[0].enabled
            and worker[0].workspace_id == source.workspace_id
            and worker[0].project_id in (None, source.project_id)
            and first.worker_id == second.worker_id == proof.worker.id
            and worker[0].model_dump(exclude={"last_authenticated_at"})
            == proof.worker.model_dump(exclude={"last_authenticated_at"}),
            "Worker registry does not authorize actual ownership.",
        )
        renewals = [row for row in sql.heartbeats if row.lease_id == first.id]
        require(
            renewals and max(row.accepted_at for row in renewals) == first.last_heartbeat_at,
            "Independent real heartbeat receipt is absent.",
        )
        require(
            all(lease.task_id == proof.protected_task_id for lease in leases.values()),
            "A dependency-blocked task acquired ownership.",
        )
        require(
            proof.pending_api.task_gates
            and any(
                row.task_id == proof.protected_task_id
                and row.required
                and row.current_approval
                and row.current_approval.effective_status == "pending"
                for row in proof.pending_api.task_gates
            ),
            "Missing pending approval observation.",
        )
        require(
            any(
                row.task_id == proof.protected_task_id
                and row.effective_status == "approved"
                and row.decisions
                for row in proof.approved_api.approvals
            ),
            "Browser/API approval was not observed.",
        )
        require(
            proof.pause_api.status == "pause_requested"
            and proof.reconciled_api.status == "paused"
            and proof.resumed_api.status == "awaiting_executor"
            and proof.final_api.status == "cancelled",
            "Pause/recovery/resume/cancellation observations are missing.",
        )
        require(
            proof.final_api.model_dump(exclude={"observed_at"})
            == proof.reloaded_api.model_dump(exclude={"observed_at"})
            and not proof.final_api.execution_performed,
            "Reload changed final persisted human-control state.",
        )
        require(
            proof.final_api.snapshot_hash == source.snapshot_hash
            and proof.final_scheduler.snapshot_hash == source.snapshot_hash
            and proof.final_scheduler.run_id == run.id,
            "API final source binding differs.",
        )
        require(
            [row.model_dump(mode="json") for row in proof.final_scheduler.dispatches]
            == [
                row.model_dump(mode="json", exclude={"project_id", "workspace_id"})
                for row in sql.dispatches
            ],
            "Final scheduler API contradicts independent SQL.",
        )
        require(
            proof.missing_approval_status == 204
            and proof.unsafe_recovery_status == 204
            and proof.unauthorized_human_status in (403, 404)
            and proof.stale_epoch_status == 409
            and proof.foreign_worker_status == 404
            and proof.unauthorized_user_status == 404
            and proof.cancelled_claim_status in (204, 409),
            "Required negative paths did not reject.",
        )
        require(
            not proof.model_generation_requests
            and not proof.executed_tasks
            and proof.browser_rendered
            and proof.reload_persisted
            and proof.protected_ui_hidden
            and proof.incomplete_proof_rejected,
            "Missing negative/browser evidence or fabricated execution.",
        )
        for observed in (
            proof.pending_api,
            proof.approved_api,
            proof.pause_api,
            proof.reconciled_api,
            proof.resumed_api,
            proof.final_api,
        ):
            require(
                observed.run_id == run.id
                and observed.snapshot_hash == run.snapshot_hash
                and not observed.execution_performed,
                "Observation crossed run or claimed execution.",
            )
        unique(proof.process_commands, "process receipt", "receipt_id")
        names = {row.name for row in proof.process_commands}
        require(
            {
                "provision",
                "scheduler-start",
                "worker-claim",
                "worker-heartbeat",
                "scheduler-expiration",
                "scheduler-restart",
                "worker-recovery",
            }
            <= names,
            "Real process/restart evidence missing.",
        )
        require(
            all(
                row.exit_code == 0
                and type(row.exit_code) is int
                and row.signal is None
                and not row.expected_termination
                and proof.started_at <= row.started_at <= row.completed_at <= proof.completed_at
                for row in proof.process_commands
            ),
            "A protocol process failed or lacks an actual zero exit.",
        )
        require(
            proof.started_at
            <= proof.foundation.started_at
            <= proof.foundation.completed_at
            <= proof.completed_at
            and proof.started_at <= proof.independent_sql.inspected_at <= proof.completed_at,
            "Evidence interval does not contain independent observations.",
        )
        return proof.model_dump(mode="json")
    except EvidenceError:
        raise
    except ValidationError:
        raise EvidenceError(
            "Human-control proof has invalid typed fields; no success certified."
        ) from None
    except (KeyError, TypeError, ValueError, AttributeError, StopIteration):
        raise EvidenceError(
            "Human-control proof is incomplete, malformed or contradictory; no success certified."
        ) from None
