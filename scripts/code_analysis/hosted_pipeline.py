"""Assemble valid partial reports from one explicitly identified producer run."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from scripts.code_analysis import channel_status, evidence_contract, provenance
from scripts.code_analysis.hosted import build, load, write
from scripts.code_analysis.finding_trust import apply_review_decision
from scripts.code_analysis.monitoring import build_snapshot, canonicalize, effective_triage
from scripts.code_analysis.snapshot import build_analysis_snapshot


def assemble(artifacts: Path, output: Path, identity: dict, producer_repository: str,
             run_id: str, source: Path, config_root: Path, requested_channels: list[str] | None = None,
             trust_context: dict | None = None) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    normalized = output / 'normalized'
    subprocess.run([sys.executable, '-m', 'scripts.code_analysis.normalizer', '--input-dir',
                    str(artifacts), '--output-dir', str(normalized), '--allow-partial'], check=True)
    raw = load(normalized / 'unified-findings.json')
    manifest = load(config_root / 'required-channels.json')
    catalog = load(config_root / 'proposal-tool-catalog.json')
    from scripts.code_analysis.extensions import contracts, ingest
    service_config = load(config_root / 'service.json') if (config_root / 'service.json').exists() else {}
    manifest, catalog = contracts(service_config, manifest, catalog)
    extra_findings, extra_statuses = ingest(service_config, artifacts, identity, run_id)
    from scripts.code_analysis.external_sarif import ingest as ingest_external_sarif
    external_findings, external_statuses, manifest, catalog = ingest_external_sarif(
        artifacts, identity, run_id, manifest, catalog)
    raw.extend(extra_findings)
    raw.extend(external_findings)
    extra_statuses.update(external_statuses)
    repository, sha = identity['source_repository'], identity['head_sha']
    contract = evidence_contract.build(manifest, artifacts, repository, sha, [run_id])
    status = channel_status.build(manifest, artifacts, raw, contract, repository, sha)
    for channel in status['channels']:
        if channel['channel'] in extra_statuses:
            channel.update(extra_statuses[channel['channel']])
    malformed = load(normalized / 'normalization-status.json')['malformed_artifacts']
    for channel in status['channels']:
        if set(channel['artifact_files']).intersection(malformed):
            channel.update(status='INVALID_EVIDENCE', reason='Malformed scanner output retained in producer artifacts')
    from scripts.code_analysis.hosted import now
    current = canonicalize(raw, repository, {
        'commit_sha': sha, 'branch': identity['branch'], 'workflow_run_id': run_id,
        'generated_at': now(), **(trust_context or {}),
    }, manifest, catalog)
    triage_path = config_root / 'triage-registry.json'
    if triage_path.exists():
        from datetime import datetime
        applied_at = str(current['run']['generated_at'])
        decisions = effective_triage(load(triage_path), datetime.fromisoformat(
            applied_at.replace('Z', '+00:00')))
        for finding in current['findings']:
            decision = decisions.get(str(finding['stable_id']))
            if decision and decision['effective_status'] != 'UNREVIEWED':
                finding['evidence'] = apply_review_decision(
                    finding['evidence'], decision, applied_at=applied_at)
    proof = provenance.build(artifacts, sha, [run_id])
    snapshot = build_analysis_snapshot(build_snapshot(current, status, proof, allow_partial=True),
                                      catalog, artifacts)
    if malformed:
        # The strict normalizer would reject these inputs. Preserve that gate
        # result while publishing the successfully parsed observations.
        snapshot['publishable'] = False
        snapshot['publication_gate']['satisfied'] = False
        for channel in snapshot['analysis_channels']:
            if any(channel['channel'].replace('-', '') in Path(path).name.lower().replace('-', '') for path in malformed):
                channel.update(status='INVALID_EVIDENCE', reason='Malformed scanner output retained in producer artifacts')
                if not channel['observation_count']:
                    channel['findings'] = None
    # Persist the strict gate result unchanged; hosted validity permits missing evidence.
    from scripts.code_analysis.applicability import apply, selection
    service = config_root / 'service.json'
    if service.exists():
        _, excluded, _ = selection(load(service), source, requested_channels)
        apply(snapshot, excluded)
        if requested_channels:
            selected = set(requested_channels)
            gate_ids = [channel for channel in snapshot['publication_gate']['channel_ids'] if channel in selected]
            gate_by_id = {channel['channel']:channel for channel in snapshot['analysis_channels']}
            snapshot['publication_gate']['channel_ids'] = gate_ids or [channel for channel in selected if channel in gate_by_id]
            snapshot['publication_gate']['satisfied'] = bool(snapshot['publication_gate']['channel_ids']) and all(gate_by_id[channel]['status']=='COMPLETED' for channel in snapshot['publication_gate']['channel_ids'])
    write(output / 'snapshot.json', snapshot)
    return build(snapshot, identity, output / 'report', producer_repository=producer_repository,
                  source=source)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--artifacts', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--target', type=Path, required=True)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--run-id', required=True)
    p.add_argument('--producer-repository', required=True)
    a = p.parse_args()
    assemble(a.artifacts, a.output, load(a.target), a.producer_repository, a.run_id,
             a.source, Path('config/code-analysis'))


if __name__ == '__main__':
    main()
