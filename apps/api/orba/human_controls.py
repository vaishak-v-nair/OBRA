"""Authenticated human-control routes. Worker Bearer credentials confer no role."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from orba.human_control_models import ApprovalPolicy
from orba.human_control_schemas import (
    ApprovalDecisionInput,
    ApprovalInput,
    ApprovalRead,
    HumanControlsRead,
    MutationInput,
    MutationRead,
    PolicyInput,
    PolicyRead,
    ProjectPolicyInput,
    ReconciliationDecisionInput,
    ReconciliationInput,
    ReconciliationRead,
)
from orba.human_control_service import mutate, read_controls, recover_mutation
from orba.orchestration_service import get_run
from orba.pm import detach
from orba.pm_schemas import Page
from orba.security import DB, Identity, authorized_project, csrf_guard
from orba.transactions import phase

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["Human controls"])
BASE = "/orchestration-runs/{run_id}"


@router.get("/approval-policy", response_model=PolicyRead | None)
def project_policy(project_id: UUID, request: Request, identity: Identity, session: DB):
    actor, _ = detach(identity, session)
    with phase(request.app.state.engine) as db:
        authorized_project(db, project_id, actor)
        row = db.scalar(
            select(ApprovalPolicy)
            .where(ApprovalPolicy.project_id == project_id, ApprovalPolicy.run_id.is_(None))
            .order_by(ApprovalPolicy.version.desc())
            .limit(1)
        )
        return PolicyRead.model_validate(row, from_attributes=True) if row else None


@router.post("/approval-policy", response_model=MutationRead, dependencies=[Depends(csrf_guard)])
def save_project_policy(
    project_id: UUID, payload: ProjectPolicyInput, request: Request, identity: Identity, session: DB
):
    actor, session_id = detach(identity, session)
    return mutate(
        request.app.state.engine,
        request.app.state.settings.scheduler_policy(),
        project_id,
        None,
        actor,
        session_id,
        "project_policy",
        payload,
    )


@router.get(BASE + "/human-controls", response_model=HumanControlsRead)
def controls(project_id: UUID, run_id: UUID, request: Request, identity: Identity, session: DB):
    actor, _ = detach(identity, session)
    with phase(request.app.state.engine) as db:
        authorized_project(db, project_id, actor)
        return read_controls(db, get_run(db, project_id, run_id), actor)


@router.get(BASE + "/human-mutations/{request_id}", response_model=MutationRead)
def recovery(
    project_id: UUID,
    run_id: UUID,
    request_id: UUID,
    request: Request,
    identity: Identity,
    session: DB,
):
    actor, _ = detach(identity, session)
    with phase(request.app.state.engine) as db:
        return recover_mutation(db, project_id, run_id, actor, request_id)


def apply(request, identity, session, project_id, run_id, operation, payload, target=None):
    actor, session_id = detach(identity, session)
    return mutate(
        request.app.state.engine,
        request.app.state.settings.scheduler_policy(),
        project_id,
        run_id,
        actor,
        session_id,
        operation,
        payload,
        target,
    )


@router.post(
    BASE + "/approval-policy", response_model=MutationRead, dependencies=[Depends(csrf_guard)]
)
def save_run_policy(
    project_id: UUID,
    run_id: UUID,
    payload: PolicyInput,
    request: Request,
    identity: Identity,
    session: DB,
):
    return apply(request, identity, session, project_id, run_id, "run_policy", payload)


@router.post(BASE + "/approvals", response_model=MutationRead, dependencies=[Depends(csrf_guard)])
def request_approval(
    project_id: UUID,
    run_id: UUID,
    payload: ApprovalInput,
    request: Request,
    identity: Identity,
    session: DB,
):
    return apply(request, identity, session, project_id, run_id, "request_approval", payload)


@router.post(
    BASE + "/approvals/{approval_id}/decide",
    response_model=MutationRead,
    dependencies=[Depends(csrf_guard)],
)
def decide_approval(
    project_id: UUID,
    run_id: UUID,
    approval_id: UUID,
    payload: ApprovalDecisionInput,
    request: Request,
    identity: Identity,
    session: DB,
):
    return apply(
        request, identity, session, project_id, run_id, "decide_approval", payload, approval_id
    )


@router.post(BASE + "/pause", response_model=MutationRead, dependencies=[Depends(csrf_guard)])
def pause(
    project_id: UUID,
    run_id: UUID,
    payload: MutationInput,
    request: Request,
    identity: Identity,
    session: DB,
):
    return apply(request, identity, session, project_id, run_id, "pause", payload)


@router.post(BASE + "/resume", response_model=MutationRead, dependencies=[Depends(csrf_guard)])
def resume(
    project_id: UUID,
    run_id: UUID,
    payload: MutationInput,
    request: Request,
    identity: Identity,
    session: DB,
):
    return apply(request, identity, session, project_id, run_id, "resume", payload)


@router.post(
    BASE + "/reconciliations", response_model=MutationRead, dependencies=[Depends(csrf_guard)]
)
def open_case(
    project_id: UUID,
    run_id: UUID,
    payload: ReconciliationInput,
    request: Request,
    identity: Identity,
    session: DB,
):
    return apply(request, identity, session, project_id, run_id, "open_reconciliation", payload)


@router.post(
    BASE + "/reconciliations/{case_id}/decide",
    response_model=MutationRead,
    dependencies=[Depends(csrf_guard)],
)
def decide_case(
    project_id: UUID,
    run_id: UUID,
    case_id: UUID,
    payload: ReconciliationDecisionInput,
    request: Request,
    identity: Identity,
    session: DB,
):
    return apply(
        request, identity, session, project_id, run_id, "decide_reconciliation", payload, case_id
    )


@router.get(BASE + "/approvals", response_model=Page[ApprovalRead])
def approvals(
    project_id: UUID,
    run_id: UUID,
    request: Request,
    identity: Identity,
    session: DB,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    from orba.human_control_models import DispatchApproval
    from orba.human_control_service import approval_read
    from orba.transactions import db_now

    actor, _ = detach(identity, session)
    with phase(request.app.state.engine) as db:
        authorized_project(db, project_id, actor)
        get_run(db, project_id, run_id)
        rows = db.scalars(
            select(DispatchApproval)
            .where(DispatchApproval.run_id == run_id)
            .order_by(
                DispatchApproval.status.in_(("pending", "approved")).desc(),
                DispatchApproval.created_at.desc(),
                DispatchApproval.id.desc(),
            )
            .offset(offset)
            .limit(limit + 1)
        ).all()
        return {
            "items": [approval_read(db, row, db_now(db)) for row in rows[:limit]],
            "limit": limit,
            "offset": offset,
            "next_offset": offset + limit if len(rows) > limit else None,
        }


@router.get(BASE + "/reconciliations", response_model=Page[ReconciliationRead])
def reconciliations(
    project_id: UUID,
    run_id: UUID,
    request: Request,
    identity: Identity,
    session: DB,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    actor, _ = detach(identity, session)
    with phase(request.app.state.engine) as db:
        authorized_project(db, project_id, actor)
        # Complete case histories use the same authoritative projection; pagination
        # is applied before projection by read_controls' dedicated case offset.
        result = read_controls(
            db, get_run(db, project_id, run_id), actor, case_offset=offset, case_limit=limit
        )
        return {
            "items": result.reconciliations,
            "limit": limit,
            "offset": offset,
            "next_offset": offset + limit if result.reconciliation_history_more else None,
        }
