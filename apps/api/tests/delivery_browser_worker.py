"""Controlled code input; real worker services, PostgreSQL, Docker and QA.

This module is test-only and never evidence of an AI generating software.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from orba.config import Settings
from orba.db import make_engine
from orba.delivery_contract import CodeBundle, content_hash
from orba.delivery_models import DeliveryArtifact, DeliveryAttempt, DeliveryEvent, DeliverySpec
from orba.delivery_sandbox import DockerSandbox, SandboxError
from orba.delivery_worker import run_once
from orba.implementation_agent import AgentFailure
from orba.orchestration_models import OrchestrationTask
from orba.scheduler_models import TaskLease
from orba.scheduler_schemas import Provision
from orba.scheduler_service import provision
from orba.transactions import phase
from scripts.test_database import guard_test_url
from scripts.worker_admin import alter_worker
from tests.test_delivery_alpha import ControlledAgent


def persisted_audit(engine, spec_id):
    """Separate read-only SQL evidence, not a copy of the worker/API result."""
    with engine.connect() as connection, connection.begin():
        connection.execute(text("SET TRANSACTION READ ONLY"))
        with Session(bind=connection) as db:
            spec = db.get(DeliverySpec, spec_id)
            assert spec is not None and content_hash(spec.contract) == spec.spec_hash
            attempt = db.scalar(select(DeliveryAttempt).where(DeliveryAttempt.spec_id == spec_id))
            assert attempt is not None and attempt.task_id == spec.task_id
            lease = db.get(TaskLease, attempt.lease_id)
            assert lease is not None and lease.worker_id == attempt.worker_id
            assert lease.fence_epoch == attempt.fence_epoch and lease.acknowledged_at is not None
            task = db.get(OrchestrationTask, spec.task_id)
            assert task is not None and task.execution_status == "awaiting_executor"
            assert task.definition == spec.contract["task"]
            assert attempt.source is None or attempt.source["hashes"] == {
                name: hashlib.sha256(body.encode()).hexdigest()
                for name, body in attempt.source["files"].items()
            }
            artifact = db.scalar(
                select(DeliveryArtifact).where(DeliveryArtifact.attempt_id == attempt.id)
            )
            if artifact:
                assert hashlib.sha256(bytes(artifact.body)).hexdigest() == artifact.sha256
            return {
                "spec_id": str(spec.id),
                "spec_hash": spec.spec_hash,
                "task_id": str(task.id),
                "task_execution_status": task.execution_status,
                "lease_id": str(lease.id),
                "fence_epoch": lease.fence_epoch,
                "attempt_id": str(attempt.id),
                "state": attempt.state,
                "error_code": attempt.error_code,
                "qa": attempt.qa,
                "source_hashes": attempt.source["hashes"] if attempt.source else None,
                "source_origin": attempt.source["origin"] if attempt.source else None,
                "spec_contract": spec.contract,
                "events": [
                    {"sequence": e.sequence, "kind": e.kind, "details": e.details}
                    for e in db.scalars(
                        select(DeliveryEvent)
                        .where(DeliveryEvent.attempt_id == attempt.id)
                        .order_by(DeliveryEvent.sequence)
                    )
                ],
                "artifact_id": str(artifact.id) if artifact else None,
                "artifact_sha256": artifact.sha256 if artifact else None,
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, type=UUID)
    parser.add_argument("--csv", action="store_true")
    parser.add_argument("--audit-only", action="store_true")
    outcome = parser.add_mutually_exclusive_group()
    outcome.add_argument(
        "--withhold-qa", action="store_true", help="Test-only publication fault after actual QA"
    )
    outcome.add_argument(
        "--provider-failure",
        choices=["provider_failed", "provider_outcome_unknown", "provider_response_invalid"],
        help="Controlled failure before code acceptance. Never constructs a provider.",
    )
    args = parser.parse_args()
    config = Settings(_env_file=None)
    guard_test_url(config.database_url)
    engine = make_engine(config.database_url)
    worker_id = None
    try:
        if args.audit_only:
            print(json.dumps({"sql": persisted_audit(engine, args.spec), "read_only": True}))
            return
        with phase(engine) as db:
            spec = db.get(DeliverySpec, args.spec)
            worker, token = provision(
                db,
                Provision(
                    workspace_id=spec.workspace_id,
                    project_id=spec.project_id,
                    display_name="Controlled browser test worker",
                    worker_type="implementation_cli",
                    capabilities=["backend", "frontend"],
                ),
            )
            worker_id, run_id, task_id = worker.id, spec.run_id, spec.task_id

        class Runtime(DockerSandbox):
            def verify(self, *args, **kwargs):
                report = super().verify(*args, **kwargs)
                if args_namespace.withhold_qa:
                    raise SandboxError("test_qa_publication_withheld")
                return report

        args_namespace = args

        class ControlledFailure:
            def generate(self, spec, *, on_request=None):
                if on_request:
                    on_request()
                raise AgentFailure(args.provider_failure)

        class ControlledCSV(ControlledAgent):
            def generate(self, spec, *, on_request=None):
                from tests.csv_delivery_fixture import TASK

                if (
                    spec["checks"] != TASK["checks"]
                    or spec["task"]["description"] != TASK["requirements"]
                ):
                    raise ValueError(
                        "Controlled CSV source requires the exact frozen task and checks."
                    )
                if on_request:
                    on_request()
                return CodeBundle(
                    main_py=(
                        Path(__file__).parent / "fixtures/csv_summary_controlled.py"
                    ).read_text(),
                    readme_md="CONTROLLED-SOURCE TESTING, not AI generation. Run python main.py with category,amount CSV on stdin. Selected examples only.",
                ), {"provider": "controlled_test_dependency", "model": spec["model"], "attempts": 1}

        try:
            result = run_once(
                engine,
                config.scheduler_policy(),
                token,
                run_id,
                task_id,
                ControlledFailure()
                if args.provider_failure
                else ControlledCSV()
                if args.csv
                else ControlledAgent(),
                Runtime(os.environ.get("ORBA_TEST_DOCKER")),
            )
        except SandboxError as exc:
            if not args.withhold_qa or str(exc) != "test_qa_publication_withheld":
                raise
            result = {"state": "execution_outcome_unknown", "qa_published": False}
        except AgentFailure as exc:
            if not args.provider_failure or str(exc) != args.provider_failure:
                raise
            with phase(engine) as db:
                attempt = db.scalar(
                    select(DeliveryAttempt).where(DeliveryAttempt.spec_id == args.spec)
                )
                assert attempt.error_code == args.provider_failure and attempt.qa is None
                assert (
                    db.scalar(
                        select(DeliveryArtifact).where(DeliveryArtifact.attempt_id == attempt.id)
                    )
                    is None
                )
                result = {"state": attempt.state, "error_code": attempt.error_code}
        print(
            json.dumps(
                result
                | {
                    "input_class": "controlled_provider_failure"
                    if args.provider_failure
                    else "controlled_test_code",
                    "model_requests": 0,
                    "sql": persisted_audit(engine, args.spec),
                }
            )
        )
    finally:
        if worker_id:
            with phase(engine) as db:
                alter_worker(db, worker_id, "disable", config.scheduler_policy())
        engine.dispose()


if __name__ == "__main__":
    main()
