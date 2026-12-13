"""Strict Phase 3C admission identity helpers for credentialless producers."""
from __future__ import annotations

import copy
import hashlib
import json
import re

HEX64 = re.compile(r'^[0-9a-f]{64}$')


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def validate_admission(value: object, *, active: bool = True) -> dict:
    if not isinstance(value, dict):
        raise ValueError('Repository admission is unavailable')
    row = copy.deepcopy(value)
    if (row.get('schema_version') != 'repository-admission-v1'
            or row.get('status') not in {'active', 'revoked'}
            or active and row.get('status') != 'active'
            or type(row.get('installation_id')) is not int or row['installation_id'] <= 0
            or type(row.get('repository_id')) is not int or row['repository_id'] <= 0
            or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', str(row.get('repository', '')))
            or not HEX64.fullmatch(str(row.get('scope_key', '')))
            or not HEX64.fullmatch(str(row.get('digest', '')))
            or row.get('tenant_id') != f"ghapp-{row['installation_id']}-{row['repository_id']}"
            or type(row.get('generation')) is not int or row['generation'] <= 0):
        raise ValueError('Repository admission identity is invalid')
    expected_scope = _digest([row['installation_id'], row['repository_id']])
    supplied = row.pop('digest')
    if value['scope_key'] != expected_scope or supplied != _digest(row):
        raise ValueError('Repository admission digest is invalid')
    return copy.deepcopy(value)


def project_for_intent(document: dict, intent: dict) -> dict | None:
    admission = intent.get('admission')
    if admission is None:
        return None
    admission = validate_admission(admission)
    if (intent.get('source_repository_id') != admission['repository_id']
            or intent.get('source_repository') != admission['repository']
            or str(intent.get('project_id')) != str(admission['repository_id'])
            or intent.get('analysis_key', {}).get('admission_digest') != admission['digest']):
        raise ValueError('Repository admission differs from the analysis request')
    template = document['projects'][0]
    return {
        'id': str(admission['repository_id']),
        'source_repository': {
            'id': admission['repository_id'],
            'full_name': admission['repository'],
            'private': bool(admission.get('repository_private')),
        },
        'relationship': 'observer',
        'preferred_branch': admission['default_branch'],
        'native_feedback_enabled': False,
        'profile': {'mode': 'code-analysis-dashboard'},
        'enabled_scanners': list(template['enabled_scanners']),
        'deferred_channels': {},
        'report_budget_bytes': int(template.get('report_budget_bytes', 900_000_000)),
        'admission': admission,
    }


def projects_for_intent(document: dict, intent: dict) -> list[dict]:
    project = project_for_intent(document, intent)
    return list(document['projects']) if project is None else [project]


def service_config_for_intent(document: dict, intent: dict, template: dict) -> dict:
    project = project_for_intent(document, intent)
    if project is None:
        from scripts.code_analysis.projects import service_config
        return service_config(document, str(intent['project_id']), template)
    project_id = str(project['id'])
    execution = document['execution_repository']['full_name']
    return {**copy.deepcopy(template), **copy.deepcopy(project),
            'source_repository': project['source_repository']['full_name'],
            'source_repository_id': project['source_repository']['id'],
            'execution_repository_id': document['execution_repository']['id'],
            'project_id': project_id, 'analysis_repository': execution,
            'publishing_repository': execution,
            'state_release': f'analysis-state-{project_id}',
            'report_release': f'analysis-scans/{project_id}/index'}
