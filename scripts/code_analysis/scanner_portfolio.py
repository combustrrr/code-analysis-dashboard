"""Project the reviewed proposal catalog into the browser-safe scanner inventory."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

CATALOG = Path(__file__).parents[2] / 'config' / 'code-analysis' / 'proposal-tool-catalog.json'
CATEGORIZATION_FIELDS = ('engine_type', 'setup_mode', 'target_domain', 'project_scope', 'usage_tier')
TEXT_FIELDS = ('tool_id', 'tool', 'kind', 'channel', 'license_spdx', 'upstream_url',
               'attribution_notice', 'state', 'activation_requirements', 'execution_evidence_id')


def _project(row: dict, schema: dict) -> dict:
    projected = {key: row[key] for key in TEXT_FIELDS if isinstance(row.get(key), str)}
    for key in CATEGORIZATION_FIELDS:
        if row.get(key) not in schema.get(key, []):
            raise ValueError(f"Scanner portfolio {row.get('tool_id', 'entry')} has invalid {key}.")
        projected[key] = row[key]
    projected['project_scope_targets'] = [value for value in row.get('project_scope_targets', [])
                                          if isinstance(value, str)]
    projected['capabilities'] = [value for value in row.get('capabilities', [])
                                 if isinstance(value, str)]
    return projected


@lru_cache(maxsize=1)
def scanner_portfolio() -> dict:
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    proposals = [_project(row, catalog['categorization_schema'])
                 for row in catalog.get('portfolio', [])]
    platform = [_project(row, catalog['categorization_schema'])
                for row in catalog.get('platform_tools', [])]
    tools = proposals + platform
    identities = [row.get('tool_id') for row in tools]
    if len(proposals) != 158 or len(identities) != len(set(identities)):
        raise ValueError('Scanner portfolio must retain 158 unique proposals and unique platform tools.')
    return {
        'schema_version': 'scanner-portfolio-v1',
        'catalog_version': catalog['catalog_version'],
        'proposal_count': len(proposals),
        'platform_count': len(platform),
        'tools': tools,
    }
