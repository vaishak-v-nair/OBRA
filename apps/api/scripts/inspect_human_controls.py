"""Independent Stage05C SQL audit; read only, guarded isolated PostgreSQL only."""

import argparse
import json
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from orba.db import make_engine
from orba.human_control_models import (
    ApprovalDecision,
    ApprovalPolicy,
    DispatchApproval,
    HumanMutationReceipt,
    LeaseApprovalRecord,
    ReconciliationCase,
    ReconciliationDecision,
    RunPolicyAssignment,
)
from orba.human_control_schemas import (
    ApprovalDecisionRead,
    ApprovalRecord,
    AssignmentRead,
    LeaseApprovalRead,
    MutationRead,
    PolicyRead,
    ReconciliationDecisionRead,
    ReconciliationRecord,
)
from orba.models import WorkspaceMember
from orba.orchestration_models import OrchestrationRun
from orba.transactions import db_now
from scripts.inspect_scheduler import inspect as inspect_scheduler
from scripts.prepare_tests import TEST_URL
from scripts.test_database import guard_test_url


def inspect(run_id):
    guard_test_url(TEST_URL)
    scheduler = inspect_scheduler(run_id)
    engine = make_engine(TEST_URL)
    try:
        with Session(engine) as db, db.begin():
            db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            run = db.get(OrchestrationRun, run_id)
            if not run or run.revision != scheduler["run_revision_rechecked"]:
                raise ValueError(
                    "Run changed between independent SQL reads; explicitly inspect again."
                )
            result = {}
            for key, model, schema in (
                ("policies", ApprovalPolicy, PolicyRead),
                ("assignments", RunPolicyAssignment, AssignmentRead),
                ("approvals", DispatchApproval, ApprovalRecord),
                ("approval_decisions", ApprovalDecision, ApprovalDecisionRead),
                ("reconciliations", ReconciliationCase, ReconciliationRecord),
                ("recovery_decisions", ReconciliationDecision, ReconciliationDecisionRead),
                ("lease_approvals", LeaseApprovalRecord, LeaseApprovalRead),
            ):
                # Project policies can be inherited by this exact run. Include
                # referenced policies, not unrelated project policy versions.
                query = select(model).where(model.run_id == run_id)
                if model is ApprovalPolicy:
                    query = select(model).where(
                        model.id.in_(
                            select(RunPolicyAssignment.policy_id).where(
                                RunPolicyAssignment.run_id == run_id
                            )
                        )
                    )
                result[key] = [
                    schema.model_validate(row, from_attributes=True).model_dump(mode="json")
                    for row in db.scalars(
                        query.order_by(model.created_at, *model.__mapper__.primary_key)
                    )
                ]
            receipts = db.scalars(
                select(HumanMutationReceipt)
                .where(HumanMutationReceipt.run_id == run_id)
                .order_by(HumanMutationReceipt.created_at)
            ).all()
            result["mutation_receipts"] = [
                {
                    "id": str(row.id),
                    "project_id": str(row.project_id),
                    "run_id": str(row.run_id),
                    "actor_id": str(row.actor_id),
                    "client_request_id": str(row.client_request_id),
                    "operation": row.operation,
                    "request_hash": row.request_hash,
                    "response": MutationRead.model_validate(row.response).model_dump(mode="json"),
                    "created_at": row.created_at.isoformat(),
                }
                for row in receipts
            ]
            result["reviewer_memberships"] = [
                {
                    "user_id": str(row.user_id),
                    "workspace_id": str(row.workspace_id),
                    "role": row.role,
                }
                for row in db.scalars(
                    select(WorkspaceMember)
                    .where(WorkspaceMember.workspace_id == run.workspace_id)
                    .order_by(WorkspaceMember.user_id)
                )
            ]
            result.update(
                scheduler=scheduler,
                run_revision_rechecked=run.revision,
                inspected_at=db_now(db).isoformat(),
            )
            return result
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=UUID, required=True)
    print(json.dumps(inspect(parser.parse_args().run)))
