"""Build compact, immutable documents for project workspace loading boundaries."""
from __future__ import annotations

import re
from collections import Counter

from scripts.code_analysis.finding_trust import effective_state, evaluation_time, trust_for_read
from scripts.code_analysis.scanner_portfolio import scanner_portfolio

FINDINGS_PAGE_SIZE = 500


def locator_bucket(finding_id: str) -> str:
    tail = str(finding_id).rsplit(':', 1)[-1].lower()
    match = re.match(r'[0-9a-f]', tail)
    return match.group(0) if match else 'other'


def build_workspace_documents(report: dict, findings: list[dict]) -> dict[str, object]:
    evaluated_at = str(report.get('report_generation_timestamp') or report.get('generated_at') or '')
    as_of = evaluation_time(report)
    findings = [{**row, 'evidence': trust_for_read(row),
                 'evidence_evaluated_at': evaluated_at} for row in findings]
    pages = [findings[start:start + FINDINGS_PAGE_SIZE]
             for start in range(0, len(findings), FINDINGS_PAGE_SIZE)]
    documents: dict[str, object] = {
        'coverage.json': {
            'schema_version': 'project-coverage-v1',
            'analyzed_sha': report.get('analyzed_sha'),
            'generated_at': report.get('generated_at'),
            'report_generation_timestamp': report.get('report_generation_timestamp') or report.get('generated_at'),
            'status': report.get('status'),
            'finding_semantics': report.get('finding_semantics', 'scanner_observations_not_confirmed'),
            'finding_count': report.get('finding_count', len(findings)),
            'observation_count': report.get('observation_count', 0),
            'evidence_state_counts': report.get('evidence_state_counts', {}),
            'source_classification_counts': report.get('source_classification_counts', {}),
            'gate_candidate_count': report.get('gate_candidate_count', 0),
            'severities': report.get('severities', {}),
            'channels': [{key: row.get(key) for key in (
                'channel', 'name', 'class', 'status', 'findings', 'observation_count',
                'reason', 'workflow', 'evidence_state', 'ai_execution',
                'executed_tool_ids', 'evidence_source', 'external_tools',
            )} for row in report.get('channels', []) if isinstance(row, dict)],
            'publication_gate': report.get('publication_gate', {}),
            'repo_profile': report.get('repo_profile'),
            'analysis_plan': report.get('analysis_plan'),
            'scanner_portfolio': scanner_portfolio(),
        },
        'findings-catalog.json': {
            'schema_version': 'findings-catalog-v2',
            'semantics': 'scanner_observations_not_confirmed',
            'total': len(findings),
            'evidence_state_counts': dict(Counter(
                effective_state(row['evidence'], now=as_of) for row in findings)),
            'source_classification_counts': dict(Counter(
                str((row.get('evidence') or {}).get('source_classification') or 'unknown')
                for row in findings)),
            'gate_candidate_count': sum(bool((row.get('evidence') or {}).get('gate_candidate'))
                                        for row in findings),
            'page_size': FINDINGS_PAGE_SIZE,
            'pages': len(pages),
        },
    }
    for page, rows in enumerate(pages):
        documents[f'findings-pages/{page}.json'] = rows
    locators: dict[str, list[dict]] = {}
    for row in findings:
        bucket = locator_bucket(str(row.get('id') or ''))
        locators.setdefault(bucket, []).append({
            'id': row.get('id'),
            'detail_page': row.get('page'),
        })
    for bucket, rows in locators.items():
        documents[f'finding-locators/{bucket}.json'] = rows
    return documents
