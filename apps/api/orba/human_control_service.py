"""Transactional human permission, scheduling controls and uncertain-outcome history.

None of these operations certifies execution. Coordination/run locks serialize
human changes with scheduler publication; deadlines use PostgreSQL wall time.
"""

from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select

from orba.human_control_contract import MAX_HUMAN_RECOVERIES, TRANSITIONS
from orba.human_control_models import (
    ApprovalDecision,
    ApprovalPolicy,
    DispatchApproval,
    HumanMutationReceipt,
    LeaseApprovalRecord,
    ReconciliationCase,
    ReconciliationDecision,
    RunPolicyAssignment,
)
from orba.human_control_schemas import (
    ApprovalDecisionRead,
    ApprovalRead,
    HumanControlsRead,
    HumanEventDetails,
    MutationRead,
    PolicyRead,
    PolicyRules,
    ReconciliationDecisionRead,
    ReconciliationRead,
)
from orba.models import WorkspaceMember
from orba.orchestration_models import OrchestrationEvent, OrchestrationTask
from orba.orchestration_service import checksum, conflict, get_run, materialized, transition
from orba.pm_service import check_session, lock_project
from orba.scheduler_models import TaskDispatch, TaskLease, WorkerIdentity
from orba.scheduler_schemas import lease_read
from orba.security import authorized_project, require_role
from orba.transactions import db_now, phase


def event(db, run, kind, reason, *, actor=None, task_id=None, previous=None, **refs):
    moment = db_now(db)
    run.revision += 1
    run.last_event_sequence += 1
    run.updated_at = moment
    row = OrchestrationEvent(
        id=uuid4(),
        run_id=run.id,
        project_id=run.project_id,
        task_id=task_id,
        sequence=run.last_event_sequence,
        run_revision=run.revision,
        event_type=kind,
        actor_type="user" if actor else "system",
        actor_id=actor,
        occurred_at=moment,
        previous_state=previous or run.status,
        new_state=run.status,
        details=HumanEventDetails(reason=reason, **refs).model_dump(mode="json"),
    )
    db.add(row)
    db.flush()
    return row


def current_policy(db, run, *, lock=False):
    assignment = db.scalar(
        select(RunPolicyAssignment)
        .where(
            RunPolicyAssignment.run_id == run.id,
        )
        .order_by(RunPolicyAssignment.run_revision.desc())
        .limit(1)
    )
    if assignment is None:
        return None  # Explicit legacy compatibility: no assignment means no policy.
    query = select(ApprovalPolicy).where(ApprovalPolicy.id == assignment.policy_id)
    policy = db.scalar(query.with_for_update() if lock else query)
    if (
        not policy
        or policy.version != assignment.policy_version
        or (policy.project_id, policy.workspace_id) != (run.project_id, run.workspace_id)
    ):
        conflict("approval_policy_integrity", "The saved approval policy binding is invalid.")
    return policy


def selected(policy, task):
    if policy is None:
        return False
    rules = PolicyRules.model_validate(policy.rules)
    return bool(
        rules.require_all
        or task.id in rules.task_ids
        or task.definition["category"] in rules.categories
        or task.definition["priority"] in rules.priorities
    )


def task_hash(run, task):
    return checksum(
        {
            "workspace_id": str(run.workspace_id),
            "project_id": str(run.project_id),
            "run_id": str(run.id),
            "task_id": str(task.id),
            "source_task_id": str(task.source_task_id),
            "snapshot_hash": run.snapshot_hash,
            "definition": task.definition,
        }
    )


def binding_valid(run, task, policy, approval):
    return bool(
        approval
        and (
            approval.run_id,
            approval.project_id,
            approval.workspace_id,
            approval.task_id,
            approval.architecture_id,
            approval.architecture_version,
            approval.architecture_revision,
            approval.snapshot_hash,
            approval.task_hash,
            approval.policy_id,
            approval.policy_version,
        )
        == (
            run.id,
            run.project_id,
            run.workspace_id,
            task.id,
            run.architecture_id,
            run.architecture_version,
            run.architecture_revision,
            run.snapshot_hash,
            task_hash(run, task),
            policy.id,
            policy.version,
        )
    )


def admission_context(db, run, task):
    """Lock before worker/credential locks. Final assertion performs no SQL wait."""
    policy = current_policy(db, run, lock=True)
    approval = None
    if selected(policy, task):
        approval = db.scalar(
            select(DispatchApproval)
            .where(
                DispatchApproval.task_id == task.id,
                DispatchApproval.policy_id == policy.id,
                DispatchApproval.status == "approved",
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    open_case = db.scalar(
        select(ReconciliationCase.id)
        .where(
            ReconciliationCase.task_id == task.id,
            ReconciliationCase.status == "open",
        )
        .limit(1)
    )
    return policy, approval, bool(open_case)


def assert_admission(run, task, context, moment):
    policy, approval, open_case = context
    if run.status != "awaiting_executor" or open_case:
        conflict(
            "human_control_blocked",
            "New ownership is blocked by run state or unresolved reconciliation.",
        )
    if selected(policy, task) and not (
        binding_valid(run, task, policy, approval)
        and approval.status == "approved"
        and approval.expires_at > moment
    ):
        conflict(
            "dispatch_approval_required",
            "This exact task requires a current human dispatch approval.",
        )


def admission_record(db, run, task, lease, context):
    policy, approval, _ = context
    if selected(policy, task):
        db.add(
            LeaseApprovalRecord(
                lease_id=lease.id,
                run_id=run.id,
                project_id=run.project_id,
                task_id=task.id,
                worker_id=lease.worker_id,
                fence_epoch=lease.fence_epoch,
                approval_id=approval.id,
                policy_id=policy.id,
                policy_version=policy.version,
                created_at=db_now(db),
            )
        )


def reconcile_lease(db, run, dispatch, lease, cause, source_event=None):
    """Called after actual acknowledged ownership ends, including cancellation."""
    if not lease.acknowledged_at:
        return None
    prior = db.scalar(select(ReconciliationCase).where(ReconciliationCase.lease_id == lease.id))
    if prior:
        return prior
    source_event = source_event or db.scalar(
        select(OrchestrationEvent)
        .where(
            OrchestrationEvent.run_id == run.id,
            OrchestrationEvent.task_id == lease.task_id,
            OrchestrationEvent.event_type.in_(("lease_expired", "lease_released", "lease_revoked")),
            OrchestrationEvent.details["lease_id"].astext == str(lease.id),
        )
        .order_by(OrchestrationEvent.sequence.desc())
        .limit(1)
    )
    if source_event is None:
        conflict("reconciliation_integrity", "The ownership transition has no durable event.")
    moment = db_now(db)
    case = ReconciliationCase(
        id=uuid4(),
        run_id=run.id,
        project_id=run.project_id,
        workspace_id=run.workspace_id,
        task_id=lease.task_id,
        dispatch_id=dispatch.id,
        lease_id=lease.id,
        worker_id=lease.worker_id,
        original_fence_epoch=lease.fence_epoch,
        cause=cause,
        status="open",
        revision=1,
        source_event_id=source_event.id,
        effects_unknown=True,
        created_at=moment,
        updated_at=moment,
    )
    db.add(case)
    db.flush()
    return case


def set_state(db, run, target, actor, reason, request_id=None):
    if target not in TRANSITIONS.get(run.status, set()):
        conflict("unsupported_transition", "This run cannot make the requested transition.")
    previous = run.status
    run.status = target
    kind = {
        "pause_requested": "run_pause_requested",
        "paused": "run_paused",
        "awaiting_executor": "run_resumed",
    }[target]
    event(db, run, kind, reason, actor=actor, previous=previous, request_id=request_id)


def open_cases(db, run):
    return bool(
        db.scalar(
            select(ReconciliationCase.id)
            .where(
                ReconciliationCase.run_id == run.id,
                ReconciliationCase.status == "open",
            )
            .limit(1)
        )
    )


def settle_pause(db, run):
    if (
        run.status == "pause_requested"
        and not open_cases(db, run)
        and not db.scalar(
            select(TaskLease.id)
            .where(TaskLease.run_id == run.id, TaskLease.state == "acknowledged")
            .limit(1)
        )
    ):
        set_state(db, run, "paused", None, "no_active_acknowledged_ownership_or_open_cases")


def withdraw(db, run, policy, *, task_id=None, revoke_ack=False, reason="run_paused"):
    from orba.scheduler_service import ACTIVE, control_event, end_lease

    query = select(TaskDispatch).where(TaskDispatch.run_id == run.id)
    if task_id:
        query = query.where(TaskDispatch.task_id == task_id)
    for dispatch in db.scalars(query.order_by(TaskDispatch.id)):
        lease = db.scalar(
            select(TaskLease).where(
                TaskLease.dispatch_id == dispatch.id,
                TaskLease.state.in_(ACTIVE),
            )
        )
        if lease and (lease.state == "claimed" or revoke_ack):
            end_lease(db, run, dispatch, lease, policy, "revoked", reason)
        elif dispatch.state == "queued":
            dispatch.state, dispatch.updated_at = "withdrawn", db_now(db)
            control_event(db, run, "dispatch_withdrawn", dispatch=dispatch, reason=reason)


def expire_approvals(db, run):
    moment = db_now(db)
    for approval in db.scalars(
        select(DispatchApproval)
        .where(
            DispatchApproval.run_id == run.id,
            DispatchApproval.status.in_(("pending", "approved")),
            DispatchApproval.expires_at <= moment,
        )
        .order_by(DispatchApproval.id)
        .with_for_update()
    ):
        revision = approval.revision
        approval.status, approval.revision = "expired", revision + 1
        decision = ApprovalDecision(
            id=uuid4(),
            approval_id=approval.id,
            run_id=run.id,
            project_id=run.project_id,
            decision="expire",
            actor_id=None,
            actor_role="system",
            justification="",
            expected_revision=revision,
            created_at=moment,
        )
        db.add(decision)
        event(
            db,
            run,
            "approval_expired",
            "database_approval_deadline",
            task_id=approval.task_id,
            approval_id=approval.id,
            policy_id=approval.policy_id,
            decision_id=decision.id,
        )


def inherited_policy(db, run, actor):
    policy = db.scalar(
        select(ApprovalPolicy)
        .where(
            ApprovalPolicy.project_id == run.project_id,
            ApprovalPolicy.run_id.is_(None),
        )
        .order_by(ApprovalPolicy.version.desc())
        .limit(1)
    )
    if policy:
        bind_policy(db, run, policy, actor)


def bind_policy(db, run, policy, actor):
    event(
        db,
        run,
        "approval_policy_bound",
        "explicit_versioned_policy_assignment",
        actor=actor,
        policy_id=policy.id,
    )
    db.add(
        RunPolicyAssignment(
            id=uuid4(),
            run_id=run.id,
            project_id=run.project_id,
            workspace_id=run.workspace_id,
            policy_id=policy.id,
            policy_version=policy.version,
            assigned_by=actor,
            run_revision=run.revision,
            created_at=db_now(db),
        )
    )
    db.flush()


def reviewer(role, policy, *, revoke=False):
    if role == "owner" or (
        not revoke and role == "admin" and (policy is None or policy.reviewer_role == "owner_admin")
    ):
        return
    raise HTTPException(403, "Your workspace role does not permit this human decision.")


def revision(run, expected):
    if run.revision != expected:
        conflict(
            "run_revision_conflict", "The run changed. Refresh its saved revision before deciding."
        )


def approve_record(db, run, task, policy, actor):
    moment = db_now(db)
    prior = db.scalar(
        select(DispatchApproval).where(
            DispatchApproval.task_id == task.id,
            DispatchApproval.policy_id == policy.id,
            DispatchApproval.status.in_(("pending", "approved")),
        )
    )
    if prior:
        conflict("approval_already_active", "This task already has a pending or approved request.")
    approval = DispatchApproval(
        id=uuid4(),
        run_id=run.id,
        project_id=run.project_id,
        workspace_id=run.workspace_id,
        task_id=task.id,
        policy_id=policy.id,
        policy_version=policy.version,
        architecture_id=run.architecture_id,
        architecture_version=run.architecture_version,
        architecture_revision=run.architecture_revision,
        snapshot_hash=run.snapshot_hash,
        task_hash=task_hash(run, task),
        status="pending",
        revision=1,
        created_by=actor,
        created_at=moment,
        expires_at=moment + timedelta(seconds=policy.approval_ttl_seconds),
    )
    db.add(approval)
    event(
        db,
        run,
        "approval_requested",
        "exact_snapshot_dispatch_permission",
        actor=actor,
        task_id=task.id,
        approval_id=approval.id,
        policy_id=policy.id,
    )
    return approval


def cancel_run(db, run, actor, scheduler_policy):
    from orba.scheduler_service import invalidate_run

    invalidate_run(db, run, scheduler_policy)
    transition(db, run, "cancelled", actor, db_now(db), expected_revision=run.revision)


def mutate(
    engine, scheduler_policy, project_id, run_id, actor, session_id, operation, payload, target=None
):
    """No reply escapes before commit; exact own UUID replay precedes new-state checks."""
    from orba.scheduler_service import coordination, source_current

    request_hash = checksum(
        {
            "operation": operation,
            "project_id": str(project_id),
            "run_id": str(run_id) if run_id else None,
            "target": str(target) if target else None,
            "payload": payload.model_dump(mode="json"),
        }
    )
    with phase(engine) as db:
        coordination(db, scheduler_policy)
        project = lock_project(db, project_id, actor)
        run = get_run(db, project_id, run_id, lock=True) if run_id else None
        member = db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == project.workspace_id,
                WorkspaceMember.user_id == actor,
            )
        )
        check_session(db, session_id, actor)
        prior = db.scalar(
            select(HumanMutationReceipt).where(
                HumanMutationReceipt.project_id == project_id,
                HumanMutationReceipt.actor_id == actor,
                HumanMutationReceipt.client_request_id == payload.client_request_id,
            )
        )
        if prior:
            if prior.request_hash != request_hash or prior.run_id != run_id:
                conflict(
                    "human_idempotency_conflict",
                    "This request ID belongs to different human-control inputs.",
                )
            result = MutationRead.model_validate(prior.response).model_copy(
                update={"replayed": True}
            )
        else:
            if run:
                materialized(db, run)
                revision(run, payload.expected_revision)
            resource, version, final_approval = None, None, None
            final_contexts = []
            policy = current_policy(db, run, lock=True) if run else None
            role = member.role
            if operation in {"project_policy", "run_policy"}:
                require_role(member, {"owner"})
                if operation == "project_policy":
                    if payload.rules.task_ids:
                        raise HTTPException(
                            422, "Project policies cannot select task IDs from one run."
                        )
                    latest = (
                        db.scalar(
                            select(func.max(ApprovalPolicy.version)).where(
                                ApprovalPolicy.project_id == project_id,
                                ApprovalPolicy.run_id.is_(None),
                            )
                        )
                        or 0
                    )
                    if latest != payload.expected_policy_version:
                        conflict(
                            "policy_revision_conflict", "The project policy changed. Refresh it."
                        )
                else:
                    if run.status == "cancelled":
                        conflict("run_cancelled", "A cancelled run cannot receive another policy.")
                    ids = set(
                        db.scalars(
                            select(OrchestrationTask.id).where(OrchestrationTask.run_id == run.id)
                        )
                    )
                    if not set(payload.rules.task_ids) <= ids:
                        raise HTTPException(422, "Policy tasks must belong to this exact run.")
                    latest = (
                        db.scalar(
                            select(func.max(ApprovalPolicy.version)).where(
                                ApprovalPolicy.run_id == run.id
                            )
                        )
                        or 0
                    )
                    for old in db.scalars(
                        select(DispatchApproval).where(
                            DispatchApproval.run_id == run.id,
                            DispatchApproval.status.in_(("pending", "approved")),
                        )
                    ).all():
                        old_revision = old.revision
                        old.status, old.revision = "revoked", old.revision + 1
                        decision = ApprovalDecision(
                            id=uuid4(),
                            approval_id=old.id,
                            run_id=run.id,
                            project_id=project_id,
                            decision="revoke",
                            actor_id=actor,
                            actor_role=role,
                            justification="Explicit policy replacement",
                            expected_revision=old_revision,
                            created_at=db_now(db),
                        )
                        db.add(decision)
                        event(
                            db,
                            run,
                            "approval_revoked",
                            "policy_replaced",
                            actor=actor,
                            task_id=old.task_id,
                            approval_id=old.id,
                            decision_id=decision.id,
                            policy_id=old.policy_id,
                        )
                    withdraw(db, run, scheduler_policy, revoke_ack=True, reason="policy_replaced")
                version = latest + 1
                new_policy = ApprovalPolicy(
                    id=uuid4(),
                    workspace_id=project.workspace_id,
                    project_id=project_id,
                    run_id=run_id,
                    version=version,
                    rules=payload.rules.model_dump(mode="json"),
                    reviewer_role=payload.reviewer_role,
                    approval_ttl_seconds=payload.approval_ttl_seconds,
                    created_by=actor,
                    created_at=db_now(db),
                )
                db.add(new_policy)
                db.flush()
                resource = new_policy.id
                if run:
                    bind_policy(db, run, new_policy, actor)
            elif operation == "request_approval":
                if run.status == "cancelled":
                    conflict("run_cancelled", "This run is cancelled.")
                task = db.scalar(
                    select(OrchestrationTask).where(
                        OrchestrationTask.id == payload.task_id, OrchestrationTask.run_id == run.id
                    )
                )
                if not task:
                    raise HTTPException(404, "Task not found.")
                if not selected(policy, task):
                    conflict(
                        "approval_not_required",
                        "This task is not selected by the current dispatch policy.",
                    )
                expire_approvals(db, run)
                resource = approve_record(db, run, task, policy, actor).id
            elif operation == "decide_approval":
                source_current(db, run, allow_paused=True)
                reviewer(role, policy, revoke=payload.decision == "revoke")
                approval = db.scalar(
                    select(DispatchApproval)
                    .where(DispatchApproval.id == target, DispatchApproval.run_id == run.id)
                    .with_for_update()
                )
                if not approval:
                    raise HTTPException(404, "Approval not found.")
                task = db.get(OrchestrationTask, approval.task_id)
                if not policy or not binding_valid(run, task, policy, approval):
                    conflict(
                        "approval_source_changed",
                        "This request does not match the current task/policy binding.",
                    )
                if run.status == "cancelled" or approval.expires_at <= db_now(db):
                    conflict(
                        "approval_unavailable",
                        "This run or approval deadline no longer permits a decision.",
                    )
                if approval.revision != payload.expected_approval_revision:
                    conflict(
                        "approval_revision_conflict", "The approval request changed. Refresh it."
                    )
                if (payload.decision in {"approve", "reject"} and approval.status != "pending") or (
                    payload.decision == "revoke" and approval.status not in {"pending", "approved"}
                ):
                    conflict(
                        "approval_terminal", "This approval cannot make the requested transition."
                    )
                expected = approval.revision
                approval.status = {
                    "approve": "approved",
                    "reject": "rejected",
                    "revoke": "revoked",
                }[payload.decision]
                approval.revision += 1
                decision = ApprovalDecision(
                    id=uuid4(),
                    approval_id=approval.id,
                    run_id=run.id,
                    project_id=project_id,
                    decision=payload.decision,
                    actor_id=actor,
                    actor_role=role,
                    justification=payload.justification,
                    expected_revision=expected,
                    created_at=db_now(db),
                )
                db.add(decision)
                event(
                    db,
                    run,
                    {
                        "approve": "approval_granted",
                        "reject": "approval_rejected",
                        "revoke": "approval_revoked",
                    }[payload.decision],
                    "human_dispatch_decision",
                    actor=actor,
                    task_id=task.id,
                    approval_id=approval.id,
                    policy_id=policy.id,
                    decision_id=decision.id,
                )
                if payload.decision == "revoke":
                    withdraw(
                        db,
                        run,
                        scheduler_policy,
                        task_id=task.id,
                        revoke_ack=True,
                        reason="approval_revoked",
                    )
                final_approval, resource = approval, approval.id
            elif operation == "pause":
                set_state(
                    db,
                    run,
                    "pause_requested",
                    actor,
                    "human_pause_request",
                    payload.client_request_id,
                )
                withdraw(db, run, scheduler_policy)
                settle_pause(db, run)
            elif operation == "resume":
                if run.status != "paused" or open_cases(db, run):
                    conflict(
                        "run_not_resumable",
                        "Pause and resolve uncertain ownership before resuming.",
                    )
                source_current(db, run, allow_paused=True)
                for task in db.scalars(
                    select(OrchestrationTask).where(
                        OrchestrationTask.run_id == run.id,
                        OrchestrationTask.eligibility == "eligible",
                    )
                ):
                    context = admission_context(db, run, task)
                    final_contexts.append((task, context))
                    # Same checks as admission, except the intentional paused state.
                    p, approval, uncertain = context
                    if uncertain or (
                        selected(p, task)
                        and not (
                            binding_valid(run, task, p, approval)
                            and approval.expires_at > db_now(db)
                        )
                    ):
                        conflict(
                            "resume_approval_required",
                            "Required root-task approval is missing or expired.",
                        )
                set_state(
                    db,
                    run,
                    "awaiting_executor",
                    actor,
                    "human_resume_request",
                    payload.client_request_id,
                )
            elif operation == "cancel":
                cancel_run(db, run, actor, scheduler_policy)
            elif operation == "open_reconciliation":
                reviewer(role, policy)
                lease = db.scalar(
                    select(TaskLease).where(
                        TaskLease.id == payload.lease_id, TaskLease.run_id == run.id
                    )
                )
                if not lease or not lease.acknowledged_at:
                    conflict(
                        "no_uncertain_ownership",
                        "Choose an actual acknowledged lease from this run.",
                    )
                from orba.scheduler_service import ACTIVE, end_lease

                dispatch = db.get(TaskDispatch, lease.dispatch_id)
                if lease.state in ACTIVE:
                    end_lease(db, run, dispatch, lease, scheduler_policy, "revoked", payload.cause)
                case = reconcile_lease(db, run, dispatch, lease, payload.cause)
                if case.status != "open":
                    conflict(
                        "reconciliation_terminal",
                        "This ownership already has a terminal reconciliation decision.",
                    )
                report = ReconciliationDecision(
                    id=uuid4(),
                    case_id=case.id,
                    run_id=run.id,
                    project_id=project_id,
                    decision="keep_blocked",
                    actor_id=actor,
                    actor_role=role,
                    justification=payload.justification,
                    risk_acknowledged=False,
                    recovery_attempt=0,
                    expected_revision=case.revision,
                    created_at=db_now(db),
                )
                db.add(report)
                case.revision, case.updated_at = case.revision + 1, db_now(db)
                event(
                    db,
                    run,
                    "reconciliation_opened",
                    payload.cause,
                    actor=actor,
                    task_id=lease.task_id,
                    case_id=case.id,
                    lease_id=lease.id,
                    decision_id=report.id,
                )
                resource = case.id
            elif operation == "decide_reconciliation":
                reviewer(role, policy)
                case = db.scalar(
                    select(ReconciliationCase)
                    .where(ReconciliationCase.id == target, ReconciliationCase.run_id == run.id)
                    .with_for_update()
                )
                if not case:
                    raise HTTPException(404, "Reconciliation case not found.")
                if case.status != "open" or case.revision != payload.expected_case_revision:
                    conflict(
                        "reconciliation_revision_conflict",
                        "The case changed or already has a terminal decision.",
                    )
                if (case.lease_id, case.original_fence_epoch) != (
                    payload.previous_lease_id,
                    payload.previous_fence_epoch,
                ):
                    conflict(
                        "reconciliation_ownership_conflict",
                        "The decision does not identify this exact previous ownership.",
                    )
                lease = db.get(TaskLease, case.lease_id)
                dispatch = db.get(TaskDispatch, case.dispatch_id)
                attempt = db.scalar(
                    select(func.count())
                    .select_from(ReconciliationDecision)
                    .join(
                        ReconciliationCase, ReconciliationCase.id == ReconciliationDecision.case_id
                    )
                    .where(
                        ReconciliationCase.task_id == case.task_id,
                        ReconciliationDecision.decision == "authorize_redispatch",
                    )
                )
                if payload.decision == "authorize_redispatch":
                    if (
                        run.status == "cancelled"
                        or lease.state in {"claimed", "acknowledged"}
                        or db.scalar(
                            select(TaskLease.id)
                            .where(
                                TaskLease.task_id == case.task_id,
                                TaskLease.state.in_(("claimed", "acknowledged")),
                            )
                            .limit(1)
                        )
                    ):
                        conflict(
                            "unsafe_redispatch",
                            "Old ownership must be terminal and the run must not be cancelled.",
                        )
                    if (
                        attempt >= MAX_HUMAN_RECOVERIES
                        or dispatch.attempts >= scheduler_policy.max_attempts
                    ):
                        conflict(
                            "recovery_limit",
                            "The bounded recovery/claim attempt limit has been reached.",
                        )
                    source_current(db, run, allow_paused=True)
                    task = db.get(OrchestrationTask, case.task_id)
                    p, approval, _ = admission_context(db, run, task)
                    final_contexts.append((task, (p, approval, False)))
                    if selected(p, task) and not (
                        binding_valid(run, task, p, approval) and approval.expires_at > db_now(db)
                    ):
                        conflict(
                            "recovery_approval_required",
                            "This exact task requires a valid approval before recovery.",
                        )
                    if run.status == "awaiting_executor":
                        set_state(
                            db,
                            run,
                            "pause_requested",
                            actor,
                            "controlled_recovery_requires_separate_resume",
                        )
                        withdraw(db, run, scheduler_policy)
                    dispatch.state, dispatch.updated_at = "withdrawn", db_now(db)
                    case.status = "redispatch_authorized"
                    attempt += 1
                elif payload.decision == "cancel_remaining":
                    if run.status != "cancelled":
                        cancel_run(db, run, actor, scheduler_policy)
                    case.status = "cancelled"
                decision = ReconciliationDecision(
                    id=uuid4(),
                    case_id=case.id,
                    run_id=run.id,
                    project_id=project_id,
                    decision=payload.decision,
                    actor_id=actor,
                    actor_role=role,
                    justification=payload.justification,
                    risk_acknowledged=payload.risk_acknowledged,
                    recovery_attempt=attempt,
                    expected_revision=case.revision,
                    created_at=db_now(db),
                )
                case.revision, case.updated_at = case.revision + 1, db_now(db)
                db.add(decision)
                event(
                    db,
                    run,
                    "redispatch_authorized"
                    if payload.decision == "authorize_redispatch"
                    else "reconciliation_decided",
                    payload.decision,
                    actor=actor,
                    task_id=case.task_id,
                    case_id=case.id,
                    decision_id=decision.id,
                    lease_id=case.lease_id,
                    dispatch_id=case.dispatch_id,
                )
                settle_pause(db, run)
                resource = case.id
            else:
                raise ValueError("Unsupported internal human operation")
            result = MutationRead(
                request_id=payload.client_request_id,
                project_id=project_id,
                run_id=run_id,
                run_revision=run.revision if run else None,
                policy_version=version,
                operation=operation,
                resource_id=resource,
                replayed=False,
            )
            db.add(
                HumanMutationReceipt(
                    id=uuid4(),
                    run_id=run_id,
                    project_id=project_id,
                    actor_id=actor,
                    client_request_id=payload.client_request_id,
                    operation=operation,
                    request_hash=request_hash,
                    response=result.model_dump(mode="json"),
                    created_at=db_now(db),
                )
            )
            db.flush()
            moment = check_session(db, session_id, actor)
            if final_approval and final_approval.expires_at <= moment:
                conflict(
                    "approval_expired",
                    "The approval expired before decision publication. No decision was saved.",
                )
            for task, (p, approval, uncertain) in final_contexts:
                if uncertain or (
                    selected(p, task)
                    and not (
                        binding_valid(run, task, p, approval)
                        and approval.status == "approved"
                        and approval.expires_at > moment
                    )
                ):
                    conflict(
                        "approval_expired",
                        "Required approval was invalid at human-control publication. No change was saved.",
                    )
        if prior:
            check_session(db, session_id, actor)
    return result


def approval_read(db, row, moment):
    value = ApprovalRead.model_validate(
        {
            **{
                column.name: getattr(row, column.name)
                for column in DispatchApproval.__table__.columns
            },
            "effective_status": "expired"
            if row.status in {"pending", "approved"} and row.expires_at <= moment
            else row.status,
            "decisions": [
                ApprovalDecisionRead.model_validate(x, from_attributes=True)
                for x in db.scalars(
                    select(ApprovalDecision)
                    .where(ApprovalDecision.approval_id == row.id)
                    .order_by(ApprovalDecision.created_at, ApprovalDecision.id)
                )
            ],
        }
    )
    return value


def read_controls(db, run, actor, *, case_offset=0, case_limit=100):
    materialized(db, run)
    policy = current_policy(db, run)
    member = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == run.workspace_id, WorkspaceMember.user_id == actor
        )
    )
    role = member.role
    moment = db_now(db)
    approvals = [
        approval_read(db, row, moment)
        for row in db.scalars(
            select(DispatchApproval)
            .where(DispatchApproval.run_id == run.id)
            .order_by(
                DispatchApproval.status.in_(("pending", "approved")).desc(),
                DispatchApproval.created_at.desc(),
                DispatchApproval.id.desc(),
            )
            .limit(101)
        )
    ]
    cases = []
    for row in db.scalars(
        select(ReconciliationCase)
        .where(ReconciliationCase.run_id == run.id)
        .order_by(
            (ReconciliationCase.status == "open").desc(),
            ReconciliationCase.created_at.desc(),
            ReconciliationCase.id.desc(),
        )
        .offset(case_offset)
        .limit(case_limit + 1)
    ):
        lease = db.get(TaskLease, row.lease_id)
        task = db.get(OrchestrationTask, row.task_id)
        worker = db.get(WorkerIdentity, row.worker_id)
        cases.append(
            ReconciliationRead.model_validate(
                {
                    **{
                        column.name: getattr(row, column.name)
                        for column in ReconciliationCase.__table__.columns
                    },
                    "task_key": task.key,
                    "task_title": task.definition["title"],
                    "worker_name": worker.display_name,
                    "lease": lease_read(lease),
                    "decisions": [
                        ReconciliationDecisionRead.model_validate(x, from_attributes=True)
                        for x in db.scalars(
                            select(ReconciliationDecision)
                            .where(ReconciliationDecision.case_id == row.id)
                            .order_by(ReconciliationDecision.created_at, ReconciliationDecision.id)
                        )
                    ],
                }
            )
        )
    tasks = db.scalars(
        select(OrchestrationTask)
        .where(OrchestrationTask.run_id == run.id)
        .order_by(OrchestrationTask.display_order)
    ).all()
    can_review = role == "owner" or (
        role == "admin" and (policy is None or policy.reviewer_role == "owner_admin")
    )
    return HumanControlsRead(
        run_id=run.id,
        run_revision=run.revision,
        status=run.status,
        snapshot_hash=run.snapshot_hash,
        observed_at=moment,
        policy=PolicyRead.model_validate(policy, from_attributes=True) if policy else None,
        task_gates=[
            {
                "task_id": task.id,
                "task_hash": task_hash(run, task),
                "required": selected(policy, task),
                "reason": "Selected by the exact run policy"
                if selected(policy, task)
                else "No dispatch approval required by this run policy",
                "current_approval": next(
                    (
                        a
                        for a in approvals
                        if a.task_id == task.id
                        and policy
                        and a.policy_id == policy.id
                        and a.effective_status in {"pending", "approved"}
                    ),
                    None,
                ),
            }
            for task in tasks
        ],
        approvals=approvals[:100],
        reconciliations=cases[:case_limit],
        approval_history_more=len(approvals) > 100,
        reconciliation_history_more=len(cases) > case_limit,
        permissions={
            "configure_policy": role == "owner",
            "request_approval": role != "viewer",
            "decide_approval": can_review,
            "revoke_approval": role == "owner",
            "reconcile": can_review,
            "control_run": role != "viewer",
        },
    )


def recover_mutation(db, project_id, run_id, actor, request_id):
    authorized_project(db, project_id, actor)
    row = db.scalar(
        select(HumanMutationReceipt).where(
            HumanMutationReceipt.project_id == project_id,
            HumanMutationReceipt.run_id == run_id,
            HumanMutationReceipt.actor_id == actor,
            HumanMutationReceipt.client_request_id == request_id,
        )
    )
    if row is None:
        raise HTTPException(
            404, "No committed human decision was found for this account, run and request."
        )
    return MutationRead.model_validate(row.response).model_copy(update={"replayed": True})
