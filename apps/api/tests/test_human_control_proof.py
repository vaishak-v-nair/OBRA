"""Adversarial real-validator tests; fixture browser/process claims are unit inputs only."""

from copy import deepcopy

import pytest

from scripts.human_control_proof import HumanControlsProof, validate_proof
from scripts.verification import EvidenceError
from tests.human_proof_support import complete_input


@pytest.mark.parametrize("value", [{}, None, [], {"result": "PASS"}, {"proof_version": True}])
def test_human_proof_empty_or_forged_attestation_fails_closed(value):
    with pytest.raises(EvidenceError):
        validate_proof(value)


@pytest.mark.parametrize("field", list(HumanControlsProof.model_fields))
def test_human_proof_each_mandatory_field_is_required(field):
    with pytest.raises(EvidenceError):
        validate_proof({key: None for key in HumanControlsProof.model_fields if key != field})


def test_complete_real_sql_input_and_adversarial_human_proof(client):
    proof = complete_input(client)
    assert validate_proof(proof)["result"] == "PASS"
    changes = [
        lambda p: p["independent_sql"].update(approvals=[]),
        lambda p: p["independent_sql"].update(approval_decisions=[]),
        lambda p: p["independent_sql"].update(reconciliations=[]),
        lambda p: p["independent_sql"].update(recovery_decisions=[]),
        lambda p: p["independent_sql"].update(lease_approvals=[]),
        lambda p: p["independent_sql"].update(reviewer_memberships=[]),
        lambda p: p["independent_sql"].update(mutation_receipts=[]),
        lambda p: p["independent_sql"]["approvals"][0].update(id=None),
        lambda p: p["independent_sql"]["approvals"][0].update(task_id=p["worker"]["id"]),
        lambda p: p["independent_sql"]["approvals"][0].update(policy_version=True),
        lambda p: p["independent_sql"]["approvals"][0].update(snapshot_hash="0" * 64),
        lambda p: p["independent_sql"]["approvals"][0].update(task_hash="0" * 64),
        lambda p: p["independent_sql"]["approvals"][0].update(architecture_revision=99),
        lambda p: p["independent_sql"]["approval_decisions"][0].update(actor_role="member"),
        lambda p: p["independent_sql"]["approval_decisions"][0].update(actor_id=p["worker"]["id"]),
        lambda p: p["independent_sql"]["reconciliations"][0].update(effects_unknown=False),
        lambda p: p["independent_sql"]["reconciliations"][0].update(
            source_event_id=p["worker"]["id"]
        ),
        lambda p: p["independent_sql"]["reconciliations"][0].update(original_fence_epoch=True),
        lambda p: p["independent_sql"]["recovery_decisions"][0].update(risk_acknowledged=False),
        lambda p: p["independent_sql"]["recovery_decisions"][0].update(justification=" "),
        lambda p: p["independent_sql"]["recovery_decisions"][0].update(recovery_attempt=3),
        lambda p: p["independent_sql"]["lease_approvals"][0].update(fence_epoch=99),
        lambda p: p["independent_sql"]["scheduler"]["orchestration"].update(tasks=[]),
        lambda p: p["independent_sql"]["scheduler"]["orchestration"]["tasks"][0].update(
            execution_status="verified_complete"
        ),
        lambda p: p["independent_sql"]["scheduler"]["orchestration"]["events"][-1][
            "details"
        ].update(execution_performed=0),
        lambda p: p["independent_sql"]["mutation_receipts"][0]["response"].update(
            run_id=p["worker"]["id"]
        ),
        lambda p: p["independent_sql"]["mutation_receipts"][0]["response"].update(
            execution_performed=0
        ),
        lambda p: p["independent_sql"]["approvals"].append(
            deepcopy(p["independent_sql"]["approvals"][0])
        ),
        lambda p: p["pause_api"].update(status="paused"),
        lambda p: p["reconciled_api"].update(status="verified_complete"),
        lambda p: p.update(executed_tasks=True),
        lambda p: p.update(executed_tasks=1),
        lambda p: p.update(unauthorized_human_status=200),
        lambda p: p.update(reload_persisted=False),
        lambda p: p.update(proof_version=True),
    ]
    for mutate in changes:
        malformed = deepcopy(proof)
        mutate(malformed)
        with pytest.raises(EvidenceError):
            validate_proof(malformed)
