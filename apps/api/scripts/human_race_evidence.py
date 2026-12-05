"""Typed required PostgreSQL contention artifacts; no absence-equals-absence proof."""

from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool

from scripts.orchestration_proof import Count, EvidenceModel, Positive
from scripts.verification import EvidenceError

Dispatch = tuple[UUID, Annotated[str, Field(min_length=1)], Count, Count]


class PublicationSQL(EvidenceModel):
    leases: Count
    handoffs: Count
    claim_receipts: Count
    dispatches: list[Dispatch]


class ExpirationRace(EvidenceModel):
    holder_pid: Positive
    claim_pid: Positive
    wait_event: Annotated[str, Field(min_length=1)]
    started_at: AwareDatetime
    approval_expires_at: AwareDatetime
    released_at: AwareDatetime
    response_status: Positive
    before_sql: PublicationSQL
    after_sql: PublicationSQL
    execution_performed: StrictBool


class TransitionRace(EvidenceModel):
    holder_pid: Positive
    claim_pid: Positive
    wait_event: Annotated[str, Field(min_length=1)]
    response_status: Positive
    sql: PublicationSQL
    execution_performed: StrictBool


class ResumeCancelRace(EvidenceModel):
    statuses: Annotated[list[Positive], Field(min_length=2, max_length=2)]
    run_id: UUID
    final_status: str
    sql: PublicationSQL
    execution_performed: StrictBool


class RecoveryRace(EvidenceModel):
    statuses: Annotated[list[Positive], Field(min_length=2, max_length=2)]
    run_id: UUID
    case_id: UUID
    old_lease_id: UUID
    new_lease_id: UUID
    old_epoch: Positive
    new_epoch: Positive
    new_state: str
    recovery_decisions: Positive
    stale_status: Positive
    ack_status: Positive
    execution_performed: StrictBool


HUMAN_RACE_FILES = (
    "approval-expiry-workspace.json",
    "approval-expiry-approval.json",
    "approval-expiry-task_fk.json",
    "revoke-claim.json",
    "pause-claim.json",
    "cancel-claim.json",
    "human-resume-cancel.json",
    "human-recovery-stale.json",
)


def validate_races(directory):
    result = {}
    try:
        for name in HUMAN_RACE_FILES:
            schema = (
                ExpirationRace
                if name.startswith("approval-expiry-")
                else ResumeCancelRace
                if name == "human-resume-cancel.json"
                else RecoveryRace
                if name == "human-recovery-stale.json"
                else TransitionRace
            )
            proof = schema.model_validate_json((directory / name).read_text(encoding="utf-8"))
            if proof.execution_performed:
                raise ValueError("A contention record fabricated execution.")
            if isinstance(proof, RecoveryRace):
                if not (
                    sorted(proof.statuses) == [200, 409]
                    and proof.stale_status == 409
                    and proof.ack_status == 200
                    and proof.new_epoch > proof.old_epoch
                    and proof.old_lease_id != proof.new_lease_id
                    and proof.new_state == "acknowledged"
                    and proof.recovery_decisions == 1
                ):
                    raise ValueError("Recovery/fencing race outcome is contradictory.")
                result[name] = proof.model_dump(mode="json")
                continue
            if isinstance(proof, ResumeCancelRace):
                if sorted(proof.statuses) != [200, 409] or proof.final_status != "cancelled":
                    raise ValueError("Resume/cancel race did not preserve terminal cancellation.")
                sql = proof.sql
            elif proof.holder_pid == proof.claim_pid:
                raise ValueError("No distinct contending PostgreSQL claim process.")
            elif isinstance(proof, ExpirationRace):
                if not (
                    proof.started_at < proof.approval_expires_at <= proof.released_at
                    and proof.response_status == 409
                    and proof.before_sql == proof.after_sql
                ):
                    raise ValueError("Expiry did not occur during the observed lock wait.")
                sql = proof.after_sql
            else:
                if proof.response_status not in (204, 409):
                    raise ValueError("Waiting claim was not rejected after a committed transition.")
                sql = proof.sql
            if sql.leases or sql.handoffs or sql.claim_receipts:
                raise ValueError("Rejected publication left valid ownership records.")
            result[name] = proof.model_dump(mode="json")
        return result
    except (OSError, ValueError, TypeError):
        raise EvidenceError(
            "Required real PostgreSQL human-control race evidence is missing or invalid."
        ) from None
