"""Synthetic credential canaries; no actual session/key values in test reports."""

import io
import json
import sys
from uuid import uuid4

import pytest

from scripts import verification as v
from scripts.diagnostic_safety import (
    REDACTED,
    SafeLineWriter,
    assert_safe_evidence,
    redact_text,
)


def absent(canary, result):
    if canary in result:
        raise AssertionError("Synthetic credential escaped the publication boundary.")


@pytest.mark.parametrize(
    "field",
    [
        "Cookie",
        "Set-Cookie",
        "Authorization",
        "X-CSRF-Token",
        "password",
        "api_key",
        "session_token",
        "worker_credential",
        "invitation_token",
    ],
)
def test_protected_field_is_redacted_and_unsafe_proof_rejected(field):
    canary = uuid4().hex
    payload = json.dumps({field: canary})
    safe = redact_text(payload)
    absent(canary, safe)
    assert REDACTED in safe
    assert json.loads(safe)[field] == REDACTED
    with pytest.raises(ValueError, match="protected credential field"):
        assert_safe_evidence({field: canary})


@pytest.mark.parametrize("field", ["Cookie", "Set-Cookie", "Authorization", "X-CSRF-Token"])
def test_failure_call_log_headers_do_not_escape(field):
    canary = uuid4().hex
    result = redact_text(f"GET /api/v1/projects failed ECONNRESET\n  - {field}: {canary}\n")
    absent(canary, result)
    assert "ECONNRESET" in result
    assert "GET /api/v1/projects" in result


@pytest.mark.parametrize(
    "field",
    ["Cookie", "Set-Cookie", "Authorization", "X-CSRF-Token", "password", "api_key"],
)
def test_pytest_report_is_safe_before_junit_publication_without_changing_failure(field):
    from types import SimpleNamespace

    from tests.report_safety import protect_report

    canary = uuid4().hex
    report = SimpleNamespace(
        outcome="failed",
        longrepr="Request failed ECONNRESET\n" + json.dumps({field: canary}),
        sections=[("Captured diagnostics", json.dumps({field: canary}))],
        nodeid="tests/test_synthetic.py::test_failure",
    )
    protect_report(report)
    absent(canary, str(report.longrepr))
    absent(canary, str(report.sections))
    assert report.outcome == "failed"
    assert report.nodeid == "tests/test_synthetic.py::test_failure"
    assert "ECONNRESET" in report.longrepr


@pytest.mark.parametrize("chunk_size", [1, 2, 7, 8192])
def test_stream_redaction_handles_split_utf8_crlf_and_final_partial(chunk_size):
    canary = uuid4().hex
    raw = f"UTF8 \u0915\u00e9\nCookie: {canary}\r\npassword={canary}".encode()
    output = io.StringIO()
    writer = SafeLineWriter(output)
    for offset in range(0, len(raw), chunk_size):
        writer.feed(raw[offset : offset + chunk_size])
    writer.finish()
    absent(canary, output.getvalue())
    assert "\u0915\u00e9" in output.getvalue()
    assert "\ufffd" not in output.getvalue()


def test_oversize_line_is_withheld_entirely_not_a_credential_prefix():
    canary = uuid4().hex
    output = io.StringIO()
    writer = SafeLineWriter(output, limit=16)
    writer.feed((canary + "x" * 100 + "\nstatus=failed\n").encode())
    writer.finish()
    absent(canary, output.getvalue())
    assert "withheld" in output.getvalue()
    assert "status=failed" in output.getvalue()


def test_nested_authoritative_evidence_is_unchanged_and_contradictions_remain():
    original = {
        "id": str(uuid4()),
        "snapshot_hash": "b" * 64,
        "fence_epoch": 3,
        "risk_acknowledged": False,
        "revision": 2,
        "decisions": [],
        "dependencies": [],
        "credential_id": str(uuid4()),
    }
    before = json.dumps(original)
    assert_safe_evidence(original)
    assert json.dumps(original) == before
    with pytest.raises(ValueError, match="protected credential field"):
        assert_safe_evidence({"nested": [original, {"session_token": uuid4().hex}]})


def test_query_and_invitation_values_removed():
    canary = uuid4().hex
    result = redact_text(f"http://localhost/invitations/{canary}?token={canary}&other={canary}")
    absent(canary, result)


def test_worker_and_api_key_formats_removed():
    canaries = [f"orba_wkr_{uuid4()}." + uuid4().hex * 2, "AIza" + uuid4().hex]
    result = redact_text("\n".join(canaries))
    for value in canaries:
        absent(value, result)


@pytest.mark.parametrize("exit_code", [0, 1])
def test_real_child_native_exit_and_safe_outer_journal(tmp_path, exit_code):
    canary = uuid4().hex
    log = tmp_path / "child.log"
    script = (
        "import os,sys;print('Cookie: '+os.environ['SYNTHETIC_CANARY']);sys.exit("
        + str(exit_code)
        + ")"
    )
    import os

    result = v.run_command(
        "synthetic-safe-child",
        [sys.executable, "-c", script],
        tmp_path,
        {**os.environ, "SYNTHETIC_CANARY": canary},
        log,
        10,
    )
    assert result["exit_code"] == exit_code
    absent(canary, log.read_text())
    assert REDACTED in log.read_text()


def test_publication_failure_cannot_turn_native_zero_into_passing_command(tmp_path, monkeypatch):
    from scripts.diagnostic_safety import SafeLineWriter

    def fail(self, value):
        raise OSError("Synthetic publisher failure")

    monkeypatch.setattr(SafeLineWriter, "feed", fail)
    result = v.run_command(
        "publisher-failure",
        [sys.executable, "-c", "print('safe')"],
        tmp_path,
        v.deterministic_env(),
        tmp_path / "failure.log",
        10,
    )
    assert result["native_exit_code"] == 0
    assert result["exit_code"] != 0
    assert result["publication_failure"] == "safe_diagnostic_publication_failed"


def test_write_new_rejects_unsafe_before_creating_file(tmp_path):
    target = tmp_path / "proof.json"
    with pytest.raises(ValueError, match="protected credential field"):
        v.write_new(target, {"password": uuid4().hex})
    assert not target.exists()


def test_publication_never_overwrites_an_immutable_existing_artifact(tmp_path):
    target = tmp_path / "immutable.json"
    target.write_bytes(b'{"historical_result":"FAIL"}\r\n')
    before = v.digest(target)
    with pytest.raises(FileExistsError):
        v.write_new(target, {"historical_result": "PASS"})
    assert v.digest(target) == before


def reporter_contract_fixture(tmp_path):
    """Authored contract unit data, never local browser or executor evidence."""
    from scripts import human_control_verification as gates

    rows = {
        "pass": (0, 0),
        "fail": (1, 1),
        "skip": (0, 1),
        "publication-error": (1, 1),
        "unsafe-identity": (1, 1),
    }
    for name, (child, reader) in rows.items():
        v.write_new(
            tmp_path / f"reporter-{name}-unit" / "contract.json",
            {
                "execution_class": "synthetic_reporter_contract",
                "scenario": name,
                "child_exit": child,
                "reader_exit": reader,
                "canary_absent": True,
                "browser_created": False,
                "model_requests": 0,
            },
        )
    assert set(gates.diagnostic_contracts(tmp_path)) == set(rows)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("child_exit", True),
        ("reader_exit", False),
        ("model_requests", False),
        ("canary_absent", False),
        ("browser_created", True),
        ("scenario", "unknown"),
        ("child_exit", None),
        ("reader_exit", 0),
    ],
)
def test_reporter_contract_rejects_missing_or_forged_native_facts(tmp_path, field, bad):
    from scripts import human_control_verification as gates

    reporter_contract_fixture(tmp_path)
    path = tmp_path / "reporter-fail-unit/contract.json"
    value = json.loads(path.read_text())
    value[field] = bad
    path.write_text(json.dumps(value))
    with pytest.raises(v.EvidenceError, match="reporter|contract"):
        gates.diagnostic_contracts(tmp_path)


def test_reporter_contract_requires_all_actual_records(tmp_path):
    from scripts import human_control_verification as gates

    reporter_contract_fixture(tmp_path)
    (tmp_path / "reporter-fail-unit/contract.json").unlink()
    with pytest.raises(v.EvidenceError, match="missing"):
        gates.diagnostic_contracts(tmp_path)


def test_safe_report_publication_marker_required(tmp_path):
    from scripts import human_control_verification as gates

    path = tmp_path / "browser.json"
    path.write_text(json.dumps({"publication_complete": True}))
    with pytest.raises(v.EvidenceError, match="publication is incomplete"):
        gates.validate_safe_browser_report(path)
