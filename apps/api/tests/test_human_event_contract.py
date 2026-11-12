"""Pure adversarial tests of the production ledger validator, not execution proof."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from orba.human_control_schemas import HumanEventDetails
from orba.scheduler_schemas import validate_control_event

REQUIRED = {
    "approval_policy_bound": ("policy_id",),
    "approval_requested": ("policy_id", "approval_id"),
    "approval_granted": ("policy_id", "approval_id", "decision_id"),
    "approval_rejected": ("policy_id", "approval_id", "decision_id"),
    "approval_revoked": ("policy_id", "approval_id", "decision_id"),
    "approval_expired": ("policy_id", "approval_id", "decision_id"),
    "reconciliation_opened": ("case_id", "lease_id"),
    "reconciliation_decided": ("case_id", "decision_id", "lease_id", "dispatch_id"),
    "redispatch_authorized": ("case_id", "decision_id", "lease_id", "dispatch_id"),
    "recovery_blocked": ("case_id", "lease_id", "dispatch_id"),
}
TRANSITIONS = {
    "run_pause_requested": ("awaiting_executor", "pause_requested"),
    "run_paused": ("pause_requested", "paused"),
    "run_resumed": ("paused", "awaiting_executor"),
}


def event(kind):
    refs = {name: uuid4() for name in REQUIRED.get(kind, ())}
    previous, new = TRANSITIONS.get(kind, ("awaiting_executor", "awaiting_executor"))
    system = kind == "approval_expired"
    return SimpleNamespace(
        event_type=kind,
        actor_type="system" if system else "user",
        actor_id=None if system else uuid4(),
        task_id=uuid4() if kind in REQUIRED and kind != "approval_policy_bound" else None,
        previous_state=previous,
        new_state=new,
        details=HumanEventDetails(reason="actual_scoped_transition", **refs).model_dump(
            mode="json"
        ),
    )


@pytest.mark.parametrize("kind", list(REQUIRED) + list(TRANSITIONS))
def test_complete_human_events_satisfy_actual_ledger_contract(kind):
    assert validate_control_event(event(kind)) is True


@pytest.mark.parametrize(
    "kind,ref", [(kind, ref) for kind, refs in REQUIRED.items() for ref in refs]
)
@pytest.mark.parametrize("bad", [None, "", "not-a-uuid", True, 0])
def test_missing_malformed_or_coercible_human_reference_is_rejected(kind, ref, bad):
    record = event(kind)
    record.details[ref] = bad
    assert validate_control_event(record) is False


@pytest.mark.parametrize(
    "kind,ref", [(kind, ref) for kind, refs in REQUIRED.items() for ref in refs]
)
def test_absent_human_reference_cannot_compare_equal_to_another_absent_value(kind, ref):
    record = event(kind)
    del record.details[ref]
    assert validate_control_event(record) is False


@pytest.mark.parametrize("kind", list(TRANSITIONS))
@pytest.mark.parametrize("states", list(TRANSITIONS.values()))
def test_run_event_name_must_match_its_own_exact_transition(kind, states):
    record = event(kind)
    record.previous_state, record.new_state = states
    assert validate_control_event(record) is (states == TRANSITIONS[kind])


@pytest.mark.parametrize("kind", list(REQUIRED))
def test_actor_identity_and_task_scope_cannot_be_forged(kind):
    record = event(kind)
    record.actor_type, record.actor_id = "user", True
    assert validate_control_event(record) is False
    record = event(kind)
    record.task_id = uuid4() if kind == "approval_policy_bound" else None
    assert validate_control_event(record) is False


@pytest.mark.parametrize("kind", list(REQUIRED) + list(TRANSITIONS))
def test_human_event_cannot_certify_execution_or_accept_extra_success_fields(kind):
    record = event(kind)
    record.details["execution_performed"] = True
    assert validate_control_event(record) is False
    record = event(kind)
    record.details["verified_complete"] = True
    assert validate_control_event(record) is False


def test_only_recorded_system_expiry_or_pause_can_be_system_human_events():
    for kind in REQUIRED:
        if kind == "approval_expired":
            continue
        record = event(kind)
        record.actor_type, record.actor_id = "system", None
        assert validate_control_event(record) is False
    paused = event("run_paused")
    paused.actor_type, paused.actor_id = "system", None
    assert validate_control_event(paused) is True
    expired = event("approval_expired")
    expired.actor_type, expired.actor_id = "user", uuid4()
    assert validate_control_event(expired) is False


@pytest.mark.parametrize("kind", list(REQUIRED) + list(TRANSITIONS))
def test_blank_reason_is_not_meaningful_human_audit_evidence(kind):
    record = event(kind)
    record.details["reason"] = "   "
    assert validate_control_event(record) is False
