"""Regenerate Linux workflow dependency locks with a reviewed uv compiler."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from scripts.code_analysis.dependency_locks import LOCKS, ROOT, validate_all_locks
from scripts.code_analysis.process_access import required_executable

PLATFORM = "x86_64-manylinux_2_34"
PYTHON_VERSIONS = {name: "3.12" if name.endswith("py312") else "3.11" for name in LOCKS}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--uv", type=Path)
    args = parser.parse_args()
    uv = str(args.uv.resolve(strict=True)) if args.uv else required_executable("uv")
    requirements = (
        (ROOT / ".ci/requirements.txt").read_text(encoding="utf-8").splitlines()
    )
    uv_pins = [
        line.removeprefix("uv==") for line in requirements if line.startswith("uv==")
    ]
    if len(uv_pins) != 1:
        raise SystemExit(".ci/requirements.txt must contain one exact uv compiler pin")
    expected_version = uv_pins[0]
    version = subprocess.check_output([uv, "--version"], text=True).strip()
    if not (
        version == f"uv {expected_version}"
        or version.startswith(f"uv {expected_version} ")
    ):
        raise SystemExit(f"uv {expected_version} is required; found {version}")
    lock_root = ROOT / ".ci/python-locks"
    for name, output_name in LOCKS.items():
        subprocess.run(
            [
                uv,
                "pip",
                "compile",
                str(lock_root / f"{name}.in"),
                "--output-file",
                str(lock_root / output_name),
                "--python-version",
                PYTHON_VERSIONS[name],
                "--python-platform",
                PLATFORM,
                "--only-binary",
                ":all:",
                "--generate-hashes",
                "--no-annotate",
                "--custom-compile-command",
                "python -m scripts.code_analysis.generate_python_locks",
                "--quiet",
            ],
            cwd=ROOT,
            check=True,
        )
    errors = validate_all_locks()
    if errors:
        raise SystemExit("invalid generated Python locks:\n- " + "\n- ".join(errors))


if __name__ == "__main__":
    main()
