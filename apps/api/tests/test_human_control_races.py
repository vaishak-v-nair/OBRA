"""Actual PostgreSQL contention at human authorization boundaries; no fake clock."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from orba.human_control_models import ApprovalDecision, DispatchApproval, ReconciliationCase
from orba.models import Workspace
from orba.orchestration_models import OrchestrationRun
from orba.scheduler_models import ClaimRequest, HandoffRecord, TaskDispatch, TaskLease
from orba.scheduler_service import coordination, tick
from orba.transactions import db_now, phase
from tests.scheduler_support import acquire, act, ready
from tests.test_scheduler_credential_races import observed_block, wait_db


def base(run):
    return f"/api/v1/projects/{run['project_id']}/orchestration-runs/{run['id']}"


def saved(client, run):
    response = client.get(base(run))
    assert response.status_code == 200, response.text
    return response.json()


def human(client, run, suffix, **values):
    return client.post(
        base(run) + suffix,
        json={
            "client_request_id": str(uuid4()),
            "expected_revision": saved(client, run)["revision"],
            **values,
        },
    )


def sensitive(client, *, ttl=3600):
    _, run, _, _, headers = ready(client)
    task = run["tasks"][0]
    result = human(
        client, run, "/approval-policy", rules={"task_ids": [task["id"]]}, approval_ttl_seconds=ttl
    )
    assert result.status_code == 200, result.text
    result = human(client, run, "/approvals", task_id=task["id"])
    assert result.status_code == 200, result.text
    approval_id = result.json()["resource_id"]
    result = human(
        client,
        run,
        f"/approvals/{approval_id}/decide",
        expected_approval_revision=1,
        decision="approve",
    )
    assert result.status_code == 200, result.text
    tick(client.app.state.engine, client.app.state.settings.scheduler_policy(), uuid4())
    return run, headers, approval_id


def publication_sql(engine):
    with Session(engine) as db:
        return {
            "leases": db.scalar(select(func.count()).select_from(TaskLease)),
            "handoffs": db.scalar(select(func.count()).select_from(HandoffRecord)),
            "claim_receipts": db.scalar(select(func.count()).select_from(ClaimRequest)),
            "dispatches": [
                [str(x.id), x.state, x.attempts, x.fence_epoch]
                for x in db.scalars(select(TaskDispatch).order_by(TaskDispatch.id))
            ],
        }


def write_evidence(label, value):
    if directory := os.environ.get("ORBA_HUMAN_RACE_EVIDENCE_DIR"):
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        with (path / f"{label}.json").open("x", encoding="utf-8") as output:
            json.dump(value, output, indent=2)


@pytest.mark.parametrize("target", ["workspace", "approval", "task_fk"])
def test_approval_expiring_during_database_wait_never_publishes_ownership(client, target):
    run, headers, approval_id = sensitive(client, ttl=3)
    engine = client.app.state.engine
    before = publication_sql(engine)
    from orba.orchestration_models import OrchestrationTask

    model, ident = {
        "workspace": (Workspace, UUID(run["workspace_id"])),
        "approval": (DispatchApproval, UUID(approval_id)),
        "task_fk": (OrchestrationTask, UUID(run["tasks"][0]["id"])),
    }[target]
    with engine.connect() as holder, holder.begin():
        pid = holder.scalar(text("SELECT pg_backend_pid()"))
        holder.execute(select(model.id).where(model.id == ident).with_for_update())
        expires = holder.scalar(
            select(DispatchApproval.expires_at).where(DispatchApproval.id == UUID(approval_id))
        )
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as observer:
            # Enter the blocked request within the existing one-second lock
            # budget. Waiting before dispatch observes the real DB deadline;
            # neither the application timeout nor approval timestamps change.
            wait_db(observer, expires - timedelta(seconds=0.65))
            started = observer.scalar(text("SELECT clock_timestamp()"))
            assert started < expires
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(acquire, client, run, headers)
                try:
                    blocked = observed_block(observer, pid, future)
                    released = wait_db(observer, expires, future)
                finally:
                    holder.commit()
                response = future.result(timeout=10)
    after = publication_sql(engine)
    assert response.status_code == 409, response.text
    assert after == before
    assert after["leases"] == after["handoffs"] == after["claim_receipts"] == 0
    write_evidence(
        "approval-expiry-" + target,
        {
            "holder_pid": pid,
            "claim_pid": blocked["pid"],
            "wait_event": blocked["wait_event"],
            "started_at": started.isoformat(),
            "approval_expires_at": expires.isoformat(),
            "released_at": released.isoformat(),
            "response_status": response.status_code,
            "before_sql": before,
            "after_sql": after,
            "execution_performed": False,
        },
    )


@pytest.mark.parametrize("operation", ["revoke", "pause", "cancel"])
def test_committed_human_transition_wins_against_waiting_claim(client, operation):
    run, headers, approval_id = sensitive(client)
    engine = client.app.state.engine
    from orba.human_control_service import event, set_state

    with phase(engine) as holder:
        coordination(holder)
        pid = holder.scalar(text("SELECT pg_backend_pid()"))
        with (
            engine.connect().execution_options(isolation_level="AUTOCOMMIT") as observer,
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            future = pool.submit(acquire, client, run, headers)
            try:
                blocked = observed_block(observer, pid, future)
                row = holder.get(OrchestrationRun, UUID(run["id"]))
                actor = row.creator_id
                if operation == "revoke":
                    approval = holder.get(DispatchApproval, UUID(approval_id))
                    revision = approval.revision
                    approval.status, approval.revision = "revoked", revision + 1
                    decision = ApprovalDecision(
                        id=uuid4(),
                        approval_id=approval.id,
                        run_id=row.id,
                        project_id=row.project_id,
                        decision="revoke",
                        actor_id=actor,
                        actor_role="owner",
                        expected_revision=revision,
                        justification="Concurrent revocation regression",
                        created_at=db_now(holder),
                    )
                    holder.add(decision)
                    event(
                        holder,
                        row,
                        "approval_revoked",
                        "human_dispatch_decision",
                        actor=actor,
                        task_id=approval.task_id,
                        approval_id=approval.id,
                        policy_id=approval.policy_id,
                        decision_id=decision.id,
                    )
                elif operation == "pause":
                    set_state(holder, row, "pause_requested", actor, "human_pause_request")
                else:
                    from orba.human_control_service import cancel_run

                    cancel_run(holder, row, actor, client.app.state.settings.scheduler_policy())
            finally:
                holder.commit()
            response = future.result(timeout=10)
    assert response.status_code in {204, 409}, response.text
    after = publication_sql(engine)
    assert after["leases"] == after["handoffs"] == after["claim_receipts"] == 0
    write_evidence(
        operation + "-claim",
        {
            "holder_pid": pid,
            "claim_pid": blocked["pid"],
            "wait_event": blocked["wait_event"],
            "response_status": response.status_code,
            "sql": after,
            "execution_performed": False,
        },
    )


def test_simultaneous_resume_and_cancel_cannot_reopen_cancelled_run(client):
    run, _, _ = sensitive(client)
    assert human(client, run, "/pause").status_code == 200
    revision = saved(client, run)["revision"]
    from threading import Barrier

    barrier = Barrier(2)

    def submit(suffix):
        barrier.wait(timeout=5)
        return client.post(
            base(run) + suffix,
            json={"client_request_id": str(uuid4()), "expected_revision": revision},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(submit, "/resume"), pool.submit(submit, "/cancel")
        responses = [first.result(timeout=10), second.result(timeout=10)]
    assert sorted(x.status_code for x in responses) == [200, 409]
    # If resume linearized first, cancellation's stale revision was rejected;
    # cancel the observed revision explicitly. A successful cancellation is terminal.
    if saved(client, run)["status"] != "cancelled":
        assert human(client, run, "/cancel").status_code == 200
    assert human(client, run, "/resume").status_code == 409
    assert saved(client, run)["status"] == "cancelled"
    write_evidence(
        "human-resume-cancel",
        {
            "statuses": [x.status_code for x in responses],
            "run_id": run["id"],
            "final_status": saved(client, run)["status"],
            "sql": publication_sql(client.app.state.engine),
            "execution_performed": False,
        },
    )


def test_duplicate_recovery_race_and_stale_worker_cannot_change_new_owner(client):
    run, headers, _ = sensitive(client)
    first = acquire(client, run, headers).json()
    assert act(client, first, headers).status_code == 200
    result = human(
        client,
        run,
        "/reconciliations",
        lease_id=first["lease"]["id"],
        cause="operator_uncertainty",
        justification="Control-plane test cannot establish side effects",
    )
    assert result.status_code == 200, result.text
    controls = client.get(base(run) + "/human-controls").json()
    case = controls["reconciliations"][0]
    revision = saved(client, run)["revision"]
    from threading import Barrier

    barrier = Barrier(2)

    def decide():
        barrier.wait(timeout=5)
        return client.post(
            base(run) + f"/reconciliations/{case['id']}/decide",
            json={
                "client_request_id": str(uuid4()),
                "expected_revision": revision,
                "expected_case_revision": case["revision"],
                "previous_lease_id": case["lease_id"],
                "previous_fence_epoch": case["original_fence_epoch"],
                "decision": "authorize_redispatch",
                "justification": "Explicit test operator accepts possible duplicate effects",
                "risk_acknowledged": True,
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(decide), pool.submit(decide)
        responses = [a.result(timeout=10), b.result(timeout=10)]
    assert sorted(x.status_code for x in responses) == [200, 409]
    assert saved(client, run)["status"] == "paused"
    assert human(client, run, "/resume").status_code == 200
    tick(client.app.state.engine, client.app.state.settings.scheduler_policy(), uuid4())
    second = acquire(client, run, headers).json()
    assert second["lease"]["fence_epoch"] > first["lease"]["fence_epoch"]
    barrier = Barrier(2)

    def stale():
        barrier.wait(timeout=5)
        return act(client, first, headers, action="heartbeat", request_id=str(uuid4()))

    def acknowledge():
        barrier.wait(timeout=5)
        return act(client, second, headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(stale), pool.submit(acknowledge)
        stale_response, acknowledgment_response = a.result(timeout=10), b.result(timeout=10)
        assert stale_response.status_code == 409
        assert acknowledgment_response.status_code == 200
    with Session(client.app.state.engine) as db:
        assert db.get(TaskLease, UUID(second["lease"]["id"])).state == "acknowledged"
        assert db.get(ReconciliationCase, UUID(case["id"])).status == "redispatch_authorized"
        from orba.human_control_models import ReconciliationDecision

        decisions = db.scalar(
            select(func.count())
            .select_from(ReconciliationDecision)
            .where(ReconciliationDecision.decision == "authorize_redispatch")
        )
        assert decisions == 1
        write_evidence(
            "human-recovery-stale",
            {
                "statuses": [x.status_code for x in responses],
                "run_id": run["id"],
                "case_id": case["id"],
                "old_lease_id": first["lease"]["id"],
                "new_lease_id": second["lease"]["id"],
                "old_epoch": first["lease"]["fence_epoch"],
                "new_epoch": second["lease"]["fence_epoch"],
                "new_state": db.get(TaskLease, UUID(second["lease"]["id"])).state,
                "recovery_decisions": decisions,
                "stale_status": stale_response.status_code,
                "ack_status": acknowledgment_response.status_code,
                "execution_performed": False,
            },
        )
