"""Registry/producer adversarial UNIT fixtures,not application or live gate proof."""

import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from queue import Queue
from threading import Thread

import pytest

from scripts import human_control_verification as gates
from scripts import verification as base
from scripts import verification_registry as registry

FIRST = "tests/test_fixture.py::test_first"
SECOND = "tests/test_fixture.py::test_second"


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(None, id="null"),
        pytest.param([], id="array"),
        pytest.param(["tests.fixture", "test_case"], id="former-array-format"),
        pytest.param({}, id="object"),
        pytest.param(True, id="boolean"),
        pytest.param(3, id="integer"),
        pytest.param("", id="empty"),
        pytest.param(" ", id="whitespace"),
        pytest.param("tests.fixture", id="no-separator"),
        pytest.param("::test_case", id="no-module"),
        pytest.param("tests.fixture::", id="no-selector"),
        pytest.param("tests/../fixture.py::test_case", id="traversal"),
        pytest.param("tests.fixture::test_case\n", id="control-character"),
        pytest.param("tests.fixture::test_case[Bearer synthetic-canary]", id="unsafe-header"),
        pytest.param("tests.fixture::test_case[\ud800]", id="invalid-unicode"),
    ],
)
def test_invalid_backend_identity_rejected_without_coercion(value):
    with pytest.raises(registry.RegistryError):
        registry.backend_identities([value])


@pytest.mark.parametrize("kind", ["literal", "canonical-module"])
def test_identity_duplicates_and_canonical_collisions_rejected(kind):
    other = FIRST if kind == "literal" else "tests.test_fixture::test_first"
    with pytest.raises(registry.RegistryError, match="duplicate_or_canonical_collision"):
        registry.backend_identities([FIRST, other])


@pytest.mark.parametrize("value", [None, {}, {"backend": None}, {"backend": []}, {"extra": []}])
def test_missing_null_empty_and_wrong_registry_fields_rejected(value):
    with pytest.raises(registry.RegistryError):
        registry.validate_registry(value, {"backend"})


@pytest.mark.parametrize("value", [(), [None], [["file", "title"]], [["file", "title", 1]]])
def test_browser_identity_types_rejected(value):
    with pytest.raises(registry.RegistryError):
        registry.browser_identities(value)


def test_complete_registry_is_accepted_without_rewriting():
    value = {
        "backend": [FIRST, SECOND],
        "core_browser": [["fixture.spec.ts", "real title", "mobile"]],
    }
    before = json.dumps(value)
    assert registry.validate_registry(value, set(value)) is value
    assert json.dumps(value) == before
    assert registry.browser_identities(value["core_browser"]) == [
        ("fixture.spec.ts", "real title", "mobile")
    ]
    with pytest.raises(registry.RegistryError, match="duplicate_identity"):
        registry.browser_identities(value["core_browser"] * 2)


@pytest.mark.parametrize(
    "change", ["stage031", "stage033", "scheduler", "core-browser", "scheduler-browser"]
)
def test_registry_hierarchy_cannot_drop_prior_associations(monkeypatch, change):
    records = {
        name: {
            field: [FIRST] if field.endswith("backend") else [["fixture.spec.ts", "unit", "mobile"]]
            for field in fields
        }
        for name, fields in registry.SCHEMAS.items()
    }
    if change in {"stage031", "stage033"}:
        records["verification_baseline.json"][change + "_backend"] = [SECOND]
    elif change == "scheduler":
        records["scheduler_verification_baseline.json"]["backend"] = [SECOND]
    elif change == "core-browser":
        records["orchestration_verification_baseline.json"]["core_browser"] = [
            ["different.spec.ts", "unit", "mobile"]
        ]
    else:
        records["human_control_verification_baseline.json"]["scheduler_browser"] = [
            ["different.spec.ts", "unit", "mobile"]
        ]
    monkeypatch.setattr(registry, "load_registry", lambda path, fields: records[path.name])
    with pytest.raises(registry.RegistryError, match="prior_.*_associations_missing"):
        registry.load_registries()


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(b'{"backend":[],"backend":[]}', id="duplicate"),
        pytest.param(b'{"backend":[],"b\\u0061ckend":[]}', id="escaped-duplicate"),
        pytest.param(b'{"backend":', id="malformed"),
        pytest.param(b"\xff", id="invalid-utf8"),
    ],
)
def test_registry_loader_uses_strict_unique_key_json(tmp_path, raw):
    path = tmp_path / "registry.json"
    path.write_bytes(raw)
    with pytest.raises(registry.RegistryError, match="malformed_registry_json"):
        registry.load_registry(path, {"backend"})


def test_missing_registry_and_unsafe_identity_have_safe_actionable_errors(tmp_path):
    with pytest.raises(registry.RegistryError, match="registry_unavailable"):
        registry.load_registry(tmp_path / "missing.json", {"backend"})
    canary = "synthetic-secret-canary"
    with pytest.raises(registry.RegistryError) as failure:
        registry.backend_identities(["tests.fixture::test_case[Bearer " + canary + "]"])
    message = str(failure.value)
    assert failure.value.code == "unsafe_identity"
    assert "backend[0]" in message and "VERIFICATION_STAGE05C4.md" in message
    assert canary not in message


@pytest.mark.parametrize(
    "parameter", ["docs/a.py::literal", "models/gemini-3.6-flash", "Unicode-😀"]
)
def test_exact_parameter_identity_preserved_across_required_and_junit(tmp_path, parameter):
    name = "test_case[" + parameter + "]"
    expected = "tests.test_fixture::" + name
    assert registry.backend_identity("tests/test_fixture.py::" + name) == expected
    path = tmp_path / "report.xml"
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite")
    ET.SubElement(suite, "testcase", classname="tests.test_fixture", name=name)
    ET.ElementTree(root).write(path, encoding="utf-8")
    assert base.junit_report(path, ["tests/test_fixture.py::" + name])["identities"] == [expected]


def test_required_and_observed_junit_identities_reject_unsafe_or_absent_records(tmp_path):
    path = tmp_path / "report.xml"
    for attributes in (
        {"name": "test_case"},
        {"classname": "tests.fixture"},
        {"classname": "tests.fixture", "name": "test_case[Bearer synthetic-canary]"},
    ):
        root = ET.Element("testsuites")
        ET.SubElement(ET.SubElement(root, "testsuite"), "testcase", **attributes)
        ET.ElementTree(root).write(path)
        with pytest.raises(registry.RegistryError):
            base.junit_report(path)


def preflight_fixture():
    required = [FIRST, SECOND]
    registries = {"human_control_verification_baseline.json": {"backend": required}}
    hashes = {"human_control_verification_baseline.json": "a" * 64}
    value = {
        "contract": registry.CONTRACT,
        "result": "COLLECTED",
        "registry_hashes": hashes,
        "required_backend_count": 2,
        "collected_backend_count": 2,
        "backend_identities": registry.backend_identities(required),
        "collection_exit_code": 0,
        "test_execution": False,
    }
    return value, registries, hashes


def test_complete_preflight_and_actual_identities_are_accepted():
    value, registries, hashes = preflight_fixture()
    assert registry.validate_preflight(value, registries, hashes) == value
    registry.require_associations([FIRST, SECOND], value["backend_identities"])


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "null",
        "extra",
        "wrong-count",
        "boolean-count",
        "boolean-exit",
        "duplicate",
        "wrong-id",
        "missing-id",
        "reorder",
        "stale-hash",
        "execution",
        "fake-pass",
    ],
)
def test_incomplete_or_contradictory_preflight_rejected(change):
    value, registries, hashes = preflight_fixture()
    value = json.loads(json.dumps(value))
    if change == "missing":
        value.pop("backend_identities")
    elif change == "null":
        value["backend_identities"] = None
    elif change == "extra":
        value["unexpected"] = True
    elif change == "wrong-count":
        value["collected_backend_count"] = 3
    elif change == "boolean-count":
        value["required_backend_count"] = True
    elif change == "boolean-exit":
        value["collection_exit_code"] = False
    elif change == "duplicate":
        value["backend_identities"][1] = value["backend_identities"][0]
    elif change == "wrong-id":
        value["backend_identities"][1] = "tests.test_fixture::test_unrelated"
    elif change == "missing-id":
        value["backend_identities"].pop()
    elif change == "reorder":
        value["backend_identities"].reverse()
    elif change == "stale-hash":
        value["registry_hashes"] = {"unrelated.json": "b" * 64}
    elif change == "execution":
        value["test_execution"] = True
    elif change == "fake-pass":
        value["result"] = "PASS"
    with pytest.raises(registry.RegistryError):
        registry.validate_preflight(value, registries, hashes)


def test_invalid_registry_stops_before_collection(monkeypatch):
    def bad_registry():
        raise registry.RegistryError("invalid_registry_array", "registry.backend")

    def collection_tripwire():
        raise AssertionError("Invalid registry must stop before imports/collection")

    monkeypatch.setattr(registry, "load_registries", bad_registry)
    monkeypatch.setattr(registry, "collect_backend", collection_tripwire)
    with pytest.raises(registry.RegistryError, match="invalid_registry_array"):
        registry.preflight()


def test_preflight_cli_retains_error_status_and_withholds_values(tmp_path, monkeypatch, capsys):
    def bad_preflight():
        raise registry.RegistryError("unsafe_identity", "registry.backend[0]")

    path = tmp_path / "failed.json"
    monkeypatch.setattr(registry, "preflight", bad_preflight)
    monkeypatch.setattr(sys, "argv", ["preflight", "--output", str(path)])
    assert registry.main() == 1
    result = json.loads(path.read_text())
    assert result["result"] == "FAIL" and result["test_execution"] is False
    assert json.loads(capsys.readouterr().out)["category"] == "unsafe_identity"


def test_real_collection_and_real_junit_agree_without_executing_during_collection(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_fixture.py").write_text(
        "from pathlib import Path\nimport pytest\n"
        "@pytest.mark.parametrize('value',[pytest.param(1,id='docs/a.py::literal'),pytest.param(2,id='neutral')])\n"
        "def test_case(value):\n Path('executed.marker').write_text('actual controlled test')\n assert value > 0\n",
        encoding="utf-8",
    )
    collected = registry.collect_backend(tmp_path)
    assert len(collected) == 2 and not (tmp_path / "executed.marker").exists()
    path = tmp_path / "junit.xml"
    process = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests", f"--junitxml={path}"],
        cwd=tmp_path,
        env=base.deterministic_env(),
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert process.returncode == 0 and (tmp_path / "executed.marker").exists()
    assert base.junit_report(path)["identities"] == collected


def test_collection_import_failure_withholds_native_output(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_fixture.py").write_text(
        "print('synthetic-private-import-canary')\nraise RuntimeError('synthetic-private-import-canary')\n"
    )
    with pytest.raises(registry.RegistryError) as failure:
        registry.collect_backend(tmp_path)
    assert failure.value.code.startswith("collection_exit_")
    assert "synthetic-private-import-canary" not in str(failure.value)


def test_collection_deadline_is_bounded_without_retry(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_fixture.py").write_text(
        "import threading\nthreading.Event().wait(30)\n"
    )
    with pytest.raises(registry.RegistryError, match="collection_deadline"):
        registry.collect_backend(tmp_path, timeout=0.1)


@pytest.mark.parametrize("kind", ["missing", "malformed", "wrong-shape", "array-id", "unsafe-id"])
def test_collection_child_zero_cannot_admit_bad_proof(monkeypatch, kind):
    from pathlib import Path
    from types import SimpleNamespace

    def controlled_child(argv, **kwargs):
        path = Path(argv[-1])
        if kind == "malformed":
            path.write_text("{", encoding="utf-8")
        elif kind != "missing":
            value = {"result": "COLLECTED", "backend_identities": [FIRST]}
            if kind == "wrong-shape":
                value["extra"] = True
            elif kind == "array-id":
                value["backend_identities"] = [["module", "selector"]]
            elif kind == "unsafe-id":
                value["backend_identities"] = ["tests.fixture::test_case[Bearer synthetic-canary]"]
            path.write_text(json.dumps(value), encoding="utf-8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(registry.subprocess, "run", controlled_child)
    with pytest.raises(registry.RegistryError):
        registry.collect_backend()


def test_final_production_reader_reconciles_preflight_with_actual_junit(tmp_path, monkeypatch):
    # Authored UNIT reports;dependencies are controlled only to reach the actual
    # production reader's final identity comparison. This is not Gate A evidence.
    from tests.test_verification import browser_fixture

    value, registries, hashes = preflight_fixture()
    registries[gates.prior.BASELINE.name] = {"backend": [FIRST, SECOND]}
    required_browser = [
        ["fixture.spec.ts", "authored unit report", project]
        for project in ("chromium", "mobile", "tablet")
    ]
    registries[gates.BASELINE.name].update(
        human_controls_browser=required_browser, transport_browser=required_browser
    )
    monkeypatch.setattr(registry, "load_registries", lambda: (registries, hashes))
    monkeypatch.setattr(gates.prior, "results_for", lambda *args: {})
    monkeypatch.setattr(gates, "validate_races", lambda *args: {"unit_controlled": True})
    monkeypatch.setattr(gates, "diagnostic_contracts", lambda *args: {"unit_controlled": True})
    monkeypatch.setattr(gates, "validate_safe_browser_report", lambda *args: None)
    report = browser_fixture()
    report["stats"]["expected"] = 3
    report["config"]["projects"] = [
        {"name": project, "retries": 0} for project in ("chromium", "mobile", "tablet")
    ]
    report["suites"][0]["specs"][0]["tests"] = [
        browser_fixture(project)["suites"][0]["specs"][0]["tests"][0]
        for project in ("chromium", "mobile", "tablet")
    ]
    for name in ("human-controls-browser.json", "transport-browser.json"):
        (tmp_path / name).write_text(json.dumps(report), encoding="utf-8")
    (tmp_path / "registry-preflight.json").write_text(json.dumps(value), encoding="utf-8")
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite")
    for name in ("test_first", "test_second"):
        ET.SubElement(suite, "testcase", classname="tests.test_fixture", name=name)
    ET.ElementTree(root).write(tmp_path / "backend.xml")
    result = gates.results_for("A", tmp_path)
    assert result["backend"]["passed"] == 2 and result["registry-preflight"] == value
    ET.SubElement(suite, "testcase", classname="tests.test_fixture", name="test_unregistered")
    ET.ElementTree(root).write(tmp_path / "backend.xml")
    with pytest.raises(base.EvidenceError, match="Actual JUnit identities contradict"):
        gates.results_for("A", tmp_path)


def test_two_neutral_parameter_ids_remain_exact_in_both_registries():
    from tests.test_scheduler_protocol import test_worker_auth_is_separate_from_browser_session

    values = test_worker_auth_is_separate_from_browser_session.pytestmark[0].args[1]
    labels = [value.id for value in values if hasattr(value, "id")]
    assert len(values) == 4 and labels == [
        "invalid-worker-token-shape",
        "invalid-worker-token-value",
    ]
    all_registries, _ = registry.load_registries()
    for name in (
        "human_control_verification_baseline.json",
        "scheduler_verification_baseline.json",
    ):
        ids = registry.backend_identities(all_registries[name]["backend"])
        for label in labels:
            assert (
                ids.count(
                    "tests.test_scheduler_protocol::test_worker_auth_is_separate_from_browser_session["
                    + label
                    + "]"
                )
                == 1
            )


def test_child_zero_cannot_conceal_aggregation_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(gates, "EVIDENCE", tmp_path)
    monkeypatch.setattr(base, "ports_available", lambda: None)
    monkeypatch.setattr(
        gates,
        "commands",
        lambda *args: [("real-zero-child", [sys.executable, "-c", "raise SystemExit(0)"], 10)],
    )

    def reject(*args):
        raise base.EvidenceError("Controlled incomplete aggregate rejected")

    monkeypatch.setattr(gates, "results_for", reject)
    assert gates.execute("A") == 1
    receipt = json.loads(next(tmp_path.glob("*-A-*/receipt.json")).read_text())
    assert receipt["commands"][0]["exit_code"] == 0
    assert receipt["result"] == "FAIL" and receipt["exit_code"] == 1


def test_bad_first_native_validator_stops_expensive_commands(tmp_path, monkeypatch):
    monkeypatch.setattr(gates, "EVIDENCE", tmp_path)
    monkeypatch.setattr(base, "ports_available", lambda: None)
    sentinel = tmp_path / "must-not-run"
    code = (
        "from scripts.verification_registry import backend_identities;backend_identities([[1,2]])"
    )
    monkeypatch.setattr(
        gates,
        "commands",
        lambda *args: [
            ("registry-preflight", [sys.executable, "-c", code], 10),
            (
                "expensive-tripwire",
                [
                    sys.executable,
                    "-c",
                    "from pathlib import Path;Path(__import__('sys').argv[1]).touch()",
                    str(sentinel),
                ],
                10,
            ),
        ],
    )
    env = base.deterministic_env()
    env["PYTHONPATH"] = str(base.ROOT / "apps/api")
    monkeypatch.setattr(gates, "deterministic_env", lambda: env)
    assert gates.execute("A") == 1 and not sentinel.exists()
    receipt = json.loads(next(tmp_path.glob("*-A-*/receipt.json")).read_text())
    assert len(receipt["commands"]) == 1 and receipt["commands"][0]["exit_code"] == 1


def test_existing_gate_lock_bytes_never_change_on_success_or_contention(tmp_path):
    path = tmp_path / "gate.lock"
    path.write_bytes(b"0" * 29)
    inode = path.stat().st_ino
    for _ in range(2):
        with base.gate_lock(tmp_path), pytest.raises(base.EvidenceError), base.gate_lock(tmp_path):
            raise AssertionError("Conflicting native owner must not enter")
        assert path.read_bytes() == b"0" * 29 and path.stat().st_ino == inode


def test_new_gate_lock_initializes_once_without_future_growth(tmp_path):
    for _ in range(2):
        with base.gate_lock(tmp_path):
            assert (tmp_path / "gate.lock").stat().st_size == 1
        # Windows locks deny a second handle's read of the owned byte.
        assert (tmp_path / "gate.lock").read_bytes() == b"0"


def test_real_process_gate_lock_contention_crash_and_reacquisition(tmp_path):
    path = tmp_path / "gate.lock"
    path.write_bytes(b"0" * 29)
    inode = path.stat().st_ino
    env = base.deterministic_env()
    env["PYTHONPATH"] = str(base.ROOT / "apps/api")
    holder_code = "from pathlib import Path;import sys;from scripts.verification import gate_lock\nwith gate_lock(Path(sys.argv[1])):\n print('LOCKED',flush=True)\n sys.stdin.readline()\n"
    contender_code = "from pathlib import Path;import sys;from scripts.verification import gate_lock,EvidenceError\ntry:\n with gate_lock(Path(sys.argv[1])):pass\nexcept EvidenceError:raise SystemExit(23)\n"
    holder = subprocess.Popen(
        [sys.executable, "-u", "-c", holder_code, str(tmp_path)],
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    queue = Queue()
    Thread(target=lambda: queue.put(holder.stdout.readline()), daemon=True).start()
    try:
        assert queue.get(timeout=10).strip() == "LOCKED"
        contender = subprocess.run(
            [sys.executable, "-c", contender_code, str(tmp_path)],
            env=env,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert contender.returncode == 23 and path.stat().st_size == 29
        if os.name == "nt":
            with pytest.raises(PermissionError):
                path.read_bytes()
        holder.terminate()
        holder.wait(timeout=10)
        recovered = subprocess.run(
            [sys.executable, "-c", contender_code, str(tmp_path)],
            env=env,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert recovered.returncode == 0 and path.read_bytes() == b"0" * 29
        assert path.stat().st_ino == inode
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait(timeout=10)
        for stream in (holder.stdin, holder.stdout, holder.stderr):
            stream.close()
