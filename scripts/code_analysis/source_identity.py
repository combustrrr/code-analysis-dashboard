"""Validate dispatch identity; assemble only artifacts from this workflow attempt."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

from scripts.code_analysis.github_service import api_object, extract_zip, gh, pages
from scripts.code_analysis.hosted import load, target, write
from scripts.code_analysis.hosted_pipeline import assemble
from scripts.code_analysis.process_access import required_executable
from scripts.code_analysis.scan_identity import validate as validate_scan_identity
from scripts.code_analysis.scanner_catalog import (
    applicable,
    contract_by_channel,
)


def verify_repository_policy_source(source_root: Path, policy_source: dict | None) -> None:
    """Bind the resolved scanner policy to the exact checked-out policy bytes."""
    if not policy_source:
        return
    policy_path = source_root / '.code-analysis.yml'
    if policy_source.get('state') == 'absent' and policy_path.exists():
        raise ValueError('Repository scanner policy appeared after immutable planning')
    if policy_source.get('state') == 'valid':
        if not policy_path.is_file():
            raise ValueError('Immutable repository scanner policy is missing from checkout')
        observed = hashlib.sha256(policy_path.read_bytes()).hexdigest()
        if observed != policy_source.get('digest'):
            raise ValueError('Checkout repository scanner policy differs from immutable planning')
from scripts.code_analysis.scanner_catalog import (
    identity as scanner_catalog_identity,
)
from scripts.code_analysis.scanner_catalog import (
    validate_identity as validate_scanner_catalog,
)


def coderabbit_branch_status() -> dict:
    """Return an explicit unknown/not-run status for a non-PR target."""
    return {
        'scanner_family': 'CodeRabbit', 'status': 'NOT_APPLICABLE',
        'reason': 'Branch target; CodeRabbit evidence is available only for an exact-head pull request review.',
        'finding_count': None, 'observation_count': None,
    }


def execution_jobs_with_terminal_conclusions(host: str, run: str, attempt: int,
                                             selected_jobs: list[str], adapter_jobs: dict[str, list[str]],
                                             retries: int = 6, delay_seconds: float = 2) -> list[dict]:
    """Wait for the Actions jobs API to expose terminal producer conclusions."""
    jobs: list[dict] = []
    for index in range(retries):
        jobs = pages(f'repos/{host}/actions/runs/{run}/attempts/{attempt}/jobs', 'jobs')
        relevant: list[dict] = []
        for group in selected_jobs:
            if group in adapter_jobs:
                relevant.extend(j for j in jobs if j.get('name', '').endswith('Portable ' + group))
        if 'codeql' in selected_jobs:
            relevant.extend(j for j in jobs if 'CodeQL (' in j.get('name', ''))
        codeql_ready = 'codeql' not in selected_jobs or any('CodeQL (' in j.get('name', '') for j in jobs)
        if codeql_ready and relevant and all(j.get('conclusion') for j in relevant):
            return jobs
        if index + 1 < retries:
            time.sleep(delay_seconds)
    return jobs


def producer_artifacts_with_consistency_wait(host: str, run: str, retries: int = 4,
                                             delay_seconds: float = 2) -> list[dict]:
    """Merge bounded artifact-list projections while Actions storage converges."""
    artifacts: dict[int, dict] = {}
    for index in range(retries):
        for artifact in pages(f'repos/{host}/actions/runs/{run}/artifacts', 'artifacts'):
            artifacts[artifact['id']] = artifact
        if index + 1 < retries:
            time.sleep(delay_seconds)
    return list(artifacts.values())


def download_artifact_with_retry(host: str, artifact_id: int, retries: int = 4,
                                 delay_seconds: float = 2) -> bytes:
    """Download one producer artifact with bounded retries for transient GitHub failures."""
    path = f"repos/{host}/actions/artifacts/{artifact_id}/zip"
    for attempt in range(retries):
        try:
            archive = gh('api', path, binary=True)
            if not isinstance(archive, bytes):
                raise TypeError('GitHub artifact download did not return bytes')
            return archive
        except RuntimeError as error:
            transient = re.search(r'HTTP (?:429|5\d\d)\b', str(error)) is not None
            if not transient or attempt + 1 >= retries:
                raise
            time.sleep(delay_seconds)
    raise AssertionError('bounded artifact download loop did not return or raise')


def expected_dispatch_id(request_id: str, channels: list[str]) -> str:
    import hashlib
    return request_id[:8]+'-'+hashlib.sha256((request_id+':'+','.join(channels)).encode()).hexdigest()[:16]


def validate_durable_request(row: dict) -> dict:
    from scripts.code_analysis.queue_contract import decode_queue_intent
    host = os.environ['GITHUB_REPOSITORY']
    request_id = os.environ['REQUEST_ID']
    intent = decode_queue_intent(row.get('queue_intent_envelope'))
    if (intent.get('schema_version') != 'analysis-request-v6' or intent.get('request_id') != request_id
            or intent.get('execution_repository_id') != api_object(f'repos/{host}')['id']
            or intent.get('source_sha') != row.get('head_sha') or intent.get('target_sha') != intent.get('source_sha')
            or intent.get('tooling_sha') != os.environ['TOOLING_SHA']
            or intent.get('project_id') != row.get('project_id')
            or intent.get('requested_channels') != row.get('requested_channels')
            or intent.get('profile_digest') != row.get('profile_digest')
            or validate_scan_identity(intent.get('scan_identity')) != row.get('scan_identity')
            or row.get('dispatch_id') != expected_dispatch_id(request_id,row.get('execution_channels') or intent.get('requested_channels',[]))):
        raise ValueError('Producer dispatch does not match the accepted request envelope')
    selection = intent.get('resolved_selection', {})
    pr_context=intent.get('pr_context') or {}
    if selection != {'repository':row.get('source_repository'),'repository_id':pr_context.get('head_repository_id',intent.get('source_repository_id')),'kind':'commit','ref':row.get('head_sha')}:
        raise ValueError('Producer dispatch revision differs from the pinned request')
    return intent


def restore_target_capabilities(row: dict, intent: dict, runtime_capabilities: dict) -> dict:
    """Restore target-only capabilities from the validated canonical v6 identity."""
    capability_names = set(runtime_capabilities['capabilities'])
    selection = intent.get('selection') or {}
    context = intent.get('pr_context')
    if selection.get('kind') == 'pr':
        identity = validate_scan_identity(intent.get('scan_identity'))
        canonical_context = context if isinstance(context, dict) else {}
        number = canonical_context.get('number')
        if (type(number) is not int or number <= 0
                or row.get('kind') != 'pr' or row.get('pr') != number
                or row.get('pr_context') != context
                or identity['pr_number'] != number
                or identity['branch_name'] != canonical_context.get('head_branch')
                or identity['head_sha'] != row.get('head_sha')):
            raise ValueError('PR target context differs from the canonical scan identity')
        capability_names.add('target:pull-request')
        runtime_capabilities['capabilities'] = sorted(capability_names)
        runtime_capabilities['evidence']['target:pull-request'] = [f'pull-request:{number}']
    admitted_capabilities = intent.get('source_capabilities', {}).get('capabilities', [])
    if not set(admitted_capabilities) <= capability_names:
        raise ValueError('Immutable source no longer proves the admitted capabilities')
    contracts = contract_by_channel()
    invalid = [channel for channel in intent.get('requested_channels', [])
               if channel not in contracts or not applicable(contracts[channel], capability_names)]
    if invalid:
        raise ValueError('Requested scanner is not applicable to immutable source: ' + ', '.join(invalid))
    return runtime_capabilities


def verify_admitted_source_revision(git: str, source_root: Path, expected_sha: str) -> None:
    observed = subprocess.check_output(
        [git, '-C', str(source_root), 'rev-parse', 'HEAD'], text=True).strip().lower()
    if observed != expected_sha:
        raise ValueError('Admitted source snapshot differs from the accepted immutable SHA')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--assemble', action='store_true')
    p.add_argument('--validate-only', action='store_true')
    a = p.parse_args()
    row = json.loads(os.environ['TARGET_JSON'])
    intent = validate_durable_request(row)
    if intent.get('admission'):
        from scripts.code_analysis.repository_admission import validate_admission
        admission = validate_admission(intent['admission'])
        if (row.get('source_repository') != admission['repository']
                or intent.get('source_repository_id') != admission['repository_id']):
            raise ValueError('Producer source differs from the active repository admission')
        validated = dict(row)
    else:
        validated = target(row['repository'], row['branch'], row['head_sha'], pr=row.get('pr'),
                           source_repository=row['source_repository'], base_sha=row.get('base_sha'), base_branch=row.get('base_branch'), kind=row.get('kind'))
    git = required_executable('git')
    if intent.get('admission'):
        source_root = Path('.source') if Path('.source').exists() else Path('.')
        verify_admitted_source_revision(git, source_root, row['head_sha'])
    tooling_revision = subprocess.check_output([git, 'rev-parse', 'HEAD'], text=True).strip() if os.environ.get('IS_REUSABLE_ANALYSIS') == 'true' else os.environ['GITHUB_SHA']
    if validated.get('head_sha') != row['head_sha'] or os.environ['TOOLING_SHA'] != tooling_revision:
        raise ValueError('dispatch identity or tooling revision mismatch')
    if Path('.source').exists():
        checkout_sha=subprocess.check_output([git,'-C','.source','rev-parse','HEAD'],text=True).strip()
        if checkout_sha!=row['head_sha']:
            raise ValueError('Source checkout differs from the immutable accepted target SHA')
    approved_catalog = validate_scanner_catalog(intent.get('scanner_catalog'))
    observed_catalog = scanner_catalog_identity(Path.cwd())
    if observed_catalog != approved_catalog:
        raise ValueError('Scanner catalog differs from the immutable accepted identity')
    from scripts.code_analysis.capabilities import detect
    from scripts.code_analysis.repository_admission import service_config_for_intent
    template = json.loads(Path('config/code-analysis/service.json').read_text(encoding='utf-8-sig'))
    projects = json.loads(Path('.github/code-analysis/projects.json').read_text(encoding='utf-8-sig'))
    runtime_config = service_config_for_intent(projects, intent, template)
    runtime_capabilities = detect(Path('.source'), runtime_config['profile']) if Path('.source').exists() else None
    runtime_profile = None
    if Path('.source').exists():
        from scripts.code_analysis.repo_profiler import from_checkout, identity as repo_profile_identity
        admitted_profile = intent.get('repo_profile')
        if not isinstance(admitted_profile, dict):
            raise TypeError('Immutable repository profile is unavailable')
        runtime_profile = repo_profile_identity(from_checkout(
            Path('.source'), runtime_config['profile'], admitted_profile.get('source')))
        if runtime_profile != admitted_profile:
            raise ValueError('Checkout repository profile differs from the immutable pre-scan profile')
        policy_source = ((intent.get('analysis_plan') or {}).get('policy') or {}).get('source')
        verify_repository_policy_source(Path('.source'), policy_source)
    if runtime_capabilities is not None:
        restore_target_capabilities(row, intent, runtime_capabilities)
    if a.validate_only:
        return
    validated.update(request_id=intent['request_id'],requested_selection=intent.get('selection'),
                     pr_context=intent.get('pr_context'),requested_channels=intent.get('requested_channels'),
                     profile_digest=intent.get('profile_digest'),project_id=intent.get('project_id'),
                     scanner_catalog=approved_catalog,repo_profile=intent.get('repo_profile'),
                     analysis_plan=intent.get('analysis_plan'),source_capabilities=intent.get('source_capabilities'),
                     execution_capabilities=runtime_capabilities,
                     source_repository_id=intent.get('source_repository_id'),
                     scan_identity=intent.get('scan_identity'),admission=intent.get('admission'))
    if not a.assemble:
        from scripts.code_analysis.applicability import selection
        jobs, _, languages = selection(runtime_config, Path('.source'), row.get('execution_channels') or row.get('requested_channels'))
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            output.write('jobs=' + json.dumps(jobs) + '\n')
            # An empty language result is meaningful: applicability excludes
            # language-dependent scanners. Never invent Python evidence for a
            # repository with no detected supported language.
            output.write('languages=' + json.dumps(languages) + '\n')
        return
    host, run, attempt = os.environ['GITHUB_REPOSITORY'], os.environ['GITHUB_RUN_ID'], int(os.environ['GITHUB_RUN_ATTEMPT'])
    root = Path('.hosted/artifacts')
    root.mkdir(parents=True, exist_ok=True)
    # A rerun reuses its run ID; only artifacts created after this attempt started qualify.
    producer = api_object(f'repos/{host}/actions/runs/{run}/attempts/{attempt}')
    artifact_bytes = 0
    # Download from R2 (temp-runs prefix isolates ephemeral brokered artifacts)
    bucket = os.environ.get('R2_BUCKET_NAME')
    if bucket:
        endpoint = f"https://{os.environ.get('R2_ACCOUNT_ID')}.r2.cloudflarestorage.com"
        # Since R2 paths are {run}/{attempt}/{artifact_name}/, we sync the attempt prefix to .hosted/artifacts/
        subprocess.run([
            required_executable("aws"), "s3", "sync",
            f"s3://{bucket}/temp-runs/{run}/{attempt}/", 
            str(root),
            "--endpoint-url", endpoint
        ], check=True)
    else:
        for artifact in producer_artifacts_with_consistency_wait(host, run):
            if artifact['expired'] or artifact['name'].startswith('hosted-report-') or artifact['created_at'] < producer['run_started_at']:
                continue
            destination = root / str(artifact['id'])
            artifact_bytes += artifact.get('size_in_bytes', 0)
            extract_zip(download_artifact_with_retry(host, artifact['id']), destination)
    write(root / 'producer-status.json', {'scanner_family': 'Producer', 'run_id': run, 'run_attempt': attempt,
                                        'source_repository': row['source_repository'], 'source_sha': row['head_sha'],
                                        'scan_identity': row['scan_identity']})
    from scripts.code_analysis.applicability import selection
    selected_jobs, excluded, _ = selection(runtime_config, Path('.source'), row.get('execution_channels') or row.get('requested_channels'))
    from scripts.code_analysis.applicability import GROUPS
    from scripts.code_analysis.portable_profile import ADAPTER_JOBS
    JOBS = {key:value for key,value in GROUPS.items() if key in ADAPTER_JOBS}
    execution_jobs = execution_jobs_with_terminal_conclusions(host, run, attempt, selected_jobs, JOBS)
    from scripts.code_analysis.portable_runner import FAMILIES
    for group, channels in JOBS.items():
        matching = [j for j in execution_jobs if j.get('name','').endswith('Portable ' + group)]
        if group in selected_jobs and matching and any(j.get('conclusion') != 'success' for j in matching):
            for channel in channels:
                write(root / 'zz-workflow-execution' / channel / 'execution-status.json', {'scanner_family':FAMILIES[channel], 'status':'FAILED', 'reason':'Portable scanner job failed before usable completion; inspect its exact producer run.'})
    if 'codeql' in selected_jobs:
        codeql_jobs = [j for j in execution_jobs if 'CodeQL (' in j.get('name','')]
        complete = bool(codeql_jobs) and all(j.get('conclusion') == 'success' for j in codeql_jobs)
        write(root / 'codeql-execution/execution-status.json', {'scanner_family':'CodeQL', 'status':'COMPLETED' if complete else 'FAILED', 'reason':'Every selected language job completed.' if complete else 'One or more selected CodeQL language jobs failed or lack completion evidence.'})
    if 'coderabbit-ai-advisory' in excluded:
        write(root / 'coderabbit/coderabbit-status.json', {'scanner_family': 'CodeRabbit', **excluded['coderabbit-ai-advisory']})
    elif not row.get('pr_context'):
        write(root / 'coderabbit/coderabbit-status.json', coderabbit_branch_status())
    policy_digest = (((intent.get('analysis_plan') or {}).get('policy') or {}).get('source') or {}).get('digest')
    report = assemble(
        root, Path('.hosted/output'), validated, host, run, Path('.source'),
        Path('config/code-analysis'), row.get('execution_channels') or row.get('requested_channels'),
        trust_context={
            'pr_number': (intent.get('scan_identity') or {}).get('pr_number') or None,
            'workflow_run_attempt': attempt,
            'tooling_sha': os.environ['TOOLING_SHA'],
            'profile_digest': intent.get('profile_digest'),
            'policy_digest': policy_digest,
        },
    )
    report.update(tooling_sha=os.environ['TOOLING_SHA'], producer_run_attempt=attempt,
                  producer_artifact_bytes=artifact_bytes, source_boundary='isolated-tooling-v1',
                  request_id=intent['request_id'],requested_selection=intent.get('selection'),
                  scan_identity=intent.get('scan_identity'),
                  pr_context=intent.get('pr_context'),requested_channels=intent.get('requested_channels'),
                  execution_channels=row.get('execution_channels') or intent.get('requested_channels'),
                  reused_channels=row.get('reused_channels',[]),profile_digest=intent.get('profile_digest'),
                  admission=intent.get('admission'))
    report.update(scanner_catalog=approved_catalog, repo_profile=intent.get('repo_profile'),
                  analysis_plan=intent.get('analysis_plan'), source_capabilities=intent.get('source_capabilities'),
                  execution_capabilities=runtime_capabilities)
    if intent.get('repo_profile') is not None:
        write(Path('.hosted/output/report/repo_profile.json'), intent['repo_profile'])
    if intent.get('analysis_plan') is not None:
        write(Path('.hosted/output/report/analysis_plan.json'), intent['analysis_plan'])
    for source_path, output_name in (
            (Path('config/code-analysis/tool-attributions.json'), 'tool_attributions.json'),
            (Path('docs/current/portfolio-gap-audit.json'), 'portfolio_gap_audit.json')):
        if source_path.exists():
            write(Path('.hosted/output/report') / output_name,
                  json.loads(source_path.read_text(encoding='utf-8')))
    write(Path('.hosted/output/report/report.json'), report)
    from scripts.code_analysis.threat_report import enrich, markdown
    snapshot = load(Path('.hosted/output/snapshot.json'))
    threat = enrich(snapshot, validated, report)
    write(Path('.hosted/output/report/threat-report.json'), threat)
    Path('.hosted/output/report/threat-report.md').write_text(markdown(threat), encoding='utf-8')
    Path('.hosted/output/report').rename('.hosted/report')


if __name__ == '__main__':
    main()
