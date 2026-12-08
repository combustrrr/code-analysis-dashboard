"""Deterministic, provider-neutral pre-egress DLP for AI agent context.

Untrusted repository content must pass this boundary before any future provider
adapter may serialize it.  Decisions and evidence intentionally contain paths,
detector names, and counts only; detected values are never retained.
"""
from __future__ import annotations

import base64
import binascii
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote

from jsonschema import Draft202012Validator

CONTEXT_SCHEMA_VERSION = "agent-context-v1"
EVIDENCE_SCHEMA_VERSION = "ai-egress-evidence-v1"
MAX_CONTEXT_BYTES = 256 * 1024
MAX_RETAINED_TEXT_BYTES = 64 * 1024
MAX_DECODE_LAYERS = 8
SCHEMA_PATH = (Path(__file__).resolve().parents[2] / "config" / "code-analysis" /
               "agent-context-v1.schema.json")
REDACTION = "[REDACTED]"

_PRIVATE_KEY_BEGIN = re.compile(
    r"-----BEGIN (?:PRIVATE KEY|RSA PRIVATE KEY|DSA PRIVATE KEY|EC PRIVATE KEY|"
    r"OPENSSH PRIVATE KEY|ENCRYPTED PRIVATE KEY)-----",
    re.IGNORECASE,
)
_PRIVATE_KEY_END = re.compile(
    r"-----END (?:PRIVATE KEY|RSA PRIVATE KEY|DSA PRIVATE KEY|EC PRIVATE KEY|"
    r"OPENSSH PRIVATE KEY|ENCRYPTED PRIVATE KEY)-----",
    re.IGNORECASE,
)
_AUTHORIZATION = re.compile(
    r"(?im)(?<![A-Za-z0-9_-])['\"]?(?:proxy-)?authorization['\"]?"
    r"[ \t]*[:=][^\r\n]*"
)
_COOKIE = re.compile(
    r"(?im)(?<![A-Za-z0-9_-])['\"]?(?:set-cookie|cookie)['\"]?"
    r"[ \t]*[:=][^\r\n]*"
)
_URL_CREDENTIAL = re.compile(
    r"(?i)\b([a-z][a-z0-9+.-]{0,31}://)[^\s/@:]*:[^\s/@]+@"
)
_KNOWN_TOKEN = re.compile(
    r"(?i)\b(?:gh[pousr]_[A-Za-z0-9_]{20,255}|github_pat_[A-Za-z0-9_]{20,255}|"
    r"sk-(?:proj-)?[A-Za-z0-9_-]{20,255}|AKIA[0-9A-Z]{16})\b"
)
_LABELLED_ASSIGNMENT = re.compile(
    r"(?im)(?<![A-Za-z0-9])['\"]?"
    r"(?P<label>[A-Za-z][A-Za-z0-9_.-]{0,127})['\"]?[ \t]*[:=][ \t]*"
)
_SIGNED_QUERY = re.compile(
    r"(?i)([?&](?:x-amz-signature|signature|sig|token|access_token)=)[^&#\s]+"
)
_EMAIL = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
_SSN = re.compile(r"(?<!\d)\d{3}[- ]\d{2}[- ]\d{4}(?!\d)")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d .()-]{8,}\d)(?!\w)")
_CANDIDATE = re.compile(r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/=_-]{20,}(?![A-Za-z0-9+/=_-])")
_SPLIT_TOKEN = re.compile(
    r"(?i)(?:gh[pousr]_|github_pat_|sk-(?:proj-)?)['\"]?\s*\+\s*['\"]?[A-Za-z0-9_-]{16,}"
)
_STRUCTURAL_KEY_PREFIXES = frozenset({
    "cache", "primary", "foreign", "sort", "partition", "dictionary", "lookup",
    "map", "object", "item", "record", "row", "column", "index", "storage",
    "scan", "slot", "analysis", "database", "dedupe", "idempotency",
})


@dataclass(frozen=True)
class TextSanitization:
    text: str
    detectors: tuple[str, ...]


@dataclass(frozen=True)
class EgressDecision:
    status: str
    payload: dict[str, Any] | None
    evidence: dict[str, Any]


class EgressBlockedError(RuntimeError):
    """Safe exception that never includes rejected payload content."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"AI egress blocked: {reason}")
        self.reason = reason


def _load_schema(path: Path = SCHEMA_PATH) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError("Agent context schema must be an object")
    Draft202012Validator.check_schema(value)
    return value


def _entropy(value: str) -> float:
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for character in value:
        counts[character] = counts.get(character, 0) + 1
    length = len(value)
    return -sum((count / length) * math.log2(count / length)
                for count in counts.values())


def _looks_high_entropy(value: str) -> bool:
    if len(value) < 20 or value.isdigit():
        return False
    entropy = _entropy(value)
    if value.isalpha():
        return len(value) >= 24 and entropy >= 4.0
    classes = sum((any(char.islower() for char in value),
                   any(char.isupper() for char in value),
                   any(char.isdigit() for char in value),
                   any(not char.isalnum() for char in value)))
    # Random service tokens commonly use only lowercase letters and digits.
    # Requiring three classes lets those high-entropy values cross the boundary.
    return classes >= 2 and entropy >= 4.0


def _redact_private_key_blocks(value: str) -> tuple[str, int]:
    """Remove bounded key blocks without a backtracking wildcard expression."""
    pieces: list[str] = []
    cursor = 0
    count = 0
    while begin := _PRIVATE_KEY_BEGIN.search(value, cursor):
        pieces.append(value[cursor:begin.start()])
        pieces.append(REDACTION)
        end = _PRIVATE_KEY_END.search(value, begin.end())
        cursor = end.end() if end is not None else len(value)
        count += 1
    pieces.append(value[cursor:])
    return "".join(pieces), count


def _redact_labelled_secrets(value: str) -> tuple[str, int]:
    """Redact labelled values, treating an unmatched quote as extending to EOL."""
    pieces: list[str] = []
    cursor = 0
    count = 0
    search_cursor = 0
    while match := _LABELLED_ASSIGNMENT.search(value, search_cursor):
        label_parts = tuple(
            part.lower()
            for part in re.split(
                r"[_.-]+|(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])",
                match.group("label"),
            )
            if part
        )
        credential_label = (
            bool(label_parts)
            and (
                label_parts[-1] in {
                    "auth", "password", "passwd", "pwd", "passphrase", "secret", "token",
                    "apikey", "accesskey", "privatekey", "secretkey", "signingkey",
                    "encryptionkey", "masterkey", "rootkey", "sessionkey", "authkey",
                    "clientkey", "providerkey", "webhookkey", "hmackey", "jwtkey",
                    "sshkey", "tlskey", "appkey", "applicationkey", "accesstoken",
                    "authtoken", "clientsecret",
                    "credential", "credentials",
                }
                or label_parts[-2:] in {
                    ("api", "key"),
                    ("secret", "key"),
                    ("access", "key"),
                    ("private", "key"),
                    ("signing", "key"),
                    ("encryption", "key"),
                    ("master", "key"),
                    ("root", "key"),
                    ("session", "key"),
                    ("auth", "key"),
                    ("client", "key"),
                    ("provider", "key"),
                    ("webhook", "key"),
                    ("hmac", "key"),
                    ("jwt", "key"),
                    ("ssh", "key"),
                    ("tls", "key"),
                    ("access", "token"),
                    ("auth", "token"),
                    ("client", "secret"),
                    ("pass", "phrase"),
                }
                or (
                    len(label_parts) >= 2
                    and label_parts[-1] == "key"
                    and label_parts[-2] not in _STRUCTURAL_KEY_PREFIXES
                )
            )
        )
        if not credential_label:
            search_cursor = match.end()
            continue
        pieces.append(value[cursor:match.start()])
        pieces.append(match.group(0))
        value_start = match.end()
        value_end = value_start
        if ((value_start < len(value) and value[value_start] in "\r\n")
                or value.startswith("<<", value_start)):
            value_end = len(value)
        elif value_start < len(value) and value[value_start] in {'"', "'"}:
            quote = value[value_start]
            delimiter = quote * 3
            if value.startswith(delimiter, value_start):
                # Multiline/concatenated string grammars are language-specific.
                # Once a credential uses a triple delimiter, retain no tail that
                # could contain another fragment of the same value.
                value_end = len(value)
            else:
                # Consume the complete physical line. Stopping at the first
                # closing quote can expose a concatenated credential fragment.
                while value_end < len(value) and value[value_end] not in "\r\n":
                    value_end += 1
        elif value_start < len(value) and value[value_start] in "|>":
            # YAML block scalars can carry arbitrary secret text on following lines.
            # Fail closed through the retained field instead of trying to parse YAML.
            value_end = len(value)
        else:
            while value_end < len(value) and value[value_end] not in "\r\n":
                value_end += 1
            fragment = value[value_start:value_end].rstrip()
            if fragment.endswith(("\\", "{", "[", "(")):
                value_end = len(value)
        pieces.append(REDACTION)
        cursor = value_end
        search_cursor = cursor
        count += 1
    pieces.append(value[cursor:])
    return "".join(pieces), count


def _decoded_variants(text: str) -> list[str]:
    variants: list[str] = []
    percent = unquote(text)
    if percent != text:
        variants.append(percent)
    for candidate in _CANDIDATE.findall(text):
        compact = candidate.rstrip("=")
        if len(compact) < 24 or len(compact) % 4 == 1:
            continue
        try:
            decoded = base64.b64decode(candidate + "=" * (-len(candidate) % 4),
                                       altchars=b"-_", validate=True)
            rendered = decoded.decode("utf-8", errors="strict")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if rendered and rendered != candidate:
            variants.append(rendered)
    return variants


def _contains_sensitive(value: str) -> bool:
    pending = [(unicodedata.normalize("NFC", value), 0)]
    seen: set[str] = set()
    while pending:
        normalized, depth = pending.pop()
        if normalized in seen:
            continue
        seen.add(normalized)
        if any(pattern.search(normalized) for pattern in (
                _PRIVATE_KEY_BEGIN, _AUTHORIZATION, _COOKIE, _URL_CREDENTIAL,
                _KNOWN_TOKEN, _SIGNED_QUERY, _EMAIL,
                _SSN, _PHONE, _SPLIT_TOKEN)):
            return True
        _, labelled_secret_count = _redact_labelled_secrets(normalized)
        if labelled_secret_count:
            return True
        if any(_looks_high_entropy(candidate)
               for candidate in _CANDIDATE.findall(normalized)):
            return True
        variants = _decoded_variants(normalized)
        if variants and depth >= MAX_DECODE_LAYERS:
            return True
        pending.extend((variant, depth + 1) for variant in variants)
    return False


def sanitize_retained_text(value: str, *, max_bytes: int = MAX_RETAINED_TEXT_BYTES
                           ) -> TextSanitization:
    """Redact secrets and PII from prompts, output transcripts, or retained logs."""
    text = unicodedata.normalize("NFC", str(value))
    try:
        text_size = len(text.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise EgressBlockedError("retained_text_invalid_unicode") from exc
    if text_size > max_bytes:
        raise EgressBlockedError("retained_text_too_large")
    detectors: set[str] = set()

    def replace(pattern: re.Pattern[str], detector: str,
                replacement: str = REDACTION) -> None:
        nonlocal text
        text, count = pattern.subn(replacement, text)
        if count:
            detectors.add(detector)

    text, private_key_count = _redact_private_key_blocks(text)
    if private_key_count:
        detectors.add("private_key")
    replace(_AUTHORIZATION, "authorization")
    replace(_COOKIE, "cookie")
    replace(_URL_CREDENTIAL, "url_credentials", r"\1[REDACTED]@")
    replace(_KNOWN_TOKEN, "known_token")
    replace(_EMAIL, "email")
    replace(_SSN, "government_id")
    replace(_PHONE, "phone")
    text, labelled_secret_count = _redact_labelled_secrets(text)
    if labelled_secret_count:
        detectors.add("labelled_credential")
    replace(_SIGNED_QUERY, "signed_url", r"\1[REDACTED]")
    replace(_SPLIT_TOKEN, "split_token")

    def redact_entropy(match: re.Match[str]) -> str:
        candidate = match.group(0)
        if _looks_high_entropy(candidate):
            detectors.add("high_entropy")
            return REDACTION
        return candidate

    text = _CANDIDATE.sub(redact_entropy, text)
    for variant in _decoded_variants(text):
        if _contains_sensitive(variant):
            detectors.add("encoded_secret")
            text = REDACTION
            break
    return TextSanitization(text, tuple(sorted(detectors)))


def _sensitive_file(path: str) -> str | None:
    normalized = path.replace("\\", "/").lower()
    name = normalized.rsplit("/", 1)[-1]
    if name == ".env" or name.startswith(".env."):
        return "environment_file"
    if normalized == ".docker/config.json" or normalized.endswith("/.docker/config.json"):
        return "credential_file"
    if name in {
        "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "credentials",
        "credentials.json", ".git-credentials", ".netrc", ".npmrc", ".pypirc",
        "kubeconfig",
    }:
        return "credential_file"
    if name.endswith((".pem", ".key", ".p12", ".pfx", ".jks")):
        return "private_key_file"
    return None


class AIEgressGuard:
    """Validate an exact allowlisted context, redact content, and fail closed."""

    def __init__(self, schema_path: Path = SCHEMA_PATH,
                 max_context_bytes: int = MAX_CONTEXT_BYTES) -> None:
        if max_context_bytes < 1:
            raise ValueError("AI egress limit must be positive")
        self._validator = Draft202012Validator(_load_schema(schema_path))
        self.max_context_bytes = max_context_bytes

    @staticmethod
    def _evidence(status: str, items: list[dict[str, str]], reason: str | None = None
                  ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "schema_version": EVIDENCE_SCHEMA_VERSION,
            "status": status,
            "blocked_egress_items": items,
        }
        if reason is not None:
            result["reason"] = reason
        return result

    def inspect(self, context: object) -> EgressDecision:
        try:
            encoded = json.dumps(context, ensure_ascii=False, separators=(",", ":"),
                                 allow_nan=False).encode("utf-8")
        except (TypeError, ValueError, RecursionError):
            return EgressDecision("blocked", None, self._evidence(
                "blocked", [], "context_not_json"))
        if len(encoded) > self.max_context_bytes:
            return EgressDecision("blocked", None, self._evidence(
                "blocked", [], "context_too_large"))
        clean = json.loads(encoded.decode("utf-8"))
        errors = list(self._validator.iter_errors(cast(Any, clean)))
        if errors:
            return EgressDecision("blocked", None, self._evidence(
                "blocked", [], "context_schema_invalid"))
        if not isinstance(clean, dict):
            return EgressDecision("blocked", None, self._evidence(
                "blocked", [], "context_schema_invalid"))

        # Canonical identity cannot be mutated. Any secret/PII here blocks all egress.
        identity_fields = ("request_id", "repo_id", "repository", "branch_name", "agent_id")
        for field in identity_fields:
            if _contains_sensitive(str(clean[field])):
                item = {"path": f"$.{field}", "detector": "sensitive_identity",
                        "action": "blocked"}
                return EgressDecision("blocked", None, self._evidence(
                    "blocked", [item], "sensitive_identity"))
        for index, finding in enumerate(clean["findings"]):
            for field in ("finding_id", "rule_id", "category"):
                if _contains_sensitive(str(finding[field])):
                    item = {"path": f"$.findings[{index}].{field}",
                            "detector": "sensitive_identity", "action": "blocked"}
                    return EgressDecision("blocked", None, self._evidence(
                        "blocked", [item], "sensitive_identity"))
            if finding["end_line"] < finding["start_line"]:
                return EgressDecision("blocked", None, self._evidence(
                    "blocked", [], "context_semantic_invalid"))
        for window in clean["code_windows"]:
            if window["end_line"] < window["start_line"]:
                return EgressDecision("blocked", None, self._evidence(
                    "blocked", [], "context_semantic_invalid"))

        items: list[dict[str, str]] = []

        def scrub(value: str, path: str) -> str:
            sanitized = sanitize_retained_text(value)
            for detector in sanitized.detectors:
                items.append({"path": path, "detector": detector, "action": "redacted"})
            return sanitized.text

        try:
            for index, finding in enumerate(clean["findings"]):
                finding["file_path"] = scrub(finding["file_path"],
                                              f"$.findings[{index}].file_path")
                finding["title"] = scrub(finding["title"], f"$.findings[{index}].title")
            retained_windows: list[dict[str, Any]] = []
            for index, window in enumerate(clean["code_windows"]):
                blocked_kind = _sensitive_file(window["file_path"])
                if blocked_kind:
                    items.append({"path": f"$.code_windows[{index}]", "detector": blocked_kind,
                                  "action": "removed"})
                    continue
                window["file_path"] = scrub(window["file_path"],
                                             f"$.code_windows[{index}].file_path")
                window["content"] = scrub(window["content"],
                                           f"$.code_windows[{index}].content")
                retained_windows.append(window)
            clean["code_windows"] = retained_windows
            for index, log in enumerate(clean["logs"]):
                log["source"] = scrub(log["source"], f"$.logs[{index}].source")
                log["message"] = scrub(log["message"], f"$.logs[{index}].message")
        except EgressBlockedError as error:
            return EgressDecision("blocked", None, self._evidence(
                "blocked", [], error.reason))

        # Redaction tokens may be longer than the sensitive value they replace.
        # Revalidate the exact outbound representation so an apparently safe
        # decision cannot become unserializable at the provider boundary.
        if list(self._validator.iter_errors(cast(Any, clean))):
            return EgressDecision("blocked", None, self._evidence(
                "blocked", [], "context_schema_invalid"))
        sanitized_bytes = json.dumps(
            clean, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        if len(sanitized_bytes) > self.max_context_bytes:
            return EgressDecision("blocked", None, self._evidence(
                "blocked", [], "context_too_large"))

        status = "redacted" if items else "allowed"
        return EgressDecision(status, clean, self._evidence(status, items))

    def serialize(self, decision: EgressDecision) -> bytes:
        """Serialize only an inspected, allowed/redacted context for provider transport."""
        if decision.status not in {"allowed", "redacted"} or decision.payload is None:
            raise EgressBlockedError(decision.evidence.get("reason", "policy_denied"))
        rechecked = self.inspect(decision.payload)
        if rechecked.status not in {"allowed", "redacted"} or rechecked.payload is None:
            raise EgressBlockedError(rechecked.evidence.get("reason", "policy_denied"))
        return json.dumps(rechecked.payload, ensure_ascii=False, separators=(",", ":"),
                          allow_nan=False, sort_keys=True).encode("utf-8")
