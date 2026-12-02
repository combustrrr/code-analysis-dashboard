"""Deterministic capability evidence from an immutable source checkout."""
from __future__ import annotations

import json
import re
from pathlib import Path

import tomllib

IGNORED = {'.git', '.venv', 'venv', 'node_modules', 'vendor', 'dist', 'build',
           '.tox', '.mypy_cache', '.pytest_cache', 'coverage', '.next'}
MAX_FILES = 200_000
MAX_MANIFEST_BYTES = 1_000_000
LANGUAGES = {
    'python': {'.py'},
    'javascript-typescript': {'.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'},
    'go': {'.go'}, 'rust': {'.rs'}, 'jvm': {'.java', '.kt', '.kts'},
    'ruby': {'.rb'}, 'php': {'.php'}, 'dotnet': {'.cs', '.fs'},
    'shell': {'.sh', '.bash', '.zsh', '.ksh'},
}
DEPENDENCY_NAMES = {
    'Cargo.lock', 'Cargo.toml', 'Gemfile', 'Gemfile.lock', 'Pipfile', 'Pipfile.lock',
    'composer.json', 'composer.lock', 'go.mod', 'go.sum', 'gradle.lockfile',
    'package-lock.json', 'package.json', 'pnpm-lock.yaml', 'poetry.lock',
    'pyproject.toml', 'requirements.txt', 'requirements-dev.txt',
    'requirements-test.txt', 'setup.cfg', 'setup.py', 'uv.lock', 'yarn.lock',
}


def _bounded_text(path: Path) -> str:
    if path.is_symlink() or path.stat().st_size > MAX_MANIFEST_BYTES:
        return ''
    return path.read_text(encoding='utf-8', errors='replace')


def _dependencies(path: Path) -> set[str]:
    try:
        if path.name == 'package.json':
            data = json.loads(_bounded_text(path))
            return set(data.get('dependencies') or {}) | set(data.get('devDependencies') or {})
        if path.name == 'pyproject.toml':
            data = tomllib.loads(_bounded_text(path))
            values = list(data.get('project', {}).get('dependencies', []))
            for group in data.get('project', {}).get('optional-dependencies', {}).values():
                values.extend(group)
            return {re.split(r'[<>=!~\[ ;]', str(value), 1)[0].lower() for value in values}
        if path.name.startswith('requirements') and path.suffix == '.txt':
            return {re.split(r'[<>=!~\[ ;]', line.strip(), 1)[0].lower()
                    for line in _bounded_text(path).splitlines()
                    if line.strip() and not line.lstrip().startswith(('#', '-'))}
    except (OSError, ValueError, TypeError, tomllib.TOMLDecodeError, json.JSONDecodeError):
        return set()
    return set()


def detect(source: Path, profile: dict | None = None) -> dict:
    """Return auditable capability names and the source paths that proved them."""
    root = source.resolve()
    evidence: dict[str, set[str]] = {'repository': {'.'}}
    manifests: list[str] = []
    dockerfiles: list[str] = []
    dependencies: set[str] = set()
    count = 0

    def add(name: str, relative: str) -> None:
        evidence.setdefault(name, set()).add(relative)

    for path in root.rglob('*'):
        relative_path = path.relative_to(root)
        if any(part in IGNORED for part in relative_path.parts):
            continue
        if not path.is_file():
            continue
        count += 1
        if count > MAX_FILES:
            raise ValueError('immutable source capability inventory exceeds the bounded file limit')
        relative = relative_path.as_posix()
        suffix = path.suffix.lower()
        for language, suffixes in LANGUAGES.items():
            if suffix in suffixes:
                add(f'language:{language}', relative)
                add('language:any-codeql', relative)
        if path.name in DEPENDENCY_NAMES or re.fullmatch(r'requirements[^/]*\.txt', path.name):
            manifests.append(relative)
            add('artifact:dependency-manifest', relative)
            dependencies.update(_dependencies(path))
        if path.name in {'requirements.txt', 'pyproject.toml', 'setup.py', 'Pipfile',
                         'poetry.lock', 'uv.lock'} or path.name.startswith('requirements'):
            add('build:pip', relative)
        if path.name in {'package.json', 'package-lock.json', 'pnpm-lock.yaml', 'yarn.lock'}:
            add('build:npm', relative)
        if path.name in {'Cargo.toml', 'Cargo.lock'}:
            add('build:cargo', relative)
        if path.name in {'go.mod', 'go.sum'}:
            add('build:go', relative)
        if path.name in {'pom.xml', 'build.gradle', 'build.gradle.kts', 'gradle.lockfile'}:
            add('build:jvm', relative)
        if path.name == 'Dockerfile' or path.name.startswith('Dockerfile.'):
            dockerfiles.append(relative)
            add('artifact:dockerfile', relative)
            add('surface:container', relative)
        if path.name in {'docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml'}:
            add('surface:container', relative)
        if relative.startswith('.github/workflows/') and suffix in {'.yml', '.yaml'}:
            add('surface:github-actions', relative)
        if suffix == '.tf' or path.name in {'serverless.yml', 'serverless.yaml'}:
            add('surface:iac', relative)
        if suffix in {'.yml', '.yaml'}:
            add('surface:yaml', relative)
            text = _bounded_text(path)
            if re.search(r'(?m)^\s*(apiVersion|kind):\s*', text):
                add('surface:kubernetes', relative)
            if re.search(r'(?im)^\s*(openapi|swagger):\s*', text):
                add('api:openapi', relative)
        if path.name.lower() in {'openapi.json', 'swagger.json'}:
            add('api:openapi', relative)
        if suffix in {'.graphql', '.gql'}:
            add('api:graphql', relative)
        if path.name in {'mcp.json', 'mcp.yaml', 'mcp.yml'} or '.mcp' in relative_path.parts:
            add('surface:mcp', relative)

    ui_dependencies = {'react', 'react-dom', 'vue', '@angular/core', 'svelte', 'next', 'vite'}
    if dependencies & ui_dependencies:
        add('surface:ui', 'dependency-manifest')
    agent_dependencies = {'mcp', '@modelcontextprotocol/sdk', 'langchain', 'langgraph', 'crewai'}
    if dependencies & agent_dependencies:
        add('surface:mcp', 'dependency-manifest')
    profile = profile or {}
    if all(key in profile for key in ('frontend_build_command', 'frontend_preview_command',
                                       'frontend_preview_url', 'frontend_lighthouse_budgets')):
        add('configured:frontend-profile', 'trusted-project-profile')
        if 'language:javascript-typescript' in evidence:
            add('surface:ui', 'trusted-project-profile')
    commands = profile.get('commands', {}) if isinstance(profile.get('commands', {}), dict) else {}
    if 'coverage' in commands or profile.get('python_test_command'):
        add('runtime:python-tests', 'trusted-project-profile')
    if 'atheris' in commands:
        add('runtime:python-fuzz-target', 'trusted-project-profile')
    if 'schemathesis' in commands or profile.get('openapi_url'):
        add('api:openapi', 'trusted-project-profile')
    if profile.get('mode') == 'agentic-soc' and len(dockerfiles) >= 2:
        add('artifact:shipping-image', 'trusted-project-profile')
    return {
        'schema_version': 'source-capabilities-v1',
        'capabilities': sorted(evidence),
        'evidence': {name: sorted(paths)[:100] for name, paths in sorted(evidence.items())},
        'dependency_manifests': sorted(manifests),
        'dockerfiles': sorted(dockerfiles),
        'file_count': count,
    }
