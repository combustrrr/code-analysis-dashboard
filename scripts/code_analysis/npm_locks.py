"""Validated npm runtime locks used by generated scanner workflows."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNYK_LOCK = Path(".ci/npm-locks/snyk-cli/package-lock.json")
SNYK_VERSION = "1.1309.1"
SNYK_INTEGRITY = "sha512-KeACBorVagKtjxOvYMYY8EMIfQJ9hdqRpzJrd9DH3BSFX3DVlzOP8VY+LyMiZTIzJAO1fkYXRhvIb+6fdVQ14w=="
SNYK_BUNDLED_SEMVER = "7.5.2"
SNYK_BUNDLED_SEMVER_PATH = "node_modules/snyk/node_modules/global-agent/node_modules/semver"


def validate_snyk_lock(root: Path = ROOT) -> dict:
    """Reject mutable, unhashed, or unexpectedly resolved Snyk lock graphs."""
    document = json.loads((root / SNYK_LOCK).read_text(encoding="utf-8"))
    packages = document.get("packages")
    if document.get("lockfileVersion") != 3 or not isinstance(packages, dict):
        raise ValueError("Snyk npm lock must use lockfileVersion 3")
    root_package = packages.get("")
    snyk = packages.get("node_modules/snyk")
    bundled_semver = packages.get(SNYK_BUNDLED_SEMVER_PATH)
    if (not isinstance(root_package, dict)
            or root_package.get("dependencies") != {"snyk": SNYK_VERSION}
            or not isinstance(snyk, dict)
            or snyk.get("version") != SNYK_VERSION
            or snyk.get("integrity") != SNYK_INTEGRITY):
        raise ValueError("Snyk npm lock identity or SHA-512 integrity changed")
    if (not isinstance(bundled_semver, dict)
            or bundled_semver.get("version") != SNYK_BUNDLED_SEMVER
            or bundled_semver.get("inBundle") is not True):
        raise ValueError(
            "Snyk bundled semver identity changed; review the security quarantine"
        )
    for path, package in packages.items():
        if not path.startswith("node_modules/") or not isinstance(package, dict):
            continue
        # Bundled children are bytes inside the integrity-checked Snyk tarball.
        if package.get("inBundle") is True:
            continue
        integrity = package.get("integrity")
        if not isinstance(integrity, str) or not integrity.startswith("sha512-"):
            raise ValueError(f"npm dependency lacks SHA-512 integrity: {path}")
    return document


def snyk_install_command(tooling_root: str = "$GITHUB_WORKSPACE") -> str:
    validate_snyk_lock()
    prefix = f'{tooling_root}/.ci/npm-locks/snyk-cli'
    return (f'npm ci --ignore-scripts --no-audit --no-fund --prefix "{prefix}"\n'
            f'echo "{prefix}/node_modules/.bin" >> "$GITHUB_PATH"')
