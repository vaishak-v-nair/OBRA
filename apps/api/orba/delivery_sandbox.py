"""Local Docker isolation; never executes generated code on the worker host.

Only fixed argv and a trusted bootstrap are executed. No bind mounts, Docker
socket, credentials, network, dependency installation or shell are available to
the program. This is process/container isolation, not a hostile multi-tenant VM.
"""

import hashlib
import json
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from orba.delivery_contract import (
    IMAGE,
    CheckResult,
    CodeBundle,
    ExecutionEvidence,
    MaterializationEvidence,
    QAReport,
    content_hash,
)
from orba.delivery_evidence import execution_start, hashes

# stdin is an envelope consumed by trusted code BEFORE the untrusted program.
# The host compares stdout and Docker's real process exit, never a program verdict.
BOOTSTRAP = """import os,sys,json,hashlib
p=json.load(sys.stdin)
for name,text in p['files'].items():
 with open('/workspace/'+name,'x',encoding='utf-8',newline='') as f:f.write(text)
actual={n:hashlib.sha256(open('/workspace/'+n,'rb').read()).hexdigest() for n in p['files']}
if actual!=p['hashes']:sys.exit(125)
if p['mode']=='materialize':
 print(json.dumps(actual,sort_keys=True));sys.exit(0)
with open('/workspace/input','wb') as f:f.write(p['stdin'].encode('utf-8'))
fd=os.open('/workspace/input',os.O_RDONLY);os.dup2(fd,0);os.close(fd)
os.execv(sys.executable,[sys.executable,'-I','-S','/workspace/main.py'])
"""


class SandboxError(Exception):
    """Only fixed safe categories cross the diagnostic boundary."""


@dataclass
class ProcessResult:
    exit_code: int | None
    stdout: bytes
    stderr: bytes
    duration_ms: int
    outcome: str
    native_exit_code: int | None = None
    evidence: dict | None = None


def bounded_process(argv, payload=b"", *, timeout=8, output_limit=32768, stop=None):
    started = time.monotonic()
    process = subprocess.Popen(
        argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    buffers = [bytearray(), bytearray()]
    overflow = threading.Event()
    capture_error = threading.Event()
    input_complete = threading.Event()

    def read(stream, output):
        try:
            while chunk := stream.read(1024):
                remaining = output_limit - len(output)
                output.extend(chunk[: max(0, remaining)])
                if len(chunk) > remaining:
                    overflow.set()
        except (OSError, ValueError):
            capture_error.set()

    readers = [
        threading.Thread(target=read, args=(stream, output), daemon=True)
        for stream, output in zip((process.stdout, process.stderr), buffers, strict=True)
    ]
    for reader in readers:
        reader.start()

    def write():
        try:
            if process.stdin.write(payload) != len(payload):
                return
            process.stdin.close()
            input_complete.set()
        except (OSError, BrokenPipeError):
            pass

    writer = threading.Thread(target=write, daemon=True)
    writer.start()
    outcome = "finished"
    try:
        while process.poll() is None:
            if overflow.is_set():
                outcome = "output_limit"
                break
            if stop is not None and stop.is_set():
                outcome = "cancelled"
                break
            if time.monotonic() - started >= timeout:
                outcome = "timeout"
                break
            time.sleep(0.02)
        if process.poll() is None:
            process.kill()
        process.wait(timeout=3)
    finally:
        if process.poll() is None:
            process.kill()
        for reader in readers:
            reader.join(timeout=2)
        writer.join(timeout=1)
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()
    if overflow.is_set():
        outcome = "output_limit"
    elif outcome == "finished" and (
        capture_error.is_set() or any(reader.is_alive() for reader in readers)
    ):
        outcome = "capture_incomplete"
    elif outcome == "finished" and not input_complete.is_set():
        outcome = "input_incomplete"
    return ProcessResult(
        process.returncode,
        bytes(buffers[0]),
        bytes(buffers[1]),
        round((time.monotonic() - started) * 1000),
        outcome,
        process.returncode,
    )


def sha(data):
    return hashlib.sha256(data).hexdigest()


class DockerSandbox:
    def __init__(self, executable=None):
        self.executable = executable or shutil.which("docker")
        if not self.executable:
            raise SandboxError("docker_unavailable")
        # Pin the local endpoint once; a remote context must never receive source.
        result = self._raw(["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"])
        endpoint = result.stdout.decode("utf-8").strip()
        if result.exit_code or not endpoint.startswith(("npipe://", "unix://")):
            raise SandboxError("local_docker_required")
        self.endpoint = endpoint

    def _raw(self, args, payload=b"", **kwargs):
        return bounded_process([self.executable, *args], payload, **kwargs)

    def command(self, args, payload=b"", **kwargs):
        return self._raw(["--host", self.endpoint, *args], payload, **kwargs)

    def check(self):
        result = self.command(["info", "--format", "{{.OSType}}"])
        if result.exit_code or result.stdout.strip() != b"linux":
            raise SandboxError("linux_docker_required")
        result = self.command(["image", "inspect", IMAGE])
        if result.exit_code:
            raise SandboxError("pinned_image_missing")
        return {"runtime": "docker_linux", "image": IMAGE, "network": "none"}

    def run(self, bundle, *, stdin="", materialize=False, stop=None, authorize=None):
        name = "orba-alpha-" + uuid4().hex
        created = self.command(
            [
                "create",
                "--pull",
                "never",
                "--name",
                name,
                "--label",
                "orba.owner=delivery-alpha",
                "--network",
                "none",
                "--log-driver",
                "json-file",
                "--log-opt",
                "max-size=1m",
                "--log-opt",
                "max-file=1",
                "--read-only",
                "--user",
                "65532:65532",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges:true",
                "--pids-limit",
                "32",
                "--memory",
                "128m",
                "--memory-swap",
                "128m",
                "--cpus",
                "0.5",
                "--ulimit",
                "nofile=64:64",
                "--ulimit",
                "fsize=1048576:1048576",
                "--tmpfs",
                "/workspace:rw,noexec,nosuid,nodev,size=4m,mode=1777",
                "--tmpfs",
                "/tmp:rw,noexec,nosuid,nodev,size=4m,mode=1777",
                "--workdir",
                "/workspace",
                "--env",
                "PYTHONDONTWRITEBYTECODE=1",
                "--interactive",
                IMAGE,
                "python",
                "-I",
                "-S",
                "-c",
                BOOTSTRAP,
            ]
        )
        if created.exit_code:
            raise SandboxError("container_create_failed")
        container_id = created.stdout.decode("ascii").strip()
        if not re.fullmatch(r"[0-9a-f]{64}", container_id):
            raise SandboxError("container_identity_unconfirmed")
        # Cleanup uses this exclusively created random name, never host PID/port.
        try:
            if stop is not None and stop.is_set():
                raise SandboxError("ownership_lost")
            if authorize is not None:
                authorize()
            payload = json.dumps(
                {
                    "files": bundle.files(),
                    "hashes": hashes(bundle),
                    "mode": "materialize" if materialize else "run",
                    "stdin": stdin,
                },
                ensure_ascii=False,
            ).encode("utf-8")
            result = self.command(
                ["start", "--attach", "--interactive", container_id],
                payload,
                timeout=5 if materialize else 4,
                stop=stop,
            )
            state = self.command(["inspect", "--format", "{{json .State}}", container_id])
            if state.exit_code != 0 or state.outcome != "finished":
                raise SandboxError("container_state_unavailable")
            try:
                value = json.loads(state.stdout)
                started = datetime.fromisoformat(value["StartedAt"])
                actually_started = started.year > 2000 and started.tzinfo is not None
                exit_code = value["ExitCode"]
                if type(exit_code) is not int or type(value["Running"]) is not bool:
                    raise ValueError
            except (ValueError, KeyError, TypeError, AttributeError):
                raise SandboxError("container_state_unavailable") from None
            if not actually_started or (result.outcome == "finished" and value["Running"]):
                raise SandboxError("container_start_unconfirmed")
            if result.outcome == "cancelled":
                raise SandboxError("ownership_lost")
            if result.outcome == "finished":
                if result.exit_code != exit_code:
                    raise SandboxError("container_attachment_failed")
                # A separate bounded terminal log read verifies the exact captured
                # bytes. Its CLI exit is transport-only, not the program's exit.
                logs = self.command(["logs", container_id])
                if (
                    logs.exit_code != 0
                    or logs.outcome != "finished"
                    or logs.stdout != result.stdout
                    or logs.stderr != result.stderr
                ):
                    raise SandboxError("container_output_unconfirmed")
            elif result.outcome not in {"timeout", "output_limit"}:
                raise SandboxError("container_attachment_failed")
            result.exit_code = exit_code if value["Running"] is False else None
            result.evidence = {
                "container_id": container_id,
                "started_at": started.isoformat(),
                "finished_at": datetime.fromisoformat(value["FinishedAt"]).isoformat()
                if value["Running"] is False
                else None,
                "source_hashes": hashes(bundle),
                "stdin_sha256": sha(stdin.encode("utf-8")),
                "command": ["python", "-I", "-S", "/workspace/main.py"],
                "transport_outcome": result.outcome,
                "transport_exit_code": result.native_exit_code,
            }
            return result
        finally:
            removed = self.command(["rm", "--force", container_id])
            if removed.exit_code:
                raise SandboxError("container_cleanup_failed")

    def verify(self, bundle: CodeBundle, checks, *, stop=None, authorize=None, observe=None):
        bundle = CodeBundle.model_validate(bundle.model_dump())
        expected_hashes = {name: sha(text.encode("utf-8")) for name, text in bundle.files().items()}
        materialized = self.run(bundle, materialize=True, stop=stop, authorize=authorize)
        try:
            actual_hashes = json.loads(materialized.stdout)
        except (ValueError, UnicodeError):
            raise SandboxError("source_materialization_failed") from None
        if (
            materialized.exit_code
            or materialized.outcome != "finished"
            or actual_hashes != expected_hashes
        ):
            raise SandboxError("source_hash_mismatch")
        materialization = MaterializationEvidence(
            container_id=materialized.evidence["container_id"],
            source_hashes=actual_hashes,
            started_at=materialized.evidence["started_at"],
            finished_at=materialized.evidence["finished_at"],
            exit_code=materialized.exit_code,
        )
        if observe:
            observe("files_materialized", materialization.model_dump(mode="json"))
        results = []
        for case in checks:
            if stop is not None and stop.is_set():
                raise SandboxError("ownership_lost")
            result = self.run(bundle, stdin=case.stdin, stop=stop, authorize=authorize)
            status = (
                result.outcome
                if result.outcome in {"timeout", "output_limit"}
                else "passed"
                if result.exit_code == case.exit_code
                and result.stdout == case.stdout.encode("utf-8")
                else "failed"
            )
            results.append(
                CheckResult(
                    name=case.name,
                    status=status,
                    observed_exit_code=result.exit_code,
                    stdout_sha256=sha(result.stdout),
                    stderr_sha256=sha(result.stderr),
                    duration_ms=result.duration_ms,
                    container_started=True,
                    execution=ExecutionEvidence.model_validate(result.evidence),
                )
            )
            if observe:
                observe("execution_started", execution_start(results[-1]))
                if results[-1].execution.finished_at is not None:
                    observe("execution_finished", results[-1].model_dump(mode="json"))
        return QAReport(
            all_checks_passed=all(r.status == "passed" for r in results),
            results=results,
            source_hashes=actual_hashes,
            checks_sha256=content_hash([c.model_dump() for c in checks]),
            materialization=materialization,
        )
