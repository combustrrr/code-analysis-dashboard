#!/usr/bin/env python3
"""Fail closed on unsafe or non-reproducible code-analysis workflow changes."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from scripts.code_analysis.dependency_locks import validate_all_locks
from scripts.code_analysis.npm_locks import validate_snyk_lock

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
ANALYSIS_WORKFLOWS = {f"0{number}-" for number in range(1, 10)}
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
USES = re.compile(r"^([^@]+)@(.+)$")
BANNED_NODE20_ACTION_SHAS = {
    "11d5960a326750d5838078e36cf38b85af677262",  # actions/checkout v4
    "a26af69be951a213d495a4c3e4e4022e16d87065",  # actions/setup-python v5
    "49933ea5288caeca8642d1e84afbd3f7d6820020",  # actions/setup-node v4
    "6d786de4d6f3531a740e445b53a42b622bbbace8",  # github/codeql-action v3
}
UNTRUSTED_INLINE = re.compile(r"\$\{\{\s*(?:github\.event|inputs\.)")
SERVICE_LAYERS = {
    "contracts",
    "ingestion_adapters",
    "domain",
    "application",
    "presentation",
    "infrastructure_adapters",
    "verification",
}
APPLICATION_IMPORT = re.compile(r"^\s*(?:from|import)\s+(?:backend|app|webui)(?:\.|\s|$)", re.MULTILINE)
ANALYSIS_COUPLING = re.compile(
    r"scripts[./\\]code_analysis|scripts\.code_analysis|web-of-scanners|"
    r"code-analysis-dashboard|local_service\.py",
    re.IGNORECASE,
)
RUNTIME_SOURCE_ROOTS = ("backend/app", "webui/src")
RUNTIME_BOUNDARY_FILES = (
    "backend/Dockerfile",
    "webui/Dockerfile",
    "backend/pyproject.toml",
    "backend/requirements.txt",
    "backend/requirements-dev.txt",
    "webui/package.json",
    "docker-compose.yml",
    "docker-compose.agnostic.yml",
)
RETIRED_LOCAL_SURFACES = (
    "scripts/code_analysis/local_service.py",
    "scripts/code_analysis/pull_worker.py",
    "scripts/code_analysis/publish_snapshot.py",
    "deploy/code-analysis-dashboard",
    "web-of-scanners.ps1",
)


def _walk_steps(document: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    rows = []
    for job_name, job in (document.get("jobs") or {}).items():
        for step in job.get("steps") or []:
            rows.append((str(job_name), step))
    return rows


def missing_tooling_paths(text: str) -> list[str]:
    paths = re.findall(r'(?:\.analysis-tooling|analysis-tooling)/([A-Za-z0-9_./-]+)', text)
    missing = set()
    for path in paths:
        if (ROOT / path).exists():
            continue
        if '/node_modules/' in path:
            prefix = path.split('/node_modules/', 1)[0]
            if (ROOT / prefix / 'package-lock.json').is_file():
                continue
        missing.add(path)
    return sorted(missing)


def validate_npm_locks() -> list[str]:
    try:
        validate_snyk_lock()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [f"Snyk npm lock validation failed: {exc}"]
    return []


def audit_service_layout() -> list[str]:
    """Validate the external-service ownership and application isolation contract."""
    errors: list[str] = []
    for retired in RETIRED_LOCAL_SURFACES:
        if (ROOT / retired).exists():
            errors.append(f"{retired}: local Issue Wall surface is retired")
    relative = "config/code-analysis/service-layout.json"
    path = ROOT / relative
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{relative}: invalid or unreadable service layout: {exc}"]
    if document.get("schema_version") != "1":
        errors.append(f"{relative}: unsupported schema_version")
    if document.get("boundary") != "read-only-external":
        errors.append(f"{relative}: service boundary must remain read-only-external")
    if document.get("forbidden_runtime_dependencies") != ["backend/app", "webui/src"]:
        errors.append(
            f"{relative}: runtime dependency boundary must name backend/app and webui/src"
        )
    layers = document.get("layers")
    if not isinstance(layers, dict):
        return [*errors, f"{relative}: layers must be an object"]
    unknown = set(layers) - SERVICE_LAYERS
    missing = SERVICE_LAYERS - set(layers)
    if unknown:
        errors.append(f"{relative}: unknown layers: {', '.join(sorted(unknown))}")
    if missing:
        errors.append(f"{relative}: missing layers: {', '.join(sorted(missing))}")
    declared: set[str] = set()
    for layer, entries in layers.items():
        if not isinstance(entries, list) or not entries:
            errors.append(f"{relative}: layer {layer} must declare at least one file")
            continue
        for entry in entries:
            if not isinstance(entry, str) or Path(entry).is_absolute() or ".." in Path(entry).parts:
                errors.append(f"{relative}: layer {layer} contains unsafe path {entry!r}")
                continue
            target = ROOT / entry
            if not target.is_file():
                errors.append(f"{relative}: layer {layer} references missing file {entry}")
                continue
            declared.add(entry)
            if Path(entry).parts[:2] in {("backend", "app"), ("webui", "src")}:
                errors.append(f"{relative}: analysis-owned file enters product runtime: {entry}")
    for entry in sorted(declared):
        if not entry.endswith(".py"):
            continue
        if APPLICATION_IMPORT.search((ROOT / entry).read_text(encoding="utf-8")):
            errors.append(f"{entry}: external analysis service imports application runtime code")
    return errors


def audit_runtime_isolation() -> list[str]:
    """Reject reverse dependencies from the monitored product into its observer."""
    errors: list[str] = []
    candidates: list[Path] = []
    for relative in RUNTIME_SOURCE_ROOTS:
        root = ROOT / relative
        candidates.extend(path for path in root.rglob("*") if path.is_file())
    candidates.extend(ROOT / relative for relative in RUNTIME_BOUNDARY_FILES
                      if (ROOT / relative).is_file())
    for path in sorted(set(candidates)):
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if ANALYSIS_COUPLING.search(content):
            relative = path.relative_to(ROOT).as_posix()
            errors.append(
                f"{relative}: Agentic SOC runtime must not depend on external code analysis"
            )
    return errors


def audit_source_credentials(relative: str, document: dict[str, Any]) -> list[str]:
    """Source-executing generated jobs must use GitHub artifacts, not credentials."""
    if Path(relative).name not in {"11-source-analysis.yml", "12-scanner-diagnostics.yml"}:
        return []
    errors: list[str] = []
    for job_name, job in (document.get("jobs") or {}).items():
        serialized = json.dumps(job, sort_keys=True)
        if "fromJSON(inputs.target).source_repository" not in serialized:
            continue
        for forbidden in ("${{ secrets.", "R2_ACCESS_KEY", "R2_SECRET_KEY", "R2_ACCOUNT_ID", "R2_BUCKET_NAME"):
            if forbidden in serialized:
                errors.append(f"{relative}: source job {job_name} receives forbidden credential reference {forbidden}")
    return errors


def audit_report_workflow_guards(
    release: dict[str, Any], maintenance: dict[str, Any], claude_review: dict[str, Any]
) -> list[str]:
    """Enforce the workflow guards added during threat-report reconciliation."""
    errors: list[str] = []
    release_steps = [
        step
        for job in (release.get("jobs") or {}).values()
        if isinstance(job, dict)
        for step in (job.get("steps") or [])
        if isinstance(step, dict)
    ]
    if any(
        (step.get("with") or {}).get("cache")
        or re.match(r"^actions/cache(?:@|/)", str(step.get("uses", "")))
        for step in release_steps
    ):
        errors.append(
            ".github/workflows/release.yml: release jobs must not restore a mutable package-manager cache"
        )

    def compact(expression: object) -> str:
        return re.sub(r"\s+", "", str(expression))

    maintenance_condition = compact(
        ((maintenance.get("jobs") or {}).get("evaluate") or {}).get("if", "")
    )
    expected_maintenance = compact(
        "github.event_name != 'workflow_run' || "
        "(github.event.workflow_run.head_repository.full_name == github.repository && "
        "github.event.workflow_run.head_branch == github.event.repository.default_branch)"
    )
    if maintenance_condition != expected_maintenance:
        errors.append(
            ".github/workflows/maintenance-health.yml: workflow_run must be restricted to default-branch runs from this repository"
        )
    claude_jobs = claude_review.get("jobs") or {}
    automatic_condition = compact(
        (claude_jobs.get("automatic-review") or {}).get("if", "")
    )
    expected_automatic = compact(
        "github.event_name == 'pull_request' && "
        "github.event.pull_request.head.repo.full_name == github.repository"
    )
    if automatic_condition != expected_automatic:
        errors.append(
            ".github/workflows/claude-review.yml: secret-backed automatic review must reject fork pull requests"
        )
    comment_condition = compact(
        (claude_jobs.get("comment-response") or {}).get("if", "")
    )
    expected_comment = compact(
        "github.event_name == 'issue_comment' && "
        "github.event.issue.pull_request != null && "
        "contains(github.event.comment.body, '@claude') && "
        "contains(fromJSON('[\"OWNER\",\"MEMBER\",\"COLLABORATOR\"]'), "
        "github.event.comment.author_association)"
    )
    if comment_condition != expected_comment:
        errors.append(
            ".github/workflows/claude-review.yml: comment-triggered review must require a trusted author association"
        )
    return errors


def audit_supply_chain_workflows() -> list[str]:
    """Keep release writes isolated from builds and enforce governance gates."""
    errors: list[str] = []

    def load(name: str) -> dict[str, Any]:
        path = WORKFLOWS / name
        if not path.is_file():
            errors.append(
                f".github/workflows/{name}: required supply-chain workflow is missing"
            )
            return {}
        source = path.read_text(encoding="utf-8")
        document = yaml.safe_load(re.sub(r"(?m)^on:", '"on":', source, count=1))
        return document if isinstance(document, dict) else {}

    release = load("release.yml")
    dependency = load("dependency-review.yml")
    load("scorecard.yml")
    preferred = load("preferred-branch-analysis.yml")
    maintenance = load("maintenance-health.yml")
    claude_review = load("claude-review.yml")
    preferred_jobs = preferred.get("jobs") or {}
    if preferred.get("permissions") != {"contents": "read"}:
        errors.append(
            ".github/workflows/preferred-branch-analysis.yml: top-level permissions must remain read-only"
        )
    if (preferred_jobs.get("enqueue") or {}).get("permissions") != {
        "contents": "read",
        "actions": "write",
    }:
        errors.append(
            ".github/workflows/preferred-branch-analysis.yml: actions write must be scoped to enqueue"
        )
    release_jobs = release.get("jobs") or {}
    if release.get("permissions") != {}:
        errors.append(
            ".github/workflows/release.yml: top-level permissions must remain empty"
        )
    tags = ((release.get("on") or {}).get("push") or {}).get("tags")
    if tags != ["v*.*.*"]:
        errors.append(".github/workflows/release.yml: releases must remain tag-only")
    required_jobs = {"build", "attest", "consumer-acceptance", "publish"}
    if not required_jobs.issubset(release_jobs):
        errors.append(".github/workflows/release.yml: release gate chain is incomplete")
    else:
        build = release_jobs["build"]
        if build.get("environment") or build.get("permissions") != {"contents": "read"}:
            errors.append(
                ".github/workflows/release.yml: build must be credentialless and read-only"
            )
        if "${{ secrets." in json.dumps(build, sort_keys=True):
            errors.append(
                ".github/workflows/release.yml: build must not receive repository secrets"
            )
        attest = release_jobs["attest"]
        publish = release_jobs["publish"]
        consumer = release_jobs["consumer-acceptance"]
        if attest.get("needs") != "build" or attest.get("environment") != "release":
            errors.append(
                ".github/workflows/release.yml: attestation must follow build in release environment"
            )
        if consumer.get("needs") != "attest" or consumer.get("environment"):
            errors.append(
                ".github/workflows/release.yml: clean consumer gate must be isolated after attestation"
            )
        if (
            publish.get("needs") != "consumer-acceptance"
            or publish.get("environment") != "release"
        ):
            errors.append(
                ".github/workflows/release.yml: publication must follow consumer gate in release environment"
            )
        for job_name, job in (("consumer-acceptance", consumer),):
            if any(
                value == "write" for value in (job.get("permissions") or {}).values()
            ):
                errors.append(
                    f".github/workflows/release.yml: {job_name} must not have write permission"
                )
            if "actions/checkout@" in json.dumps(job, sort_keys=True):
                errors.append(
                    f".github/workflows/release.yml: {job_name} must not check out source"
                )
        if attest.get("permissions", {}).get("attestations") != "write":
            errors.append(
                ".github/workflows/release.yml: attestation write permission is missing"
            )
        if publish.get("permissions", {}).get("contents") != "write":
            errors.append(
                ".github/workflows/release.yml: publication content permission is missing"
            )
        for job_name, job in (("attest", attest), ("publish", publish)):
            if "RELEASE_ENVIRONMENT_GUARD" not in json.dumps(job, sort_keys=True):
                errors.append(
                    f".github/workflows/release.yml: {job_name} must fail closed without the configured environment"
                )
    errors.extend(audit_report_workflow_guards(release, maintenance, claude_review))
    if dependency.get("permissions") != {"contents": "read"}:
        errors.append(
            ".github/workflows/dependency-review.yml: dependency review must be read-only"
        )
    if ".github/dependency-review-config.yml" not in json.dumps(
        dependency, sort_keys=True
    ):
        errors.append(
            ".github/workflows/dependency-review.yml: governed config is not enforced"
        )
    try:
        from scripts.code_analysis.release_governance import validate_policy

        validate_policy(ROOT)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors.append(f"supply-chain policy validation failed: {exc}")
    return errors


def audit() -> list[str]:
    errors = [
        *audit_service_layout(),
        *audit_runtime_isolation(),
        *audit_supply_chain_workflows(),
        *validate_all_locks(),
        *validate_npm_locks(),
    ]
    try:
        from scripts.code_analysis.vendor_connectors import CONNECTORS, _load, validate, validate_directory

        validate_directory()
        for example in sorted(CONNECTORS.glob("*.example.json")):
            validate(_load(example))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors.append(f"vendor connector policy validation failed: {exc}")
    for path in sorted(WORKFLOWS.glob("*.y*ml")):
        relative = path.relative_to(ROOT).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
            # PyYAML follows YAML 1.1 and otherwise coerces GitHub's top-level
            # `on` trigger key to boolean true. Quote only that exact key before
            # safe construction so an accidentally serialized `true:` remains visible.
            document = yaml.safe_load(re.sub(r"(?m)^on:", '"on":', source, count=1))
        except yaml.YAMLError as exc:
            errors.append(f"{relative}: invalid YAML: {exc}")
            continue
        if "true" in document or True in document:
            errors.append(f"{relative}: trigger key was serialized as boolean true; quote 'on'")
        if not isinstance(document, dict) or not isinstance(document.get("jobs"), dict):
            errors.append(f"{relative}: workflow must contain a jobs mapping")
            continue
        errors.extend(audit_source_credentials(relative, document))
        for job_name, job in document["jobs"].items():
            if "runs-on" in job and "timeout-minutes" not in job:
                errors.append(f"{relative}: job {job_name} has no timeout-minutes")
        for job_name, step in _walk_steps(document):
            action = str(step.get("uses") or "")
            if action and not action.startswith("./"):
                match = USES.match(action)
                if not match or not FULL_SHA.fullmatch(match.group(2)):
                    errors.append(f"{relative}: job {job_name} uses mutable action {action}")
                elif (any(path.name.startswith(prefix) for prefix in ANALYSIS_WORKFLOWS)
                      and match.group(2) in BANNED_NODE20_ACTION_SHAS):
                    errors.append(
                        f"{relative}: job {job_name} uses deprecated Node 20 action {action}"
                    )
            script = str(step.get("run") or "")
            for line in script.splitlines():
                if re.search(r"\b(?:python\s+-m\s+)?pip\s+install\b", line) and "--require-hashes" not in line:
                    errors.append(
                        f"{relative}: job {job_name} uses a Python install without --require-hashes"
                    )
            for missing in missing_tooling_paths(script):
                errors.append(f"{relative}: job {job_name} references absent trusted tooling {missing}")
            if UNTRUSTED_INLINE.search(script):
                errors.append(
                    f"{relative}: job {job_name} interpolates event/input data directly in a shell script"
                )
        if any(path.name.startswith(prefix) for prefix in ANALYSIS_WORKFLOWS):
            permissions = document.get("permissions") or {}
            for forbidden in ("contents", "issues", "pull-requests"):
                if permissions.get(forbidden) == "write":
                    errors.append(f"{relative}: analysis workflow grants {forbidden}: write globally")

    coderabbit = yaml.safe_load((ROOT / ".coderabbit.yaml").read_text(encoding="utf-8"))
    auto_review = ((coderabbit.get("reviews") or {}).get("auto_review") or {})
    if auto_review.get("enabled") is not True:
        errors.append(".coderabbit.yaml: automatic cloud review must remain enabled")
    if auto_review.get("base_branches") != ["main"]:
        errors.append(".coderabbit.yaml: automatic reviews must target main only")
    github_checks = ((coderabbit.get("reviews") or {}).get("tools") or {}).get(
        "github-checks"
    ) or {}
    if github_checks.get("enabled") is not True:
        errors.append(".coderabbit.yaml: GitHub Checks integration must remain enabled")
    if github_checks.get("timeout_ms") != 900000:
        errors.append(".coderabbit.yaml: GitHub Checks must wait for the scanner window")

    return errors


def main() -> None:
    errors = audit()
    if errors:
        raise SystemExit("workflow policy violations:\n- " + "\n- ".join(errors))
    print(
        "Service policy passed: architecture boundary, immutable actions, bounded jobs, "
        "safe shell inputs, and read-only analysis."
    )


if __name__ == "__main__":
    main()
