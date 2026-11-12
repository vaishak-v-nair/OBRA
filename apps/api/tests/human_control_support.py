"""Human-authored setup with real cookies/API/PostgreSQL; no execution doubles."""

from contextlib import contextmanager
from time import monotonic
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orba.models import WorkspaceMember
from orba.scheduler_service import tick
from tests.conftest import register
from tests.pm_support import identity
from tests.scheduler_support import acquire, act, ready


def base(run):
    return f"/api/v1/projects/{run['project_id']}/orchestration-runs/{run['id']}"


def controls(client, run):
    result = client.get(base(run) + "/human-controls")
    assert result.status_code == 200, result.text
    return result.json()


def input_for(client, run, **values):
    return {
        "client_request_id": str(uuid4()),
        "expected_revision": controls(client, run)["run_revision"],
        **values,
    }


def change(client, run, suffix, **values):
    return client.post(base(run) + suffix, json=input_for(client, run, **values))


def configure(client, run, *, rules=None, reviewer_role="owner_admin", ttl=3600):
    result = change(
        client,
        run,
        "/approval-policy",
        rules=rules or {"require_all": True, "categories": [], "priorities": [], "task_ids": []},
        reviewer_role=reviewer_role,
        approval_ttl_seconds=ttl,
    )
    assert result.status_code == 200, result.text
    return controls(client, run)["policy"]


def request_approval(client, run, task_id=None):
    result = change(client, run, "/approvals", task_id=task_id or run["tasks"][0]["id"])
    assert result.status_code == 200, result.text
    return next(
        a for a in controls(client, run)["approvals"] if a["id"] == result.json()["resource_id"]
    )


def decide(client, run, approval, decision="approve"):
    return change(
        client,
        run,
        f"/approvals/{approval['id']}/decide",
        expected_approval_revision=approval["revision"],
        decision=decision,
        justification="Human dispatch permission for this exact test snapshot.",
    )


def protected(client, *, rules=None, reviewer_role="owner_admin", ttl=3600, config=None):
    project, run, worker_id, token, headers = ready(client, config=config)
    configure(client, run, rules=rules, reviewer_role=reviewer_role, ttl=ttl)
    return project, run, worker_id, token, headers


def schedule(client):
    tick(client.app.state.engine, client.app.state.settings.scheduler_policy(), uuid4())


def no_offer(client, run, headers):
    """Stage05B no-work response is204; prove it cannot publish ownership."""
    from orba.human_control_models import LeaseApprovalRecord
    from orba.scheduler_models import (
        ClaimRequest,
        HandoffRecord,
        LeaseHeartbeat,
        TaskDispatch,
        TaskLease,
    )

    def saved():
        with Session(client.app.state.engine) as db:
            records = tuple(
                db.scalar(select(func.count()).select_from(model))
                for model in (
                    TaskLease,
                    HandoffRecord,
                    ClaimRequest,
                    LeaseApprovalRecord,
                    LeaseHeartbeat,
                )
            )
            dispatches = tuple(
                (row.id, row.attempts, row.fence_epoch, row.state)
                for row in db.scalars(
                    select(TaskDispatch)
                    .where(TaskDispatch.run_id == UUID(run["id"]))
                    .order_by(TaskDispatch.id)
                )
            )
            return records, dispatches

    before = saved()
    result = acquire(client, run, headers)
    assert result.status_code == 204, result.text
    assert result.content == b""
    assert saved() == before


def heartbeat_due(client, handoff):
    from datetime import timedelta

    from orba.scheduler_models import TaskLease

    with Session(client.app.state.engine) as db:
        lease = db.get(TaskLease, UUID(handoff["lease"]["id"]))
        deadline = (lease.last_heartbeat_at or lease.acknowledged_at) + timedelta(
            seconds=client.app.state.settings.scheduler_policy().heartbeat_seconds
        )
    wait_database_deadline(client, deadline.isoformat())


@contextmanager
def participant(client, run, role=None):
    """Real separately registered account; membership is explicitly authored test data."""
    with TestClient(client.app) as other:
        register(other, f"human-control-{uuid4()}@example.com")
        actor, _ = identity(other)
        if role is not None:
            with Session(client.app.state.engine) as db, db.begin():
                db.add(
                    WorkspaceMember(
                        workspace_id=UUID(run["workspace_id"]),
                        user_id=actor,
                        role=role,
                    )
                )
        other.workspace_id = run["workspace_id"]
        yield other


def uncertain(client):
    project, run, worker_id, token, headers = ready(client)
    claim = acquire(client, run, headers)
    assert claim.status_code == 201, claim.text
    handoff = claim.json()
    ack = act(client, handoff, headers)
    assert ack.status_code == 200, ack.text
    result = change(
        client,
        run,
        "/reconciliations",
        lease_id=handoff["lease"]["id"],
        cause="operator_uncertainty",
        justification="Control-plane receipt does not establish external outcomes.",
    )
    assert result.status_code == 200, result.text
    case = next(
        c
        for c in controls(client, run)["reconciliations"]
        if c["id"] == result.json()["resource_id"]
    )
    return project, run, worker_id, token, headers, handoff, case


def recovery_input(client, run, case, decision="authorize_redispatch", **values):
    return input_for(
        client,
        run,
        expected_case_revision=case["revision"],
        previous_lease_id=case["lease_id"],
        previous_fence_epoch=case["original_fence_epoch"],
        decision=decision,
        justification="An authorized human accepts the documented unresolved effects.",
        risk_acknowledged=decision == "authorize_redispatch",
        **values,
    )


def recover(client, run, case, decision="authorize_redispatch"):
    return client.post(
        base(run) + f"/reconciliations/{case['id']}/decide",
        json=recovery_input(client, run, case, decision),
    )


def wait_database_deadline(client, deadline, *, bound=5):
    """Wait for the actual PostgreSQL wall-clock predicate, never alter an audit row."""
    from datetime import datetime
    from threading import Event

    deadline = datetime.fromisoformat(deadline)
    end = monotonic() + bound
    while monotonic() < end:
        with Session(client.app.state.engine) as db:
            if db.scalar(select(func.clock_timestamp())) >= deadline:
                return
        Event().wait(0.02)
    raise AssertionError("PostgreSQL did not reach the bounded recorded deadline")
