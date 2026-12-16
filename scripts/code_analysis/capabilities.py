"""Deterministic capability evidence from an immutable source checkout."""
from __future__ import annotations

import hashlib
import json
import re
import tomllib
from functools import lru_cache
from pathlib import Path

IGNORED = {'.git', '.venv', 'venv', 'node_modules', 'vendor', 'dist', 'build',
           '.tox', '.mypy_cache', '.pytest_cache', 'coverage', '.next'}
MAX_FILES = 200_000
MAX_MANIFEST_BYTES = 1_000_000
ROOT = Path(__file__).resolve().parents[2]
RULES_PATH = ROOT / 'config/code-analysis/repo-profile-rules.json'
LANGUAGES = {
    'python': {'.py'},
    'javascript-typescript': {'.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'},
    'typescript': {'.ts', '.tsx'},
    'go': {'.go'}, 'rust': {'.rs'}, 'jvm': {'.java', '.kt', '.kts'},
    'kotlin': {'.kt', '.kts'},
    'ruby': {'.rb'}, 'php': {'.php'}, 'dotnet': {'.cs', '.fs'},
    'shell': {'.sh', '.bash', '.zsh', '.ksh'},
    'html': {'.html', '.htm', '.xhtml'},
    'css': {'.css'},
    'sql': {'.sql'},
    'c-cpp': {'.c', '.h', '.cc', '.cpp', '.cxx', '.hpp'},
}
DEPENDENCY_NAMES = {
    'Cargo.lock', 'Cargo.toml', 'Gemfile', 'Gemfile.lock', 'Pipfile', 'Pipfile.lock',
    'composer.json', 'composer.lock', 'go.mod', 'go.sum', 'gradle.lockfile',
    'package-lock.json', 'package.json', 'pnpm-lock.yaml', 'poetry.lock',
    'pyproject.toml', 'requirements.txt', 'requirements-dev.txt',
    'requirements-test.txt', 'setup.cfg', 'setup.py', 'uv.lock', 'yarn.lock',
}
MODEL_SUFFIXES = {'.bin', '.ckpt', '.h5', '.joblib', '.keras', '.npy', '.npz', '.onnx',
                  '.pkl', '.pickle', '.pt', '.pth', '.safetensors'}


def contains_yaml_key(text: str, keys: set[str], *, list_item: bool = False) -> bool:
    """Find an exact top-level-ish YAML key with linear, bounded parsing."""
    for line in text.splitlines():
        candidate = line.lstrip()
        if list_item and candidate.startswith('-'):
            candidate = candidate[1:].lstrip()
        key, separator, _value = candidate.partition(':')
        if separator and key in keys:
            return True
    return False


def capability_excluded_path_prefixes(profile: dict | None = None) -> tuple[str, ...]:
    values = (profile or {}).get('capability_excluded_path_prefixes', [])
    if (not isinstance(values, list) or len(values) > 32 or len(values) != len(set(values))
            or any(not isinstance(value, str) or len(value) <= 1 or len(value) > 512
                   or not value.endswith('/') or "\\" in value or ':' in value
                   or Path(value).is_absolute() or '..' in Path(value).parts for value in values)):
        raise ValueError('capability exclusions must be unique bounded repository-relative directory prefixes')
    return tuple(values)


def detect_paths(paths: list[str], profile: dict | None = None) -> dict:
    """Detect capabilities from a bounded immutable Git tree without source execution."""
    if (len(paths) > MAX_FILES or any(not isinstance(path, str) or not path
                                      or len(path) > 4096 or '\x00' in path for path in paths)):
        raise ValueError('immutable source capability inventory is invalid')
    prefixes = capability_excluded_path_prefixes(profile)
    paths = [path for path in paths if not path.startswith(prefixes)]
    evidence: dict[str, set[str]] = {'repository': {'.'}}

    def add(name: str, path: str) -> None:
        evidence.setdefault(name, set()).add(path)

    for path in paths:
        name = path.rsplit('/', 1)[-1]
        original_suffix = Path(name).suffix
        suffix = original_suffix.lower()
        for language, suffixes in LANGUAGES.items():
            if suffix in suffixes:
                add(f'language:{language}', path)
                if language != 'shell':
                    add('language:any-codeql', path)
        if name in DEPENDENCY_NAMES or re.fullmatch(r'requirements[^/]*\.txt', name):
            add('artifact:dependency-manifest', path)
        if re.fullmatch(r'(requirements[^/]*\.txt|pyproject\.toml|setup\.py|Pipfile|poetry\.lock|uv\.lock)', name):
            add('build:pip', path)
        if name in {'package.json', 'package-lock.json', 'pnpm-lock.yaml', 'yarn.lock'}:
            add('build:npm', path)
        if name in {'package-lock.json', 'pnpm-lock.yaml', 'yarn.lock'}:
            add('artifact:lockfile', path)
        if name in {'package-lock.json', 'npm-shrinkwrap.json'}:
            add('artifact:npm-lockfile', path)
        if name == 'composer.lock':
            add('artifact:composer-lockfile', path)
        if name == 'Gemfile.lock':
            add('artifact:gem-lockfile', path)
        if name in {'Cargo.toml', 'Cargo.lock'}:
            add('build:cargo', path)
        if name in {'go.mod', 'go.sum'}:
            add('build:go', path)
        if name in {'pom.xml', 'build.gradle', 'build.gradle.kts', 'gradle.lockfile'}:
            add('build:jvm', path)
        if name == 'Dockerfile' or name.startswith('Dockerfile.'):
            add('artifact:dockerfile', path)
            add('surface:container', path)
        if name in {'docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml'}:
            add('surface:container', path)
        if path.startswith('.github/workflows/') and suffix in {'.yml', '.yaml'}:
            add('surface:github-actions', path)
        if suffix == '.tf' or name.endswith('.tf.json'):
            add('artifact:terraform', path)
            add('surface:iac', path)
        if name in {'serverless.yml', 'serverless.yaml'}:
            add('surface:iac', path)
        if suffix in {'.yml', '.yaml'}:
            add('surface:yaml', path)
        lower_path = path.lower()
        if name == 'ansible.cfg' or '/roles/' in f'/{lower_path}' or '/playbooks/' in f'/{lower_path}':
            add('artifact:ansible', path)
        if suffix in MODEL_SUFFIXES:
            add('artifact:ml-model', path)
        if lower_path == '.code-analysis/shipping-images.json':
            add('artifact:shipping-image', path)
        if lower_path == '.code-analysis/signed-containers.json':
            add('artifact:signed-container', path)
        if lower_path == '.code-analysis/slsa-targets.json' or lower_path.endswith(('.intoto.jsonl', '.intoto.json')):
            add('artifact:provenance', path)
        if suffix == '.toml':
            add('artifact:toml', path)
        if suffix in {'.html', '.htm'}:
            add('artifact:html-document', path)
        if name.lower() in {'makefile', 'gnumakefile'} or suffix in {'.mk', '.make'}:
            add('artifact:makefile', path)
        if name in {'.env.example', '.env.sample', '.env.template', '.env.dist'}:
            add('artifact:dotenv-template', path)
        if name == '.editorconfig':
            add('artifact:editorconfig', path)
        if suffix in {'.md', '.markdown'}:
            add('language:markdown', path)
        if suffix in {'.md', '.markdown', '.html', '.htm'}:
            add('artifact:link-document', path)
        if original_suffix in {'.jsx', '.tsx'}:
            add('artifact:jsx-source', path)
        if re.fullmatch(r'(openapi|swagger)\.(json|ya?ml)', name, re.IGNORECASE):
            add('api:openapi', path)
        if suffix in {'.graphql', '.gql'}:
            add('api:graphql', path)
        if suffix in {'.pkl', '.pickle', '.joblib', '.pt', '.pth', '.bin', '.npy', '.npz'}:
            add('artifact:pickle-model', path)
        if name in {'mcp.json', 'mcp.yaml', 'mcp.yml'} or '.mcp' in path.split('/'):
            add('surface:mcp', path)
            add('surface:agentic-workflow', path)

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
    if profile.get('mode') == 'agentic-soc' and len(evidence.get('artifact:dockerfile', set())) >= 2:
        add('artifact:shipping-image', 'trusted-project-profile')
    return {'schema_version': 'source-capabilities-v1',
            'capabilities': sorted(evidence),
            'evidence': {name: sorted(values)[:100] for name, values in sorted(evidence.items())},
            'file_count': len(paths)}


def identity(inventory: dict) -> dict:
    encoded = json.dumps(inventory, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
    return {'schema_version': 'source-capability-identity-v1',
            'inventory_schema_version': inventory['schema_version'],
            'digest': hashlib.sha256(encoded).hexdigest(),
            'capabilities': inventory['capabilities'], 'evidence': inventory['evidence'],
            'file_count': inventory['file_count']}


def _bounded_text(path: Path) -> str:
    if path.is_symlink() or path.stat().st_size > MAX_MANIFEST_BYTES:
        return ''
    return path.read_text(encoding='utf-8', errors='replace')


@lru_cache(maxsize=1)
def profile_rules() -> dict:
    value = json.loads(RULES_PATH.read_text(encoding='utf-8'))
    if value.get('schema_version') != 'repo-profile-rules-v1':
        raise ValueError('repository profile rules are incompatible')
    return value


def _dependency_name(value: object) -> str:
    name = re.split(r'[<>=!~\[ ;]', str(value).strip(), 1)[0].lower().replace('_', '-')
    return name if re.fullmatch(r'(?:@[a-z0-9._-]+/)?[a-z0-9][a-z0-9._/-]*', name) else ''


def dependency_names(name: str, text: str) -> set[str]:
    """Parse dependency names only from allowlisted manifest fields."""
    try:
        if name in {'package.json', 'package-lock.json', 'npm-shrinkwrap.json'}:
            data = json.loads(text)
            npm_values: set[str] = set()
            for field in ('dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies'):
                if isinstance(data.get(field), dict):
                    npm_values.update(data[field])
            packages = data.get('packages')
            if isinstance(packages, dict):
                for package_path, package in packages.items():
                    if package_path.startswith('node_modules/'):
                        npm_values.add(package_path.removeprefix('node_modules/'))
                    if isinstance(package, dict):
                        for field in ('dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies'):
                            if isinstance(package.get(field), dict):
                                npm_values.update(package[field])
            return {normalized for value in npm_values if (normalized := _dependency_name(value))}
        if name == 'Pipfile.lock':
            data = json.loads(text)
            lock_values: set[str] = set()
            for field in ('default', 'develop'):
                if isinstance(data.get(field), dict):
                    lock_values.update(data[field])
            return {normalized for value in lock_values if (normalized := _dependency_name(value))}
        if name == 'pyproject.toml':
            data = tomllib.loads(text)
            toml_values: list[object] = list(data.get('project', {}).get('dependencies', []))
            for group in data.get('project', {}).get('optional-dependencies', {}).values():
                toml_values.extend(group)
            poetry = data.get('tool', {}).get('poetry', {})
            if isinstance(poetry.get('dependencies'), dict):
                toml_values.extend(poetry['dependencies'])
            for group in poetry.get('group', {}).values():
                if isinstance(group, dict) and isinstance(group.get('dependencies'), dict):
                    toml_values.extend(group['dependencies'])
            return {normalized for value in toml_values if (normalized := _dependency_name(value))}
        if name in {'Pipfile', 'poetry.lock'}:
            data = tomllib.loads(text)
            manifest_values: list[object] = []
            if name == 'Pipfile':
                for field in ('packages', 'dev-packages'):
                    if isinstance(data.get(field), dict):
                        manifest_values.extend(data[field])
            else:
                manifest_values.extend(package.get('name', '') for package in data.get('package', [])
                                       if isinstance(package, dict))
            return {normalized for value in manifest_values if (normalized := _dependency_name(value))}
        if name.startswith('requirements') and name.endswith('.txt'):
            return {normalized for line in text.splitlines()
                    if line.strip() and not line.lstrip().startswith(('#', '-'))
                    if (normalized := _dependency_name(line))}
    except (OSError, ValueError, TypeError, tomllib.TOMLDecodeError, json.JSONDecodeError):
        return set()
    return set()


def _dependencies(path: Path) -> set[str]:
    return dependency_names(path.name, _bounded_text(path))


def detect(source: Path, profile: dict | None = None) -> dict:
    """Return auditable capability names and the source paths that proved them."""
    root = source.resolve()
    paths: list[str] = []
    manifests: list[str] = []
    dockerfiles: list[str] = []
    dependencies: set[str] = set()

    prefixes = capability_excluded_path_prefixes(profile)
    for path in root.rglob('*'):
        relative_path = path.relative_to(root)
        if any(part in IGNORED for part in relative_path.parts):
            continue
        if not path.is_file():
            continue
        if len(paths) >= MAX_FILES:
            raise ValueError('immutable source capability inventory exceeds the bounded file limit')
        relative = relative_path.as_posix()
        if relative.startswith(prefixes):
            continue
        paths.append(relative)
        if path.name in DEPENDENCY_NAMES or re.fullmatch(r'requirements[^/]*\.txt', path.name):
            manifests.append(relative)
            dependencies.update(_dependencies(path))
        if path.name == 'Dockerfile' or path.name.startswith('Dockerfile.'):
            dockerfiles.append(relative)
    inventory = detect_paths(paths, profile)
    evidence = {name: set(values) for name, values in inventory['evidence'].items()}

    def add(name: str, relative: str) -> None:
        evidence.setdefault(name, set()).add(relative)

    for relative in paths:
        path = root / relative
        if path.suffix.lower() not in {'.yml', '.yaml', '.json'}:
            continue
        text = _bounded_text(path)
        if re.search(r'(?m)^\s*(apiVersion|kind):\s*', text):
            add('surface:kubernetes', relative)
        if re.search(r'(?im)^\s*(openapi|swagger):\s*', text):
            add('api:openapi', relative)
        if 'AWSTemplateFormatVersion' in text or re.search(r'(?m)^\s*Type:\s*AWS::', text):
            add('surface:cloudformation', relative)
            add('artifact:cloudformation', relative)
        if contains_yaml_key(text, {'hosts', 'tasks', 'roles'}, list_item=True):
            add('artifact:ansible', relative)

    for capability, expected in profile_rules()['capability_dependencies'].items():
        if dependencies & set(expected):
            add(capability, 'dependency-manifest')
    return {
        'schema_version': 'source-capabilities-v1',
        'capabilities': sorted(evidence),
        'evidence': {name: sorted(paths)[:100] for name, paths in sorted(evidence.items())},
        'dependency_manifests': sorted(manifests),
        'dockerfiles': sorted(dockerfiles),
        'file_count': len(paths),
    }
