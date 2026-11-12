"""Strict verification identities and bounded collection;collection is not execution."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import verification as base
from scripts.diagnostic_safety import PublicationError, assert_safe_evidence, parse_evidence_json

CONTRACT = "strict-test-identities-v1"
SCHEMAS = {
    "verification_baseline.json": {
        "backend",
        "core_browser",
        "stage031_backend",
        "controlled_browser",
        "stage033_backend",
        "stage033_controlled_browser",
    },
    "architect_verification_baseline.json": {
        "backend",
        "core_browser",
        "controlled_browser",
        "architect_browser",
        "navigation_browser",
    },
    "orchestration_verification_baseline.json": {
        "backend",
        "core_browser",
        "controlled_browser",
        "architect_browser",
        "navigation_browser",
        "orchestration_browser",
    },
    "scheduler_verification_baseline.json": {"backend", "scheduler_browser"},
    "human_control_verification_baseline.json": {
        "backend",
        "scheduler_browser",
        "human_controls_browser",
        "transport_browser",
    },
}
MODULE = re.compile(r"[A-Za-z_]\w*(?:[./\\][A-Za-z_]\w*)*(?:\.py)?", re.ASCII)
PREFLIGHT_KEYS = {
    "contract",
    "result",
    "registry_hashes",
    "required_backend_count",
    "collected_backend_count",
    "backend_identities",
    "collection_exit_code",
    "test_execution",
}


class RegistryError(base.EvidenceError):
    """Locations are server-owned schema names/indices;rejected values never echo."""

    def __init__(self, code, location):
        self.code, self.location = code, location
        super().__init__(
            f"Verification registry {code} at {location}. "
            "Use unique nonempty safe identities;see docs/VERIFICATION_STAGE05C4.md."
        )


def _text(value, location):
    if (
        type(value) is not str
        or not value
        or value != value.strip()
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise RegistryError("invalid_identity_type_or_value", location)
    try:
        assert_safe_evidence({"identity": value})
    except PublicationError:
        raise RegistryError("unsafe_identity", location) from None


def backend_identity(value, location="backend"):
    _text(value, location)
    module, separator, selector = value.partition("::")
    if not separator or not MODULE.fullmatch(module) or not selector:
        raise RegistryError("invalid_backend_identity", location)
    if not all(part.isidentifier() for part in selector.partition("[")[0].split("::")):
        raise RegistryError("invalid_backend_selector", location)
    # Existing JUnit contract:convert ONLY the module;parameter text is literal.
    return module.removesuffix(".py").replace("/", ".").replace("\\", ".") + "::" + selector


def backend_identities(values, location="backend", *, allow_empty=False):
    if type(values) not in (list, tuple) or (not values and not allow_empty):
        raise RegistryError("invalid_identity_collection", location)
    result = [backend_identity(value, f"{location}[{index}]") for index, value in enumerate(values)]
    if len(set(result)) != len(result):
        raise RegistryError("duplicate_or_canonical_collision", location)
    return result


def browser_identities(values, location="browser", *, allow_empty=False):
    if type(values) not in (list, tuple) or (not values and not allow_empty):
        raise RegistryError("invalid_identity_collection", location)
    result = []
    for index, row in enumerate(values):
        place = f"{location}[{index}]"
        if type(row) not in (list, tuple) or len(row) != 3:
            raise RegistryError("invalid_browser_identity", place)
        for value in row:
            _text(value, place)
        result.append(tuple(row))
    if len(set(result)) != len(result):
        raise RegistryError("duplicate_identity", location)
    return result


def validate_registry(value, fields, location="registry"):
    if type(value) is not dict or set(value) != fields:
        raise RegistryError("missing_or_unexpected_fields", location)
    for field in sorted(fields):
        if type(value[field]) is not list:
            raise RegistryError("invalid_registry_array", f"{location}.{field}")
        validate = backend_identities if field.endswith("backend") else browser_identities
        validate(value[field], f"{location}.{field}")
    try:
        assert_safe_evidence(value)
    except PublicationError:
        raise RegistryError("unsafe_registry", location) from None
    return value


def load_registry(path, fields):
    location = path.name if path.name in SCHEMAS else "registry"
    try:
        value = parse_evidence_json(path.read_bytes())
    except OSError:
        raise RegistryError("registry_unavailable", location) from None
    except PublicationError:
        raise RegistryError("malformed_registry_json", location) from None
    return validate_registry(value, fields, location)


def load_registries():
    root = Path(__file__).parent
    registries = {name: load_registry(root / name, fields) for name, fields in SCHEMAS.items()}
    previous = registries["verification_baseline.json"]
    required = set(backend_identities(previous["backend"]))
    for field in ("stage031_backend", "stage033_backend"):
        observed = set(backend_identities(previous[field]))
        if not required <= observed:
            raise RegistryError(
                "prior_backend_associations_missing", "verification_baseline.json." + field
            )
        required = observed
    browser_required = {
        "core_browser": set(browser_identities(previous["core_browser"])),
        "controlled_browser": set(browser_identities(previous["stage033_controlled_browser"])),
    }
    for name in list(SCHEMAS)[1:]:
        current = registries[name]
        observed = set(backend_identities(current["backend"]))
        if not required <= observed:
            raise RegistryError("prior_backend_associations_missing", name)
        required = observed
        for field, values in current.items():
            if field.endswith("browser"):
                observed_browser = set(browser_identities(values))
                if not browser_required.get(field, set()) <= observed_browser:
                    raise RegistryError("prior_browser_associations_missing", name + "." + field)
                browser_required[field] = observed_browser
    return registries, {name: base.digest(root / name) for name in SCHEMAS}


def require_associations(required, observed):
    expected = set(backend_identities(required, "required.backend"))
    actual = set(backend_identities(observed, "observed.backend"))
    if expected != actual:
        raise RegistryError("collection_association_mismatch", "backend")


def collection_worker(output):
    import pytest

    class Collector:
        identities = None

        def pytest_collection_finish(self, session):
            self.identities = [item.nodeid for item in session.items]

    collector = Collector()
    code = int(pytest.main(["--collect-only", "-q", "tests"], plugins=[collector]))
    if code:
        return code
    try:
        ids = backend_identities(collector.identities, "collection.backend")
    except RegistryError as exc:
        base.write_new(output, {"result": "FAIL", "category": exc.code, "location": exc.location})
        return 1
    base.write_new(output, {"result": "COLLECTED", "backend_identities": sorted(ids)})
    return 0


def collect_backend(root=base.ROOT / "apps/api", timeout=120):
    # A fresh process avoids pytest import-cache reuse. Imports still run;no fixture
    # or test executes. Raw stdout/stderr,including native writes,never publish.
    env = base.deterministic_env()
    env["PYTHONPATH"] = str(base.ROOT / "apps/api")
    with TemporaryDirectory(prefix="orba-registry-collection-") as directory:
        path = Path(directory) / "collected.json"
        try:
            process = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.verification_registry",
                    "--collect-output",
                    str(path),
                ],
                cwd=root,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise RegistryError("collection_deadline", "collection") from None
        except OSError:
            raise RegistryError("collection_launch_failed", "collection") from None
        if process.returncode:
            # Preserve actual native status without publishing raw import failures.
            raise RegistryError(f"collection_exit_{process.returncode}", "collection")
        try:
            value = parse_evidence_json(path.read_bytes())
        except (OSError, PublicationError):
            raise RegistryError("collection_report_missing_or_malformed", "collection") from None
        if (
            type(value) is not dict
            or set(value) != {"result", "backend_identities"}
            or value["result"] != "COLLECTED"
        ):
            raise RegistryError("invalid_collection_report", "collection")
        return sorted(backend_identities(value["backend_identities"], "collection.backend"))


def preflight():
    registries, hashes = load_registries()
    required = registries["human_control_verification_baseline.json"]["backend"]
    observed = collect_backend()
    require_associations(required, observed)
    return {
        "contract": CONTRACT,
        "result": "COLLECTED",
        "registry_hashes": hashes,
        "required_backend_count": len(required),
        "collected_backend_count": len(observed),
        "backend_identities": observed,
        "collection_exit_code": 0,
        "test_execution": False,
    }


def validate_preflight(value, registries, hashes):
    if (
        type(value) is not dict
        or set(value) != PREFLIGHT_KEYS
        or value["contract"] != CONTRACT
        or type(value["contract"]) is not str
        or value["result"] != "COLLECTED"
        or type(value["result"]) is not str
        or value["test_execution"] is not False
        or type(value["collection_exit_code"]) is not int
        or value["collection_exit_code"] != 0
        or type(value["required_backend_count"]) is not int
        or type(value["collected_backend_count"]) is not int
        or type(value["registry_hashes"]) is not dict
        or value["registry_hashes"] != hashes
        or type(value["backend_identities"]) is not list
    ):
        raise RegistryError("invalid_or_contradictory_preflight", "preflight")
    ids = backend_identities(value["backend_identities"], "preflight.backend")
    required = registries["human_control_verification_baseline.json"]["backend"]
    require_associations(required, ids)
    if (
        value["backend_identities"] != sorted(ids)
        or value["required_backend_count"] != len(required)
        or value["collected_backend_count"] != len(ids)
    ):
        raise RegistryError("preflight_count_or_order_mismatch", "preflight")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--collect-output", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.collect_output:
        return collection_worker(args.collect_output)
    try:
        value, code = preflight(), 0
    except RegistryError as exc:
        value, code = (
            {
                "result": "FAIL",
                "category": exc.code,
                "location": exc.location,
                "hint": "Fix registry identities;see docs/VERIFICATION_STAGE05C4.md.",
                "test_execution": False,
            },
            1,
        )
    if args.output:
        base.write_new(args.output, value)
    print(json.dumps({key: item for key, item in value.items() if key != "backend_identities"}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
