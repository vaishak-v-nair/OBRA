"""Unit validator inputs only; SQL/API real, browser/process attestations synthetic.

This module is never invoked by Gate B and is not live worker/browser evidence.
"""

from copy import deepcopy
from uuid import UUID, uuid4

from orba.scheduler_service import tick
from scripts.inspect_human_controls import inspect
from scripts.inspect_orchestration import inspect as inspect_source
from tests.orchestration_proof_support import assemble
from tests.orchestration_support import initialize, path
from tests.scheduler_support import acquire, act, worker
from tests.test_scheduler_recovery import FAST, until


def complete_input(client, *, extra_histories=False):
    client.app.state.settings = client.app.state.settings.model_copy(update=FAST)
    project, _, _, run = initialize(client)
    base = path(project, "/" + run["id"])
    foundation = assemble(run, inspect_source(UUID(run["id"])))

    def controls():
        response = client.get(base + "/human-controls")
        assert response.status_code == 200, response.text
        return response.json()

    def change(suffix, **fields):
        response = client.post(
            base + "/" + suffix,
            json={
                "client_request_id": str(uuid4()),
                "expected_revision": controls()["run_revision"],
                **fields,
            },
        )
        assert response.status_code == 200, response.text
        return response.json()

    task_id = next(task["id"] for task in run["tasks"] if task["key"] == run["graph"]["roots"][0])
    change(
        "approval-policy",
        rules={"require_all": False, "categories": [], "priorities": [], "task_ids": [task_id]},
        reviewer_role="owner_admin",
        approval_ttl_seconds=3600,
    )
    change("approvals", task_id=task_id)
    pending = controls()
    _, _, headers = worker(client, run)
    registered = client.get("/api/v1/workers/me", headers=headers).json()
    policy = client.app.state.settings.scheduler_policy()
    tick(client.app.state.engine, policy, uuid4())
    missing = acquire(client, run, headers)
    assert missing.status_code == 204
    approval = pending["approvals"][0]
    change(
        "approvals/" + approval["id"] + "/decide",
        decision="approve",
        expected_approval_revision=approval["revision"],
        justification="Explicit unit fixture approval",
    )
    approved = controls()
    tick(client.app.state.engine, policy, uuid4())
    acquired = acquire(client, run, headers)
    assert acquired.status_code == 201, acquired.text
    handoff = acquired.json()
    acknowledged = act(client, handoff, headers)
    assert acknowledged.status_code == 200, acknowledged.text
    ack = acknowledged.json()
    until(client, ack["lease"]["acknowledged_at"], offset=1.05)
    heartbeat_response = act(client, handoff, headers, "heartbeat", request_id=str(uuid4()))
    assert heartbeat_response.status_code == 200, heartbeat_response.text
    heartbeat = heartbeat_response.json()
    change("pause")
    paused = controls()
    assert paused["status"] == "pause_requested"
    until(client, heartbeat["lease"]["expires_at"])
    tick(client.app.state.engine, policy, uuid4())
    case = controls()["reconciliations"][0]
    unsafe = acquire(client, run, headers)
    assert unsafe.status_code == 204
    if extra_histories:
        # Real persisted multi-decision histories for ordering/set regressions.
        # These remain unit inputs, never Gate B or agent-execution evidence.
        current = controls()["approvals"][0]
        change(
            "approvals/" + current["id"] + "/decide",
            decision="revoke",
            expected_approval_revision=current["revision"],
            justification="Unit fixture preserves an earlier approval history",
        )
        change("approvals", task_id=task_id)
        replacement = controls()["approvals"][0]
        change(
            "approvals/" + replacement["id"] + "/decide",
            decision="approve",
            expected_approval_revision=replacement["revision"],
            justification="Unit fixture authorizes the exact same source again",
        )
        for _ in range(2):
            case = controls()["reconciliations"][0]
            change(
                "reconciliations/" + case["id"] + "/decide",
                expected_case_revision=case["revision"],
                previous_lease_id=case["lease_id"],
                previous_fence_epoch=case["original_fence_epoch"],
                decision="keep_blocked",
                justification="Unit fixture records continued uncertainty",
                risk_acknowledged=False,
            )
        case = controls()["reconciliations"][0]
    change(
        "reconciliations/" + case["id"] + "/decide",
        expected_case_revision=case["revision"],
        previous_lease_id=case["lease_id"],
        previous_fence_epoch=case["original_fence_epoch"],
        decision="authorize_redispatch",
        justification="Unit fixture accepts uncertain duplicate-effect risk",
        risk_acknowledged=True,
    )
    reconciled = controls()
    change("resume")
    resumed = controls()
    tick(client.app.state.engine, policy, uuid4())
    new_claim = acquire(client, run, headers)
    assert new_claim.status_code == 201, new_claim.text
    recovered = act(client, new_claim.json(), headers)
    assert recovered.status_code == 200, recovered.text
    stale = act(client, handoff, headers, "heartbeat", request_id=str(uuid4()))
    assert stale.status_code == 409
    cancel = client.post(
        base + "/cancel",
        json={"expected_revision": controls()["run_revision"], "client_request_id": str(uuid4())},
    )
    assert cancel.status_code == 200, cancel.text
    final = controls()
    cancelled = acquire(client, run, headers)
    assert cancelled.status_code in (204, 409)
    observed = client.get(base + "/scheduler").json()
    sql = inspect(UUID(run["id"]))
    rows = [
        {
            "receipt_id": str(uuid4()),
            "name": name,
            "argv": ["explicit-synthetic-unit-input-not-a-live-process"],
            "pid": index + 1,
            "exit_code": 0,
            "signal": None,
            "expected_termination": False,
            "started_at": "2026-01-01T00:00:00Z",
            "completed_at": "2026-01-01T00:00:01Z",
        }
        for index, name in enumerate(
            (
                "provision",
                "scheduler-start",
                "worker-claim",
                "worker-heartbeat",
                "scheduler-expiration",
                "scheduler-restart",
                "worker-recovery",
            )
        )
    ]
    return deepcopy(
        {
            "proof_version": 1,
            "stage": "stage05c-human-controls",
            "result": "PASS",
            "execution_class": "real_local_human_control_plane",
            "started_at": "2000-01-01T00:00:00Z",
            "completed_at": "2100-01-01T00:00:00Z",
            "foundation": foundation,
            "worker": registered,
            "protected_task_id": task_id,
            "pending_api": pending,
            "approved_api": approved,
            "pause_api": paused,
            "reconciled_api": reconciled,
            "resumed_api": resumed,
            "final_api": final,
            "reloaded_api": controls(),
            "acknowledged_api": ack,
            "heartbeat_api": heartbeat,
            "recovery_claim_api": recovered.json(),
            "final_scheduler": observed,
            "independent_sql": sql,
            "process_commands": rows,
            "missing_approval_status": missing.status_code,
            "unsafe_recovery_status": unsafe.status_code,
            "unauthorized_human_status": 404,
            "stale_epoch_status": stale.status_code,
            "foreign_worker_status": 404,
            "unauthorized_user_status": 404,
            "cancelled_claim_status": cancelled.status_code,
            "model_generation_requests": 0,
            "executed_tasks": 0,
            "browser_rendered": True,
            "reload_persisted": True,
            "protected_ui_hidden": True,
            "incomplete_proof_rejected": True,
        }
    )
