"""Validate fail-closed admission evidence for governed AI CLI candidates."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ASSESSMENTS = ROOT / "config/code-analysis/governed-ai-candidate-assessments.json"
CATALOG = ROOT / "config/code-analysis/proposal-tool-catalog.json"
CANDIDATES = {"aider", "continue-cli", "gemini-cli", "goose"}
SHA = re.compile(r"^[0-9a-f]{40}$")
SCANNER = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,127}$")
ROOT_KEYS = {"schema_version", "reviewed_at", "policy", "candidates"}
CANDIDATE_KEYS = {
    "scanner_id", "upstream_repository", "reviewed_revision", "revision_url",
    "evidence_urls", "controls", "decision", "blockers",
}


def load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} must contain an object")
    return value


def admission_decision(candidate: dict[str, Any], required: set[str]) -> str:
    controls = candidate.get("controls")
    ready = (
        isinstance(controls, dict)
        and set(controls) == required
        and all(controls.get(control) is True for control in required)
    )
    return "broker_ready" if ready else "fail_closed_excluded"


def validate(
    document: dict[str, Any] | None = None,
    catalog: dict[str, Any] | None = None,
) -> dict[str, Any]:
    document = document or load(ASSESSMENTS)
    catalog = catalog or load(CATALOG)
    if set(document) != ROOT_KEYS or document.get("schema_version") != "governed-ai-candidate-assessment-v1":
        raise ValueError("governed AI assessment root contract is invalid")
    if not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", str(document.get("reviewed_at") or "")):
        raise ValueError("governed AI review date is invalid")
    policy = document.get("policy")
    if not isinstance(policy, dict) or set(policy) != {
        "production_external_provider_default", "required_controls", "failed_decision"
    }:
        raise ValueError("governed AI assessment policy is invalid")
    required_list = policy.get("required_controls")
    if (
        policy.get("production_external_provider_default") != "disabled"
        or policy.get("failed_decision") != "fail_closed_excluded"
        or not isinstance(required_list, list)
        or len(required_list) != len(set(required_list))
        or not all(isinstance(value, str) and value for value in required_list)
    ):
        raise ValueError("governed AI fail-closed policy is invalid")
    required = set(required_list)
    rows = document.get("candidates")
    if not isinstance(rows, list) or {row.get("scanner_id") for row in rows if isinstance(row, dict)} != CANDIDATES:
        raise ValueError("governed AI candidate inventory must contain the exact Wave B1 identities")
    catalog_rows = {row.get("tool_id"): row for row in catalog.get("portfolio", []) if isinstance(row, dict)}
    seen_slots: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != CANDIDATE_KEYS:
            raise ValueError("governed AI candidate contract is invalid")
        scanner_id = row["scanner_id"]
        if not isinstance(scanner_id, str) or not SCANNER.fullmatch(scanner_id):
            raise ValueError("governed AI scanner identity is invalid")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", str(row["upstream_repository"])):
            raise ValueError(f"{scanner_id}: upstream repository identity is invalid")
        if not SHA.fullmatch(str(row["reviewed_revision"])):
            raise ValueError(f"{scanner_id}: reviewed revision is not immutable")
        if row["revision_url"] != f"https://github.com/{row['upstream_repository']}/commit/{row['reviewed_revision']}":
            raise ValueError(f"{scanner_id}: reviewed revision URL is not exact")
        evidence = row["evidence_urls"]
        blockers = row["blockers"]
        if (
            not isinstance(evidence, list) or not evidence
            or not all(isinstance(url, str) and url.startswith("https://") for url in evidence)
            or not isinstance(blockers, list) or not blockers
            or not all(isinstance(value, str) and 20 <= len(value) <= 600 for value in blockers)
        ):
            raise ValueError(f"{scanner_id}: review evidence or blockers are invalid")
        expected = admission_decision(row, required)
        if row["decision"] != expected:
            raise ValueError(f"{scanner_id}: admission decision does not match control evidence")
        catalog_row = catalog_rows.get(scanner_id)
        if not catalog_row:
            raise ValueError(f"{scanner_id}: proposal catalog entry is missing")
        if catalog_row.get("usage_tier") != "commercial_or_byok" or catalog_row.get("setup_mode") != "auth_or_byok_required":
            raise ValueError(f"{scanner_id}: catalog governance category is invalid")
        if expected == "fail_closed_excluded":
            if catalog_row.get("state") != "safety-excluded" or catalog_row.get("channel"):
                raise ValueError(f"{scanner_id}: excluded candidate must not have an executable channel")
        elif catalog_row.get("state") != "active" or not catalog_row.get("channel"):
            raise ValueError(f"{scanner_id}: broker-ready candidate requires an active producer channel")
        slot = f"vault:fixture-repository:{scanner_id}"
        if slot in seen_slots:
            raise ValueError("governed AI candidate vault slots are not isolated")
        seen_slots.add(slot)
    return document


def main() -> None:
    validate()


if __name__ == "__main__":
    main()
