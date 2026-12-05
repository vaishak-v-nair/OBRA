"""Durable execution request, actual attempt history, and small immutable artifacts."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orba.db import Base


class DeliverySpec(Base):
    __tablename__ = "delivery_specs"
    __table_args__ = (
        UniqueConstraint("task_id", name="uq_delivery_task"),
        UniqueConstraint("project_id", "actor_id", "request_id", name="uq_delivery_request"),
        UniqueConstraint("id", "task_id", "run_id", "project_id", name="uq_delivery_scope"),
        ForeignKeyConstraint(
            ["task_id", "run_id", "project_id"],
            [
                "orchestration_tasks.id",
                "orchestration_tasks.run_id",
                "orchestration_tasks.project_id",
            ],
            name="fk_delivery_task",
        ),
        ForeignKeyConstraint(
            ["project_id", "workspace_id"],
            ["projects.id", "projects.workspace_id"],
            name="fk_delivery_workspace",
        ),
        CheckConstraint(
            "spec_hash ~ '^[0-9a-f]{64}$' AND source_hash ~ '^[0-9a-f]{64}$'", name="delivery_hash"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    task_id: Mapped[UUID]
    run_id: Mapped[UUID]
    project_id: Mapped[UUID]
    workspace_id: Mapped[UUID]
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    request_id: Mapped[UUID]
    request_hash: Mapped[str] = mapped_column(String(64))
    source_hash: Mapped[str] = mapped_column(String(64))
    spec_hash: Mapped[str] = mapped_column(String(64))
    contract: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DeliveryAttempt(Base):
    __tablename__ = "delivery_attempts"
    __table_args__ = (
        UniqueConstraint("spec_id", name="uq_delivery_attempt_once"),
        UniqueConstraint("lease_id", name="uq_delivery_attempt_lease"),
        ForeignKeyConstraint(
            ["spec_id", "task_id", "run_id", "project_id"],
            [
                "delivery_specs.id",
                "delivery_specs.task_id",
                "delivery_specs.run_id",
                "delivery_specs.project_id",
            ],
            name="fk_delivery_attempt_spec",
        ),
        ForeignKeyConstraint(
            ["lease_id", "task_id", "run_id", "project_id", "worker_id", "fence_epoch"],
            [
                "task_leases.id",
                "task_leases.task_id",
                "task_leases.run_id",
                "task_leases.project_id",
                "task_leases.worker_id",
                "task_leases.fence_epoch",
            ],
            name="fk_delivery_attempt_lease",
        ),
        CheckConstraint(
            "state IN ('provider_reserved','code_received','qa_running','checks_passed','checks_failed','failed','uncertain')",
            name="delivery_attempt_state",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    spec_id: Mapped[UUID]
    task_id: Mapped[UUID]
    run_id: Mapped[UUID]
    project_id: Mapped[UUID]
    lease_id: Mapped[UUID]
    worker_id: Mapped[UUID]
    fence_epoch: Mapped[int]
    state: Mapped[str] = mapped_column(String(32))
    error_code: Mapped[str | None] = mapped_column(String(64))
    provider: Mapped[dict | None] = mapped_column(JSONB)
    qa: Mapped[dict | None] = mapped_column(JSONB)
    source: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class DeliveryEvent(Base):
    __tablename__ = "delivery_events"
    __table_args__ = (
        UniqueConstraint("attempt_id", "sequence", name="uq_delivery_event_sequence"),
        CheckConstraint("sequence > 0", name="delivery_event_sequence"),
        CheckConstraint(
            "kind IN ('provider_reserved','code_received','qa_running','checks_passed','checks_failed','failed','uncertain','generation_requested','files_materialized','execution_started','execution_finished','qa_completed','download_verified')",
            name="delivery_event_kind",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("delivery_attempts.id"))
    sequence: Mapped[int]
    kind: Mapped[str] = mapped_column(String(32))
    details: Mapped[dict | None] = mapped_column(JSONB)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class DeliveryArtifact(Base):
    __tablename__ = "delivery_artifacts"
    __table_args__ = (
        UniqueConstraint("attempt_id", name="uq_delivery_artifact_attempt"),
        CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$' AND octet_length(body) BETWEEN 1 AND 131072",
            name="delivery_artifact_size_hash",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    attempt_id: Mapped[UUID] = mapped_column(ForeignKey("delivery_attempts.id"))
    sha256: Mapped[str] = mapped_column(String(64))
    body: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
