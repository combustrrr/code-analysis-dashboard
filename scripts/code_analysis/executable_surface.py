"""Canonical inventory and identity for executable analysis surfaces.

The protected promotion workflow, maintenance monitor, and runtime provenance
gate all consume this module.  Keep GitHub's paths filter in exact parity with
``TRIGGER_PATTERNS``; tests fail if the declarative workflow drifts.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path, PurePosixPath

SCHEMA = "workflow-definition-v1"
GOVERNED_WORKFLOW_PATHS = (
    ".github/workflows/11-source-analysis.yml",
    ".github/workflows/12-scanner-diagnostics.yml",
    ".github/workflows/13-scanner-updates.yml",
    ".github/workflows/14-scanner-compatibility.yml",
    ".github/workflows/15-tooling-rollout.yml",
    ".github/workflows/ci.yml",
    ".github/workflows/code-analysis-coordinator.yml",
    ".github/workflows/execution-cutover.yml",
    ".github/workflows/maintenance-health.yml",
    ".github/workflows/preferred-branch-analysis.yml",
    ".github/workflows/reusable-source.yml",
    ".github/workflows/reusable-source-full.yml",
    ".github/workflows/reusable-vendor.yml",
    ".github/workflows/sonar-governance.yml",
    ".github/workflows/worker-deploy.yml",
)
TRIGGER_PATTERNS = (
    "sonar-project.properties",
    ".ci/**",
    "analysis-launcher/**",
    "scripts/code_analysis/**",
    "config/code-analysis/**",
    ".github/workflows/0*.yml",
    ".github/workflows/11-source-analysis.yml",
    ".github/workflows/12-scanner-diagnostics.yml",
    ".github/workflows/13-scanner-updates.yml",
    ".github/workflows/14-scanner-compatibility.yml",
    ".github/workflows/15-tooling-rollout.yml",
    ".github/workflows/ci.yml",
    ".github/workflows/code-analysis-coordinator.yml",
    ".github/workflows/execution-cutover.yml",
    ".github/workflows/maintenance-health.yml",
    ".github/workflows/preferred-branch-analysis.yml",
    ".github/workflows/reusable-source.yml",
    ".github/workflows/reusable-source-full.yml",
    ".github/workflows/reusable-vendor.yml",
    ".github/workflows/sonar-governance.yml",
    ".github/workflows/worker-deploy.yml",
)
WORKFLOW_PATHS = (
    ".github/workflows/code-analysis-coordinator.yml",
    ".github/workflows/reusable-source.yml",
    ".github/workflows/reusable-source-full.yml",
    ".github/workflows/reusable-vendor.yml",
)
SHA = re.compile(r"[a-f0-9]{40}")
DIGEST = re.compile(r"[a-f0-9]{64}")


def relevant(path: str) -> bool:
    """Return whether a tracked path changes executable analysis behavior."""
    normalized = PurePosixPath(path.replace("\\", "/")).as_posix()
    return (
        normalized == "sonar-project.properties"
        or normalized.startswith((".ci/", "analysis-launcher/", "scripts/code_analysis/", "config/code-analysis/"))
        or bool(re.fullmatch(r"\.github/workflows/0[^/]*\.yml", normalized))
        or normalized in set(GOVERNED_WORKFLOW_PATHS)
    )


def _tracked(root: Path, ref: str | None = None) -> list[str]:
    if ref is None:
        output = subprocess.check_output(
            ["git", "ls-files", "-z"], cwd=root,
        )
    else:
        if not SHA.fullmatch(ref):
            raise ValueError("workflow definition revision must be immutable")
        output = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", "-z", ref], cwd=root,
        )
    return sorted(path.decode("utf-8") for path in output.split(b"\0") if path)


def _content(root: Path, path: str, ref: str | None) -> bytes:
    if ref is None:
        return (root / path).read_bytes()
    return subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=root)


def identity(root: Path, revision: str, *, ref: str | None = None) -> dict:
    """Build the immutable aggregate and called-workflow identities."""
    if not SHA.fullmatch(revision):
        raise ValueError("workflow definition revision must be immutable")
    paths = [path for path in _tracked(root, ref) if relevant(path)]
    if not paths:
        raise ValueError("executable analysis inventory is empty")
    hashes = {path: hashlib.sha256(_content(root, path, ref)).hexdigest() for path in paths}
    missing = sorted(set(WORKFLOW_PATHS) - hashes.keys())
    if missing:
        raise ValueError("called workflow identity is unavailable: " + ", ".join(missing))
    encoded = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "schema_version": SCHEMA,
        "sha": revision,
        "digest": hashlib.sha256(encoded).hexdigest(),
        "workflows": {path: hashes[path] for path in WORKFLOW_PATHS},
    }


def validate(value: object) -> dict:
    if not isinstance(value, dict) or value.get("schema_version") != SCHEMA:
        raise ValueError("workflow definition identity is unavailable")
    revision, digest, workflows = value.get("sha"), value.get("digest"), value.get("workflows")
    if not isinstance(revision, str) or not SHA.fullmatch(revision):
        raise ValueError("workflow definition revision is invalid")
    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
        raise ValueError("workflow definition digest is invalid")
    if not isinstance(workflows, dict) or set(workflows) != set(WORKFLOW_PATHS):
        raise ValueError("called workflow identities are incomplete")
    if any(not isinstance(value, str) or not DIGEST.fullmatch(value) for value in workflows.values()):
        raise ValueError("called workflow identity is invalid")
    return {
        "schema_version": SCHEMA,
        "sha": revision,
        "digest": digest,
        "workflows": {path: workflows[path] for path in WORKFLOW_PATHS},
    }


def runtime_status(root: Path, expected: object, coordinator_sha: str) -> tuple[str, str, dict | None]:
    """Fail closed without hiding why an admitted request cannot execute."""
    try:
        approved = validate(expected)
    except ValueError as error:
        return "unavailable", str(error), None
    if not SHA.fullmatch(coordinator_sha):
        return "unavailable", "coordinator head revision is unavailable", None
    try:
        observed = identity(root, coordinator_sha)
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        return "unavailable", f"workflow definition inventory is unavailable: {error}", None
    if observed["digest"] != approved["digest"] or observed["workflows"] != approved["workflows"]:
        return "invalid", "coordinator workflow definitions do not match the approved identity", observed
    return "valid", "", observed
