#!/usr/bin/env python3
"""Deployment validation checks for R2 temp-runs lifecycle and other config.

Run without credentials where feasible; exit non-zero on validation failure.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from scripts.deployment.secret_contract import contract_errors


def _parse_jsonc(text: str) -> dict:
    """Parse JSONC (JSON with comments) by stripping line comments."""
    # Remove line comments (// ...) but not URLs (https://)
    lines = []
    for line in text.splitlines():
        # Find // not inside a string
        in_string = False
        escape = False
        comment_pos = -1
        for i, ch in enumerate(line):
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == '"' and not escape:
                in_string = not in_string
                continue
            if not in_string and ch == "/" and i + 1 < len(line) and line[i + 1] == "/":
                comment_pos = i
                break
        if comment_pos >= 0:
            line = line[:comment_pos]
        lines.append(line)
    return json.loads("\n".join(lines))


BASE_REQUIRED_SECRETS = {"BYOK_VAULT_KEK", "GITHUB_CLIENT_SECRET", "SESSION_KEY", "WORKER_API_TOKEN"}
REPOSITORY_REQUIRED_SECRETS = {
    "GITHUB_CLIENT_SECRET",
    "GITHUB_APP_PRIVATE_KEY",
}
REPOSITORY_REQUIRED_VARS = {
    "GITHUB_CLIENT_ID",
    "GITHUB_APP_ID",
    "GITHUB_APP_SLUG",
    "ANALYSIS_REPOSITORY",
    "ANALYSIS_REPOSITORY_ID",
    "DASHBOARD_ORIGIN",
    "DASHBOARD_BASE_PATH",
}
REPOSITORY_EXPECTED_VARS = {
    "ANALYSIS_REPOSITORY": "combustrrr/code-analysis-dashboard",
    "ANALYSIS_REPOSITORY_ID": "1360051890",
    "DASHBOARD_ORIGIN": "https://combustrrr.github.io",
    "DASHBOARD_BASE_PATH": "/code-analysis-dashboard/",
}


def required_worker_secrets(config: dict) -> set[str]:
    """Return secrets required by the selected Worker application mode."""
    required = set(BASE_REQUIRED_SECRETS)
    required.update(REPOSITORY_REQUIRED_SECRETS)
    return required


def missing_worker_configuration(config: dict) -> set[str]:
    """Return missing repository-mode vars and declared secrets."""
    vars_ = config.get("vars", {})
    missing = {name for name in REPOSITORY_REQUIRED_VARS if not vars_.get(name)}
    if vars_.get("APPLICATION_MODE") != "repositories":
        missing.add("APPLICATION_MODE")
    missing.update(name for name, expected in REPOSITORY_EXPECTED_VARS.items() if vars_.get(name) != expected)
    declared = set(config.get("secrets", {}).get("required", []))
    missing.update(required_worker_secrets(config) - declared)
    return missing

def check_wrangler_config() -> bool:
    """Validate wrangler.jsonc has expected R2 binding and vars."""
    config_path = Path(__file__).resolve().parents[2] / "analysis-launcher/wrangler.jsonc"
    if not config_path.exists():
        print(f"ERROR: {config_path} not found", file=sys.stderr)
        return False
    try:
        text = config_path.read_text(encoding="utf-8")
        config = _parse_jsonc(text)
    except Exception as e:
        print(f"ERROR: Failed to parse wrangler.jsonc: {e}", file=sys.stderr)
        return False

    # Check R2 bucket binding
    r2_buckets = config.get("r2_buckets", [])
    if not any(b.get("binding") == "ANALYSIS_REPORTS" for b in r2_buckets):
        print("ERROR: Missing ANALYSIS_REPORTS R2 bucket binding", file=sys.stderr)
        return False

    # Check temp-runs lifecycle vars
    vars_ = config.get("vars", {})
    missing_configuration = missing_worker_configuration(config)
    if missing_configuration:
        print(f"ERROR: Missing Worker configuration: {sorted(missing_configuration)}", file=sys.stderr)
        return False
    max_asset = vars_.get("MAX_ASSET_BYTES")
    max_manifest = vars_.get("MAX_MANIFEST_COMPRESSED_BYTES")
    if not max_asset or not max_manifest:
        print("ERROR: Missing MAX_ASSET_BYTES or MAX_MANIFEST_COMPRESSED_BYTES vars", file=sys.stderr)
        return False

    try:
        asset_bytes = int(max_asset)
        manifest_bytes = int(max_manifest)
    except ValueError:
        print("ERROR: MAX_ASSET_BYTES and MAX_MANIFEST_COMPRESSED_BYTES must be integers", file=sys.stderr)
        return False

    if asset_bytes > 100 * 1024 * 1024:
        print(f"WARNING: MAX_ASSET_BYTES ({asset_bytes}) exceeds 100 MB default", file=sys.stderr)
    if manifest_bytes > 900 * 1024 * 1024:
        print(f"WARNING: MAX_MANIFEST_COMPRESSED_BYTES ({manifest_bytes}) exceeds 900 MB default", file=sys.stderr)

    print("OK: wrangler.jsonc validation passed")
    return True


def check_r2_lifecycle_rule(account_id: str | None, bucket_name: str | None, access_key: str | None, secret_key: str | None) -> bool:
    """Check R2 bucket has a 1-day lifecycle rule for temp-runs/ prefix.

    Requires R2 credentials with ListBucketLifecycle permission.
    If credentials not provided, prints manual verification steps and returns True.
    """
    if not all([account_id, bucket_name, access_key, secret_key]):
        print("INFO: R2 credentials not provided; skipping automated lifecycle check.")
        print("      Manual verification: Cloudflare Dashboard -> R2 -> code-analysis-reports -> Settings -> Lifecycle rules")
        print("      Ensure a rule exists: Delete objects older than 1 day under prefix 'temp-runs/'")
        return True

    # Use AWS CLI compatible API via boto3 if available, else skip
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        print("INFO: boto3 not installed; skipping automated lifecycle check.")
        print("      Install with: pip install boto3")
        print("      Manual verification: Cloudflare Dashboard -> R2 -> code-analysis-reports -> Settings -> Lifecycle rules")
        print("      Ensure a rule exists: Delete objects older than 1 day under prefix 'temp-runs/'")
        return True

    try:
        s3 = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4"),
            region_name="auto",
        )
        response = s3.get_bucket_lifecycle_configuration(Bucket=bucket_name)
        rules = response.get("Rules", [])
        found = False
        for rule in rules:
            if rule.get("Status") != "Enabled":
                continue
            filt = rule.get("Filter", {})
            prefix = filt.get("Prefix", "")
            expiration = rule.get("Expiration", {})
            days = expiration.get("Days")
            if prefix == "temp-runs/" and days == 1:
                found = True
                break
        if found:
            print("OK: R2 lifecycle rule for temp-runs/ (1 day) is configured")
            return True
        else:
            print("ERROR: R2 lifecycle rule for temp-runs/ (1 day) NOT found", file=sys.stderr)
            print("       Add rule: Delete objects older than 1 day under prefix 'temp-runs/'", file=sys.stderr)
            return False
    except Exception as e:
        print(f"ERROR: Failed to check R2 lifecycle: {e}", file=sys.stderr)
        return False


def check_worker_secrets_declared() -> bool:
    """Verify wrangler.jsonc declares all required secrets."""
    config_path = Path(__file__).resolve().parents[2] / "analysis-launcher/wrangler.jsonc"
    try:
        text = config_path.read_text(encoding="utf-8")
        config = _parse_jsonc(text)
    except Exception as e:
        print(f"ERROR: Failed to parse wrangler.jsonc: {e}", file=sys.stderr)
        return False

    missing = required_worker_secrets(config) - set(config.get("secrets", {}).get("required", []))
    if missing:
        print(f"ERROR: Missing required secrets in wrangler.jsonc: {missing}", file=sys.stderr)
        return False
    print("OK: Required Worker secrets declared")
    return True


def deployment_workflow_errors(root: Path) -> list[str]:
    """Return contract violations for isolated coordinator and Worker deployment."""
    worker = (root / ".github/workflows/worker-deploy.yml").read_text(encoding="utf-8")
    coordinator = (root / ".github/workflows/code-analysis-coordinator.yml").read_text(encoding="utf-8")
    pages = (root / ".github/workflows/pages.yml").read_text(encoding="utf-8")
    ci = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    ci_document = yaml.safe_load(ci)
    ci_triggers = ci_document.get("on", ci_document.get(True, {}))
    push_trigger = ci_triggers.get("push") if isinstance(ci_triggers, dict) else None
    covers_main_push = isinstance(ci_triggers, dict) and "push" in ci_triggers and _push_covers_main(push_trigger)
    errors = []
    required_ci_commands = (
        "python -m unittest discover",
        "python -m pytest scripts/deployment",
        "python -m scripts.code_analysis.audit_workflows",
        "node --test analysis-launcher/*.test.mjs",
        "npm audit --omit=dev --audit-level=high",
        "npm run test:unit",
        "npm run build",
    )
    if (
        not isinstance(ci_triggers, dict)
        or "pull_request" not in ci_triggers
        or not covers_main_push
        or "name: CI\n" not in ci
    ):
        errors.append("Repository-wide CI lacks pull request, main, or aggregate status coverage")
    if any(command not in ci for command in required_ci_commands):
        errors.append("Repository-wide CI does not cover every required service, launcher, and UI check")
    if "secrets." in ci or "CLOUDFLARE_API_TOKEN" in ci or "deploy-pages" in ci:
        errors.append("Repository-wide CI is not isolated from deployment credentials or actions")
    if "pull_request:" not in worker or "github.event_name == 'push'" not in worker or "github.ref == 'refs/heads/main'" not in worker:
        errors.append("Worker deployment is not restricted to trusted main after PR validation")
    if worker.index("node --test") > worker.index("wrangler@4.129.1 deploy --dry-run") or worker.index("needs: validate") > worker.index("wrangler@4.129.1 deploy\n"):
        errors.append("Worker deployment validation does not precede deployment")
    if "environment: production" not in worker or "CLOUDFLARE_API_TOKEN" not in worker:
        errors.append("Worker deployment does not use the production Environment token")
    if "cron: '*/15 * * * *'" not in coordinator or "workflow_dispatch:" not in coordinator:
        errors.append("Queue coordinator lacks its 15-minute cadence or explicit maintainer wake-up")
    if "/api/internal/queue/claim" not in coordinator or "uses: ./.github/workflows/reusable-source" not in coordinator:
        errors.append("Queue coordinator does not claim and invoke local reusable scanners")
    source_section = coordinator[
        coordinator.index("  dashboard_profile:"):coordinator.index("  publish:")
    ]
    if "WORKER_API_TOKEN" in source_section:
        errors.append("Source-executing jobs receive the coordinator credential")
    if "deploy-pages" not in pages or "wrangler" in pages:
        errors.append("Pages deployment is not isolated from Worker deployment")
    if ("Retain assets referenced by recent deployments" not in pages
            or "current-assets.txt" not in pages
            or "--limit 20" not in pages
            or "gh run download" not in pages
            or "cp -n" not in pages):
        errors.append("Pages deployment does not retain preceding hashed assets for cached clients")
    return errors


def _push_covers_main(push_trigger: object) -> bool:
    """Return whether a GitHub push trigger includes branch main."""
    if push_trigger is None:
        return True
    if not isinstance(push_trigger, dict):
        return False
    branches = push_trigger.get("branches")
    ignored = push_trigger.get("branches-ignore")
    if branches is not None:
        return isinstance(branches, list) and "main" in branches
    if isinstance(ignored, list) and "main" in ignored:
        return False
    # A tags-only filter disables branch push events.
    return not ("tags" in push_trigger and "branches-ignore" not in push_trigger)


def check_deployment_workflows() -> bool:
    root = Path(__file__).resolve().parents[2]
    errors = deployment_workflow_errors(root)
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        return False
    print("OK: deployment workflow isolation validated")
    return True


def check_secret_contract() -> bool:
    """Validate manifest parity, source isolation, and secret-like repository content."""
    errors = contract_errors()
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        return False
    print("OK: centralized secret contract validated")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-r2-lifecycle", action="store_true", help="Check R2 temp-runs lifecycle rule")
    parser.add_argument("--r2-account-id", help="R2 account ID (for lifecycle check)")
    parser.add_argument("--r2-bucket-name", help="R2 bucket name (for lifecycle check)")
    args = parser.parse_args()

    all_ok = True
    all_ok &= check_wrangler_config()
    all_ok &= check_worker_secrets_declared()
    all_ok &= check_deployment_workflows()
    all_ok &= check_secret_contract()

    if args.check_r2_lifecycle:
        all_ok &= check_r2_lifecycle_rule(
            args.r2_account_id or os.environ.get("R2_ACCOUNT_ID"),
            args.r2_bucket_name or os.environ.get("R2_BUCKET_NAME"),
            os.environ.get("R2_ACCESS_KEY"),
            os.environ.get("R2_SECRET_KEY"),
        )

    if not all_ok:
        print("VALIDATION FAILED", file=sys.stderr)
        return 1
    print("ALL VALIDATIONS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
