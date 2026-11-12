"""Trusted local delivery operations. No public worker-supplied success endpoint."""

import hashlib
import io
import json
import zipfile
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select

from orba.delivery_contract import DeliveryInput, content_hash
from orba.delivery_models import DeliveryArtifact, DeliveryAttempt, DeliveryEvent, DeliverySpec
from orba.models import User, WorkspaceMember
from orba.orchestration_models import OrchestrationTask
from orba.orchestration_service import conflict
from orba.pm_service import check_session
from orba.scheduler_models import TaskDispatch, TaskLease
from orba.scheduler_service import (
    authenticate,
    coordination,
    lock_run,
    publication_guard,
    source_current,
)
from orba.security import authorized_project, require_role
from orba.transactions import db_now, phase


def spec_for_task(db, task_id):
    return db.scalar(select(DeliverySpec).where(DeliverySpec.task_id == task_id))


def execution_observation(db, run_id):
    """False = no execution stage recorded; None = outcome not independently known."""
    attempts = db.scalars(select(DeliveryAttempt).where(DeliveryAttempt.run_id == run_id)).all()
    if any(
        row.qa and any(r.get("container_started") is True for r in row.qa.get("results", []))
        for row in attempts
    ):
        return True
    if attempts and db.scalar(
        select(DeliveryEvent.id)
        .join(DeliveryAttempt)
        .where(DeliveryAttempt.run_id == run_id, DeliveryEvent.kind == "qa_running")
        .limit(1)
    ):
        return None
    return False


def execution_context(db, run, task):
    spec = spec_for_task(db, task.id)
    reviewer = (
        db.scalar(
            select(WorkspaceMember)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(
                WorkspaceMember.workspace_id == run.workspace_id,
                WorkspaceMember.user_id == spec.actor_id,
                User.status == "active",
            )
            .with_for_update()
        )
        if spec
        else None
    )
    return spec, reviewer


def assert_execution(context, run, moment):
    spec, reviewer = context
    if (
        not spec
        or spec.source_hash != run.snapshot_hash
        or spec.run_id != run.id
        or content_hash(spec.contract) != spec.spec_hash
        or spec.expires_at <= moment
        or not reviewer
        or reviewer.role not in {"owner", "admin"}
    ):
        conflict(
            "delivery_authorization_invalid",
            "The exact delivery approval is absent, expired or no longer authorized.",
        )


def worker_can_target(db, worker, task):
    spec = spec_for_task(db, task.id)
    if worker.worker_type == "protocol_only":
        return spec is None
    return (
        worker.worker_type == "implementation_cli"
        and spec is not None
        and not db.scalar(select(DeliveryAttempt.id).where(DeliveryAttempt.spec_id == spec.id))
    )


def approve(engine, policy, project_id, run_id, actor, session_id, payload: DeliveryInput):
    from orba.delivery_contract import IMAGE
    from orba.implementation_agent import PROMPT_HASH

    with phase(engine) as db:
        coordination(db, policy)
        run = lock_run(db, run_id)
        authorized_project(db, project_id, actor)
        if run.project_id != project_id:
            raise HTTPException(404, "Run not found.")
        member = db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == run.workspace_id, WorkspaceMember.user_id == actor
            )
        )
        require_role(member, {"owner", "admin"})
        check_session(db, session_id, actor)
        prior = db.scalar(
            select(DeliverySpec).where(
                DeliverySpec.project_id == project_id,
                DeliverySpec.actor_id == actor,
                DeliverySpec.request_id == payload.request_id,
            )
        )
        if prior:
            if prior.request_hash != content_hash(payload.model_dump(mode="json")):
                conflict(
                    "delivery_idempotency_conflict",
                    "This request ID belongs to different delivery inputs.",
                )
            return read_spec(db, prior)
        if run.revision != payload.expected_revision or run.status != "awaiting_executor":
            conflict("delivery_run_changed", "Refresh the selected run before approving delivery.")
        source_current(db, run)
        task = db.get(OrchestrationTask, payload.task_id)
        if not task or task.run_id != run.id:
            raise HTTPException(404, "Task not found.")
        if task.eligibility != "eligible" or task.execution_status != "awaiting_executor":
            conflict(
                "delivery_task_ineligible",
                "Select an eligible root task that has not been cancelled.",
            )
        if spec_for_task(db, task.id) or db.scalar(
            select(TaskLease.id).where(TaskLease.task_id == task.id)
        ):
            conflict(
                "delivery_task_consumed",
                "This task already has delivery or ownership history. Inspect it; do not repeat work automatically.",
            )
        moment = db_now(db)
        ident = uuid4()
        contract = {
            "id": str(ident),
            "workspace_id": str(run.workspace_id),
            "project_id": str(project_id),
            "run_id": str(run.id),
            "task_id": str(task.id),
            "snapshot_hash": run.snapshot_hash,
            "architecture_id": str(run.architecture_id),
            "architecture_version": run.architecture_version,
            "architecture_revision": run.architecture_revision,
            "approved_run_revision": run.revision,
            "task": task.definition,
            "actor_id": str(actor),
            "approved_at": moment.isoformat(),
            "expires_at": (moment + timedelta(minutes=30)).isoformat(),
            "profile": payload.profile,
            "model": payload.model,
            "checks": [c.model_dump() for c in payload.checks],
            "prompt_version": "implementation-cli-v1",
            "prompt_hash": PROMPT_HASH,
            "image": IMAGE,
        }
        row = DeliverySpec(
            id=ident,
            task_id=task.id,
            run_id=run.id,
            project_id=project_id,
            workspace_id=run.workspace_id,
            actor_id=actor,
            request_id=payload.request_id,
            request_hash=content_hash(payload.model_dump(mode="json")),
            source_hash=run.snapshot_hash,
            spec_hash=content_hash(contract),
            contract=contract,
            created_at=moment,
            expires_at=moment + timedelta(minutes=30),
        )
        db.add(row)
        db.flush()
        result = read_spec(db, row)
        check_session(db, session_id, actor)
        return result


def read_spec(db, spec, download_days=30):
    attempt = db.scalar(select(DeliveryAttempt).where(DeliveryAttempt.spec_id == spec.id))
    artifact = (
        db.scalar(select(DeliveryArtifact).where(DeliveryArtifact.attempt_id == attempt.id))
        if attempt
        else None
    )
    return {
        "id": str(spec.id),
        "request_id": str(spec.request_id),
        "spec_hash": spec.spec_hash,
        "contract": spec.contract,
        "attempt": {
            "id": str(attempt.id),
            "state": attempt.state,
            "error_code": attempt.error_code,
            "provider": attempt.provider,
            "qa": attempt.qa,
            "events": [
                {"sequence": e.sequence, "kind": e.kind, "occurred_at": e.occurred_at.isoformat()}
                for e in db.scalars(
                    select(DeliveryEvent)
                    .where(DeliveryEvent.attempt_id == attempt.id)
                    .order_by(DeliveryEvent.sequence)
                )
            ],
            "artifact_id": str(artifact.id) if artifact else None,
            "artifact_sha256": artifact.sha256 if artifact else None,
            "artifact_download_expires_at": (
                artifact.created_at + timedelta(days=download_days)
            ).isoformat()
            if artifact
            else None,
            "artifact_download_available": bool(
                artifact and db_now(db) < artifact.created_at + timedelta(days=download_days)
            ),
        }
        if attempt
        else None,
    }


def owned(db, policy, token, lease_id):
    authenticate(db, token)
    coordination(db, policy)
    worker, credential = authenticate(db, token)
    lease = db.get(TaskLease, lease_id)
    if not lease or lease.worker_id != worker.id:
        raise HTTPException(404, "Lease not found.")
    run = lock_run(db, lease.run_id)
    task = db.get(OrchestrationTask, lease.task_id)
    dispatch = db.get(TaskDispatch, lease.dispatch_id)
    if (
        worker.worker_type != "implementation_cli"
        or run.status != "awaiting_executor"
        or lease.state != "acknowledged"
        or lease.credential_id != credential.id
        or dispatch.fence_epoch != lease.fence_epoch
        or lease.expires_at <= db_now(db)
    ):
        conflict("delivery_ownership_lost", "Current acknowledged execution ownership is required.")
    source_current(db, run)
    assert_execution(execution_context(db, run, task), run, db_now(db))
    return lease, run, task


def add_event(db, attempt, state):
    sequence = (
        db.scalar(
            select(func.count())
            .select_from(DeliveryEvent)
            .where(DeliveryEvent.attempt_id == attempt.id)
        )
        + 1
    )
    db.add(
        DeliveryEvent(attempt_id=attempt.id, sequence=sequence, kind=state, occurred_at=db_now(db))
    )
    attempt.state, attempt.updated_at = state, db_now(db)


def reserve(engine, policy, token, lease_id):
    """Commit one provider allowance before dispatch; restart never repeats it."""
    with phase(engine) as db:
        lease, run, task = owned(db, policy, token, lease_id)
        spec = spec_for_task(db, task.id)
        if (lease.max_expires_at - db_now(db)).total_seconds() < 100:
            conflict(
                "delivery_budget_insufficient",
                "The execution profile requires at least 100 seconds of hard lease budget remaining. No provider allowance was reserved.",
            )
        if db.scalar(select(DeliveryAttempt.id).where(DeliveryAttempt.spec_id == spec.id)):
            conflict(
                "delivery_already_attempted",
                "A provider allowance was already reserved. Inspect the durable attempt; do not repeat the call.",
            )
        attempt = DeliveryAttempt(
            id=uuid4(),
            spec_id=spec.id,
            task_id=task.id,
            run_id=run.id,
            project_id=run.project_id,
            lease_id=lease.id,
            worker_id=lease.worker_id,
            fence_epoch=lease.fence_epoch,
            state="provider_reserved",
        )
        db.add(attempt)
        db.flush()
        add_event(db, attempt, "provider_reserved")
        result = str(attempt.id), spec.contract
        publication_guard(
            db,
            token,
            run=run,
            capability=task.definition["category"],
            ownership_deadline=lease.expires_at,
            admission_task=task,
        )
        return result


def publish_step(
    engine, policy, token, lease_id, attempt_id, state, *, provider=None, qa=None, archive=None
):
    # Called by trusted local worker code only; never exposed as an HTTP write.
    with phase(engine) as db:
        lease, run, task = owned(db, policy, token, lease_id)
        attempt = db.get(DeliveryAttempt, attempt_id)
        allowed = {
            "provider_reserved": {"code_received"},
            "code_received": {"qa_running"},
            "qa_running": {"checks_passed", "checks_failed"},
        }
        if (
            not attempt
            or attempt.lease_id != lease.id
            or state not in allowed.get(attempt.state, set())
        ):
            conflict(
                "delivery_transition_conflict", "The saved attempt cannot accept this transition."
            )
        if provider is not None:
            attempt.provider = provider
        if qa is not None:
            attempt.qa = qa.model_dump(mode="json")
        if archive is not None:
            if qa is None or (state == "checks_passed") != qa.all_checks_passed:
                raise ValueError("Independent QA result must agree with artifact state.")
            db.add(
                DeliveryArtifact(
                    attempt_id=attempt.id, sha256=hashlib.sha256(archive).hexdigest(), body=archive
                )
            )
        add_event(db, attempt, state)
        publication_guard(
            db,
            token,
            run=run,
            capability=task.definition["category"],
            ownership_deadline=lease.expires_at,
            admission_task=task,
        )


def record_failure(engine, policy, attempt_id, error_code):
    # Recording a failure cannot grant ownership, publish code, or certify success.
    allowed = {
        "provider_failed",
        "provider_outcome_unknown",
        "provider_response_invalid",
        "sandbox_failed",
        "ownership_lost",
        "worker_interrupted",
    }
    with phase(engine) as db:
        coordination(db, policy)
        attempt = db.get(DeliveryAttempt, attempt_id)
        if attempt and attempt.state not in {
            "checks_passed",
            "checks_failed",
            "failed",
            "uncertain",
        }:
            lock_run(db, attempt.run_id)
            attempt.error_code = error_code if error_code in allowed else "worker_interrupted"
            add_event(
                db,
                attempt,
                "uncertain"
                if error_code
                in {"provider_outcome_unknown", "ownership_lost", "worker_interrupted"}
                else "failed",
            )


def make_archive(bundle, spec, attempt_id, report):
    output = io.BytesIO()
    files = bundle.files() | {
        "orba-manifest.json": json.dumps(
            {
                "spec_hash": content_hash(spec),
                "attempt_id": str(attempt_id),
                "source_snapshot": spec["snapshot_hash"],
                "approved_checks": spec["checks"],
                "model": spec["model"],
                "prompt_hash": spec["prompt_hash"],
                "qa": report.model_dump(mode="json"),
                "warning": "Untrusted generated code. Selected checks only; broader acceptance unassessed.",
            },
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
    }
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o100600 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, value.encode("utf-8"))
    return output.getvalue()
