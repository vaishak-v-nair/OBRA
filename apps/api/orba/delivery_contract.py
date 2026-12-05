"""The first delivery profile: a single-file, dependency-free Python CLI.

These selected examples are independent checks, not proof of complete acceptance.
No model-supplied command, path, test result or completion flag is accepted.
"""

import hashlib
import json
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, StrictBool, model_validator

from orba.scheduler_schemas import Contract, Hash, Positive

PROFILE = "python_cli_stdio_v1"
IMAGE = "python@sha256:dddfd7e07f9d15aeeca61529320492139d21cac7f0070c00609243e51e4e0016"
Text = Annotated[str, Field(strict=True, max_length=8192)]


def content_hash(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8", errors="strict")).hexdigest()


class CheckCase(Contract):
    name: Annotated[str, Field(strict=True, pattern=r"^[a-zA-Z0-9 _-]{1,60}$")]
    stdin: Text = ""
    stdout: Text
    exit_code: Annotated[int, Field(strict=True, ge=0, le=125)] = 0


class DeliveryInput(Contract):
    request_id: UUID
    task_id: UUID
    expected_revision: Positive
    profile: Literal["python_cli_stdio_v1"] = PROFILE
    model: Annotated[str, Field(strict=True, pattern=r"^(?:models/)?gemini-[a-zA-Z0-9._-]{1,90}$")]
    checks: Annotated[list[CheckCase], Field(min_length=1, max_length=5)]
    acknowledge_scope: StrictBool

    @model_validator(mode="after")
    def unique_cases(self):
        if self.acknowledge_scope is not True:
            raise ValueError("Explicit acknowledgment of the selected-check scope is required.")
        if len({c.name for c in self.checks}) != len(self.checks):
            raise ValueError("Check names must be unique.")
        if (
            len(
                json.dumps([case.model_dump() for case in self.checks], ensure_ascii=False).encode(
                    "utf-8"
                )
            )
            > 16384
        ):
            raise ValueError("Selected checks must fit the 16 KiB input/output budget.")
        return self


class CodeBundle(Contract):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, frozen=True)
    main_py: Annotated[str, Field(strict=True, min_length=1, max_length=32768)]
    readme_md: Annotated[str, Field(strict=True, min_length=1, max_length=8192)]

    @model_validator(mode="after")
    def safe_unicode(self):
        for value, maximum in ((self.main_py, 32768), (self.readme_md, 8192)):
            if (
                not value.strip()
                or "\x00" in value
                or len(value.encode("utf-8", errors="strict")) > maximum
            ):
                raise ValueError("Source must be bounded UTF-8 text without NUL bytes.")
        return self

    def files(self):
        return {"main.py": self.main_py, "README.md": self.readme_md}


class ExecutionBinding(Contract):
    spec_id: UUID
    spec_hash: Hash
    profile: Literal["python_cli_stdio_v1"] = PROFILE


class CheckResult(Contract):
    name: str
    status: Literal["passed", "failed", "timeout", "output_limit", "sandbox_failed"]
    observed_exit_code: Annotated[int, Field(strict=True)] | None
    stdout_sha256: Hash
    stderr_sha256: Hash
    duration_ms: Annotated[int, Field(strict=True, ge=0)]
    container_started: StrictBool
    execution: "ExecutionEvidence | None" = None


class ExecutionEvidence(Contract):
    container_id: Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
    started_at: AwareDatetime
    finished_at: AwareDatetime | None
    source_hashes: dict[str, Hash]
    stdin_sha256: Hash
    command: list[str]
    image: Literal[IMAGE] = IMAGE
    limits: Literal["docker_cli_limits_v1"] = "docker_cli_limits_v1"
    transport_outcome: Literal["finished", "timeout", "output_limit"]
    transport_exit_code: Annotated[int, Field(strict=True)]


class MaterializationEvidence(Contract):
    container_id: Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
    source_hashes: dict[str, Hash]
    started_at: AwareDatetime
    finished_at: AwareDatetime
    exit_code: Annotated[int, Field(strict=True, ge=0, le=0)]


class QAReport(Contract):
    profile: Literal["python_cli_stdio_v1"] = PROFILE
    scope: Literal["human_approved_examples_only"] = "human_approved_examples_only"
    all_checks_passed: StrictBool
    results: list[CheckResult]
    source_hashes: dict[str, str]
    image: Literal[IMAGE] = IMAGE
    broader_acceptance: Literal["unassessed"] = "unassessed"
    checks_sha256: Hash | None = None
    materialization: MaterializationEvidence | None = None


class DownloadReceipt(Contract):
    request_id: UUID
    sha256: Hash


class ProviderEvidence(Contract):
    provider: Literal["google-gemini", "controlled_test_dependency"]
    model: str
    attempts: Annotated[int, Field(strict=True, ge=1, le=1)]
    prompt_version: str | None = None
    input_tokens: Annotated[int, Field(strict=True, ge=0)] | None = None
    output_tokens: Annotated[int, Field(strict=True, ge=0)] | None = None
