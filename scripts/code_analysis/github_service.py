"""GitHub-only discovery, exact-run collection, and current report publication.

Uses the job's scoped GH_TOKEN. Source code is never executed by this controller.
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Literal, cast, overload
from urllib.parse import urlsplit

from scripts.code_analysis.hosted import accept, analysis_key, load, target
from scripts.code_analysis.network_access import open_url

GH_TIMEOUT_SECONDS = 120


def _storage_repository(config: dict) -> str | None:
    repository = config.get('analysis_repository') or config.get('publishing_repository')
    return repository.lower() if isinstance(repository, str) and re.fullmatch(r'[\w.-]+/[\w.-]+', repository) else None


def storage_path(config: dict, kind: str, key: str) -> str:
    """Return the only supported repository-qualified storage path."""
    repository = _storage_repository(config)
    if repository is None:
        raise ValueError('analysis repository identity is required for storage access')
    return f'/api/{kind}/repositories/{repository}/' + key


def hosted_report_artifact(row: dict, run_id: int | str, attempt: int | str) -> str:
    scan_key = (row.get('scan_identity') or {}).get('key')
    if not isinstance(scan_key, str) or not re.fullmatch(r'[0-9a-f]{64}', scan_key):
        raise ValueError('canonical scan identity is required for hosted report artifacts')
    return f'hosted-report-{scan_key}-{run_id}-{attempt}'


def read_storage(config: dict, kind: str, key: str) -> bytes:
    return cf_api(config, storage_path(config, kind, key))


def object_payload(value: object, context: str) -> dict[str, Any]:
    """Validate an external JSON object before its fields are consumed."""
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise TypeError(f'{context} must be a JSON object')
    return cast(dict[str, Any], value)


@overload
def gh(*args: str, payload: object | None = None, binary: Literal[True]) -> bytes: ...


@overload
def gh(*args: str, payload: object | None = None, binary: Literal[False] = False) -> object | None: ...


def gh(*args: str, payload: object | None = None, binary: bool = False) -> object | bytes | None:
    command = ['gh', *args]
    if payload is not None:
        command += ['--input', '-']
    try:
        # Command begins with the fixed GitHub CLI and receives arguments as a list, never a shell string.
        result = subprocess.run(command, input=json.dumps(payload).encode() if payload is not None else None,
                                capture_output=True, check=False,
                                timeout=GH_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as exc:
        # A hung GitHub request must not leave publication or queue state ambiguous.
        raise RuntimeError(
            f"GitHub request timed out after {GH_TIMEOUT_SECONDS}s: {' '.join(args[:2])}"
        ) from exc
    if result.returncode:
        # Never echo authenticated commands, environment, or arbitrary response bodies.
        detail = result.stderr.decode(errors='replace').replace('\n', ' ')[:300]
        raise RuntimeError(f"GitHub request failed ({result.returncode}): {' '.join(args[:2])}: {detail}")
    if binary:
        return result.stdout
    return cast(object, json.loads(result.stdout)) if result.stdout.strip() else None


def api(path: str, payload: object | None = None, method: str | None = None) -> object | None:
    args = ['api', path, '-H', 'X-GitHub-Api-Version: 2022-11-28']
    if method:
        args += ['--method', method]
    return gh(*args, payload=payload)


def api_object(path: str, payload: object | None = None, method: str | None = None) -> dict[str, Any]:
    if method is not None:
        response = api(path, payload, method)
    elif payload is not None:
        response = api(path, payload)
    else:
        response = api(path)
    return object_payload(response, f'GitHub response for {path}')


def pages(path: str, field: str | None = None) -> list[dict[str, Any]]:
    all_rows: list[dict[str, Any]] = []
    for page in range(1, 1001):
        result = api(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        rows = object_payload(result, f'GitHub listing for {path}').get(field) if field else result
        if not isinstance(rows, list):
            raise TypeError('incomplete GitHub listing')
        all_rows.extend(object_payload(row, f'GitHub listing row for {path}') for row in rows)
        if len(rows) < 100:
            return all_rows
    raise ValueError('GitHub listing exceeds bounded pagination; retain previous inventory')


def discover(config: dict) -> list[dict]:
    repo = config['source_repository']
    branches = pages(f'repos/{repo}/branches')
    prs = pages(f'repos/{repo}/pulls?state=open')
    result = [target(repo, b['name'], b['commit']['sha']) for b in branches]
    for p in prs:
        if p['head'].get('repo') is None:
            raise ValueError(f"PR {p['number']} source repository unavailable; retain previous inventory")
        result.append(target(repo, p['head']['ref'], p['head']['sha'], pr=p['number'],
                             source_repository=p['head']['repo']['full_name'],
                             base_sha=p['base']['sha'], base_branch=p['base']['ref']))
    return sorted(result, key=lambda r: (0 if r['kind'] == 'branch' and r['branch'] == config['preferred_branch']
                                         else 1 if r['pr'] else 2, r['label']))



import urllib.error
import urllib.request


def cf_api(config: dict, path: str, method: str = 'GET', data: bytes | None = None, content_type: str = 'application/json') -> bytes:
    endpoint = config.get('launch_endpoint')
    if not endpoint:
        raise ValueError("launch_endpoint is required to store state in Cloudflare")
    endpoint_host = urlsplit(endpoint).hostname or ""
    url = endpoint.rstrip('/') + path
    token = os.environ.get('WORKER_API_TOKEN', '')
    headers = {'Authorization': f'Bearer {token}', 'User-Agent': 'code-analysis-dashboard-reconciler/1', 'Accept': 'application/json'}
    if data is not None:
        headers['Content-Type'] = content_type
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with open_url(req, timeout=30, allowed_hosts={endpoint_host}) as res:
            return res.read()
    except urllib.error.HTTPError as e:
        if e.code == 404 and method == 'GET':
            return b'{}'
        raise RuntimeError(f"Cloudflare API error {e.code}: {e.read().decode('utf-8', 'replace')}")



def request_refresh(state: dict, selected: str) -> None:
    matches = [row for row in state['targets'] if row['id'] == selected or row['label'] == selected
               or (row['kind'] == 'pr' and f"PR #{row['pr']}" == selected)]
    if len(matches) != 1:
        raise ValueError('Manual refresh requires one active target ID, branch name, or PR #number')
    row = matches[0]
    row.update(status='queued', manual_refresh=True)
    for field in ('request_id', 'scan_run_id'):
        row.pop(field, None)


def inventory(config: dict, state: dict) -> list[dict]:
    rows = discover(config)
    selected = state.get('manual_target')
    if selected and not any(r['id'] == selected['id'] for r in rows):
        rows.append(selected)
    return rows


def resolve_selection(config: dict, selected: str, rows: list[dict]) -> dict:
    """Resolve explicit source input through GitHub; never interpret it as shell code."""
    repo = config['source_repository']
    prefix = f'https://github.com/{repo}/'
    value = selected.strip()
    if value.startswith('{'):
        try:
            selection = json.loads(value)
        except (ValueError, TypeError) as exc:
            # GitHub workflow_dispatch can strip JSON quotes from nested form
            # inputs. Accept only the fixed, non-shell grammar we emit.
            loose = re.fullmatch(r'\{repository:([^,}]+),kind:(branch|pr|commit),ref:([^}]+)\}', value)
            if not loose:
                raise ValueError('Invalid structured analysis selection') from exc
            selection = {'repository': loose.group(1), 'kind': loose.group(2), 'ref': loose.group(3)}
        if (not isinstance(selection, dict) or not isinstance(selection.get('repository'),str)
                or selection.get('kind') not in {'branch', 'pr', 'commit'}
                or not isinstance(selection.get('ref'), str)):
            raise ValueError('Analysis selection must identify the configured source repository')
        kind, ref = selection['kind'], selection['ref']
        if selection['repository'] != repo and kind != 'commit':
            raise ValueError('Only a pinned commit may check out an approved fork repository')
        if kind == 'branch':
            matches = [r for r in rows if r['kind'] == 'branch' and r['branch'] == ref]
            if len(matches) != 1:
                raise ValueError('Selected branch is no longer active')
            return matches[0]
        if kind == 'pr':
            if not re.fullmatch(r'[1-9][0-9]*', ref):
                raise ValueError('Invalid PR number')
            rows = [r for r in rows if r['kind'] == 'pr']
            value = 'PR #' + ref
        else:
            if not re.fullmatch(r'[0-9a-fA-F]{40}', ref):
                raise ValueError('Full commit SHA required')
            # Bypass branch labels that happen to look like commit SHAs.
            checkout_repository=selection['repository']
            if checkout_repository != repo and (not isinstance(selection.get('repository_id'),int) or api_object(f'repos/{checkout_repository}')['id'] != selection['repository_id']):
                raise ValueError('Selected fork identity changed')
            sha = api_object(f'repos/{checkout_repository}/commits/{ref}')['sha']
            return target(repo, 'Selected commit', sha, source_repository=checkout_repository, kind='commit')
    if value.startswith(prefix):
        value = value[len(prefix):].split('#', 1)[0].rstrip('/')
        if value.startswith('commit/'):
            value = value[7:]
        elif value.startswith('tree/'):
            from urllib.parse import unquote
            value = unquote(value[5:])
        elif value.startswith('pull/'):
            value = 'PR #' + value[5:].split('/')[0]
    matches = [r for r in rows if value in (r['id'], r['label'])
               or (r.get('pr') and value == f"PR #{r['pr']}")]
    if len(matches) == 1:
        return matches[0]
    if re.fullmatch(r'PR #?[1-9][0-9]*', value, re.IGNORECASE):
        number_match = re.search(r'[0-9]+', value)
        if number_match is None:
            raise ValueError('Invalid PR number')
        number = int(number_match[0])
        p = api_object(f'repos/{repo}/pulls/{number}')
        return target(repo, p['head']['ref'], p['head']['sha'], pr=number,
                      source_repository=p['head']['repo']['full_name'],
                      base_sha=p['base']['sha'], base_branch=p['base']['ref'])
    if re.fullmatch(r'[0-9a-fA-F]{40}', value):
        sha = api_object(f'repos/{repo}/commits/{value}')['sha']
        row = target(repo, 'Selected commit', sha, kind='commit')
        return row
    raise ValueError('Select an active branch, PR #number, full 40-character commit SHA, or matching upstream GitHub URL')


def extract_zip(data: bytes, destination: Path) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        total = 0
        for member in archive.infolist():
            path = destination / member.filename
            total += member.file_size
            if total > 900_000_000 or not path.resolve().is_relative_to(destination.resolve()) or '\\' in member.filename:
                raise ValueError('unsafe or oversized report archive')
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('symlink in report archive')
        archive.extractall(destination)


def validate_bundle(destination: Path, report: dict) -> None:
    findings = load(destination / 'findings.json')
    if not isinstance(findings, list) or len(findings) != report.get('finding_count'):
        raise ValueError('hosted finding count does not reconcile')
    identifiers = [f['id'] for f in findings]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError('duplicate hosted finding identity')
    details = [row for path in (destination / 'details').glob('*.json') for row in load(path)]
    if len(details) != len(findings) or {r['id'] for r in details} != set(identifiers):
        raise ValueError('hosted detail pages do not reconcile')
    origins = {o['observation_id'] for row in details for o in row['origins']}
    channel_origins = [oid for c in report['channels'] for oid in c['observation_ids']]
    if (len(channel_origins) != report['observation_count'] or len(set(channel_origins)) != len(channel_origins)
            or set(channel_origins) != origins):
        raise ValueError('hosted observation provenance does not reconcile')


def collect(config: dict, row: dict, destination: Path) -> dict:
    host, run_id = config['analysis_repository'], row['scan_run_id']
    run = api_object(f'repos/{host}/actions/runs/{run_id}')
    current_coordinator = (str(config.get('active_coordinator_run_id', '')) == str(run_id)
                           and run['status'] == 'in_progress')
    if (run['path'] != config.get('source_workflow', '.github/workflows/11-source-analysis.yml')
            or run['head_sha'] != row.get('execution_sha', row['tooling_sha'])
            or (run['status'] != 'completed' and not current_coordinator)):
        raise ValueError('producer workflow identity mismatch')
    artifacts = pages(f'repos/{host}/actions/runs/{run_id}/artifacts', 'artifacts')
    expected = hosted_report_artifact(row, run_id, row['run_attempt'])
    candidates = [a for a in artifacts if a.get('name') == expected and not a.get('expired')]
    if len(candidates) != 1:
        # Keep the diagnostic actionable without logging artifact contents or
        # credentials.  This distinguishes naming/attempt drift from expiry.
        matching = [a for a in artifacts if a.get('name') == expected]
        state = 'expired' if matching and all(a.get('expired') for a in matching) else 'missing'
        raise ValueError(f'exact producer report missing or expired ({state}): expected={expected}; '
                         f'available={len(artifacts)}; matching={len(matching)}')
    archive = gh('api', f"repos/{host}/actions/artifacts/{candidates[0]['id']}/zip", binary=True)
    extract_zip(archive, destination)
    report = load(destination / 'report.json')
    if report.get('source_boundary') != 'isolated-tooling-v1':
        raise ValueError('producer predates the isolated source/tooling boundary; rescan required')
    if any('.analysis-tooling' in str(f.get('file', '')).replace('\\', '/').split('/')
           for f in load(destination / 'findings.json')):
        raise ValueError('mixed source evidence: scanner traversed the trusted tooling checkout')
    validate_bundle(destination, report)
    if (report.get('schema_version') == 'hosted-report-v1' and report.get('target', {}).get('kind') in {'branch', 'commit'}
            and row['kind'] in {'branch', 'commit'} and report.get('tooling_sha') == row['tooling_sha']
            and analysis_key(report['target'], row['tooling_sha'], config) == row['analysis_key']):
        report['target'] = {k: row.get(k) for k in ('id', 'repository', 'source_repository', 'kind', 'branch',
                                                 'pr', 'head_sha', 'base_sha', 'base_branch', 'label')}
        # Keep the producer envelope on disk immutable so aliases share the same
        # content-addressed asset. Only this validation view uses the target alias.
    if report.get('schema_version') != 'hosted-report-v1' or not accept(row, report):
        raise ValueError('report target/revision mismatch')
    if report.get('tooling_sha') != row['tooling_sha'] or report.get('producer_run_attempt') != row['run_attempt']:
        raise ValueError('report producer attempt mismatch')
    if {str(r['id']) for r in report['producer_runs']} != {str(run_id)}:
        raise ValueError('mixed producer runs')
    # Annotation collection happens only after the producer identity above is
    # validated. A caller/browser cannot select a different run or attempt.
    from scripts.code_analysis.workflow_annotations import apply as apply_annotations
    from scripts.code_analysis.workflow_annotations import (
        collect as collect_annotations,
    )
    profile_digest = row.get('profile_digest')
    if not isinstance(profile_digest, str) or not re.fullmatch(r'[0-9a-f]{64}', profile_digest):
        raise ValueError('hosted report profile digest is missing')
    report_target = object_payload(report.get('target'), 'hosted report target')
    source_repository = report_target.get('source_repository')
    if not isinstance(source_repository, str):
        raise TypeError('hosted report source repository is missing')
    envelope = collect_annotations(
        execution_repository=host, source_repository=source_repository,
        source_sha=report['analyzed_sha'], workflow=run['path'], run_id=int(run_id),
        run_attempt=int(row['run_attempt']), tooling_sha=report['tooling_sha'],
        profile_digest=profile_digest,
    )
    report = apply_annotations(destination, envelope)
    return report
