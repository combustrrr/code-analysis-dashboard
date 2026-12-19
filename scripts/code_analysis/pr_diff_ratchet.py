"""Deterministic PR-versus-baseline finding ratchet and SARIF projection."""

from __future__ import annotations

import fnmatch
import re
from collections import Counter
from datetime import datetime
from typing import Any

from scripts.code_analysis.finding_trust import FindingTrustError, gate_eligibility, validate_trust


SEVERITY_ORDER = {"UNKNOWN": -1, "INFO": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
THRESHOLD_SEVERITIES = {"INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"}
MODES = {"advisory", "enforcing"}
SHA = re.compile(r"^[0-9a-f]{40}$")
DIGEST = re.compile(r"^[0-9a-f]{64}$")
FINDING_ID = re.compile(r"^(?:sid-v1|ai-finding-v1|external-sarif-v1):[0-9a-f]{64}$")
SAFE_PATH = re.compile(r"^(?!/)(?!.*(?:^|/)\.\.(?:/|$))[A-Za-z0-9._/@+*?\[\]-]+$")


class RatchetEvidenceError(ValueError):
    """Raised when comparison evidence cannot be trusted."""


def _severity(value: object) -> str:
    normalized = str(value or "MEDIUM").upper()
    if normalized not in SEVERITY_ORDER:
        raise RatchetEvidenceError(f"unsupported finding severity: {value}")
    return normalized


def _path(value: object) -> str:
    path = str(value or "").replace("\\", "/")
    if not path or len(path) > 1024 or not SAFE_PATH.fullmatch(path):
        raise RatchetEvidenceError("finding paths must be bounded repository-relative paths")
    return path


def _identity(row: dict[str, Any]) -> str:
    identity = row.get("id") or row.get("stable_id")
    if not isinstance(identity, str) or not FINDING_ID.fullmatch(identity):
        raise RatchetEvidenceError("every canonical finding needs a stable identity")
    return identity


def _normalize(rows: object, exclusions: list[str]) -> dict[str, dict[str, Any]]:
    if not isinstance(rows, list) or len(rows) > 100_000:
        raise RatchetEvidenceError("canonical findings must be a bounded list")
    result: dict[str, dict[str, Any]] = {}
    for item in rows:
        if not isinstance(item, dict):
            raise RatchetEvidenceError("canonical findings must be objects")
        identity, path = _identity(item), _path(item.get("file") or item.get("file_path"))
        if identity in result:
            raise RatchetEvidenceError(f"duplicate canonical finding identity: {identity}")
        if any(fnmatch.fnmatchcase(path, pattern) for pattern in exclusions):
            continue
        line = item.get("start_line", item.get("line", 1))
        if not isinstance(line, int) or isinstance(line, bool) or line < 0 or line > 10_000_000:
            raise RatchetEvidenceError("finding lines must be nonnegative bounded integers")
        result[identity] = {**item, "id": identity, "file": path, "start_line": line,
                            "severity": _severity(item.get("severity"))}
    return result


def _counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    values = Counter(row["severity"].lower() for row in rows)
    return {name: values.get(name, 0) for name in
            ("critical", "high", "medium", "low", "info", "unknown")}


def _validate_identity(identity: dict[str, Any]) -> dict[str, Any]:
    required = {
        "repo_id", "repository", "branch_name", "pr_number", "head_sha", "base_sha",
        "scan_key", "tooling_sha", "profile_digest", "policy_digest",
        "workflow_run_id", "workflow_run_attempt",
    }
    if not isinstance(identity, dict) or set(identity) != required:
        raise RatchetEvidenceError("ratchet identity must use the exact v1 field set")
    if (not isinstance(identity["repo_id"], int) or isinstance(identity["repo_id"], bool)
            or identity["repo_id"] <= 0 or not isinstance(identity["pr_number"], int)
            or isinstance(identity["pr_number"], bool) or identity["pr_number"] <= 0
            or not isinstance(identity["workflow_run_id"], int) or identity["workflow_run_id"] <= 0
            or not isinstance(identity["workflow_run_attempt"], int) or identity["workflow_run_attempt"] <= 0
            or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", str(identity["repository"]))
            or not isinstance(identity["branch_name"], str) or not identity["branch_name"]
            or len(identity["branch_name"]) > 255 or any(not SHA.fullmatch(str(identity[key])) for key in ("head_sha", "base_sha", "tooling_sha"))
            or any(not DIGEST.fullmatch(str(identity[key])) for key in
                   ("scan_key", "profile_digest", "policy_digest"))):
        raise RatchetEvidenceError("ratchet identity values are invalid")
    return identity


def _sarif_result(row: dict[str, Any]) -> dict[str, Any]:
    level = {"CRITICAL": "error", "HIGH": "error", "MEDIUM": "warning",
             "LOW": "note", "INFO": "note", "UNKNOWN": "note"}[row["severity"]]
    rule = str(row.get("rule_id") or row.get("concept") or "canonical-finding")[:256]
    evidence_state = (row.get("gate_eligibility") or {}).get("evidence_state", "incomplete")
    message = str(row.get("message") or row.get("title") or "Net-new code analysis observation")[:1900]
    message = f"[{str(evidence_state).replace('_', ' ').title()} observation] {message}"
    physical = {"artifactLocation": {"uri": row["file"]}}
    if row["start_line"]:
        physical["region"] = {"startLine": row["start_line"]}
    return {
        "ruleId": rule,
        "level": level,
        "message": {"text": message},
        "locations": [{"physicalLocation": physical}],
        "partialFingerprints": {"codeAnalysisFindingId/v1": row["id"]},
        "properties": {"classification": "net_new", "canonicalSeverity": row["severity"],
                       "evidenceState": evidence_state,
                       "sourceClassification": (row.get("gate_eligibility") or {}).get("source_classification", "unknown"),
                       "gateEligible": bool((row.get("gate_eligibility") or {}).get("eligible")),
                       "gateReasons": (row.get("gate_eligibility") or {}).get("reasons", [])},
    }


def build_ratchet(*, current_findings: object, baseline_findings: object | None,
                  identity: dict[str, Any], mode: str = "advisory",
                  severity_threshold: str = "high", exclude_paths: list[str] | None = None,
                  baseline_scan_key: str | None = None, report_complete: bool,
                  exact_source: bool, provenance_complete: bool,
                  evaluated_at: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Classify canonical findings and return the bounded ratchet document plus SARIF."""
    identity = _validate_identity(identity)
    try:
        evaluation_time = datetime.fromisoformat(evaluated_at.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise RatchetEvidenceError("ratchet evaluation time is invalid") from exc
    if evaluation_time.tzinfo is None:
        raise RatchetEvidenceError("ratchet evaluation time must be timezone-aware")
    if mode not in MODES or severity_threshold.upper() not in THRESHOLD_SEVERITIES:
        raise RatchetEvidenceError("ratchet mode or severity threshold is invalid")
    exclusions = sorted(set(exclude_paths or []))
    if (len(exclusions) > 100 or any(not isinstance(item, str) or len(item) > 512
                                     or not SAFE_PATH.fullmatch(item) for item in exclusions)):
        raise RatchetEvidenceError("ratchet exclusions must be bounded relative globs")
    current = _normalize(current_findings, exclusions)
    baseline_complete = baseline_findings is not None and isinstance(baseline_scan_key, str) and bool(DIGEST.fullmatch(baseline_scan_key))
    baseline = _normalize(baseline_findings, exclusions) if baseline_complete else {}
    if baseline_complete:
        net_new_ids = sorted(set(current) - set(baseline))
        fixed_ids = sorted(set(baseline) - set(current))
        existing_ids = sorted(set(current) & set(baseline))
        evidence_state = "complete"
    else:
        net_new_ids, fixed_ids, existing_ids = [], [], []
        evidence_state = "incomplete_baseline"
    net_new = [current[key] for key in net_new_ids]
    fixed = [baseline[key] for key in fixed_ids]
    existing = [current[key] for key in existing_ids]
    threshold = SEVERITY_ORDER[severity_threshold.upper()]
    finding_evidence_complete = True
    integrity_reasons = {
        "report_incomplete", "source_identity_mismatch", "provenance_incomplete",
        "finding_source_identity_mismatch", "finding_tooling_identity_mismatch",
        "finding_profile_identity_mismatch", "finding_policy_identity_mismatch",
        "finding_expected_identity_incomplete",
    }
    for row in net_new:
        trust = None
        try:
            trust = validate_trust(row.get("evidence"))
        except FindingTrustError:
            finding_evidence_complete = False
        meets_threshold = (row["severity"] == "UNKNOWN"
                           or SEVERITY_ORDER[row["severity"]] >= threshold)
        row["gate_eligibility"] = gate_eligibility(
            row, report_complete=report_complete, exact_source=exact_source,
            provenance_complete=provenance_complete, net_new=True,
            meets_threshold=meets_threshold, expected_identity=identity,
            as_of=evaluation_time,
        )
        reasons = set(row["gate_eligibility"]["reasons"])
        if reasons & integrity_reasons:
            finding_evidence_complete = False
        if trust is not None and (trust["state"] == "incomplete" or
                                  trust["source_classification"] == "unknown" or
                                  {"incomplete_evidence", "missing_stable_identity"}
                                  & set(trust["gate_reasons"])):
            finding_evidence_complete = False
    if evidence_state == "complete" and (not finding_evidence_complete or not report_complete
                                          or not exact_source or not provenance_complete):
        evidence_state = "incomplete_finding_evidence"
    if evidence_state != "complete":
        for row in net_new:
            gate = row["gate_eligibility"]
            gate["eligible"] = False
            gate["reasons"] = sorted({*gate["reasons"], "report_incomplete"})
    blockers = [row for row in net_new if row["gate_eligibility"]["eligible"]]
    conclusion = ("incomplete" if evidence_state != "complete" else
                  "failure" if mode == "enforcing" and blockers else
                  "neutral" if mode == "advisory" and blockers else "success")
    document = {
        "schema_version": "pr-diff-ratchet-v1",
        "identity": identity,
        "evaluated_at": evaluated_at,
        "baseline_scan_key": baseline_scan_key if baseline_complete else None,
        "evidence_state": evidence_state,
        "mode": mode,
        "severity_threshold": severity_threshold.lower(),
        "exclude_paths": exclusions,
        "summary": {
            "net_new": len(net_new), "fixed": len(fixed), "existing_baseline": len(existing),
            "blocking": len(blockers), "by_severity": {
                "net_new": _counts(net_new), "fixed": _counts(fixed),
                "existing_baseline": _counts(existing),
            },
        },
        "classifications": {
            "net_new": net_new, "fixed": fixed, "existing_baseline": existing,
        },
        "conclusion": conclusion,
    }
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "Code Analysis Dashboard PR Diff Ratchet",
                                  "informationUri": "https://github.com/combustrrr/code-analysis-dashboard",
                                  "version": "pr-diff-ratchet-v1"}},
            "automationDetails": {"id": f"pr/{identity['pr_number']}/{identity['scan_key']}"},
            "results": [_sarif_result(row) for row in net_new],
            "properties": {"mode": mode, "evidenceState": evidence_state,
                           "baseSha": identity["base_sha"], "headSha": identity["head_sha"]},
        }],
    }
    return document, sarif


def exit_code(document: dict[str, Any]) -> int:
    """Return a CI exit code without letting advisory mode block a pull request."""
    if document.get("mode") != "enforcing":
        return 0
    if document.get("evidence_state") != "complete":
        return 2
    return 1 if int((document.get("summary") or {}).get("blocking", 0)) else 0
