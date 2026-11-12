"""Human permission and uncertainty contracts. None accepts execution success."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from orba.pm_schemas import Priority
from orba.scheduler_schemas import Capability, Contract, Counter, Hash, LeaseRead, Positive

ApprovalState = Literal["pending", "approved", "rejected", "revoked", "expired"]
HumanOperation = Literal[
    "project_policy",
    "run_policy",
    "request_approval",
    "decide_approval",
    "pause",
    "resume",
    "cancel",
    "open_reconciliation",
    "decide_reconciliation",
]


class PolicyRules(Contract):
    require_all: StrictBool = False
    categories: Annotated[list[Capability], Field(max_length=8)] = Field(default_factory=list)
    priorities: Annotated[list[Priority], Field(max_length=4)] = Field(default_factory=list)
    task_ids: Annotated[list[UUID], Field(max_length=64)] = Field(default_factory=list)

    @model_validator(mode="after")
    def distinct(self):
        for values in (self.categories, self.priorities, self.task_ids):
            if len(values) != len(set(values)):
                raise ValueError("Policy selectors must be unique.")
        return self


class MutationInput(Contract):
    client_request_id: UUID
    expected_revision: Positive


class PolicyInput(MutationInput):
    rules: PolicyRules
    reviewer_role: Literal["owner", "owner_admin"] = "owner_admin"
    approval_ttl_seconds: Annotated[int, Field(strict=True, ge=2, le=86400)] = 3600


class ProjectPolicyInput(Contract):
    client_request_id: UUID
    expected_policy_version: Counter
    rules: PolicyRules
    reviewer_role: Literal["owner", "owner_admin"] = "owner_admin"
    approval_ttl_seconds: Annotated[int, Field(strict=True, ge=2, le=86400)] = 3600


class ApprovalInput(MutationInput):
    task_id: UUID


class ApprovalDecisionInput(MutationInput):
    expected_approval_revision: Positive
    decision: Literal["approve", "reject", "revoke"]
    justification: Annotated[str, Field(max_length=2000)] = ""


class ReconciliationInput(MutationInput):
    lease_id: UUID
    cause: Literal["operator_uncertainty", "evidence_conflict"]
    justification: Annotated[str, Field(min_length=1, max_length=2000)]

    @model_validator(mode="after")
    def nonblank(self):
        if not self.justification.strip():
            raise ValueError("Explain the uncertain outcome.")
        return self


class ReconciliationDecisionInput(MutationInput):
    expected_case_revision: Positive
    previous_lease_id: UUID
    previous_fence_epoch: Positive
    decision: Literal["keep_blocked", "cancel_remaining", "authorize_redispatch"]
    justification: Annotated[str, Field(min_length=1, max_length=2000)]
    risk_acknowledged: StrictBool

    @model_validator(mode="after")
    def deliberate(self):
        if not self.justification.strip():
            raise ValueError("A human justification is required.")
        if self.decision == "authorize_redispatch" and not self.risk_acknowledged:
            raise ValueError("Explicitly acknowledge possible duplicate external effects.")
        return self


class MutationRead(Contract):
    request_id: UUID
    project_id: UUID
    run_id: UUID | None
    run_revision: Positive | None
    policy_version: Positive | None
    operation: HumanOperation
    resource_id: UUID | None
    replayed: StrictBool
    execution_performed: Literal[False] = False

    @model_validator(mode="after")
    def scope(self):
        if self.operation == "project_policy":
            if (
                self.run_id is not None
                or self.run_revision is not None
                or not self.policy_version
                or not self.resource_id
            ):
                raise ValueError("A project policy result requires its exact policy version.")
        elif self.run_id is None or self.run_revision is None:
            raise ValueError("A run mutation result requires its exact run and revision.")
        return self


class PolicyRead(Contract):
    id: UUID
    workspace_id: UUID
    project_id: UUID
    run_id: UUID | None
    version: Positive
    rules: PolicyRules
    reviewer_role: Literal["owner", "owner_admin"]
    approval_ttl_seconds: Positive
    created_by: UUID
    created_at: AwareDatetime


class AssignmentRead(Contract):
    id: UUID
    run_id: UUID
    project_id: UUID
    workspace_id: UUID
    policy_id: UUID
    policy_version: Positive
    assigned_by: UUID
    run_revision: Positive
    created_at: AwareDatetime


class ApprovalRecord(Contract):
    id: UUID
    run_id: UUID
    project_id: UUID
    workspace_id: UUID
    task_id: UUID
    policy_id: UUID
    policy_version: Positive
    architecture_id: UUID
    architecture_version: Positive
    architecture_revision: Positive
    snapshot_hash: Hash
    task_hash: Hash
    status: ApprovalState
    revision: Positive
    created_by: UUID
    created_at: AwareDatetime
    expires_at: AwareDatetime


class ApprovalDecisionRead(Contract):
    id: UUID
    approval_id: UUID
    run_id: UUID
    project_id: UUID
    decision: Literal["approve", "reject", "revoke", "expire"]
    actor_id: UUID | None
    actor_role: Literal["owner", "admin", "system"]
    justification: str
    expected_revision: Positive
    created_at: AwareDatetime


class ApprovalRead(ApprovalRecord):
    effective_status: ApprovalState
    decisions: list[ApprovalDecisionRead]


class ReconciliationRecord(Contract):
    id: UUID
    run_id: UUID
    project_id: UUID
    workspace_id: UUID
    task_id: UUID
    dispatch_id: UUID
    lease_id: UUID
    worker_id: UUID
    original_fence_epoch: Positive
    cause: str
    status: Literal["open", "redispatch_authorized", "cancelled"]
    revision: Positive
    source_event_id: UUID
    effects_unknown: StrictBool
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def no_execution_proof(self):
        if self.effects_unknown is not True:
            raise ValueError("Human reconciliation cannot establish an execution outcome.")
        return self


class ReconciliationDecisionRead(Contract):
    id: UUID
    case_id: UUID
    run_id: UUID
    project_id: UUID
    decision: Literal["keep_blocked", "cancel_remaining", "authorize_redispatch"]
    actor_id: UUID
    actor_role: Literal["owner", "admin"]
    justification: str
    risk_acknowledged: StrictBool
    recovery_attempt: Counter
    expected_revision: Positive
    created_at: AwareDatetime


class ReconciliationRead(ReconciliationRecord):
    task_key: str
    task_title: str
    worker_name: str
    lease: LeaseRead
    decisions: list[ReconciliationDecisionRead]


class LeaseApprovalRead(Contract):
    lease_id: UUID
    run_id: UUID
    project_id: UUID
    task_id: UUID
    worker_id: UUID
    fence_epoch: Positive
    approval_id: UUID
    policy_id: UUID
    policy_version: Positive
    created_at: AwareDatetime


class TaskGateRead(Contract):
    task_id: UUID
    task_hash: Hash
    required: StrictBool
    reason: str
    current_approval: ApprovalRead | None


class HumanPermissions(Contract):
    configure_policy: StrictBool
    request_approval: StrictBool
    decide_approval: StrictBool
    revoke_approval: StrictBool
    reconcile: StrictBool
    control_run: StrictBool


class HumanControlsRead(Contract):
    run_id: UUID
    run_revision: Positive
    status: Literal["awaiting_executor", "pause_requested", "paused", "cancelled"]
    snapshot_hash: Hash
    observed_at: AwareDatetime
    policy: PolicyRead | None
    task_gates: list[TaskGateRead]
    approvals: list[ApprovalRead]
    reconciliations: list[ReconciliationRead]
    permissions: HumanPermissions
    approval_history_more: StrictBool
    reconciliation_history_more: StrictBool
    execution_performed: Literal[False] = False


class HumanEventDetails(Contract):
    execution_performed: Literal[False] = False
    request_id: UUID | None = None
    policy_id: UUID | None = None
    approval_id: UUID | None = None
    case_id: UUID | None = None
    decision_id: UUID | None = None
    lease_id: UUID | None = None
    dispatch_id: UUID | None = None
    reason: Annotated[str, Field(min_length=1, max_length=64)]
