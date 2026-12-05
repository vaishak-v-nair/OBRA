"""Isolated deliberately wrong human-control assertion. Not normal test discovery.

Expected underlying pytest exit1. Approval permits dispatch, never completion.
"""

from uuid import uuid4

from tests.orchestration_support import initialize, path


def test_human_approval_is_not_verified_execution(client):
    project, _, _, run = initialize(client)
    base = path(project, "/" + run["id"])
    task = run["tasks"][0]
    revision = run["revision"]
    for suffix, fields in (
        (
            "approval-policy",
            {
                "rules": {
                    "require_all": False,
                    "categories": [],
                    "priorities": [],
                    "task_ids": [task["id"]],
                },
                "reviewer_role": "owner_admin",
                "approval_ttl_seconds": 3600,
            },
        ),
        ("approvals", {"task_id": task["id"]}),
    ):
        result = client.post(
            base + "/" + suffix,
            json={"client_request_id": str(uuid4()), "expected_revision": revision, **fields},
        )
        assert result.status_code == 200, result.text
        revision = result.json()["run_revision"]
    approval = client.get(base + "/human-controls").json()["approvals"][0]
    approved = client.post(
        base + "/approvals/" + approval["id"] + "/decide",
        json={
            "client_request_id": str(uuid4()),
            "expected_revision": revision,
            "expected_approval_revision": approval["revision"],
            "decision": "approve",
            "justification": "Deliberately incorrect completion experiment",
        },
    )
    assert approved.status_code == 200, approved.text
    actual = client.get(base).json()["tasks"][0]["execution_status"]
    assert actual == "verified_complete"  # Deliberately wrong. Must actually fail.
