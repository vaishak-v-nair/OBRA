"""Publication boundary for diagnostics, never a transformation of authoritative proof.

Whole records are sanitized before writing. Oversize records are withheld entirely;
partial token/chunk prefixes never reach disk. Unknown unlabeled content is not a
secret detector: producers must project safe fields instead of logging raw payloads.
"""

import base64
import codecs
import json
import math
import re

REDACTED = "[REDACTED]"
MAX_LINE = 65536
SECRET_FIELD = re.compile(
    r"^(?:cookie|set[-_]?cookie|authorization|proxy[-_]?authorization|"
    r"x[-_]?csrf[-_]?token|csrf[-_]?token|session[-_]?token|session[-_]?cookie|"
    r"access[-_]?token|refresh[-_]?token|invitation[-_]?token|invite[-_]?token|"
    r"worker[-_]?credential|api[-_]?key|gemini[-_]?api[-_]?key|orba[-_].*api[-_]?key|"
    r"password|new[-_]?password|old[-_]?password|confirm[-_]?password)$",
    re.IGNORECASE,
)
HEADER = re.compile(
    r"(?im)^(\s*(?:[-*>]\s*)?(?:cookie|set-cookie|authorization|proxy-authorization|"
    r"x-csrf-token|x-api-key)\s*:\s*).*$"
)
FIELD = re.compile(
    r"""(?ix)(["']?(?:password|new_password|old_password|confirm_password|api_key|"""
    r"""gemini_api_key|orba_pm_api_key|orba_architect_api_key|csrf_token|session_token|"""
    r"""access_token|refresh_token|invitation_token|worker_credential|cookie|set-cookie|"""
    r"""authorization|x-csrf-token)["']?\s*[:=]\s*)(["'])(.*?)\2"""
)
BARE = re.compile(
    r"(?i)\b(password|api[_-]?key|csrf[_-]?token|session[_-]?token|invite(?:ation)?[_-]?"
    r"token|worker[_-]?credential)=([^\s&;\"'<>]+)"
)
TOKENS = re.compile(
    r"orba_wkr_[0-9a-fA-F-]{36}\.[A-Za-z0-9_-]{40,}|"
    r"\bAIza[A-Za-z0-9_-]{20,}|\bBearer\s+(?!\[REDACTED\])[^\s\"'<>]+|"
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
)
QUERY = re.compile(r"([?&][A-Za-z0-9_.%~-]+=)[^\s&#\"'<>]+")
INVITE_PATH = re.compile(r"(/(?:invite|invitations|reset-password)/)(?!accept\b)[^/?\s\"'<>]+")
NESTED_JSON = re.compile(r'^\s*(?:\{\s*(?:["}]|$)|\[\s*(?:["{\[\]0-9-]|true\b|false\b|null\b|$))')
HEADER_CONTAINER = re.compile(
    r"^(?:(?:request|response|http)[-_]?)?headers?$|^(?:credentials?|cookies)$", re.IGNORECASE
)
BASIC = re.compile(r"\bBasic\s+([A-Za-z0-9+/]{4,}={0,2})")


class PublicationError(ValueError):
    """Fixed safe diagnostics: never include rejected keys, values or parser causes."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def _members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PublicationError(
                "duplicate_json_key", "Evidence contains duplicate JSON object keys."
            )
        result[key] = value
    return result


def _invalid_number(_):
    raise PublicationError("unsupported_value", "Evidence contains an unsupported JSON number.")


def parse_evidence_json(data):
    """Strict UTF8/JSON with decoded member uniqueness, including nested objects."""
    try:
        if type(data) is str:
            data.encode("utf-8", "strict")
            text = data
        elif type(data) in (bytes, bytearray):
            text = bytes(data).decode("utf-8", "strict")
        else:
            raise PublicationError("invalid_encoding", "Evidence input must be UTF8 JSON.")
        return json.loads(text, object_pairs_hook=_members, parse_constant=_invalid_number)
    except PublicationError:
        raise
    except UnicodeError:
        raise PublicationError("invalid_encoding", "Evidence has invalid UTF8 encoding.") from None
    except (ValueError, RecursionError):
        raise PublicationError("invalid_json", "Evidence is malformed JSON.") from None


def _basic(match):
    try:
        decoded = base64.b64decode(match[1], validate=True)
        return REDACTED if b":" in decoded else match[0]
    except ValueError:
        return match[0]


def redact_text(value):
    value = HEADER.sub(lambda m: m[1] + REDACTED, value)
    value = FIELD.sub(lambda m: m[1] + m[2] + REDACTED + m[2], value)
    value = BARE.sub(lambda m: m[1] + "=" + REDACTED, value)
    value = TOKENS.sub(REDACTED, value)
    value = BASIC.sub(_basic, value)
    value = QUERY.sub(lambda m: m[1] + REDACTED, value)
    return INVITE_PATH.sub(lambda m: m[1] + REDACTED, value)


def _endpoint(value):
    from pydantic import ValidationError

    from orba.architect_schemas import Endpoint

    try:
        Endpoint.model_validate(value)
        return True
    except ValidationError:
        return False


def _header_value_keys(value, headers=False):
    if (
        headers
        and type(value) in (list, tuple)
        and len(value) == 2
        and type(value[0]) is str
        and SECRET_FIELD.fullmatch(value[0])
    ):
        return {1}
    if type(value) is dict and any(
        type(k) is str
        and k.lower() in {"name", "key"}
        and type(v) is str
        and SECRET_FIELD.fullmatch(v)
        for k, v in value.items()
    ):
        return {k for k in value if type(k) is str and k.lower() == "value"}
    return set()


def _child_role(role, key, child, headers):
    if headers:
        return ""
    if key == "architecture" and type(child) is dict:
        return "architecture"
    if (
        role == "architecture"
        and key == "document"
        and type(child) is dict
        and type(child.get("schema_version")) is int
        and child["schema_version"] == 1
    ):
        return "document"
    if role == "document" and key == "api_design":
        return "api_design"
    if role == "api_design" and key == "endpoints" and type(child) is list:
        return "endpoints"
    if role == "endpoints" and type(key) is int and type(child) is dict and _endpoint(child):
        return "endpoint"
    return ""


def assert_safe_evidence(value, depth=0):
    """Safety only; strict proof/SQL validators still establish evidence correctness."""
    _assert_value(value, depth, "", False)


def _assert_value(value, depth, role, headers):
    if depth > 80:
        raise PublicationError("excessive_depth", "Evidence exceeds the safe publication depth.")
    if type(value) is dict:
        rows = value.items()
    elif type(value) in (list, tuple):
        rows = enumerate(value)
    elif type(value) is str:
        try:
            value.encode("utf-8", "strict")
        except UnicodeError:
            raise PublicationError(
                "invalid_encoding", "Evidence has invalid UTF8 string content."
            ) from None
        if NESTED_JSON.match(value):
            # An encoded attachment cannot invent an architecture-role exception.
            _assert_value(parse_evidence_json(value), depth + 1, "", True)
        elif redact_text(value) != value:
            raise PublicationError("unsafe_content", "Evidence contains unsafe diagnostic content.")
        return
    elif value is None or type(value) is bool:
        return
    elif type(value) is int or (type(value) is float and math.isfinite(value)):
        if abs(value) > 9007199254740991 and int(value) == value:
            raise PublicationError(
                "unsupported_value", "Evidence contains an unsupported JSON number."
            )
        return
    else:
        raise PublicationError("unsupported_value", "Evidence contains an unsupported JSON value.")
    header_keys = _header_value_keys(value, headers)
    for key, item in rows:
        if key in header_keys and item not in (None, "", REDACTED):
            raise PublicationError(
                "protected_field", "Evidence contains a protected credential field."
            )
        if type(value) is dict:
            if type(key) is not str:
                raise PublicationError(
                    "unsupported_value", "Evidence contains an unsupported JSON member."
                )
            try:
                key.encode("utf-8", "strict")
            except UnicodeError:
                raise PublicationError(
                    "invalid_encoding", "Evidence has invalid UTF8 member content."
                ) from None
            domain_prose = role == "endpoint" and key == "authorization" and not headers
            if (
                SECRET_FIELD.fullmatch(key)
                and not domain_prose
                and item not in (None, "", REDACTED)
            ):
                raise PublicationError(
                    "protected_field", "Evidence contains a protected credential field."
                )
        next_headers = headers or (type(key) is str and bool(HEADER_CONTAINER.fullmatch(key)))
        _assert_value(item, depth + 1, _child_role(role, key, item, next_headers), next_headers)


def encode_evidence(value):
    """Fully validate and serialize BEFORE opening a destination. No newline translation."""
    assert_safe_evidence(value)
    try:
        payload = (json.dumps(value, indent=2, allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise PublicationError("unsupported_value", "Evidence serialization failed.") from None
    assert_safe_evidence(parse_evidence_json(payload))
    return payload


def publish_evidence_file(path, data):
    """Validate and exclusively write the same owned UTF8 bytes; never normalize proof."""
    try:
        if type(data) is str:
            raw = data.encode("utf-8", "strict")
        elif type(data) in (bytes, bytearray):
            raw = bytes(data)
        else:
            raise PublicationError("invalid_encoding", "Evidence input must be UTF8 JSON.")
    except UnicodeError:
        raise PublicationError("invalid_encoding", "Evidence has invalid UTF8 encoding.") from None
    value = parse_evidence_json(raw)
    assert_safe_evidence(value)
    with path.open("xb") as stream:
        stream.write(raw)


def sanitize_diagnostic(value):
    """Bounded JSON diagnostic projection. Ambiguous nested JSON withholds the record."""
    secrets = set()

    def collect_secret(item, depth):
        if depth > 16:
            raise ValueError("diagnostic depth")
        if type(item) is str:
            if item not in ("", REDACTED):
                secrets.add(item)
            if NESTED_JSON.match(item):
                collect_secret(parse_evidence_json(item), depth + 1)
        elif type(item) is dict:
            for child in item.values():
                collect_secret(child, depth + 1)
        elif type(item) in (list, tuple):
            for child in item:
                collect_secret(child, depth + 1)

    def collect(item, depth=0, headers=False):
        if depth > 16:
            raise ValueError("diagnostic depth")
        if type(item) is str and NESTED_JSON.match(item):
            collect(parse_evidence_json(item), depth + 1, headers)
        elif type(item) is dict:
            if len(item) > 2000:
                raise ValueError("diagnostic size")
            header_keys = _header_value_keys(item, headers)
            for key, child in item.items():
                if SECRET_FIELD.fullmatch(key) or key in header_keys:
                    collect_secret(child, depth + 1)
                else:
                    collect(child, depth + 1, headers or bool(HEADER_CONTAINER.fullmatch(key)))
        elif type(item) is list:
            if len(item) > 2000:
                raise ValueError("diagnostic size")
            header_keys = _header_value_keys(item, headers)
            for key, child in enumerate(item):
                if key in header_keys:
                    collect_secret(child, depth + 1)
                else:
                    collect(child, depth + 1, headers)

    def project(item, depth=0, headers=False):
        if depth > 16:
            return "[diagnostic depth withheld]"
        if type(item) is str:
            if len(item) > MAX_LINE:
                return "[diagnostic record withheld: size limit]"
            if NESTED_JSON.match(item):
                return json.dumps(project(parse_evidence_json(item), depth + 1, headers))
            for secret in secrets:
                item = item.replace(secret, REDACTED)
            return redact_text(item)
        if type(item) is dict:
            header_keys = _header_value_keys(item, headers)
            return {
                k: REDACTED
                if SECRET_FIELD.fullmatch(k) or k in header_keys
                else project(v, depth + 1, headers or bool(HEADER_CONTAINER.fullmatch(k)))
                for k, v in item.items()
            }
        if type(item) is list:
            header_keys = _header_value_keys(item, headers)
            return [
                REDACTED if k in header_keys else project(v, depth + 1, headers)
                for k, v in enumerate(item)
            ]
        return item

    try:
        collect(value)
        return project(value)
    except (ValueError, TypeError, RecursionError):
        result = {"diagnostic": "Structured diagnostic withheld: ambiguous or unsupported content."}
        status = value.get("status") if type(value) is dict else None
        if (type(status) is int and 100 <= status <= 599) or status in (
            "failed",
            "passed",
            "skipped",
            "timedOut",
            "interrupted",
        ):
            result["status"] = status
        return result


class SafeLineWriter:
    """Bounded incremental UTF8 decoding; no raw diagnostic bytes are persisted."""

    def __init__(self, stream, limit=MAX_LINE):
        self.stream, self.limit = stream, limit
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.pending = ""
        self.withholding = False
        self.withheld_lines = 0

    def feed(self, chunk):
        self._accept(self.decoder.decode(chunk))

    def _accept(self, text):
        for part in text.splitlines(keepends=True):
            ended = part.endswith(("\n", "\r"))
            if not self.withholding:
                self.pending += part
                if len(self.pending) > self.limit:
                    self.pending, self.withholding = "", True
            if ended:
                self._publish()

    def _publish(self):
        if self.withholding:
            self.stream.write("[diagnostic record withheld: size limit]\n")
            self.withheld_lines += 1
        elif self.pending:
            if NESTED_JSON.match(self.pending):
                try:
                    value = sanitize_diagnostic(parse_evidence_json(self.pending))
                    self.stream.write(json.dumps(value, allow_nan=False) + "\n")
                except (ValueError, TypeError, RecursionError):
                    self.stream.write(
                        "[structured diagnostic withheld: invalid or ambiguous JSON]\n"
                    )
            else:
                self.stream.write(redact_text(self.pending))
        self.pending, self.withholding = "", False
        self.stream.flush()

    def finish(self):
        self._accept(self.decoder.decode(b"", final=True))
        self._publish()
