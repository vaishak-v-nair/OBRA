"""False-success regressions at real PostgreSQL delivery boundaries. No AI calls."""

import copy
import hashlib
from datetime import timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from pydantic import SecretStr
from sqlalchemy import select

from orba.config import Settings
from orba.delivery_contract import CheckCase
from orba.delivery_models import DeliveryArtifact, DeliveryAttempt, DeliveryEvent, DeliverySpec
from orba.delivery_service import make_archive, observe_step, publish_step, reserve
from orba.delivery_worker import run_once
from orba.implementation_agent import PROMPT_HASH, AgentFailure, GeminiImplementationAgent
from orba.pm_errors import PMError
from orba.scheduler_models import TaskLease
from orba.scheduler_schemas import Claim, LeaseOperation
from orba.scheduler_service import claim, lease_operation, tick, worker_me
from orba.transactions import db_now, phase
from tests.pm_support import seed
from tests.test_delivery_alpha import ControlledAgent, sandbox, setup_delivery


def reserved(client):
    _, run, _, body, _, _, token = setup_delivery(client)
    engine, policy = client.app.state.engine, client.app.state.settings.scheduler_policy()
    worker_me(engine, policy, token)
    tick(engine, policy, uuid4())
    handoff, _ = claim(
        engine, policy, token, Claim(request_id=uuid4(), run_id=run["id"], task_id=body["task_id"])
    )
    lease_id = UUID(handoff["lease"]["id"])
    lease_operation(
        engine,
        policy,
        token,
        lease_id,
        LeaseOperation(
            contract_version=2,
            fence_epoch=handoff["manifest"]["fence_epoch"],
            manifest_checksum=handoff["manifest"]["checksum"],
        ),
        "acknowledge",
    )
    attempt_id, _ = reserve(engine, policy, token, lease_id)
    bundle, provider = ControlledAgent().generate({"model": "gemini-test-explicit"})
    observe_step(
        engine,
        policy,
        token,
        lease_id,
        UUID(attempt_id),
        "generation_requested",
        {"source_kind": "controlled_source", "boundary": "adapter_invocation"},
    )
    publish_step(
        engine,
        policy,
        token,
        lease_id,
        UUID(attempt_id),
        "code_received",
        bundle=bundle,
        provider=provider,
        origin="controlled_source",
    )
    publish_step(engine, policy, token, lease_id, UUID(attempt_id), "qa_running")
    return engine, policy, token, lease_id, UUID(attempt_id)


def test_terminal_success_without_qa_cannot_be_published(client):
    args = reserved(client)
    with pytest.raises(ValueError):
        publish_step(*args, "checks_passed")
    with phase(args[0]) as db:
        assert db.get(DeliveryAttempt, args[-1]).state == "qa_running"
        assert db.scalar(select(DeliveryArtifact)) is None


def test_complete_real_qa_cannot_certify_missing_wrong_or_forged_evidence(client):
    args = reserved(client)
    engine, _, _, _, attempt_id = args
    with phase(engine) as db:
        attempt = db.get(DeliveryAttempt, attempt_id)
        spec = db.get(DeliverySpec, attempt.spec_id).contract
    bundle, _ = ControlledAgent().generate(spec)
    report = sandbox().verify(
        bundle,
        [CheckCase.model_validate(c) for c in spec["checks"]],
        observe=lambda k, d: observe_step(*args, k, d),
    )
    mutations = [
        (lambda d: d.update(results=[]), "every mandatory check"),
        (lambda d: d.update(checks_sha256="0" * 64), "different approved contract"),
        (lambda d: d["source_hashes"].update({"main.py": "0" * 64}), "materialization"),
        (lambda d: d["results"][0].update(container_started=False), "Actual execution"),
        (lambda d: d["results"][0].update(status="skipped"), "literal"),
        (lambda d: d["results"][0].update(observed_exit_code=True), "integer"),
        (lambda d: d["results"][0].update(stdout_sha256="0" * 64), "assertion disagrees"),
        (
            lambda d: d["results"][0]["execution"]["source_hashes"].update({"main.py": "0" * 64}),
            "different input/source",
        ),
    ]
    for mutate, message in mutations:
        bad = copy.deepcopy(report.model_dump(mode="json"))
        mutate(bad)
        with pytest.raises(ValueError, match=message):
            publish_step(*args, "checks_passed", qa=bad)
        with phase(engine) as db:
            assert db.get(DeliveryAttempt, attempt_id).state == "qa_running"
            assert db.scalar(select(DeliveryArtifact)) is None
            assert not db.scalars(
                select(DeliveryEvent).where(DeliveryEvent.kind == "qa_completed")
            ).all()
    archive = make_archive(bundle, spec, attempt_id, report, origin="controlled_source")
    with pytest.raises(ValueError, match="Artifact differs"):
        publish_step(*args, "checks_passed", qa=report, archive=archive + b"tampered")
    publish_step(*args, "checks_passed", qa=report, archive=archive)
    with phase(engine) as db:
        assert db.get(DeliveryAttempt, attempt_id).state == "checks_passed"
        assert (
            hashlib.sha256(bytes(db.scalar(select(DeliveryArtifact)).body)).hexdigest()
            == hashlib.sha256(archive).hexdigest()
        )


def test_actual_execution_of_different_source_is_not_a_verified_delivery(client):
    _, run, _, body, _, _, token = setup_delivery(client)
    from orba.delivery_sandbox import DockerSandbox

    class DifferentSource(DockerSandbox):
        def run(self, bundle, **kwargs):
            if not kwargs.get("materialize"):
                bundle = bundle.model_copy(update={"main_py": "print('HI')"})
            return super().run(bundle, **kwargs)

    engine = client.app.state.engine
    with pytest.raises(ValueError, match="different input/source"):
        run_once(
            engine,
            client.app.state.settings.scheduler_policy(),
            token,
            UUID(run["id"]),
            UUID(body["task_id"]),
            ControlledAgent(),
            DifferentSource(sandbox().executable),
        )
    with phase(engine) as db:
        attempt = db.scalar(select(DeliveryAttempt))
        assert attempt.state == "failed" and attempt.error_code == "verification_evidence_invalid"
        assert attempt.source and attempt.qa is None
        assert db.scalar(select(DeliveryArtifact)) is None


@pytest.mark.parametrize("mode", ["never_runs", "returns_no_report"])
def test_absent_qa_cannot_succeed_or_produce_a_zip(client, mode):
    _, run, _, body, _, _, token = setup_delivery(client)
    from orba.delivery_sandbox import DockerSandbox, SandboxError

    class AbsentQA(DockerSandbox):
        def verify(self, *args, **kwargs):
            if mode == "never_runs":
                raise SandboxError("controlled_qa_crash")

    with pytest.raises((SandboxError, AttributeError)):
        run_once(
            client.app.state.engine,
            client.app.state.settings.scheduler_policy(),
            token,
            UUID(run["id"]),
            UUID(body["task_id"]),
            ControlledAgent(),
            AbsentQA(sandbox().executable),
        )
    with phase(client.app.state.engine) as db:
        assert db.scalar(select(DeliveryAttempt)).state == "failed"
        assert db.scalar(select(DeliveryArtifact)) is None


def test_stale_approved_source_never_dispatches_generation(client):
    project, run, _, body, _, _, token = setup_delivery(client)
    from orba.pm_models import ProductPlan

    source_id = seed(client, project)
    with phase(client.app.state.engine) as db:
        source = db.get(ProductPlan, source_id)
        version, revision = source.version, source.revision
    approved = client.post(
        f"/api/v1/projects/{project}/pm-plans/{source_id}/approve",
        json={"version": version, "expected_revision": revision},
    )
    assert approved.status_code == 200
    agent = ControlledAgent()
    with pytest.raises((PMError, ValueError)) as rejected:
        run_once(
            client.app.state.engine,
            client.app.state.settings.scheduler_policy(),
            token,
            UUID(run["id"]),
            UUID(body["task_id"]),
            agent,
            sandbox(),
        )
    assert (
        isinstance(rejected.value, PMError)
        and rejected.value.status == 409
        and ("source" in rejected.value.code or "plan" in rejected.value.code)
    ) or str(rejected.value) == "no_authorized_delivery_available"
    assert agent.calls == 0
    with phase(client.app.state.engine) as db:
        assert db.scalar(select(DeliveryAttempt)) is None
        assert db.scalar(select(DeliveryArtifact)) is None


def test_expired_lease_cannot_publish_accepted_code(client):
    _, run, _, body, _, _, token = setup_delivery(client)
    engine = client.app.state.engine

    class ExpiringAgent(ControlledAgent):
        def generate(self, spec, **kwargs):
            result = super().generate(spec, **kwargs)
            with phase(engine) as db:
                db.scalar(select(TaskLease)).expires_at = db_now(db) - timedelta(milliseconds=1)
            return result

    with pytest.raises((HTTPException, PMError)) as rejected:
        run_once(
            engine,
            client.app.state.settings.scheduler_policy(),
            token,
            UUID(run["id"]),
            UUID(body["task_id"]),
            ExpiringAgent(),
            sandbox(),
        )
    assert isinstance(rejected.value, PMError) and rejected.value.code == "delivery_ownership_lost"
    with phase(engine) as db:
        assert db.scalar(select(DeliveryAttempt)).state == "uncertain"
        assert db.scalar(select(DeliveryArtifact)) is None


@pytest.mark.parametrize(
    "response",
    [
        "",
        "{}",
        '{"completed":true}',
        '{"main_py":"made files"}',
        '{"main_py":"print(1)","readme_md":"Usage","verified_complete":true}',
        '{"main_py":"pass","main_py":"print(1)","readme_md":"Usage"}',
        '{"main_py":"pass","\\u006dain_py":"print(1)","readme_md":"Usage"}',
        '{"main_py":"   ","readme_md":"Usage"}',
    ],
)
def test_model_completion_claims_or_ambiguous_source_are_not_accepted(monkeypatch, response):
    from orba import implementation_agent as module

    class SDK:
        def __init__(self, **kwargs):
            self.aio = SimpleNamespace(models=self, aclose=self.aclose)

        async def generate_content(self, **kwargs):
            return SimpleNamespace(text=response, usage_metadata=None)

        async def aclose(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(module.genai, "Client", SDK)
    agent = GeminiImplementationAgent(
        Settings(
            _env_file=None,
            implementation_model="gemini-test-explicit",
            implementation_api_key=SecretStr("synthetic-test-value"),
        ),
        allow_paid=True,
    )
    with pytest.raises(AgentFailure, match="^provider_response_invalid$"):
        agent.generate(
            {
                "model": "gemini-test-explicit",
                "prompt_hash": PROMPT_HASH,
                "prompt_version": "implementation-cli-v1",
            }
        )


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        ("http_504", "provider_http_504"),
        ("auth", "provider_authentication_failed"),
        ("network", "provider_outcome_unknown"),
        ("timeout", "provider_outcome_unknown"),
    ],
)
def test_adapter_retains_safe_actual_failure_category_with_no_retry(monkeypatch, failure, code):
    import httpx
    from google.genai.errors import ClientError, ServerError

    from orba import implementation_agent as module

    calls = []

    class SDK:
        def __init__(self, **kwargs):
            options = kwargs["http_options"]
            assert options.timeout == 40000 and options.retry_options.attempts == 1
            self.aio = SimpleNamespace(models=self, aclose=self.aclose)

        async def generate_content(self, **kwargs):
            calls.append(1)
            if failure == "http_504":
                raise ServerError(504, {"error": {"message": "synthetic-sensitive-body"}})
            if failure == "auth":
                raise ClientError(401, {"error": {"message": "synthetic-sensitive-body"}})
            if failure == "network":
                raise httpx.ReadError("synthetic-sensitive-body")
            raise TimeoutError("synthetic-sensitive-body")

        async def aclose(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(module.genai, "Client", SDK)
    agent = GeminiImplementationAgent(
        Settings(
            _env_file=None,
            implementation_model="gemini-test-explicit",
            implementation_api_key=SecretStr("synthetic-test-value"),
        ),
        allow_paid=True,
    )
    with pytest.raises(AgentFailure) as rejected:
        agent.generate(
            {
                "model": "gemini-test-explicit",
                "prompt_hash": PROMPT_HASH,
                "prompt_version": "implementation-cli-v1",
            }
        )
    assert str(rejected.value) == code and len(calls) == 1


def test_input_budget_denies_before_constructing_provider(monkeypatch):
    from orba import implementation_agent as module

    def forbidden(**kwargs):
        pytest.fail("Provider must not be constructed for an over-budget input.")

    monkeypatch.setattr(module.genai, "Client", forbidden)
    agent = GeminiImplementationAgent(
        Settings(
            _env_file=None,
            implementation_model="gemini-test-explicit",
            implementation_api_key=SecretStr("synthetic-test-value"),
        ),
        allow_paid=True,
    )
    with pytest.raises(AgentFailure, match="^implementation_input_too_large$"):
        agent.generate(
            {"model": "gemini-test-explicit", "prompt_hash": PROMPT_HASH, "task": "x" * 8192}
        )


def test_missing_persisted_terminal_proof_is_not_downloadable_after_reload(client):
    args = reserved(client)
    with phase(args[0]) as db:
        attempt = db.get(DeliveryAttempt, args[-1])
        # Isolated malformed legacy-row fault injection, bypassing no API guard.
        attempt.state = "checks_passed"
        spec = db.get(DeliverySpec, attempt.spec_id)
        project, run = str(spec.project_id), str(spec.run_id)
    record = client.get(f"/api/v1/projects/{project}/orchestration-runs/{run}/deliveries").json()[
        "items"
    ][0]
    assert record["attempt"]["state"] == "checks_passed"  # Stored history not rewritten.
    assert record["attempt"]["evidence_status"] == "not_verified"
    assert record["attempt"]["facts"]["artifact_verified"] is False
    assert record["attempt"]["artifact_id"] is None


def test_installed_sdk_sends_one_controlled_http_request_with_real_timeout_propagation(monkeypatch):
    """Real installed SDK, in-process synthetic HTTP transport; never an external request."""
    import httpx

    from orba import implementation_agent as module

    original_client = httpx.AsyncClient
    observed = []

    def respond(request):
        observed.append(
            (request.method, request.headers.get("x-server-timeout"), request.extensions["timeout"])
        )
        return httpx.Response(
            504,
            json={
                "error": {
                    "code": 504,
                    "status": "DEADLINE_EXCEEDED",
                    "message": "Controlled provider failure",
                }
            },
        )

    monkeypatch.setattr(
        module.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(**kwargs, transport=httpx.MockTransport(respond)),
    )
    agent = GeminiImplementationAgent(
        Settings(
            _env_file=None,
            implementation_model="gemini-test-explicit",
            implementation_api_key=SecretStr("synthetic-test-value"),
        ),
        allow_paid=True,
    )
    with pytest.raises(AgentFailure, match="^provider_http_504$"):
        agent.generate(
            {
                "model": "gemini-test-explicit",
                "prompt_hash": PROMPT_HASH,
                "prompt_version": "implementation-cli-v1",
            }
        )
    assert len(observed) == 1 and observed[0][0] == "POST"
    assert observed[0][1] == "40"
    assert all(value == 40 for value in observed[0][2].values())


def test_real_failed_qa_has_no_deliverable_zip(client):
    _, run, _, body, _, _, token = setup_delivery(client)

    class WrongSource(ControlledAgent):
        def generate(self, spec, *, on_request=None):
            bundle, metadata = super().generate(spec, on_request=on_request)
            return bundle.model_copy(update={"main_py": "print('SUCCESS')"}), metadata

    engine, policy = client.app.state.engine, client.app.state.settings.scheduler_policy()
    result = run_once(
        engine, policy, token, UUID(run["id"]), UUID(body["task_id"]), WrongSource(), sandbox()
    )
    assert result["state"] == "checks_failed"
    with phase(engine) as db:
        assert db.scalar(select(DeliveryAttempt)).qa["all_checks_passed"] is False
        assert db.scalar(select(DeliveryArtifact)) is None
