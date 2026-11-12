"""Durable human permission and uncertainty records, never execution evidence."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from orba.db import Base


def project_scope(name):
    return ForeignKeyConstraint(
        ["project_id", "workspace_id"],
        ["projects.id", "projects.workspace_id"],
        name=name,
    )


def run_scope(name):
    return ForeignKeyConstraint(
        ["run_id", "project_id"],
        ["orchestration_runs.id", "orchestration_runs.project_id"],
        name=name,
    )


def task_scope(name):
    return ForeignKeyConstraint(
        ["task_id", "run_id", "project_id"],
        ["orchestration_tasks.id", "orchestration_tasks.run_id", "orchestration_tasks.project_id"],
        name=name,
    )


def policy_scope(name):
    return ForeignKeyConstraint(
        ["policy_id", "policy_version", "project_id", "workspace_id"],
        [
            "approval_policies.id",
            "approval_policies.version",
            "approval_policies.project_id",
            "approval_policies.workspace_id",
        ],
        name=name,
    )


class ApprovalPolicy(Base):
    __tablename__ = "approval_policies"
    __table_args__ = (
        UniqueConstraint(
            "id", "version", "project_id", "workspace_id", name="uq_approval_policy_scope"
        ),
        project_scope("fk_approval_policy_project"),
        run_scope("fk_approval_policy_run"),
        CheckConstraint(
            "version > 0 AND approval_ttl_seconds BETWEEN 2 AND 86400",
            name="approval_policy_bounds",
        ),
        CheckConstraint(
            "reviewer_role IN ('owner','owner_admin')", name="approval_policy_reviewer"
        ),
        CheckConstraint(
            "jsonb_typeof(rules)='object' AND rules ?& ARRAY['require_all','categories','priorities','task_ids'] "
            "AND (rules - ARRAY['require_all','categories','priorities','task_ids'])='{}'::jsonb "
            "AND jsonb_typeof(rules->'require_all')='boolean' "
            "AND jsonb_typeof(rules->'categories')='array' "
            "AND jsonb_typeof(rules->'priorities')='array' "
            "AND jsonb_typeof(rules->'task_ids')='array'",
            name="approval_policy_rules",
        ),
        CheckConstraint(
            "run_id IS NOT NULL OR rules->'task_ids'='[]'::jsonb", name="approval_policy_task_scope"
        ),
        Index(
            "uq_project_approval_policy_version",
            "project_id",
            "version",
            unique=True,
            postgresql_where=text("run_id IS NULL"),
        ),
        Index(
            "uq_run_approval_policy_version",
            "run_id",
            "version",
            unique=True,
            postgresql_where=text("run_id IS NOT NULL"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID]
    project_id: Mapped[UUID]
    run_id: Mapped[UUID | None]
    version: Mapped[int]
    rules: Mapped[dict] = mapped_column(JSONB)
    reviewer_role: Mapped[str] = mapped_column(String(20))
    approval_ttl_seconds: Mapped[int]
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class RunPolicyAssignment(Base):
    __tablename__ = "run_policy_assignments"
    __table_args__ = (
        project_scope("fk_run_policy_project"),
        run_scope("fk_run_policy_run"),
        policy_scope("fk_run_policy_policy"),
        UniqueConstraint("run_id", "run_revision", name="uq_run_policy_revision"),
        CheckConstraint("policy_version > 0 AND run_revision > 0", name="run_policy_counters"),
        Index("ix_run_policy_current", "run_id", "run_revision"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID]
    project_id: Mapped[UUID]
    workspace_id: Mapped[UUID]
    policy_id: Mapped[UUID]
    policy_version: Mapped[int]
    assigned_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    run_revision: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class DispatchApproval(Base):
    __tablename__ = "dispatch_approvals"
    __table_args__ = (
        project_scope("fk_dispatch_approval_project"),
        run_scope("fk_dispatch_approval_run"),
        task_scope("fk_dispatch_approval_task"),
        policy_scope("fk_dispatch_approval_policy"),
        ForeignKeyConstraint(
            ["architecture_id", "project_id"],
            ["architecture_versions.id", "architecture_versions.project_id"],
            name="fk_dispatch_approval_arch",
        ),
        UniqueConstraint("id", "run_id", "project_id", name="uq_dispatch_approval_run"),
        UniqueConstraint(
            "id",
            "task_id",
            "run_id",
            "project_id",
            "policy_id",
            "policy_version",
            name="uq_dispatch_approval_binding",
        ),
        CheckConstraint(
            "status IN ('pending','approved','rejected','revoked','expired')",
            name="dispatch_approval_status",
        ),
        CheckConstraint(
            "revision > 0 AND policy_version > 0 AND architecture_version > 0 AND architecture_revision > 0",
            name="dispatch_approval_versions",
        ),
        CheckConstraint(
            "snapshot_hash ~ '^[0-9a-f]{64}$' AND task_hash ~ '^[0-9a-f]{64}$'",
            name="dispatch_approval_hashes",
        ),
        CheckConstraint("created_at < expires_at", name="dispatch_approval_expiration"),
        Index(
            "uq_active_dispatch_approval",
            "task_id",
            "policy_id",
            unique=True,
            postgresql_where=text("status IN ('pending','approved')"),
        ),
        Index("ix_dispatch_approval_run", "run_id", "created_at", "id"),
        Index("ix_dispatch_approval_expiry", "status", "expires_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID]
    project_id: Mapped[UUID]
    workspace_id: Mapped[UUID]
    task_id: Mapped[UUID]
    policy_id: Mapped[UUID]
    policy_version: Mapped[int]
    architecture_id: Mapped[UUID]
    architecture_version: Mapped[int]
    architecture_revision: Mapped[int]
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    task_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ApprovalDecision(Base):
    __tablename__ = "approval_decisions"
    __table_args__ = (
        run_scope("fk_approval_decision_run"),
        ForeignKeyConstraint(
            ["approval_id", "run_id", "project_id"],
            ["dispatch_approvals.id", "dispatch_approvals.run_id", "dispatch_approvals.project_id"],
            name="fk_approval_decision_request",
        ),
        CheckConstraint(
            "decision IN ('approve','reject','revoke','expire')", name="approval_decision_type"
        ),
        CheckConstraint("expected_revision > 0", name="approval_decision_revision"),
        UniqueConstraint("approval_id", "expected_revision", name="uq_approval_decision_revision"),
        CheckConstraint(
            "(decision='expire' AND actor_role='system' AND actor_id IS NULL) OR (decision!='expire' AND actor_role IN ('owner','admin') AND actor_id IS NOT NULL)",
            name="approval_decision_actor",
        ),
        CheckConstraint(
            "decision!='revoke' OR actor_role='owner'", name="approval_decision_revoker"
        ),
        Index("ix_approval_decision_request", "approval_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    approval_id: Mapped[UUID]
    run_id: Mapped[UUID]
    project_id: Mapped[UUID]
    decision: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    actor_role: Mapped[str] = mapped_column(String(12))
    justification: Mapped[str] = mapped_column(String(2000), default="")
    expected_revision: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class ReconciliationCase(Base):
    __tablename__ = "reconciliation_cases"
    __table_args__ = (
        project_scope("fk_reconciliation_project"),
        run_scope("fk_reconciliation_run"),
        task_scope("fk_reconciliation_task"),
        ForeignKeyConstraint(
            ["dispatch_id", "task_id", "run_id", "project_id"],
            [
                "task_dispatches.id",
                "task_dispatches.task_id",
                "task_dispatches.run_id",
                "task_dispatches.project_id",
            ],
            name="fk_reconciliation_dispatch",
        ),
        ForeignKeyConstraint(
            ["lease_id", "task_id", "run_id", "project_id", "worker_id", "original_fence_epoch"],
            [
                "task_leases.id",
                "task_leases.task_id",
                "task_leases.run_id",
                "task_leases.project_id",
                "task_leases.worker_id",
                "task_leases.fence_epoch",
            ],
            name="fk_reconciliation_lease",
        ),
        UniqueConstraint("lease_id", name="uq_reconciliation_lease"),
        UniqueConstraint("id", "run_id", "project_id", name="uq_reconciliation_run"),
        ForeignKeyConstraint(
            ["source_event_id", "run_id", "project_id", "task_id"],
            [
                "orchestration_events.id",
                "orchestration_events.run_id",
                "orchestration_events.project_id",
                "orchestration_events.task_id",
            ],
            name="fk_reconciliation_cause_event",
        ),
        CheckConstraint(
            "status IN ('open','redispatch_authorized','cancelled')", name="reconciliation_status"
        ),
        CheckConstraint(
            "revision > 0 AND original_fence_epoch > 0", name="reconciliation_counters"
        ),
        CheckConstraint("effects_unknown = true", name="reconciliation_uncertainty"),
        CheckConstraint("length(trim(cause)) BETWEEN 1 AND 64", name="reconciliation_cause"),
        Index("ix_reconciliation_open", "run_id", "status", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID]
    project_id: Mapped[UUID]
    workspace_id: Mapped[UUID]
    task_id: Mapped[UUID]
    dispatch_id: Mapped[UUID]
    lease_id: Mapped[UUID]
    worker_id: Mapped[UUID]
    original_fence_epoch: Mapped[int]
    cause: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="open")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    source_event_id: Mapped[UUID]
    effects_unknown: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class ReconciliationDecision(Base):
    __tablename__ = "reconciliation_decisions"
    __table_args__ = (
        run_scope("fk_recovery_decision_run"),
        ForeignKeyConstraint(
            ["case_id", "run_id", "project_id"],
            [
                "reconciliation_cases.id",
                "reconciliation_cases.run_id",
                "reconciliation_cases.project_id",
            ],
            name="fk_recovery_decision_case",
        ),
        CheckConstraint(
            "decision IN ('keep_blocked','cancel_remaining','authorize_redispatch')",
            name="recovery_decision_type",
        ),
        CheckConstraint("actor_role IN ('owner','admin')", name="recovery_decision_role"),
        UniqueConstraint("case_id", "expected_revision", name="uq_recovery_decision_revision"),
        CheckConstraint(
            "length(trim(justification)) BETWEEN 1 AND 2000", name="recovery_justification"
        ),
        CheckConstraint(
            "recovery_attempt BETWEEN 0 AND 2 AND expected_revision > 0",
            name="recovery_decision_counters",
        ),
        CheckConstraint(
            "decision!='authorize_redispatch' OR (risk_acknowledged AND recovery_attempt BETWEEN 1 AND 2)",
            name="recovery_risk_acceptance",
        ),
        Index("ix_recovery_decision_case", "case_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    case_id: Mapped[UUID]
    run_id: Mapped[UUID]
    project_id: Mapped[UUID]
    decision: Mapped[str] = mapped_column(String(32))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    actor_role: Mapped[str] = mapped_column(String(12))
    justification: Mapped[str] = mapped_column(String(2000))
    risk_acknowledged: Mapped[bool] = mapped_column(Boolean)
    recovery_attempt: Mapped[int]
    expected_revision: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class HumanMutationReceipt(Base):
    __tablename__ = "human_mutation_receipts"
    __table_args__ = (
        run_scope("fk_human_receipt_run"),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_human_receipt_project"),
        UniqueConstraint(
            "project_id", "actor_id", "client_request_id", name="uq_human_mutation_request"
        ),
        CheckConstraint(
            "(run_id IS NULL) = (operation='project_policy')", name="human_receipt_scope"
        ),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="human_receipt_hash"),
        CheckConstraint("jsonb_typeof(response)='object'", name="human_receipt_response"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID | None]
    project_id: Mapped[UUID]
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    client_request_id: Mapped[UUID]
    operation: Mapped[str] = mapped_column(String(40))
    request_hash: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class LeaseApprovalRecord(Base):
    __tablename__ = "lease_approval_records"
    __table_args__ = (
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
            name="fk_lease_approval_lease",
        ),
        ForeignKeyConstraint(
            ["approval_id", "task_id", "run_id", "project_id", "policy_id", "policy_version"],
            [
                "dispatch_approvals.id",
                "dispatch_approvals.task_id",
                "dispatch_approvals.run_id",
                "dispatch_approvals.project_id",
                "dispatch_approvals.policy_id",
                "dispatch_approvals.policy_version",
            ],
            name="fk_lease_approval_request",
        ),
        CheckConstraint("policy_version > 0 AND fence_epoch > 0", name="lease_approval_counters"),
    )
    lease_id: Mapped[UUID] = mapped_column(primary_key=True)
    run_id: Mapped[UUID]
    project_id: Mapped[UUID]
    task_id: Mapped[UUID]
    worker_id: Mapped[UUID]
    fence_epoch: Mapped[int]
    approval_id: Mapped[UUID]
    policy_id: Mapped[UUID]
    policy_version: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
