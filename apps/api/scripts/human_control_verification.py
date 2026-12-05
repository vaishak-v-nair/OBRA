"""Independent Stage05C gates: real human control plane, PostgreSQL and zero models."""

import argparse
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from uuid import uuid4

from scripts import scheduler_verification as prior
from scripts import verification as base
from scripts import verification_registry as registry
from scripts.human_race_evidence import HUMAN_RACE_FILES, validate_races

EVIDENCE = base.ROOT / "docs/evidence/stage05c"
BASELINE = base.ROOT / "apps/api/scripts/human_control_verification_baseline.json"
STAGE = "stage05c-human-controls"
CREDENTIAL_RACE_FILES = (
    "workspace-race.json",
    "task_fk-race.json",
    "worker-race.json",
    "credential-race.json",
    "revoke-race.json",
    "disable-race.json",
    "rotate-race.json",
    "replay-race.json",
    "recovery-race.json",
    "acknowledge-race.json",
    "release-race.json",
    "heartbeat-race.json",
)


def contract():
    from orba.human_control_contract import MAX_HUMAN_RECOVERIES, RUN_STATES, TRANSITIONS
    from orba.human_control_schemas import HumanControlsRead, MutationRead
    from scripts.human_control_proof import HumanControlsProof

    return {
        "stage": STAGE,
        "proof_version": 1,
        "proof_schema_sha256": hashlib.sha256(
            json.dumps(HumanControlsProof.model_json_schema(), sort_keys=True).encode()
        ).hexdigest(),
        "human_schema_sha256": hashlib.sha256(
            json.dumps(
                [HumanControlsRead.model_json_schema(), MutationRead.model_json_schema()],
                sort_keys=True,
            ).encode()
        ).hexdigest(),
        "scheduler_contract": prior.contract(),
        "policy": prior.contract()["policy"],
        "run_states": sorted(RUN_STATES),
        "transitions": {key: sorted(value) for key, value in TRANSITIONS.items()},
        "max_human_recoveries": MAX_HUMAN_RECOVERIES,
        "approval_publication_guard": "locked-policy-task-source-and-final-db-clock-v1",
        "api_sql_reconciliation": "complete-nested-decisions-and-terminal-lease-v2",
        "required_human_race_artifacts": list(HUMAN_RACE_FILES),
        "model_generation_requests": 0,
        "executor_available": False,
        "execution_performed": False,
        "automatic_retries": 0,
        "diagnostic_policy": "credential-safe-projections-v1",
        "publication_contract": {
            "version": "utf8-unique-json-members-v1",
            "raw_proof_bytes_preserved": True,
            "object_serialization_before_open": True,
            "domain_prose_role": "architecture.document-v1.api_design.endpoints.strict-Endpoint",
            "nested_attachment_cannot_grant_role": True,
        },
        "saved_prd_read": {
            "automatic_retries": 0,
            "complete_body_before_success": True,
            "max_response_bytes": 2 * 1024 * 1024,
        },
        "workers": 1,
        "registry_contract": registry.CONTRACT,
        "registry_collection_is_execution": False,
        "existing_gate_lock_bytes_immutable": True,
        "controlled_browser_supervision_seconds": 1200,
        "database": "guarded local orba_test",
    }


def deterministic_env():
    return prior.deterministic_env()


def commands(gate, attempt):
    if gate == "A":
        # This host reached32/33 passing controlled-PM cases at the old600s
        # outer ceiling. Preserve all case/action deadlines and zero retries;
        # only supervise the complete finite command for up to1200s.
        previous = [
            (name, argv, 1200 if name == "controlled-browser" else timeout)
            for name, argv, timeout in prior.commands("A", attempt)
        ]
        browser_start = next(i for i, row in enumerate(previous) if row[0].endswith("browser"))
        previous.insert(
            browser_start,
            (
                "diagnostic-producers",
                [
                    "node",
                    "--test",
                    "apps/web/tests-unit/diagnostic-safety.test.mjs",
                    "apps/web/tests-unit/publication-guard.test.mjs",
                    "apps/web/tests-unit/complete-json-read.test.mjs",
                    "apps/web/tests-unit/reporter-contract.test.mjs",
                ],
                180,
            ),
        )
        return (
            [
                (
                    "registry-preflight",
                    base.UV
                    + [
                        "--locked",
                        "python",
                        "-m",
                        "scripts.verification_registry",
                        "--output",
                        str(attempt / "registry-preflight.json"),
                    ],
                    180,
                ),
            ]
            + previous
            + [
                ("human-controls-browser", base.NPM + ["test:e2e:human-controls"], 1800),
                ("transport-browser", base.NPM + ["test:e2e:transport"], 1200),
            ]
        )
    return [("local-browser", base.NPM + ["test:e2e:human-controls:local"], 900)]


def live_local_proof(attempt):
    from scripts.human_control_proof import validate_proof

    try:
        proof = json.loads((attempt / "human-control-proof.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise base.EvidenceError("Local B proof JSON is missing or malformed.") from None
    return validate_proof(proof)


def results_for(gate, attempt):
    if gate == "B":
        from scripts.scheduler_proof import ProcessCommand

        validate_safe_browser_report(attempt / "local-browser.json")
        proof = live_local_proof(attempt)
        if proof["final_scheduler"]["policy"] != contract()["policy"]:
            raise base.EvidenceError(
                "Gate B runtime policy differs from the Gate A-bound contract."
            )
        for row in proof["process_commands"]:
            receipt = attempt / (row["receipt_id"] + "-process.json")
            log = attempt / (row["receipt_id"] + "-process.log")
            if not log.is_file() or ProcessCommand.model_validate_json(
                receipt.read_text(encoding="utf-8")
            ) != ProcessCommand.model_validate_json(json.dumps(row)):
                raise base.EvidenceError("Native process journal differs from worker proof.")
        return {
            "local-browser": base.playwright_report(
                attempt / "local-browser.json",
                minimum=1,
                projects={"chromium-human-control-plane": 1},
            ),
            "local-proof": proof,
        }
    registries, hashes = registry.load_registries()
    baseline = registries[BASELINE.name]
    previous = registries[prior.BASELINE.name]
    if (
        not set(previous["backend"]) <= set(baseline["backend"])
        or not baseline["human_controls_browser"]
    ):
        raise base.EvidenceError("Human-control baseline omits prior or new mandatory tests.")
    result = prior.results_for("A", attempt)
    result["backend"] = base.junit_report(attempt / "backend.xml", baseline["backend"])
    result["human-controls-browser"] = base.playwright_report(
        attempt / "human-controls-browser.json",
        required=baseline["human_controls_browser"],
        minimum=len(baseline["human_controls_browser"]),
        projects={device: 1 for device in ("chromium", "mobile", "tablet")},
    )
    result["human-control-postgresql-races"] = validate_races(attempt)
    result["transport-browser"] = base.playwright_report(
        attempt / "transport-browser.json",
        required=baseline["transport_browser"],
        minimum=len(baseline["transport_browser"]),
        projects={device: 1 for device in ("chromium", "mobile", "tablet")},
    )
    result["diagnostic-producers"] = diagnostic_contracts(attempt)
    preflight = registry.validate_preflight(
        registry.parse_evidence_json((attempt / "registry-preflight.json").read_bytes()),
        registries,
        hashes,
    )
    if result["backend"]["identities"] != preflight["backend_identities"]:
        raise base.EvidenceError("Actual JUnit identities contradict the collection preflight.")
    result["registry-preflight"] = preflight
    for report in attempt.glob("*browser.json"):
        validate_safe_browser_report(report)
    return result


def validate_safe_browser_report(path):
    raw = json.loads(path.read_text(encoding="utf-8"))
    if (
        raw.get("diagnostic_policy") != "credential-safe-projections-v1"
        or raw.get("publication_complete") is not True
    ):
        raise base.EvidenceError("Safe browser report publication is incomplete.")


def diagnostic_contracts(attempt):
    expected = {
        "pass": (0, 0),
        "fail": (1, 1),
        "skip": (0, 1),
        "publication-error": (1, 1),
        "unsafe-identity": (1, 1),
    }
    found = {}
    for path in attempt.glob("reporter-*/contract.json"):
        value = json.loads(path.read_text(encoding="utf-8"))
        scenario = value.get("scenario")
        if scenario in found or scenario not in expected:
            raise base.EvidenceError("Duplicate or unknown reporter contract evidence.")
        if (
            value.get("execution_class") != "synthetic_reporter_contract"
            or type(value.get("child_exit")) is not int
            or type(value.get("reader_exit")) is not int
            or (value["child_exit"], value["reader_exit"]) != expected[scenario]
            or value.get("canary_absent") is not True
            or value.get("browser_created") is not False
            or type(value.get("model_requests")) is not int
            or value["model_requests"] != 0
        ):
            raise base.EvidenceError("Safe reporter/native reader contract failed.")
        found[scenario] = value
    if set(found) != set(expected):
        raise base.EvidenceError("Required reporter canary/negative contracts are missing.")
    return found


def latest(gate):
    pointer = json.loads((EVIDENCE / f"latest-{gate}.json").read_text(encoding="utf-8"))
    path = (EVIDENCE / pointer["receipt"]).resolve()
    if not path.is_relative_to(EVIDENCE.resolve()) or base.digest(path) != pointer["sha256"]:
        raise base.EvidenceError(
            "Stage05C receipt pointer changed or escaped its evidence directory."
        )
    return path


def validate(path, gate, current=None):
    path = path.resolve()
    value = json.loads(path.read_text(encoding="utf-8"))
    if (
        value.get("stage") != STAGE
        or value.get("gate") != gate
        or value.get("result") != "PASS"
        or type(value.get("exit_code")) is not int
        or value["exit_code"] != 0
        or json.dumps(value.get("verification_contract"), sort_keys=True)
        != json.dumps(contract(), sort_keys=True)
        or value.get("execution_class")
        != ("deterministic" if gate == "A" else "real_local_human_control_plane")
    ):
        raise base.EvidenceError("Stage05C requires an applicable passing receipt for this gate.")
    if json.dumps(value.get("source_start"), sort_keys=True) != json.dumps(
        value.get("source_end"), sort_keys=True
    ) or json.dumps(value["source_end"], sort_keys=True) != json.dumps(
        current or base.source_manifest(), sort_keys=True
    ):
        raise base.EvidenceError("Stage05C receipt source fingerprint is stale.")
    expected, actual = commands(gate, path.parent), value["commands"]
    if len(expected) != len(actual) or any(
        row.get("name") != name
        or row.get("argv") != argv
        or type(row.get("exit_code")) is not int
        or row["exit_code"] != 0
        for row, (name, argv, _) in zip(actual, expected, strict=True)
    ):
        raise base.EvidenceError("Required commands or their actual zero exits are missing.")
    required = {row["name"] + ".log" for row in actual} | (
        {
            "backend.xml",
            "registry-preflight.json",
            "core-browser.json",
            "controlled-browser.json",
            "architect-browser.json",
            "navigation-browser.json",
            "orchestration-browser.json",
            "scheduler-browser.json",
            "human-controls-browser.json",
            "transport-browser.json",
        }
        if gate == "A"
        else {"local-browser.json", "human-control-proof.json"}
    )
    if gate == "A":
        required |= set(CREDENTIAL_RACE_FILES)
        required |= set(HUMAN_RACE_FILES)
    if gate == "B":
        proof = live_local_proof(path.parent)
        required |= {
            row["receipt_id"] + suffix
            for row in proof["process_commands"]
            for suffix in ("-process.json", "-process.log")
        }
    if not required <= value["artifacts"].keys():
        raise base.EvidenceError("Required verification artifacts are missing.")
    for name, digest in value["artifacts"].items():
        artifact = (path.parent / name).resolve()
        if (
            not artifact.is_relative_to(path.parent)
            or not artifact.is_file()
            or base.digest(artifact) != digest
        ):
            raise base.EvidenceError("A receipt-bound artifact changed or is missing.")
    if json.dumps(value.get("results"), sort_keys=True) != json.dumps(
        results_for(gate, path.parent), sort_keys=True
    ):
        raise base.EvidenceError("Parsed real test evidence differs from its receipt.")
    if gate == "B":
        a = latest("A")
        validate(a, "A", current)
        if value.get("gate_a_receipt") != str(a.relative_to(EVIDENCE)) or value.get(
            "gate_a_receipt_sha256"
        ) != base.digest(a):
            raise base.EvidenceError("Local B is not bound to the applicable Gate A receipt.")
        times = [
            value["started_at"],
            actual[0]["started_at"],
            value["results"]["local-proof"]["started_at"],
            value["results"]["local-proof"]["foundation"]["initial_sql"]["created_at"],
            value["results"]["local-proof"]["completed_at"],
            actual[0]["completed_at"],
            value["completed_at"],
        ]
        moments = [datetime.fromisoformat(time) for time in times]
        if any(time.tzinfo is None for time in moments) or moments != sorted(moments):
            raise base.EvidenceError(
                "Local B proof does not belong to its actual command interval."
            )
    return value


def execute(gate):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    attempt = EVIDENCE / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + f"-{gate}-" + uuid4().hex[:8]
    )
    attempt.mkdir()
    value = {
        "stage": STAGE,
        "gate": gate,
        "execution_class": "deterministic" if gate == "A" else "real_local_human_control_plane",
        "verification_contract": contract(),
        "started_at": base.utc(),
        "commands": [],
        "result": "BLOCKED",
        "exit_code": 2,
    }
    base.write_new(attempt / "attempt.json", value)
    try:
        with base.gate_lock(EVIDENCE):
            value["source_start"] = base.source_manifest()
            value["git_head"] = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=base.ROOT, text=True
            ).strip()
            if gate == "B":
                a = latest("A")
                validate(a, "A")
                value.update(
                    gate_a_receipt=str(a.relative_to(EVIDENCE)),
                    gate_a_receipt_sha256=base.digest(a),
                )
            env = deterministic_env()
            env.update(
                ORBA_TEST_EVIDENCE_DIR=str(attempt),
                ORBA_ARCHITECT_LIVE_OPT_IN="",
                ORBA_LIVE_OPT_IN="",
            )
            base.ports_available()
            value["result"] = "FAIL"
            for name, argv, timeout in commands(gate, attempt):
                child_env = dict(env)
                if name == "backend":
                    child_env["ORBA_CREDENTIAL_RACE_EVIDENCE_DIR"] = str(attempt)
                    child_env["ORBA_HUMAN_RACE_EVIDENCE_DIR"] = str(attempt)
                if name.endswith("browser"):
                    child_env["PLAYWRIGHT_JSON_OUTPUT_NAME"] = str(attempt / f"{name}.json")
                row = base.run_command(
                    name, argv, base.ROOT, child_env, attempt / f"{name}.log", timeout
                )
                value["commands"].append(row)
                value["exit_code"] = row["exit_code"]
                # Preserve each native result even if a later process/host interruption
                # prevents final receipt publication. A journal is not a passing gate.
                base.write_new(attempt / f"{name}-command.json", row)
                if row["exit_code"]:
                    break
            else:
                value["results"] = results_for(gate, attempt)
                if value["source_start"] != base.source_manifest():
                    raise base.EvidenceError("Implementation changed during verification.")
                value.update(result="PASS", exit_code=0)
    except KeyboardInterrupt:
        value.update(result="FAIL", exit_code=130, reason="interrupted")
    except (
        base.EvidenceError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ET.ParseError,
        subprocess.SubprocessError,
    ) as exc:
        value.update(
            exit_code=value["exit_code"] or 1,
            reason=str(exc) if isinstance(exc, base.EvidenceError) else type(exc).__name__,
        )
    finally:
        value["completed_at"] = base.utc()
        try:
            value["source_end"] = base.source_manifest()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            # An unavailable final fingerprint must fail closed without erasing
            # native command failures already observed and journaled.
            value.update(
                result="FAIL",
                exit_code=value["exit_code"] or 1,
                source_end=None,
                source_end_error={
                    "category": type(exc).__name__,
                    "exit_code": getattr(exc, "returncode", None),
                },
            )
        value["artifacts"] = {
            str(file.relative_to(attempt)): base.digest(file)
            for file in sorted(attempt.rglob("*"))
            if file.is_file()
        }
        path = attempt / "receipt.json"
        base.write_new(path, value)
        temporary = EVIDENCE / f"latest-{gate}-{uuid4().hex}.tmp"
        temporary.write_text(
            json.dumps({"receipt": str(path.relative_to(EVIDENCE)), "sha256": base.digest(path)})
            + "\n",
            encoding="utf-8",
        )
        temporary.replace(EVIDENCE / f"latest-{gate}.json")
    print(
        json.dumps(
            {
                "gate": gate,
                "result": value["result"],
                "exit_code": value["exit_code"],
                "reason": value.get("reason"),
                "receipt": str(path),
            }
        )
    )
    return value["exit_code"]


def summary():
    current, gates = base.source_manifest(), {}
    for gate in ("A", "B"):
        try:
            path = latest(gate)
            validate(path, gate, current)
            gates[gate] = {
                "result": "PASS",
                "receipt": str(path.relative_to(EVIDENCE)),
                "sha256": base.digest(path),
            }
        except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as exc:
            gates[gate] = {
                "result": "NOT VERIFIED",
                "reason": str(exc) if isinstance(exc, base.EvidenceError) else type(exc).__name__,
            }
    verdict = "VERIFIED" if all(gate["result"] == "PASS" for gate in gates.values()) else "PARTIAL"
    result = {
        "stage": STAGE,
        "recorded_at": base.utc(),
        "source": current,
        "gates": gates,
        "verdict": verdict,
        "overall_stage05": "IN PROGRESS",
        "execution_performed": False,
        "model_generation_requests": 0,
    }
    base.write_new(EVIDENCE / f"summary-{uuid4().hex}.json", result)
    print(json.dumps(result | {"source": current["sha256"]}, indent=2))
    return 0 if verdict == "VERIFIED" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gate", choices=["A", "B", "C"])
    args = parser.parse_args()
    return summary() if args.gate == "C" else execute(args.gate)


if __name__ == "__main__":
    raise SystemExit(main())
