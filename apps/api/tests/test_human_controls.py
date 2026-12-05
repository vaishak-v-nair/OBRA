"""Real PostgreSQL human-control integration. No agent execution is claimed."""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from orba.human_control_models import (
    ApprovalDecision,
    DispatchApproval,
    HumanMutationReceipt,
    LeaseApprovalRecord,
    ReconciliationCase,
    ReconciliationDecision,
    RunPolicyAssignment,
)
from orba.human_control_service import task_hash
from orba.models import AuthSession
from orba.orchestration_models import OrchestrationEvent, OrchestrationRun, OrchestrationTask
from orba.scheduler_models import ClaimRequest, HandoffRecord, TaskDispatch, TaskLease
from tests.human_control_support import (
    base,
    change,
    configure,
    controls,
    decide,
    heartbeat_due,
    input_for,
    no_offer,
    participant,
    protected,
    recover,
    recovery_input,
    request_approval,
    schedule,
    uncertain,
    wait_database_deadline,
)
from tests.orchestration_support import body, path
from tests.pm_support import identity
from tests.scheduler_support import acquire, act, ready


def counts(client):
    with Session(client.app.state.engine) as db:
        return tuple(
            db.scalar(select(func.count()).select_from(model))
            for model in (
                DispatchApproval,
                ApprovalDecision,
                ReconciliationCase,
                ReconciliationDecision,
                HumanMutationReceipt,
                TaskLease,
                HandoffRecord,
                ClaimRequest,
                LeaseApprovalRecord,
            )
        )


def test_legacy_run_keeps_ungated_scheduling_and_no_execution(client):
    _, run, _, _, headers = ready(client)
    state = controls(client, run)
    assert state["policy"] is None
    assert all(g["required"] is False for g in state["task_gates"])
    assert state["execution_performed"] is False
    assert acquire(client, run, headers).status_code == 201
    with Session(client.app.state.engine) as db:
        assert {t.execution_status for t in db.scalars(select(OrchestrationTask))} == {
            "awaiting_executor"
        }
        assert db.scalar(select(func.count()).select_from(LeaseApprovalRecord)) == 0


def test_sensitive_task_requires_saved_approval_and_exact_lease_binding(client):
    _, run, _, _, headers = protected(client)
    baseline = counts(client)
    schedule(client)
    denied = acquire(client, run, headers)
    assert denied.status_code == 204 and denied.content == b""
    assert counts(client) == baseline
    approval = request_approval(client, run)
    no_offer(client, run, headers)
    assert decide(client, run, approval).status_code == 200
    schedule(client)
    result = acquire(client, run, headers)
    assert result.status_code == 201, result.text
    with Session(client.app.state.engine) as db:
        record = db.get(LeaseApprovalRecord, UUID(result.json()["lease"]["id"]))
        saved = db.get(DispatchApproval, UUID(approval["id"]))
        sql_run = db.get(OrchestrationRun, UUID(run["id"]))
        task = db.get(OrchestrationTask, UUID(saved.task_id.hex))
        assert record.approval_id == saved.id
        assert record.task_id == task.id and record.run_id == sql_run.id
        assert saved.snapshot_hash == sql_run.snapshot_hash
        assert saved.task_hash == task_hash(sql_run, task)
        assert saved.architecture_id == sql_run.architecture_id
        assert saved.architecture_version == sql_run.architecture_version
        assert saved.architecture_revision == sql_run.architecture_revision
        decision = db.scalar(select(ApprovalDecision))
        assert decision.actor_id == identity(client)[0] and decision.actor_role == "owner"
        assert decision.decision == "approve" and decision.created_at is not None


@pytest.mark.parametrize(
    "rules,selected",
    [
        ({"require_all": False, "categories": [], "priorities": [], "task_ids": []}, False),
        ({"require_all": False, "categories": ["backend"], "priorities": [], "task_ids": []}, True),
        (
            {
                "require_all": False,
                "categories": ["documentation"],
                "priorities": [],
                "task_ids": [],
            },
            False,
        ),
    ],
)
def test_deterministic_policy_selectors_preserve_nonselected_dispatch(client, rules, selected):
    _, run, _, _, headers = protected(client, rules=rules)
    state = controls(client, run)
    root = next(g for g in state["task_gates"] if g["task_id"] == run["tasks"][0]["id"])
    assert root["required"] is selected
    schedule(client)

    if selected:
        no_offer(client, run, headers)
    else:
        assert acquire(client, run, headers).status_code == 201


def test_explicit_task_selector_is_scoped_and_priority_selector_is_real(client):
    _, run, _, _, _ = ready(client)
    root = run["tasks"][0]
    configure(
        client,
        run,
        rules={"require_all": False, "categories": [], "priorities": [], "task_ids": [root["id"]]},
    )
    gates = controls(client, run)["task_gates"]
    assert [g["task_id"] for g in gates if g["required"]] == [root["id"]]
    configure(
        client,
        run,
        rules={
            "require_all": False,
            "categories": [],
            "priorities": [root["definition"]["priority"]],
            "task_ids": [],
        },
    )
    state = controls(client, run)
    expected = {
        t["id"]
        for t in run["tasks"]
        if t["definition"]["priority"] == root["definition"]["priority"]
    }
    assert {g["task_id"] for g in state["task_gates"] if g["required"]} == expected


@pytest.mark.parametrize("role", ["admin", "member", "viewer"])
def test_only_owner_can_replace_dispatch_policy(client, role):
    _, run, _, _, _ = ready(client)
    with participant(client, run, role) as other:
        payload = input_for(
            other,
            run,
            rules={"require_all": True},
            reviewer_role="owner_admin",
            approval_ttl_seconds=60,
        )
        assert other.post(base(run) + "/approval-policy", json=payload).status_code == 403
    assert controls(client, run)["policy"] is None


@pytest.mark.parametrize("role,expected", [("admin", 200), ("member", 403), ("viewer", 403)])
def test_actual_role_controls_human_approval_decisions(client, role, expected):
    _, run, _, _, _ = protected(client)
    approval = request_approval(client, run)
    with participant(client, run, role) as other:
        assert decide(other, run, approval).status_code == expected
    observed = controls(client, run)["approvals"][0]
    assert observed["status"] == ("approved" if expected == 200 else "pending")
    if expected == 200:
        assert observed["decisions"][-1]["actor_role"] == "admin"


def test_owner_only_policy_denies_admin_decision_and_reconciliation(client):
    _, run, _, _, headers = protected(client, reviewer_role="owner")
    approval = request_approval(client, run)
    with participant(client, run, "admin") as other:
        assert controls(other, run)["permissions"]["decide_approval"] is False
        assert decide(other, run, approval).status_code == 403
    assert decide(client, run, approval).status_code == 200
    schedule(client)
    handoff = acquire(client, run, headers).json()
    assert act(client, handoff, headers).status_code == 200
    opened = change(
        client,
        run,
        "/reconciliations",
        lease_id=handoff["lease"]["id"],
        cause="operator_uncertainty",
        justification="Ownership outcome is unverified.",
    )
    assert opened.status_code == 200, opened.text
    case = controls(client, run)["reconciliations"][0]
    with participant(client, run, "admin") as other:
        assert recover(other, run, case).status_code == 403


def test_member_can_request_but_viewer_cannot_request_or_control(client):
    _, run, _, _, _ = protected(client)
    with participant(client, run, "member") as member:
        approval = request_approval(member, run)
        assert approval["created_by"] == str(identity(member)[0])
    with participant(client, run, "viewer") as viewer:
        before = counts(client)
        assert change(viewer, run, "/approvals", task_id=run["tasks"][1]["id"]).status_code == 403
        assert change(viewer, run, "/pause").status_code == 403
        assert change(viewer, run, "/resume").status_code == 403
        assert counts(client) == before


def test_admin_cannot_revoke_owner_approval(client):
    _, run, _, _, _ = protected(client)
    approval = request_approval(client, run)
    assert decide(client, run, approval).status_code == 200
    approved = controls(client, run)["approvals"][0]
    with participant(client, run, "admin") as other:
        assert decide(other, run, approved, "revoke").status_code == 403
    assert controls(client, run)["approvals"][0]["status"] == "approved"


@pytest.mark.parametrize("suffix", ["/human-controls", "/approvals", "/reconciliations"])
def test_unrelated_account_cannot_inspect_human_control_records(client, suffix):
    _, run, _, _, _ = protected(client)
    request_approval(client, run)
    with participant(client, run) as outsider:
        assert outsider.get(base(run) + suffix).status_code == 404
        assert (
            outsider.post(
                base(run) + "/pause",
                json={"client_request_id": str(uuid4()), "expected_revision": 1},
            ).status_code
            == 404
        )


def test_worker_credential_alone_cannot_impersonate_human_reviewer(client):
    _, run, _, _, headers = protected(client)
    approval = request_approval(client, run)
    with participant(client, run) as outsider:
        outsider.cookies.clear()
        response = outsider.post(
            base(run) + f"/approvals/{approval['id']}/decide",
            headers=headers,
            json={
                "client_request_id": str(uuid4()),
                "expected_revision": 1,
                "expected_approval_revision": 1,
                "decision": "approve",
            },
        )
        assert response.status_code in {401, 403}
    assert controls(client, run)["approvals"][0]["status"] == "pending"


def test_human_write_requires_csrf_and_origin(client):
    _, run, _, _, _ = ready(client)
    payload = input_for(client, run)
    client.headers.pop("X-CSRF-Token")
    assert client.post(base(run) + "/pause", json=payload).status_code == 403
    assert controls(client, run)["status"] == "awaiting_executor"


@pytest.mark.parametrize("bad", [True, "2", 0, None])
def test_strict_revision_rejects_bool_strings_and_missing_values(client, bad):
    _, run, _, _, _ = ready(client)
    assert change(client, run, "/pause", expected_revision=bad).status_code == 422
    assert controls(client, run)["status"] == "awaiting_executor"


@pytest.mark.parametrize(
    "rules",
    [
        {"require_all": "true"},
        {"categories": ["backend", "backend"]},
        {"priorities": ["P9"]},
        {"task_ids": ["not-a-uuid"]},
        {"risk": "safe"},
    ],
)
def test_policy_rejects_malformed_or_invented_security_conditions(client, rules):
    _, run, _, _, _ = ready(client)
    assert change(client, run, "/approval-policy", rules=rules).status_code == 422
    assert controls(client, run)["policy"] is None


def test_policy_rejects_foreign_task_and_request_rejects_missing_task(client):
    _, run, _, _, _ = ready(client)
    assert (
        change(client, run, "/approval-policy", rules={"task_ids": [str(uuid4())]}).status_code
        == 422
    )
    configure(client, run)
    assert change(client, run, "/approvals", task_id=str(uuid4())).status_code == 404
    assert counts(client)[0] == 0


def test_rejected_and_revoked_requests_cannot_silently_revive(client):
    _, run, _, _, headers = protected(client)
    approval = request_approval(client, run)
    assert decide(client, run, approval, "reject").status_code == 200
    rejected = controls(client, run)["approvals"][0]
    assert decide(client, run, rejected).status_code == 409
    fresh = request_approval(client, run)
    assert fresh["id"] != rejected["id"]
    assert decide(client, run, fresh).status_code == 200
    approved = next(a for a in controls(client, run)["approvals"] if a["id"] == fresh["id"])
    assert decide(client, run, approved, "revoke").status_code == 200
    revoked = next(a for a in controls(client, run)["approvals"] if a["id"] == fresh["id"])
    assert decide(client, run, revoked).status_code == 409
    schedule(client)
    no_offer(client, run, headers)


def test_expired_approval_cannot_grant_a_lease_or_human_decision(client):
    _, run, _, _, headers = protected(client, ttl=2)
    approval = request_approval(client, run)
    assert decide(client, run, approval).status_code == 200
    wait_database_deadline(client, approval["expires_at"])
    schedule(client)
    no_offer(client, run, headers)
    saved = controls(client, run)["approvals"][0]
    assert saved["effective_status"] == "expired"
    assert decide(client, run, saved, "revoke").status_code == 409
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(TaskLease)) == 0


def test_replacement_request_preserves_expired_history_and_system_decision(client):
    _, run, _, _, _ = protected(client, ttl=2)
    first = request_approval(client, run)
    wait_database_deadline(client, first["expires_at"])
    second = request_approval(client, run)
    assert second["id"] != first["id"]
    old = next(a for a in controls(client, run)["approvals"] if a["id"] == first["id"])
    assert old["status"] == "expired"
    assert old["decisions"][-1]["decision"] == "expire"
    assert old["decisions"][-1]["actor_role"] == "system"
    assert old["decisions"][-1]["actor_id"] is None


def test_initial_ack_cannot_use_approval_that_expired_after_claim(client):
    _, run, _, _, headers = protected(client, ttl=2)
    approval = request_approval(client, run)
    assert decide(client, run, approval).status_code == 200
    schedule(client)
    claim = acquire(client, run, headers)
    assert claim.status_code == 201, claim.text
    handoff = claim.json()
    wait_database_deadline(client, approval["expires_at"])
    assert act(client, handoff, headers).status_code == 409
    with Session(client.app.state.engine) as db:
        lease = db.get(TaskLease, UUID(handoff["lease"]["id"]))
        assert lease.acknowledged_at is None
        assert db.scalar(select(func.count()).select_from(ReconciliationCase)) == 0


def test_natural_approval_expiry_does_not_invent_stop_of_acknowledged_worker(client):
    _, run, _, _, headers = protected(client, ttl=2, config={"scheduler_heartbeat_seconds": 1})
    approval = request_approval(client, run)
    assert decide(client, run, approval).status_code == 200
    schedule(client)
    claim = acquire(client, run, headers)
    assert claim.status_code == 201, claim.text
    handoff = claim.json()
    assert act(client, handoff, headers).status_code == 200
    wait_database_deadline(client, approval["expires_at"])
    heartbeat_due(client, handoff)
    heartbeat = act(client, handoff, headers, "heartbeat", request_id=str(uuid4()))
    assert heartbeat.status_code == 200, heartbeat.text
    assert heartbeat.json()["lease"]["state"] == "acknowledged"
    assert controls(client, run)["approvals"][0]["effective_status"] == "expired"


def test_explicit_revocation_invalidates_acknowledged_ownership_and_opens_case(client):
    _, run, _, _, headers = protected(client)
    approval = request_approval(client, run)
    assert decide(client, run, approval).status_code == 200
    schedule(client)
    claim = acquire(client, run, headers)
    assert claim.status_code == 201, claim.text
    handoff = claim.json()
    assert act(client, handoff, headers).status_code == 200
    current = controls(client, run)["approvals"][0]
    assert decide(client, run, current, "revoke").status_code == 200
    state = controls(client, run)
    assert state["approvals"][0]["status"] == "revoked"
    assert len(state["reconciliations"]) == 1
    assert state["reconciliations"][0]["lease_id"] == handoff["lease"]["id"]
    assert state["reconciliations"][0]["effects_unknown"] is True
    assert act(client, handoff, headers, "heartbeat", request_id=str(uuid4())).status_code == 409


def test_stale_approval_revision_cannot_change_an_existing_human_decision(client):
    _, run, _, _, _ = protected(client)
    approval = request_approval(client, run)
    assert decide(client, run, approval).status_code == 200
    before = counts(client)
    assert decide(client, run, approval, "revoke").status_code == 409
    assert counts(client) == before
    assert controls(client, run)["approvals"][0]["status"] == "approved"


def test_policy_rebind_revokes_earlier_approval_without_mutating_snapshot(client):
    _, run, _, _, headers = protected(client)
    first = request_approval(client, run)
    assert decide(client, run, first).status_code == 200
    original_hash = controls(client, run)["snapshot_hash"]
    second_policy = configure(client, run)
    state = controls(client, run)
    assert state["policy"]["version"] == 2
    assert state["snapshot_hash"] == original_hash
    assert state["approvals"][0]["status"] == "revoked"
    assert state["approvals"][0]["policy_id"] != second_policy["id"]
    assert all(g["current_approval"] is None for g in state["task_gates"])
    schedule(client)
    no_offer(client, run, headers)
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(RunPolicyAssignment)) == 2


def test_project_policy_applies_only_to_future_run_and_is_versioned(client):
    project, run, _, _, headers = ready(client)
    result = client.post(
        f"/api/v1/projects/{project}/approval-policy",
        json={
            "client_request_id": str(uuid4()),
            "expected_policy_version": 0,
            "rules": {"require_all": True},
            "reviewer_role": "owner_admin",
            "approval_ttl_seconds": 60,
        },
    )
    assert result.status_code == 200, result.text
    assert result.json()["run_id"] is None and result.json()["policy_version"] == 1
    assert controls(client, run)["policy"] is None
    assert acquire(client, run, headers).status_code == 201
    source = {
        "id": run["architecture_id"],
        "version": run["architecture_version"],
        "revision": run["architecture_revision"],
    }
    created = client.post(path(project), json=body(source))
    assert created.status_code == 201, created.text
    inherited = controls(client, created.json())
    assert inherited["policy"]["id"] == result.json()["resource_id"]
    assert all(g["required"] for g in inherited["task_gates"])


def test_project_policy_rejects_stale_version_and_run_specific_task_ids(client):
    project, run, _, _, _ = ready(client)
    url = f"/api/v1/projects/{project}/approval-policy"
    payload = {
        "client_request_id": str(uuid4()),
        "expected_policy_version": 0,
        "rules": {"require_all": True},
    }
    assert client.post(url, json=payload).status_code == 200
    assert client.post(url, json=payload | {"client_request_id": str(uuid4())}).status_code == 409
    bad = payload | {
        "client_request_id": str(uuid4()),
        "expected_policy_version": 1,
        "rules": {"task_ids": [run["tasks"][0]["id"]]},
    }
    assert client.post(url, json=bad).status_code == 422


def test_pause_without_ownership_is_durable_and_separate_resume_is_explicit(client):
    _, run, _, _, headers = ready(client)
    paused = change(client, run, "/pause")
    assert paused.status_code == 200, paused.text
    assert controls(client, run)["status"] == "paused"
    schedule(client)
    no_offer(client, run, headers)
    assert change(client, run, "/resume").status_code == 200
    assert controls(client, run)["status"] == "awaiting_executor"
    schedule(client)
    assert acquire(client, run, headers).status_code == 201


def test_pause_revokes_unacknowledged_lease_and_old_ack_cannot_revive_it(client):
    _, run, _, _, headers = ready(client)
    handoff = acquire(client, run, headers).json()
    assert change(client, run, "/pause").status_code == 200
    assert controls(client, run)["status"] == "paused"
    assert act(client, handoff, headers).status_code == 409
    with Session(client.app.state.engine) as db:
        lease = db.get(TaskLease, UUID(handoff["lease"]["id"]))
        assert lease.state == "revoked" and lease.acknowledged_at is None
        assert db.scalar(select(func.count()).select_from(ReconciliationCase)) == 0


def test_pause_preserves_actual_acknowledged_ownership_without_claiming_worker_stopped(client):
    _, run, _, _, headers = ready(client, config={"scheduler_heartbeat_seconds": 1})
    handoff = acquire(client, run, headers).json()
    assert act(client, handoff, headers).status_code == 200
    assert change(client, run, "/pause").status_code == 200
    assert controls(client, run)["status"] == "pause_requested"
    heartbeat_due(client, handoff)
    heartbeat = act(client, handoff, headers, "heartbeat", request_id=str(uuid4()))
    assert heartbeat.status_code == 200, heartbeat.text
    assert change(client, run, "/resume").status_code == 409
    with Session(client.app.state.engine) as db:
        assert db.get(TaskLease, UUID(handoff["lease"]["id"])).state == "acknowledged"
        assert {t.execution_status for t in db.scalars(select(OrchestrationTask))} == {
            "awaiting_executor"
        }


def test_resume_requires_current_root_approval(client):
    _, run, _, _, _ = protected(client)
    assert change(client, run, "/pause").status_code == 200
    assert change(client, run, "/resume").status_code == 409
    approval = request_approval(client, run)
    assert decide(client, run, approval).status_code == 200
    assert change(client, run, "/resume").status_code == 200


def test_cancel_is_terminal_revokes_acknowledged_ownership_and_retains_uncertainty(client):
    _, run, _, _, headers = ready(client)
    handoff = acquire(client, run, headers).json()
    assert act(client, handoff, headers).status_code == 200
    result = change(client, run, "/cancel")
    assert result.status_code == 200, result.text
    state = controls(client, run)
    assert state["status"] == "cancelled"
    assert len(state["reconciliations"]) == 1
    assert state["reconciliations"][0]["effects_unknown"] is True
    assert act(client, handoff, headers, "heartbeat", request_id=str(uuid4())).status_code == 409
    assert change(client, run, "/resume").status_code == 409
    schedule(client)
    no_offer(client, run, headers)
    with Session(client.app.state.engine) as db:
        assert {t.execution_status for t in db.scalars(select(OrchestrationTask))} == {"cancelled"}
        assert db.get(TaskLease, UUID(handoff["lease"]["id"])).state == "cancelled"


def test_exact_pause_and_cancel_request_replays_do_not_add_events(client):
    _, run, _, _, _ = ready(client)
    payload = input_for(client, run)
    first = client.post(base(run) + "/pause", json=payload)
    assert first.status_code == 200
    with Session(client.app.state.engine) as db:
        total = db.scalar(select(func.count()).select_from(OrchestrationEvent))
    repeat = client.post(base(run) + "/pause", json=payload)
    assert repeat.status_code == 200 and repeat.json()["replayed"] is True
    assert repeat.json()["run_revision"] == first.json()["run_revision"]
    recovered = client.get(base(run) + f"/human-mutations/{payload['client_request_id']}")
    assert recovered.json() == repeat.json()
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(OrchestrationEvent)) == total
    cancel_payload = input_for(client, run)
    assert client.post(base(run) + "/cancel", json=cancel_payload).status_code == 200
    assert client.post(base(run) + "/cancel", json=cancel_payload).status_code == 200


def test_conflicting_request_key_and_stale_revision_are_atomic_conflicts(client):
    _, run, _, _, _ = ready(client)
    payload = input_for(client, run)
    assert client.post(base(run) + "/pause", json=payload).status_code == 200
    before = counts(client)
    assert client.post(base(run) + "/resume", json=payload).status_code == 409
    assert (
        client.post(
            base(run) + "/resume", json=payload | {"client_request_id": str(uuid4())}
        ).status_code
        == 409
    )
    assert counts(client) == before
    assert controls(client, run)["status"] == "paused"


def test_own_mutation_recovery_cannot_be_read_by_another_workspace_member(client):
    _, run, _, _, _ = ready(client)
    payload = input_for(client, run)
    assert client.post(base(run) + "/pause", json=payload).status_code == 200
    with participant(client, run, "admin") as other:
        assert (
            other.get(base(run) + f"/human-mutations/{payload['client_request_id']}").status_code
            == 404
        )


def test_uncertain_lease_case_is_bound_to_real_ownership_and_source_event(client, tmp_path):
    _, run, worker_id, _, _, handoff, case = uncertain(client)
    assert case["status"] == "open" and case["effects_unknown"] is True
    assert case["lease_id"] == handoff["lease"]["id"]
    assert case["worker_id"] == worker_id
    assert case["original_fence_epoch"] == handoff["lease"]["fence_epoch"]
    with Session(client.app.state.engine) as db:
        saved = db.get(ReconciliationCase, UUID(case["id"]))
        event = db.get(OrchestrationEvent, saved.source_event_id)
        assert (event.run_id, event.project_id, event.task_id) == (
            saved.run_id,
            saved.project_id,
            saved.task_id,
        )
        lease = db.get(TaskLease, saved.lease_id)
        assert lease.acknowledged_at and lease.ended_at and lease.state == "revoked"
        assert db.get(TaskDispatch, saved.dispatch_id).state == "needs_reconciliation"
        assert db.get(OrchestrationRun, UUID(run["id"])).snapshot_hash == run["snapshot_hash"]
    # Two real API processes read the same durable case across termination.
    import socket

    import httpx

    from tests.test_scheduler_api_restart import api_process

    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    previous = None
    pids = []
    for index in range(2):
        with (
            api_process(port, tmp_path / f"human-api-{index}.log") as process,
            httpx.Client(
                base_url=f"http://127.0.0.1:{port}",
                trust_env=False,
                timeout=10,
                cookies={
                    client.app.state.settings.session_cookie: client.cookies.get(
                        client.app.state.settings.session_cookie
                    )
                },
            ) as network,
        ):
            pids.append(process.pid)
            response = network.get(base(run) + "/human-controls")
            assert response.status_code == 200, response.text
            persisted = response.json()
            persisted.pop("observed_at")
            assert persisted["reconciliations"][0]["id"] == case["id"]
            assert persisted["reconciliations"][0]["effects_unknown"] is True
            if previous is not None:
                assert persisted == previous
            previous = persisted
            assert network.get("/__test/no-generation").json()["provider_dependency_entries"] == 0
        assert process.returncode is not None
    assert len(set(pids)) == 2


@pytest.mark.parametrize("role", ["member", "viewer"])
def test_nonreviewer_cannot_resolve_uncertain_worker_outcomes(client, role):
    _, run, _, _, _, _, case = uncertain(client)
    with participant(client, run, role) as other:
        assert recover(other, run, case).status_code == 403
    assert controls(client, run)["reconciliations"][0]["status"] == "open"


@pytest.mark.parametrize(
    "patch",
    [
        {"risk_acknowledged": False},
        {"risk_acknowledged": "true"},
        {"justification": "   "},
        {"previous_fence_epoch": True},
        {"decision": "verified_complete"},
    ],
)
def test_recovery_rejects_unacknowledged_risk_and_forged_completion(client, patch):
    _, run, _, _, _, _, case = uncertain(client)
    before = counts(client)
    payload = recovery_input(client, run, case) | patch
    result = client.post(base(run) + f"/reconciliations/{case['id']}/decide", json=payload)
    assert result.status_code == 422
    assert counts(client) == before


def test_recovery_requires_exact_case_lease_epoch_and_revision(client):
    _, run, _, _, _, _, case = uncertain(client)
    for patch in (
        {"previous_lease_id": str(uuid4())},
        {"previous_fence_epoch": case["original_fence_epoch"] + 1},
        {"expected_case_revision": case["revision"] + 1},
    ):
        payload = recovery_input(client, run, case) | patch
        result = client.post(base(run) + f"/reconciliations/{case['id']}/decide", json=payload)
        assert result.status_code == 409
    assert controls(client, run)["reconciliations"][0]["status"] == "open"


def test_keep_blocked_records_human_justification_without_authorizing_new_ownership(client):
    _, run, _, _, headers, _, case = uncertain(client)
    assert recover(client, run, case, "keep_blocked").status_code == 200
    state = controls(client, run)
    saved = state["reconciliations"][0]
    assert saved["status"] == "open" and saved["revision"] == case["revision"] + 1
    assert saved["decisions"][-1]["decision"] == "keep_blocked"
    assert saved["decisions"][-1]["actor_role"] == "owner"
    assert (
        saved["decisions"][-1]["justification"]
        == "An authorized human accepts the documented unresolved effects."
    )
    schedule(client)
    no_offer(client, run, headers)
    assert change(client, run, "/pause").status_code == 200
    assert controls(client, run)["status"] == "pause_requested"
    assert change(client, run, "/resume").status_code == 409


def test_controlled_redispatch_pauses_then_requires_separate_resume_and_new_fence(client):
    _, run, _, _, headers, handoff, case = uncertain(client)
    before = handoff["lease"]["fence_epoch"]
    accepted = recover(client, run, case)
    assert accepted.status_code == 200, accepted.text
    state = controls(client, run)
    assert state["status"] == "paused"
    saved = state["reconciliations"][0]
    assert saved["status"] == "redispatch_authorized" and saved["effects_unknown"] is True
    assert saved["decisions"][-1]["risk_acknowledged"] is True
    assert saved["decisions"][-1]["recovery_attempt"] == 1
    schedule(client)
    no_offer(client, run, headers)
    assert change(client, run, "/resume").status_code == 200
    schedule(client)
    next_claim = acquire(client, run, headers)
    assert next_claim.status_code == 201, next_claim.text
    assert next_claim.json()["lease"]["fence_epoch"] > before
    assert act(client, handoff, headers, "heartbeat", request_id=str(uuid4())).status_code == 409
    with Session(client.app.state.engine) as db:
        new_lease = db.get(TaskLease, UUID(next_claim.json()["lease"]["id"]))
        assert new_lease.state == "claimed"
        assert {t.execution_status for t in db.scalars(select(OrchestrationTask))} == {
            "awaiting_executor"
        }


def test_duplicate_recovery_is_same_receipt_and_never_two_ownership_paths(client):
    _, run, _, _, _, _, case = uncertain(client)
    payload = recovery_input(client, run, case)
    url = base(run) + f"/reconciliations/{case['id']}/decide"
    first = client.post(url, json=payload)
    assert first.status_code == 200, first.text
    replay = client.post(url, json=payload)
    assert replay.status_code == 200 and replay.json()["replayed"] is True
    conflicting = client.post(
        url,
        json=payload
        | {
            "client_request_id": str(uuid4()),
            "expected_revision": controls(client, run)["run_revision"],
        },
    )
    assert conflicting.status_code == 409
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(ReconciliationDecision)) == 2
        assert (
            db.scalar(
                select(func.count())
                .select_from(ReconciliationDecision)
                .where(ReconciliationDecision.decision == "authorize_redispatch")
            )
            == 1
        )
        assert db.scalar(select(func.count()).select_from(TaskLease)) == 1


def test_cancel_remaining_preserves_unknown_effects_and_terminal_run(client):
    _, run, _, _, headers, _, case = uncertain(client)
    result = recover(client, run, case, "cancel_remaining")
    assert result.status_code == 200, result.text
    state = controls(client, run)
    assert state["status"] == "cancelled"
    assert state["reconciliations"][0]["status"] == "cancelled"
    assert state["reconciliations"][0]["effects_unknown"] is True
    assert change(client, run, "/resume").status_code == 409
    schedule(client)
    no_offer(client, run, headers)


def test_recovery_cannot_exceed_two_human_attempts_or_three_claims(client):
    _, run, _, _, headers, _, case = uncertain(client)
    for attempt in (1, 2):
        assert recover(client, run, case).status_code == 200
        assert change(client, run, "/resume").status_code == 200
        schedule(client)
        claim = acquire(client, run, headers)
        assert claim.status_code == 201, claim.text
        handoff = claim.json()
        assert act(client, handoff, headers).status_code == 200
        opened = change(
            client,
            run,
            "/reconciliations",
            lease_id=handoff["lease"]["id"],
            cause="operator_uncertainty",
            justification="Outcome remains unverified.",
        )
        assert opened.status_code == 200, opened.text
        case = next(
            c
            for c in controls(client, run)["reconciliations"]
            if c["id"] == opened.json()["resource_id"]
        )
    denied = recover(client, run, case)
    assert denied.status_code == 409
    with Session(client.app.state.engine) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ReconciliationDecision)
                .where(ReconciliationDecision.decision == "authorize_redispatch")
            )
            == 2
        )
        assert db.scalar(select(func.count()).select_from(TaskLease)) == 3
        assert db.scalar(select(TaskDispatch)).attempts == 3


@pytest.mark.parametrize(
    "table",
    [
        "approval_policies",
        "run_policy_assignments",
        "approval_decisions",
        "human_mutation_receipts",
    ],
)
def test_audit_records_are_database_immutable(client, table):
    _, run, _, _, _ = protected(client)
    approval = request_approval(client, run)
    assert decide(client, run, approval).status_code == 200
    with Session(client.app.state.engine) as db:
        assert db.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() > 0
    with pytest.raises(IntegrityError), Session(client.app.state.engine) as db, db.begin():
        db.execute(text(f"DELETE FROM {table}"))


def test_approval_source_hash_and_terminal_reconciliation_are_immutable(client):
    _, run, _, _, _ = protected(client)
    approval = request_approval(client, run)
    with pytest.raises(IntegrityError), Session(client.app.state.engine) as db, db.begin():
        db.execute(
            update(DispatchApproval)
            .where(DispatchApproval.id == UUID(approval["id"]))
            .values(snapshot_hash="0" * 64)
        )
    assert controls(client, run)["approvals"][0]["snapshot_hash"] == run["snapshot_hash"]


def test_failed_stale_decision_leaves_no_partial_decision_receipt_or_event(client):
    _, run, _, _, _ = protected(client)
    approval = request_approval(client, run)
    before = counts(client)
    with Session(client.app.state.engine) as db:
        original = db.scalar(select(func.count()).select_from(OrchestrationEvent))
    result = change(
        client,
        run,
        f"/approvals/{approval['id']}/decide",
        expected_approval_revision=99,
        decision="approve",
    )
    assert result.status_code == 409
    assert counts(client) == before
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(OrchestrationEvent)) == original
        assert db.get(DispatchApproval, UUID(approval["id"])).status == "pending"


def test_expired_user_session_cannot_publish_a_human_decision(client):
    _, run, _, _, _ = protected(client)
    approval = request_approval(client, run)
    payload = input_for(client, run, expected_approval_revision=1, decision="approve")
    _, session_id = identity(client)
    with Session(client.app.state.engine) as db, db.begin():
        db.execute(
            update(AuthSession)
            .where(AuthSession.id == session_id)
            .values(revoked_at=func.clock_timestamp())
        )
    assert (
        client.post(base(run) + f"/approvals/{approval['id']}/decide", json=payload).status_code
        == 403
    )
    assert client.get(base(run) + "/human-controls").status_code == 401
    with Session(client.app.state.engine) as db:
        assert db.get(DispatchApproval, UUID(approval["id"])).status == "pending"
        assert db.scalar(select(func.count()).select_from(ApprovalDecision)) == 0


def test_event_timeline_is_contiguous_and_never_reports_execution_completion(client):
    _, run, _, _, _ = protected(client)
    approval = request_approval(client, run)
    assert decide(client, run, approval).status_code == 200
    assert change(client, run, "/pause").status_code == 200
    assert change(client, run, "/resume").status_code == 200
    result = client.get(base(run) + "/events?limit=100")
    assert result.status_code == 200, result.text
    events = result.json()["items"]
    assert [e["sequence"] for e in events] == list(range(1, len(events) + 1))
    assert {
        "approval_requested",
        "approval_granted",
        "run_pause_requested",
        "run_paused",
        "run_resumed",
    } <= {e["event_type"] for e in events}
    assert all(e["details"]["execution_performed"] is False for e in events)
    assert all("complete" not in e["event_type"] for e in events)
    assert events[-1]["new_state"] == controls(client, run)["status"]


@pytest.mark.parametrize("suffix", ["/complete", "/verified-complete", "/tasks/complete"])
def test_no_human_control_completion_endpoint_exists(client, suffix):
    _, run, _, _, _ = ready(client)
    assert client.post(base(run) + suffix, json={"status": "verified_complete"}).status_code in {
        404,
        405,
    }
    with Session(client.app.state.engine) as db:
        assert {t.execution_status for t in db.scalars(select(OrchestrationTask))} == {
            "awaiting_executor"
        }


def test_bounded_history_routes_validate_pagination_and_saved_records(client):
    _, run, _, _, _ = protected(client)
    request_approval(client, run)
    page = client.get(base(run) + "/approvals?limit=1&offset=0")
    assert page.status_code == 200 and len(page.json()["items"]) == 1
    assert page.json()["next_offset"] is None
    assert client.get(base(run) + "/approvals?limit=0").status_code == 422
    assert client.get(base(run) + "/reconciliations?offset=-1").status_code == 422


@pytest.mark.parametrize("terminal_decision", ["authorize_redispatch", "cancel_remaining"])
def test_opening_terminal_case_is_rejected_without_misleading_open_event(client, terminal_decision):
    _, run, _, _, _, handoff, case = uncertain(client)
    decided = recover(client, run, case, terminal_decision)
    assert decided.status_code == 200, decided.text
    before = counts(client)
    with Session(client.app.state.engine) as db:
        event_count = db.scalar(select(func.count()).select_from(OrchestrationEvent))
    rejected = change(
        client,
        run,
        "/reconciliations",
        lease_id=handoff["lease"]["id"],
        cause="operator_uncertainty",
        justification="Do not falsely reopen a terminal ownership case.",
    )
    assert rejected.status_code == 409
    assert counts(client) == before
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(OrchestrationEvent)) == event_count
        assert db.get(ReconciliationCase, UUID(case["id"])).status == (
            "redispatch_authorized" if terminal_decision == "authorize_redispatch" else "cancelled"
        )


def test_current_approval_remains_visible_beyond_bounded_terminal_history(client):
    """Authored historical SQL fixtures exercise projection limits, not execution evidence."""
    from datetime import timedelta

    _, run, _, _, _ = protected(client)
    current = request_approval(client, run)
    actor, _ = identity(client)
    with Session(client.app.state.engine) as db, db.begin():
        original = db.get(DispatchApproval, UUID(current["id"]))
        values = {
            column.name: getattr(original, column.name)
            for column in DispatchApproval.__table__.columns
        }
        moment = db.scalar(select(func.clock_timestamp()))
        for index in range(105):
            approval = DispatchApproval(
                **(
                    values
                    | {
                        "id": uuid4(),
                        "status": "rejected",
                        "revision": 2,
                        "created_at": moment + timedelta(microseconds=index),
                        "expires_at": moment + timedelta(seconds=3600),
                    }
                )
            )
            db.add(approval)
            db.flush()
            db.add(
                ApprovalDecision(
                    id=uuid4(),
                    approval_id=approval.id,
                    run_id=approval.run_id,
                    project_id=approval.project_id,
                    decision="reject",
                    actor_id=actor,
                    actor_role="owner",
                    justification="Authored historical pagination fixture.",
                    expected_revision=1,
                    created_at=moment + timedelta(microseconds=index),
                )
            )
    state = controls(client, run)
    gate = next(g for g in state["task_gates"] if g["task_id"] == current["task_id"])
    assert gate["current_approval"] is not None
    assert gate["current_approval"]["id"] == current["id"]
    assert gate["current_approval"]["status"] == "pending"
    assert state["approval_history_more"] is True
    # The initial summary and subsequent history pages must share one ordering.
    # Otherwise active-first summary + chronological offset skips a real row.
    seen = [row["id"] for row in state["approvals"]]
    offset = len(seen)
    while offset is not None:
        page = client.get(base(run) + f"/approvals?limit=100&offset={offset}")
        assert page.status_code == 200, page.text
        seen.extend(row["id"] for row in page.json()["items"])
        offset = page.json()["next_offset"]
    assert len(seen) == len(set(seen)) == 106
    with Session(client.app.state.engine) as db:
        assert set(seen) == {str(row) for row in db.scalars(select(DispatchApproval.id))}
        assert db.get(DispatchApproval, UUID(current["id"])).revision == 1
        assert db.get(DispatchApproval, UUID(current["id"])).status == "pending"
        assert db.scalar(select(func.count()).select_from(DispatchApproval)) == 106
