"""User-authorized exact delivery requests and authenticated artifact downloads."""

import hashlib
from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select

from orba.delivery_contract import DeliveryInput
from orba.delivery_models import DeliveryArtifact, DeliveryAttempt, DeliverySpec
from orba.delivery_service import approve, read_spec
from orba.orchestration_service import get_run
from orba.pm import detach
from orba.security import DB, Identity, authorized_project, csrf_guard
from orba.transactions import db_now, phase

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["Delivery alpha"])
BASE = "/orchestration-runs/{run_id}/deliveries"


@router.get("/delivery-capability")
def capability(project_id: UUID, request: Request, identity: Identity, session: DB):
    authorized_project(session, project_id, identity.user_id)
    config = request.app.state.settings
    return {
        "profile": "python_cli_stdio_v1",
        "model": config.implementation_model,
        "configured": bool(config.implementation_model and config.implementation_api_key),
        "scope": "Single-file Python CLI; selected examples only. No repository integration.",
    }


@router.post(BASE, dependencies=[Depends(csrf_guard)])
def request_delivery(
    project_id: UUID,
    run_id: UUID,
    payload: DeliveryInput,
    request: Request,
    identity: Identity,
    session: DB,
):
    actor, session_id = detach(identity, session)
    return approve(
        request.app.state.engine,
        request.app.state.settings.scheduler_policy(),
        project_id,
        run_id,
        actor,
        session_id,
        payload,
    )


@router.get(BASE)
def deliveries(project_id: UUID, run_id: UUID, request: Request, identity: Identity, session: DB):
    actor, _ = detach(identity, session)
    with phase(request.app.state.engine) as db:
        authorized_project(db, project_id, actor)
        get_run(db, project_id, run_id)
        return {
            "items": [
                read_spec(db, row, request.app.state.settings.artifact_download_days)
                for row in db.scalars(
                    select(DeliverySpec)
                    .where(DeliverySpec.run_id == run_id)
                    .order_by(DeliverySpec.created_at, DeliverySpec.id)
                )
            ]
        }


@router.get("/delivery-artifacts/{artifact_id}")
def download(
    project_id: UUID, artifact_id: UUID, request: Request, identity: Identity, session: DB
):
    actor, _ = detach(identity, session)
    with phase(request.app.state.engine) as db:
        authorized_project(db, project_id, actor)
        artifact = db.scalar(
            select(DeliveryArtifact)
            .join(DeliveryAttempt)
            .where(DeliveryArtifact.id == artifact_id, DeliveryAttempt.project_id == project_id)
        )
        if not artifact:
            raise HTTPException(404, "Artifact not found.")
        if db_now(db) >= artifact.created_at + timedelta(
            days=request.app.state.settings.artifact_download_days
        ):
            raise HTTPException(
                410,
                "The artifact download window has ended. Contact your operator. Delivery history is retained.",
            )
        body = bytes(artifact.body)
        if hashlib.sha256(body).hexdigest() != artifact.sha256:
            raise HTTPException(503, "Artifact integrity check failed.")
        return Response(
            body,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="orba-{artifact.id}.zip"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
                "X-Orba-Artifact-SHA256": artifact.sha256,
            },
        )
