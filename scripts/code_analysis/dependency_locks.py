"""Fail-closed helpers for hash-locked Python workflow dependencies."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK_DIRECTORY = Path(".ci/python-locks")
LOCKS = {
    "atheris-py312": "atheris-py312.txt",
    "checkov-py311": "checkov-py311.txt",
    "ci-py311": "ci-py311.txt",
    "njsscan-py311": "njsscan-py311.txt",
    "portable-atheris-py311": "portable-atheris-py311.txt",
    "portable-coverage-py311": "portable-coverage-py311.txt",
    "schemathesis-py311": "schemathesis-py311.txt",
    "semgrep-py311": "semgrep-py311.txt",
    "trusted-runtime-py312": "trusted-runtime-py312.txt",
    "zizmor-py311": "zizmor-py311.txt",
}
HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}(?:\s|$)")


def lock_path(name: str, root: str = ".") -> str:
    """Return a quoted, repository-relative lock path for a reviewed profile."""
    try:
        filename = LOCKS[name]
    except KeyError as error:
        raise ValueError(f"unknown Python dependency lock: {name}") from error
    prefix = root.rstrip("/")
    path = f"{prefix}/{LOCK_DIRECTORY.as_posix()}/{filename}"
    return path.removeprefix("./") if root == "." else path


def install_command(name: str, root: str = ".") -> str:
    """Render the only approved Python package install form for workflows."""
    return (
        "python -m pip install --disable-pip-version-check --no-input "
        f'--require-hashes --only-binary=:all: --requirement "{lock_path(name, root)}"'
    )


def validate_lock(name: str) -> list[str]:
    """Validate that every resolved requirement block carries a SHA-256 hash."""
    path = ROOT / LOCK_DIRECTORY / LOCKS[name]
    if not path.is_file():
        return [f"{path.relative_to(ROOT).as_posix()}: reviewed lock is missing"]
    text = path.read_text(encoding="utf-8")
    blocks: list[str] = []
    current = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("--hash=") and current:
            current += " " + line
            continue
        if line.startswith("--"):
            continue
        if current:
            blocks.append(current)
        current = line
    if current:
        blocks.append(current)
    errors = []
    for block in blocks:
        requirement = block.rstrip("\\").strip()
        if "==" not in requirement or not HASH.search(requirement):
            errors.append(
                f"{path.relative_to(ROOT).as_posix()}: unhashed or unpinned requirement {requirement!r}"
            )
    if not blocks:
        errors.append(f"{path.relative_to(ROOT).as_posix()}: reviewed lock is empty")
    return errors


def validate_all_locks() -> list[str]:
    return [error for name in LOCKS for error in validate_lock(name)]
