"""Independent validation of this CLI profile, never a model-authored verdict."""

import hashlib

from orba.delivery_contract import CheckCase, CodeBundle, QAReport, content_hash


def hashes(bundle):
    return {
        name: hashlib.sha256(text.encode("utf-8")).hexdigest()
        for name, text in bundle.files().items()
    }


def accepted_source(bundle, origin):
    bundle = CodeBundle.model_validate(bundle.model_dump())
    if origin not in {"gemini_response", "controlled_source"}:
        raise ValueError("Unrecognized source provenance.")
    return {"version": 1, "origin": origin, "files": bundle.files(), "hashes": hashes(bundle)}


def source_bundle(source):
    if not isinstance(source, dict) or set(source) != {"version", "origin", "files", "hashes"}:
        raise ValueError("Accepted source evidence is missing.")
    if type(source["version"]) is not int or source["version"] != 1:
        raise ValueError("Unsupported source evidence.")
    files = source["files"]
    if not isinstance(files, dict) or set(files) != {"main.py", "README.md"}:
        raise ValueError("Exact source file set is required.")
    bundle = CodeBundle(main_py=files["main.py"], readme_md=files["README.md"])
    if accepted_source(bundle, source["origin"]) != source:
        raise ValueError("Accepted source hashes disagree.")
    return bundle


def validate_qa(qa, spec, source):
    if qa is None:
        raise ValueError("Mandatory independent QA is absent.")
    report = QAReport.model_validate(qa.model_dump(mode="json") if isinstance(qa, QAReport) else qa)
    expected = hashes(source_bundle(source))
    cases = [CheckCase.model_validate(row) for row in spec["checks"]]
    if not 1 <= len(cases) <= 5 or len({c.name for c in cases}) != len(cases):
        raise ValueError("Mandatory checks are missing or duplicated.")
    if report.checks_sha256 != content_hash([case.model_dump() for case in cases]):
        raise ValueError("QA used a different approved contract.")
    materialization = report.materialization
    if (
        report.source_hashes != expected
        or materialization is None
        or materialization.source_hashes != expected
        or materialization.finished_at < materialization.started_at
    ):
        raise ValueError("Source materialization is unconfirmed or mismatched.")
    if [r.name for r in report.results] != [c.name for c in cases]:
        raise ValueError("QA must cover every mandatory check exactly once in order.")
    for result, case in zip(report.results, cases, strict=True):
        execution = result.execution
        if (
            not result.container_started
            or execution is None
            or execution.source_hashes != expected
            or execution.stdin_sha256 != hashlib.sha256(case.stdin.encode()).hexdigest()
            or execution.command != ["python", "-I", "-S", "/workspace/main.py"]
        ):
            raise ValueError("Actual execution is absent or bound to different input/source.")
        finished = execution.transport_outcome == "finished"
        if finished and (
            execution.finished_at is None
            or execution.finished_at < execution.started_at
            or execution.transport_exit_code != result.observed_exit_code
        ):
            raise ValueError("Terminal execution evidence disagrees.")
        passed = (
            finished
            and result.observed_exit_code == case.exit_code
            and result.stdout_sha256 == hashlib.sha256(case.stdout.encode()).hexdigest()
        )
        if (result.status == "passed") != passed:
            raise ValueError("QA assertion disagrees with independently compared output and exit.")
        if (
            result.status in {"timeout", "output_limit"}
            and result.status != execution.transport_outcome
        ):
            raise ValueError("Execution failure classification disagrees.")
    if report.all_checks_passed != all(r.status == "passed" for r in report.results):
        raise ValueError("QA summary contradicts mandatory assertions.")
    return report


def execution_start(result):
    execution = result.execution
    return {
        "check": result.name,
        "container_id": execution.container_id,
        "started_at": execution.started_at.isoformat(),
        "source_hashes": execution.source_hashes,
    }


def validate_observations(events, report, source, *, terminal=None):
    if [e.sequence for e in events] != list(range(1, len(events) + 1)):
        raise ValueError("Persisted execution event ordering is invalid.")
    expected = [("files_materialized", report.materialization.model_dump(mode="json"))]
    for result in report.results:
        expected.append(("execution_started", execution_start(result)))
        if result.execution.finished_at is not None:
            expected.append(("execution_finished", result.model_dump(mode="json")))
    actual = [
        (e.kind, e.details)
        for e in events
        if e.kind in {"files_materialized", "execution_started", "execution_finished"}
    ]
    if actual != expected:
        raise ValueError("Persisted execution observations are missing or contradictory.")
    prefix = ["provider_reserved", "generation_requested", "code_received", "qa_running"]
    expected_kinds = prefix + [kind for kind, _ in expected]
    if terminal:
        expected_kinds += ["qa_completed", terminal]
    if [e.kind for e in events if e.kind != "download_verified"] != expected_kinds:
        raise ValueError("Required delivery phase history is missing or contradictory.")
    request = events[1].details
    if request != {"source_kind": source["origin"], "boundary": "adapter_invocation"}:
        raise ValueError("Generation provenance and source disagree.")
    if terminal and events[len(expected_kinds) - 2].details != {
        "checks": len(report.results),
        "assertions": 2 * len(report.results),
        "checks_sha256": report.checks_sha256,
        "all_checks_passed": report.all_checks_passed,
    }:
        raise ValueError("Persisted QA completion evidence disagrees.")
