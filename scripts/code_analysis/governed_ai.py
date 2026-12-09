"""Governed read-only AI pilot orchestration.

The provider is deliberately hidden behind a control-plane client.  This module never
accepts or handles a provider credential: it sends only an already-DLP-inspected
``agent-context-v1`` document and receives untrusted model output plus usage counts.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from typing import Any, Protocol

from scripts.code_analysis.ai_contracts import AIFindingGate
from scripts.code_analysis.ai_egress import AIEgressGuard, EgressBlockedError

AGENT_ID = "security-reviewer"
SCANNER_ID = "governed-ai-reviewer"
MODEL_ID = "fixture/read-only-reviewer-v1"
MODEL_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:@/-]{0,127}$")
PROMPT_VERSION = "read-only-reviewer-v1"
PROMPT = (
    "You are a read-only application security reviewer. Return only "
    "ai-finding-batch-v1 JSON. Do not claim deterministic proof. Use only supplied "
    "redacted context."
)
PROMPT_HASH = hashlib.sha256(PROMPT.encode("utf-8")).hexdigest()
MAX_COMPLETION_TOKENS_PER_ATTEMPT = 1024
MAX_PROVIDER_ATTEMPTS = 2
MAX_CONTROL_RESPONSE_BYTES = 1024 * 1024
CONTROL_PLANE_TIMEOUT_SECONDS = 40.0


class GovernanceError(RuntimeError):
    """A safe control-plane failure containing only a stable error code."""

    def __init__(self, code: str, status: int = 503) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


class GovernanceClient(Protocol):
    def reserve(self, body: dict[str, Any]) -> dict[str, Any]: ...
    def invoke(self, body: dict[str, Any]) -> dict[str, Any]: ...
    def settle(self, body: dict[str, Any]) -> dict[str, Any]: ...
    def release(self, body: dict[str, Any]) -> dict[str, Any]: ...


@dataclass(frozen=True)
class PilotOutcome:
    status: str
    reason: str
    findings: tuple[dict[str, Any], ...]
    telemetry: dict[str, Any]
    quarantine: dict[str, Any] | None = None


def _bounded_code_window(context: dict[str, Any], finding: dict[str, Any]) -> str:
    path = finding.get("file_path")
    start = finding.get("start_line")
    end = finding.get("end_line")
    for window in context.get("code_windows", []):
        window_start = window.get("start_line")
        window_end = window.get("end_line")
        if (window.get("file_path") == path
                and type(start) is int and type(end) is int
                and type(window_start) is int and type(window_end) is int
                and window_start <= start <= end <= window_end):
            return str(window.get("content") or "")
    raise ValueError("finding is outside the supplied code windows")


def _token_estimate(payload: bytes) -> int:
    # Reserving one token per UTF-8 byte is intentionally conservative and keeps
    # provider-token variance from bypassing the hard service cap.
    return max(1, len(payload))


def _telemetry(**values: Any) -> dict[str, Any]:
    allowed = {
        "execution_status", "dlp_status", "budget_status", "provider_status",
        "finding_status", "model", "prompt_tokens", "completion_tokens",
        "estimated_usd", "actual_usd", "pricing_revision", "attempts",
        "redaction_count", "denial_reason", "release_status",
    }
    result = {key: value for key, value in values.items() if key in allowed and value is not None}
    return {"schema_version": "ai-execution-telemetry-v1", **result}


def execute_governed_review(context: dict[str, Any], governance: GovernanceClient, *,
                            tenant_id: str, guard: AIEgressGuard | None = None,
                            gate: AIFindingGate | None = None,
                            reservation_id: str | None = None,
                            model_id: str = MODEL_ID) -> PilotOutcome:
    """Execute DLP -> reserve -> provider -> validate -> settle/release."""
    if not MODEL_IDENTIFIER.fullmatch(model_id):
        raise ValueError("model_id is invalid")
    guard = guard or AIEgressGuard(max_context_bytes=64 * 1024)
    gate = gate or AIFindingGate()
    decision = guard.inspect(context)
    redactions = len(decision.evidence.get("blocked_egress_items", []))
    if decision.status == "blocked" or decision.payload is None:
        return PilotOutcome("redacted", str(decision.evidence.get("reason") or "dlp_blocked"), (),
            _telemetry(execution_status="redacted", dlp_status="blocked",
                       budget_status="not_reserved", provider_status="not_called",
                       finding_status="not_produced", redaction_count=redactions))
    try:
        serialized = guard.serialize(decision)
    except EgressBlockedError:
        return PilotOutcome("redacted", "dlp_blocked", (),
            _telemetry(execution_status="redacted", dlp_status="blocked",
                       budget_status="not_reserved", provider_status="not_called",
                       finding_status="not_produced", redaction_count=redactions))

    reserve_id = reservation_id or str(uuid.uuid4())
    per_attempt_prompt = _token_estimate(serialized)
    reserve_body = {
        "schema_version": "ai-budget-reservation-v1", "tenant_id": tenant_id,
        "reservation_id": reserve_id, "scan_id": str(context["request_id"]),
        "repo_id": int(context["repo_id"]), "branch": str(context["branch_name"]),
        "pr_number": int(context["pr_number"]), "scanner_id": SCANNER_ID,
        "model": model_id, "prompt_tokens": per_attempt_prompt * MAX_PROVIDER_ATTEMPTS,
        "completion_tokens": MAX_COMPLETION_TOKENS_PER_ATTEMPT * MAX_PROVIDER_ATTEMPTS,
    }
    try:
        reservation = governance.reserve(reserve_body)
    except GovernanceError as error:
        status = "budget_denied" if error.status in {409, 429, 503} else "quarantined"
        return PilotOutcome(status, error.code, (), _telemetry(
            execution_status=status, dlp_status=decision.status,
            budget_status="denied", provider_status="not_called",
            finding_status="not_produced", model=model_id, denial_reason=error.code,
            redaction_count=redactions))
    if reservation.get("status") != "reserved":
        reason = str(reservation.get("denial_reason") or "budget_denied")
        return PilotOutcome("budget_denied", reason, (), _telemetry(
            execution_status="budget_denied", dlp_status=decision.status,
            budget_status="denied", provider_status="not_called",
            finding_status="not_produced", model=model_id,
            prompt_tokens=reserve_body["prompt_tokens"],
            completion_tokens=reserve_body["completion_tokens"],
            estimated_usd=reservation.get("estimated_usd"),
            pricing_revision=reservation.get("pricing_revision"),
            denial_reason=reason, redaction_count=redactions))

    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    provider_calls = 0

    def release(reason: str) -> str:
        body = {"schema_version": "ai-budget-release-v1", "tenant_id": tenant_id,
                "reservation_id": reserve_id, "reason": reason}
        try:
            response = governance.release(body)
            return str(response.get("status") or "released")
        except GovernanceError:
            return "release_failed"

    # Re-serialize at the last possible point.  A mutable/custom guard cannot turn
    # a prior approval into unredacted provider egress after budget reservation.
    try:
        serialized = guard.serialize(decision)
    except EgressBlockedError:
        released = release("dlp_blocked")
        return PilotOutcome("redacted", "dlp_blocked", (), _telemetry(
            execution_status="redacted", dlp_status="blocked",
            budget_status="released" if released == "released" else "release_failed",
            provider_status="not_called", finding_status="not_produced", model=model_id,
            estimated_usd=reservation.get("estimated_usd"),
            pricing_revision=reservation.get("pricing_revision"), release_status=released,
            redaction_count=redactions))

    outbound = json.loads(serialized)

    def producer(attempt: int, previous_codes: tuple[str, ...]) -> object:
        nonlocal provider_calls
        provider_calls += 1

        def consume_uncertain_attempt() -> None:
            usage["prompt_tokens"] += per_attempt_prompt
            usage["completion_tokens"] += MAX_COMPLETION_TOKENS_PER_ATTEMPT

        try:
            response = governance.invoke({
                "schema_version": "ai-pilot-invocation-v1", "tenant_id": tenant_id,
                "reservation_id": reserve_id, "repo_id": int(context["repo_id"]),
                "scanner_id": SCANNER_ID, "model": model_id, "attempt": attempt,
                "prompt_version": PROMPT_VERSION,
                "prompt_tokens_budget": per_attempt_prompt,
                "completion_tokens_budget": MAX_COMPLETION_TOKENS_PER_ATTEMPT,
                "retry_codes": list(previous_codes), "context": outbound,
            })
        except GovernanceError as error:
            if error.code in {"provider_usage_uncertain", "ai_control_plane_unavailable",
                              "provider_failed"}:
                # A provider request may have crossed the billing boundary without a
                # trustworthy usage receipt. Consume the full per-attempt reservation
                # rather than refunding a potentially billable call.
                consume_uncertain_attempt()
            raise
        if response.get("schema_version") != "ai-pilot-provider-response-v1":
            consume_uncertain_attempt()
            raise GovernanceError("provider_response_invalid", 502)
        if response.get("prompt_hash") != PROMPT_HASH:
            consume_uncertain_attempt()
            raise GovernanceError("provider_prompt_mismatch", 502)
        observed = response.get("usage") or {}
        prompt = observed.get("prompt_tokens")
        completion = observed.get("completion_tokens")
        if (type(prompt) is not int or type(completion) is not int
                or prompt < 0 or completion < 0):
            consume_uncertain_attempt()
            raise GovernanceError("provider_usage_invalid", 502)
        usage["prompt_tokens"] += prompt
        usage["completion_tokens"] += completion
        return response.get("output")

    outcome = gate.run(producer, agent_id=AGENT_ID, model_id=model_id,
                       prompt_hash=PROMPT_HASH,
                       code_window_for=lambda finding: _bounded_code_window(outbound, dict(finding)))
    if provider_calls == 0 or not any(usage.values()):
        released = release("provider_failed")
        return PilotOutcome("quarantined", "provider_failed", (), _telemetry(
            execution_status="quarantined", dlp_status=decision.status,
            budget_status="released" if released == "released" else "release_failed",
            provider_status="failed",
            finding_status="quarantined", model=model_id, attempts=outcome.attempts,
            estimated_usd=reservation.get("estimated_usd"),
            pricing_revision=reservation.get("pricing_revision"), release_status=released,
            redaction_count=redactions), outcome.quarantine)

    try:
        settlement = governance.settle({
            "schema_version": "ai-budget-settlement-v1", "tenant_id": tenant_id,
            "reservation_id": reserve_id, "prompt_tokens": usage["prompt_tokens"],
            "completion_tokens": usage["completion_tokens"],
        })
    except GovernanceError as error:
        return PilotOutcome("quarantined", error.code, (), _telemetry(
            execution_status="quarantined", dlp_status=decision.status,
            budget_status="settlement_denied", provider_status="called",
            finding_status="quarantined", model=model_id, attempts=outcome.attempts,
            prompt_tokens=usage["prompt_tokens"], completion_tokens=usage["completion_tokens"],
            estimated_usd=reservation.get("estimated_usd"), denial_reason=error.code,
            pricing_revision=reservation.get("pricing_revision"), redaction_count=redactions))

    execution_status = ("quarantined" if outcome.status == "quarantined"
                        else "redacted" if decision.status == "redacted" else "succeeded")
    return PilotOutcome(execution_status,
        "Model output quarantined after one retry" if outcome.status == "quarantined" else "Governed advisory evidence retained",
        outcome.findings, _telemetry(
            execution_status=execution_status, dlp_status=decision.status,
            budget_status="settled", provider_status="called",
            finding_status=outcome.status, model=model_id, attempts=outcome.attempts,
            prompt_tokens=usage["prompt_tokens"], completion_tokens=usage["completion_tokens"],
            estimated_usd=reservation.get("estimated_usd"), actual_usd=settlement.get("actual_usd"),
            pricing_revision=settlement.get("pricing_revision"), redaction_count=redactions),
        outcome.quarantine)


class WorkerGovernanceClient:
    """Bounded HTTPS client for the internal Worker control plane."""

    def __init__(self, base_url: str, token: str, *,
                 timeout: float = CONTROL_PLANE_TIMEOUT_SECONDS) -> None:
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("WORKER_URL must be an HTTPS origin or path without credentials")
        if not token or len(token) > 8192:
            raise ValueError("WORKER_API_TOKEN is unavailable")
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        encoded = json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=encoded, method="POST",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json",
                     "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(MAX_CONTROL_RESPONSE_BYTES + 1)
                status = response.status
        except urllib.error.HTTPError as error:
            raw = error.read(64 * 1024)
            status = error.code
        except (OSError, TimeoutError, urllib.error.URLError) as error:
            raise GovernanceError("ai_control_plane_unavailable") from error
        if len(raw) > MAX_CONTROL_RESPONSE_BYTES:
            raise GovernanceError("ai_control_response_too_large", 502)
        try:
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise GovernanceError("ai_control_response_invalid", 502) from error
        if not isinstance(value, dict):
            raise GovernanceError("ai_control_response_invalid", 502)
        if not 200 <= status < 300:
            code = str(value.get("error") or value.get("denial_reason") or "ai_control_request_failed")
            if not re.fullmatch(r"[a-z0-9_]{1,96}", code):
                code = "ai_control_request_failed"
            raise GovernanceError(code, status)
        return value

    def reserve(self, body: dict[str, Any]) -> dict[str, Any]:
        return self._post("/api/internal/ai-budget/reserve", body)

    def invoke(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            return self._post("/api/internal/ai-pilot/invoke", body)
        except GovernanceError as error:
            if error.code == "ai_control_plane_unavailable":
                raise GovernanceError("provider_usage_uncertain", 502) from error
            raise

    def settle(self, body: dict[str, Any]) -> dict[str, Any]:
        return self._post("/api/internal/ai-budget/settle", body)

    def release(self, body: dict[str, Any]) -> dict[str, Any]:
        return self._post("/api/internal/ai-budget/release", body)
