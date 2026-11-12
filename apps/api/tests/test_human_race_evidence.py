"""Clearly synthetic adversarial inputs for the actual race-artifact validator."""

import json
from copy import deepcopy
from uuid import uuid4

import pytest

from scripts.human_race_evidence import HUMAN_RACE_FILES, validate_races
from scripts.verification import EvidenceError


def test_typed_race_contract_accepts_complete_inputs_and_rejects_corruption(tmp_path):
    sql = {
        "leases": 0,
        "handoffs": 0,
        "claim_receipts": 0,
        "dispatches": [[str(uuid4()), "queued", 0, 0]],
    }
    rows = {}
    for name in HUMAN_RACE_FILES:
        if name.startswith("approval-expiry-"):
            row = {
                "holder_pid": 10,
                "claim_pid": 11,
                "wait_event": "transactionid",
                "started_at": "2026-01-01T00:00:00Z",
                "approval_expires_at": "2026-01-01T00:00:01Z",
                "released_at": "2026-01-01T00:00:02Z",
                "response_status": 409,
                "before_sql": sql,
                "after_sql": sql,
                "execution_performed": False,
            }
        elif name == "human-resume-cancel.json":
            row = {
                "statuses": [409, 200],
                "run_id": str(uuid4()),
                "final_status": "cancelled",
                "sql": sql,
                "execution_performed": False,
            }
        elif name == "human-recovery-stale.json":
            row = {
                "statuses": [200, 409],
                "run_id": str(uuid4()),
                "case_id": str(uuid4()),
                "old_lease_id": str(uuid4()),
                "new_lease_id": str(uuid4()),
                "old_epoch": 1,
                "new_epoch": 3,
                "new_state": "acknowledged",
                "recovery_decisions": 1,
                "stale_status": 409,
                "ack_status": 200,
                "execution_performed": False,
            }
        else:
            row = {
                "holder_pid": 10,
                "claim_pid": 11,
                "wait_event": "transactionid",
                "response_status": 204,
                "sql": sql,
                "execution_performed": False,
            }
        rows[name] = deepcopy(row)

    def write(values):
        for name, value in values.items():
            (tmp_path / name).write_text(json.dumps(value), encoding="utf-8")

    write(rows)
    assert len(validate_races(tmp_path)) == 8
    changes = [
        ("approval-expiry-workspace.json", lambda x: x.pop("claim_pid")),
        ("approval-expiry-workspace.json", lambda x: x.update(claim_pid=True)),
        ("approval-expiry-workspace.json", lambda x: x.update(claim_pid=x["holder_pid"])),
        ("approval-expiry-workspace.json", lambda x: x.update(released_at=x["started_at"])),
        ("approval-expiry-workspace.json", lambda x: x["after_sql"].update(leases=1)),
        ("approval-expiry-workspace.json", lambda x: x["before_sql"].update(claim_receipts=True)),
        ("revoke-claim.json", lambda x: x.update(response_status=201)),
        ("pause-claim.json", lambda x: x.update(execution_performed=0)),
        ("cancel-claim.json", lambda x: x.update(sql=None)),
        ("human-resume-cancel.json", lambda x: x.update(statuses=[200, 200])),
        ("human-resume-cancel.json", lambda x: x.update(final_status="awaiting_executor")),
        ("human-recovery-stale.json", lambda x: x.update(new_epoch=x["old_epoch"])),
        ("human-recovery-stale.json", lambda x: x.update(new_state="verified_complete")),
        ("human-recovery-stale.json", lambda x: x.update(recovery_decisions=2)),
        ("human-recovery-stale.json", lambda x: x.update(old_lease_id=None)),
    ]
    for name, mutate in changes:
        broken = deepcopy(rows)
        mutate(broken[name])
        write(broken)
        with pytest.raises(EvidenceError):
            validate_races(tmp_path)
    write(rows)
    (tmp_path / HUMAN_RACE_FILES[0]).unlink()
    with pytest.raises(EvidenceError):
        validate_races(tmp_path)
