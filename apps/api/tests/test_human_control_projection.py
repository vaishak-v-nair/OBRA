"""Adversarial production-validator tests, never new live execution evidence.

The immutable historical Gate B input supplies actual recorded API/SQL records.
Mutations are isolated unit inputs. A separate integration case builds current
records through real PostgreSQL APIs; fresh Gate B remains independently required.
"""

import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from scripts.human_control_proof import validate_proof
from scripts.verification import ROOT, EvidenceError, digest
from tests.human_proof_support import complete_input
from tests.scheduler_support import acquire, ready

RECORDED = ROOT / "docs/evidence/stage05c/20261027T163954Z-B-12a8d547"


@pytest.fixture(scope="module")
def genuine_recorded_proof():
    receipt = json.loads((RECORDED / "receipt.json").read_text(encoding="utf-8"))
    path = RECORDED / "human-control-proof.json"
    assert digest(path) == receipt["artifacts"][path.name]
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert validate_proof(raw)["result"] == "PASS"
    return raw


def both_final(raw, change):
    for key in ("final_api", "reloaded_api"):
        change(raw[key])


def recovered_case(observed):
    return next(row for row in observed["reconciliations"] if row["decisions"])


def shifted(value):
    return (datetime.fromisoformat(value) + timedelta(microseconds=1)).isoformat()


@pytest.mark.parametrize(
    "name",
    [
        "missing_api_approval_history",
        "contradictory_api_recovery_decision",
        "contradictory_api_case_lease",
    ],
)
def test_original_three_contradictory_proof_regressions(genuine_recorded_proof, name):
    raw = deepcopy(genuine_recorded_proof)
    if name == "missing_api_approval_history":
        both_final(raw, lambda observed: observed["approvals"][0].update(decisions=[]))
        message = "API approval decision/source/status projection"
    elif name == "contradictory_api_recovery_decision":
        both_final(
            raw,
            lambda observed: recovered_case(observed)["decisions"][0].update(
                decision="keep_blocked", risk_acknowledged=False
            ),
        )
        message = "API recovery decision/lease/source projection"
    else:
        both_final(
            raw,
            lambda observed: observed["reconciliations"][0]["lease"].update(
                fence_epoch=observed["reconciliations"][0]["lease"]["fence_epoch"] + 100
            ),
        )
        message = "API recovery decision/lease/source projection"
    with pytest.raises(EvidenceError, match=message):
        validate_proof(raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "new_uuid"),
        ("approval_id", "new_uuid"),
        ("run_id", "new_uuid"),
        ("project_id", "new_uuid"),
        ("actor_id", "new_uuid"),
        ("actor_role", "admin"),
        ("decision", "reject"),
        ("justification", "Different human justification"),
        ("expected_revision", 2),
        ("created_at", "later"),
    ],
)
def test_each_api_approval_decision_field_matches_sql(genuine_recorded_proof, field, value):
    raw = deepcopy(genuine_recorded_proof)

    def change(observed):
        row = observed["approvals"][0]["decisions"][0]
        row[field] = (
            str(uuid4())
            if value == "new_uuid"
            else shifted(row[field])
            if value == "later"
            else value
        )

    both_final(raw, change)
    with pytest.raises(EvidenceError, match="API approval decision/source/status projection"):
        validate_proof(raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "new_uuid"),
        ("case_id", "new_uuid"),
        ("run_id", "new_uuid"),
        ("project_id", "new_uuid"),
        ("actor_id", "new_uuid"),
        ("actor_role", "admin"),
        ("decision", "keep_blocked"),
        ("justification", "Different recovery justification"),
        ("risk_acknowledged", False),
        ("recovery_attempt", 2),
        ("expected_revision", 2),
        ("created_at", "later"),
    ],
)
def test_each_api_recovery_decision_field_matches_sql(genuine_recorded_proof, field, value):
    raw = deepcopy(genuine_recorded_proof)

    def change(observed):
        row = recovered_case(observed)["decisions"][0]
        row[field] = (
            str(uuid4())
            if value == "new_uuid"
            else shifted(row[field])
            if value == "later"
            else value
        )

    both_final(raw, change)
    with pytest.raises(EvidenceError, match="API recovery decision/lease/source projection"):
        validate_proof(raw)


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "new_uuid"),
        ("dispatch_id", "new_uuid"),
        ("task_id", "new_uuid"),
        ("run_id", "new_uuid"),
        ("project_id", "new_uuid"),
        ("workspace_id", "new_uuid"),
        ("worker_id", "new_uuid"),
        ("credential_version", 99),
        ("fence_epoch", 99),
        ("state", "released"),
        ("reason", "Different lease outcome"),
        ("created_at", "later"),
        ("acknowledge_by", "later"),
        ("expires_at", "later"),
        ("max_expires_at", "later"),
        ("acknowledged_at", None),
        ("last_heartbeat_at", None),
        ("ended_at", None),
    ],
)
def test_each_reconciliation_lease_field_matches_sql(genuine_recorded_proof, field, value):
    raw = deepcopy(genuine_recorded_proof)

    def change(observed):
        row = recovered_case(observed)["lease"]
        row[field] = (
            str(uuid4())
            if value == "new_uuid"
            else shifted(row[field])
            if value == "later"
            else value
        )

    both_final(raw, change)
    with pytest.raises(EvidenceError, match="API recovery decision/lease/source projection"):
        validate_proof(raw)


@pytest.mark.parametrize("field", ["task_key", "task_title", "worker_name"])
def test_case_labels_are_sql_projections_not_unchecked_text(genuine_recorded_proof, field):
    raw = deepcopy(genuine_recorded_proof)
    both_final(raw, lambda observed: recovered_case(observed).update({field: "Wrong source label"}))
    with pytest.raises(EvidenceError, match="API recovery decision/lease/source projection"):
        validate_proof(raw)


@pytest.mark.parametrize("kind", ["approval", "recovery"])
@pytest.mark.parametrize("change", ["missing", "duplicate", "extra", "different_id"])
def test_history_identity_sets_are_complete_in_both_directions(
    genuine_recorded_proof, kind, change
):
    raw = deepcopy(genuine_recorded_proof)

    def corrupt(observed):
        parent = observed["approvals"][0] if kind == "approval" else recovered_case(observed)
        if change == "missing":
            parent["decisions"] = []
        elif change == "duplicate":
            parent["decisions"].append(deepcopy(parent["decisions"][0]))
        elif change == "extra":
            row = deepcopy(parent["decisions"][0])
            row["id"] = str(uuid4())
            parent["decisions"].append(row)
        else:
            parent["decisions"][0]["id"] = str(uuid4())

    both_final(raw, corrupt)
    with pytest.raises(
        EvidenceError, match="Duplicate API|API approval decision|API recovery decision"
    ):
        validate_proof(raw)


@pytest.mark.parametrize("kind", ["approval", "recovery"])
@pytest.mark.parametrize(
    "field,value", [("decisions", None), ("decisions", {}), ("decisions", "history")]
)
def test_malformed_nested_collections_fail_typed_validation(
    genuine_recorded_proof, kind, field, value
):
    raw = deepcopy(genuine_recorded_proof)

    def change(observed):
        row = observed["approvals"][0] if kind == "approval" else recovered_case(observed)
        row[field] = value

    both_final(raw, change)
    with pytest.raises(EvidenceError, match="invalid typed fields"):
        validate_proof(raw)


@pytest.mark.parametrize(
    "kind,field,value",
    [
        ("approval", "expected_revision", True),
        ("approval", "id", ""),
        ("approval", "created_at", None),
        ("recovery", "risk_acknowledged", 1),
        ("recovery", "recovery_attempt", True),
        ("recovery", "expected_revision", True),
        ("lease", "fence_epoch", True),
        ("lease", "id", None),
        ("lease", "created_at", "yesterday"),
    ],
)
def test_nested_types_never_coerce_booleans_or_invalid_identifiers(
    genuine_recorded_proof, kind, field, value
):
    raw = deepcopy(genuine_recorded_proof)

    def change(observed):
        if kind == "lease":
            row = recovered_case(observed)["lease"]
        else:
            parent = observed["approvals"][0] if kind == "approval" else recovered_case(observed)
            row = parent["decisions"][0]
        row[field] = value

    both_final(raw, change)
    with pytest.raises(EvidenceError, match="invalid typed fields"):
        validate_proof(raw)


@pytest.mark.parametrize("kind", ["approval_decisions", "reconciliations", "recovery_decisions"])
def test_missing_required_independent_sql_histories_are_rejected(genuine_recorded_proof, kind):
    raw = deepcopy(genuine_recorded_proof)
    raw["independent_sql"][kind] = []
    with pytest.raises(EvidenceError, match="invalid typed fields"):
        validate_proof(raw)


@pytest.mark.parametrize(
    "view", ["pending_api", "approved_api", "pause_api", "reconciled_api", "resumed_api"]
)
def test_earlier_observations_cannot_hide_or_forge_decisions(genuine_recorded_proof, view):
    raw = deepcopy(genuine_recorded_proof)
    observed = raw[view]
    if view == "pending_api":
        observed["approvals"][0]["decisions"] = deepcopy(
            raw["approved_api"]["approvals"][0]["decisions"]
        )
    elif view in ("approved_api", "pause_api"):
        observed["approvals"][0]["decisions"] = []
    else:
        recovered_case(observed)["decisions"][0]["risk_acknowledged"] = False
    with pytest.raises(EvidenceError, match="API approval decision|API recovery decision"):
        validate_proof(raw)


def test_task_gate_cannot_carry_a_different_nested_approval(genuine_recorded_proof):
    raw = deepcopy(genuine_recorded_proof)
    gate = next(row for row in raw["approved_api"]["task_gates"] if row["current_approval"])
    gate["current_approval"]["decisions"][0]["justification"] = "Contradictory nested copy"
    with pytest.raises(EvidenceError, match="API task gate/current approval"):
        validate_proof(raw)


@pytest.mark.parametrize("field", ["lease", "decisions"])
@pytest.mark.parametrize("missing", [True, False])
def test_case_nested_records_are_required(genuine_recorded_proof, field, missing):
    raw = deepcopy(genuine_recorded_proof)

    def change(observed):
        case = recovered_case(observed)
        if missing:
            case.pop(field)
        else:
            case[field] = None

    both_final(raw, change)
    with pytest.raises(EvidenceError, match="invalid typed fields"):
        validate_proof(raw)


@pytest.mark.parametrize("collection", ["approvals", "reconciliations"])
def test_duplicate_parent_records_cannot_hide_missing_sql_identities(
    genuine_recorded_proof, collection
):
    raw = deepcopy(genuine_recorded_proof)
    both_final(raw, lambda observed: observed[collection].append(deepcopy(observed[collection][0])))
    with pytest.raises(EvidenceError, match="Duplicate API"):
        validate_proof(raw)


@pytest.mark.parametrize("kind", ["approval", "case"])
def test_equal_counts_cannot_hide_different_record_ids(genuine_recorded_proof, kind):
    raw = deepcopy(genuine_recorded_proof)
    both_final(
        raw,
        lambda observed: observed["approvals" if kind == "approval" else "reconciliations"][
            0
        ].update(id=str(uuid4())),
    )
    with pytest.raises(EvidenceError, match="identity set differs"):
        validate_proof(raw)


def test_event_order_and_forged_completion_are_rejected(genuine_recorded_proof):
    raw = deepcopy(genuine_recorded_proof)
    events = raw["independent_sql"]["scheduler"]["orchestration"]["events"]
    events[5], events[6] = events[6], events[5]
    with pytest.raises(EvidenceError, match="event sequence"):
        validate_proof(raw)
    raw = deepcopy(genuine_recorded_proof)
    raw["independent_sql"]["scheduler"]["orchestration"]["tasks"][0]["execution_status"] = (
        "verified_complete"
    )
    with pytest.raises(EvidenceError, match="invalid typed fields"):
        validate_proof(raw)


def test_valid_optional_history_and_equivalent_aware_time_representation(genuine_recorded_proof):
    raw = deepcopy(genuine_recorded_proof)
    assert raw["pending_api"]["approvals"][0]["decisions"] == []
    assert any(not row["decisions"] for row in raw["final_api"]["reconciliations"])
    for key in ("final_api", "reloaded_api"):
        row = raw[key]["approvals"][0]["decisions"][0]
        row["created_at"] = (
            datetime.fromisoformat(row["created_at"])
            .astimezone(timezone(timedelta(hours=5, minutes=30)))
            .isoformat()
        )
    assert validate_proof(raw)["result"] == "PASS"


@pytest.mark.parametrize(
    "kind", ["approval_status", "approval_revision", "case_revision", "recovery_attempt"]
)
def test_sql_state_and_counters_must_follow_actual_decision_history(genuine_recorded_proof, kind):
    raw = deepcopy(genuine_recorded_proof)
    sql = raw["independent_sql"]
    if kind == "approval_status":
        sql["approvals"][0]["status"] = "rejected"
        message = "Approval SQL status/revision"
    elif kind == "approval_revision":
        sql["approval_decisions"][0]["expected_revision"] += 1
        message = "Approval decision history/state/revision"
    elif kind == "case_revision":
        sql["reconciliations"][0]["revision"] += 1
        message = "Reconciliation SQL contradicts"
    else:
        sql["recovery_decisions"][0]["recovery_attempt"] = 2
        message = "Recovery attempt lineage"
    with pytest.raises(EvidenceError, match=message):
        validate_proof(raw)


def test_real_postgresql_multi_decision_order_and_foreign_lease(client):
    raw = complete_input(client, extra_histories=True)
    assert validate_proof(raw)["result"] == "PASS"
    assert raw["final_api"] is not raw["reloaded_api"]
    for kind in ("approval", "recovery", "sql_approval", "sql_recovery"):
        altered = deepcopy(raw)
        if kind.startswith("sql_"):
            altered["independent_sql"][
                "approval_decisions" if kind == "sql_approval" else "recovery_decisions"
            ].reverse()
        else:

            def reverse(observed, kind=kind):
                row = (
                    next(row for row in observed["approvals"] if len(row["decisions"]) > 1)
                    if kind == "approval"
                    else recovered_case(observed)
                )
                assert len(row["decisions"]) > 1
                row["decisions"].reverse()

            both_final(altered, reverse)
        with pytest.raises(EvidenceError, match="ordering|projection"):
            validate_proof(altered)
    _, run, _, _, headers = ready(client)
    claim = acquire(client, run, headers)
    assert claim.status_code == 201, claim.text
    other_task_lease = claim.json()["lease"]
    assert other_task_lease["task_id"] != raw["protected_task_id"]
    altered = deepcopy(raw)
    both_final(altered, lambda observed: recovered_case(observed).update(lease=other_task_lease))
    with pytest.raises(EvidenceError, match="API recovery decision/lease/source projection"):
        validate_proof(altered)
