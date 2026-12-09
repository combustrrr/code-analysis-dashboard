"""Execute one trusted adapter; scanner installation/API access belongs in that adapter."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from scripts.code_analysis.extensions import registry
from scripts.code_analysis.hosted import load, write
from scripts.code_analysis.process_access import required_executable


def checked_out_tooling_sha(root: Path) -> str:
    """Return the immutable revision actually materialized for trusted tooling."""
    return subprocess.check_output(
        [required_executable('git'), '-C', str(root), 'rev-parse', 'HEAD'], text=True
    ).strip()


def merge_adapter_result(envelope: dict, value: dict, row: dict) -> None:
    """Copy only the reviewed result contract into the public evidence envelope."""
    result = {key: value[key] for key in ('status', 'reason', 'findings')}
    if row.get('evidence_source') == 'AI_ADVISORY':
        result['telemetry'] = value['telemetry']
    envelope.update(result)


def run(channel: str) -> None:
    root = Path(__file__).resolve().parents[2]
    row = next(r for r in registry(load(root / 'config/code-analysis/service.json')) if r['channel'] == channel)
    target = json.loads(os.environ['TARGET_JSON'])
    output = root / '.extension-output'
    output.mkdir(exist_ok=True)
    work = output / channel
    work.mkdir(exist_ok=True)
    request = work / 'request.json'
    result = work / 'adapter-result.json'
    # A rerun must never consume an earlier successful adapter result.
    result.unlink(missing_ok=True)
    write(request, {'target': target, 'producer_run_id': os.environ['GITHUB_RUN_ID'],
                    'channel': channel})
    envelope = {'schema_version': 'channel-evidence-v1', 'channel': channel,
                'source_repository': target['source_repository'], 'source_sha': target['head_sha'],
                'target_id': target['id'], 'producer_run_id': os.environ['GITHUB_RUN_ID'],
                'status': 'OPERATIONAL_FAILURE', 'reason': 'Adapter did not produce usable evidence', 'findings': []}
    try:
        adapter = (root / row['adapter']).resolve()
        if not adapter.is_relative_to(root) or not adapter.is_file():
            raise ValueError('Missing trusted adapter')
        if os.environ['TOOLING_SHA'] != checked_out_tooling_sha(root):
            raise ValueError('Tooling identity mismatch')
        command = [sys.executable, '-I', str(adapter), '--request', str(request), '--output', str(result)]
        if row['mode'] == 'source':
            source = root / '.source'
            sha = subprocess.check_output([required_executable('git'), '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
            if sha != target['head_sha']:
                raise ValueError('Source checkout mismatch')
            command += ['--source', str(source)]
        # Do not retain arbitrary scanner output in public workflow logs.
        # The registry validates the immutable adapter path and arguments before execution.
        completed = subprocess.run(command, cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   timeout=row.get('timeout_minutes', 15) * 60, check=False)
        if completed.returncode or result.is_symlink() or result.stat().st_size > 50_000_000:
            raise ValueError('Adapter execution failed')
        value = load(result)
        if not isinstance(value, dict):
            raise TypeError('Adapter result must be an object')
        # Vendor adapters must verify the native export's revision, not relabel a latest response.
        if value.get('source_repository') != target['source_repository'] or value.get('source_sha') != target['head_sha']:
            raise ValueError('Adapter source attribution mismatch')
        merge_adapter_result(envelope, value, row)
        if 'scanner_version' in value:
            envelope['scanner_version'] = value['scanner_version']
        native = value.get('native_artifacts', [])
        if (not isinstance(native, list) or len(native) > 20
                or any(not isinstance(path, str) for path in native)):
            raise ValueError('Invalid native artifact inventory')
        retained = []
        native_output = output / (channel + '-native')
        for relative in native:
            source_artifact = (work / relative).resolve()
            if (not source_artifact.is_relative_to(work.resolve()) or not source_artifact.is_file()
                    or source_artifact.is_symlink() or source_artifact.stat().st_size > 20_000_000):
                raise ValueError('Unsafe native scanner artifact')
            native_output.mkdir(exist_ok=True)
            destination = native_output / source_artifact.name
            shutil.copyfile(source_artifact, destination)
            retained.append(destination.relative_to(output).as_posix())
        envelope['native_artifacts'] = retained
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
        pass
    write(output / (channel + '.channel-evidence'), envelope)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('channel')
    run(parser.parse_args().channel)
