"""Focused real PostgreSQL and real Docker evidence; no paid/model generation.

The controlled agent below is explicitly a test dependency. Its output proves the
runner, independent checks and artifact flow, not the real AI adapter.
"""

import hashlib
import io
import json
import os
import zipfile
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from orba.delivery_contract import CheckCase, CodeBundle, DeliveryInput
from orba.delivery_models import DeliveryArtifact, DeliveryAttempt, DeliverySpec
from orba.delivery_sandbox import DockerSandbox, ProcessResult, SandboxError
from orba.delivery_worker import run_once
from orba.implementation_agent import AgentFailure, GeminiImplementationAgent
from orba.orchestration_models import OrchestrationTask
from orba.pm_errors import PMError
from orba.scheduler_models import ClaimRequest, TaskLease
from orba.scheduler_schemas import Claim, Provision
from orba.scheduler_service import claim, provision, tick, worker_me
from orba.snapshot_checksum import checksum
from orba.transactions import phase
from tests.conftest import register
from tests.orchestration_support import initialize

DOCKER = os.environ.get("ORBA_TEST_DOCKER")


def sandbox():
    return DockerSandbox(DOCKER)


@pytest.mark.parametrize(
    "change",
    [
        {"main_py": ""},
        {"main_py": 1},
        {"main_py": "x\x00"},
        {"readme_md": None},
        {"commands": ["unsafe"]},
        {"files": {"../outside": "x"}},
    ],
)
def test_bundle_rejects_unsupported_inputs(change):
    with pytest.raises(ValidationError):
        CodeBundle.model_validate({"main_py": "print('hello')", "readme_md": "Usage"} | change)


@pytest.mark.parametrize(
    "change", [{"exit_code": True}, {"exit_code": "0"}, {"name": ""}, {"stdout": None}]
)
def test_check_types_are_strict(change):
    with pytest.raises(ValidationError):
        CheckCase.model_validate({"name": "example", "stdout": "yes\n"} | change)


def test_model_requires_separate_paid_authorization():
    from orba.config import Settings

    with pytest.raises(AgentFailure, match="paid_request_not_authorized"):
        GeminiImplementationAgent(Settings(_env_file=None))


@pytest.mark.parametrize("value", [False, None, 1, "true"])
def test_delivery_scope_requires_explicit_boolean_true(value):
    with pytest.raises(ValidationError):
        DeliveryInput.model_validate(
            {
                "request_id": str(uuid4()),
                "task_id": str(uuid4()),
                "expected_revision": 1,
                "model": "gemini-test-explicit",
                "checks": [{"name": "x", "stdout": ""}],
                "acknowledge_scope": value,
            }
        )


@pytest.mark.parametrize(
    ("program", "expected", "state"),
    [
        ("import sys; print(sys.stdin.read().upper(),end='')", "HI\n", "passed"),
        ("print('wrong')", "HI\n", "failed"),
        ("raise SystemExit(3)", "", "failed"),
        ("while True: pass", "", "timeout"),
        ("print('x'*100000)", "", "output_limit"),
    ],
)
def test_real_docker_qa_reports_actual_outcomes(program, expected, state):
    runtime = sandbox()
    runtime.check()
    bundle = CodeBundle(main_py=program, readme_md="Controlled source, not AI generation.")
    report = runtime.verify(
        bundle, [CheckCase(name="actual execution", stdin="hi\n", stdout=expected)]
    )
    assert report.results[0].status == state
    assert report.results[0].container_started is True
    assert report.all_checks_passed is (state == "passed")
    assert report.source_hashes["main.py"] == hashlib.sha256(program.encode()).hexdigest()
    assert report.broader_acceptance == "unassessed"


def test_real_sandbox_restricts_privileges_mounts_and_network():
    program = """import os,socket,json
assert os.getuid()==65532
assert not os.path.exists('/var/run/docker.sock')
assert not any(k.startswith(('GEMINI','ORBA','DATABASE')) for k in os.environ)
try: open('/host-escape','w'); raise AssertionError('writable root')
except OSError: pass
try: socket.create_connection(('1.1.1.1',443),timeout=.2); raise AssertionError('network allowed')
except OSError: pass
print('restricted')
"""
    report = sandbox().verify(
        CodeBundle(main_py=program, readme_md="Isolation checks"),
        [CheckCase(name="restrictions", stdout="restricted\n")],
    )
    assert report.all_checks_passed


def test_real_sandbox_preserves_valid_nonzero_exit():
    report = sandbox().verify(
        CodeBundle(main_py="raise SystemExit(3)", readme_md="Controlled nonzero exit"),
        [CheckCase(name="exit status", stdout="", exit_code=3)],
    )
    assert report.all_checks_passed and report.results[0].observed_exit_code == 3


@pytest.mark.parametrize(
    ("attach_exit", "inspect_exit", "state_exit", "running"),
    [
        (1, 0, 0, False),
        (0, 1, 0, False),
        (0, 0, True, False),
        (0, 0, 0, "false"),
    ],
)
def test_docker_transport_or_malformed_state_cannot_be_empty_output_success(
    attach_exit, inspect_exit, state_exit, running
):
    """Synthetic command results exercise failure handling, not execution evidence."""
    runtime = DockerSandbox.__new__(DockerSandbox)

    def command(args, payload=b"", **kwargs):
        if args[0] == "create":
            return ProcessResult(0, b"a" * 64, b"", 1, "finished")
        if args[0] == "start":
            return ProcessResult(attach_exit, b"", b"", 1, "finished")
        if args[0] == "inspect":
            return ProcessResult(
                inspect_exit,
                json.dumps(
                    {
                        "StartedAt": "2026-01-01T00:00:00Z",
                        "ExitCode": state_exit,
                        "Running": running,
                    }
                ).encode(),
                b"",
                1,
                "finished",
            )
        return ProcessResult(0, b"", b"", 1, "finished")

    runtime.command = command
    with pytest.raises(
        SandboxError,
        match="^container_attachment_failed$" if attach_exit else "^container_state_unavailable$",
    ):
        runtime.verify(
            CodeBundle(main_py="pass", readme_md="Synthetic failure case"),
            [CheckCase(name="must reject", stdout="")],
        )


def spec_body(run, **changes):
    task = next(t for t in run["tasks"] if t["eligibility"] == "eligible")
    return {
        "request_id": str(uuid4()),
        "task_id": task["id"],
        "expected_revision": run["revision"],
        "profile": "python_cli_stdio_v1",
        "model": "gemini-test-explicit",
        "checks": [{"name": "uppercase", "stdin": "hi\n", "stdout": "HI\n", "exit_code": 0}],
        "acknowledge_scope": True,
    } | changes


def setup_delivery(client):
    project, _, _, run = initialize(client)
    url = f"/api/v1/projects/{project}/orchestration-runs/{run['id']}/deliveries"
    body = spec_body(run)
    response = client.post(url, json=body)
    assert response.status_code == 200, response.text
    with phase(client.app.state.engine) as db:
        worker, token = provision(
            db,
            Provision(
                workspace_id=run["workspace_id"],
                project_id=project,
                display_name="Controlled integration worker",
                capabilities=["backend", "frontend"],
                worker_type="implementation_cli",
            ),
        )
        worker_id = worker.id
    return project, run, url, body, response.json(), worker_id, token


def test_exact_approval_is_idempotent_and_conflicts_are_visible(client):
    _, _, url, body, saved, _, _ = setup_delivery(client)
    assert client.post(url, json=body).json()["id"] == saved["id"]
    changed = body | {"checks": [{"name": "other", "stdout": ""}]}
    assert client.post(url, json=changed).status_code == 409
    assert len(client.get(url).json()["items"]) == 1


def test_protocol_worker_cannot_consume_execution_spec_and_v2_is_exact(client):
    from tests.scheduler_support import worker

    _, run, _, body, saved, _, token = setup_delivery(client)
    _, legacy_token, _ = worker(client, run)
    engine, policy = client.app.state.engine, client.app.state.settings.scheduler_policy()
    worker_me(engine, policy, token)
    tick(engine, policy, uuid4())
    result, _ = claim(
        engine,
        policy,
        legacy_token,
        Claim(request_id=uuid4(), run_id=run["id"], task_id=body["task_id"]),
    )
    assert result is None
    handoff, created = claim(
        engine, policy, token, Claim(request_id=uuid4(), run_id=run["id"], task_id=body["task_id"])
    )
    assert created and handoff["manifest"]["contract_version"] == 2
    assert handoff["manifest"]["execution_spec_id"] == saved["id"]
    assert handoff["manifest"]["execution_spec_hash"] == saved["spec_hash"]
    from scripts.worker_client import ProtocolError, validate_handoff

    with pytest.raises(ProtocolError, match="protocol-only V1"):
        validate_handoff(handoff, worker_me(engine, policy, token))


def test_legacy_claim_hash_and_replay_remain_unchanged(client):
    from tests.scheduler_support import ready

    _, run, _, token, _ = ready(client)
    request_id = uuid4()
    payload = Claim(request_id=request_id, run_id=run["id"])
    engine, policy = client.app.state.engine, client.app.state.settings.scheduler_policy()
    original, created = claim(engine, policy, token, payload)
    repeated, created_again = claim(engine, policy, token, payload)
    assert created and not created_again and repeated == original
    with phase(engine) as db:
        receipt = db.scalar(select(ClaimRequest).where(ClaimRequest.request_id == request_id))
        assert receipt.request_hash == checksum(
            {"request_id": str(request_id), "run_id": run["id"]}
        )


class ControlledAgent:
    calls = 0
    source_kind = "controlled_source"

    def generate(self, spec, *, on_request=None):
        self.calls += 1
        if on_request:
            on_request()
        return CodeBundle(
            main_py="import sys; print(sys.stdin.read().upper(),end='')",
            readme_md="Run python main.py. Controlled test source.",
        ), {"provider": "controlled_test_dependency", "model": spec["model"], "attempts": 1}


def test_real_postgres_worker_docker_qa_and_authenticated_zip(client):
    project, run, url, body, saved, _, token = setup_delivery(client)
    agent = ControlledAgent()
    result = run_once(
        client.app.state.engine,
        client.app.state.settings.scheduler_policy(),
        token,
        UUID(run["id"]),
        UUID(body["task_id"]),
        agent,
        sandbox(),
    )
    assert result["state"] == "checks_passed" and agent.calls == 1
    record = client.get(url).json()["items"][0]
    assert record["id"] == saved["id"]
    attempt = record["attempt"]
    assert (
        client.get(f"/api/v1/projects/{project}/orchestration-runs/{run['id']}").json()[
            "execution_performed"
        ]
        is True
    )
    assert [e["kind"] for e in attempt["events"]] == [
        "provider_reserved",
        "generation_requested",
        "code_received",
        "qa_running",
        "files_materialized",
        "execution_started",
        "execution_finished",
        "qa_completed",
        "checks_passed",
    ]
    response = client.get(f"/api/v1/projects/{project}/delivery-artifacts/{attempt['artifact_id']}")
    assert response.status_code == 200
    assert hashlib.sha256(response.content).hexdigest() == attempt["artifact_sha256"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert set(archive.namelist()) == {"main.py", "README.md", "orba-manifest.json"}
        report = json.loads(archive.read("orba-manifest.json"))
        assert report["qa"]["all_checks_passed"] is True
        assert report["qa"]["broader_acceptance"] == "unassessed"
        assert report["approved_checks"] == saved["contract"]["checks"]
    with phase(client.app.state.engine) as db:
        assert set(db.scalars(select(OrchestrationTask.execution_status))) == {"awaiting_executor"}
        assert len(db.scalars(select(DeliveryArtifact)).all()) == 1
        lease = db.scalar(select(TaskLease))
        assert lease.fence_epoch == 1 and lease.state == "acknowledged"
    with pytest.raises(Exception, match="already|maximum|available"):
        run_once(
            client.app.state.engine,
            client.app.state.settings.scheduler_policy(),
            token,
            UUID(run["id"]),
            UUID(body["task_id"]),
            agent,
            sandbox(),
        )
    assert agent.calls == 1
    with TestClient(client.app) as outsider:
        register(outsider, "other-delivery@example.com")
        assert outsider.get(url).status_code == 404
        assert (
            outsider.get(
                f"/api/v1/projects/{project}/delivery-artifacts/{attempt['artifact_id']}"
            ).status_code
            == 404
        )


def test_missing_auth_and_invalid_source_cannot_create_spec(client):
    _, _, url, body, _, _, _ = setup_delivery(client)
    client.cookies.clear()
    assert client.get(url).status_code == 401
    assert client.post(url, json=body).status_code in {401, 403}


def test_immutable_delivery_binding_and_history(client):
    _, _, _, _, saved, _, _ = setup_delivery(client)
    with pytest.raises(DBAPIError), phase(client.app.state.engine) as db:
        db.execute(
            text("UPDATE delivery_specs SET source_hash=:value WHERE id=:id"),
            {"value": "0" * 64, "id": UUID(saved["id"])},
        )
    with phase(client.app.state.engine) as db:
        row = db.get(DeliverySpec, UUID(saved["id"]))
        assert row.source_hash != "0" * 64


def test_revocation_before_code_publication_withholds_artifact(client):
    from scripts.worker_admin import alter_worker

    _, run, _, body, _, worker_id, token = setup_delivery(client)
    engine, policy = client.app.state.engine, client.app.state.settings.scheduler_policy()

    class RevokedAgent(ControlledAgent):
        def generate(self, spec, *, on_request=None):
            result = super().generate(spec, on_request=on_request)
            with phase(engine) as db:
                alter_worker(db, worker_id, "revoke", policy)
            return result

    agent = RevokedAgent()
    with pytest.raises(HTTPException):
        run_once(engine, policy, token, UUID(run["id"]), UUID(body["task_id"]), agent, sandbox())
    assert agent.calls == 1
    with phase(engine) as db:
        attempt = db.scalar(select(DeliveryAttempt))
        assert attempt.state == "uncertain"
        assert db.scalar(select(DeliveryArtifact)) is None
        assert db.scalar(select(TaskLease)).state == "revoked"


@pytest.mark.parametrize(
    "code", ["provider_failed", "provider_outcome_unknown", "provider_response_invalid"]
)
def test_failed_provider_does_not_publish_or_repeat_a_model_allowance(client, code):
    _, run, _, body, _, _, token = setup_delivery(client)

    class FailedAgent:
        calls = 0

        def generate(self, spec, *, on_request=None):
            self.calls += 1
            if on_request:
                on_request()
            raise AgentFailure(code)

    agent = FailedAgent()
    for _ in range(2):
        with pytest.raises((AgentFailure, PMError)):
            run_once(
                client.app.state.engine,
                client.app.state.settings.scheduler_policy(),
                token,
                UUID(run["id"]),
                UUID(body["task_id"]),
                agent,
                sandbox(),
            )
    assert agent.calls == 1
    with phase(client.app.state.engine) as db:
        attempt = db.scalar(select(DeliveryAttempt))
        assert attempt.state == ("uncertain" if code == "provider_outcome_unknown" else "failed")
        assert attempt.error_code == code and attempt.qa is None
        assert db.scalar(select(DeliveryArtifact)) is None


def test_approval_reviewer_losing_role_blocks_lease_publication(client):
    from orba.models import WorkspaceMember

    _, run, _, body, _, _, token = setup_delivery(client)
    engine, policy = client.app.state.engine, client.app.state.settings.scheduler_policy()
    worker_me(engine, policy, token)
    tick(engine, policy, uuid4())
    with phase(engine) as db:
        member = db.scalar(
            select(WorkspaceMember).where(WorkspaceMember.workspace_id == UUID(run["workspace_id"]))
        )
        member.role = "viewer"  # Isolated malformed/authority-loss test fixture only.
    with pytest.raises(PMError):
        claim(
            engine,
            policy,
            token,
            Claim(request_id=uuid4(), run_id=run["id"], task_id=body["task_id"]),
        )
    with phase(engine) as db:
        assert db.scalar(select(TaskLease)) is None
        assert db.scalar(select(DeliveryAttempt)) is None


def test_real_adapter_uses_one_call_and_strict_output_contract(monkeypatch):
    """SDK boundary double, not actual model evidence or permission to call it."""
    from pydantic import SecretStr

    from orba import implementation_agent as module
    from orba.config import Settings

    captured = {}

    class SDK:
        def __init__(self, **kwargs):
            captured["options"] = kwargs["http_options"]
            self.aio = SimpleNamespace(models=self, aclose=self.aclose)

        async def generate_content(self, **kwargs):
            captured["request"] = kwargs
            captured["calls"] = captured.get("calls", 0) + 1
            return SimpleNamespace(
                text=json.dumps({"main_py": "print('ok')", "readme_md": "Controlled SDK output"}),
                usage_metadata=SimpleNamespace(prompt_token_count=12, candidates_token_count=7),
            )

        async def aclose(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(module.genai, "Client", SDK)
    settings = Settings(
        _env_file=None,
        implementation_model="gemini-test-explicit",
        implementation_api_key=SecretStr("synthetic-test-value"),
    )
    agent = GeminiImplementationAgent(settings, allow_paid=True)
    bundle, metadata = agent.generate(
        {
            "model": "gemini-test-explicit",
            "prompt_hash": module.PROMPT_HASH,
            "prompt_version": "implementation-cli-v1",
        }
    )
    assert bundle.main_py == "print('ok')" and captured["calls"] == 1
    assert captured["options"].retry_options.attempts == 1
    assert captured["request"]["config"].max_output_tokens == 6000
    assert captured["request"]["config"].tools == []
    assert metadata["input_tokens"] == 12 and metadata["output_tokens"] == 7
