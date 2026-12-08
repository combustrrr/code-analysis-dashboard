"""Provider-neutral AI finding validation, retry, quarantine, and identity.

This module has no provider or network dependency. Model output is untrusted input: only
schema-valid ``ai-finding-v1`` rows can leave the gate, and invalid payload content is
never copied into errors, logs, or quarantine evidence.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from scripts.code_analysis.ai_egress import sanitize_retained_text

FINDING_SCHEMA_VERSION = "ai-finding-v1"
BATCH_SCHEMA_VERSION = "ai-finding-batch-v1"
QUARANTINE_SCHEMA_VERSION = "ai-finding-quarantine-v1"
MAX_RESPONSE_BYTES = 512 * 1024
MAX_FINDINGS_PER_RESPONSE = 100
MAX_JSON_NESTING = 64
SCHEMA_PATH = (Path(__file__).resolve().parents[2] / "config" / "code-analysis" /
               "ai-finding-v1.schema.json")
HEX_DIGEST = re.compile(r"^[0-9a-f]{64}$")
AGENT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")


@dataclass(frozen=True)
class FingerprintInput:
    """Trusted identity inputs used to derive one stable AI advisory ID."""

    agent_id: str
    rule_id: str
    file_path: str
    code_window: str
    model_id: str
    prompt_hash: str


@dataclass(frozen=True)
class GateOutcome:
    """Accepted findings or value-free quarantine evidence."""

    status: str
    attempts: int
    findings: tuple[dict[str, Any], ...]
    quarantine: dict[str, Any] | None


class _DuplicateKeyError(ValueError):
    pass


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError(key)
        result[key] = value
    return result


def _reject_non_json_number(value: str) -> None:
    raise ValueError(value)


def _safe_path(parts: Any) -> str:
    values = list(parts)
    if not values:
        return "$"
    return "$" + "".join(f"[{part}]" if isinstance(part, int) else f".{part}"
                          for part in values)


def _error(code: str, path: str = "$") -> dict[str, str]:
    return {"code": code, "path": path}


def _json_nesting_exceeds(text: str, limit: int = MAX_JSON_NESTING) -> bool:
    depth = 0
    in_string = False
    escaped = False
    for character in text:
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
        elif character == '"':
            in_string = True
        elif character in "[{":
            depth += 1
            if depth > limit:
                return True
        elif character in "]}":
            depth = max(0, depth - 1)
    return False


def normalize_code_window(value: str) -> str:
    """Normalize platform line endings and trailing whitespace without changing code."""
    text = unicodedata.normalize("NFC", str(value)).replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip(" \t") for line in text.split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def normalize_file_path(value: str) -> str:
    """Return a Unicode-normalized repository-relative path for AI identity."""
    path = unicodedata.normalize("NFC", str(value)).replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    parts = [part for part in path.split("/") if part not in {"", "."}]
    if (not parts or path.startswith("/") or re.match(r"^[A-Za-z]:/", path)
            or any(part == ".." for part in parts)):
        raise ValueError("file_path must be repository-relative")
    return "/".join(parts)


def finding_fingerprint(identity: FingerprintInput) -> str:
    """Hash the canonical six-part AI finding identity as an unambiguous JSON tuple."""
    if not identity.agent_id or not identity.rule_id or not identity.model_id:
        raise ValueError("agent_id, rule_id, and model_id are required")
    if not HEX_DIGEST.fullmatch(identity.prompt_hash):
        raise ValueError("prompt_hash must be a lowercase SHA-256 digest")
    canonical = json.dumps([
        unicodedata.normalize("NFC", identity.agent_id),
        unicodedata.normalize("NFC", identity.rule_id),
        normalize_file_path(identity.file_path),
        normalize_code_window(identity.code_window),
        unicodedata.normalize("NFC", identity.model_id),
        identity.prompt_hash,
    ], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def finding_id(identity: FingerprintInput) -> str:
    return f"{FINDING_SCHEMA_VERSION}:{finding_fingerprint(identity)}"


def _load_schema(path: Path = SCHEMA_PATH) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError("AI finding schema must be an object")
    Draft202012Validator.check_schema(value)
    return value


class AIFindingGate:
    """Validate one bounded model response, retry once, then quarantine safely."""

    def __init__(self, schema_path: Path = SCHEMA_PATH,
                 max_response_bytes: int = MAX_RESPONSE_BYTES,
                 max_findings: int = MAX_FINDINGS_PER_RESPONSE) -> None:
        if max_response_bytes < 1 or max_findings < 1:
            raise ValueError("AI gate limits must be positive")
        self._validator = Draft202012Validator(_load_schema(schema_path))
        self.max_response_bytes = max_response_bytes
        self.max_findings = max_findings

    def _decode(self, payload: object) -> tuple[object | None, int, list[dict[str, str]]]:
        if isinstance(payload, bytes):
            size = len(payload)
            if size > self.max_response_bytes:
                return None, size, [_error("response_too_large")]
            try:
                text = payload.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                return None, size, [_error("response_not_utf8")]
        elif isinstance(payload, str):
            text = payload
            try:
                size = len(text.encode("utf-8"))
            except UnicodeEncodeError:
                return None, 0, [_error("response_invalid_unicode")]
            if size > self.max_response_bytes:
                return None, size, [_error("response_too_large")]
        else:
            try:
                text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"),
                                  allow_nan=False)
            except RecursionError:
                return None, 0, [_error("response_nesting_invalid")]
            except (TypeError, ValueError):
                return None, 0, [_error("response_not_json")]
            try:
                size = len(text.encode("utf-8"))
            except UnicodeEncodeError:
                return None, 0, [_error("response_invalid_unicode")]
            if size > self.max_response_bytes:
                return None, size, [_error("response_too_large")]
        if _json_nesting_exceeds(text):
            return None, size, [_error("response_nesting_invalid")]
        try:
            value = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                               parse_constant=_reject_non_json_number)
        except _DuplicateKeyError:
            return None, size, [_error("duplicate_json_key")]
        except RecursionError:
            return None, size, [_error("response_nesting_invalid")]
        except (json.JSONDecodeError, ValueError):
            return None, size, [_error("response_not_json")]
        return value, size, []

    def validate_response(self, payload: object) -> tuple[list[dict[str, Any]],
                                                           list[dict[str, str]], int]:
        """Validate the strict batch wrapper and every exact ai-finding-v1 row."""
        decoded, size, errors = self._decode(payload)
        if errors:
            return [], errors, size
        if not isinstance(decoded, dict):
            return [], [_error("batch_not_object")], size
        if set(decoded) != {"schema_version", "findings"}:
            return [], [_error("batch_fields_invalid")], size
        if decoded.get("schema_version") != BATCH_SCHEMA_VERSION:
            return [], [_error("batch_version_invalid", "$.schema_version")], size
        rows = decoded.get("findings")
        if not isinstance(rows, list):
            return [], [_error("findings_not_array", "$.findings")], size
        if not rows or len(rows) > self.max_findings:
            return [], [_error("finding_count_invalid", "$.findings")], size
        validated: list[dict[str, Any]] = []
        validation_errors: list[dict[str, str]] = []
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                validation_errors.append(_error("finding_not_object", f"$.findings[{index}]"))
                continue
            try:
                json.dumps(row, ensure_ascii=False, allow_nan=False).encode("utf-8")
            except UnicodeEncodeError:
                validation_errors.append(_error(
                    "response_invalid_unicode", f"$.findings[{index}]"
                ))
            for issue in sorted(self._validator.iter_errors(row),
                                key=lambda item: (
                                    ".".join(str(part) for part in item.absolute_path),
                                    item.validator or "",
                                )):
                validation_errors.append(_error(
                    f"schema_{issue.validator or 'invalid'}",
                    f"$.findings[{index}]" + _safe_path(issue.absolute_path).removeprefix("$"),
                ))
            confidence = row.get("confidence")
            if isinstance(confidence, float) and not math.isfinite(confidence):
                validation_errors.append(_error("confidence_not_finite",
                                                f"$.findings[{index}].confidence"))
            start = row.get("start_line")
            end = row.get("end_line")
            if isinstance(start, int) and isinstance(end, int) and end < start:
                validation_errors.append(_error("line_range_invalid",
                                                f"$.findings[{index}].end_line"))
            validated.append(dict(row))
        if validation_errors:
            return [], validation_errors, size
        return validated, [], size

    def run(self, producer: Callable[[int, tuple[str, ...]], object], *, agent_id: str,
            model_id: str, prompt_hash: str,
            code_window_for: Callable[[Mapping[str, Any]], str],
            quarantine_path: Path | None = None) -> GateOutcome:
        """Call a producer at most twice and return accepted or quarantined evidence."""
        if not AGENT_ID.fullmatch(agent_id):
            raise ValueError("agent_id is invalid")
        if not MODEL_ID.fullmatch(model_id):
            raise ValueError("model_id is invalid")
        if not HEX_DIGEST.fullmatch(prompt_hash):
            raise ValueError("prompt_hash must be a lowercase SHA-256 digest")
        if (sanitize_retained_text(agent_id).detectors
                or sanitize_retained_text(model_id).detectors):
            raise ValueError("agent or model identity contains sensitive material")
        attempt_evidence: list[dict[str, Any]] = []
        previous_codes: tuple[str, ...] = ()
        for attempt in (1, 2):
            try:
                payload = producer(attempt, previous_codes)
            except Exception:  # noqa: BLE001 -- provider details must not escape into logs/evidence.
                errors = [_error("producer_error")]
                size = 0
                rows: list[dict[str, Any]] = []
            else:
                rows, errors, size = self.validate_response(payload)
            if not errors:
                accepted: list[dict[str, Any]] = []
                identities: set[str] = set()
                for row in rows:
                    if (sanitize_retained_text(str(row["rule_id"])).detectors
                            or sanitize_retained_text(str(row["file_path"])).detectors):
                        errors = [_error("sensitive_finding_identity")]
                        break
                    for field in ("title", "evidence", "remediation"):
                        row[field] = sanitize_retained_text(str(row[field])).text
                    sanitized_issues = sorted(
                        self._validator.iter_errors(row),
                        key=lambda item: (
                            ".".join(str(part) for part in item.absolute_path),
                            item.validator or "",
                        ),
                    )
                    if sanitized_issues:
                        issue = sanitized_issues[0]
                        errors = [_error(
                            f"sanitized_schema_{issue.validator or 'invalid'}",
                            f"$.findings[{len(accepted)}]"
                            + _safe_path(issue.absolute_path).removeprefix("$"),
                        )]
                        break
                    try:
                        stable_id = finding_id(FingerprintInput(
                            agent_id=agent_id,
                            rule_id=str(row["rule_id"]),
                            file_path=str(row["file_path"]),
                            code_window=code_window_for(row),
                            model_id=model_id,
                            prompt_hash=prompt_hash,
                        ))
                    except (KeyError, TypeError, ValueError):
                        errors = [_error("fingerprint_input_invalid")]
                        break
                    if stable_id in identities:
                        errors = [_error("duplicate_fingerprint")]
                        break
                    identities.add(stable_id)
                    accepted.append({"finding_id": stable_id, **row})
                if not errors:
                    return GateOutcome("accepted", attempt, tuple(accepted), None)
            previous_codes = tuple(sorted({item["code"] for item in errors}))
            attempt_evidence.append({
                "attempt": attempt,
                "response_bytes": size,
                "errors": errors,
            })
        quarantine = {
            "schema_version": QUARANTINE_SCHEMA_VERSION,
            "status": "quarantined",
            "agent_id": agent_id,
            "model_id": model_id,
            "prompt_hash": prompt_hash,
            "attempts": attempt_evidence,
        }
        if quarantine_path is not None:
            quarantine_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = quarantine_path.with_name(quarantine_path.name + ".tmp")
            temporary.write_text(json.dumps(quarantine, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8")
            temporary.replace(quarantine_path)
        return GateOutcome("quarantined", 2, (), quarantine)
