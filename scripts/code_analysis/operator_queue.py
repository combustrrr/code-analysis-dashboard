"""Build trusted preferred-branch queue intents for an operator workflow."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import urllib.request
import uuid
import base64
from pathlib import Path

from scripts.code_analysis.network_access import open_url
from scripts.code_analysis.capabilities import identity as capability_identity
from scripts.code_analysis.scan_identity import build as build_scan_identity
from scripts.code_analysis.process_access import required_executable
from scripts.code_analysis.scanner_catalog import applicable, contract_by_channel, security_quarantine_reason
from scripts.code_analysis.repo_profiler import (
    analysis_plan, from_tree, profile_manifest_entries,
    identity as repo_profile_identity, rules as repo_profile_rules,
)

PR_ONLY_CHANNELS = {"coderabbit-ai-advisory"}
ROOT = Path(__file__).resolve().parents[2]


def stable_digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def safe_diagnostic(value: object) -> str:
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(value)).replace("::", ":").strip()[:500]


def github(path: str) -> dict:
    request = urllib.request.Request(
        "https://api.github.com/" + path,
        headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json", "User-Agent": "code-analysis-operator"},
    )
    with open_url(request, timeout=30, allowed_hosts={"api.github.com"}) as response:
        return json.load(response)


def resolve_operator_policy(payload: dict) -> dict:
    subprocess_environment = {
        key: os.environ[key]
        for key in ("PATH", "SYSTEMROOT", "WINDIR", "PATHEXT")
        if key in os.environ
    }
    try:
        completed = subprocess.run(
            [required_executable("node"), str(ROOT / "analysis-launcher/operator-policy-cli.mjs")],
            input=json.dumps(payload, separators=(",", ":")), text=True,
            capture_output=True, timeout=20, check=False, cwd=ROOT, env=subprocess_environment,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError("operator policy resolver was unavailable") from error
    if completed.returncode != 0:
        diagnostic = safe_diagnostic(completed.stderr) or "operator policy resolver returned no diagnostic"
        raise ValueError(diagnostic)
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise ValueError("operator policy resolver returned invalid JSON") from error
    if not isinstance(result, dict) or not isinstance(result.get("channels"), list) or not isinstance(result.get("policy"), dict):
        raise ValueError("operator policy resolver returned an invalid contract")
    return result


def preferred_intents(document: dict, execution_sha: str,
                      failures: list[dict[str, str]] | None = None) -> list[dict]:
    intents = []
    selected = os.environ.get("PROJECT_ID", "").strip()
    for project in document["projects"]:
        if selected and str(project["id"]) != selected:
            continue
        source = project["source_repository"]
        branch = project["preferred_branch"]
        repository = github(f"repos/{source['full_name']}")
        branch_row = github(f"repos/{source['full_name']}/branches/{branch}")
        if repository["id"] != source["id"] or repository["private"]:
            raise ValueError("configured source identity or visibility changed")
        target_sha = branch_row["commit"]["sha"].lower()
        tree = github(f"repos/{source['full_name']}/git/trees/{target_sha}?recursive=1")
        if tree.get('truncated') or not isinstance(tree.get('tree'), list) or len(tree['tree']) > 200_000:
            raise ValueError('immutable source capability inventory is incomplete')
        blobs = [row for row in tree['tree']
                 if row.get('type') == 'blob' and isinstance(row.get('path'), str)]
        paths = [row['path'] for row in blobs]
        profile_rules = repo_profile_rules()
        candidates = profile_manifest_entries(blobs, project.get('profile', {}), profile_rules)
        manifest_text = {}
        for entry in candidates:
            blob = github(f"repos/{source['full_name']}/git/blobs/{entry['sha']}")
            if blob.get('encoding') != 'base64' or not isinstance(blob.get('content'), str):
                raise ValueError('bounded repository manifest is unavailable')
            manifest_text[entry['path']] = base64.b64decode(blob['content']).decode('utf-8', errors='replace')
        policy_present = '.code-analysis.yml' in paths
        if policy_present and '.code-analysis.yml' not in manifest_text:
            error = 'repository policy exceeds the bounded manifest limit or was unavailable'
            if failures is None:
                raise ValueError(error)
            failures.append({'project_id': str(project['id']), 'error': error})
            continue
        profile_document = from_tree(blobs, manifest_text, project.get('profile', {}),
                                     {'repository_id': source['id'], 'full_name': source['full_name'], 'sha': target_sha})
        repository_profile = repo_profile_identity(profile_document)
        source_capabilities = capability_identity({'schema_version': 'source-capabilities-v1',
            'capabilities': repository_profile['capabilities'],
            'evidence': repository_profile['capability_evidence'],
            'file_count': repository_profile['inventory']['file_count']})
        request_id = str(uuid.uuid4())
        contracts = contract_by_channel()
        capability_names = set(source_capabilities['capabilities'])
        if set(project['enabled_scanners']) - set(contracts):
            raise ValueError('configured scanner is absent from the governed catalog')
        channel_rows = []
        for channel in project['enabled_scanners']:
            contract = contracts[channel]
            is_applicable = applicable(contract, capability_names) and channel not in PR_ONLY_CHANNELS
            quarantine_reason = security_quarantine_reason(contract)
            deferred = channel in project.get('deferred_channels', {})
            selectable = is_applicable and not quarantine_reason and not deferred
            blocker = ('quarantine' if quarantine_reason else 'target_context'
                       if channel in PR_ONLY_CHANNELS else 'deferred' if deferred else
                       None if is_applicable else 'capability')
            channel_rows.append({'id': channel, 'layer': contract['layer'],
                                 'status': ('NOT_AVAILABLE' if quarantine_reason else
                                            'READY' if is_applicable else 'NOT_APPLICABLE'),
                                 'selectable': selectable,
                                 'default_selected': selectable,
                                 'blocker': blocker,
                                 'required_capabilities': contract['capabilities'],
                                 'reason': ('Security quarantine (fail closed): ' + quarantine_reason
                                            if quarantine_reason else None if is_applicable else
                                            'Immutable source does not provide the required capability or target context.'),
                                 'producer_lane': channel,
                                 'evidence_source': ('AI_ADVISORY' if channel == 'coderabbit-ai-advisory'
                                                     else contract.get('evidence_source', 'DETERMINISTIC'))})
        try:
            policy_resolution = resolve_operator_policy({
                'policy_text': manifest_text.get('.code-analysis.yml'),
                'policy_present': policy_present,
                'channels': channel_rows,
                'mandatory_channels': project.get('mandatory_scanners', []),
                'repository_private': repository['private'] is True,
            })
        except ValueError as error:
            if failures is None:
                raise
            failures.append({'project_id': str(project['id']), 'error': safe_diagnostic(error)})
            continue
        channel_rows = policy_resolution['channels']
        channels = sorted(row['id'] for row in channel_rows
                          if row.get('selectable') is True and row.get('default_selected') is True)
        if not channels:
            error = 'resolved repository policy has no usable default scanner channel'
            if failures is None:
                raise ValueError(error)
            failures.append({'project_id': str(project['id']), 'error': error})
            continue
        plan = analysis_plan(channel_rows, repository_profile, channels, repository_profile['digest'],
                             (document.get('scanner_catalog') or {}).get('digest'),
                             policy_resolution['policy'])
        profile_digest = stable_digest(project["profile"])
        scan_identity = build_scan_identity(source["id"], branch, 0, target_sha)
        intent = {
            "schema_version": "analysis-request-v6", "request_id": request_id,
            "execution_repository_id": document["execution_repository"]["id"], "project_id": str(project["id"]),
            "source_repository": source["full_name"], "source_repository_id": source["id"],
            "selection": {"kind": "branch", "ref": branch},
            "resolved_selection": {"repository": source["full_name"], "repository_id": source["id"], "kind": "commit", "ref": target_sha},
            "source_sha": target_sha, "target_sha": target_sha, "pr_context": None, "requested_channels": channels,
            "scan_identity": scan_identity,
            "tooling_sha": document["tooling_sha"], "workflow_definition": document["workflow_definition"], "profile_digest": profile_digest,
            "scanner_catalog": document.get("scanner_catalog"), "repo_profile": repository_profile,
            "analysis_plan": plan, "source_capabilities": source_capabilities,
            "profile_mode": project["profile"]["mode"],
            "analysis_key": {"project_id": str(project["id"]), "source_repository_id": source["id"], "target_sha": target_sha, "scan_identity_key": scan_identity["key"], "tooling_sha": document["tooling_sha"], "workflow_definition_digest": document["workflow_definition"]["digest"], "scanner_catalog_digest": document["scanner_catalog"]["digest"], "repo_profile_digest": repository_profile["digest"], "analysis_plan_digest": plan["digest"], "source_capability_digest": source_capabilities["digest"], "profile_digest": profile_digest},
            "actor_id": 0, "idempotency_key": request_id, "run_again": True,
            "preview_id": str(uuid.uuid4()), "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat().replace("+00:00", "Z"),
            "requested_execution_sha": execution_sha,
        }
        intents.append(intent)
    if selected and not intents and not failures:
        raise ValueError("requested project is not configured")
    return intents


def main() -> None:
    document = json.loads(Path(".github/code-analysis/projects.json").read_text(encoding="utf-8-sig"))
    execution_sha = os.environ["GITHUB_SHA"].lower()
    output = Path(os.environ["RUNNER_TEMP"]) / "preferred-intents.json"
    failures: list[dict[str, str]] = []
    intents = preferred_intents(document, execution_sha, failures)
    output.write_text(json.dumps({'intents': intents, 'failures': failures}, separators=(",", ":")), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
