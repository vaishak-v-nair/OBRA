"""Trusted operator worker: one exact task, one durable provider reservation."""

import threading
from uuid import UUID, uuid4

from fastapi import HTTPException

from orba.delivery_contract import CheckCase, CodeBundle
from orba.delivery_sandbox import SandboxError
from orba.delivery_service import (
    make_archive,
    observe_step,
    owned,
    publish_step,
    record_failure,
    reserve,
)
from orba.implementation_agent import AgentFailure
from orba.pm_errors import PMError
from orba.scheduler_schemas import Claim, Heartbeat, LeaseOperation
from orba.scheduler_service import claim, lease_operation, publication_guard, tick, worker_me
from orba.transactions import phase


def run_once(engine, policy, token, run_id, task_id, agent, sandbox, *, stop=None):
    # Check runtime before acquiring ownership or reserving a paid allowance.
    sandbox.check()
    worker = worker_me(engine, policy, token)
    if worker["worker_type"] != "implementation_cli":
        raise ValueError("execution_worker_required")
    tick(engine, policy, uuid4())
    handoff, created = claim(
        engine, policy, token, Claim(request_id=uuid4(), run_id=run_id, task_id=task_id)
    )
    if not handoff:
        raise ValueError("no_authorized_delivery_available")
    manifest = handoff["manifest"]
    if not created or manifest["contract_version"] != 2 or str(manifest["task_id"]) != str(task_id):
        raise ValueError("execution_handoff_invalid")
    lease_id = UUID(handoff["lease"]["id"])
    operation = {
        "fence_epoch": manifest["fence_epoch"],
        "contract_version": 2,
        "manifest_checksum": manifest["checksum"],
    }
    lease_operation(engine, policy, token, lease_id, LeaseOperation(**operation), "acknowledge")
    attempt_id, spec = reserve(engine, policy, token, lease_id)
    attempt_id = UUID(attempt_id)
    ended = threading.Event()
    ownership_lost = stop or threading.Event()
    deadline = threading.Timer(95, ownership_lost.set)
    deadline.daemon = True
    deadline.start()

    def keepalive():
        while not ended.wait(policy.heartbeat_seconds + 0.05):
            if ownership_lost.is_set():
                return
            try:
                lease_operation(
                    engine,
                    policy,
                    token,
                    lease_id,
                    Heartbeat(**operation, request_id=uuid4()),
                    "heartbeat",
                )
            except Exception:  # noqa: BLE001 - trust boundary: discard private exception bodies
                ownership_lost.set()
                return

    thread = threading.Thread(target=keepalive, daemon=True)
    thread.start()

    def authorize():
        with phase(engine) as db:
            lease, run, task = owned(db, policy, token, lease_id)
            publication_guard(
                db,
                token,
                run=run,
                capability=task.definition["category"],
                ownership_deadline=lease.expires_at,
                admission_task=task,
            )

    def observe(kind, details):
        observe_step(engine, policy, token, lease_id, attempt_id, kind, details)

    try:
        if ownership_lost.is_set():
            raise SandboxError("ownership_lost")
        origin = getattr(agent, "source_kind", "unclassified")
        bundle, provider = agent.generate(
            spec,
            on_request=lambda: observe(
                "generation_requested", {"source_kind": origin, "boundary": "adapter_invocation"}
            ),
        )
        bundle = CodeBundle.model_validate(bundle.model_dump())
        if ownership_lost.is_set():
            raise SandboxError("ownership_lost")
        publish_step(
            engine,
            policy,
            token,
            lease_id,
            attempt_id,
            "code_received",
            provider=provider,
            bundle=bundle,
            origin=origin,
        )
        publish_step(engine, policy, token, lease_id, attempt_id, "qa_running")
        report = sandbox.verify(
            bundle,
            [CheckCase.model_validate(c) for c in spec["checks"]],
            stop=ownership_lost,
            authorize=authorize,
            observe=observe,
        )
        archive = (
            make_archive(bundle, spec, attempt_id, report, origin=origin)
            if report.all_checks_passed
            else None
        )
        publish_step(
            engine,
            policy,
            token,
            lease_id,
            attempt_id,
            "checks_passed" if report.all_checks_passed else "checks_failed",
            qa=report,
            archive=archive,
        )
        return {
            "attempt_id": str(attempt_id),
            "state": "checks_passed" if report.all_checks_passed else "checks_failed",
            "scope": "human_approved_examples_only",
            "broader_acceptance": "unassessed",
        }
    except BaseException as exc:
        if isinstance(exc, AgentFailure):
            code = str(exc)
        elif isinstance(exc, (HTTPException, PMError)):
            code = "ownership_lost"
        elif isinstance(exc, SandboxError):
            code = "ownership_lost" if str(exc) == "ownership_lost" else "sandbox_failed"
        elif isinstance(exc, (ValueError, TypeError, AttributeError)):
            code = "verification_evidence_invalid"
        else:
            code = "worker_interrupted"
        record_failure(engine, policy, attempt_id, code)
        raise
    finally:
        deadline.cancel()
        ended.set()
        thread.join(timeout=5)
