"""Run Pa11y against the configured credentialless frontend preview."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__:
    from . import frontend_common as browser
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import frontend_common as browser

DEPENDENCIES = Path(__file__).resolve().parents[1] / 'scanner_dependencies' / 'pa11y'
VERSION = json.loads((DEPENDENCIES / 'package.json').read_text(encoding='utf-8'))['dependencies']['pa11y']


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
        for name in ('package.json', 'package-lock.json'):
            shutil.copyfile(DEPENDENCIES / name, work / name)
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
