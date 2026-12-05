"""User-authorized exact delivery requests and authenticated artifact downloads."""

import hashlib
from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select

from orba.delivery_contract import DeliveryInput, DownloadReceipt
from orba.delivery_models import DeliveryArtifact, DeliveryAttempt, DeliveryEvent, DeliverySpec
from orba.delivery_service import add_event, approve, artifact_is_verified, read_spec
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
        attempt = db.get(DeliveryAttempt, artifact.attempt_id)
        spec = db.get(DeliverySpec, attempt.spec_id)
        events = db.scalars(
            select(DeliveryEvent)
            .where(DeliveryEvent.attempt_id == attempt.id)
            .order_by(DeliveryEvent.sequence)
        ).all()
        if hashlib.sha256(body).hexdigest() != artifact.sha256 or not artifact_is_verified(
            spec, attempt, artifact, events
        ):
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


@router.post("/delivery-artifacts/{artifact_id}/receipt", dependencies=[Depends(csrf_guard)])
def confirm_download(
    project_id: UUID,
    artifact_id: UUID,
    payload: DownloadReceipt,
    request: Request,
    identity: Identity,
    session: DB,
):
    """An authenticated browser report, never authority for QA or task completion."""
    from orba.scheduler_service import coordination, lock_run

    actor, _ = detach(identity, session)
    with phase(request.app.state.engine) as db:
        coordination(db, request.app.state.settings.scheduler_policy())
        authorized_project(db, project_id, actor)
        artifact = db.scalar(
            select(DeliveryArtifact)
            .join(DeliveryAttempt)
            .where(DeliveryArtifact.id == artifact_id, DeliveryAttempt.project_id == project_id)
        )
        if not artifact:
            raise HTTPException(404, "Artifact not found.")
        attempt = db.get(DeliveryAttempt, artifact.attempt_id)
        lock_run(db, attempt.run_id)
        spec = db.get(DeliverySpec, attempt.spec_id)
        events = db.scalars(
            select(DeliveryEvent)
            .where(DeliveryEvent.attempt_id == attempt.id)
            .order_by(DeliveryEvent.sequence)
        ).all()
        if payload.sha256 != artifact.sha256 or not artifact_is_verified(
            spec, attempt, artifact, events
        ):
            raise HTTPException(409, "Download evidence does not match a verified artifact.")
        details = {
            "request_id": str(payload.request_id),
            "actor_id": str(actor),
            "artifact_id": str(artifact.id),
            "sha256": artifact.sha256,
            "observer": "authenticated_browser_report",
        }
        prior = next(
            (
                e
                for e in events
                if e.kind == "download_verified"
                and e.details.get("request_id") == str(payload.request_id)
            ),
            None,
        )
        if prior and prior.details != details:
            raise HTTPException(409, "Download receipt ID belongs to different evidence.")
        if not prior:
            add_event(db, attempt, "download_verified", details=details, observation=True)
        return {
            "download_verified": True,
            "observer": "authenticated_browser_report",
            "task_completion_certified": False,
        }
