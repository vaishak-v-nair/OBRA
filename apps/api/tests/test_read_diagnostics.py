"""Real PostgreSQL/auth reads; diagnostic labels never grant authority."""

import json
import logging
from uuid import UUID, uuid4

import pytest


@pytest.mark.parametrize("supplied", ["valid", "invalid", "missing"])
def test_saved_read_diagnostics_preserve_status_and_do_not_log_headers(client, caplog, supplied):
    project = client.post(
        "/api/v1/projects",
        json={
            "workspace_id": client.workspace_id,
            "title": "Read diagnostic fixture",
            "description": "Authored transport fixture, not AI output",
        },
    ).json()
    requested = str(uuid4()) if supplied == "valid" else "invalid-request-label"
    canary = uuid4().hex
    headers = {"X-Orba-Request-ID": requested} if supplied != "missing" else {}
    headers["X-Test-Private"] = canary
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        response = client.get(
            f"/api/v1/projects/{project['id']}/pm-plans/{uuid4()}", headers=headers
        )
    assert response.status_code == 404
    observed = response.headers["x-orba-request-id"]
    assert str(UUID(observed)) == observed
    if supplied == "valid":
        assert observed == requested
    assert int(response.headers["x-orba-api-elapsed-ms"]) >= 0
    if canary in caplog.text:
        raise AssertionError("A synthetic private header escaped diagnostics.")
    records = [json.loads(r.message) for r in caplog.records if r.name == "uvicorn.error"]
    assert records[-1]["request_id"] == observed
    assert records[-1]["status"] == 404
    assert records[-1]["stage"] == "api_response_headers"
