"""Pure synthetic ASGI/metadata tests: no app factory, HTTP listener or database."""

import asyncio
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from scripts.diagnostic_safety import PublicationError
from scripts.observation import (
    CONTRACT,
    ObservationSchemaError,
    ObservationWriter,
    ObservedASGI,
    publication_category,
    request_id,
    route_template,
    validate_observation,
)


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="orba-asgi-observation-")
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.writer = ObservationWriter(self.directory)
        self.identifier = str(uuid4())
        self.base = f"/api/v1/projects/{uuid4()}/orchestration-runs/{uuid4()}"

    def records(self):
        return sorted(
            (json.loads(f.read_text()) for f in self.directory.glob("observation-*.json")),
            key=lambda x: x["sequence"],
        )

    def test_valid_writer_and_consumer(self):
        self.assertTrue(self.writer.publish("api_request_received", request_id=self.identifier))
        record = self.records()[0]
        self.assertEqual(validate_observation(record), record)
        self.assertEqual(record["boundary"], "fastapi_asgi")
        self.assertTrue(record["at"].endswith("Z"))

    def test_missing_identifier_is_unknown_not_fabricated(self):
        self.writer.publish("api_request_received")
        self.assertIsNone(self.records()[0]["request_id"])

    def test_human_routes_and_no_unrelated_payload(self):
        self.assertEqual(
            route_template(self.base + "/human-controls?token=synthetic", "GET"),
            CONTRACT["routes"][2],
        )
        self.assertEqual(
            route_template(self.base + "/approval-policy", "POST"), CONTRACT["routes"][3]
        )
        self.assertIsNone(route_template(self.base + "/human-controls", "POST"))
        self.assertIsNone(request_id(True))

    def test_malformed_records_fail_closed(self):
        self.writer.publish("api_request_received")
        good = self.records()[0]
        for key, value in (
            ("sequence", True),
            ("status", True),
            ("automatic_retries", True),
            ("request_id", "invalid"),
            ("event", []),
            ("boundary", "chromium_network"),
        ):
            with self.subTest(field=key):
                bad = deepcopy(good)
                bad[key] = value
                with self.assertRaises(ObservationSchemaError):
                    validate_observation(bad)

    def test_unknown_fields_are_not_published(self):
        secret = str(uuid4())
        self.assertFalse(self.writer.publish("api_request_received", cookie=secret))
        self.assertEqual(len(self.records()), 0)
        for file in self.directory.iterdir():
            self.assertNotIn(secret, file.read_text(), "Synthetic field was disclosed")
        failure = json.loads(next(self.directory.iterdir()).read_text())
        self.assertEqual(failure["error_category"], "schema_validation_failed")

    def test_error_taxonomy_does_not_publish_exception(self):
        expected = {
            "protected_field": "secret_policy_rejected",
            "duplicate_json_key": "duplicate_json_key",
            "invalid_encoding": "encoding_failed",
            "invalid_json": "schema_validation_failed",
            "unsupported_value": "unsupported_record",
        }
        for code, category in expected.items():
            self.assertEqual(
                publication_category(PublicationError(code, "synthetic-only"), "validation"),
                category,
            )
        self.assertEqual(
            publication_category(TypeError("synthetic-only"), "serialization"),
            "serialization_failed",
        )

    def test_filesystem_fallback_is_safe_and_bounded(self):
        secret = str(uuid4())
        stream = io.StringIO()
        writer = ObservationWriter(self.directory / secret / "absent", fallback=stream.write)
        for _ in range(14):
            self.assertFalse(writer.publish("api_request_received"))
        self.assertNotIn(secret, stream.getvalue())
        lines = stream.getvalue().splitlines()
        self.assertEqual(len(lines), 10)
        for line in lines:
            record = json.loads(line.split(" ", 1)[1])
            self.assertEqual(record["error_category"], "filesystem_write_failed")
            self.assertEqual(record["metadata_publication"], "fallback")

    def test_capture_volume_is_bounded(self):
        self.writer.sequence = 1500
        for _ in range(12):
            self.assertFalse(self.writer.publish("api_request_received"))
        self.assertEqual(self.writer.failures, 12)
        self.assertEqual(len(list(self.directory.glob("publication-failure-*.json"))), 1)
        self.assertEqual(self.records(), [])

    def test_fallback_exception_cannot_disclose_payload(self):
        def bad_sink(_):
            raise RuntimeError("Authorization: synthetic-only")

        writer = ObservationWriter(self.directory / "absent", fallback=bad_sink)
        with redirect_stderr(io.StringIO()) as stream:
            self.assertFalse(writer.publish("api_request_received"))
        self.assertEqual(stream.getvalue(), "")

    def run_asgi(self, app, fail_send=False):
        messages = []

        async def receive():
            return {"type": "http.disconnect"}

        async def send(message):
            if fail_send:
                raise ConnectionResetError("Cookie: synthetic-only")
            messages.append(message)

        scope = {
            "type": "http",
            "method": "POST",
            "path": self.base + "/approval-policy",
            "headers": [
                (b"x-orba-request-id", self.identifier.encode()),
                (b"cookie", b"synthetic-only"),
            ],
        }
        asyncio.run(ObservedASGI(app, self.writer)(scope, receive, send))
        return messages

    def test_actual_asgi_message_projection_preserves_status_and_messages(self):
        body = {
            "type": "http.response.body",
            "body": b"synthetic-private-response",
            "more_body": False,
        }

        async def app(scope, receive, send):
            await receive()
            await send({"type": "http.response.start", "status": 403, "headers": []})
            await send(body)

        messages = self.run_asgi(app)
        self.assertIs(messages[1], body)
        records = self.records()
        self.assertEqual(
            [r["event"] for r in records],
            [
                "api_request_received",
                "api_disconnect_received",
                "api_response_created",
                "api_response_start_sent",
                "api_body_sent",
            ],
        )
        self.assertEqual(records[2]["status"], 403)
        self.assertTrue(all(r["request_id"] == self.identifier for r in records))
        self.assertNotIn("synthetic-private-response", json.dumps(records))

    def test_send_failure_is_not_reported_as_successful_return(self):
        async def app(scope, receive, send):
            await send({"type": "http.response.start", "status": 200})

        with self.assertRaises(ConnectionResetError):
            self.run_asgi(app, fail_send=True)
        self.assertEqual(
            [r["event"] for r in self.records()],
            ["api_request_received", "api_response_created", "api_request_exception"],
        )
        self.assertEqual(self.records()[-1]["error_code"], "ECONNRESET")

    def test_unobserved_routes_are_passed_through(self):
        async def app(scope, receive, send):
            return "unchanged"

        result = asyncio.run(ObservedASGI(app, self.writer)({"type": "lifespan"}, None, None))
        self.assertEqual(result, "unchanged")
        self.assertEqual(self.records(), [])


if __name__ == "__main__":
    unittest.main()
