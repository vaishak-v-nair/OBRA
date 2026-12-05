"""Protect failure reports before terminal/JUnit publication, preserving outcomes."""

import re

from scripts.diagnostic_safety import redact_text

WORKER_CREDENTIAL = re.compile(r"orba_wkr_[0-9a-fA-F-]{36}\.[A-Za-z0-9_-]{40,}")


def redact(value: str) -> str:
    return WORKER_CREDENTIAL.sub("<redacted-worker-credential>", value)


class WorkerHeaders(dict):
    def __repr__(self):
        return redact(super().__repr__())


def protect_report(report):
    # Keep the existing worker repr contract, then apply the shared publication
    # policy before pytest serializes reports. Never alter outcome, assertions,
    # test identity, timing or failure status.
    if report.longrepr is not None:
        rendered = str(report.longrepr)
        safe = redact_text(redact(rendered))
        if safe != rendered:
            report.longrepr = safe
    report.sections = [(name, redact_text(redact(content))) for name, content in report.sections]
