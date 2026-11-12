"""Authored proof unit fixtures; genuine PostgreSQL/browser acceptance is independent."""

from copy import deepcopy
from uuid import uuid4

import pytest

from scripts.browser_transport_verification import validate_recovery


def complete():
    project, workspace, actor, plan = (str(uuid4()) for _ in range(4))
    sql = {
        "project_id": project,
        "workspace_id": workspace,
        "actor_id": actor,
        "plan_id": plan,
        "version": 1,
        "revision": 1,
        "state": "draft",
        "content_hash": "a" * 64,
        "document_validated": True,
        "approved_by": None,
        "approved_at": None,
        "current_approved_plan_id": None,
        "counts": {"product_epics": 1, "product_stories": 1, "product_acceptance_criteria": 1},
        "generation_records": {
            "product_manager_runs": 0,
            "architect_runs": 0,
            "architecture_versions": 0,
            "engineering_tasks": 0,
            "task_dependencies": 0,
        },
    }
    after = deepcopy(sql)
    after.update(
        state="approved",
        approved_by=actor,
        approved_at="2026-10-28T00:00:00Z",
        current_approved_plan_id=plan,
    )
    return {
        "execution_class": "real_local_transport_recovery_with_controlled_fault",
        "project_id": project,
        "workspace_id": workspace,
        "actor_id": actor,
        "source_plan_id": plan,
        "version": 1,
        "revision": 1,
        "source_hash": "a" * 64,
        "sql_before": sql,
        "sql_after": after,
        "failed_read": {"observed": 1, "mutations": 0},
        "explicit_recovery": True,
        "automatic_retries": 0,
        "model_requests": 0,
        "generation": {
            "execution_class": "no_generation_test_boundary",
            "provider_readiness_verified": False,
            "blocked_generation_posts": 0,
            "provider_dependency_entries": 0,
        },
    }


def test_complete_authored_contract_fixture_is_accepted_without_modification():
    value = complete()
    before = deepcopy(value)
    assert validate_recovery(value)["source_plan_id"] == value["source_plan_id"]
    assert value == before


@pytest.mark.parametrize(
    "path,bad",
    [
        (("project_id",), None),
        (("source_plan_id",), ""),
        (("source_hash",), "bad"),
        (("version",), True),
        (("revision",), False),
        (("automatic_retries",), 1),
        (("model_requests",), True),
        (("explicit_recovery",), False),
        (("failed_read", "observed"), 0),
        (("failed_read", "mutations"), True),
        (("sql_after", "approved_by"), str(uuid4())),
        (("sql_before", "workspace_id"), str(uuid4())),
        (("sql_after", "plan_id"), str(uuid4())),
        (("sql_after", "counts"), {}),
        (("sql_after", "generation_records"), {}),
        (("generation", "blocked_generation_posts"), False),
        (("generation", "provider_dependency_entries"), False),
    ],
    ids=[
        "null-project",
        "empty-plan",
        "bad-hash",
        "boolean-version",
        "boolean-revision",
        "automatic-retry",
        "boolean-model-count",
        "no-explicit-recovery",
        "no-failed-read",
        "boolean-mutation-count",
        "wrong-reviewer",
        "wrong-workspace",
        "wrong-plan",
        "missing-child-counts",
        "missing-generation-records",
        "boolean-provider-count",
        "boolean-dependency-count",
    ],
)
def test_incomplete_or_contradictory_recovery_proof_is_rejected(path, bad):
    value = complete()
    target = value
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = bad
    with pytest.raises(ValueError):
        validate_recovery(value)


@pytest.mark.parametrize("field", ["project_id", "sql_before", "sql_after", "source_hash"])
def test_missing_required_independent_fields_cannot_compare_equal(field):
    value = complete()
    del value[field]
    with pytest.raises(ValueError):
        validate_recovery(value)
