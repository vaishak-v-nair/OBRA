"""Explicit controlled-code acceptance helper for a NEW isolated alpha database.

Never a runtime provider or fallback. No reset, provider SDK or generation call.
Requires the operator's exact owned acceptance database and authenticated actor.
"""

import argparse
import json
import os
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.engine import make_url

from orba.architect_repository import create_architecture
from orba.config import Settings
from orba.db import make_engine
from orba.delivery_models import DeliverySpec
from orba.delivery_sandbox import DockerSandbox
from orba.delivery_worker import run_once
from orba.implementation_agent import AgentFailure
from orba.models import Project
from orba.pm_models import ProductPlan
from orba.pm_repository import create_plan
from orba.scheduler_schemas import Provision
from orba.scheduler_service import provision, worker_me
from orba.transactions import phase
from scripts.architect_sample import controlled_document
from scripts.pm_sample import human_document
from scripts.worker_admin import alter_worker
from tests.delivery_browser_worker import ControlledAgent, persisted_audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["plan", "architecture", "controlled-worker", "controlled-failure"]
    )
    parser.add_argument("--project", type=UUID)
    parser.add_argument("--actor", type=UUID)
    parser.add_argument("--spec", type=UUID)
    args = parser.parse_args()
    config = Settings(_env_file=None)
    if args.action in {"controlled-worker", "controlled-failure"}:
        config = Settings(
            _env_file=None,
            database_url=Path(os.environ["ORBA_ALPHA_WORKER_DATABASE_FILE"])
            .read_text(encoding="utf8")
            .strip(),
        )
    url = make_url(config.database_url)
    if not (
        url.host == "127.0.0.1"
        and url.port == 55432
        and url.database.startswith("orba_alpha_acceptance_")
    ):
        raise ValueError("Only the new isolated local acceptance database is permitted.")
    engine = make_engine(config.database_url)
    worker_id = None
    try:
        if args.action in {"plan", "architecture"}:
            with phase(engine) as db:
                project = db.get(Project, args.project)
                assert project.creator_id == args.actor
                if args.action == "plan":
                    record = create_plan(db, args.project, args.actor, human_document(args.actor))
                else:
                    plan = db.scalar(
                        select(ProductPlan).where(
                            ProductPlan.project_id == args.project, ProductPlan.state == "approved"
                        )
                    )
                    assert plan is not None
                    record = create_architecture(
                        db, args.project, args.actor, plan, controlled_document()
                    )
                result = {
                    "id": str(record.id),
                    "provenance": "human_authored_test_fixture_not_model_generated",
                }
        else:
            from fastapi import HTTPException

            with phase(engine) as db:
                spec = db.get(DeliverySpec, args.spec)
                worker, token = provision(
                    db,
                    Provision(
                        workspace_id=spec.workspace_id,
                        project_id=spec.project_id,
                        display_name="Local acceptance controlled-code worker",
                        worker_type="implementation_cli",
                        capabilities=["backend", "frontend"],
                    ),
                )
                worker_id, run_id, task_id = worker.id, spec.run_id, spec.task_id

            class Failure:
                def generate(self, spec, *, on_request=None):
                    if on_request:
                        on_request()
                    raise AgentFailure("provider_outcome_unknown")

            try:
                result = run_once(
                    engine,
                    config.scheduler_policy(),
                    token,
                    run_id,
                    task_id,
                    ControlledAgent() if args.action == "controlled-worker" else Failure(),
                    DockerSandbox(os.environ.get("ORBA_TEST_DOCKER")),
                )
            except AgentFailure:
                assert args.action == "controlled-failure"
                result = {"state": "uncertain"}
            result |= {
                "input_class": "controlled_code_not_ai_generation",
                "model_requests": 0,
                "sql": persisted_audit(engine, args.spec),
            }
            with phase(engine) as db:
                alter_worker(db, worker_id, "disable", config.scheduler_policy())
            worker_id = None
            try:
                worker_me(engine, config.scheduler_policy(), token)
            except HTTPException as error:
                assert error.status_code == 401
                result["revoked_worker_rejected"] = True
            else:
                raise AssertionError("Revoked credential remained authorized")
        print(json.dumps(result))
    finally:
        if worker_id:
            with phase(engine) as db:
                alter_worker(db, worker_id, "disable", config.scheduler_policy())
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - protect credentials on failure
        print(json.dumps({"status": "failed", "category": type(error).__name__}))
        raise SystemExit(1)
