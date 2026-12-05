"""Run Pa11y against the configured credentialless frontend preview."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.code_analysis.adapters import frontend_common as browser
from scripts.code_analysis.network_access import open_url

DEPENDENCIES = Path(__file__).resolve().parents[1] / 'scanner_dependencies' / 'pa11y'
VERSION = json.loads((DEPENDENCIES / 'pa11y-upstream/package.json').read_text(encoding='utf-8'))['version']
UPSTREAM_DIGEST = 'bgNMoSH/a57sLhlllkKstcI6KRWsHVhBhZyWRbM9Z4uV9+nFsnra213QdO+KPVKD9mRtzQj48510CHLG4BBDZg=='
UPSTREAM_FILES = (
    'LICENSE', 'lib/action.js', 'lib/helpers.js', 'lib/option.js', 'lib/pa11y.js', 'lib/reporter.js',
    'lib/reporters/cli.js', 'lib/reporters/csv.js', 'lib/reporters/html.js', 'lib/reporters/json.js',
    'lib/reporters/report.html', 'lib/reporters/tsv.js', 'lib/runner.js', 'lib/runners/axe.js', 'lib/runners/htmlcs.js',
)


def stage_dependencies(work: Path) -> None:
    for name in ('package.json', 'package-lock.json', 'pa11y-upstream/package.json'):
        staged = work / name
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DEPENDENCIES / name, staged)
    url = f'https://registry.npmjs.org/pa11y/-/pa11y-{VERSION}.tgz'
    with open_url(url, timeout=30, allowed_hosts={'registry.npmjs.org'}) as response:
        data = response.read(400_001)
    digest = base64.b64encode(hashlib.sha512(data).digest()).decode('ascii')
    if len(data) > 400_000 or digest != UPSTREAM_DIGEST:
        raise ValueError('Pa11y did not match its pinned package integrity.')
    package = work / 'pa11y-upstream'
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        for name in UPSTREAM_FILES:
            member = archive.getmember(f'package/{name}')
            if not member.isfile() or member.size > 250_000:
                raise ValueError('Pa11y package runtime asset is invalid.')
            file = archive.extractfile(member)
            if file is None:
                raise ValueError('Pa11y package runtime asset is missing.')
            with file:
                content = file.read(250_001)
            if name == 'lib/option.js':
                # Use the MIT-licensed merge implementation resolved by the lock.
                existing = b"require('node.extend')"
                if content.count(existing) != 1:
                    raise ValueError('Pa11y dependency import did not match the reviewed patch.')
                content = content.replace(existing, b"require('extend')")
            destination = package / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)


def output_path(requested: Path, filename: str) -> Path:
    trusted = Path.cwd().resolve() / filename
    if requested.resolve() != trusted:
        raise ValueError('Pa11y output must be in the scanner working directory.')
    return trusted


def audit(url: str, output: Path) -> list[dict]:
    chrome = next((path for name in (os.environ.get('CHROME_PATH'), 'google-chrome', 'chromium', 'chrome')
                   if name
                   if (path := shutil.which(name))), None)
    npm = shutil.which('npm')
    node = shutil.which('node')
    if not chrome or not npm or not node:
        raise RuntimeError('Pa11y requires Chrome, Node.js, and npm on the scanner runner.')
    with tempfile.TemporaryDirectory(prefix='analysis-pa11y-') as directory:
        work = Path(directory)
        stage_dependencies(work)
        env = {key: value for key, value in os.environ.items()
               if key.upper() not in {'NODE_OPTIONS', 'NODE_PATH', 'CHROME_PATH',
                                      'NPM_TOKEN', 'NODE_AUTH_TOKEN', 'GH_TOKEN', 'GITHUB_TOKEN'}
               and not key.upper().startswith(('PUPPETEER_', 'NPM_CONFIG_'))}
        installed = subprocess.run([npm, 'ci', '--ignore-scripts', '--no-audit', '--no-fund',
                                    '--registry=https://registry.npmjs.org/'], cwd=work, env=env,
                                   capture_output=True, timeout=120, check=False)
        if installed.returncode:
            raise RuntimeError('Pa11y could not install its pinned dependencies.')
        completed = subprocess.run(
            [node, str(Path(__file__).with_name('pa11y_browser.mjs')), url, str(work), chrome, str(output.resolve())],
            cwd=work, env=env, capture_output=True, timeout=90, check=False,
        )
        if completed.returncode != 0 or not output.is_file() or output.stat().st_size > 1_000_000:
            raise RuntimeError('Pa11y did not return a bounded browser report.')
    issues = json.loads(output.read_text(encoding='utf-8'))
    if not isinstance(issues, list) or any(
        not isinstance(item, dict) or item.get('type') not in {'error', 'warning'}
        or not isinstance(item.get('code'), str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,200}', item['code'])
        for item in issues
    ):
        raise RuntimeError('Pa11y returned invalid accessibility evidence.')
    return issues


def write_audit(output: Path, target: dict, file: str, issues: list[dict]) -> None:
    result = [{
        'rule_id': item['code'], 'message': f"Pa11y HTML_CodeSniffer reported {item['code']}.",
        'severity': 'MEDIUM' if item['type'] == 'error' else 'LOW',
        'file': file, 'start_line': 0, 'native_result_id': item['code'],
        'tool_version': VERSION,
    } for item in issues]
    output.write_text(json.dumps({
        'source_repository': target['source_repository'], 'source_sha': target['head_sha'],
        'status': 'COMPLETED', 'reason': 'Pa11y completed the reviewed loopback preview audit.',
        'scanner_version': VERSION, 'findings': result, 'native_artifacts': ['native.json'],
    }), encoding='utf-8')


def main() -> None:
    arguments, target, ui, profile = browser.request('Run the reviewed Pa11y accessibility audit')
    output = output_path(arguments.output, 'adapter-result.json')
    try:
        if browser.install(ui, profile).returncode or browser.run(
                browser.command(profile, 'frontend_build_command'), ui, 900).returncode:
            raise RuntimeError('The reviewed frontend could not be prepared for Pa11y.')
        preview = browser.start_preview(ui, profile)
        try:
            issues = audit(profile['frontend_preview_url'], output.with_name('native.json'))
        finally:
            browser.stop_preview(preview)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        browser.write_result(output, target, 'OPERATIONAL_FAILURE',
                             'Pa11y could not complete preparation or the reviewed browser audit.', [])
        return
    write_audit(output, target, (ui / 'package.json').relative_to(arguments.source).as_posix(), issues)


if __name__ == '__main__':
    main()
