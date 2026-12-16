"""Read-only governed AI reviewer adapter.

No provider credential enters this process.  The adapter sends a DLP-inspected,
bounded context to the Worker broker, which owns credential access and provider I/O.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.code_analysis.governed_ai import (  # noqa: E402
    MODEL_ID,
    WorkerGovernanceClient,
    execute_governed_review,
)

SAFE_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
SAFE_SHA = re.compile(r"^[0-9a-f]{40}$")
MAX_CANDIDATE_PATHS = 20
MAX_FETCH_ATTEMPTS = 12
MAX_CODE_WINDOWS = 4
MAX_WINDOW_BYTES = 12_000


def _safe_path(value: str) -> bool:
    path = PurePosixPath(value)
    return bool(value) and not path.is_absolute() and ".." not in path.parts and "\\" not in value and ":" not in value


def _candidate_paths(profile: object) -> list[str]:
    values: list[str] = []

    def add(items: object) -> None:
        if not isinstance(items, list):
            return
        for value in items:
            if (isinstance(value, str) and _safe_path(value)
                    and ("/" in value or "." in PurePosixPath(value).name)):
                values.append(value)

    if not isinstance(profile, dict):
        return []
    add(profile.get("source_paths"))
    for row in profile.get("package_managers", []):
        if isinstance(row, dict):
            add(row.get("manifests"))
            add(row.get("lockfiles"))
    for row in profile.get("frameworks", []):
        if isinstance(row, dict):
            add(row.get("evidence"))
    for items in (profile.get("infrastructure") or {}).values():
        add(items)
    for row in profile.get("ci", []):
        if isinstance(row, dict):
            add(row.get("configs"))
    for row in profile.get("tooling", []):
        if isinstance(row, dict):
            add(row.get("configs"))
    return list(dict.fromkeys(values))[:MAX_CANDIDATE_PATHS]


def _fetch_windows(repository: str, sha: str, paths: list[str]) -> list[dict[str, Any]]:
    if not SAFE_REPOSITORY.fullmatch(repository) or not SAFE_SHA.fullmatch(sha):
        return []
    windows: list[dict[str, Any]] = []
    for path in paths[:MAX_FETCH_ATTEMPTS]:
        if not _safe_path(path):
            continue
        url = "https://raw.githubusercontent.com/" + repository + "/" + sha + "/" + urllib.parse.quote(path, safe="/")
        request = urllib.request.Request(url, headers={"Accept": "text/plain", "User-Agent": "governed-ai-reviewer"})
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                if response.status != 200:
                    continue
                raw = response.read(MAX_WINDOW_BYTES + 1)
        except (OSError, TimeoutError, urllib.error.URLError):
            continue
        if len(raw) > MAX_WINDOW_BYTES:
            raw = raw[:MAX_WINDOW_BYTES]
        text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines() or [""]
        windows.append({"file_path": path, "start_line": 1, "end_line": len(lines), "content": text})
        if len(windows) == MAX_CODE_WINDOWS:
            break
    return windows


def build_context(target: dict[str, Any]) -> dict[str, Any]:
    identity = target.get("scan_identity") or {}
    profile = ((target.get("analysis_plan") or {}).get("phase_2b") or {}).get("agent_context") or {}
    repository = str(target.get("source_repository") or "")
    sha = str(target.get("head_sha") or "")
    windows = _fetch_windows(repository, sha, _candidate_paths(profile) or ["README.md"])
    summary = json.dumps(profile, ensure_ascii=False, sort_keys=True, separators=(",", ":"))[:4000]
    return {
        "schema_version": "agent-context-v1",
        "request_id": str(target.get("request_id") or target.get("client_request_id") or target.get("id")),
        "repo_id": int(identity["repo_id"]), "repository": repository,
        "branch_name": str(identity["branch_name"]), "pr_number": int(identity["pr_number"]),
        "head_sha": sha, "agent_id": "security-reviewer", "task": "architecture_review",
        "findings": [], "code_windows": windows,
        "logs": [{"source": "repo-profiler", "message": summary}],
    }


def completion_status(outcome_status: str, has_findings: bool) -> str:
    """Map opt-in broker outcomes without relabeling deterministic evidence."""
    if has_findings:
        return "POLICY_FINDINGS"
    if outcome_status == "succeeded":
        return "COMPLETED_OPTIONAL"
    if outcome_status in {"budget_denied", "redacted"}:
        return "NOT_AVAILABLE"
    return "OPERATIONAL_FAILURE"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    request = json.loads(args.request.read_text(encoding="utf-8"))
    target = request["target"]
    context = build_context(target)
    service = json.loads((ROOT / "config/code-analysis/service.json").read_text(encoding="utf-8-sig"))
    client = WorkerGovernanceClient(str(service["launch_endpoint"]), os.environ["WORKER_API_TOKEN"])
    model_id = os.environ.get("AI_REVIEWER_MODEL_ID", MODEL_ID)
    outcome = execute_governed_review(
        context, client, tenant_id=str(context["repo_id"]), model_id=model_id,
    )
    findings = [{
        "rule_id": row["rule_id"], "message": row["title"], "severity": row["severity"],
        "file": row["file_path"], "start_line": row["start_line"], "end_line": row["end_line"],
        "native_result_id": row["finding_id"], "category": row["category"],
        "confidence": row["confidence"], "title": row["title"], "evidence": row["evidence"],
        "remediation": row["remediation"], "provenance": row["provenance"],
        "agent_id": "security-reviewer", "model_id": outcome.telemetry.get("model"),
    } for row in outcome.findings]
    # Only a completed provider review may become complete advisory evidence.
    # DLP/budget controls remain explicit unavailable states, while malformed
    # output, provider, and settlement failures remain operational failures.
    status = completion_status(outcome.status, bool(findings))
    args.output.write_text(json.dumps({
        "source_repository": target["source_repository"], "source_sha": target["head_sha"],
        "status": status, "reason": outcome.reason, "findings": findings,
        "telemetry": outcome.telemetry,
    }, ensure_ascii=False, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main()
