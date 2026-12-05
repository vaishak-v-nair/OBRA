"""Guarded human-authored CSV planning fixtures. No model, approval or executor."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from orba.architect_repository import create_architecture
from orba.architect_schemas import ArchitectureDocument
from orba.db import make_engine
from orba.pm_models import ProductPlan
from orba.pm_repository import create_plan
from orba.pm_schemas import ProductDocument
from orba.pm_service import lock_project
from orba.transactions import phase
from scripts.architect_sample import controlled_document
from scripts.pm_sample import human_document
from scripts.prepare_tests import TEST_URL
from scripts.test_database import guard_test_url

TASK = json.loads((Path(__file__).parent / "fixtures/csv-summary.json").read_text())


def plan(actor):
    data = human_document(actor).model_dump(mode="json")
    for key in ["product_name", "summary", "problem_statement", "proposed_solution"]:
        data[key]["text"] = TASK["title"] if key == "product_name" else TASK["requirements"]
    for key in ["target_users", "user_goals", "in_scope", "functional_requirements"]:
        data[key][0]["text"] = TASK["requirements"]
    data["epics"][0].update(title="CSV CLI", goal=TASK["title"])
    story = data["epics"][0]["stories"][0]
    story.update(
        title=TASK["title"],
        statement="As a CSV user, I want a deterministic expense summary CLI, so that I can review per-category totals with explicit input errors.",
        description=TASK["requirements"],
    )
    story["acceptance_criteria"][0].update(
        given="A CSV input from the frozen contract",
        when="The CLI is run in isolation",
        then="The CLI satisfies the frozen CSV inputs, expected outputs and failure exits. Broader task acceptance remains unassessed.",
    )
    return ProductDocument.model_validate(data)


def architecture():
    data = controlled_document().model_dump(mode="json")
    data["overview"].update(
        title=TASK["title"],
        summary=TASK["requirements"],
        design_goals=[TASK["title"]],
        constraints=["Python 3.12 standard library CLI only"],
    )
    data["technologies"][0].update(
        technology="Python 3.12",
        responsibility="CSV aggregation CLI",
        reason="Standard-library deterministic Decimal and CSV support",
        alternatives=["None in this profile"],
    )
    data["components"][0].update(
        name="CSV summarizer",
        responsibility=TASK["requirements"],
        inputs=["stdin CSV"],
        outputs=["stdout JSON or explicit error"],
    )
    data["database_design"].update(
        notes="No application database is needed by this CLI.", entities=[], relationships=[]
    )
    data["api_design"].update(notes="No HTTP API; stdin/stdout only.", endpoints=[])
    data["tasks"] = [data["tasks"][0]]
    data["tasks"][0].update(
        title=TASK["title"],
        description=TASK["requirements"],
        scope="One dependency-free Python CLI",
        deliverables=["main.py", "README.md"],
        acceptance_criteria=[TASK["requirements"]],
    )
    return ArchitectureDocument.model_validate(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan", "architecture"])
    parser.add_argument("--project", type=UUID, required=True)
    parser.add_argument("--actor", type=UUID, required=True)
    args = parser.parse_args()
    guard_test_url(TEST_URL)
    engine = make_engine(TEST_URL)
    try:
        with phase(engine) as db:
            lock_project(db, args.project, args.actor)
            if args.action == "plan":
                row = create_plan(db, args.project, args.actor, plan(args.actor))
            else:
                source = db.scalar(
                    select(ProductPlan).where(
                        ProductPlan.project_id == args.project, ProductPlan.state == "approved"
                    )
                )
                if not source or not source.approved_by:
                    raise ValueError("A real approved same-project PRD is required.")
                row = create_architecture(db, args.project, args.actor, source, architecture())
            print(
                json.dumps(
                    {
                        "id": str(row.id),
                        "origin": "human_authored_csv_test_fixture",
                        "model_requests": 0,
                    }
                )
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
