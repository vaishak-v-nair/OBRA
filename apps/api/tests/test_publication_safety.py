"""Synthetic publication canaries only; exercise the real production boundary."""

import base64
import copy
import io
import json
from uuid import uuid4

import pytest

from scripts import verification as v
from scripts.diagnostic_safety import (
    PublicationError,
    SafeLineWriter,
    assert_safe_evidence,
    encode_evidence,
    parse_evidence_json,
    publish_evidence_file,
    sanitize_diagnostic,
)


def fixture():
    return json.loads(
        (v.ROOT / "apps/web/tests-fixtures/publication-endpoint.json").read_text(encoding="utf-8")
    )


def reject(tmp_path, data, code):
    path = tmp_path / "rejected.json"
    with pytest.raises(PublicationError) as caught:
        publish_evidence_file(path, data)
    assert caught.value.code == code
    assert not path.exists(), "Rejected payload created an artifact."


@pytest.mark.parametrize(
    "raw",
    [
        '{"revision":1,"revision":2}',
        '{"a":[{"b":{"epoch":1,"epoch":2}}]}',
        '{"Cookie":"[REDACTED]","\\u0043ookie":"[REDACTED]"}',
        '{"😀":1,"\\ud83d\\ude00":2}',
        "[" * 30 + '{"id":1,"id":2}' + "]" * 30,
    ],
    ids=["top-level", "nested", "escaped-equivalent", "surrogate-equivalent", "deep"],
)
def test_duplicate_decoded_members_rejected_without_output(tmp_path, raw):
    reject(tmp_path, raw, "duplicate_json_key")


@pytest.mark.parametrize("position", ["earlier", "later"])
def test_secret_concealed_by_duplicate_is_rejected(tmp_path, position):
    secret = json.dumps(uuid4().hex)
    masked = '"[REDACTED]"'
    first, last = (secret, masked) if position == "earlier" else (masked, secret)
    reject(tmp_path, '{"Cookie":' + first + ',"Cookie":' + last + "}", "duplicate_json_key")


@pytest.mark.parametrize(
    "raw,code",
    [
        ('{"status":', "invalid_json"),
        ("{} false", "invalid_json"),
        ('{"id":1,}', "invalid_json"),
        ('{"x":"\\q"}', "invalid_json"),
        (b'{"x":"\xc3("}', "invalid_encoding"),
        (b"\xef\xbb\xbf{}", "invalid_json"),
        ('"' + chr(0xD800) + '"', "invalid_encoding"),
        ('"\\ud800"', "invalid_encoding"),
        ('{"\\ud800":1}', "invalid_encoding"),
        ('{"duration":1e999}', "unsupported_value"),
        ('{"revision":9007199254740993}', "unsupported_value"),
        ('{"value":NaN}', "unsupported_value"),
    ],
    ids=[
        "truncated",
        "trailing",
        "comma",
        "escape",
        "utf8",
        "bom",
        "surrogate",
        "escaped-surrogate",
        "escaped-surrogate-key",
        "infinite",
        "unsafe-int",
        "nan",
    ],
)
def test_malformed_or_unsupported_wire_is_rejected(tmp_path, raw, code):
    reject(tmp_path, raw, code)


def test_raw_valid_payload_preserves_exact_bytes(tmp_path):
    raw = '{\r\n "a":{"id":1}, "b":[{"id":2}], "text":"😀 \\"id\\" {}"\r\n}\r\n'.encode()
    path = tmp_path / "safe.json"
    publish_evidence_file(path, raw)
    assert path.read_bytes() == raw


def test_object_writer_serializes_all_data_before_mkdir_or_open(tmp_path):
    for value in [{1: "a", "1": "b"}, {"v": float("inf")}, {"v": object()}, {"v": 10**1000}]:
        path = tmp_path / "uncreated-parent" / "proof.json"
        with pytest.raises(PublicationError):
            v.write_new(path, value)
        assert not path.parent.exists()


def test_custom_dictionary_cannot_swap_data_during_serialization(tmp_path):
    class Custom(dict):
        def items(self):
            raise AssertionError("Untrusted dictionary method must not execute.")

    with pytest.raises(PublicationError, match="unsupported JSON value"):
        v.write_new(tmp_path / "no.json", Custom())
    assert not (tmp_path / "no.json").exists()


def test_safe_proposed_endpoint_uses_actual_production_contract_and_exact_data(tmp_path):
    from orba.architect_schemas import Endpoint

    value = fixture()
    endpoint = value["architecture"]["document"]["api_design"]["endpoints"][0]
    assert set(endpoint) == set(Endpoint.model_json_schema()["required"])
    assert Endpoint.model_validate(endpoint).model_dump(mode="json") == endpoint
    raw = json.dumps(value, ensure_ascii=False, indent=2).encode()
    path = tmp_path / "endpoint.json"
    publish_evidence_file(path, raw)
    assert path.read_bytes() == raw
    assert parse_evidence_json(encode_evidence(value)) == value


def test_genuine_typed_architecture_document_is_publishable_without_normalization():
    from scripts.architect_sample import controlled_document

    value = {
        "audit": {
            "source_snapshot": {
                "architecture": {"document": controlled_document().model_dump(mode="json")}
            }
        }
    }
    before = copy.deepcopy(value)
    assert_safe_evidence(value)
    assert parse_evidence_json(encode_evidence(value)) == before == value


@pytest.mark.parametrize(
    "field,bad",
    [
        ("key", "bad key"),
        ("status", "implemented"),
        ("method", 1),
        ("route", "/bad route"),
        ("purpose", None),
        ("purpose", "x" * 2001),
        ("error_behavior", [False]),
        ("error_behavior", ["Error"] * 21),
    ],
    ids=[
        "key",
        "status",
        "method",
        "route",
        "prose-type",
        "prose-bound",
        "errors-type",
        "errors-bound",
    ],
)
def test_invalid_endpoint_cannot_claim_domain_exception(tmp_path, field, bad):
    value = fixture()
    value["architecture"]["document"]["api_design"]["endpoints"][0][field] = bad
    reject(tmp_path, json.dumps(value), "protected_field")


@pytest.mark.parametrize("version", [True, "1", 2, None], ids=["bool", "string", "wrong", "null"])
def test_version_binding_of_domain_exception_is_strict(tmp_path, version):
    value = fixture()
    value["architecture"]["document"]["schema_version"] = version
    reject(tmp_path, json.dumps(value), "protected_field")


@pytest.mark.parametrize("mode", ["missing", "extra", "headers", "credentials", "standalone"])
def test_domain_exception_cannot_escape_its_exact_role(tmp_path, mode):
    value = fixture()
    endpoint = value["architecture"]["document"]["api_design"]["endpoints"][0]
    if mode == "missing":
        del endpoint["purpose"]
    elif mode == "extra":
        endpoint["extra"] = "Unexpected"
    elif mode in {"headers", "credentials"}:
        value = {mode: value}
    else:
        value = endpoint
    reject(tmp_path, json.dumps(value), "protected_field")


def test_harmless_prose_and_unicode_bounds_are_preserved():
    value = fixture()
    value["architecture"]["document"]["api_design"]["endpoints"][0]["purpose"] = "😀" * 2000
    value["description"] = (
        "Authorization limits edits. Authentication and access-control behavior are proposed."
    )
    value["uncertainty"] = "[not yet implemented]"
    assert parse_evidence_json(encode_evidence(value)) == value


@pytest.mark.parametrize(
    "field",
    [
        "Authorization",
        "Cookie",
        "Set-Cookie",
        "session_token",
        "csrf_token",
        "worker_credential",
        "api_key",
    ],
)
def test_protected_nested_fields_still_reject(tmp_path, field):
    reject(tmp_path, json.dumps({"nested": [{field: uuid4().hex}]}), "protected_field")


@pytest.mark.parametrize("kind", ["bearer", "basic", "worker", "api-key"])
def test_real_secret_forms_reject_even_in_endpoint_prose(tmp_path, kind):
    canary = uuid4().hex
    values = {
        "bearer": "Bearer " + canary,
        "basic": "Basic " + base64.b64encode(("user:" + canary).encode()).decode(),
        "worker": f"orba_wkr_{uuid4()}." + canary * 2,
        "api-key": "AIza" + canary,
    }
    value = fixture()
    value["architecture"]["document"]["api_design"]["endpoints"][0]["authorization"] = values[kind]
    reject(tmp_path, json.dumps(value), "unsafe_content")


def test_nested_json_checks_duplicates_escaped_secrets_and_role_ancestry(tmp_path):
    reject(tmp_path, json.dumps({"attachment": '{"id":1,"id":2}'}), "duplicate_json_key")
    reject(
        tmp_path,
        json.dumps({"attachment": '{"\\u0043ookie":' + json.dumps(uuid4().hex) + "}"}),
        "protected_field",
    )
    reject(tmp_path, json.dumps({"attachment": json.dumps(fixture())}), "protected_field")
    safe = {"attachment": '{ "revision":3, "status":"failed" }'}
    assert parse_evidence_json(encode_evidence(safe)) == safe


def test_rejection_diagnostics_do_not_echo_rejected_values():
    canary = uuid4().hex
    with pytest.raises(PublicationError) as caught:
        parse_evidence_json('{"Cookie":' + json.dumps(canary) + ",")
    assert caught.value.code == "invalid_json"
    if canary in str(caught.value):
        raise AssertionError("Rejected input escaped the safe diagnostic.")


def test_structured_diagnostics_and_echoes_are_redacted_before_stream_write():
    canary = uuid4().hex
    data = {"status": 503, "attachment": json.dumps({"Cookie": canary}), "echo": canary}
    safe = sanitize_diagnostic(data)
    assert safe["status"] == 503
    output = io.StringIO()
    writer = SafeLineWriter(output)
    writer.feed(json.dumps(data).encode())
    writer.finish()
    if canary in output.getvalue():
        raise AssertionError("Synthetic credential escaped structured diagnostics.")
    assert json.loads(output.getvalue())["status"] == 503


def test_ambiguous_nested_diagnostic_withholds_entire_record():
    canary = uuid4().hex
    data = {
        "status": "failed",
        "attachment": '{"Cookie":' + json.dumps(canary) + ',"Cookie":"[REDACTED]"}',
        "echo": canary,
    }
    safe = sanitize_diagnostic(data)
    assert safe["status"] == "failed"
    assert "withheld" in safe["diagnostic"]
    if canary in json.dumps(safe):
        raise AssertionError("Synthetic credential escaped withheld record.")


def test_structural_depth_has_an_explicit_root_zero_boundary(tmp_path):
    assert_safe_evidence(json.loads("[" * 80 + "[]" + "]" * 80))
    reject(tmp_path, "[" * 81 + "[]" + "]" * 81, "excessive_depth")


def test_original_immutable_artifact_is_preserved_on_rejection(tmp_path):
    path = tmp_path / "original.json"
    original = b'{"result":"FAIL"}\r\n'
    path.write_bytes(original)
    with pytest.raises(PublicationError):
        publish_evidence_file(path, '{"id":1,"id":2}')
    assert path.read_bytes() == original
    with pytest.raises(FileExistsError):
        v.write_new(path, {"result": "PASS"})
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "format_name", ["name-value", "capital-key-value", "pair", "response-header", "multiple-values"]
)
def test_header_records_pairs_and_value_lists_protect_echoes(tmp_path, format_name):
    canary = uuid4().hex
    forms = {
        "name-value": {"name": "Authorization", "value": canary},
        "capital-key-value": {"Key": "Cookie", "Value": canary},
        "pair": {"headers": [["Authorization", canary]]},
        "response-header": {"response_headers": [{"name": "Set-Cookie", "value": canary}]},
        "multiple-values": {"headers": {"Set-Cookie": [canary]}},
    }
    value = {"status": "failed", "payload": forms[format_name], "echo": canary}
    reject(tmp_path, json.dumps(value), "protected_field")
    projected = sanitize_diagnostic(value)
    assert projected["status"] == "failed"
    if canary in json.dumps(projected):
        raise AssertionError("Synthetic header credential escaped diagnostic.")


def test_ordinary_prose_pairs_are_not_headers():
    value = ["Authorization", "Require an owning user for access."]
    assert parse_evidence_json(encode_evidence(value)) == value
