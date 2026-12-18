"""Trusted scanner selection from explicit configuration and the checked-out tree."""
from pathlib import Path


def discover_capabilities(source: Path, profile: dict | None = None) -> dict:
    """Discover safe, repository-relative inputs for generic portable scanners."""
    from scripts.code_analysis.capabilities import detect
    return detect(source, profile)

# A shared producer must be enabled or deferred as a unit: partial disabling must
# never silently discard observations produced by another channel in that job.
GROUPS = {
    'sonarqube-cloud': ['sonarqube-cloud'], 'python-ruff': ['ruff'],
    'python-bandit': ['bandit'], 'python-types': ['pyright'],
    'typescript-quality': ['eslint', 'typescript'], 'codeql': ['codeql'],
    'semgrep': ['semgrep'], 'snyk': ['snyk'], 'osv-scanner': ['osv'],
    'gitleaks': ['gitleaks'], 'trivy': ['trivy'], 'hadolint': ['hadolint'],
    'checkov': ['checkov'],
    'shipping-image-security': ['shipping-image-cves', 'sbom-license-provenance'],
    'github-secret-protection-posture': ['github-secret-protection-posture'],
    'github-actions-security': ['github-actions-security'],
    'openssf-scorecard': ['openssf-scorecard'], 'complexity': ['radon', 'xenon'],
    'dead-code': ['vulture'], 'test-coverage': ['coverage'],
    'schemathesis-fuzz': ['schemathesis'], 'atheris-state-machine': ['atheris'],
    'coderabbit': ['coderabbit-ai-advisory'],
    'owasp-js': ['owasp-js'],
    'owasp-iac-secrets': ['owasp-iac-secrets'],
}
PORTABLE_JOBS = {'semgrep', 'gitleaks', 'trivy', 'checkov', 'openssf-scorecard', 'coderabbit'}
VENDOR_JOBS = {'github-secret-protection-posture', 'snyk', 'sonarqube-cloud'}

PYTHON_JOBS = {'python-ruff', 'python-bandit', 'python-types', 'complexity',
               'dead-code', 'test-coverage', 'schemathesis-fuzz', 'atheris-state-machine'}
GENERATED_JOBS = PORTABLE_JOBS | VENDOR_JOBS | PYTHON_JOBS | {
    'codeql', 'osv-scanner', 'typescript-quality', 'github-actions-security',
    'owasp-js', 'owasp-iac-secrets'}


def selection(config: dict, source: Path, requested_channels: list[str] | None = None) -> tuple[list[str], dict, list[str]]:
    from scripts.code_analysis.extensions import registry
    extensions = registry(config)
    extension_channels = {row['channel'] for row in extensions}
    builtins = {channel for channels in GROUPS.values() for channel in channels}
    known = builtins | extension_channels
    enabled = set(config.get('enabled_scanners', known))
    deferred = config.get('deferred_channels', {})
    if (enabled & set(deferred) or (enabled & builtins) | set(deferred) != builtins
            or enabled - known or set(deferred) - builtins
            or any(not isinstance(reason, str) or not reason.strip() for reason in deferred.values())):
        raise ValueError('Every known scanner must be enabled or explicitly deferred with a reason')
    requested = set(requested_channels) if requested_channels is not None else enabled
    if not requested or requested - enabled:
        raise ValueError('Requested scanner channels must be enabled by the trusted project profile')
    for channels in GROUPS.values():
        if requested.intersection(channels) and not set(channels).issubset(requested):
            raise ValueError('Channels sharing a producer must be selected together')
    profile = config['profile']
    capabilities = discover_capabilities(source, profile)
    capability_names = set(capabilities['capabilities'])
    from scripts.code_analysis.scanner_catalog import applicable, contract_by_channel, security_quarantine_reason
    contracts = contract_by_channel()
    def present(relative: str) -> bool:
        path = (source / relative).resolve()
        if not path.is_relative_to(source.resolve()):
            raise ValueError('Profile path escapes selected source')
        return path.exists()
    portable = profile.get('mode') in {'portable', 'code-analysis-dashboard'}
    if portable:
        from scripts.code_analysis.portable_profile import readiness
        supported = readiness(profile)
        supported -= {'github-actions-security', 'owasp-js', 'owasp-iac-secrets'}
        supported.add('owasp-iac-secrets')
        if profile.get('javascript_root') and present(profile['javascript_root']):
            supported.add('owasp-js')
        if present('.github/workflows'):
            supported.add('github-actions-security')
        if capabilities['dependency_manifests']:
            supported.add('osv')
        languages = (['python'] if profile.get('python_root') and present(profile['python_root']) else []) + (['javascript-typescript'] if profile.get('javascript_root') and present(profile['javascript_root']) else [])
        absent = {job: 'Requires a reviewed source path, command adapter or vendor configuration.' for job, channels in GROUPS.items() if not all(c in supported for c in channels) or job not in GENERATED_JOBS}
        absent['shipping-image-security'] = 'The reviewed profile defines no shipping-image build recipe for this revision.'
        absent['hadolint'] = ('The reviewed profile defines no product Dockerfile to lint; discovered Dockerfiles are not declared shipping artifacts.'
                              if capabilities['dockerfiles'] else 'The selected revision contains no product Dockerfile to lint.')
        for job in PYTHON_JOBS:
            if job not in absent and 'python' not in languages:
                absent[job] = 'Configured Python source path is absent at this revision.'
        if not languages: absent['codeql'] = 'No configured supported language source at this revision.'
    else:
        python = present(profile['python_root'])
        javascript = present(profile['javascript_root'])
        languages = (['python'] if python else []) + (['javascript-typescript'] if javascript else [])
        absent = {}
        for job in PYTHON_JOBS:
            if not python:
                absent[job] = 'Selected source has no configured Python project: ' + profile['python_root']
        if not javascript:
            absent['typescript-quality'] = 'Selected source has no configured JavaScript project: ' + profile['javascript_root']
            absent['owasp-js'] = 'Selected source has no configured JavaScript project: ' + profile['javascript_root']
        if not languages:
            absent['codeql'] = 'Selected source has neither configured language project'
            absent['sonarqube-cloud'] = 'Selected source has neither configured language project'
            absent['snyk'] = 'Selected source has neither configured language project'
        if not present(profile['python_root'] + '/Dockerfile') or not present(profile['javascript_root'] + '/Dockerfile'):
            absent['shipping-image-security'] = 'Selected source lacks the configured pair of shipping Dockerfiles'
        if not present(profile['python_root'] + '/Dockerfile') and not present(profile['javascript_root'] + '/Dockerfile'):
            absent['hadolint'] = 'Selected source has no configured shipping Dockerfiles to lint'
        manifests = [profile['python_requirements'], profile.get('python_development_requirements'),
                     profile['javascript_root'] + '/package-lock.json']
        if not any(present(path) for path in manifests if path):
            absent['osv-scanner'] = 'Selected source has none of the configured dependency manifests'
    for job, channels in GROUPS.items():
        governed = [contracts.get(channel) for channel in channels]
        if governed and all(contract is not None for contract in governed):
            quarantined = [reason for contract in governed
                           if contract is not None
                           and (reason := security_quarantine_reason(contract))]
            if quarantined:
                absent[job] = 'Security quarantine (fail closed): ' + '; '.join(sorted(set(quarantined)))
                continue
            missing = sorted({capability for contract in governed if contract is not None
                              and contract['layer'] == 'extension'
                              for capability in contract['capabilities'] if capability not in capability_names})
            if missing:
                absent[job] = 'Requires immutable source capabilities: ' + ', '.join(missing)
    jobs, excluded = [], {}
    for job, channels in GROUPS.items():
        active = enabled.intersection(channels)
        if active and len(active) != len(channels):
            raise ValueError('Channels sharing producer ' + job + ' must be enabled or deferred together')
        selected = requested.intersection(channels)
        if selected and job not in absent:
            jobs.append(job)
        else:
            for channel in channels:
                if channel not in requested and channel in enabled:
                    excluded[channel] = {'status':'NOT_SELECTED','reason':'Not selected for this request'}
                else:
                    reason = absent.get(job) if active else deferred[channel]
                    excluded[channel] = {
                        'status': ('NOT_AVAILABLE'
                                   if active and isinstance(reason, str)
                                   and reason.startswith('Security quarantine (fail closed):')
                                   else 'NOT_APPLICABLE' if active else 'DEFERRED'),
                        'reason': reason,
                    }
    workflow_directory = source / '.github/workflows'
    if ('github-actions-security' in requested and
            (not present('.github/workflows') or not any(
                p.is_file() and p.suffix in {'.yml', '.yaml'} for p in workflow_directory.iterdir()))):
        excluded['github-actions-security'] = {
            'status': 'NOT_APPLICABLE', 'reason': 'Selected source contains no GitHub Actions workflow definitions'}
    for extension in extensions:
        contract = contracts.get(extension['channel'])
        is_applicable = contract is not None and applicable(contract, capability_names)
        if extension['channel'] not in enabled:
            excluded[extension['channel']] = {
                'status': 'DEFERRED', 'reason': 'Not enabled by the trusted project profile'}
        elif extension.get('deferred_reason'):
            excluded[extension['channel']] = {'status': 'DEFERRED', 'reason': extension['deferred_reason']}
        elif not is_applicable:
            required = ', '.join(contract['capabilities']) if contract else 'registered catalog contract'
            excluded[extension['channel']] = {
                'status': 'NOT_APPLICABLE',
                'reason': 'Immutable source does not provide required capabilities: ' + required,
            }
        elif extension['channel'] not in requested:
            excluded[extension['channel']] = {'status':'NOT_SELECTED','reason':'Not selected for this request'}
        else:
            jobs.append(extension['channel'])
    return jobs, excluded, languages


def apply(snapshot: dict, exclusions: dict) -> None:
    for channel in snapshot['analysis_channels']:
        if channel['channel'] in exclusions:
            if channel['observation_count']:
                raise ValueError('Excluded scanner unexpectedly produced observations')
            channel.update(exclusions[channel['channel']], findings=None)
            if channel['status'] == 'NOT_SELECTED':
                channel.update(observation_count=0,observation_ids=[],artifact_files=[],reason='Not selected for this request')
