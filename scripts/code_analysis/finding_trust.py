"""Shared finding evidence-state, source classification, and gate eligibility rules."""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "config/code-analysis/finding-evidence-state-v1.schema.json"
SCHEMA_VERSION = "finding-evidence-state-v1"
STATES = {
    "observed", "reproduced", "confirmed", "disputed", "false_positive",
    "accepted_risk", "incomplete", "fixed", "regressed",
}
SOURCE_CLASSIFICATIONS = {
    "production_source", "generated_source", "test_source", "benchmark_fixture",
    "security_canary", "third_party_artifact", "unknown",
}
MAX_SUPPORTING_EVIDENCE_REFS = 100
RFC3339_PATTERN = re.compile(
    r"^[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    r"T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])$"
)
TRANSITIONS = {
    "observed": {"reproduced", "confirmed", "disputed", "false_positive", "incomplete", "fixed"},
    "reproduced": {"confirmed", "disputed", "false_positive", "incomplete", "fixed"},
    "confirmed": {"accepted_risk", "disputed", "false_positive", "fixed", "incomplete"},
    "disputed": {"observed", "reproduced", "confirmed", "false_positive", "incomplete"},
    "false_positive": {"observed", "regressed", "incomplete"},
    "accepted_risk": {"confirmed", "fixed", "regressed", "incomplete"},
    "incomplete": {"observed", "reproduced"},
    "fixed": {"regressed"},
    "regressed": {"reproduced", "confirmed", "accepted_risk", "fixed", "incomplete"},
}
REVIEW_STATES = {"confirmed", "disputed", "false_positive", "accepted_risk"}
GATE_STATES = {"observed", "reproduced", "confirmed", "regressed"}


class FindingTrustError(ValueError):
    """Raised when finding trust evidence is invalid or a transition is forbidden."""


def _schema() -> dict[str, Any]:
    value = json.loads(SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(value)
    return value


VALIDATOR = Draft202012Validator(_schema(), format_checker=FormatChecker())


def validate_trust(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise FindingTrustError("finding trust metadata must be an object")
    errors = sorted(VALIDATOR.iter_errors(value), key=lambda error: list(error.absolute_path))
    if errors:
        error = errors[0]
        location = ".".join(str(item) for item in error.absolute_path) or "<root>"
        raise FindingTrustError(f"finding trust metadata is invalid at {location}: {error.message}")
    history = value["transition_history"]
    current_support = value["current_support"]
    if history[-1]["to_state"] != value["state"]:
        raise FindingTrustError("finding trust state does not match the latest transition")
    previous_time: datetime | None = None
    repository: str | None = None
    for index, transition in enumerate(history):
        expected = None if index == 0 else history[index - 1]["to_state"]
        if transition["from_state"] != expected:
            raise FindingTrustError("finding trust transition history is discontinuous")
        destination = transition["to_state"]
        if index == 0:
            if destination not in {"observed", "incomplete"}:
                raise FindingTrustError("finding trust history must begin as observed or incomplete")
        elif destination not in TRANSITIONS[str(expected)]:
            raise FindingTrustError(f"finding trust transition from {expected} to {destination} is not allowed")
        occurred_at = parse_timestamp(transition["occurred_at"], "state transition timestamp")
        if previous_time is not None and occurred_at < previous_time:
            raise FindingTrustError("finding trust transition timestamps are not monotonic")
        previous_time = occurred_at
        transition_repository = transition["source_identity"]["repository"]
        if repository is None:
            repository = transition_repository
        elif transition_repository != repository:
            raise FindingTrustError("finding trust transitions cannot cross repository identities")
        authorization = transition["authorization"]
        if destination in REVIEW_STATES:
            if authorization["kind"] != "authorized_reviewer" or not authorization["evidence_ref"]:
                raise FindingTrustError(f"transition to {destination} requires retained reviewer authorization")
            if not _has_exact_provenance(transition):
                raise FindingTrustError(f"transition to {destination} requires exact scan provenance")
        if destination in {"reproduced", "fixed", "regressed"} and not _has_exact_provenance(transition):
            raise FindingTrustError(f"transition to {destination} requires exact scan provenance")
        evidence_refs = transition["supporting_evidence_refs"]
        if destination == "reproduced" and not any(
                str(ref).startswith(("reproduction:", "scan:", "artifact:")) for ref in evidence_refs):
            raise FindingTrustError("reproduced state requires retained reproduction evidence")
        if destination in {"fixed", "regressed"} and not any(
                str(ref).startswith("scan:") for ref in evidence_refs):
            raise FindingTrustError(f"transition to {destination} requires retained scan evidence")
        if index > 0 and destination in {"fixed", "regressed"}:
            prior_sha = history[index - 1]["source_identity"]["head_sha"]
            if transition["source_identity"]["head_sha"] == prior_sha:
                raise FindingTrustError(f"transition to {destination} requires a later source identity")
        if authorization["kind"] == "authorized_reviewer" and not authorization["evidence_ref"]:
            raise FindingTrustError("reviewer-authorized transitions require retained authorization evidence")
        expiry = transition.get("expires_at")
        if destination == "accepted_risk":
            if not expiry:
                raise FindingTrustError("accepted risk requires an expiry")
            if parse_timestamp(expiry, "accepted-risk expiry") <= occurred_at:
                raise FindingTrustError("accepted-risk expiry must be later than the decision")
        elif expiry is not None:
            raise FindingTrustError("only accepted-risk transitions may carry an expiry")
    latest_source = history[-1]["source_identity"]
    support_source = current_support["source_identity"]
    immutable_identity = ("repository", "branch_name", "pr_number", "head_sha")
    if any(support_source[key] != latest_source[key] for key in immutable_identity):
        raise FindingTrustError("current support cannot cross the latest immutable source identity")
    reasons = value["gate_reasons"]
    classification = value["source_classification"]
    if value["gate_candidate"]:
        if classification != "production_source" or reasons != ["candidate"]:
            raise FindingTrustError("gate candidates require production source and the candidate reason")
        if not _has_exact_provenance(history[-1]):
            raise FindingTrustError("gate candidates require exact scan provenance")
        if not _has_exact_provenance(current_support):
            raise FindingTrustError("gate candidates require exact current support provenance")
    elif "candidate" in reasons:
        raise FindingTrustError("non-candidates cannot carry the candidate reason")
    if classification == "unknown" and "unknown_source_classification" not in reasons:
        raise FindingTrustError("unknown source classification requires an explicit reason")
    if classification not in {"production_source", "unknown"} and "non_production_source" not in reasons:
        raise FindingTrustError("non-production source classification requires an explicit reason")
    return value


def parse_timestamp(value: object, label: str) -> datetime:
    if not isinstance(value, str) or not RFC3339_PATTERN.fullmatch(value):
        raise FindingTrustError(f"{label} must use strict RFC 3339 date-time syntax")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise FindingTrustError(f"{label} must use a valid strict RFC 3339 date-time") from exc
    if parsed.tzinfo is None:
        raise FindingTrustError(f"{label} must include a timezone")
    return parsed


def _has_exact_provenance(transition: dict[str, Any]) -> bool:
    source = transition["source_identity"]
    scanner = transition["scanner_identity"]
    policy = transition["policy_identity"]
    run_id = source.get("workflow_run_id")
    valid_run_id = ((isinstance(run_id, int) and not isinstance(run_id, bool) and run_id > 0)
                    or (isinstance(run_id, str) and bool(re.fullmatch(r"[1-9][0-9]*", run_id))))
    return (
        bool(re.fullmatch(r"[0-9a-f]{40}", str(source.get("head_sha") or "")))
        and valid_run_id
        and isinstance(source.get("workflow_run_attempt"), int)
        and not isinstance(source.get("workflow_run_attempt"), bool)
        and source["workflow_run_attempt"] > 0
        and bool(re.fullmatch(r"[0-9a-f]{40}", str(scanner.get("tooling_sha") or "")))
        and bool(re.fullmatch(r"[0-9a-f]{64}", str(scanner.get("profile_digest") or "")))
        and bool(re.fullmatch(r"[0-9a-f]{64}", str(policy.get("policy_digest") or "")))
    )


def classify_source(path: object, *, evidence_source: object = None) -> str:
    """Classify a repository-relative path conservatively and deterministically."""
    value = str(path or "").replace("\\", "/").removeprefix("./")
    if not value or value.startswith("/") or ".." in PurePosixPath(value).parts:
        return "unknown"
    original_parts = list(PurePosixPath(value).parts)
    lowered = value.lower()
    parts = list(PurePosixPath(lowered).parts)
    if not parts:
        return "unknown"
    if parts[:3] == ["tests", "scanner_benchmark", "seeded"]:
        return "benchmark_fixture"
    if (parts[0] in {"security_canary", "security-canaries"}
            or len(parts) > 1 and parts[0] in {"tests", "test", "fixtures"}
            and parts[1] in {"security_canary", "security-canaries"}):
        return "security_canary"
    name = parts[-1]
    original_name = original_parts[-1]
    root_test_segments = {"tests", "test", "spec", "testdata", "e2e", "fixtures"}
    nested_test_segments = {"__tests__", "__mocks__", "__snapshots__", "__fixtures__"}
    conventional_nested_test = ("tests" in parts or "testdata" in parts
                                or any(tuple(parts[index:index + 2]) in {("src", "test"),
                                                                        ("src", "testfixtures"),
                                                                        ("src", "integrationtest")}
                                       for index in range(len(parts) - 1)))
    if (parts[0] in root_test_segments
            or any(part in nested_test_segments for part in parts)
            or conventional_nested_test
            or name in {"conftest.py", "tests.py"}
            or re.fullmatch(r"(?:test_.+|.+_(?:test|spec))(?:\.[^./]+)+", name)
            or re.fullmatch(r"[A-Z][A-Za-z0-9_$]*(?:Test|Tests|IT|Spec)\.java", original_name)
            or re.search(r"\.(?:test|spec)(?:\.[^./]+)+$", name)):
        return "test_source"
    if any(part in {"vendor", "third_party", "third-party"} for part in parts):
        return "third_party_artifact"
    # Ecosystem-owned output directories are deterministic. Generic root names
    # such as build/, dist/, and coverage/ can contain handwritten source in
    # arbitrary repositories, so treating those as generated without profile
    # evidence would create a false-negative gate bypass.
    if parts[0] in {"build", "dist", "coverage"}:
        return "unknown"
    if parts[0] in {"node_modules", ".next", ".nuxt"} or any(
            part in {"node_modules", ".next", ".nuxt"} for part in parts):
        return "generated_source"
    if str(evidence_source or "").upper() == "EXTERNAL_SARIF":
        return "third_party_artifact"
    return "production_source"


def _run_number(value: object) -> int | str | None:
    if value in (None, ""):
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return value if value > 0 else None
    rendered = str(value)
    return rendered if re.fullmatch(r"[1-9][0-9]{0,99}", rendered) else None


def bounded_observation_evidence_refs(observation_ids: list[str], fallback: str) -> list[str]:
    """Retain bounded direct refs plus a deterministic digest of the complete set."""
    references = sorted({str(value) for value in observation_ids if str(value)})
    if not references:
        return [fallback]
    if len(references) <= MAX_SUPPORTING_EVIDENCE_REFS:
        return references
    digest = hashlib.sha256("\0".join(references).encode("utf-8")).hexdigest()
    summary = f"observation-set:sha256:{digest}:count:{len(references)}"
    return [*references[:MAX_SUPPORTING_EVIDENCE_REFS - 1], summary]


def initial_trust(*, finding_id: str, repository: str, path: object,
                  evidence_source: object, scanner_families: list[str],
                  scanner_versions: list[str], observation_ids: list[str],
                  run: dict[str, Any]) -> dict[str, Any]:
    classification = classify_source(path, evidence_source=evidence_source)
    lane = str(evidence_source or "DETERMINISTIC").upper()
    reasons: list[str] = []
    if lane == "AI_ADVISORY":
        reasons.append("ai_advisory")
    if lane == "EXTERNAL_SARIF":
        reasons.append("external_evidence")
    if classification == "unknown":
        reasons.append("unknown_source_classification")
    elif classification != "production_source":
        reasons.append("non_production_source")
    if not re.fullmatch(r"(?:sid-v1|ai-finding-v1|external-sarif-v1):[0-9a-f]{64}", finding_id):
        reasons.append("missing_stable_identity")
    repository_valid = bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository))
    branch = str(run.get("branch") or "")
    family_values = scanner_families if isinstance(scanner_families, list) else []
    version_values = scanner_versions if isinstance(scanner_versions, list) else []
    scanner_metadata_valid = (
        bool(family_values)
        and all(isinstance(value, str) and 0 < len(value.strip()) <= 200 for value in family_values)
        and all(isinstance(value, str) and 0 < len(value.strip()) <= 200 for value in version_values)
    )
    normalized_families = sorted({value.strip() for value in family_values
                                  if isinstance(value, str) and 0 < len(value.strip()) <= 200}) or ["Unknown"]
    normalized_versions = sorted({value.strip() for value in version_values
                                  if isinstance(value, str) and 0 < len(value.strip()) <= 200})
    complete_provenance = (
        repository_valid
        and bool(branch.strip()) and len(branch) <= 255
        and scanner_metadata_valid
        and bool(re.fullmatch(r"[0-9a-f]{40}", str(run.get("commit_sha") or "")))
        and _run_number(run.get("workflow_run_id")) is not None
        and isinstance(run.get("workflow_run_attempt"), int)
        and not isinstance(run.get("workflow_run_attempt"), bool)
        and run["workflow_run_attempt"] > 0
        and bool(re.fullmatch(r"[0-9a-f]{40}", str(run.get("tooling_sha") or "")))
        and bool(re.fullmatch(r"[0-9a-f]{64}", str(run.get("profile_digest") or "")))
        and bool(re.fullmatch(r"[0-9a-f]{64}", str(run.get("policy_digest") or "")))
    )
    if not complete_provenance:
        reasons.append("incomplete_evidence")
    candidate = not reasons
    reasons = ["candidate"] if candidate else reasons
    timestamp = str(run.get("generated_at") or datetime.now(UTC).isoformat())
    pr_number = run.get("pr_number")
    run_attempt = run.get("workflow_run_attempt")
    source_identity = {
        "repository": repository if repository_valid else "unknown/unknown",
        "branch_name": str(run.get("branch") or "unknown")[:255],
        "pr_number": pr_number if isinstance(pr_number, int) and not isinstance(pr_number, bool) and pr_number > 0 else None,
        "head_sha": str(run.get("commit_sha") or "unknown")[:40],
        "workflow_run_id": _run_number(run.get("workflow_run_id")),
        "workflow_run_attempt": run_attempt if isinstance(run_attempt, int) and not isinstance(run_attempt, bool) and run_attempt > 0 else None,
    }
    scanner_identity = {
        "scanner_families": normalized_families,
        "scanner_versions": normalized_versions,
        "tooling_sha": run.get("tooling_sha") if re.fullmatch(r"[0-9a-f]{40}", str(run.get("tooling_sha") or "")) else None,
        "profile_digest": run.get("profile_digest") if re.fullmatch(r"[0-9a-f]{64}", str(run.get("profile_digest") or "")) else None,
    }
    policy_identity = {
        "policy_digest": run.get("policy_digest") if re.fullmatch(r"[0-9a-f]{64}", str(run.get("policy_digest") or "")) else None,
    }
    evidence_refs = bounded_observation_evidence_refs(observation_ids, finding_id)
    trust = {
        "schema_version": SCHEMA_VERSION,
        "state": "observed",
        "source_classification": classification,
        "gate_candidate": candidate,
        "gate_reasons": reasons,
        "current_support": {
            "source_identity": deepcopy(source_identity),
            "scanner_identity": deepcopy(scanner_identity),
            "policy_identity": deepcopy(policy_identity),
            "supporting_evidence_refs": list(evidence_refs),
        },
        "transition_history": [{
            "from_state": None,
            "to_state": "observed",
            "actor": "system:canonicalizer",
            "occurred_at": timestamp,
            "reason": "Scanner output was normalized as a canonical observation; independent validation has not occurred.",
            "expires_at": None,
            "authorization": {"kind": "system", "evidence_ref": None},
            "source_identity": source_identity,
            "scanner_identity": scanner_identity,
            "policy_identity": policy_identity,
            "supporting_evidence_refs": evidence_refs,
        }],
    }
    return validate_trust(trust)


def historical_incomplete_trust(finding_id: str, path: object = "") -> dict[str, Any]:
    """Represent pre-contract rows without inventing confirmed or current evidence."""
    now = "1970-01-01T00:00:00Z"
    classification = classify_source(path)
    reasons = ["incomplete_evidence"]
    if classification == "unknown":
        reasons.append("unknown_source_classification")
    elif classification != "production_source":
        reasons.append("non_production_source")
    value = {
        "schema_version": SCHEMA_VERSION,
        "state": "incomplete",
        "source_classification": classification,
        "gate_candidate": False,
        "gate_reasons": reasons,
        "current_support": {
            "source_identity": {"repository": "unknown/unknown", "branch_name": "unknown", "pr_number": None,
                                "head_sha": "unknown", "workflow_run_id": None, "workflow_run_attempt": None},
            "scanner_identity": {"scanner_families": ["Unknown"], "scanner_versions": [],
                                  "tooling_sha": None, "profile_digest": None},
            "policy_identity": {"policy_digest": None},
            "supporting_evidence_refs": [finding_id or "historical-row"],
        },
        "transition_history": [{
            "from_state": None,
            "to_state": "incomplete",
            "actor": "system:historical-reader",
            "occurred_at": now,
            "reason": "This report predates the finding evidence-state contract; no trust state was inferred.",
            "expires_at": None,
            "authorization": {"kind": "system", "evidence_ref": None},
            "source_identity": {"repository": "unknown/unknown", "branch_name": "unknown", "pr_number": None,
                                "head_sha": "unknown", "workflow_run_id": None, "workflow_run_attempt": None},
            "scanner_identity": {"scanner_families": ["Unknown"], "scanner_versions": [],
                                  "tooling_sha": None, "profile_digest": None},
            "policy_identity": {"policy_digest": None},
            "supporting_evidence_refs": [finding_id or "historical-row"],
        }],
    }
    return validate_trust(value)


def trust_for_read(row: dict[str, Any]) -> dict[str, Any]:
    """Read historical absence conservatively while rejecting malformed current metadata."""
    if row.get("evidence") is None:
        return historical_incomplete_trust(
            str(row.get("id") or row.get("stable_id") or "historical-row"),
            row.get("file") or row.get("file_path"),
        )
    return validate_trust(row["evidence"])


def apply_review_decision(trust: dict[str, Any], decision: dict[str, Any], *,
                          applied_at: str) -> dict[str, Any]:
    """Apply one validated repository review record to a current observation."""
    status = str(decision.get("effective_status") or decision.get("status") or "UNREVIEWED")
    if status in {"UNREVIEWED", "DEFERRED"}:
        return validate_trust(trust)
    if status not in {"CONFIRMED", "FALSE_POSITIVE", "ACCEPTED_RISK"}:
        raise FindingTrustError("review decision status is unsupported")
    reviewed_by = str(decision.get("reviewed_by") or "").strip()
    rationale = str(decision.get("rationale") or "").strip()
    reviewed_at = str(decision.get("reviewed_at") or "").strip()
    if not reviewed_by or not rationale or not reviewed_at:
        raise FindingTrustError("review decisions require reviewer, time, and rationale")
    reviewed_time = parse_timestamp(reviewed_at, "review decision timestamp")
    applied_time = parse_timestamp(applied_at, "review application timestamp")
    if reviewed_time > applied_time:
        raise FindingTrustError("review decision timestamp cannot be later than its application time")
    current = validate_trust(deepcopy(trust))
    latest = current["transition_history"][-1]
    expires_at = str(decision.get("expires_at") or "").strip()
    if status == "ACCEPTED_RISK" and not expires_at:
        raise FindingTrustError("accepted-risk review decision requires an expiry")
    reviewed_sha = str(decision.get("source_sha") or "").strip()
    scope = str(decision.get("scope") or "").strip()
    impact = str(decision.get("impact") or "").strip()
    # Legacy or differently scoped review records remain visible in the triage
    # registry but cannot be projected as evidence for this exact scan.
    if reviewed_sha != latest["source_identity"]["head_sha"] or not scope:
        return current
    if status in {"CONFIRMED", "ACCEPTED_RISK"} and not impact:
        return current
    retained = {key: decision.get(key) for key in (
        "stable_id", "status", "reviewed_by", "reviewed_at", "rationale", "expires_at",
        "source_sha", "scope", "impact",
    )}
    decision_ref = "triage-registry-v1:" + hashlib.sha256(
        json.dumps(retained, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    common = {
        "actor": "system:triage-projection",
        "occurred_at": applied_at,
        "source_identity": latest["source_identity"],
        "scanner_identity": latest["scanner_identity"],
        "policy_identity": latest["policy_identity"],
        "supporting_evidence_refs": [decision_ref],
        "authorized_reviewer": True,
        "authorization_ref": decision_ref,
    }
    projected_reason = (
        f"Carried forward exact-source review by {reviewed_by} at {reviewed_at}. "
        f"Scope: {scope}. Rationale: {rationale}"
    )
    if status == "CONFIRMED":
        return transition(current, to_state="confirmed",
                          reason=f"{projected_reason} Impact: {impact}", **common)
    if status == "FALSE_POSITIVE":
        return transition(current, to_state="false_positive", reason=projected_reason, **common)
    confirmed = transition(
        current, to_state="confirmed",
        reason=f"{projected_reason} Impact: {impact}",
        **common,
    )
    return transition(confirmed, to_state="accepted_risk", reason=projected_reason,
                      expires_at=expires_at, **common)


def transition(trust: dict[str, Any], *, to_state: str, actor: str, occurred_at: str,
               reason: str, source_identity: dict[str, Any], scanner_identity: dict[str, Any],
               policy_identity: dict[str, Any], supporting_evidence_refs: list[str],
               authorized_reviewer: bool = False, authorization_ref: str | None = None,
               expires_at: str | None = None) -> dict[str, Any]:
    current = validate_trust(deepcopy(trust))
    previous = current["state"]
    if to_state not in STATES or to_state not in TRANSITIONS[previous]:
        raise FindingTrustError(f"transition from {previous} to {to_state} is not allowed")
    if to_state in REVIEW_STATES and (not authorized_reviewer or not str(authorization_ref or "").strip()):
        raise FindingTrustError(f"transition to {to_state} requires an authorized reviewer")
    if not actor.strip() or not reason.strip() or not supporting_evidence_refs:
        raise FindingTrustError("state transitions require actor, reason, and supporting evidence")
    when = parse_timestamp(occurred_at, "state transition timestamp")
    if to_state == "accepted_risk":
        if not expires_at:
            raise FindingTrustError("accepted risk requires an expiry")
        expiry = parse_timestamp(expires_at, "accepted-risk expiry")
        if expiry <= when:
            raise FindingTrustError("accepted-risk expiry must be later than the decision")
        reason = reason.strip()
    current["state"] = to_state
    current["transition_history"].append({
        "from_state": previous, "to_state": to_state, "actor": actor.strip(),
        "occurred_at": occurred_at, "reason": reason,
        "expires_at": expires_at if to_state == "accepted_risk" else None,
        "authorization": {"kind": "authorized_reviewer" if authorized_reviewer else "system",
                          "evidence_ref": str(authorization_ref).strip() if authorization_ref else None},
        "source_identity": source_identity, "scanner_identity": scanner_identity,
        "policy_identity": policy_identity,
        "supporting_evidence_refs": sorted(set(supporting_evidence_refs)),
    })
    if to_state not in REVIEW_STATES:
        current["current_support"] = {
            "source_identity": deepcopy(source_identity),
            "scanner_identity": deepcopy(scanner_identity),
            "policy_identity": deepcopy(policy_identity),
            "supporting_evidence_refs": sorted(set(supporting_evidence_refs)),
        }
    return validate_trust(current)


def effective_state(trust: dict[str, Any], *, now: datetime | None = None) -> str:
    value = validate_trust(trust)
    state = value["state"]
    latest = value["transition_history"][-1]
    if state != "accepted_risk" or not latest.get("expires_at"):
        return state
    current = now or datetime.now(UTC)
    expiry = datetime.fromisoformat(str(latest["expires_at"]).replace("Z", "+00:00"))
    return str(latest.get("from_state") or "confirmed") if expiry <= current else state


def evaluation_time(report: dict[str, Any]) -> datetime:
    """Return the immutable report evaluation time or reject ambiguous evidence."""
    raw = str(report.get("report_generation_timestamp") or report.get("generated_at") or "")
    return parse_timestamp(raw, "report evidence evaluation timestamp")


def gate_eligibility(row: dict[str, Any], *, report_complete: bool, exact_source: bool,
                     provenance_complete: bool, net_new: bool, meets_threshold: bool,
                     expected_identity: dict[str, Any] | None,
                     waived: bool = False,
                     as_of: datetime | None = None) -> dict[str, Any]:
    """Evaluate the single fail-closed predicate shared by checks and report surfaces."""
    trust = row.get("evidence")
    try:
        trust = validate_trust(trust)
    except FindingTrustError:
        trust = historical_incomplete_trust(str(row.get("id") or row.get("stable_id") or "historical-row"), row.get("file"))
    state = effective_state(trust, now=as_of)
    current_support = trust["current_support"]
    reasons: list[str] = []
    if not report_complete:
        reasons.append("report_incomplete")
    if not exact_source:
        reasons.append("source_identity_mismatch")
    if not provenance_complete:
        reasons.append("provenance_incomplete")
    run_matches = False
    if not isinstance(expected_identity, dict):
        reasons.append("finding_expected_identity_incomplete")
        expected_identity = {}
    required_identity = {
        "repository", "branch_name", "pr_number", "head_sha", "workflow_run_id",
        "workflow_run_attempt", "tooling_sha", "profile_digest", "policy_digest",
    }
    if not required_identity.issubset(expected_identity):
        reasons.append("finding_expected_identity_incomplete")
    if expected_identity:
        source = current_support["source_identity"]
        scanner = current_support["scanner_identity"]
        expected_pr = expected_identity.get("pr_number")
        expected_pr = expected_pr if isinstance(expected_pr, int) and expected_pr > 0 else None
        immutable_source_matches = (
            source["repository"] == expected_identity.get("repository")
            and source["branch_name"] == expected_identity.get("branch_name")
            and source["pr_number"] == expected_pr
            and source["head_sha"] == expected_identity.get("head_sha")
        )
        run_matches = (str(source["workflow_run_id"]) == str(expected_identity.get("workflow_run_id"))
                       and source["workflow_run_attempt"] == expected_identity.get("workflow_run_attempt"))
        source_matches = immutable_source_matches and (run_matches or row.get("evidence_reused") is True)
        if not source_matches:
            reasons.append("finding_source_identity_mismatch")
        if scanner["tooling_sha"] != expected_identity.get("tooling_sha"):
            reasons.append("finding_tooling_identity_mismatch")
        if scanner["profile_digest"] != expected_identity.get("profile_digest"):
            reasons.append("finding_profile_identity_mismatch")
        policy = current_support["policy_identity"]
        if policy["policy_digest"] != expected_identity.get("policy_digest"):
            reasons.append("finding_policy_identity_mismatch")
    if trust["source_classification"] != "production_source":
        reasons.append("source_not_production")
    if not trust["gate_candidate"]:
        reasons.append("finding_not_gate_candidate")
    if state not in GATE_STATES:
        reasons.append("evidence_state_not_gate_eligible")
    if not net_new:
        reasons.append("not_net_new")
    if not meets_threshold:
        reasons.append("below_threshold")
    if waived or state == "accepted_risk":
        reasons.append("valid_waiver")
    return {"schema_version": "gate-eligibility-v1", "eligible": not reasons,
            "reasons": sorted(set(reasons)), "evidence_state": state,
            "source_classification": trust["source_classification"],
            "reused_evidence": bool(row.get("evidence_reused") is True)}
