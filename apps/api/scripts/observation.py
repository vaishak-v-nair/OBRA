"""Opt-in diagnostic metadata only. Never imports/starts ORBA or reads request bodies."""

import argparse
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from scripts.diagnostic_safety import PublicationError, encode_evidence

CONTRACT = json.loads(
    (
        Path(__file__).resolve().parents[3] / "scripts/diagnostics/observation-contract.json"
    ).read_text(encoding="utf-8")
)
FAILURE_PREFIX = "ORBA_OBSERVATION_FAILURE "
KEYS = {
    "schema_version",
    "writer_id",
    "sequence",
    "source",
    "pid",
    "at",
    "monotonic_ms",
    "event",
    "boundary",
    "request_id",
    "local_request_id",
    "method",
    "route",
    "status",
    "elapsed_ms",
    "error_code",
    "automatic_retries",
    "socket_id",
    "reused_socket",
    "complete",
    "port",
    "exit_code",
}


class ObservationSchemaError(ValueError):
    def __init__(self):
        super().__init__("Observation schema rejected; record withheld.")


def request_id(value):
    if type(value) is not str or not re.fullmatch(
        r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value
    ):
        return None
    return str(UUID(value))


def route_template(path, method):
    if type(path) is not str or method not in ("GET", "POST"):
        return None
    path = path.split("?", 1)[0].split("#", 1)[0]
    if path == "/api/v1/auth/me" and method == "GET":
        return path
    parts = path.split("/")
    if len(parts) < 7 or parts[:4] != ["", "api", "v1", "projects"] or not request_id(parts[4]):
        return None
    if len(parts) == 7 and parts[5] == "architectures" and request_id(parts[6]) and method == "GET":
        return CONTRACT["routes"][1]
    if len(parts) == 8 and parts[5] == "orchestration-runs" and request_id(parts[6]):
        if method == "GET" and parts[7] == "human-controls":
            return CONTRACT["routes"][2]
        if method == "POST" and parts[7] == "approval-policy":
            return CONTRACT["routes"][3]
    return None


def _number(value):
    return type(value) in (int, float) and 0 <= value < float("inf")


def validate_observation(value):
    valid = type(value) is dict and value.keys() == KEYS
    if not valid:
        raise ObservationSchemaError()
    valid = (
        type(value["schema_version"]) is int
        and value["schema_version"] == 1
        and request_id(value["writer_id"]) is not None
        and type(value["sequence"]) is int
        and 0 < value["sequence"] < 2**53
        and value["source"] in CONTRACT["sources"]
        and type(value["pid"]) is int
        and value["pid"] > 0
        and type(value["at"]) is str
        and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", value["at"])
        and type(value["event"]) is str
        and value["event"] in CONTRACT["events"]
        and CONTRACT["events"][value["event"]] == value["boundary"]
        and value["boundary"] in CONTRACT["source_boundaries"][value["source"]]
        and _number(value["monotonic_ms"])
        and (value["elapsed_ms"] is None or _number(value["elapsed_ms"]))
        and all(
            value[key] is None or request_id(value[key])
            for key in ("request_id", "local_request_id")
        )
        and value["method"] in (None, "GET", "POST")
        and (value["route"] is None or value["route"] in CONTRACT["routes"])
        and (
            value["status"] is None
            or type(value["status"]) is int
            and 100 <= value["status"] <= 599
        )
        and (value["error_code"] is None or value["error_code"] in CONTRACT["errors"])
        and type(value["automatic_retries"]) is int
        and value["automatic_retries"] == 0
        and all(
            value[key] is None or type(value[key]) is bool for key in ("complete", "reused_socket")
        )
        and (
            value["socket_id"] is None or type(value["socket_id"]) is int and value["socket_id"] > 0
        )
        and (value["port"] is None or type(value["port"]) is int and 0 < value["port"] <= 65535)
        and (value["exit_code"] is None or type(value["exit_code"]) is int)
    )
    if not valid:
        raise ObservationSchemaError()
    try:
        datetime.fromisoformat(value["at"])
    except ValueError:
        raise ObservationSchemaError() from None
    return value


def publication_category(error, phase):
    if isinstance(error, PublicationError):
        return {
            "protected_field": "secret_policy_rejected",
            "unsafe_content": "secret_policy_rejected",
            "duplicate_json_key": "duplicate_json_key",
            "invalid_encoding": "encoding_failed",
            "invalid_json": "schema_validation_failed",
            "unsupported_value": "unsupported_record",
            "excessive_depth": "unsupported_record",
        }.get(error.code, "unknown_publication_error")
    if isinstance(error, ObservationSchemaError):
        return "schema_validation_failed"
    if phase == "serialization":
        return "serialization_failed"
    if phase == "filesystem":
        return "filesystem_write_failed"
    return "unknown_publication_error"


class ObservationWriter:
    def __init__(self, directory, fallback=None):
        self.directory = Path(directory)
        self.writer_id = str(uuid4())
        self.sequence = self.failures = self.fallbacks = self.fallback_failures = 0
        self.fallback = fallback or sys.stderr.write

    def publish(self, event, **fields):
        self.sequence += 1
        if self.sequence > 1501:
            self.failures += 1
            return False
        phase = "schema"
        try:
            if self.sequence > 1500:
                raise PublicationError("unsupported_value", "Observation capture limit reached.")
            value = {
                "schema_version": 1,
                "writer_id": self.writer_id,
                "sequence": self.sequence,
                "source": "asgi_observer",
                "pid": os.getpid(),
                "at": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "monotonic_ms": time.monotonic() * 1000,
                "event": event,
                "boundary": CONTRACT["events"].get(event) if type(event) is str else None,
                "request_id": None,
                "local_request_id": None,
                "method": None,
                "route": None,
                "status": None,
                "elapsed_ms": None,
                "error_code": None,
                "automatic_retries": 0,
                "socket_id": None,
                "reused_socket": None,
                "complete": None,
                "port": None,
                "exit_code": None,
                **fields,
            }
            validate_observation(value)
            phase = "validation"
            payload = encode_evidence(value)
            phase = "filesystem"
            with (self.directory / f"observation-{self.writer_id}-{self.sequence:06}.json").open(
                "xb"
            ) as stream:
                stream.write(payload)
            return True
        except (OSError, ValueError, TypeError, RuntimeError) as error:
            self.failures += 1
            metadata = {
                "schema_version": 1,
                "writer_id": self.writer_id,
                "sequence": self.sequence,
                "source": "asgi_observer",
                "pid": os.getpid(),
                "at": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "event": "observer_publication_failed",
                "failed_event": event
                if type(event) is str and event in CONTRACT["events"]
                else "unsupported_record",
                "phase": phase,
                "error_category": publication_category(error, phase),
                "publication_outcome": "withheld",
                "metadata_publication": "published",
                "request_id": request_id(fields.get("request_id")),
            }
            try:
                payload = encode_evidence(metadata)
                with (
                    self.directory / f"publication-failure-{self.writer_id}-{self.sequence}.json"
                ).open("xb") as stream:
                    stream.write(payload)
            except (OSError, ValueError, TypeError, RuntimeError):
                metadata["metadata_publication"] = "fallback"
                self.fallbacks += 1
                if self.fallbacks <= 10:
                    try:
                        self.fallback(
                            FAILURE_PREFIX
                            + encode_evidence(metadata).decode().replace("\n", "")
                            + "\n"
                        )
                    except (OSError, ValueError, TypeError, RuntimeError):
                        self.fallback_failures += 1  # Never disclose exception text.
            return False


class ObservedASGI:
    """Pass messages unchanged; observations distinguish creation from successful send."""

    def __init__(self, app, writer):
        self.app, self.writer = app, writer

    async def __call__(self, scope, receive, send):
        route = (
            route_template(scope.get("path"), scope.get("method"))
            if scope["type"] == "http"
            else None
        )
        if not route:
            return await self.app(scope, receive, send)
        label = None
        for key, value in scope.get("headers", ()):
            if key.lower() == b"x-orba-request-id":
                try:
                    label = request_id(value.decode("ascii"))
                except UnicodeError:
                    pass
        started = time.monotonic()
        info = {
            "request_id": label,
            "local_request_id": str(uuid4()),
            "method": scope["method"],
            "route": route,
        }

        def record(event, **fields):
            self.writer.publish(
                event, **info, elapsed_ms=(time.monotonic() - started) * 1000, **fields
            )

        record("api_request_received")

        async def observed_receive():
            message = await receive()
            if message["type"] == "http.disconnect":
                record("api_disconnect_received")
            return message

        async def observed_send(message):
            if message["type"] == "http.response.start":
                record("api_response_created", status=message["status"])
            await send(message)
            if message["type"] == "http.response.start":
                record("api_response_start_sent", status=message["status"])
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                record("api_body_sent", complete=True)

        try:
            await self.app(scope, observed_receive, observed_send)
        except BaseException as error:
            code = (
                "ECONNRESET"
                if isinstance(error, ConnectionResetError)
                else "request_timeout"
                if isinstance(error, TimeoutError)
                else "other"
            )
            record("api_request_exception", error_code=code)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Offline observation contract; never starts services."
    )
    parser.add_argument("--contract", action="store_true", required=True)
    parser.parse_args()
    print(encode_evidence(CONTRACT).decode())
