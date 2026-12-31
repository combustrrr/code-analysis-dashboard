"""Pinned credentialless adapters for the governed scanner portfolio."""
from __future__ import annotations

import argparse
import configparser
import csv
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from urllib.parse import unquote, urlparse

if not __package__:
    # The extension runner uses -I and a separate working directory.
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.code_analysis.adapters.csp_policy import (
    CSP_EVALUATOR_VERSION, Policy, discover_policies, evaluate_policies,
)
from scripts.code_analysis.adapters.release_scanners import (
    CHECKMAKE_VERSION, CONFTEST_VERSION, DOTENV_VERSION, EDITORCONFIG_VERSION, FRIZBEE_VERSION,
    GIT_SECRETS_REVISION, GRYPE_VERSION, KOTLIN_JARS, KUBE_LINTER_VERSION,
    KUBE_SCORE_VERSION, LYCHEE_VERSION, NOSEY_PARKER_VERSION, PMD_VERSION,
    PLUTO_VERSION, POLARIS_VERSION, POUTINE_VERSION, SYFT_VERSION, TALISMAN_VERSION, TFLINT_VERSION,
    TFSEC_VERSION, VACUUM_VERSION, VALE_VERSION,
    install_checkmake, install_conftest,
    install_dotenv_linter,
    install_editorconfig_checker, install_frizbee, install_git_secrets, install_grype, install_kube_linter,
    install_kotlin_scanner, install_kube_score, install_lychee,
    install_nosey_parker, install_pluto, install_pmd, install_polaris, install_poutine, install_syft, install_talisman,
    install_tflint, install_tfsec, install_vacuum, install_vale,
)
from scripts.code_analysis.capabilities import DEPENDENCY_NAMES, IGNORED

PINS = {
    'ext-pip-audit': ('pip-audit==2.10.1', 'pip-audit', '2.10.1'),
    'ext-detect-secrets': ('detect-secrets==1.5.0', 'detect-secrets', '1.5.0'),
    'ext-yamllint': ('yamllint==1.38.0', 'yamllint', '1.38.0'),
    'ext-actionlint': ('actionlint-py==1.7.12.25', 'actionlint', '1.7.12'),
    'ext-shellcheck': ('shellcheck-py==0.11.0.1', 'shellcheck', '0.11.0'),
    'ext-mypy': ('mypy==2.4.1', 'mypy', '2.4.1'),
    'ext-pylint': ('pylint==4.1.5', 'pylint', '4.1.5'),
    'ext-deptry': ('deptry==0.25.1', 'deptry', '0.25.1'),
    'ext-basedpyright': ('basedpyright==1.40.2', 'basedpyright', '1.40.2'),
    'ext-fawltydeps': ('fawltydeps==0.20.0', 'fawltydeps', '0.20.0'),
    'ext-picklescan': ('picklescan==1.0.5', 'picklescan', '1.0.5'),
    'ext-fickling': ('fickling==0.1.13', 'fickling', '0.1.13'),
    'ext-flake8-bugbear': ('flake8==7.5.0', 'flake8', '7.5.0+bugbear.26.11.22'),
    'ext-dlint': ('dlint==0.17.0', 'flake8', '0.17.0'),
    'ext-dodgy': ('dodgy==0.2.1', 'dodgy', '0.2.1'),
    'ext-interrogate': ('interrogate==1.7.0', 'interrogate', '1.7.0'),
    'ext-sqlfluff': ('sqlfluff==4.5.0', 'sqlfluff', '4.5.0'),
    'ext-lizard': ('lizard==1.26.1', 'lizard', '1.26.1'),
    'ext-flawfinder': ('flawfinder==2.0.20', 'flawfinder', '2.0.20'),
    'ext-cfn-lint': ('cfn-lint==1.61.0', 'cfn-lint', '1.61.0'),
    'ext-gitlint': ('gitlint-core==0.19.1', 'gitlint', '0.19.1'),
    'ext-tach': ('tach==0.35.3', 'tach', '0.35.3'),
    'ext-import-linter': ('import-linter==2.17', 'lint-imports', '2.17'),
    'ext-pytype': ('pytype==2024.10.11', 'pytype-single', '2024.10.11'),
}
PIP_AUX_PINS = {
    'ext-flake8-bugbear': ('flake8-bugbear==26.11.22',),
    'ext-dlint': ('flake8==7.5.0',),
    'ext-import-linter': ('grimp==3.20',),
}
NPM_PINS = {
    'ext-oxlint': ('oxlint', '1.96.0'),
    'ext-biome': ('@biomejs/biome', '2.6.10'),
    'ext-knip': ('knip', '6.50.0'),
    'ext-lockfile-lint': ('lockfile-lint', '5.1.1'),
    'ext-secretlint': ('secretlint', '14.1.0'),
    'ext-spectral': ('@stoplight/spectral-cli', '6.17.1'),
    'ext-markdownlint': ('markdownlint-cli2', '0.24.2'),
    'ext-jscpd': ('jscpd', '5.4.3'),
    'ext-depcheck': ('depcheck', '1.4.7'),
    'ext-madge': ('madge', '8.0.0'),
    'ext-dependency-cruiser': ('dependency-cruiser', '18.9.0'),
    'ext-type-coverage': ('type-coverage', '2.31.2'),
    'ext-taplo': ('@taplo/cli', '0.7.0'),
    'ext-htmlhint': ('htmlhint', '1.9.2'),
    'ext-stylelint': ('stylelint', '18.2.0'),
    'ext-html-validate': ('html-validate', '11.25.0'),
    'ext-nu-html-checker': ('vnu-jar', '26.11.28'),
    'ext-npm-audit': ('npm', '11.17.0'),
}
NPM_AUX_PINS = {
    'ext-markdownlint': (('markdownlint-cli2-formatter-json', '0.0.10'),),
    'ext-dependency-cruiser': (('typescript', '6.0.3'),),
    'ext-type-coverage': (('typescript', '6.0.3'),),
}
RETIRE_VERSION = '6.1.2'
JSX_A11Y_VERSION = '6.10.2'
KICS_VERSION = '2.2.2'
KICS_IMAGE = 'docker.io/checkmarx/kics@sha256:36858e851d1e7b651df140a9c8961f8b33d49c7b3ae707e2543fe54758439fff'
KICS_WORKDIR = '/app/bin'
OPENAPI_REF_PARSER = '@apidevtools/json-schema-ref-parser@16.1.1'
ESLINT_A11Y_PACKAGES = ('eslint@9.39.5', f'eslint-plugin-jsx-a11y@{JSX_A11Y_VERSION}',
                       '@typescript-eslint/parser@8.74.0', 'typescript@6.0.3')
MAX_NATIVE_BYTES = 20_000_000
MAX_FINDINGS = 50_000
SCANCODE_VERSION = '33.0.0'


class ScannerInputLimitError(ValueError):
    """An adapter exceeded an input limit with a safe public explanation."""


class ScannerProcessError(RuntimeError):
    """A native command returned an unexpected exit status."""


class ScannerEvidenceError(ValueError):
    """A native output check failed with a fixed public explanation."""


class ScannerPartialEvidenceError(ScannerEvidenceError):
    """An incomplete scanner retained bounded evidence from its completed inputs."""


def validate_process(completed: subprocess.CompletedProcess[str], allowed: set[int]) -> subprocess.CompletedProcess[str]:
    if completed.returncode not in allowed:
        raise ScannerProcessError(f'exited with status {completed.returncode}')
    if len((completed.stdout or '').encode()) + len((completed.stderr or '').encode()) > MAX_NATIVE_BYTES:
        raise ValueError('scanner output exceeds the bounded native evidence limit')
    return completed


def install(channel: str, cwd: Path) -> tuple[list[str], str]:
    if channel == 'ext-csp-evaluator':
        node = shutil.which('node')
        if node is None:
            raise ScannerEvidenceError('Node.js is required for CSP Evaluator.')
        return [node], CSP_EVALUATOR_VERSION
    if channel in KOTLIN_JARS:
        java = shutil.which('java')
        if java is None:
            raise ScannerEvidenceError('Java is required for the Kotlin scanner.')
        try:
            jar, version = install_kotlin_scanner(cwd, channel)
        except ValueError as error:
            raise ScannerEvidenceError('Kotlin scanner distribution failed integrity validation.') from error
        except OSError as error:
            raise ScannerEvidenceError(
                'Kotlin scanner distribution was unavailable from all pinned upstream sources.') from error
        return [java, '-Xmx768m', '-jar', str(jar)], version
    if channel == 'ext-scancode':
        return [sys.executable], SCANCODE_VERSION
    if channel == 'ext-grype':
        return [str(install_grype(cwd)), str(install_syft(cwd))], GRYPE_VERSION
    if channel == 'ext-pmd':
        java = shutil.which('java')
        if java is None:
            raise ScannerEvidenceError('PMD requires Java on the scanner runner.')
        library = install_pmd(cwd)
        return [java, '-Xmx768m', '-cp', str(library / '*'), 'net.sourceforge.pmd.cli.PmdCli'], PMD_VERSION
    if channel == 'ext-tfsec':
        return [str(install_tfsec(cwd))], TFSEC_VERSION
    if channel == 'ext-tflint':
        return [str(install_tflint(cwd))], TFLINT_VERSION
    if channel == 'ext-syft':
        return [str(install_syft(cwd))], SYFT_VERSION
    if channel == 'ext-frizbee':
        return [str(install_frizbee(cwd))], FRIZBEE_VERSION
    if channel == 'ext-kics':
        docker = shutil.which('docker')
        if not docker:
            raise RuntimeError('KICS requires Docker on the Linux runner')
        if os.environ.get('PORTFOLIO_SCANNER_SKIP_INSTALL') != '1':
            pull = subprocess.run([docker, 'pull', KICS_IMAGE], cwd=cwd, text=True,
                                  capture_output=True, check=False, timeout=300)
            validate_process(pull, {0})
        return [docker], KICS_VERSION
    if channel == 'ext-vacuum':
        return [str(install_vacuum(cwd))], VACUUM_VERSION
    if channel == 'ext-poutine':
        return [str(install_poutine(cwd))], POUTINE_VERSION
    if channel == 'ext-nosey-parker':
        return [str(install_nosey_parker(cwd))], NOSEY_PARKER_VERSION
    if channel == 'ext-conftest':
        return [str(install_conftest(cwd))], CONFTEST_VERSION
    if channel == 'ext-git-secrets':
        git = shutil.which('git')
        bash = (Path(git).parent.parent / 'bin' / 'bash.exe' if os.name == 'nt' and git
                else Path(shutil.which('bash') or '/bin/bash'))
        if not bash.is_file():
            raise RuntimeError('git-secrets requires Bash from the supported Git installation')
        return [str(bash), '--noprofile', '--norc', str(install_git_secrets(cwd))], GIT_SECRETS_REVISION
    if channel == 'ext-talisman':
        return [str(install_talisman(cwd))], TALISMAN_VERSION
    if channel == 'ext-eslint-jsx-a11y':
        npm, node = shutil.which('npm'), shutil.which('node')
        if not npm or not node:
            raise RuntimeError('Node.js and npm are required for the JSX accessibility adapter')
        completed = subprocess.run(
            [npm, 'install', '--prefix', '.', '--no-save', '--no-package-lock',
             '--ignore-scripts', '--no-audit', '--no-fund', '--', *ESLINT_A11Y_PACKAGES],
            cwd=cwd, text=True, encoding='utf-8', capture_output=True, timeout=300,
            check=False, shell=False,
        )
        validate_process(completed, {0})
        return [node, str(cwd / 'node_modules' / 'eslint' / 'bin' / 'eslint.js')], JSX_A11Y_VERSION
    if channel == 'ext-checkmake':
        return [str(install_checkmake(cwd))], CHECKMAKE_VERSION
    if channel == 'ext-dotenv-linter':
        return [str(install_dotenv_linter(cwd))], DOTENV_VERSION
    if channel == 'ext-editorconfig-checker':
        return [str(install_editorconfig_checker(cwd))], EDITORCONFIG_VERSION
    if channel == 'ext-vale':
        return [str(install_vale(cwd))], VALE_VERSION
    if channel == 'ext-lychee':
        return [str(install_lychee(cwd))], LYCHEE_VERSION
    if channel == 'ext-kube-linter':
        return [str(install_kube_linter(cwd))], KUBE_LINTER_VERSION
    if channel == 'ext-kube-score':
        return [str(install_kube_score(cwd))], KUBE_SCORE_VERSION
    if channel == 'ext-pluto':
        return [str(install_pluto(cwd))], PLUTO_VERSION
    if channel == 'ext-polaris':
        if os.environ.get('PORTFOLIO_SCANNER_SKIP_INSTALL') != '1':
            requirements = Path(__file__).resolve().parents[3] / '.ci' / 'requirements.txt'
            dependency = next(line for line in requirements.read_text(encoding='utf-8').splitlines()
                              if line.startswith('PyYAML=='))
            completed = subprocess.run(
                [sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', dependency],
                cwd=cwd, text=True, capture_output=True, timeout=300, check=False,
            )
            validate_process(completed, {0})
        return [str(install_polaris(cwd))], POLARIS_VERSION
    if channel == 'ext-retirejs':
        executable = shutil.which('npx')
        if not executable:
            raise RuntimeError('npx is required for the pinned Retire.js adapter')
        return [executable], RETIRE_VERSION
    if channel in NPM_PINS:
        executable = shutil.which('npx')
        if not executable:
            raise RuntimeError('npx is required for the pinned npm scanner adapter')
        package, version = NPM_PINS[channel]
        if channel in NPM_AUX_PINS:
            packages = [(package, version), *NPM_AUX_PINS[channel]]
            command = [executable, '--yes']
            for dependency, dependency_version in packages:
                command.extend(('--package', f'{dependency}@{dependency_version}'))
            command.extend(('--', package.removeprefix('@stoplight/')))
            if channel == 'ext-markdownlint':
                command[-1] = 'markdownlint-cli2'
            return command, version
        return [executable, '--yes', f'{package}@{version}'], version
    package, executable, version = PINS[channel]
    if os.environ.get('PORTFOLIO_SCANNER_SKIP_INSTALL') != '1':
        packages = [package, *PIP_AUX_PINS.get(channel, ())]
        completed = subprocess.run(
            [sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', *packages],
            cwd=cwd, text=True, capture_output=True, timeout=600, check=False, shell=False,
            env={**os.environ, 'NO_COLOR': '1'},
        )
        validate_process(completed, {0})
    modules = {'ext-pip-audit': 'pip_audit', 'ext-detect-secrets': 'detect_secrets',
               'ext-yamllint': 'yamllint', 'ext-mypy': 'mypy', 'ext-pylint': 'pylint',
               'ext-deptry': 'deptry', 'ext-basedpyright': 'basedpyright',
               'ext-fawltydeps': 'fawltydeps', 'ext-picklescan': 'picklescan',
               'ext-fickling': 'fickling', 'ext-flake8-bugbear': 'flake8',
               'ext-dlint': 'flake8', 'ext-dodgy': 'dodgy',
               'ext-interrogate': 'interrogate', 'ext-sqlfluff': 'sqlfluff',
               'ext-lizard': 'lizard', 'ext-flawfinder': 'flawfinder',
               'ext-gitlint': 'gitlint.cli'}
    if channel == 'ext-cfn-lint':
        command = [sys.executable, str(Path(__file__).with_name('cfn_lint_entrypoint.py'))]
    elif channel == 'ext-pytype':
        command = [sys.executable, '-I', '-m', 'pytype.main']
    else:
        command = [sys.executable, '-m', modules[channel]] if channel in modules else [executable]
    return command, version


def clean_path(source: Path, value: str) -> str:
    candidate = Path(value)
    if candidate.is_absolute():
        try:
            candidate = candidate.resolve().relative_to(source.resolve())
        except ValueError as error:
            raise ValueError('scanner path escapes immutable source') from error
    normalized = candidate.as_posix().removeprefix('./')
    if not normalized or '..' in Path(normalized).parts or '\x00' in normalized:
        raise ValueError('scanner path is unsafe')
    return normalized


def clean_sarif_path(source: Path, value: str) -> str:
    if value.startswith('file:'):
        value = unquote(urlparse(value).path)
        if os.name == 'nt' and len(value) > 2 and value[0] == '/' and value[2] == ':':
            value = value[1:]
    else:
        value = unquote(value)
    return clean_path(source, value)


def finding(rule: object, message: object, severity: str, file: str, line: object,
            *, native_id: object = '') -> dict:
    try:
        start_line = max(0, int(str(line or 0)))
    except ValueError:
        start_line = 0
    result = {
        'rule_id': str(rule or 'scanner-diagnostic')[:200],
        'message': str(message or 'Scanner diagnostic retained.')[:2000],
        'severity': severity,
        'file': file,
        'start_line': start_line,
    }
    if native_id:
        result['native_result_id'] = str(native_id)[:300]
    return result


def talisman(executable: list[str], source: Path, native: Path) -> list[dict]:
    git = shutil.which('git')
    if git is None:
        raise RuntimeError('Talisman requires Git')
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(('GIT_', 'TALISMAN_'))}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0')
    tree = subprocess.run([git, 'ls-tree', '-r', '-z', '--name-only', 'HEAD'], cwd=source,
                          env=env, capture_output=True, text=True, encoding='utf-8',
                          check=False, shell=False, timeout=30)
    validate_process(tree, {0})
    candidates = set(tree.stdout.rstrip('\0').split('\0')) - {''}
    git_dir = subprocess.run([git, 'rev-parse', '--absolute-git-dir'], cwd=source, env=env,
                             capture_output=True, text=True, encoding='utf-8', check=False,
                             shell=False, timeout=30)
    validate_process(git_dir, {0})
    with tempfile.TemporaryDirectory(prefix='analysis-talisman-') as directory:
        scratch = Path(directory)
        env.update(GIT_DIR=git_dir.stdout.strip(), GIT_WORK_TREE=directory)
        completed = subprocess.run([*executable, '--scan', '--ignoreHistory', '--reportDirectory', 'reports'],
                                   cwd=scratch, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   check=False, shell=False, timeout=180)
        if completed.returncode not in {0, 1}:
            raise RuntimeError('Talisman scanner did not complete')
        raw = scratch / 'reports' / 'talisman_reports' / 'data' / 'report.json'
        if raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ScannerInputLimitError('Talisman report exceeds the evidence size limit')
        document = json.loads(raw.read_text(encoding='utf-8'))
    classes = {'filecontent': 'potential-secret', 'filename': 'sensitive-filename',
               'filesize': 'file-size', 'warnings': 'warning'}
    severities = {'high': 'HIGH', 'medium': 'MEDIUM', 'low': 'LOW'}
    observed = set()
    has_failures = False
    for row in document['results'] or []:
        file = clean_path(source, row['filename'])
        if file not in candidates:
            raise ValueError('Talisman finding did not come from the selected Git tree')
        failures = row['failure_list'] or []
        has_failures |= bool(failures)
        for item in [*failures, *(row['warning_list'] or [])]:
            rule = classes.get(item.get('type'), 'check')
            observed.add((file, f'talisman-{rule}', severities.get(item.get('severity'), 'UNKNOWN')))
    if has_failures != (completed.returncode == 1):
        raise ValueError('Talisman exit code disagrees with the native report')
    evidence = [{'file': file, 'rule': rule, 'severity': severity}
                for file, rule, severity in sorted(observed)]
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return [finding(item['rule'], 'Talisman reported a finding for this file.',
                    item['severity'], item['file'], 0) for item in evidence]


def git_secrets(executable: list[str], source: Path, native: Path) -> list[dict]:
    git = shutil.which('git')
    if git is None:
        raise RuntimeError('git-secrets requires Git')
    inherited = {'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'TMPDIR'}
    env = {key: value for key, value in os.environ.items() if key.upper() in inherited}
    if os.name == 'nt':
        shell_tools = Path(executable[0]).parent.parent / 'usr' / 'bin'
        env['PATH'] = os.pathsep.join((str(shell_tools), os.environ['PATH']))
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_REPLACE_OBJECTS='1')

    def run_git(args: list[str], root: Path) -> str:
        completed = subprocess.run([git, *args], cwd=root, env=env,
                                   capture_output=True, text=True, encoding='utf-8',
                                   check=False, timeout=45)
        return validate_process(completed, {0}).stdout

    tree = run_git(['rev-parse', 'HEAD^{tree}'], source).strip()
    objects = run_git(['rev-parse', '--path-format=absolute', '--git-path', 'objects'], source).strip()
    with tempfile.TemporaryDirectory(prefix='analysis-git-secrets-') as directory:
        scratch = Path(directory)
        env['HOME'] = directory
        run_git(['init', '--quiet', '--template='], scratch)
        env['GIT_ALTERNATE_OBJECT_DIRECTORIES'] = json.dumps(objects, ensure_ascii=False)
        run_git(['read-tree', tree], scratch)
        candidates = set(run_git(['ls-files', '-z'], scratch).rstrip('\0').split('\0')) - {''}
        registration = subprocess.run([*executable, '--register-aws'], cwd=scratch, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
                                      check=False)
        if registration.returncode:
            raise RuntimeError('git-secrets could not register the built-in rules')
        run_git(['config', '--local', '--unset-all', 'secrets.providers'], scratch)
        raw = scratch / 'stderr.txt'
        with raw.open('wb') as stream:
            completed = subprocess.run([*executable, '--scan', '--cached'], cwd=scratch, env=env,
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=stream,
                                       check=False, timeout=180)
        if raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ScannerInputLimitError('git-secrets output exceeds the evidence size limit')
        diagnostics = raw.read_text(encoding='utf-8', errors='replace')

    output, marker, _ = diagnostics.partition('\n[ERROR] Matched one or more prohibited patterns\n')
    observed = set()
    if completed.returncode == 1 and marker:
        for line in output.splitlines():
            if not line:
                continue
            matches = [(line[:match.start()], int(match[1])) for match in re.finditer(r':([1-9][0-9]*):', line)
                       if line[:match.start()] in candidates]
            if len(matches) != 1:
                raise ValueError('git-secrets reported an unrecognized or ambiguous file location')
            file, line_number = matches[0]
            observed.add((clean_path(source, file), line_number))
        if not observed:
            raise ValueError('git-secrets reported a match without a file location')
    elif completed.returncode or diagnostics:
        raise RuntimeError('git-secrets did not complete the indexed scan')
    evidence = [{'file': file, 'line': line, 'rule': 'git-secrets-aws-pattern'}
                for file, line in sorted(observed)]
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return [finding(item['rule'], 'git-secrets matched a built-in AWS pattern.',
                    'MEDIUM', item['file'], item['line']) for item in evidence]


def nosey_parker_locations(report: list[dict], snapshot: Path, paths: dict[str, str]) -> list[dict]:
    observed = set()
    for group in report:
        rule = group['rule_text_id']
        if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,128}', rule):
            raise ValueError('Nosey Parker reported an invalid rule identifier')
        for match in group['matches']:
            start = match['location']['source_span']['start']
            for provenance in match['provenance']:
                if provenance['kind'] != 'file':
                    raise ValueError('Nosey Parker reported non-file provenance for a staged file scan')
                path = (snapshot.parent / provenance['path']).resolve()
                if path.parent != snapshot or path.name not in paths:
                    raise ValueError('Nosey Parker reported a location outside the staged files')
                observed.add((paths[path.name], rule, start['line'], start['column']))
    return [{'file': file, 'rule': rule, 'line': line, 'column': column}
            for file, rule, line, column in sorted(observed)]


def nosey_parker(executable: list[str], source: Path, native: Path) -> list[dict]:
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(('GIT_', 'NP_', 'NOSEYPARKER_', 'GH_', 'GITHUB_TOKEN'))}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_REPLACE_OBJECTS='1')
    inventory = subprocess.run(['git', 'ls-tree', '-r', '-z', 'HEAD'], cwd=source, env=env,
                               capture_output=True, check=False, timeout=45)
    if inventory.returncode:
        raise RuntimeError('Nosey Parker could not enumerate the selected Git tree')
    if len(inventory.stdout) > MAX_NATIVE_BYTES:
        raise ScannerInputLimitError('Nosey Parker Git file inventory exceeds its size limit')
    source_root = source.resolve()
    with tempfile.TemporaryDirectory(prefix='analysis-nosey-parker-') as directory:
        work = Path(directory)
        snapshot = (work / 'inputs').resolve()
        snapshot.mkdir()
        paths = {}
        total_bytes = 0
        for entry in inventory.stdout.rstrip(b'\0').split(b'\0'):
            if not entry.startswith((b'100644 blob ', b'100755 blob ')):
                continue
            root_path = entry.split(b'\t', 1)[1].decode('utf-8')
            file = source_root / root_path
            if file.is_symlink() or not file.resolve().is_relative_to(source_root) or not file.is_file():
                raise ValueError('Nosey Parker could not stage a tracked regular file')
            size = file.stat().st_size
            total_bytes += size
            if size > 32_000_000 or total_bytes > 300_000_000 or len(paths) >= 25_000:
                raise ScannerInputLimitError('Nosey Parker checkout exceeds its bounded scan input limits')
            name = f'{len(paths) + 1:06d}.txt'
            shutil.copyfile(file, snapshot / name)
            paths[name] = root_path
        commands = [
            ['scan', '--datastore', 'scan.np', '--git-history', 'none', '--ruleset', 'default',
             '--copy-blobs', 'none', '--snippet-length', '0', '--max-file-size', '32', snapshot.name],
            ['report', '--datastore', 'scan.np', '--format', 'json', '--max-matches', '0',
             '--max-provenance', '0', '--suppress-redundant', 'false', '--output', 'report.json'],
        ]
        for arguments in commands:
            completed = subprocess.run([*executable, *arguments], cwd=work, env=env, check=False,
                                       timeout=180, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if completed.returncode:
                raise RuntimeError(f'Nosey Parker {arguments[0]} did not complete')
        raw = work / 'report.json'
        if raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ScannerInputLimitError('Nosey Parker native output exceeds its evidence size limit')
        evidence = nosey_parker_locations(json.loads(raw.read_text(encoding='utf-8')), snapshot, paths)
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return [finding(item['rule'], 'Nosey Parker matched a built-in secret pattern.',
                    'MEDIUM', item['file'], item['line'], native_id=str(item['column'])) for item in evidence]


def tach_config(source: Path) -> Path | None:
    for name in ('tach.toml', 'pyproject.toml'):
        path = source / name
        if path.is_symlink() or not path.is_file():
            continue
        if path.stat().st_size > 500_000:
            raise ScannerInputLimitError('Tach configuration exceeds its input limit')
        if name == 'tach.toml' or 'tach' in tomllib.loads(path.read_text(encoding='utf-8')).get('tool', {}):
            return path
    return None


def import_linter_config(source: Path) -> Path | None:
    for name in ('.importlinter', 'setup.cfg', 'pyproject.toml'):
        path = source / name
        if path.is_symlink() or not path.is_file():
            continue
        if path.stat().st_size > 500_000:
            raise ScannerInputLimitError('Import Linter configuration exceeds its input limit')
        if name == '.importlinter':
            return path
        content = path.read_text(encoding='utf-8')
        if name == 'setup.cfg':
            config = configparser.ConfigParser(interpolation=None)
            config.read_string(content)
            if config.has_section('importlinter'):
                return path
        elif 'importlinter' in tomllib.loads(content).get('tool', {}):
            return path
    return None


def stage_python_sources(source: Path, snapshot: Path, *, config_names: tuple[str, ...] = ()) -> None:
    ignored = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', 'build', 'dist'}
    selected = sorted(path for path in source.rglob('*')
                      if (path.suffix in {'.py', '.pyi'} or path.name in config_names)
                      and not path.is_symlink() and path.is_file()
                      and ignored.isdisjoint(path.relative_to(source).parts))
    if len(selected) > 15_000 or sum(path.stat().st_size for path in selected) > 150_000_000:
        raise ScannerInputLimitError('Python source files exceed the bounded architecture evaluation limits')
    for path in selected:
        destination = snapshot / path.relative_to(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)


def import_linter(_executable: list[str], source: Path, native: Path, config_file: Path) -> list[dict]:
    import grimp  # pyright: ignore[reportMissingImports]
    from grimp.application.config import settings as grimp_settings  # pyright: ignore[reportMissingImports]
    from importlinter import configuration  # pyright: ignore[reportMissingImports]
    from importlinter.application.use_cases import read_user_options  # pyright: ignore[reportMissingImports]
    from importlinter.contracts.acyclic_siblings import AcyclicSiblingsContract  # pyright: ignore[reportMissingImports]
    from importlinter.contracts.forbidden import ForbiddenContract  # pyright: ignore[reportMissingImports]
    from importlinter.contracts.independence import IndependenceContract  # pyright: ignore[reportMissingImports]
    from importlinter.contracts.layers import LayersContract  # pyright: ignore[reportMissingImports]
    from importlinter.contracts.private_modules import PrivateModulesContract  # pyright: ignore[reportMissingImports]
    from importlinter.contracts.protected import ProtectedContract  # pyright: ignore[reportMissingImports]

    configuration.configure()
    options = read_user_options(str(config_file))
    session = options.session_options
    contracts = options.contracts_options
    builtin = {'acyclic_siblings': AcyclicSiblingsContract, 'forbidden': ForbiddenContract,
               'independence': IndependenceContract, 'layers': LayersContract,
               'private_modules': PrivateModulesContract, 'protected': ProtectedContract}
    if 'contract_types' in session or any(item.get('type') not in builtin for item in contracts):
        raise ValueError('Import Linter source policies must use built-in contract types')
    if not contracts or len(contracts) > 100:
        raise ValueError('Import Linter requires between one and 100 built-in contracts')
    roots = session['root_packages']
    if isinstance(roots, str):
        roots = [roots]
        session['root_packages'] = roots
    if not roots or any(not re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*', root) for root in roots):
        raise ValueError('Import Linter requires valid dotted root package names')

    with tempfile.TemporaryDirectory(prefix='analysis-import-linter-') as directory:
        snapshot = Path(directory)
        stage_python_sources(source, snapshot)

        class StagedPackageFinder:
            def determine_package_directories(self, package_name: str, file_system: object) -> set[str]:
                relative = Path(*package_name.split('.'))
                candidates = (snapshot / relative, snapshot / 'src' / relative)
                found = {str(path) for path in candidates if path.is_dir()}
                if len(found) != 1:
                    raise ValueError('Import Linter could not resolve one staged directory for a root package')
                return found

        original_finder = grimp_settings.PACKAGE_FINDER
        grimp_settings.configure(PACKAGE_FINDER=StagedPackageFinder())
        try:
            graph = grimp.build_graph(
                *roots, cache_dir=None,
                include_external_packages=str(session.get('include_external_packages', '')).lower() == 'true',
                exclude_type_checking_imports=str(session.get('exclude_type_checking_imports', '')).lower() == 'true',
            )
        finally:
            grimp_settings.configure(PACKAGE_FINDER=original_finder)
    evidence = []
    for item in contracts:
        contract = builtin[item['type']](name=item['name'], session_options=session, contract_options=item)
        result = contract.check(deepcopy(graph), verbose=False)
        evidence.append({'id': str(item.get('id') or contract.name)[:160], 'type': item['type'],
                         'name': str(contract.name)[:500], 'kept': result.kept})
    evidence.sort(key=lambda row: (row['id'], row['type'], row['name']))
    native.write_text(json.dumps({'contracts': evidence, 'module_count': len(graph.modules)}, sort_keys=True),
                      encoding='utf-8')
    config = config_file.relative_to(source).as_posix()
    return [finding('import-contract', f"Import Linter contract failed: {item['name']}",
                    'MEDIUM', config, 0, native_id=item['id']) for item in evidence if not item['kept']]


def tach_diagnostics(report: list[dict], snapshot: Path) -> list[dict]:
    evidence = []
    for diagnostic in report:
        scope, result = next(iter(diagnostic.items()))
        category, detail = next(iter(result['details'].items()))
        rule, context = next(iter(detail.items())) if isinstance(detail, dict) else (detail, {})
        if category == 'Configuration' and result['severity'] == 'Error':
            raise ValueError(f'Tach could not evaluate the configured policy ({rule})')
        file = clean_path(snapshot, result['file_path']) if scope == 'Located' else ''
        if file and not (snapshot / file).is_file():
            raise ValueError('Tach reported a diagnostic outside its staged files')
        evidence.append({'file': file, 'line': result.get('line_number', 0), 'rule': rule,
                         'severity': 'MEDIUM' if result['severity'] == 'Error' else 'LOW',
                         'details': context})
    return evidence


def tach(_executable: list[str], source: Path, native: Path, config_file: Path) -> list[dict]:
    from tach import extension  # pyright: ignore[reportMissingImports]
    from tach.errors import TachCircularDependencyError, TachVisibilityError  # pyright: ignore[reportMissingImports]

    with tempfile.TemporaryDirectory(prefix='analysis-tach-') as directory:
        snapshot = Path(directory)
        staged_config = snapshot / config_file.name
        shutil.copyfile(config_file, staged_config)
        stage_python_sources(source, snapshot, config_names=('tach.domain.toml',))
        if config_file.name == 'tach.toml':
            config, _ = extension.parse_project_config(staged_config)
        else:
            config = extension.parse_project_config_from_pyproject(staged_config)
        if any(not (snapshot / root).resolve().is_relative_to(snapshot.resolve())
               for root in config.source_roots):
            raise ValueError('Tach source roots must stay inside the selected checkout')
        try:
            diagnostics = extension.check(project_root=snapshot, project_config=config,
                                          dependencies=True, interfaces=True)
            report = json.loads(extension.serialize_diagnostics_json(diagnostics, pretty_print=False))
            evidence = tach_diagnostics(report, snapshot)
        except TachCircularDependencyError as error:
            evidence = [{'file': '', 'line': 0, 'rule': 'CircularDependency',
                         'severity': 'MEDIUM', 'details': error.dependencies}]
        except TachVisibilityError as error:
            evidence = [{'file': '', 'line': 0, 'rule': 'VisibilityError',
                         'severity': 'MEDIUM', 'details': error.visibility_errors}]
    evidence.sort(key=lambda item: (item['file'], item['line'], item['rule'], json.dumps(item['details'], sort_keys=True)))
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return [finding(item['rule'], f"Tach reported a Python architecture issue ({item['rule']}).",
                    item['severity'], item['file'], item['line'],
                    native_id=json.dumps(item['details'], sort_keys=True)) for item in evidence]


def pip_audit(executable: list[str], source: Path, native: Path) -> list[dict]:
    manifests = sorted(path for path in source.rglob('requirements*.txt')
                       if not any(part in {'.git', '.venv', 'venv', 'node_modules'} for part in path.parts))
    documents = []
    findings = []
    for manifest in manifests[:100]:
        completed = subprocess.run(
            [*executable, '--format=json', '--requirement', str(manifest)], cwd=source,
            text=True, capture_output=True, timeout=600, check=False, shell=False,
            env={**os.environ, 'NO_COLOR': '1'},
        )
        validate_process(completed, {0, 1})
        document = json.loads(completed.stdout or '[]')
        documents.append({'manifest': clean_path(source, str(manifest)), 'result': document})
        dependencies = document.get('dependencies', []) if isinstance(document, dict) else document
        for dependency in dependencies:
            for vulnerability in dependency.get('vulns', []):
                rule = vulnerability.get('id') or 'dependency-vulnerability'
                description = vulnerability.get('description') or f"{dependency.get('name', 'Dependency')} {dependency.get('version', '')} is affected by {rule}."
                findings.append(finding(rule, description, 'UNKNOWN', clean_path(source, str(manifest)), 1,
                                        native_id=f"{dependency.get('name')}@{dependency.get('version')}:{rule}"))
    native.write_text(json.dumps(documents, sort_keys=True), encoding='utf-8')
    return findings


def detect_secrets(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, 'scan', '--all-files', '--force-use-all-plugins',
         '--exclude-files', r'(^|[\\/])\.git([\\/]|$)'], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0})
    document = json.loads(completed.stdout or '{}')
    sanitized = {'version': document.get('version'), 'plugins_used': document.get('plugins_used', []), 'results': {}}
    findings = []
    for file, rows in (document.get('results') or {}).items():
        safe = clean_path(source, file)
        sanitized['results'][safe] = []
        for row in rows:
            public = {'type': row.get('type'), 'line_number': row.get('line_number'),
                      'is_verified': row.get('is_verified', False)}
            sanitized['results'][safe].append(public)
            findings.append(finding(row.get('type'), 'Potential secret detected; value withheld.',
                                    'HIGH', safe, row.get('line_number'), native_id=row.get('type')))
    native.write_text(json.dumps(sanitized, sort_keys=True), encoding='utf-8')
    return findings


def poutine_workflows(source: Path) -> list[Path]:
    ignored = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', 'build', 'dist', 'vendor'}
    workflows = source / '.github' / 'workflows'
    paths = set(workflows.glob('*.y*ml'))
    for name in ('action.yml', 'action.yaml'):
        paths.update(source.rglob(name))
    root = source.resolve()
    return sorted(path for path in paths
                  if path.suffix in {'.yaml', '.yml'} and not path.is_symlink() and path.is_file()
                  and path.resolve().is_relative_to(root)
                  and ignored.isdisjoint(path.relative_to(source).parts))


def poutine_evidence(report: dict, snapshot: Path, allowed: set[str]) -> list[dict]:
    issues = set()
    for run in report['runs']:
        for result in run.get('results') or []:
            rule = result['ruleId']
            if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,160}', rule):
                raise ValueError('Poutine reported an invalid rule identifier')
            for location in result['locations']:
                physical = location['physicalLocation']
                path = clean_sarif_path(snapshot, physical['artifactLocation']['uri'])
                if path not in allowed:
                    raise ValueError('Poutine reported a path outside the staged workflows')
                issues.add((path, rule, physical.get('region', {}).get('startLine') or 0,
                            result.get('level', 'warning')))
    return [{'file': file, 'rule': rule, 'line': line, 'level': level}
            for file, rule, line, level in sorted(issues)]


def poutine(executable: list[str], source: Path, native: Path, workflows: list[Path]) -> list[dict]:
    if len(workflows) > 1000 or sum(path.stat().st_size for path in workflows) > 25_000_000:
        raise ScannerInputLimitError('Poutine workflow files exceed its bounded input limits')
    with tempfile.TemporaryDirectory(prefix='analysis-poutine-') as directory:
        root = Path(directory)
        snapshot = root / 'repository'
        snapshot.mkdir()
        config = root / 'poutine.json'
        config.write_text('{}\n', encoding='utf-8')
        allowed = set()
        for path in workflows:
            relative = path.relative_to(source)
            staged = snapshot / relative
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, staged)
            allowed.add(relative.as_posix())
        inherited = {'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'TMPDIR'}
        env = {key: value for key, value in os.environ.items() if key.upper() in inherited}
        env.update(HOME=directory, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0')
        for args in (['init', '-q', '--template=', '-b', 'main'], ['add', '--', '.'],
                     ['-c', 'user.name=Scanner', '-c', 'user.email=scanner@example.invalid',
                      '-c', 'commit.gpgSign=false', 'commit', '-qm', 'Staged workflows']):
            git = subprocess.run(['git', *args], cwd=snapshot, env=env, capture_output=True, text=True,
                                 encoding='utf-8', timeout=45, check=False)
            validate_process(git, {0})
        completed = subprocess.run(
            [*executable, '--disable-version-check', '--quiet', '--config', str(config),
             '--format', 'sarif', '--fail-on-violation', 'analyze_local', str(snapshot)],
            cwd=root, env=env, capture_output=True, text=True, encoding='utf-8',
            timeout=180, check=False, stdin=subprocess.DEVNULL,
        )
        validate_process(completed, {0, 10})
        evidence = poutine_evidence(json.loads(completed.stdout), snapshot, allowed)
    if bool(evidence) != (completed.returncode == 10):
        raise ValueError('Poutine status does not match its normalized findings')
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    severity = {'error': 'HIGH', 'warning': 'MEDIUM', 'note': 'LOW'}
    return [finding(row['rule'], 'Poutine reported a workflow configuration issue.',
                    severity.get(row['level'], 'UNKNOWN'), row['file'], row['line']) for row in evidence]


def yamllint(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, '-f', 'parsable', '.'], cwd=source, text=True, capture_output=True,
        timeout=600, check=False, shell=False, env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    native.write_text(completed.stdout, encoding='utf-8')
    findings = []
    for line in completed.stdout.splitlines():
        prefix, separator, diagnostic = line.partition('] ')
        location, level_separator, level = prefix.rpartition(' [')
        message, rule_separator, rule = diagnostic.rpartition(' (')
        parts = location.removesuffix(':').rsplit(':', 2)
        if (separator and level_separator and rule_separator and rule.endswith(')')
                and len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit()
                and level in {'warning', 'error'}):
            findings.append(finding(rule[:-1], message, 'MEDIUM' if level == 'error' else 'LOW',
                                    clean_path(source, parts[0]), parts[1], native_id=f'{parts[1]}:{parts[2]}'))
    return findings


def actionlint(executable: list[str], source: Path, native: Path) -> list[dict]:
    workflow_root = source / '.github' / 'workflows'
    workflows = sorted(path.relative_to(source).as_posix() for path in workflow_root.iterdir()
                       if path.suffix in {'.yaml', '.yml'} and path.is_file()
                       and not path.is_symlink() and path.resolve().is_relative_to(source.resolve())
                       ) if workflow_root.is_dir() else []
    if not workflows:
        native.write_text('[]', encoding='utf-8')
        return []
    if len(workflows) > 1000:
        raise ScannerInputLimitError('actionlint exceeds its 1,000-workflow input limit')
    completed = subprocess.run(
        [*executable, '-format', '{{json .}}', *workflows], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    diagnostics = json.loads(completed.stdout) if completed.stdout.strip() else []
    diagnostics = diagnostics or []
    candidates = set(workflows)
    findings = []
    for row in diagnostics:
        file = clean_path(source, row['filepath'])
        if file not in candidates:
            raise ValueError('actionlint reported a path outside the selected workflows')
        rule, message = row['kind'], row['message']
        severity = 'HIGH' if 'untrusted' in message.lower() or rule == 'expression' else 'MEDIUM'
        findings.append(finding(rule, message, severity, file, row['line'],
                                native_id=f"{row['line']}:{row['column']}:{rule}"))
    if bool(findings) != (completed.returncode == 1):
        raise ValueError('actionlint status does not match its diagnostic report')
    native.write_text(json.dumps(findings, sort_keys=True), encoding='utf-8')
    return findings


def shellcheck(executable: list[str], source: Path, native: Path) -> list[dict]:
    files = sorted(path for path in source.rglob('*') if path.is_file()
                   and path.suffix.lower() in {'.sh', '.bash', '.zsh', '.ksh'}
                   and not any(part in {'.git', 'node_modules', 'vendor'} for part in path.parts))
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, '--format=json1', *map(str, files[:5000])], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(completed.stdout or '[]')
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    rows = document.get('comments', []) if isinstance(document, dict) else document
    levels = {'error': 'HIGH', 'warning': 'MEDIUM', 'info': 'LOW', 'style': 'INFO'}
    return [finding(f"SC{row.get('code')}", row.get('message'), levels.get(row.get('level'), 'UNKNOWN'),
                    clean_path(source, row.get('file', '')), row.get('line'),
                    native_id=f"{row.get('line')}:{row.get('column')}:SC{row.get('code')}") for row in rows]


def retire(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, '--yes', f'retire@{RETIRE_VERSION}', '--path', '.',
         '--outputformat', 'json', '--exitwith', '0'], cwd=source, text=True,
        capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0})
    document = json.loads(completed.stdout or '[]')
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    findings = []
    for file_result in document if isinstance(document, list) else document.get('data', []):
        safe = clean_path(source, file_result.get('file', 'package.json'))
        for component in file_result.get('results', []):
            component_name = component.get('component', 'javascript-library')
            component_version = component.get('version', '')
            for vulnerability in component.get('vulnerabilities', []):
                identifiers = vulnerability.get('identifiers') or {}
                rule = next(iter(identifiers.get('CVE', []) or identifiers.get('githubID', []) or []), 'retirejs-vulnerability')
                native_severity = vulnerability.get('severity', 0) or 0
                if isinstance(native_severity, str) and not native_severity.replace('.', '', 1).isdigit():
                    severity = {'critical': 'CRITICAL', 'high': 'HIGH', 'medium': 'MEDIUM',
                                'moderate': 'MEDIUM', 'low': 'LOW'}.get(native_severity.lower(), 'UNKNOWN')
                else:
                    severity = 'HIGH' if float(native_severity) >= 7 else 'MEDIUM'
                information = vulnerability.get('info') or [f'{component_name} {component_version} is vulnerable.']
                message = information[0] if isinstance(information, list) else information
                findings.append(finding(rule, message,
                                        severity, safe, 1, native_id=f'{component_name}@{component_version}:{rule}'))
    return findings


def pytype(executable: list[str], source: Path, native: Path) -> list[dict]:
    version = f'{sys.version_info.major}.{sys.version_info.minor}'
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(('PYTHON', 'TYPESHED_HOME'))}
    with tempfile.TemporaryDirectory(prefix='analysis-pytype-') as directory:
        work = Path(directory)
        snapshot = work / 'source'
        snapshot.mkdir()
        stage_python_sources(source, snapshot)
        files = sorted(snapshot.rglob('*.py'), key=lambda path: (-path.stat().st_size, path))
        if len(files) > 1000:
            raise ScannerInputLimitError('Pytype exceeds its 1,000-file input limit')
        staged_paths = {path.relative_to(snapshot).as_posix() for path in [*files, *snapshot.rglob('*.pyi')]}
        snapshot_prefix = snapshot.as_posix() + '/'
        roots = [candidate for candidate in (snapshot, snapshot / 'src', snapshot / 'backend')
                 if candidate.is_dir()]
        pythonpath = os.pathsep.join(map(str, roots))
        deadline = time.monotonic() + 20 * 60

        def analyze_file(indexed: tuple[int, Path]) -> tuple[list[dict], str | None, bool]:
            index, file = indexed
            report = work / f'file-{index}.csv'
            # Pytype merges adjacent arguments that do not start with a dash.
            base = [*executable, '--check', '--color=never', f'--python_version={version}',
                    f'--pythonpath={pythonpath}', f'--output-errors-csv={report}']
            incomplete_reason = 'time-limit'
            for timeout, quick in ((180, False), (300, False), (180, True)):
                command = [*base, *(['--quick'] if quick else []), str(file)]
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return [], 'job-time-limit', False
                try:
                    completed = subprocess.run(
                        command, cwd=work, env=env, capture_output=True, text=True, encoding='utf-8',
                        errors='replace', check=False, timeout=min(timeout, remaining), stdin=subprocess.DEVNULL,
                    )
                    if completed.returncode in {0, 1} and not report.is_file():
                        incomplete_reason = 'missing-report'
                        continue
                    break
                except subprocess.TimeoutExpired:
                    incomplete_reason = 'time-limit'
                    report.unlink(missing_ok=True)
                except OSError:
                    return [], 'launch-error', False
            else:
                return [], incomplete_reason, False
            try:
                validate_process(completed, {0, 1})
            except ScannerProcessError:
                return [], f'process-exit-{completed.returncode}', False
            except ValueError:
                return [], 'process-output-limit', False
            if not report.is_file():
                return [], 'missing-report', False
            if report.stat().st_size > MAX_NATIVE_BYTES:
                return [], 'report-size-limit', False
            rows = []
            try:
                with report.open(encoding='utf-8', newline='') as stream:
                    for name, line, rule, message, _details in csv.reader(stream):
                        location = name.replace('\\', '/').removeprefix(snapshot_prefix).removeprefix('./')
                        if location not in staged_paths:
                            return [], 'invalid-location', False
                        rows.append({'file': location, 'line': int(line or 0),
                                     'rule': rule, 'message': message,
                                     'severity': 'LOW' if completed.returncode == 0 else 'MEDIUM'})
            except (OSError, ValueError, csv.Error):
                return [], 'invalid-report', False
            # The CLI emits warning rows with exit status zero.
            if completed.returncode == 1 and not rows:
                return [], 'missing-diagnostics', False
            return rows, None, quick

        evidence = []
        incomplete = []
        quick_checked = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            for path, (rows, reason, quick) in zip(files, pool.map(analyze_file, enumerate(files))):
                relative = path.relative_to(snapshot).as_posix()
                evidence.extend(rows)
                if reason:
                    incomplete.append({'file': relative, 'reason': reason})
                if quick:
                    quick_checked.append(relative)
    evidence.sort(key=lambda item: (item['file'], item['line'], item['rule'], item['message']))
    document: list | dict = evidence
    if incomplete or quick_checked:
        document = {'diagnostics': evidence, 'incomplete_files': incomplete,
                    'quick_checked_files': sorted(quick_checked)}
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    if incomplete:
        raise ScannerPartialEvidenceError(f'Pytype could not check {len(incomplete)} of {len(files)} Python files.')
    return [finding(item['rule'], item['message'], item['severity'], item['file'], item['line'])
            for item in evidence]


def mypy(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, '--namespace-packages', '--explicit-package-bases',
         '--exclude', r'^tests/scanner_benchmark/',
         '--output=json', '--show-error-codes', '.'], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    rows = [json.loads(line) for line in completed.stdout.splitlines() if line.strip()]
    native.write_text(json.dumps(rows, sort_keys=True), encoding='utf-8')
    return [finding(row.get('code') or 'mypy', row.get('message'),
                    'MEDIUM' if row.get('severity') == 'error' else 'LOW',
                    clean_path(source, row.get('file', '')), row.get('line'),
                    native_id=f"{row.get('line')}:{row.get('column')}:{row.get('code')}")
            for row in rows]


def pylint(executable: list[str], source: Path, native: Path) -> list[dict]:
    files = sorted(path for path in source.rglob('*.py')
                   if not any(part in {'.git', '.venv', 'venv', 'node_modules'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('pylint source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, '--output-format=json2', '--reports=no', '--disable=all',
        '--enable=undefined-variable,used-before-assignment', *map(str, files)], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, set(range(0, 32)))
    document = json.loads(completed.stdout or '{}')
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    levels = {'fatal': 'CRITICAL', 'error': 'HIGH', 'warning': 'MEDIUM',
              'refactor': 'LOW', 'convention': 'INFO', 'info': 'INFO'}
    return [finding(row.get('messageId') or row.get('symbol'), row.get('message'),
                    levels.get(str(row.get('type', '')).lower(), 'UNKNOWN'),
                    clean_path(source, row.get('absolutePath') or row.get('path', '')),
                    row.get('line'), native_id=f"{row.get('line')}:{row.get('column')}:{row.get('symbol')}")
            for row in document.get('messages', [])]


def deptry(executable: list[str], source: Path, native: Path) -> list[dict]:
    report = native.parent / 'deptry.json'
    completed = subprocess.run(
        [*executable, '.', '--json-output', str(report)], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(report.read_text(encoding='utf-8')) if report.exists() else []
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    rows = document.get('violations', []) if isinstance(document, dict) else document
    findings = []
    for row in rows:
        location = row.get('location') or {}
        path = location.get('path') or row.get('file') or row.get('module', 'pyproject.toml')
        findings.append(finding(row.get('error_code') or row.get('code') or 'deptry',
                                row.get('message') or row.get('error'), 'MEDIUM',
                                clean_path(source, path), location.get('line') or row.get('line'),
                                native_id=row.get('module') or row.get('dependency')))
    return findings


def basedpyright(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, '--outputjson', '.'], cwd=source, text=True, capture_output=True,
        timeout=600, check=False, shell=False, env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(completed.stdout or '{}')
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    levels = {'error': 'HIGH', 'warning': 'MEDIUM', 'information': 'INFO'}
    findings = []
    for row in document.get('generalDiagnostics', []):
        position = (row.get('range') or {}).get('start') or {}
        findings.append(finding(row.get('rule') or 'basedpyright', row.get('message'),
                                levels.get(row.get('severity'), 'UNKNOWN'),
                                clean_path(source, row.get('file', '')), int(position.get('line', 0)) + 1,
                                native_id=f"{position.get('line')}:{position.get('character')}:{row.get('rule')}"))
    return findings


def oxlint(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, '--format=json', '--allow', 'correctness', '--deny', 'no-undef', '.'], cwd=source,
        text=True, capture_output=True,
        timeout=600, check=False, shell=False, env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(completed.stdout or '[]')
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    rows = document.get('diagnostics', []) if isinstance(document, dict) else document
    findings = []
    for row in rows:
        labels = row.get('labels') or []
        label = labels[0] if labels else {}
        location = label.get('span') or row.get('span') or {}
        findings.append(finding(row.get('code') or 'oxlint', row.get('message'), 'MEDIUM',
                                clean_path(source, row.get('filename') or location.get('file', '')),
                                location.get('line') or row.get('line'), native_id=row.get('code')))
    return findings


def biome(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, 'lint', '--reporter=json', '.'], cwd=source, text=True, capture_output=True,
        timeout=600, check=False, shell=False, env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(completed.stdout or '{}')
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    findings = []
    for row in document.get('diagnostics', []):
        location = row.get('location') or {}
        start = location.get('start') or {}
        advice = row.get('description') or row.get('message') or 'Biome diagnostic retained.'
        findings.append(finding(row.get('category') or 'biome', advice, 'MEDIUM',
                                clean_path(source, location.get('path', '')), start.get('line') or 0,
                                native_id=f"{start.get('line') or 0}:{start.get('column') or 0}:{row.get('category')}"))
    return findings


def knip(executable: list[str], source: Path, native: Path) -> list[dict]:
    source = source.resolve()
    ignored = {'.git', 'node_modules', 'dist', 'build', 'vendor'}
    suffixes = {'.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.mts', '.cts', '.html'}
    selected = sorted(path for path in source.rglob('*') if path.is_file() and not path.is_symlink()
                      and path.resolve().is_relative_to(source)
                      and ignored.isdisjoint(path.relative_to(source).parts)
                      and (path.name == 'package.json' or
                           (path.suffix in suffixes and 'config' not in path.stem.split('.'))))
    manifests = [path for path in selected if path.name == 'package.json']
    if not manifests:
        native.write_text('[]', encoding='utf-8')
        return []
    if (len(selected) > 10_000 or len(manifests) > 50
            or sum(path.stat().st_size for path in selected) > 50_000_000):
        raise ScannerInputLimitError('Knip exceeds its file, package, or snapshot size limit.')
    roots = [source] if source / 'package.json' in manifests else sorted({path.parent for path in manifests})
    package_fields = {'name', 'type', 'main', 'module', 'exports', 'bin', 'workspaces', 'private'}
    original_paths = {path.relative_to(source).as_posix() for path in selected}
    findings = {}
    with tempfile.TemporaryDirectory(prefix='analysis-knip-') as directory:
        work = Path(directory)
        snapshot = work / 'source'
        config = work / 'knip.json'
        config.write_text(json.dumps({'entry': ['index.{js,jsx,ts,tsx,mjs,cjs}',
                                               'src/{index,main}.{js,jsx,ts,tsx,mjs,cjs}']}), encoding='utf-8')
        for path in selected:
            staged = snapshot / path.relative_to(source)
            staged.parent.mkdir(parents=True, exist_ok=True)
            if path.name == 'package.json':
                package = json.loads(path.read_text(encoding='utf-8-sig'))
                staged.write_text(json.dumps({key: value for key, value in package.items()
                                              if key in package_fields}), encoding='utf-8')
            else:
                shutil.copyfile(path, staged)
        for root in roots:
            package_root = snapshot / root.relative_to(source)
            completed = subprocess.run(
                [*executable, '--config', str(config), '--reporter', 'json', '--include', 'files,exports',
                 '--no-exit-code'], cwd=package_root, text=True, encoding='utf-8',
                capture_output=True, timeout=90, check=False, shell=False,
                env={**os.environ, 'NO_COLOR': '1', 'CI': '1'},
            )
            validate_process(completed, {0})
            document = json.loads(completed.stdout)
            for issue in document['issues']:
                relative = clean_path(snapshot, str(package_root / issue['file']))
                if relative not in original_paths:
                    raise ScannerEvidenceError('Knip reported a file outside the staged package source.')
                for kind in ('files', 'exports'):
                    for row in issue.get(kind, []):
                        name, line = row['name'], row.get('line')
                        key = (relative, kind, name, int(line or 0))
                        findings[key] = finding(f'knip-{kind}', f'Unused {kind}: {name}',
                                                'LOW', relative, line, native_id=f'{kind}:{name}')
    evidence = [findings[key] for key in sorted(findings)]
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return evidence


def npm_audit(executable: list[str], source: Path, native: Path) -> list[dict]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    locks = {}
    for lock in sorted(source.rglob('*.json')):
        if (lock.name not in {'package-lock.json', 'npm-shrinkwrap.json'} or lock.is_symlink()
                or not lock.is_file() or not ignored.isdisjoint(lock.relative_to(source).parts)):
            continue
        if lock.parent not in locks or lock.name == 'npm-shrinkwrap.json':
            locks[lock.parent] = lock
    if len(locks) > 100:
        raise ScannerInputLimitError('npm audit supports up to 100 npm lockfiles per revision.')
    evidence = []
    findings = []
    levels = {'info': 'INFO', 'low': 'LOW', 'moderate': 'MEDIUM', 'high': 'HIGH', 'critical': 'CRITICAL'}
    with tempfile.TemporaryDirectory(prefix='analysis-npm-audit-') as folder:
        work = Path(folder)
        user_config, global_config = work / 'npm-user.conf', work / 'npm-global.conf'
        user_config.touch()
        global_config.touch()
        environment = {key: value for key, value in os.environ.items()
                       if not key.lower().startswith('npm_config_')
                       and key.upper() not in {'NPM_TOKEN', 'NODE_AUTH_TOKEN'}}
        environment.update(NPM_CONFIG_USERCONFIG=str(user_config),
                           NPM_CONFIG_GLOBALCONFIG=str(global_config),
                           NPM_CONFIG_REGISTRY='https://registry.npmjs.org/',
                           NPM_CONFIG_IGNORE_SCRIPTS='true')
        for index, lock in enumerate(locks.values()):
            manifest = lock.parent / 'package.json'
            if manifest.is_symlink() or not manifest.is_file():
                raise ValueError('npm audit requires a regular package manifest beside its lockfile')
            if lock.stat().st_size > 10_000_000 or manifest.stat().st_size > 1_000_000:
                raise ScannerInputLimitError('npm audit manifest or lockfile exceeds the input size limit.')
            staged = work / str(index)
            staged.mkdir()
            shutil.copyfile(manifest, staged / manifest.name)
            shutil.copyfile(lock, staged / lock.name)
            completed = subprocess.run(
                [*executable, 'audit', '--json', '--package-lock-only', '--audit-level', 'info'],
                cwd=staged, env=environment, text=True, encoding='utf-8', capture_output=True,
                timeout=90, check=False, shell=False,
            )
            validate_process(completed, {0, 1})
            report = json.loads(completed.stdout)
            if report.get('auditReportVersion') != 2 or 'error' in report:
                raise ValueError('npm audit did not return a complete vulnerability report')
            vulnerabilities = report['vulnerabilities']
            if len(vulnerabilities) != report['metadata']['vulnerabilities']['total']:
                raise ValueError('npm audit vulnerability totals do not match its reports')
            if bool(vulnerabilities) != (completed.returncode == 1):
                raise ValueError('npm audit status does not match its vulnerability results')
            file = lock.relative_to(source).as_posix()
            for package, issue in sorted(vulnerabilities.items()):
                severity = levels[issue['severity']]
                advisories = sorted(({'id': entry['source'], 'title': entry['title'],
                                      'severity': levels[entry['severity']]}
                                     for entry in issue['via'] if isinstance(entry, dict)),
                                    key=lambda advisory: str(advisory['id']))
                dependencies = sorted(entry for entry in issue['via'] if isinstance(entry, str))
                evidence.append({'file': file, 'package': package, 'severity': severity,
                                 'range': issue['range'], 'advisories': advisories,
                                 'affected_dependencies': dependencies})
                for advisory in advisories:
                    rule = f"npm-advisory:{advisory['id']}"
                    findings.append(finding(rule, f"{package}: {advisory['title']}", advisory['severity'],
                                            file, 0, native_id=package))
                if not advisories:
                    description = f"{package} depends on affected npm packages: {', '.join(dependencies)}."
                    findings.append(finding('npm-meta-vulnerability', description, severity, file,
                                            0, native_id=package))
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return findings


def lockfile_lint(executable: list[str], source: Path, native: Path) -> list[dict]:
    lockfiles = sorted(source.rglob('package-lock.json'))
    if len(lockfiles) > 100:
        raise ValueError('lockfile inventory exceeds the bounded file limit')
    findings = []
    documents = []
    for path in lockfiles:
        completed = subprocess.run(
            [*executable, '--path', clean_path(source, str(path)), '--type', 'npm', '--validate-https',
             '--allowed-hosts', 'npm', '--format', 'plain'], cwd=source, text=True,
            capture_output=True, timeout=600, check=False, shell=False,
            env={**os.environ, 'NO_COLOR': '1'},
        )
        validate_process(completed, {0, 1})
        output = '\n'.join(value for value in (completed.stdout, completed.stderr) if value).strip()
        documents.append({'lockfile': clean_path(source, str(path)), 'output': output})
        if completed.returncode:
            findings.append(finding('lockfile-policy', output or 'Lockfile policy violation detected.',
                                    'HIGH', clean_path(source, str(path)), 1,
                                    native_id=clean_path(source, str(path))))
    native.write_text(json.dumps(documents, sort_keys=True), encoding='utf-8')
    return findings


def fawltydeps(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, '--check-undeclared', '--json', '.'], cwd=source, text=True,
        capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 3})
    document = json.loads(completed.stdout or '{}')
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    findings = []
    for row in document.get('undeclared_deps') or []:
        references = row.get('references') or [{}]
        for reference in references:
            path = reference.get('path') or 'pyproject.toml'
            candidates = ', '.join(row.get('candidates') or [])
            suffix = f' Candidate packages: {candidates}.' if candidates else ''
            findings.append(finding('undeclared-dependency',
                                    f"Import {row.get('name', 'unknown')} is not declared.{suffix}",
                                    'MEDIUM', clean_path(source, str(path)), reference.get('lineno'),
                                    native_id=str(row.get('name') or 'unknown')))
    return findings


def picklescan(executable: list[str], source: Path, native: Path) -> list[dict]:
    del executable
    from picklescan.scanner import SafetyLevel, scan_file_path  # pyright: ignore[reportMissingImports]

    suffixes = {'.pkl', '.pickle', '.joblib', '.pt', '.pth', '.bin', '.npy', '.npz'}
    files = sorted(path for path in source.rglob('*') if path.is_file() and path.suffix.lower() in suffixes
                   and not any(part in {'.git', '.venv', 'venv', 'node_modules'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('PickleScan artifact inventory exceeds the bounded file limit')
    documents = []
    findings = []
    for path in files:
        result = scan_file_path(path, strict=False)
        # PickleScan deliberately retains dangerous globals found before a
        # trailing parse error (for example, concatenated or partially broken
        # pickle streams). Preserve those security findings; only fail when the
        # scanner reports an error without any evidence to normalize.
        if result.scan_err and not result.globals:
            raise RuntimeError(f'PickleScan could not safely parse {clean_path(source, str(path))}')
        rows = [{'module': item.module, 'name': item.name, 'safety': item.safety.value}
                for item in result.globals]
        safe = clean_path(source, str(path))
        documents.append({'file': safe, 'globals': rows, 'scan_error': result.scan_err})
        for row in rows:
            if row['safety'] == SafetyLevel.Innocuous.value:
                continue
            severity = 'HIGH' if row['safety'] == SafetyLevel.Dangerous.value else 'MEDIUM'
            native_id = f"{row['module']}.{row['name']}"
            findings.append(finding(f"pickle-{row['safety']}",
                                    f"Pickle references {native_id}, classified {row['safety']}.",
                                    severity, safe, 1, native_id=native_id))
    native.write_text(json.dumps(documents, sort_keys=True), encoding='utf-8')
    return findings


def fickling(executable: list[str], source: Path, native: Path) -> list[dict]:
    files = sorted(path for path in source.rglob('*') if path.is_file()
                   and path.suffix.lower() in {'.pkl', '.pickle'}
                   and not any(part in {'.git', '.venv', 'venv', 'node_modules'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('Fickling artifact inventory exceeds the bounded file limit')
    documents = []
    findings = []
    for index, path in enumerate(files):
        report = native.parent / f'fickling-{index}.json'
        completed = subprocess.run(
            [*executable, '--check-safety', '--json-output', str(report), str(path)], cwd=source,
            text=True, capture_output=True, timeout=600, check=False, shell=False,
            env={**os.environ, 'NO_COLOR': '1'},
        )
        validate_process(completed, {0, 1})
        document = json.loads(report.read_text(encoding='utf-8')) if report.exists() else {}
        safe = clean_path(source, str(path))
        documents.append({'file': safe, 'analysis': document})
        severity_name = str(document.get('severity') or '').upper()
        if completed.returncode or severity_name not in {'', 'LIKELY_SAFE'}:
            severity = ('CRITICAL' if 'OVERTLY_MALICIOUS' in severity_name else
                        'HIGH' if 'UNSAFE' in severity_name or 'MALICIOUS' in severity_name else 'MEDIUM')
            message = document.get('analysis') or 'Fickling reported an unsafe pickle artifact.'
            findings.append(finding(f'fickling-{severity_name.lower() or "unsafe"}', message,
                                    severity, safe, 1, native_id=severity_name or 'unsafe'))
    native.write_text(json.dumps(documents, sort_keys=True), encoding='utf-8')
    return findings


def secretlint(executable: list[str], source: Path, native: Path) -> list[dict]:
    config = native.parent / 'secretlint.json'
    config.write_text(json.dumps({'rules': [{'id': '@secretlint/secretlint-rule-preset-recommend'}]}),
                      encoding='utf-8')
    report = native.parent / 'secretlint-report.json'
    completed = subprocess.run(
        [*executable, '**/*', '--format=json', f'--output={report}', f'--secretlintrc={config}',
         '--no-color', '--no-terminalLink'], cwd=source, text=True, capture_output=True,
        timeout=600, check=False, shell=False, env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0})
    document = json.loads(report.read_text(encoding='utf-8')) if report.exists() else []
    sanitized = []
    findings = []
    for file_result in document:
        safe = clean_path(source, file_result.get('filePath') or file_result.get('fileName') or '')
        messages = []
        native_ids: set[str] = set()
        for row in file_result.get('messages') or []:
            raw_location = row.get('loc')
            location = raw_location if isinstance(raw_location, dict) else {}
            raw_location_start = location.get('start')
            location_start = raw_location_start if isinstance(raw_location_start, dict) else {}
            native_line = row.get('line')
            if not isinstance(native_line, int) or isinstance(native_line, bool) or native_line <= 0:
                native_line = location_start.get('line')
            native_column = row.get('column')
            if not isinstance(native_column, int) or isinstance(native_column, bool) or native_column < 0:
                native_column = location_start.get('column')
            has_location = (isinstance(native_line, int) and not isinstance(native_line, bool)
                            and native_line > 0)
            start_line = native_line if has_location else 0
            safe_column = (native_column if isinstance(native_column, int)
                           and not isinstance(native_column, bool) and native_column >= 0 else None)
            public = {key: row.get(key) for key in ('ruleId', 'message', 'severity')}
            public.update({'line': start_line or None, 'column': safe_column})
            messages.append(public)
            native_severity = row.get('severity')
            severity = {2: 'HIGH', 1: 'MEDIUM', 'error': 'HIGH', 'warning': 'MEDIUM',
                        'info': 'INFO'}.get(native_severity)
            if severity is None:
                raise ValueError('Secretlint reported an unsupported native severity')
            stable_public_evidence = f'{row.get("ruleId")}\0{row.get("message")}'
            evidence_hash = hashlib.sha256(stable_public_evidence.encode()).hexdigest()[:24]
            if has_location:
                column_id = safe_column if safe_column is not None else 'unknown'
                native_id = f'{start_line}:{column_id}:{row.get("ruleId")}:{evidence_hash}'
            else:
                native_id = f'unknown-location:{row.get("ruleId")}:{evidence_hash}'
            if native_id in native_ids:
                raise ScannerEvidenceError(
                    'Secretlint returned indistinguishable findings without unique native evidence.')
            native_ids.add(native_id)
            findings.append(finding(row.get('ruleId') or 'secretlint', row.get('message'), severity,
                                    safe, start_line,
                                    native_id=native_id))
        sanitized.append({'file': safe, 'messages': messages})
    native.write_text(json.dumps(sanitized, sort_keys=True), encoding='utf-8')
    return findings


def openapi_documents(source: Path) -> list[Path]:
    names = {'openapi.json', 'openapi.yaml', 'openapi.yml', 'swagger.json', 'swagger.yaml', 'swagger.yml'}
    return sorted(path for path in source.rglob('*') if path.is_file() and path.name.lower() in names)


def spectral(executable: list[str], source: Path, native: Path) -> list[dict]:
    files = openapi_documents(source)
    if len(files) > 1000:
        raise ValueError('Spectral API document inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    ruleset = native.parent / 'spectral-ruleset.yaml'
    ruleset.write_text('extends: ["spectral:oas"]\n', encoding='utf-8')
    completed = subprocess.run(
        [*executable, 'lint', '--ruleset', str(ruleset), '--format', 'json', '--quiet',
         *map(str, files)], cwd=source, text=True, capture_output=True, timeout=600,
        check=False, shell=False, env={**os.environ, 'NO_COLOR': '1', 'DO_NOT_TRACK': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(completed.stdout or '[]')
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    levels = {0: 'CRITICAL', 1: 'HIGH', 2: 'MEDIUM', 3: 'LOW'}
    findings = []
    for row in document:
        position = (row.get('range') or {}).get('start') or {}
        findings.append(finding(row.get('code') or 'spectral', row.get('message'),
                                levels.get(row.get('severity'), 'UNKNOWN'),
                                clean_path(source, row.get('source') or ''),
                                int(position.get('line', 0)) + 1,
                                native_id=f"{position.get('line')}:{position.get('character')}:{row.get('code')}"))
    return findings


def vacuum(executable: list[str], source: Path, native: Path, documents: list[Path]) -> list[dict]:
    if len(documents) > 100:
        raise ScannerInputLimitError('Vacuum OpenAPI inventory exceeds its bounded file limit')
    npm, node = shutil.which('npm'), shutil.which('node')
    if not npm or not node:
        raise RuntimeError('Vacuum reference bundling requires Node.js and npm')
    source = source.resolve()
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith(('VACUUM_', 'NODE_OPTIONS', 'NODE_PATH', 'NPM_CONFIG_', 'NODE_AUTH_TOKEN'))}
    evidence = []
    with tempfile.TemporaryDirectory(prefix='analysis-vacuum-') as directory:
        work = Path(directory)
        installed = subprocess.run(
            [npm, 'install', '--prefix', '.', '--no-save', '--no-package-lock',
             '--ignore-scripts', '--no-audit', '--no-fund', '--', OPENAPI_REF_PARSER],
            cwd=work, env=env, capture_output=True, text=True, encoding='utf-8',
            timeout=180, check=False,
        )
        validate_process(installed, {0})
        bundler = work / 'bundle_openapi.mjs'
        shutil.copyfile(Path(__file__).with_name(bundler.name), bundler)
        config = work / 'vacuum.yaml'
        config.write_text('{}\n', encoding='utf-8')
        for document in documents:
            file = document.resolve().relative_to(source).as_posix()
            bundled = work / 'bundled.json'
            bundle = subprocess.run(
                [node, str(bundler), str(source), str(document.resolve()), str(bundled)],
                cwd=work, env=env, capture_output=True, text=True, encoding='utf-8', timeout=60, check=False,
            )
            if bundle.returncode:
                raise ScannerInputLimitError('Vacuum could not safely bundle one or more OpenAPI documents')
            validate_process(bundle, {0})
            linked = json.loads(bundle.stdout)['files'] > 1
            if not linked:
                # Preserve original line numbers when no other source file was read.
                shutil.copyfile(document, bundled.with_suffix(document.suffix))
            selected = bundled if linked else bundled.with_suffix(document.suffix)
            scan = subprocess.run(
                [*executable, 'spectral-report', '--stdout', '--no-style', '--remote=false',
                 '--config', str(config), str(selected)],
                cwd=work, env=env, capture_output=True, text=True, encoding='utf-8', timeout=90, check=False,
            )
            validate_process(scan, {0})
            for item in json.loads(scan.stdout):
                start = (item.get('range') or {}).get('start') or {}
                evidence.append({'file': file, 'rule': item.get('code') or 'vacuum',
                                 'message': item.get('message'), 'severity': item.get('severity'),
                                 'line': 0 if linked else int(start.get('line', -1)) + 1,
                                 'path': item.get('path') or [], 'linked': linked})
    evidence.sort(key=lambda item: (item['file'], item['line'], item['rule'], json.dumps(item['path'])))
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    levels = {0: 'HIGH', 1: 'MEDIUM', 2: 'LOW', 3: 'INFO'}
    return [finding(item['rule'], item['message'], levels.get(item['severity'], 'UNKNOWN'),
                    item['file'], item['line'], native_id=json.dumps(item['path'])) for item in evidence]


def markdownlint(executable: list[str], source: Path, native: Path) -> list[dict]:
    config = native.parent / 'markdownlint-cli2.jsonc'
    report = native.parent / 'markdownlint-results.json'
    config.write_text(json.dumps({'noBanner': True, 'noProgress': True,
                                  'outputFormatters': [['markdownlint-cli2-formatter-json',
                                                        {'name': str(report)}]]}), encoding='utf-8')
    completed = subprocess.run(
        [*executable, '**/*.md', '#node_modules', '#.git', '--config', str(config)], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(report.read_text(encoding='utf-8')) if report.exists() else []
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    return [finding((row.get('ruleNames') or ['markdownlint'])[0], row.get('ruleDescription'),
                    'LOW', clean_path(source, row.get('fileName') or ''), row.get('lineNumber'),
                    native_id=f"{row.get('lineNumber')}:{(row.get('ruleNames') or ['markdownlint'])[0]}")
            for row in document]


def jscpd(executable: list[str], source: Path, native: Path) -> list[dict]:
    report_root = native.parent / 'jscpd-report'
    completed = subprocess.run(
        [*executable, '.', '--reporters', 'sarif', '--output', str(report_root), '--min-lines', '3',
         '--min-tokens', '20', '--threshold', '0', '--silent'], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    reports = list(report_root.glob('*.sarif'))
    document = json.loads(reports[0].read_text(encoding='utf-8')) if reports else {'runs': []}
    native.write_text(json.dumps(document, sort_keys=True), encoding='utf-8')
    findings = []
    for run in document.get('runs') or []:
        for row in run.get('results') or []:
            location = ((row.get('locations') or [{}])[0].get('physicalLocation') or {})
            artifact = (location.get('artifactLocation') or {}).get('uri') or ''
            region = location.get('region') or {}
            message = (row.get('message') or {}).get('text') or 'Duplicated code detected.'
            findings.append(finding(row.get('ruleId') or 'jscpd-duplicate', message, 'LOW',
                                    clean_path(source, artifact), region.get('startLine'),
                                    native_id=row.get('partialFingerprints', {}).get('primaryLocationLineHash')
                                    or row.get('ruleId')))
    return findings


def flake8_plugin(executable: list[str], source: Path, native: Path, select: str) -> list[dict]:
    files = sorted(path for path in source.rglob('*.py')
                   if not any(part in {'.git', '.venv', 'venv', 'node_modules'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('flake8 source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, '--isolated', '--select', select,
         '--format=%(path)s:%(row)d:%(col)d:%(code)s:%(text)s', *map(str, files)],
        cwd=source, text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    rows = []
    findings = []
    for line in completed.stdout.splitlines():
        parts = line.rsplit(':', 4)
        if len(parts) != 5 or not parts[1].isdigit() or not parts[2].isdigit():
            continue
        path, row, column, code, message = parts
        public = {'file': clean_path(source, path), 'line': int(row), 'column': int(column),
                  'code': code, 'message': message.strip()}
        rows.append(public)
        findings.append(finding(code, message.strip(), 'MEDIUM', public['file'], row,
                                native_id=f'{row}:{column}:{code}'))
    native.write_text(json.dumps(rows, sort_keys=True), encoding='utf-8')
    return findings


def flake8_bugbear(executable: list[str], source: Path, native: Path) -> list[dict]:
    return flake8_plugin(executable, source, native, 'B')


def dlint(executable: list[str], source: Path, native: Path) -> list[dict]:
    return flake8_plugin(executable, source, native, 'DUO')


def dodgy(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, '--zero-exit'], cwd=source, text=True, capture_output=True,
        timeout=600, check=False, shell=False, env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0})
    document = json.loads(completed.stdout or '{"warnings": []}')
    sanitized = []
    findings = []
    for row in document.get('warnings') or []:
        path = clean_path(source, row.get('path') or row.get('filename') or '')
        line = row.get('line') or row.get('line_number') or 0
        code = row.get('code') or row.get('key') or 'dodgy-hardcoded-value'
        message = row.get('message') or 'Dodgy detected a potentially hardcoded sensitive value.'
        sanitized.append({'path': path, 'line': line, 'code': code, 'message': message})
        findings.append(finding(code, message, 'HIGH', path, line,
                                native_id=f'{line}:{code}'))
    native.write_text(json.dumps({'warnings': sanitized}, sort_keys=True), encoding='utf-8')
    return findings


def interrogate(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, '-vv', '--fail-under', '100', '--no-color', '.'], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    native.write_text(completed.stdout, encoding='utf-8')
    findings = []
    current_file = ''
    for line in completed.stdout.splitlines():
        stripped = line.strip()
        if not stripped.startswith('|') or not stripped.endswith('|'):
            continue
        cells = [cell.strip() for cell in stripped.strip('|').split('|')]
        if len(cells) != 2 or cells[1] != 'MISSED':
            continue
        label = cells[0]
        if label.endswith(' (module)'):
            current_file = clean_path(source, label.removesuffix(' (module)'))
            findings.append(finding('missing-module-docstring', 'Python module is missing a docstring.',
                                    'LOW', current_file, 1, native_id='1:module'))
            continue
        name, marker, line_label = label.rpartition(' (L')
        if not marker or not line_label.endswith(')') or not line_label[:-1].isdigit() or not current_file:
            continue
        line_number = line_label[:-1]
        findings.append(finding('missing-docstring', f'{name} is missing a docstring.', 'LOW',
                                current_file, line_number,
                                native_id=f'{line_number}:{name[:80]}'))
    return findings


def depcheck(executable: list[str], source: Path, native: Path) -> list[dict]:
    completed = subprocess.run(
        [*executable, '.', '--json'], cwd=source, text=True, capture_output=True,
        timeout=600, check=False, shell=False, env={**os.environ, 'NO_COLOR': '1'},
    )
    # Depcheck intentionally exits -1 when it reports dependency problems. Node
    # exposes that as 255 on POSIX and 2^32-1 on Windows.
    validate_process(completed, {0, -1, 255, 4_294_967_295})
    document = json.loads(completed.stdout or '{}')
    public = {
        'dependencies': document.get('dependencies') or [],
        'devDependencies': document.get('devDependencies') or [],
        'missing': document.get('missing') or {},
        'invalidFiles': sorted((document.get('invalidFiles') or {}).keys()),
        'invalidDirs': sorted((document.get('invalidDirs') or {}).keys()),
    }
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    findings = []
    for group in ('dependencies', 'devDependencies'):
        for dependency in public[group]:
            findings.append(finding('unused-dependency',
                                    f'{dependency} is declared but unused ({group}).', 'LOW',
                                    'package.json', 1, native_id=f'{group}:{dependency}'))
    for dependency, files in public['missing'].items():
        for file in files or ['package.json']:
            safe = clean_path(source, file)
            findings.append(finding('missing-dependency',
                                    f'{dependency} is imported but not declared.', 'MEDIUM',
                                    safe, 1, native_id=f'{dependency}:{safe}'))
    for file in public['invalidFiles']:
        findings.append(finding('invalid-source-file', 'Depcheck could not parse this source file.',
                                'LOW', clean_path(source, file), 1, native_id=file))
    for directory in public['invalidDirs']:
        findings.append(finding('invalid-source-directory', 'Depcheck could not inspect this directory.',
                                'LOW', clean_path(source, directory), 1, native_id=directory))
    return findings


def madge(executable: list[str], source: Path, native: Path) -> list[dict]:
    files = sorted(path for path in source.rglob('*') if path.is_file()
                   and path.suffix.lower() in {'.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx'}
                   and not any(part in {'.git', 'node_modules', 'dist', 'build'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('madge source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, '--circular', '--json', '--no-spinner', *map(str, files)], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(completed.stdout or '[]')
    cycles = [[clean_path(source, item) for item in cycle] for cycle in document]
    native.write_text(json.dumps(cycles, sort_keys=True), encoding='utf-8')
    return [finding('circular-dependency', f"Circular dependency: {' -> '.join(cycle)}.",
                    'MEDIUM', cycle[0], 1, native_id='->'.join(cycle))
            for cycle in cycles if cycle]


def dependency_cruiser(executable: list[str], source: Path, native: Path) -> list[dict]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'vendor'}
    suffixes = {'.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx'}
    files = sorted(path for path in source.rglob('*')
                   if path.suffix.lower() in suffixes and not path.is_symlink() and path.is_file()
                   and ignored.isdisjoint(path.relative_to(source).parts))
    if len(files) > 5000:
        raise ValueError('dependency-cruiser source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    config = native.parent / 'dependency-cruiser.json'
    config.write_text(json.dumps({
        'forbidden': [{'name': 'circular-dependency', 'severity': 'error',
                       'from': {}, 'to': {'circular': True}}],
        'options': {'doNotFollow': {'path': '(^|/)node_modules(/|$)'}},
    }), encoding='utf-8')
    completed = subprocess.run(
        [*executable, '--config', str(config), '--output-type', 'json',
         '--', *['./' + path.relative_to(source).as_posix() for path in files]],
        cwd=source, text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    violations = json.loads(completed.stdout)['summary']['violations']
    if completed.returncode == 1 and not violations:
        raise RuntimeError('dependency-cruiser failed without rule violations')
    public = []
    findings = []
    for row in violations:
        origin = clean_path(source, row['from'])
        target = clean_path(source, row['to'])
        rule = row['rule']['name']
        public.append({'from': origin, 'to': target, 'rule': rule})
        findings.append(finding(rule, f'Circular dependency from {origin} to {target}.',
                                'MEDIUM', origin, 1, native_id=f'{origin}->{target}'))
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def type_coverage(executable: list[str], source: Path, native: Path) -> list[dict]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'vendor'}
    files = sorted(path for path in source.rglob('*')
                   if path.suffix.lower() in {'.ts', '.tsx'} and not path.is_symlink()
                   and path.is_file() and ignored.isdisjoint(path.relative_to(source).parts))
    if len(files) > 5000:
        raise ValueError('type-coverage source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    config = native.parent / 'type-coverage-tsconfig.json'
    config.write_text(json.dumps({
        'compilerOptions': {'jsx': 'preserve', 'noEmit': True, 'types': []},
        'files': [str(path.resolve()) for path in files],
    }), encoding='utf-8')
    completed = subprocess.run(
        [*executable, '--project', str(config), '--detail', '--json-output', '--show-relative-path'],
        cwd=source, text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0})
    document = json.loads(completed.stdout)
    if not document['succeeded']:
        raise RuntimeError('type-coverage did not produce a coverage result')
    details = []
    findings = []
    for item in document['details']:
        path = clean_path(source, item['filePath'])
        line = int(item['line']) + 1
        column = int(item['character']) + 1
        details.append({'file': path, 'line': line, 'column': column})
        findings.append(finding('uncovered-type', 'Identifier lacks a concrete TypeScript type.',
                                'LOW', path, line, native_id=f'{line}:{column}'))
    native.write_text(json.dumps({'details': details, 'percent': document['percent'],
                                  'totalCount': document['totalCount'],
                                  'correctCount': document['correctCount']}, sort_keys=True),
                      encoding='utf-8')
    return findings


def taplo(executable: list[str], source: Path, native: Path) -> list[dict]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    files = sorted(path for path in source.rglob('*')
                   if path.suffix.lower() == '.toml' and not path.is_symlink()
                   and path.is_file() and ignored.isdisjoint(path.relative_to(source).parts))
    if len(files) > 128:
        raise ValueError('Taplo source inventory exceeds the bounded file limit')
    deadline = time.monotonic() + 480
    public = []
    findings = []
    for path in files:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or path.stat().st_size > 1_000_000:
            raise ValueError('Taplo scan exceeds its time or input size limit')
        completed = subprocess.run(
            [*executable, 'lint', '--no-auto-config', '--no-schema', '--colors', 'never', '-'],
            cwd=native.parent, input=path.read_text(encoding='utf-8'), text=True, encoding='utf-8',
            capture_output=True, timeout=min(30, remaining), check=False, shell=False,
            env={**os.environ, 'RUST_LOG': 'error', 'NO_COLOR': '1'},
        )
        validate_process(completed, {0, 1})
        if completed.returncode == 0:
            continue
        output = completed.stderr + '\n' + completed.stdout
        diagnostics = re.findall(r'(?m)^error: (invalid TOML|conflicting keys)\s*\n[^\n]* -:(\d+):(\d+)', output)
        if not diagnostics:
            raise RuntimeError('Taplo failed without a recognized TOML diagnostic')
        file = clean_path(source, str(path.resolve()))
        for category, line, column in diagnostics:
            rule = 'toml-duplicate-key' if category == 'conflicting keys' else 'toml-syntax'
            public.append({'file': file, 'rule': rule, 'line': int(line), 'column': int(column)})
            findings.append(finding(rule, category, 'MEDIUM', file, line,
                                    native_id=f'{line}:{column}:{rule}'))
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def gitlint(executable: list[str], source: Path, native: Path) -> list[dict]:
    revision = subprocess.run(
        ['git', '--no-replace-objects', 'show', '--no-patch', '--encoding=UTF-8',
         '--format=%B', 'HEAD', '--'],
        cwd=source, text=True, encoding='utf-8', capture_output=True, timeout=30,
        check=False, shell=False,
    )
    validate_process(revision, {0})
    if len(revision.stdout.encode('utf-8')) > 64_000:
        raise ValueError('Commit message exceeds the Gitlint input limit')
    completed = subprocess.run(
        [*executable, '-c', 'general.verbosity=1', '--ignore', 'B5,B6'],
        # Run outside the analyzed repository so a source-owned .gitlint
        # cannot load rules, plugins, or arbitrary code.
        cwd=native.parent, input=revision.stdout, text=True, encoding='utf-8',
        capture_output=True, timeout=30, check=False, shell=False,
    )
    validate_process(completed, set(range(101)))
    lines = [line for line in (completed.stdout + '\n' + completed.stderr).splitlines()
             if line.strip()]
    public = []
    findings = []
    for line in lines:
        match = re.fullmatch(r'(\d+): ([TB]\d+)', line.strip())
        if not match:
            raise RuntimeError('Gitlint returned an unexpected diagnostic')
        line_no, rule = match.groups()
        public.append({'message_line': int(line_no), 'rule': rule})
        findings.append(finding(rule, f'Gitlint rule {rule} on commit message line {line_no}.',
                                'LOW', 'COMMIT_MESSAGE', int(line_no),
                                native_id=f'commit-message:{line_no}:{rule}'))
    if completed.returncode != len(public):
        raise RuntimeError('Gitlint status does not match the retained diagnostics')
    native.write_text(json.dumps({'scope': 'checked-out-commit', 'diagnostics': public},
                                 sort_keys=True), encoding='utf-8')
    return findings


def checkmake(executable: list[str], source: Path, native: Path) -> list[dict]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    files = sorted(path for path in source.rglob('*')
                   if (path.name.lower() in {'makefile', 'gnumakefile'}
                       or path.suffix.lower() in {'.mk', '.make'})
                   and not path.is_symlink() and path.is_file()
                   and ignored.isdisjoint(path.relative_to(source).parts))
    if len(files) > 128 or any(path.stat().st_size > 1_000_000 for path in files):
        raise ValueError('Checkmake source inventory exceeds the bounded input limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    config = native.parent / 'checkmake.ini'
    config.write_text('[minphony]\nrequired = all,clean,test\n', encoding='utf-8')
    completed = subprocess.run(
        [*executable, '--config', str(config), '--output', 'json', '--',
         *[str(path.resolve()) for path in files]],
        cwd=native.parent, text=True, encoding='utf-8', capture_output=True,
        timeout=120, check=False, shell=False,
    )
    validate_process(completed, {0, 1})
    violations = json.loads(completed.stdout or '[]')
    if bool(completed.returncode) != bool(violations):
        raise RuntimeError('Checkmake status does not match the reported violations')
    public = []
    findings = []
    for row in violations:
        file = clean_path(source, row['file_name'])
        rule = row['rule']
        line = row['line_number']
        message = row['violation']
        public.append({'file': file, 'rule': rule, 'line': line, 'message': message})
        findings.append(finding(rule, message, 'LOW', file, line,
                                native_id=f'{line}:{rule}:{message}'))
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def dotenv_linter(executable: list[str], source: Path, native: Path) -> list[dict]:
    names = {'.env.example', '.env.sample', '.env.template', '.env.dist'}
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    files = sorted(path for path in source.rglob('*')
                   if path.name in names and not path.is_symlink() and path.is_file()
                   and ignored.isdisjoint(path.relative_to(source).parts))
    if len(files) > 64 or any(path.stat().st_size > 256_000 for path in files):
        raise ValueError('dotenv-linter source inventory exceeds the bounded input limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, '--plain', '--quiet', 'check', '--',
         *['./' + path.relative_to(source).as_posix() for path in files]],
        cwd=source, text=True, encoding='utf-8', capture_output=True,
        timeout=120, check=False, shell=False,
    )
    validate_process(completed, {0, 1})
    allowed = {path.relative_to(source).as_posix() for path in files}
    public = []
    findings = []
    for diagnostic in completed.stdout.splitlines():
        if not diagnostic.strip():
            continue
        match = re.fullmatch(r'(.+):(\d+) ([A-Za-z][A-Za-z0-9_-]*):.*', diagnostic)
        if not match:
            raise RuntimeError('dotenv-linter returned an unexpected diagnostic')
        path, location, rule = match.groups()
        file = clean_path(source, path)
        if file not in allowed:
            raise ValueError('dotenv-linter diagnostic references a file outside its inputs')
        public.append({'file': file, 'rule': rule, 'line': int(location)})
        findings.append(finding(rule, f'dotenv-linter rule {rule}', 'LOW', file, location,
                                native_id=f'{location}:{rule}'))
    if bool(completed.returncode) != bool(public):
        raise RuntimeError('dotenv-linter status does not match the retained diagnostics')
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def editorconfig_checker(executable: list[str], source: Path, native: Path) -> list[dict]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    files = sorted(path for path in source.rglob('*') if not path.is_symlink()
                   and path.is_file() and ignored.isdisjoint(path.relative_to(source).parts))
    if not any(path.name == '.editorconfig' for path in files):
        native.write_text('[]', encoding='utf-8')
        return []
    if len(files) > 5000 or any(path.stat().st_size > 10_000_000 for path in files):
        raise ValueError('EditorConfig checker source inventory exceeds the bounded input limit')
    config = native.parent / 'editorconfig-checker.json'
    config.write_text('{}', encoding='utf-8')
    completed = subprocess.run(
        [*executable, '-config', str(config), '-format', 'codeclimate', '-no-color', '--',
         *['./' + path.relative_to(source).as_posix() for path in files]],
        cwd=source, text=True, encoding='utf-8', capture_output=True,
        timeout=120, check=False, shell=False,
    )
    validate_process(completed, {0, 1})
    violations = json.loads(completed.stdout or '[]')
    if bool(completed.returncode) != bool(violations):
        raise RuntimeError('EditorConfig checker status does not match its diagnostics')
    allowed = {path.relative_to(source).as_posix() for path in files}
    public = []
    findings = []
    for item in violations:
        location = item['location']
        file = clean_path(source, location['path'])
        if file not in allowed:
            raise ValueError('EditorConfig checker reported a file outside its input list')
        line = location['lines']['begin']
        rule = item['check_name']
        message = item['description']
        public.append({'file': file, 'line': line, 'rule': rule, 'message': message})
        findings.append(finding(rule, message, 'LOW', file, line, native_id=f'{line}:{message}'))
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def vale(executable: list[str], source: Path, native: Path) -> list[dict]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    files = sorted(path for path in source.rglob('*')
                   if path.suffix.lower() in {'.md', '.markdown'}
                   and not path.is_symlink() and path.is_file()
                   and ignored.isdisjoint(path.relative_to(source).parts))
    if len(files) > 1000 or any(path.stat().st_size > 1_000_000 for path in files):
        raise ScannerInputLimitError('Vale accepts at most 1,000 Markdown files, each up to 1 MB.')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    config = native.parent / 'vale.ini'
    config.write_text(
        'MinAlertLevel = suggestion\n\n[*]\nVale.Repetition = YES\n',
        encoding='utf-8',
    )
    completed = subprocess.run(
        [*executable, '--config', str(config), '--output', 'JSON', '--no-exit', '--',
         *['./' + path.relative_to(source).as_posix() for path in files]],
        cwd=source, text=True, encoding='utf-8', capture_output=True,
        timeout=120, check=False, shell=False,
    )
    validate_process(completed, {0})
    allowed = {path.relative_to(source).as_posix() for path in files}
    public = []
    findings = []
    for filename, rows in json.loads(completed.stdout).items():
        file = clean_path(source, filename)
        if file not in allowed:
            raise ValueError('Vale reported a file outside its Markdown input list')
        for item in rows:
            rule, line, description = item['Check'], item['Line'], item['Message']
            column = item['Span'][0]
            public.append({'file': file, 'rule': rule, 'line': line, 'column': column,
                           'message': description})
            findings.append(finding(rule, description, 'LOW', file, line,
                                    native_id=f'{line}:{column}:{rule}'))
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def lychee(executable: list[str], source: Path, native: Path) -> list[dict]:
    with tempfile.TemporaryDirectory(prefix='analysis-lychee-') as folder:
        return scan_lychee_snapshot(executable, source, native, Path(folder))


def scan_lychee_snapshot(executable: list[str], source: Path, native: Path, work: Path) -> list[dict]:
    snapshot = work / 'source'
    snapshot.mkdir()
    config = work / 'lychee.toml'
    config.write_text('', encoding='utf-8')
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    suffixes = {'.md', '.markdown', '.html', '.htm'}
    input_extensions = set()
    skipped_paths = set()
    file_count = 0
    input_bytes = 0
    for folder, directories, filenames in os.walk(source):
        original_dir = Path(folder)
        relative_dir = original_dir.relative_to(source)
        skipped_dirs = {name for name in directories
                        if name in ignored or (original_dir / name).is_symlink()}
        directories[:] = [name for name in directories if name not in skipped_dirs]
        skipped_paths.update(relative_dir / name for name in skipped_dirs)
        staged_dir = snapshot / relative_dir
        staged_dir.mkdir(exist_ok=True)
        for name in filenames:
            original = original_dir / name
            if original.is_symlink() or not original.is_file():
                skipped_paths.add(relative_dir / name)
                continue
            file_count += 1
            if file_count > 30_000:
                raise ValueError('Lychee source inventory exceeds the bounded file limit')
            staged = staged_dir / name
            if original.suffix.lower() in suffixes:
                size = original.stat().st_size
                input_bytes += size
                if size > 1_000_000 or input_bytes > 40_000_000:
                    raise ValueError('Lychee input documents exceed the bounded byte limit')
                shutil.copyfile(original, staged)
                input_extensions.add(original.suffix[1:])
            else:
                # Link checks only need to know whether a non-document target exists.
                staged.touch()
    if not input_extensions:
        native.write_text('{"broken_links": [], "excluded_links": 0}', encoding='utf-8')
        return []
    scope = '^' + re.escape(snapshot.as_uri().rstrip('/') + '/')
    completed = subprocess.run(
        [*executable, '--config', str(config), '--offline', '--scheme', 'file',
         '--root-dir', str(snapshot), '--exclude', '.*', '--include', scope,
         '--extensions', ','.join(sorted(input_extensions)), '--hidden', '--no-ignore',
         '--format', 'json', '--no-progress', '--', str(snapshot)],
        cwd=work, text=True, encoding='utf-8', capture_output=True,
        timeout=120, check=False, shell=False,
    )
    validate_process(completed, {0, 2})
    report = json.loads(completed.stdout)
    rows = []
    for filename, errors in report['error_map'].items():
        file = clean_path(snapshot, filename)
        for error in errors:
            target = clean_sarif_path(snapshot, error['url'])
            line, column = error['span']['line'], error['span']['column']
            rows.append({'file': file, 'target': target, 'line': line, 'column': column})
    if len(rows) != report['errors'] or bool(rows) != (completed.returncode == 2):
        raise ValueError('Lychee status does not match its local-link diagnostics')
    rows.sort(key=lambda row: (row['file'], row['line'], row['column'], row['target']))
    retained = []
    for row in rows:
        target = Path(row['target'])
        if skipped_paths.isdisjoint((target, *target.parents)):
            retained.append(row)
    excluded = report['excludes'] + len(rows) - len(retained)
    native.write_text(json.dumps({'broken_links': retained, 'excluded_links': excluded},
                                 sort_keys=True), encoding='utf-8')
    return [finding('broken-local-link', f"Local target does not exist: {row['target']}",
                    'LOW', row['file'], row['line'],
                    native_id=f"{row['line']}:{row['column']}:{row['target']}") for row in retained]


def kubernetes_manifests(source: Path) -> list[Path]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    files = sorted(path for path in source.rglob('*')
                   if path.suffix.lower() in {'.yaml', '.yml'} and not path.is_symlink()
                   and path.is_file() and ignored.isdisjoint(path.relative_to(source).parts))
    if len(files) > 1000:
        raise ValueError('KubeLinter YAML inventory exceeds the bounded file limit')
    manifests = []
    for path in files:
        if path.stat().st_size > 1_000_000:
            raise ValueError('KubeLinter YAML exceeds the bounded input size')
        content = path.read_text(encoding='utf-8-sig')
        if re.search(r'(?m)^apiVersion:\s*\S', content) and re.search(r'(?m)^kind:\s*\S', content):
            manifests.append(path)
    return manifests


def kube_linter(executable: list[str], source: Path, native: Path, manifests: list[Path]) -> list[dict]:
    config = native.parent / 'kube-linter-managed.yaml'
    config.write_text('{}\n', encoding='utf-8')
    completed = subprocess.run(
        [*executable, 'lint', '--config', str(config), '--format', 'sarif',
         '--fail-if-no-objects-found', '--fail-on-invalid-resource', '--', *map(str, manifests)],
        cwd=source, text=True, encoding='utf-8', capture_output=True,
        timeout=120, check=False, shell=False,
    )
    validate_process(completed, {0, 1})
    allowed = {path.relative_to(source).as_posix() for path in manifests}
    evidence = []
    findings = []
    for run in json.loads(completed.stdout)['runs']:
        for result in run.get('results') or []:
            location = result['locations'][0]['physicalLocation']
            path = clean_sarif_path(source, location['artifactLocation']['uri'])
            if path not in allowed:
                raise ValueError('KubeLinter reported a file outside its manifest input list')
            rule, description = result['ruleId'], result['message']['text']
            evidence.append({'rule': rule, 'file': path, 'message': description})
            # KubeLinter reports a fixed SARIF line, so this evidence is file-level.
            findings.append(finding(rule, description, 'MEDIUM', path, 0, native_id=description))
    if bool(findings) != (completed.returncode == 1):
        raise ValueError('KubeLinter status does not match its retained diagnostics')
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return findings


def kube_score(executable: list[str], source: Path, native: Path, manifests: list[Path]) -> list[dict]:
    kubernetes_version = 'v1.35'
    completed = subprocess.run(
        [*executable, 'score', '--output-format', 'json', '--output-version', 'v2',
         '--kubernetes-version', kubernetes_version, '--disable-ignore-checks-annotations',
         '--disable-optional-checks-annotations', '--exit-one-on-warning', '--', *map(str, manifests)],
        cwd=source, text=True, encoding='utf-8', capture_output=True,
        timeout=120, check=False, shell=False,
    )
    validate_process(completed, {0, 1})
    allowed = {path.relative_to(source).as_posix() for path in manifests}
    outcomes = []
    for resource in json.loads(completed.stdout) or []:
        path = clean_path(source, resource['file_name'])
        if path not in allowed:
            raise ValueError('kube-score returned a file outside its manifest input list')
        for result in resource['checks'] or []:
            if result['skipped'] or result['grade'] not in {1, 5}:
                continue
            rule = result['check']['id']
            summary = ' '.join(comment['summary'] for comment in result['comments'] or [])
            outcomes.append({'file': path, 'line': resource['file_row'], 'rule': rule,
                             'name': resource['object_name'], 'message': summary or result['check']['name'],
                             'severity': 'HIGH' if result['grade'] == 1 else 'MEDIUM'})
    if bool(outcomes) != (completed.returncode == 1):
        raise ValueError('kube-score status does not match its failed checks')
    outcomes.sort(key=lambda row: (row['file'], row['line'], row['rule'], row['name']))
    native.write_text(json.dumps({'target_version': kubernetes_version, 'findings': outcomes},
                                 sort_keys=True), encoding='utf-8')
    return [finding(row['rule'], row['message'], row['severity'], row['file'], row['line'],
                    native_id=row['name']) for row in outcomes]


def stage_kubernetes_manifests(source: Path, snapshot: Path, manifests: list[Path]) -> None:
    for path in manifests:
        staged = snapshot / path.relative_to(source)
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, staged)


def conftest(executable: list[str], source: Path, native: Path, manifests: list[Path]) -> list[dict]:
    policy = Path(__file__).resolve().parents[1] / 'policies' / 'conftest-kubernetes.rego'
    policy_bytes = policy.read_text(encoding='utf-8').encode('utf-8')
    with tempfile.TemporaryDirectory(prefix='analysis-conftest-') as directory:
        root = Path(directory)
        snapshot = root / 'manifests'
        stage_kubernetes_manifests(source, snapshot, manifests)
        staged_policy = root / 'kubernetes.rego'
        staged_policy.write_bytes(policy_bytes)
        completed = subprocess.run(
            [*executable, 'test', '--parser', 'yaml', '--policy', staged_policy.name,
             '--namespace', 'code_analysis.kubernetes', '--output', 'json', snapshot.name],
            cwd=root, capture_output=True, text=True, encoding='utf-8', timeout=120, check=False,
            env={key: value for key, value in os.environ.items() if not key.upper().startswith('CONFTEST_')},
        )
        validate_process(completed, {0, 1})
        rows = []
        seen = set()
        candidates = {path.relative_to(source).as_posix() for path in manifests}
        for result in json.loads(completed.stdout):
            file = (root / result['filename']).resolve().relative_to(snapshot.resolve()).as_posix()
            if file not in candidates or result.get('exceptions') or result.get('warnings'):
                raise ValueError('Conftest returned unexpected policy evidence')
            seen.add(file)
            for failure in result.get('failures') or []:
                metadata = failure['metadata']
                rows.append({'file': file, 'rule': metadata['rule'], 'message': failure['msg'],
                             'resource': metadata['resource'][:256], 'scope': metadata['scope'][:256]})
    if seen != candidates or bool(rows) != (completed.returncode == 1):
        raise ValueError('Conftest results do not account for the selected manifests')
    rows.sort(key=lambda row: (row['file'], row['resource'], row['scope'], row['rule']))
    native.write_text(json.dumps({'policy_sha256': hashlib.sha256(policy_bytes).hexdigest(), 'findings': rows},
                                 sort_keys=True), encoding='utf-8')
    return [finding(row['rule'], row['message'], 'HIGH', row['file'], 0,
                    native_id=f"{row['resource']}:{row['scope']}") for row in rows]


def polaris(executable: list[str], source: Path, native: Path, manifests: list[Path]) -> list[dict]:
    import yaml

    locations: dict[tuple[str, str, str], set[str]] = {}
    for manifest in manifests:
        for resource in yaml.load_all(manifest.read_text(encoding='utf-8-sig'), Loader=yaml.BaseLoader):
            if isinstance(resource, dict) and isinstance(resource.get('metadata'), dict):
                metadata = resource['metadata']
                locator = (resource.get('kind', ''), metadata.get('namespace', ''), metadata.get('name', ''))
                if all(isinstance(value, str) for value in locator):
                    locations.setdefault(locator, set()).add(manifest.relative_to(source).as_posix())
    with tempfile.TemporaryDirectory(prefix='analysis-polaris-') as folder:
        snapshot = Path(folder)
        stage_kubernetes_manifests(source, snapshot, manifests)
        completed = subprocess.run(
            [*executable, 'audit', '--audit-path', '.', '--format', 'json',
             '--only-show-failed-tests', '--disallow-exemptions'],
            cwd=snapshot, text=True, encoding='utf-8', capture_output=True,
            timeout=120, check=False, shell=False,
        )
        validate_process(completed, {0})
        report = json.loads(completed.stdout)
        if report['SourceType'] != 'Path' or (snapshot / report['SourceName']).resolve() != snapshot.resolve():
            raise ValueError('Polaris results must identify the staged manifest directory')
    evidence = []
    severities = {'danger': 'HIGH', 'warning': 'MEDIUM'}
    for resource in report['Results'] or []:
        locator = (resource['Kind'], resource['Namespace'], resource['Name'])
        name = '/'.join(locator)
        pod = resource['PodResult'] or {}
        scopes = [('resource', resource), ('pod', pod)]
        scopes.extend((f"container/{item['Name']}", item) for item in pod.get('ContainerResults') or [])
        for scope, result in scopes:
            for check in (result.get('Results') or {}).values():
                if check['Success'] is False:
                    paths = locations.get(locator, set())
                    if len(paths) != 1:
                        raise ValueError('Polaris finding does not identify a unique staged manifest')
                    evidence.append({'file': next(iter(paths)), 'resource': name, 'scope': scope, 'rule': check['ID'],
                                     'severity': severities[check['Severity']], 'message': check['Message']})
    evidence.sort(key=lambda item: (item['resource'], item['scope'], item['rule']))
    native.write_text(json.dumps({'policy_score': report['Score'], 'findings': evidence},
                                 sort_keys=True), encoding='utf-8')
    return [finding(item['rule'], item['message'], item['severity'], item['file'], 0,
                    native_id=f"{item['resource']}:{item['scope']}") for item in evidence]


def pluto(executable: list[str], source: Path, native: Path, manifests: list[Path]) -> list[dict]:
    kubernetes_version = 'v1.35.0'
    allowed = {path.relative_to(source).as_posix() for path in manifests}
    with tempfile.TemporaryDirectory(prefix='analysis-pluto-') as folder:
        snapshot = Path(folder)
        stage_kubernetes_manifests(source, snapshot, manifests)
        completed = subprocess.run(
            [*executable, 'detect-files', '--directory', '.', '--output', 'json',
             '--components', 'k8s', '--target-versions', f'k8s={kubernetes_version}'],
            cwd=snapshot, text=True, encoding='utf-8', capture_output=True,
            timeout=120, check=False, shell=False,
        )
        validate_process(completed, {0, 2, 3, 4})
        report = json.loads(completed.stdout)
        if report['target-versions']['k8s'] != kubernetes_version:
            raise ValueError('Pluto returned a different Kubernetes target version')
        evidence = []
        findings = []
        for item in report.get('items', []):
            path = clean_path(snapshot, item['filePath'])
            if path not in allowed:
                raise ValueError('Pluto reported a file outside its manifest input list')
            api = item['api']
            kind, version = api['kind'], api['version']
            replacement = api.get('replacement-api') or 'none'
            removed = item['removed']
            rule = 'removed-api' if removed else 'deprecated-api'
            status = 'removed' if removed else 'deprecated'
            description = (f'{kind} API {version} is {status} in Kubernetes {kubernetes_version}. '
                           f'Replacement API: {replacement}.')
            evidence.append({'file': path, 'kind': kind, 'version': version, 'rule': rule,
                             'replacement': replacement})
            findings.append(finding(rule, description, 'HIGH' if removed else 'MEDIUM', path, 0,
                                    native_id=f"{kind}:{version}:{item.get('namespace')}:{item.get('name')}"))
    if bool(findings) != (completed.returncode != 0):
        raise ValueError('Pluto status does not match its retained diagnostics')
    native.write_text(json.dumps({'target_version': kubernetes_version, 'items': evidence},
                                 sort_keys=True), encoding='utf-8')
    return findings


def csp_evaluator(node: str, native: Path, policies: list[Policy]) -> list[dict]:
    try:
        rows = evaluate_policies(node, policies)
    except ValueError as error:
        raise ScannerEvidenceError('CSP Evaluator returned invalid evidence or failed package integrity validation.') from error
    findings = []
    severity_levels = {10: 'HIGH', 20: 'MEDIUM', 30: 'MEDIUM', 40: 'MEDIUM',
                       45: 'LOW', 50: 'LOW', 60: 'INFO', 100: 'INFO'}
    for policy, diagnostics in zip(policies, rows, strict=True):
        identifiers = set()
        for item in diagnostics:
            rule = item.get('type')
            label = item.get('name')
            native_severity = item.get('severity')
            directive = item.get('directive', '')
            if (not isinstance(rule, int) or not isinstance(label, str) or not isinstance(directive, str)
                    or not isinstance(native_severity, int) or native_severity not in severity_levels):
                raise ScannerEvidenceError('CSP Evaluator returned an unknown native diagnostic.')
            severity = severity_levels[native_severity]
            identifier = (rule, directive)
            if identifier in identifiers:
                continue
            identifiers.add(identifier)
            subject = f' ({directive})' if directive else ''
            findings.append(finding(str(rule), label.replace('_', ' ').capitalize() + subject + '.',
                                    severity, policy.file, policy.line, native_id=directive))
    native.write_text(json.dumps({'policy_count': len(policies), 'scope': 'html-meta',
                                 'findings': findings}, sort_keys=True), encoding='utf-8')
    return findings


def nu_html_checker(executable: list[str], source: Path, native: Path) -> list[dict]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    files = sorted(path for path in source.rglob('*')
                   if path.suffix.lower() in {'.html', '.htm'} and not path.is_symlink()
                   and path.is_file() and ignored.isdisjoint(path.relative_to(source).parts))
    if len(files) > 128:
        raise ValueError('Nu Html Checker source inventory exceeds the bounded file limit')
    deadline = time.monotonic() + 480
    public = []
    findings = []
    for path in files:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or path.stat().st_size > 1_000_000:
            raise ValueError('Nu Html Checker scan exceeds its time or input size limit')
        completed = subprocess.run(
            [*executable, '--stdout', '--format', 'json', '--errors-only', '-'],
            cwd=native.parent, input=path.read_bytes(), capture_output=True,
            timeout=min(30, remaining), check=False, shell=False,
        )
        if completed.returncode not in {0, 1}:
            raise RuntimeError('Nu Html Checker returned an unexpected exit status')
        if len(completed.stdout) + len(completed.stderr) > MAX_NATIVE_BYTES:
            raise ValueError('Nu Html Checker output exceeds its evidence limit')
        document = json.loads(completed.stdout.decode('utf-8'))
        file = clean_path(source, str(path.resolve()))
        errors = [item for item in document['messages'] if item['type'] == 'error']
        if any(item['type'] == 'non-document-error' for item in document['messages']):
            raise RuntimeError('Nu Html Checker was unable to validate the document')
        if bool(completed.returncode) != bool(errors):
            raise RuntimeError('Nu Html Checker status does not match its diagnostics')
        for item in errors:
            line = item.get('firstLine', item.get('lastLine', 0))
            column = item.get('firstColumn', item.get('lastColumn', 0))
            # Diagnostics can include source quotes. Keep the reason, without
            # the quoted value or the separate source extract.
            reason = re.sub(r'“[^”]*”', '[quoted text]', item['message'])[:500]
            public.append({'file': file, 'line': line, 'column': column, 'message': reason})
            findings.append(finding('html-conformance', reason, 'MEDIUM', file, line,
                                    native_id=f'{line}:{column}:{reason}'))
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def htmlhint(executable: list[str], source: Path, native: Path) -> list[dict]:
    files = sorted(path for path in source.rglob('*') if path.is_file()
                   and path.suffix.lower() in {'.html', '.htm', '.xhtml'}
                   and not any(part in {'.git', 'node_modules', 'dist', 'build'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('HTMLHint source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, '--format', 'json', '--rules',
         'tag-pair,attr-no-duplication,id-unique', *map(str, files)], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(completed.stdout or '[]')
    public = []
    findings = []
    for result in document:
        safe = clean_path(source, result.get('file', ''))
        messages = []
        for row in result.get('messages') or []:
            rule = (row.get('rule') or {}).get('id') or 'htmlhint'
            item = {'rule': rule, 'message': row.get('message'), 'line': row.get('line'),
                    'column': row.get('col'), 'type': row.get('type')}
            messages.append(item)
            findings.append(finding(rule, row.get('message'),
                                    'MEDIUM' if row.get('type') == 'error' else 'LOW', safe,
                                    row.get('line'), native_id=f"{row.get('line')}:{row.get('col')}:{rule}"))
        public.append({'file': safe, 'messages': messages})
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def eslint_jsx_a11y(executable: list[str], source: Path, native: Path) -> list[dict]:
    ignored = {'.git', 'node_modules', 'dist', 'build', '.venv', 'venv', 'vendor'}
    files = sorted(path for path in source.rglob('*')
                   if path.suffix in {'.jsx', '.tsx'} and not path.is_symlink()
                   and path.is_file() and ignored.isdisjoint(path.relative_to(source).parts))
    if len(files) > 1000 or any(path.stat().st_size > 1_000_000 for path in files):
        raise ScannerInputLimitError('JSX accessibility scanning supports up to 1,000 files of at most 1 MB each.')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    config = native.parent / 'eslint-jsx-a11y.config.cjs'
    config.write_text(
        "const {flatConfigs} = require('eslint-plugin-jsx-a11y');\n"
        "const parser = require('@typescript-eslint/parser');\n"
        "const recommended = flatConfigs.recommended;\n"
        "module.exports = [{...recommended, files: ['**/*.jsx', '**/*.tsx'],\n"
        "  languageOptions: {...recommended.languageOptions, parser}}];\n",
        encoding='utf-8',
    )
    evidence = []
    findings = []
    for start in range(0, len(files), 40):
        batch = files[start:start + 40]
        completed = subprocess.run(
            [*executable, '--no-config-lookup', '--no-inline-config', '--no-ignore',
             '--config', str(config), '--format', 'json', '--', *map(str, batch)],
            cwd=source, text=True, encoding='utf-8', capture_output=True,
            timeout=90, check=False, shell=False,
        )
        validate_process(completed, {0, 1})
        expected = {path.relative_to(source).as_posix() for path in batch}
        records = json.loads(completed.stdout)
        if {clean_path(source, row['filePath']) for row in records} != expected:
            raise ValueError('ESLint JSX accessibility output does not cover the requested input batch')
        for row in records:
            file = clean_path(source, row['filePath'])
            for message in row['messages']:
                rule, description = message.get('ruleId'), message['message']
                if not rule or not rule.startswith('jsx-a11y/'):
                    raise ValueError('ESLint did not produce a JSX accessibility rule result')
                line, column = message['line'], message['column']
                evidence.append({'file': file, 'rule': rule, 'line': line, 'column': column,
                                 'message': description})
                findings.append(finding(rule, description, 'LOW', file, line,
                                        native_id=f'{line}:{column}:{rule}'))
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return findings


def stylelint(executable: list[str], source: Path, native: Path) -> list[dict]:
    files = sorted(path for path in source.rglob('*') if path.is_file()
                   and path.suffix.lower() == '.css'
                   and not any(part in {'.git', 'node_modules', 'dist', 'build'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('Stylelint source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    config = Path(__file__).resolve().parents[3] / 'config/code-analysis/stylelint-portfolio.json'
    completed = subprocess.run(
        [*executable, *map(str, files), '--config', str(config), '--formatter', 'json',
         '--no-color'], cwd=source, text=True, capture_output=True, timeout=600,
        check=False, shell=False, env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 2})
    document = json.loads(completed.stdout or completed.stderr or '[]')
    public = []
    findings = []
    for result in document:
        safe = clean_path(source, result.get('source', ''))
        warnings = []
        for row in result.get('warnings') or []:
            item = {key: row.get(key) for key in ('line', 'column', 'endLine', 'endColumn',
                                                   'rule', 'severity', 'text')}
            warnings.append(item)
            findings.append(finding(row.get('rule'), row.get('text'),
                                    'MEDIUM' if row.get('severity') == 'error' else 'LOW', safe,
                                    row.get('line'), native_id=f"{row.get('line')}:{row.get('column')}:{row.get('rule')}"))
        public.append({'source': safe, 'warnings': warnings})
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def html_validate(executable: list[str], source: Path, native: Path) -> list[dict]:
    source = source.resolve()
    files = sorted(path for path in source.rglob('*') if path.is_file() and not path.is_symlink()
                   and path.suffix.lower() in {'.html', '.htm', '.xhtml'}
                   and path.resolve().is_relative_to(source)
                   and not any(part in {'.git', 'node_modules', 'dist', 'build'}
                               for part in path.relative_to(source).parts))
    if len(files) > 5000 or sum(path.stat().st_size for path in files) > 50_000_000:
        raise ScannerInputLimitError('html-validate exceeds its 5,000-file or 50 MB input limit.')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    selected = {path.relative_to(source).as_posix() for path in files}
    with tempfile.TemporaryDirectory(prefix='analysis-html-validate-') as directory:
        work = Path(directory)
        snapshot = work / 'source'
        for path in files:
            staged = snapshot / path.relative_to(source)
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, staged)
        config = work / 'config.json'
        config.write_text(json.dumps({'root': True, 'extends': ['html-validate:recommended']}), encoding='utf-8')
        raw = work / 'native.json'
        completed = subprocess.run(
            [*executable, '--config', str(config), '--formatter', f'json={raw}',
             *(str(snapshot / name) for name in sorted(selected))], cwd=snapshot,
            text=True, encoding='utf-8', errors='replace', capture_output=True, timeout=600,
            check=False, shell=False, env={**os.environ, 'NO_COLOR': '1'},
        )
        validate_process(completed, {0, 1})
        if not raw.is_file() or raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ScannerEvidenceError('html-validate did not emit a bounded JSON report file.')
        document = json.loads(raw.read_text(encoding='utf-8'))
    public = []
    findings = []
    for result in document:
        safe = clean_path(snapshot, result.get('filePath', ''))
        if safe not in selected:
            raise ScannerEvidenceError('html-validate reported a location outside the staged HTML files.')
        messages = []
        for row in result.get('messages') or []:
            item = {key: row.get(key) for key in ('ruleId', 'severity', 'message', 'line',
                                                   'column', 'size', 'selector')}
            messages.append(item)
            findings.append(finding(row.get('ruleId'), row.get('message'),
                                    'MEDIUM' if row.get('severity') == 2 else 'LOW', safe,
                                    row.get('line'), native_id=f"{row.get('line')}:{row.get('column')}:{row.get('ruleId')}"))
        public.append({'filePath': safe, 'messages': messages})
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def sqlfluff(executable: list[str], source: Path, native: Path) -> list[dict]:
    files = sorted(path for path in source.rglob('*.sql')
                   if not any(part in {'.git', 'node_modules', 'vendor', 'dist', 'build'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('SQLFluff source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, 'lint', '--format', 'json', '--dialect', 'ansi', '--templater', 'raw',
         '--ignore-local-config', '--disable-progress-bar', *map(str, files)], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    document = json.loads(completed.stdout or '[]')
    public = []
    findings = []
    for result in document:
        safe = clean_path(source, result.get('filepath', ''))
        violations = []
        for row in result.get('violations') or []:
            item = {key: row.get(key) for key in ('start_line_no', 'start_line_pos', 'code',
                                                   'description', 'name', 'warning')}
            violations.append(item)
            findings.append(finding(row.get('code'), row.get('description'),
                                    'LOW' if row.get('warning') else 'MEDIUM', safe,
                                    row.get('start_line_no'),
                                    native_id=f"{row.get('start_line_no')}:{row.get('start_line_pos')}:{row.get('code')}"))
        public.append({'filepath': safe, 'violations': violations})
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def lizard(executable: list[str], source: Path, native: Path) -> list[dict]:
    suffixes = {'.c', '.h', '.cc', '.cpp', '.cxx', '.hpp', '.java', '.cs', '.js', '.jsx',
                '.ts', '.tsx', '.py', '.rb', '.php', '.go', '.rs', '.kt', '.kts', '.swift'}
    files = sorted(path for path in source.rglob('*') if path.is_file()
                   and path.suffix.lower() in suffixes
                   and not any(part in {'.git', 'node_modules', 'vendor', 'dist', 'build'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('Lizard source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, '--csv', '-C', '2', *map(str, files)], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 1})
    public = []
    findings = []
    for row in csv.reader(completed.stdout.splitlines()):
        if len(row) < 11 or not row[1].isdigit() or int(row[1]) <= 2:
            continue
        safe = clean_path(source, row[6])
        item = {'nloc': int(row[0]), 'cyclomatic_complexity': int(row[1]),
                'token_count': int(row[2]), 'parameter_count': int(row[3]),
                'length': int(row[4]), 'file': safe, 'function': row[7],
                'start_line': int(row[9]), 'end_line': int(row[10])}
        public.append(item)
        findings.append(finding('cyclomatic-complexity',
                                f"{row[7]} has cyclomatic complexity {row[1]} (limit 2).",
                                'LOW', safe, row[9],
                                native_id=f'{row[9]}:{row[7]}:{row[1]}'))
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def flawfinder(executable: list[str], source: Path, native: Path) -> list[dict]:
    suffixes = {'.c', '.h', '.cc', '.cpp', '.cxx', '.hpp'}
    files = sorted(path for path in source.rglob('*') if path.is_file()
                   and path.suffix.lower() in suffixes
                   and not any(part in {'.git', 'node_modules', 'vendor', 'dist', 'build'} for part in path.parts))
    if len(files) > 5000:
        raise ValueError('Flawfinder source inventory exceeds the bounded file limit')
    if not files:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, '--sarif', '--quiet', '--minlevel', '1', *map(str, files)], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0})
    document = json.loads(completed.stdout or '{"runs": []}')
    public = []
    findings = []
    levels = {'error': 'HIGH', 'warning': 'MEDIUM', 'note': 'LOW', 'none': 'INFO'}
    for run in document.get('runs') or []:
        for row in run.get('results') or []:
            location = ((row.get('locations') or [{}])[0].get('physicalLocation') or {})
            artifact = (location.get('artifactLocation') or {}).get('uri') or ''
            region = location.get('region') or {}
            safe = clean_sarif_path(source, artifact)
            rule = row.get('ruleId') or 'flawfinder'
            message = (row.get('message') or {}).get('text') or 'Potential C/C++ weakness detected.'
            item = {'ruleId': rule, 'level': row.get('level'), 'message': message,
                    'file': safe, 'line': region.get('startLine'),
                    'column': region.get('startColumn')}
            public.append(item)
            findings.append(finding(rule, message, levels.get(row.get('level'), 'UNKNOWN'), safe,
                                    region.get('startLine'), native_id=(row.get('fingerprints') or {}).get('contextHash/v1') or rule))
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def cfn_lint(executable: list[str], source: Path, native: Path) -> list[dict]:
    files = sorted(path for path in source.rglob('*') if path.is_file()
                   and path.suffix.lower() in {'.yaml', '.yml', '.json'}
                   and not any(part in {'.git', 'node_modules', 'vendor', 'dist', 'build'} for part in path.parts))
    candidates = []
    for path in files:
        if path.stat().st_size <= 1_000_000:
            text = path.read_text(encoding='utf-8', errors='replace')
            if 'AWSTemplateFormatVersion' in text or ('Resources' in text and 'AWS::' in text):
                candidates.append(path)
    if len(candidates) > 1000:
        raise ValueError('cfn-lint template inventory exceeds the bounded file limit')
    if not candidates:
        native.write_text('[]', encoding='utf-8')
        return []
    completed = subprocess.run(
        [*executable, '-f', 'json', *map(str, candidates)], cwd=source,
        text=True, capture_output=True, timeout=600, check=False, shell=False,
        env={**os.environ, 'NO_COLOR': '1'},
    )
    validate_process(completed, {0, 2, 4, 6, 8, 10, 12, 14})
    document = json.loads(completed.stdout or '[]')
    public = []
    findings = []
    levels = {'Error': 'HIGH', 'Warning': 'MEDIUM', 'Informational': 'INFO'}
    for row in document:
        location = row.get('Location') or {}
        start = location.get('Start') or {}
        rule = (row.get('Rule') or {}).get('Id') or 'cfn-lint'
        safe = clean_path(source, row.get('Filename', ''))
        item = {'rule': rule, 'level': row.get('Level'), 'message': row.get('Message'),
                'file': safe, 'line': start.get('LineNumber'), 'column': start.get('ColumnNumber')}
        public.append(item)
        findings.append(finding(rule, row.get('Message'), levels.get(row.get('Level'), 'UNKNOWN'),
                                safe, start.get('LineNumber'),
                                native_id=f"{start.get('LineNumber')}:{start.get('ColumnNumber')}:{rule}"))
    native.write_text(json.dumps(public, sort_keys=True), encoding='utf-8')
    return findings


def frizbee(executable: list[str], source: Path, native: Path, workflows: list[Path]) -> list[dict]:
    if len(workflows) > 250 or sum(path.stat().st_size for path in workflows) > 10_000_000:
        raise ScannerInputLimitError('Frizbee exceeds its 250-workflow or 10 MB input limit')
    patterns = {'action': r'[0-9a-fA-F]{40}', 'container': r'sha256:[0-9a-fA-F]{64}'}
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in {'GH_TOKEN', 'GITHUB_TOKEN'}}
    evidence = []
    with tempfile.TemporaryDirectory(prefix='analysis-frizbee-') as directory:
        work = Path(directory)
        for index, workflow in enumerate(workflows):
            staged = work / f'workflow-{index}.yml'
            shutil.copyfile(workflow, staged)
            completed = subprocess.run(
                [*executable, 'actions', 'list', '--output=json', staged.name], cwd=work, env=env,
                text=True, encoding='utf-8', capture_output=True, timeout=15, check=False,
                stdin=subprocess.DEVNULL,
            )
            validate_process(completed, {0})
            rows = json.loads(completed.stdout) or []
            file = workflow.relative_to(source).as_posix()
            for row in rows:
                kind, name, ref = row['type'], row['name'], row['ref']
                evidence.append({'file': file, 'kind': kind, 'name': name, 'ref': ref,
                                 'immutable': bool(re.fullmatch(patterns[kind], ref))})
    evidence.sort(key=lambda row: (row['file'], row['kind'], row['name'], row['ref']))
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return [finding(f"frizbee-mutable-{row['kind']}",
                    f"Workflow uses a mutable {row['kind']} reference: {row['name']}@{row['ref']}.",
                    'MEDIUM', row['file'], 0, native_id=f"{row['name']}@{row['ref']}")
            for row in evidence if not row['immutable']]


def kics_inputs(source: Path) -> list[Path]:
    ignored = {'.git', '.terraform', '.venv', 'node_modules', 'vendor', 'dist', 'build'}
    manifests = set(kubernetes_manifests(source))
    for path in source.rglob('*'):
        if (path.is_symlink() or not path.is_file()
                or not ignored.isdisjoint(path.relative_to(source).parts)):
            continue
        name = path.name.lower()
        if (name == 'dockerfile' or name.startswith('dockerfile.')
                or path.suffix in {'.tf', '.tfvars'}
                or name in {'serverless.yml', 'serverless.yaml', 'compose.yml', 'compose.yaml',
                            'docker-compose.yml', 'docker-compose.yaml'}):
            manifests.add(path)
            continue
        if path.suffix in {'.yaml', '.yml', '.json'} and path.stat().st_size <= 1_000_000:
            content = path.read_text(encoding='utf-8', errors='replace')
            if 'AWSTemplateFormatVersion' in content or ('Resources' in content and 'AWS::' in content):
                manifests.add(path)
    return sorted(manifests)


def kics(executable: list[str], source: Path, native: Path, manifests: list[Path],
         *, fixture_diagnostics: bool = False) -> list[dict]:
    if len(manifests) > 3000 or sum(path.stat().st_size for path in manifests) > 50_000_000:
        raise ScannerInputLimitError('KICS exceeds its 3,000-file or 50 MB input limit')
    with tempfile.TemporaryDirectory(prefix='analysis-kics-') as directory:
        work = Path(directory)
        snapshot = work / 'source'
        output = work / 'reports'
        output.mkdir()
        originals = set()
        for path in manifests:
            relative = path.relative_to(source)
            staged = snapshot / relative
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, staged)
            originals.add(relative.as_posix())
        cidfile = work / 'container.id'
        uid = getattr(os, 'getuid', lambda: 1000)()
        gid = getattr(os, 'getgid', lambda: 1000)()
        try:
            completed = subprocess.run([
                *executable, 'run', '--rm', '--pull=never', '--cidfile', str(cidfile),
                '--network=none', '--read-only', '--tmpfs', '/tmp:rw,noexec,nosuid,size=64m',
                '--workdir', KICS_WORKDIR,
                '--user', f'{uid}:{gid}', '--cap-drop=ALL',
                '--security-opt=no-new-privileges', '--pids-limit=128', '--cpus=2', '--memory=3g',
                '--env', 'HOME=/tmp', '--mount', f'type=bind,src={snapshot},dst=/scan,readonly',
                '--mount', f'type=bind,src={output},dst=/reports', KICS_IMAGE,
                'scan', '--path=/scan', '--output-path=/reports', '--report-formats=json',
                '--no-progress', '--no-color', '--log-path=/tmp/kics.log',
                '--ignore-on-exit=results', '--parallel=2', '--timeout=30',
            ], cwd=work, text=True, encoding='utf-8', errors='replace', capture_output=True,
                check=False, timeout=420, stdin=subprocess.DEVNULL)
            if completed.returncode and fixture_diagnostics:
                diagnostic = '\n'.join(
                    stream.split('Usage:', 1)[0][:1600].strip()
                    for stream in (completed.stderr, completed.stdout) if stream.strip()
                )
                raise RuntimeError(f'KICS benchmark fixture failed: {diagnostic}')
            validate_process(completed, {0})
        finally:
            if cidfile.is_file():
                container_id = cidfile.read_text(encoding='ascii').strip()
                if re.fullmatch(r'[a-f0-9]{64}', container_id):
                    subprocess.run([*executable, 'rm', '-f', container_id], cwd=work,
                                   capture_output=True, check=False, timeout=30)
        raw = output / 'results.json'
        if not raw.is_file() or raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ValueError('KICS did not return a bounded JSON report')
        report = json.loads(raw.read_text(encoding='utf-8'))
        if (report['files_failed_to_scan'] or report['queries_failed_to_execute']
                or not report['files_parsed'] or not report['queries_total']):
            raise ValueError('KICS reported incomplete scanner execution')
        evidence = []
        levels = {'CRITICAL': 'CRITICAL', 'HIGH': 'HIGH', 'MEDIUM': 'MEDIUM',
                  'LOW': 'LOW', 'INFO': 'INFO', 'TRACE': 'INFO'}
        for query in report['queries'] or []:
            for row in query['files']:
                location = posixpath.normpath(posixpath.join(KICS_WORKDIR, row['file_name']))
                relative = location.removeprefix('/scan/')
                if not location.startswith('/scan/') or relative not in originals:
                    raise ValueError('KICS reported a path outside the staged input')
                evidence.append(finding(query['query_id'], query['query_name'],
                                        levels[query['severity']], relative, row['line']))
    evidence.sort(key=lambda row: (row['file'], row['start_line'], row['rule_id'], row['message']))
    native.write_text(json.dumps(evidence, sort_keys=True), encoding='utf-8')
    return evidence


def syft_inventory(executable: list[str], source: Path, work: Path) -> tuple[Path, set[str]]:
    source = source.resolve()
    names = DEPENDENCY_NAMES | {'pom.xml', 'build.gradle', 'build.gradle.kts', 'npm-shrinkwrap.json',
                                'packages.lock.json', 'Package.resolved', 'Podfile.lock', 'pubspec.lock'}
    manifests = sorted(path for path in source.rglob('*')
                       if (path.name in names or re.fullmatch(r'requirements[^/]*\.txt', path.name))
                       and path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(source)
                       and IGNORED.isdisjoint(path.relative_to(source).parts))
    if len(manifests) > 2500 or sum(path.stat().st_size for path in manifests) > 50_000_000:
        raise ScannerInputLimitError('Syft exceeds its 2,500-manifest or 50 MB input limit.')
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith('SYFT_')}
    snapshot = work / 'source'
    snapshot.mkdir()
    for path in manifests:
        staged = snapshot / path.relative_to(source)
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, staged)
    config = work / 'syft.yaml'
    config.write_text(json.dumps({
        'check-for-app-update': False,
        'golang': {'use-packages-lib': False, 'search-remote-licenses': False,
                   'search-local-mod-cache-licenses': False, 'search-local-vendor-licenses': False},
        'java': {'use-network': False, 'use-maven-local-repository': False},
        'javascript': {'search-remote-licenses': False, 'include-dev-dependencies': True},
        'python': {'search-remote-licenses': False},
        'cpp': {'vcpkg-allow-git-clone': False},
    }), encoding='utf-8')
    raw = work / 'inventory.json'
    completed = subprocess.run(
        [*executable, 'scan', f'dir:{snapshot}', '--config', str(config),
         '--select-catalogers', 'declared', '--output', f'syft-json={raw}'],
        cwd=work, env=env, text=True, encoding='utf-8', errors='replace', capture_output=True,
        check=False, timeout=180, stdin=subprocess.DEVNULL,
    )
    validate_process(completed, {0})
    if not raw.is_file() or raw.stat().st_size > MAX_NATIVE_BYTES:
        raise ScannerEvidenceError('Syft did not emit a bounded inventory.')
    return raw, {path.relative_to(source).as_posix() for path in manifests}


def syft(executable: list[str], source: Path, native: Path) -> list[dict]:
    with tempfile.TemporaryDirectory(prefix='analysis-syft-') as directory:
        raw, selected = syft_inventory(executable, source, Path(directory))
        document = json.loads(raw.read_text(encoding='utf-8'))
        if document.get('descriptor', {}).get('name') != 'syft' or not isinstance(document.get('artifacts'), list):
            raise ScannerEvidenceError('Syft returned an invalid inventory.')
        components = []
        for package in document['artifacts']:
            paths = {location['path'].replace('\\', '/').lstrip('/')
                     for location in package.get('locations', [])}
            components.append({'name': package['name'], 'version': package['version'], 'type': package['type'],
                               'cataloger': package['foundBy'], 'manifests': sorted(paths & selected)})
    components.sort(key=lambda row: (row['type'], row['name'], row['version'], row['cataloger'], row['manifests']))
    native.write_text(json.dumps({'components': components}, sort_keys=True), encoding='utf-8')
    return []


def grype(executable: list[str], source: Path, native: Path) -> list[dict]:
    grype_bin, syft_bin = executable
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GRYPE_')}
    benchmark_cache = os.environ.get('SCANNER_BENCHMARK_GRYPE_CACHE')
    findings = []
    with tempfile.TemporaryDirectory(prefix='analysis-grype-') as directory:
        work = Path(directory)
        inventory, selected = syft_inventory([syft_bin], source, work)
        config = work / 'grype.yaml'
        config.write_text(json.dumps({
            'check-for-app-update': False, 'external-sources': {'enable': False},
            'db': {'cache-dir': str(benchmark_cache or work / 'database'),
                   'validate-by-hash-on-start': True, 'validate-age': True, 'require-update-check': True,
                   'update-available-timeout': '30s', 'update-download-timeout': '180s'},
        }), encoding='utf-8')
        raw = work / 'grype-native.json'
        with raw.open('w', encoding='utf-8') as stream:
            completed = subprocess.run(
                [grype_bin, f'sbom:{inventory}', '--config', str(config), '--output', 'json'],
                cwd=work, env=env, stdout=stream, stderr=subprocess.PIPE, text=True, encoding='utf-8',
                errors='replace', check=False, timeout=260, stdin=subprocess.DEVNULL,
            )
        validate_process(completed, {0})
        if raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ScannerEvidenceError('Grype exceeded its native evidence byte limit.')
        document = json.loads(raw.read_text(encoding='utf-8'))
        descriptor = document.get('descriptor') or {}
        database = (descriptor.get('db') or {}).get('status') or {}
        if (descriptor.get('name') != 'grype' or database.get('valid') is not True
                or not database.get('built') or not database.get('schemaVersion')):
            raise ScannerEvidenceError('Grype did not return advisory database provenance.')
        if not isinstance(document.get('matches'), list):
            raise ScannerEvidenceError('Grype did not return a complete match inventory.')
        for match in document['matches']:
            advisory, package = match['vulnerability'], match['artifact']
            rule = advisory['id']
            name = package['name']
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}', rule):
                raise ScannerEvidenceError('Grype returned an invalid advisory identifier.')
            if not re.fullmatch(r'[A-Za-z0-9@][A-Za-z0-9@._+/-]{0,299}', name):
                name = 'dependency'
            version = package['version']
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.!+~_-]{0,127}', version):
                version = ''
            paths = {location[key].replace('\\', '/').lstrip('/')
                     for location in package.get('locations', []) for key in ('path', 'accessPath')
                     if isinstance(location.get(key), str)}
            severity = advisory['severity'].upper()
            if severity not in {'CRITICAL', 'HIGH', 'MEDIUM', 'LOW'}:
                severity = 'UNKNOWN'
            if not paths.intersection(selected):
                raise ScannerEvidenceError('Grype returned a package with no staged manifest location.')
            for path in sorted(paths & selected):
                findings.append(finding(rule, f'Grype matched {rule} to {name} {version}'.rstrip(),
                                        severity, path, 1, native_id=f'{rule}:{name}:{version}'))
    native.write_text(json.dumps({
        'database': {key: database[key] for key in ('built', 'schemaVersion')}, 'matches': findings,
    }, sort_keys=True), encoding='utf-8')
    return findings


def terraform_sources(source: Path) -> list[Path]:
    return sorted(path for path in source.rglob('*')
                  if path.name.lower().endswith(('.tf', '.tf.json'))
                  and path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(source.resolve())
                  and (IGNORED | {'.terraform'}).isdisjoint(path.relative_to(source).parts))


def tflint(executable: list[str], source: Path, native: Path, files: list[Path]) -> list[dict]:
    relative_files = {path.relative_to(source).as_posix() for path in files}
    modules = sorted({path.relative_to(source).parent for path in files})
    if len(files) > 2000 or len(modules) > 100 or sum(path.stat().st_size for path in files) > 25_000_000:
        raise ScannerInputLimitError('TFLint exceeds its file, module, or byte input limit.')
    findings = []
    levels = {'error': 'HIGH', 'warning': 'MEDIUM', 'notice': 'LOW'}
    with tempfile.TemporaryDirectory(prefix='analysis-tflint-') as directory:
        root = Path(directory)
        snapshot = root / 'source'
        config = root / 'trusted.tflint.hcl'
        config.write_text('plugin "terraform" {\n  enabled = true\n  preset = "recommended"\n}\n', encoding='utf-8')
        env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith(('TF_', 'TFLINT_'))}
        env['TFLINT_PLUGIN_DIR'] = str(root / 'plugins')
        for path in files:
            staged = snapshot / path.relative_to(source)
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, staged)
        deadline = time.monotonic() + 180
        for module in modules:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ScannerEvidenceError('TFLint exceeded its shared module time limit.')
            work = snapshot / module
            completed = subprocess.run(
                [*executable, '--format=json', '--no-color', '--call-module-type=none', '--config', str(config)],
                cwd=work, env=env, text=True, encoding='utf-8', capture_output=True, check=False,
                timeout=min(remaining, 30), stdin=subprocess.DEVNULL,
            )
            validate_process(completed, {0, 2})
            if len(completed.stdout.encode('utf-8')) > MAX_NATIVE_BYTES:
                raise ScannerEvidenceError('TFLint module evidence exceeded its byte limit.')
            document = json.loads(completed.stdout)
            if not isinstance(document, dict) or 'issues' not in document or document.get('errors'):
                raise ScannerEvidenceError('TFLint did not produce complete module evidence.')
            for issue in document['issues'] or []:
                rule_info = issue['rule']
                rule = rule_info['name']
                location = issue['range']
                staged_path = work / clean_path(work, location['filename'])
                path = staged_path.relative_to(snapshot).as_posix()
                if path not in relative_files or not re.fullmatch(r'terraform_[a-z0-9_]+', rule):
                    raise ScannerEvidenceError('TFLint returned an unknown rule or source location.')
                start = location['start']
                severity = levels.get(rule_info['severity'].lower(), 'UNKNOWN')
                findings.append(finding(rule, f'TFLint reported {rule}.', severity,
                                        path, start['line'], native_id=f"{rule}:{start['line']}:{start['column']}"))
                if len(findings) > MAX_FINDINGS:
                    raise ScannerEvidenceError('TFLint exceeded its finding limit.')
    native.write_text(json.dumps(findings, sort_keys=True), encoding='utf-8')
    return findings


def tfsec(executable: list[str], source: Path, native: Path, files: list[Path]) -> list[dict]:
    if len(files) > 2000 or sum(path.stat().st_size for path in files) > 25_000_000:
        raise ScannerInputLimitError('tfsec exceeds its Terraform file or byte input limit.')
    relative_files = {path.relative_to(source).as_posix() for path in files}
    findings = []
    with tempfile.TemporaryDirectory(prefix='analysis-tfsec-') as directory:
        root = Path(directory)
        snapshot = root / 'source'
        for path in files:
            staged = snapshot / path.relative_to(source)
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, staged)
        raw = root / 'report.json'
        completed = subprocess.run(
            [*executable, '--format=json', '--out', str(raw), '--no-module-downloads',
             '--disable-grouping', '--no-color', str(snapshot)],
            cwd=root, text=True, encoding='utf-8', capture_output=True, check=False,
            timeout=180, stdin=subprocess.DEVNULL,
        )
        validate_process(completed, {0, 1})
        if not raw.is_file() or raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ScannerEvidenceError('tfsec did not produce bounded Terraform evidence.')
        report = json.loads(raw.read_text(encoding='utf-8'))
        if not isinstance(report, dict) or 'results' not in report:
            raise ScannerEvidenceError('tfsec did not return a results envelope.')
        for issue in report['results'] or []:
            location = issue['location']
            path = clean_path(snapshot, location['filename'])
            rule = issue['long_id']
            if path not in relative_files or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)+', rule):
                raise ScannerEvidenceError('tfsec returned an unknown rule or source location.')
            severity = issue['severity'].upper()
            if severity not in {'CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'INFO'}:
                severity = 'UNKNOWN'
            line = location['start_line']
            findings.append(finding(rule, f'tfsec reported {rule}.', severity, path, line,
                                    native_id=f'{rule}:{line}:{location["end_line"]}'))
        if completed.returncode == 1 and not findings:
            raise ScannerEvidenceError('tfsec failed without reporting a Terraform policy finding.')
    native.write_text(json.dumps(findings, sort_keys=True), encoding='utf-8')
    return findings


def kotlin_diagnostics(channel: str, report: object) -> list[tuple[str, str, int, int]]:
    """Read ktlint JSON or Detekt SARIF without retaining message excerpts."""
    if channel == 'ext-ktlint' and isinstance(report, list):
        return [(document['file'], item['rule'], item['line'], item['column'])
                for document in report for item in document['errors']]
    if channel == 'ext-detekt' and isinstance(report, dict) and isinstance(report.get('runs'), list):
        rows = []
        for run in report['runs']:
            if any(not invocation.get('executionSuccessful', True) for invocation in run.get('invocations', [])):
                raise ScannerEvidenceError('Detekt returned an incomplete invocation.')
            for item in run['results']:
                location = item['locations'][0]['physicalLocation']
                region = location['region']
                rows.append((unquote(location['artifactLocation']['uri']), item['ruleId'],
                             region['startLine'], region['startColumn']))
        return rows
    raise ScannerEvidenceError('Kotlin scanner returned an invalid diagnostic document.')


def kotlin_scan(channel: str, executable: list[str], source: Path, native: Path,
                files: list[Path]) -> list[dict]:
    if len(files) > 3500 or sum(path.stat().st_size for path in files) > 55_000_000:
        raise ScannerInputLimitError('Kotlin scanner exceeds its source file or byte input limit.')
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in {'CLASSPATH', 'JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS'}}
    paths = {path.relative_to(source).as_posix() for path in files}
    with tempfile.TemporaryDirectory(prefix='analysis-kotlin-') as directory:
        work = Path(directory)
        snapshot = work / 'source'
        snapshot.mkdir()
        (snapshot / '.editorconfig').write_text('root = true\n', encoding='ascii')
        for path in sorted(paths):
            staged = snapshot / path
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / path, staged)
        raw = work / 'results.json'
        if channel == 'ext-ktlint':
            arguments = ['--relative', f'--reporter=json,output={raw.as_posix()}', '**/*.kt', '**/*.kts']
            finding_exit = 1
        else:
            arguments = ['--input', '.', '--base-path', '.', '--report', f'sarif:{raw.as_posix()}']
            finding_exit = 2
        completed = subprocess.run([*executable, *arguments], cwd=snapshot, env=env, check=False,
                                   capture_output=True, encoding='utf-8', errors='replace',
                                   timeout=240, stdin=subprocess.DEVNULL)
        validate_process(completed, {0, finding_exit})
        if not raw.is_file() or raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ScannerEvidenceError('Kotlin scanner did not return a bounded diagnostic report.')
        try:
            rows = kotlin_diagnostics(channel, json.loads(raw.read_text(encoding='utf-8')))
        except (KeyError, IndexError, TypeError) as error:
            raise ScannerEvidenceError('Kotlin scanner returned malformed diagnostics.') from error
    findings = []
    name = 'ktlint' if channel == 'ext-ktlint' else 'Detekt'
    for file, rule, line, column in rows:
        if (not isinstance(file, str) or not isinstance(rule, str)
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}', rule)
                or not isinstance(line, int) or not isinstance(column, int)):
            raise ScannerEvidenceError('Kotlin scanner reported an invalid source location or rule.')
        file = file.replace('\\', '/').removeprefix('./')
        if file not in paths:
            raise ScannerEvidenceError('Kotlin scanner reported a file outside staged source.')
        findings.append(finding(rule, f'{name} reported {rule}.', 'LOW', file, line,
                                native_id=f'{rule}:{line}:{column}'))
    if completed.returncode == finding_exit and not findings:
        raise ScannerEvidenceError('Kotlin scanner exited with findings but omitted its evidence.')
    findings.sort(key=lambda item: (item['file'], item['start_line'], item['native_result_id']))
    native.write_text(json.dumps(findings, sort_keys=True), encoding='utf-8')
    return findings


def pmd_sources(source: Path) -> list[Path]:
    return sorted(path for path in source.rglob('*')
                  if path.suffix.lower() in {'.java', '.kt', '.kts'} and path.is_file() and not path.is_symlink()
                  and path.resolve().is_relative_to(source.resolve())
                  and IGNORED.isdisjoint(path.relative_to(source).parts))


def kotlin_sources(source: Path) -> list[Path]:
    return [path for path in pmd_sources(source) if path.suffix.lower() in {'.kt', '.kts'}]


def pmd(executable: list[str], source: Path, native: Path, files: list[Path]) -> list[dict]:
    if len(files) > 3500 or sum(path.stat().st_size for path in files) > 55_000_000:
        raise ScannerInputLimitError('PMD exceeds its JVM source file or byte input limit.')
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in {'CLASSPATH', 'JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS'}
           and not key.upper().startswith('PMD_')}
    levels = {1: 'HIGH', 2: 'HIGH', 3: 'MEDIUM', 4: 'LOW', 5: 'INFO'}
    staged_paths = {path.relative_to(source).as_posix() for path in files}
    findings = []
    with tempfile.TemporaryDirectory(prefix='analysis-pmd-') as directory:
        work = Path(directory)
        snapshot = work / 'source'
        for path in files:
            staged = snapshot / path.relative_to(source)
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, staged)
        rules = ['category/java/errorprone.xml', 'category/java/security.xml', 'category/kotlin/bestpractices.xml']
        raw = work / 'pmd.json'
        completed = subprocess.run(
            [*executable, 'check', '--dir', str(snapshot), '--rulesets', ','.join(rules), '--format', 'json',
             '--relativize-paths-with', str(snapshot), '--report-file', str(raw),
             '--no-cache', '--no-progress', '--threads', '2'],
            cwd=work, env=env, text=True, capture_output=True, encoding='utf-8', errors='replace',
            check=False, timeout=210, stdin=subprocess.DEVNULL,
        )
        validate_process(completed, {0, 4})
        if not raw.is_file() or raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ScannerEvidenceError('PMD did not return a bounded diagnostic report.')
        report = json.loads(raw.read_text(encoding='utf-8'))
        if not isinstance(report.get('files'), list) or report.get('processingErrors') or report.get('configurationErrors'):
            raise ScannerEvidenceError('PMD returned incomplete JVM source coverage.')
        for document in report['files']:
            path = document['filename'].replace('\\', '/').removeprefix('./')
            if path not in staged_paths:
                raise ScannerEvidenceError('PMD reported a file outside the staged JVM sources.')
            for item in document['violations']:
                rule, line = item['rule'], item['beginline']
                if not re.fullmatch(r'[A-Za-z][A-Za-z0-9]{0,127}', rule):
                    raise ScannerEvidenceError('PMD returned an invalid rule identifier.')
                severity = levels.get(item['priority'], 'UNKNOWN')
                findings.append(finding(rule, f'PMD reported {rule}.', severity, path, line,
                                        native_id=f"{rule}:{line}:{item['begincolumn']}"))
    native.write_text(json.dumps(findings, sort_keys=True), encoding='utf-8')
    return findings


def scancode(executable: list[str], source: Path, native: Path) -> list[dict]:
    source = source.resolve()
    files = []
    file_bytes = 0
    for path in source.rglob('*'):
        relative = path.relative_to(source)
        if (not IGNORED.isdisjoint(relative.parts) or path.is_symlink() or not path.is_file()
                or not path.resolve().is_relative_to(source)):
            continue
        file_bytes += path.stat().st_size
        files.append(relative)
        if len(files) > 7500 or file_bytes > 90_000_000:
            raise ScannerInputLimitError('ScanCode exceeds its 7,500-file or 90 MB source input limit.')
    staged_paths = {path.as_posix() for path in files}
    with tempfile.TemporaryDirectory(prefix='analysis-scancode-') as directory:
        work = Path(directory)
        benchmark_cache = os.environ.get('SCANNER_BENCHMARK_SCANCODE_CACHE')
        runtime = Path(benchmark_cache or work) / 'scancode-runtime'
        python = runtime / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        ready = runtime / SCANCODE_VERSION
        if not benchmark_cache or not ready.is_file():
            subprocess.run([*executable, '-I', '-m', 'venv', str(runtime)],
                           cwd=work, capture_output=True, check=True, timeout=90)
            subprocess.run([str(python), '-I', '-m', 'pip', '--isolated', 'install',
                            '--index-url', 'https://pypi.org/simple', '--disable-pip-version-check',
                            '--no-input', '--only-binary=:all:',
                            f'scancode-toolkit=={SCANCODE_VERSION}', f'licensedcode-data=={SCANCODE_VERSION}',
                            f'licensedcode-index=={SCANCODE_VERSION}'],
                           cwd=work, capture_output=True, check=True, timeout=180)
            ready.touch()
        snapshot = work / 'source'
        snapshot.mkdir()
        for path in sorted(files):
            staged = snapshot / path
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / path, staged)
        raw = work / 'inventory.json'
        completed = subprocess.run(
            [str(python), '-I', '-c', 'from scancode.cli import scancode; scancode()',
             '--license', '--package', '--strip-root', '--processes', '2', '--timeout', '20',
             '--no-check-version', '--json', str(raw), str(snapshot)],
            cwd=work, text=True, capture_output=True, encoding='utf-8', errors='replace',
            check=False, timeout=420, stdin=subprocess.DEVNULL,
        )
        validate_process(completed, {0})
        if not raw.is_file() or raw.stat().st_size > MAX_NATIVE_BYTES:
            raise ScannerEvidenceError('ScanCode did not return a bounded source inventory.')
        document = json.loads(raw.read_text(encoding='utf-8'))
        if not isinstance(document.get('files'), list) or not isinstance(document.get('packages'), list):
            raise ScannerEvidenceError('ScanCode returned incomplete source inventory.')
        licenses = []
        for item in document['files']:
            if item.get('scan_errors'):
                raise ScannerEvidenceError('ScanCode could not inventory every staged file.')
            if item.get('type') != 'file':
                continue
            path = item['path']
            if path not in staged_paths:
                raise ScannerEvidenceError('ScanCode reported a file outside the staged source.')
            expression = item.get('detected_license_expression_spdx')
            if isinstance(expression, str) and re.fullmatch(r'[A-Za-z0-9.+() -]{1,300}', expression):
                licenses.append({'file': path, 'expression': expression})
        packages = []
        for package in document['packages']:
            identity = {key: package.get(key) or '' for key in ('name', 'type', 'version')}
            if not all(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9@._/!+~:-]{0,300}', value)
                       for value in identity.values()) or '://' in identity['version']:
                continue
            locations = sorted(set(package.get('datafile_paths') or []) & staged_paths)
            if locations:
                packages.append({**identity, 'manifests': locations})
    licenses.sort(key=lambda item: (item['file'], item['expression']))
    packages.sort(key=lambda item: (item['type'], item['name'], item['version'], item['manifests']))
    native.write_text(json.dumps({'licenses': licenses, 'packages': packages, 'files_scanned': len(files)},
                                 sort_keys=True), encoding='utf-8')
    return []


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    args = parser.parse_args()
    request = json.loads(args.request.read_text(encoding='utf-8'))
    channel = request.get('channel')
    kubernetes_scanners = {'ext-conftest': conftest, 'ext-kube-linter': kube_linter, 'ext-kube-score': kube_score,
                           'ext-pluto': pluto, 'ext-polaris': polaris}
    native_channels = {'ext-retirejs', 'ext-checkmake', 'ext-dotenv-linter', 'ext-git-secrets', 'ext-nosey-parker',
                       'ext-poutine', 'ext-vacuum', 'ext-frizbee', 'ext-kics', 'ext-syft', 'ext-tflint', 'ext-tfsec',
                       'ext-grype', 'ext-scancode',
                       'ext-editorconfig-checker', 'ext-vale', 'ext-lychee', 'ext-eslint-jsx-a11y', 'ext-talisman',
                       'ext-pmd', 'ext-csp-evaluator', *KOTLIN_JARS, *kubernetes_scanners}
    if channel not in set(PINS) | set(NPM_PINS) | native_channels:
        raise ValueError('unsupported scanner portfolio channel')
    target = request['target']
    manifests = kubernetes_manifests(args.source) if channel in kubernetes_scanners else []
    workflows = poutine_workflows(args.source) if channel in {'ext-poutine', 'ext-frizbee'} else []
    infrastructure = kics_inputs(args.source) if channel == 'ext-kics' else []
    terraform = terraform_sources(args.source) if channel in {'ext-tflint', 'ext-tfsec'} else []
    jvm_sources = (kotlin_sources(args.source) if channel in KOTLIN_JARS
                   else pmd_sources(args.source) if channel == 'ext-pmd' else [])
    api_documents = [path for path in openapi_documents(args.source)
                     if not path.is_symlink() and path.resolve().is_relative_to(args.source.resolve())
                     ] if channel == 'ext-vacuum' else []
    python_contracts = {'ext-tach': (tach, tach_config, 'Tach'),
                        'ext-import-linter': (import_linter, import_linter_config, 'Import Linter')}
    contract = python_contracts.get(channel)
    config_file = contract[1](args.source) if contract else None
    reason = None
    if channel in kubernetes_scanners and not manifests:
        reason = 'No Kubernetes YAML manifests were found.'
    elif contract and config_file is None:
        reason = f'No {contract[2]} policy was configured for the selected revision.'
    elif channel in {'ext-poutine', 'ext-frizbee'} and not workflows:
        reason = 'No GitHub Actions workflow or action metadata files were found.'
    elif channel == 'ext-vacuum' and not api_documents:
        reason = 'No OpenAPI or Swagger documents were found in the selected revision.'
    elif channel in {'ext-tflint', 'ext-tfsec'} and not terraform:
        reason = 'No Terraform module sources were found in the selected revision.'
    elif channel in KOTLIN_JARS and not jvm_sources:
        reason = 'No Kotlin sources were found in the selected revision.'
    elif channel == 'ext-pmd' and not jvm_sources:
        reason = 'No Java or Kotlin sources were found in the selected revision.'
    elif channel == 'ext-kics' and (sys.platform != 'linux' or not infrastructure):
        reason = ('KICS requires a Linux Docker runner.' if sys.platform != 'linux'
                  else 'No supported infrastructure files were found in the selected revision.')
    elif channel == 'ext-pytype' and (sys.platform != 'linux' or not (3, 10) <= sys.version_info[:2] <= (3, 12)):
        reason = 'Pytype requires the supported Linux Python 3.10–3.12 runtime.'
    if reason:
        result = {'source_repository': target['source_repository'], 'source_sha': target['head_sha'],
                  'status': 'NOT_APPLICABLE', 'reason': reason,
                  'findings': [], 'native_artifacts': []}
        args.output.write_text(json.dumps(result, sort_keys=True), encoding='utf-8')
        return
    native = args.output.parent / 'native.json'
    functions = {
        'ext-pip-audit': pip_audit, 'ext-detect-secrets': detect_secrets, 'ext-talisman': talisman,
        'ext-git-secrets': git_secrets,
        'ext-nosey-parker': nosey_parker,
        'ext-yamllint': yamllint, 'ext-actionlint': actionlint,
        'ext-shellcheck': shellcheck,
        'ext-mypy': mypy, 'ext-pylint': pylint, 'ext-deptry': deptry, 'ext-pytype': pytype, 'ext-syft': syft,
        'ext-grype': grype,
        'ext-scancode': scancode,
        'ext-basedpyright': basedpyright, 'ext-oxlint': oxlint,
        'ext-biome': biome, 'ext-knip': knip, 'ext-lockfile-lint': lockfile_lint,
        'ext-fawltydeps': fawltydeps, 'ext-picklescan': picklescan,
        'ext-fickling': fickling, 'ext-secretlint': secretlint,
        'ext-spectral': spectral, 'ext-markdownlint': markdownlint,
        'ext-jscpd': jscpd, 'ext-flake8-bugbear': flake8_bugbear,
        'ext-dlint': dlint, 'ext-dodgy': dodgy, 'ext-interrogate': interrogate,
        'ext-depcheck': depcheck, 'ext-madge': madge, 'ext-htmlhint': htmlhint,
        'ext-dependency-cruiser': dependency_cruiser, 'ext-type-coverage': type_coverage,
        'ext-taplo': taplo, 'ext-gitlint': gitlint, 'ext-nu-html-checker': nu_html_checker,
        'ext-checkmake': checkmake, 'ext-dotenv-linter': dotenv_linter,
        'ext-editorconfig-checker': editorconfig_checker,
        'ext-vale': vale, 'ext-lychee': lychee,
        'ext-eslint-jsx-a11y': eslint_jsx_a11y,
        'ext-npm-audit': npm_audit,
        'ext-stylelint': stylelint, 'ext-html-validate': html_validate,
        'ext-sqlfluff': sqlfluff, 'ext-lizard': lizard,
        'ext-flawfinder': flawfinder, 'ext-cfn-lint': cfn_lint,
    }
    stage = 'Scanner installation'
    version = ''
    try:
        policies: list[Policy] = []
        if channel == 'ext-csp-evaluator':
            try:
                policies = discover_policies(args.source)
            except ValueError as error:
                raise ScannerInputLimitError(str(error)) from error
            if not policies:
                result = {'source_repository': target['source_repository'], 'source_sha': target['head_sha'],
                          'status': 'NOT_APPLICABLE', 'reason': 'No HTML meta CSP policies were found.',
                          'findings': [], 'native_artifacts': []}
                args.output.write_text(json.dumps(result, sort_keys=True), encoding='utf-8')
                return
        executable, version = install(channel, args.output.parent)
        stage = 'Scanner execution'
        if channel in kubernetes_scanners:
            findings = kubernetes_scanners[channel](executable, args.source, native, manifests)
        elif channel == 'ext-poutine':
            findings = poutine(executable, args.source, native, workflows)
        elif channel == 'ext-frizbee':
            findings = frizbee(executable, args.source, native, workflows)
        elif channel == 'ext-vacuum':
            findings = vacuum(executable, args.source, native, api_documents)
        elif channel == 'ext-kics':
            findings = kics(executable, args.source, native, infrastructure)
        elif channel == 'ext-tflint':
            findings = tflint(executable, args.source, native, terraform)
        elif channel == 'ext-tfsec':
            findings = tfsec(executable, args.source, native, terraform)
        elif channel == 'ext-pmd':
            findings = pmd(executable, args.source, native, jvm_sources)
        elif channel == 'ext-csp-evaluator':
            findings = csp_evaluator(executable[0], native, policies)
        elif channel in KOTLIN_JARS:
            findings = kotlin_scan(channel, executable, args.source, native, jvm_sources)
        elif contract and config_file is not None:
            findings = contract[0](executable, args.source, native, config_file)
        else:
            scan = retire if channel == 'ext-retirejs' else functions[channel]
            findings = scan(executable, args.source, native)
    except (ScannerInputLimitError, ScannerEvidenceError, ScannerProcessError, subprocess.TimeoutExpired,
            subprocess.CalledProcessError,
            json.JSONDecodeError, OSError) as error:
        if isinstance(error, (ScannerInputLimitError, ScannerEvidenceError)):
            reason = str(error)
        elif isinstance(error, ScannerProcessError):
            reason = f'{stage} {error}.'
        elif isinstance(error, subprocess.TimeoutExpired):
            reason = f'{stage} exceeded its time limit.'
        elif isinstance(error, subprocess.CalledProcessError):
            reason = f'{stage} failed before native evidence was available.'
        elif isinstance(error, json.JSONDecodeError):
            reason = f'{stage} returned malformed JSON evidence.'
        else:
            reason = f'{stage} could not open a required file or launch a required command.'
        result = {'source_repository': target['source_repository'], 'source_sha': target['head_sha'],
                  'status': 'OPERATIONAL_FAILURE', 'reason': reason,
                  'findings': [], 'native_artifacts': []}
        if isinstance(error, ScannerPartialEvidenceError) and native.is_file() and native.stat().st_size <= MAX_NATIVE_BYTES:
            result['native_artifacts'] = ['native.json']
            if version:
                result['scanner_version'] = version
        args.output.write_text(json.dumps(result, sort_keys=True), encoding='utf-8')
        return
    if len(findings) > MAX_FINDINGS or native.stat().st_size > MAX_NATIVE_BYTES:
        raise ValueError('scanner evidence exceeds the bounded result limit')
    for row in findings:
        row.update(tool_version=version, ruleset_version=version)
    completion_reason = 'Pinned credentialless scanner completed; sanitized native evidence retained.'
    if channel == 'ext-pytype':
        completion_reason = ('Pytype checked every Python file. The native report lists any files '
                             'that required approximate quick mode after full-check timeouts or missing reports.')
    result = {
        'source_repository': target['source_repository'], 'source_sha': target['head_sha'],
        'status': 'COMPLETED', 'reason': completion_reason,
        'findings': findings, 'native_artifacts': ['native.json'], 'scanner_version': version,
    }
    args.output.write_text(json.dumps(result, sort_keys=True), encoding='utf-8')


if __name__ == '__main__':
    main()
