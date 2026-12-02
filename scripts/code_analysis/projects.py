"""Versioned, repository-owned application projects and publication boundaries."""
from __future__ import annotations

import copy
import re

from scripts.code_analysis.executable_surface import (
    validate as validate_workflow_definition,
)
from scripts.code_analysis.scanner_catalog import (
    validate_identity as validate_scanner_catalog,
)

SCHEMA = 'analysis-projects-v1'
PROTECTED_SOURCE = 'arydestroyer/kavach-agenticsoc'
READ_ONLY_IDS = {1267340546, 1278177697}
READ_ONLY_NAMES = {PROTECTED_SOURCE, 'combustrrr/agentic-kibana'}
NAME = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')
SHA = re.compile(r'^[a-f0-9]{40}$')


def repository(value: object) -> dict:
    if (not isinstance(value, dict) or type(value.get('id')) is not int or value['id'] <= 0
            or not NAME.fullmatch(value.get('full_name', '')) or value.get('private') is not False):
        raise ValueError('A verified public GitHub repository with a numeric ID is required')
    return {key: value[key] for key in ('id', 'full_name', 'private')}


def validate(document: dict) -> dict:
    result = copy.deepcopy(document)
    if result.get('schema_version') != SCHEMA:
        raise ValueError('Unsupported project configuration version')
    execution = repository(result.get('execution_repository'))
    if execution['full_name'].lower() in READ_ONLY_NAMES or execution['id'] in READ_ONLY_IDS:
        raise ValueError('Protected upstream cannot be an execution or publication repository')
    if not SHA.fullmatch(result.get('tooling_sha', '')):
        raise ValueError('Shared tooling must use an immutable revision')
    result['workflow_definition'] = validate_workflow_definition(result.get('workflow_definition'))
    catalog_identity = None
    if result.get('scanner_catalog') is not None:
        catalog_identity = validate_scanner_catalog(result['scanner_catalog'])
        result['scanner_catalog'] = catalog_identity
    projects = result.get('projects')
    if not isinstance(projects, list) or not projects:
        raise ValueError('At least one project is required')
    seen = set()
    shared_scanners = None
    for project in projects:
        source = repository(project.get('source_repository'))
        identity = str(source['id'])
        if project.get('id') != identity or identity in seen:
            raise ValueError('Project identity must be its unique source repository ID')
        seen.add(identity)
        relation = project.get('relationship')
        if relation not in ('connected', 'observer'):
            raise ValueError('Unknown source relationship')
        same = source['id'] == execution['id']
        if same != (relation == 'connected'):
            raise ValueError('Connected sources must be the execution repository; observers must be separate')
        if source['full_name'].lower() == PROTECTED_SOURCE and relation != 'observer':
            raise ValueError('Protected upstream is read-only')
        if not isinstance(project.get('preferred_branch'), str) or not project['preferred_branch'].strip():
            raise ValueError('Preferred branch is required')
        if not isinstance(project.get('profile'), dict) or not project['profile']:
            raise ValueError('An explicit repository profile is required')
        if not isinstance(project.get('enabled_scanners'), list) or not all(isinstance(x, str) for x in project['enabled_scanners']):
            raise ValueError('Explicit scanner selection is required')
        scanners = project['enabled_scanners']
        if len(scanners) != len(set(scanners)):
            raise ValueError('Scanner catalog cannot contain duplicates')
        if shared_scanners is None:
            shared_scanners = set(scanners)
        elif set(scanners) != shared_scanners:
            raise ValueError('Every project must use the same service-wide scanner catalog')
        if 'fast_scanners' in project:
            raise ValueError('Fast analysis must derive every available enabled scanner')
        if not isinstance(project.get('deferred_channels', {}), dict):
            raise TypeError('Invalid scanner deferrals')
        if project.get('deferred_channels'):
            raise ValueError('Project-specific scanner deferrals are prohibited; use revision evidence for applicability')
        if project.get('native_feedback_enabled', False) is not False:
            raise ValueError('Native feedback must remain disabled for every configured project')
        project['native_feedback_enabled'] = False
        if set(project['enabled_scanners']) & set(project.get('deferred_channels', {})):
            raise ValueError('A scanner cannot be enabled and deferred')
        if any(not isinstance(x, str) or not x.strip() for x in project.get('deferred_channels', {}).values()):
            raise ValueError('Every deferral requires a reason')
        if project['profile'].get('mode') in {'portable', 'code-analysis-dashboard'}:
            from scripts.code_analysis.portable_profile import (
                validate as validate_profile,
            )
            validate_profile(project['profile'])
        project['source_repository'] = source
    if catalog_identity is not None and shared_scanners != set(
            catalog_identity['baseline_channels'] + catalog_identity['extension_channels']):
        raise ValueError('Configured scanners must match the immutable catalog identity')
    result['execution_repository'] = execution
    result.pop('max_parallel_analyses', None)
    return result


def service_config(document: dict, project_id: str, template: dict) -> dict:
    document = validate(document)
    project = next((p for p in document['projects'] if str(p['id']) == str(project_id)), None)
    if project is None:
        raise ValueError('Unknown project')
    execution = document['execution_repository']['full_name']
    return {**copy.deepcopy(template), **copy.deepcopy(project),
            'source_repository': project['source_repository']['full_name'],
            'source_repository_id': project['source_repository']['id'],
            'execution_repository_id': document['execution_repository']['id'],
            'project_id': project_id, 'analysis_repository': execution,
            'publishing_repository': execution,
            'state_release': f'analysis-state-{project_id}',
            'report_release': f'analysis-current-{project_id}'}


def native_feedback_allowed(document: dict, project_id: str, report: dict) -> bool:
    validate(document)
    return False
