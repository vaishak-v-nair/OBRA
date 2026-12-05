"""ONE independent unpaid browser attempt. Invoke exactly five times for Stage05C.2.

No request/test retry. All receipts are immutable; this is not live Architect
generation or a complete Stage05C verdict. Reuse existing process and DB ownership.
"""

import json
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, StrictInt

from scripts import human_control_verification as stage
from scripts import verification as base

Positive = Annotated[StrictInt, Field(ge=1)]
Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class SQLSource(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")
    project_id: UUID
    workspace_id: UUID
    actor_id: UUID
    plan_id: UUID
    version: Positive
    revision: Positive
    state: Literal["draft", "approved"]
    content_hash: Hash
    document_validated: StrictBool
    approved_by: UUID | None
    approved_at: AwareDatetime | None
    current_approved_plan_id: UUID | None
    counts: dict[str, Positive]
    generation_records: dict[str, StrictInt]


class RecoveryProof(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    execution_class: Literal["real_local_transport_recovery_with_controlled_fault"]
    project_id: UUID
    workspace_id: UUID
    actor_id: UUID
    source_plan_id: UUID
    version: Positive
    revision: Positive
    source_hash: Hash
    failed_read: dict[str, StrictInt | str]
    sql_before: SQLSource
    sql_after: SQLSource
    explicit_recovery: StrictBool
    automatic_retries: StrictInt
    generation: dict[str, StrictInt | str | StrictBool]
    model_requests: StrictInt


def validate_recovery(value):
    proof = RecoveryProof.model_validate_json(json.dumps(value))
    before, after = proof.sql_before, proof.sql_after
    for sql in (before, after):
        if (
            (
                sql.project_id,
                sql.workspace_id,
                sql.actor_id,
                sql.plan_id,
                sql.version,
                sql.revision,
                sql.content_hash,
            )
            != (
                proof.project_id,
                proof.workspace_id,
                proof.actor_id,
                proof.source_plan_id,
                proof.version,
                proof.revision,
                proof.source_hash,
            )
            or sql.document_validated is not True
            or set(sql.counts)
            != {"product_epics", "product_stories", "product_acceptance_criteria"}
            or set(sql.generation_records)
            != {
                "product_manager_runs",
                "architect_runs",
                "architecture_versions",
                "engineering_tasks",
                "task_dependencies",
            }
            or any(type(n) is not int or n != 0 for n in sql.generation_records.values())
        ):
            raise base.EvidenceError("Transport proof contradicts actual SQL source identities.")
    if (
        before.state != "draft"
        or before.approved_by is not None
        or before.approved_at is not None
        or after.state != "approved"
        or after.approved_by != proof.actor_id
        or after.approved_at is None
        or after.current_approved_plan_id != proof.source_plan_id
        or before.counts != after.counts
        or type(proof.failed_read.get("observed")) is not int
        or proof.failed_read["observed"] < 1
        or type(proof.failed_read.get("mutations")) is not int
        or proof.failed_read["mutations"] != 0
        or proof.explicit_recovery is not True
        or proof.automatic_retries != 0
        or proof.model_requests != 0
        or proof.generation.get("execution_class") != "no_generation_test_boundary"
        or proof.generation.get("provider_readiness_verified") is not False
        or type(proof.generation.get("blocked_generation_posts")) is not int
        or proof.generation.get("blocked_generation_posts") != 0
        or type(proof.generation.get("provider_dependency_entries")) is not int
        or proof.generation.get("provider_dependency_entries") != 0
    ):
        raise base.EvidenceError("Explicit read recovery/approval/zero-generation proof failed.")
    return proof.model_dump(mode="json")


def execute():
    attempt = stage.EVIDENCE / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-transport-" + uuid4().hex[:8]
    )
    attempt.mkdir(parents=True)
    receipt = {
        "stage": "stage05c2-browser-transport",
        "execution_class": "independent_local_browser_diagnostic",
        "started_at": base.utc(),
        "commands": [],
        "result": "FAIL",
        "exit_code": 1,
        "automatic_retries": 0,
        "model_requests": 0,
    }
    try:
        with base.gate_lock(stage.EVIDENCE):
            receipt["source_start"] = base.source_manifest()
            env = stage.deterministic_env()
            env["ORBA_TEST_EVIDENCE_DIR"] = str(attempt)
            base.ports_available()
            commands = [
                base.commands("A", attempt)[0],
                ("test-database", base.UV + ["python", "-m", "scripts.prepare_tests"], 120),
                (
                    "transport-browser",
                    base.NPM
                    + [
                        "--filter",
                        "@orba/web",
                        "exec",
                        "playwright",
                        "test",
                        "--config",
                        "playwright.transport.config.ts",
                        "--project",
                        "mobile",
                        "--grep",
                        "independent saved PRD read recovery preserves identity and exact approval$",
                    ],
                    240,
                ),
            ]
            for name, argv, timeout in commands:
                child_env = dict(env)
                if name.endswith("browser"):
                    child_env["PLAYWRIGHT_JSON_OUTPUT_NAME"] = str(
                        attempt / "transport-browser.json"
                    )
                row = base.run_command(
                    name, argv, base.ROOT, child_env, attempt / f"{name}.log", timeout
                )
                receipt["commands"].append(row)
                base.write_new(attempt / f"{name}-command.json", row)
                receipt["exit_code"] = row["exit_code"]
                if row["exit_code"]:
                    break
            else:
                stage.validate_safe_browser_report(attempt / "transport-browser.json")
                receipt["browser"] = base.playwright_report(
                    attempt / "transport-browser.json",
                    required=[
                        (
                            "transport.spec.ts",
                            "independent saved PRD read recovery preserves identity and exact approval",
                            "mobile",
                        )
                    ],
                    minimum=1,
                )
                if receipt["browser"]["passed"] != 1:
                    raise base.EvidenceError(
                        "The independent diagnostic must select exactly one case."
                    )
                receipt["proof"] = validate_recovery(
                    json.loads(
                        (attempt / "transport-independent-mobile.json").read_text(encoding="utf-8")
                    )
                )
                receipt.update(result="PASS", exit_code=0)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        receipt.update(
            result="FAIL", exit_code=receipt["exit_code"] or 1, reason=type(exc).__name__
        )
    finally:
        receipt["source_end"] = base.source_manifest()
        if receipt.get("source_start") != receipt["source_end"]:
            receipt.update(
                result="FAIL", exit_code=receipt["exit_code"] or 1, reason="source_changed"
            )
        receipt["completed_at"] = base.utc()
        receipt["artifacts"] = {
            str(p.relative_to(attempt)): base.digest(p)
            for p in sorted(attempt.rglob("*"))
            if p.is_file()
        }
        base.write_new(attempt / "receipt.json", receipt)
        print(
            json.dumps(
                {
                    "receipt": str(attempt / "receipt.json"),
                    "result": receipt["result"],
                    "exit_code": receipt["exit_code"],
                }
            )
        )
    return receipt["exit_code"]


if __name__ == "__main__":
    raise SystemExit(execute())
