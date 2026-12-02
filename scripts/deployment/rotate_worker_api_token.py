#!/usr/bin/env python3
"""Rotate the dual-store Worker API token without printing or passing it in argv.

The Worker temporarily accepts WORKER_API_TOKEN_NEXT. Rotation establishes that
alternate first, updates GitHub, promotes the Cloudflare primary, then removes
the alternate. A failed intermediate phase leaves either the old primary or the
new alternate usable; rerunning safely begins another bounded transition.
"""
from __future__ import annotations

import argparse
import secrets
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRODUCTION_WORKER_ORIGIN = "https://code-analysis-launcher.icsarthak9.workers.dev"


def _command(name: str) -> str:
    value = shutil.which(name) or (shutil.which(name + ".cmd") if name == "npx" else None)
    if not value:
        raise RuntimeError(f"required command is unavailable: {name}")
    return value


def _stdin_secret(command: list[str], value: str, cwd: Path, run=subprocess.run) -> None:
    run(command, cwd=cwd, input=value + "\n", text=True, check=True)


def _probe(value: str, opener=urllib.request.urlopen) -> None:
    request = urllib.request.Request(PRODUCTION_WORKER_ORIGIN + "/api/internal/rotation-probe", headers={"Authorization": "Bearer " + value})
    try:
        response = opener(request, timeout=20)
        status = getattr(response, "status", response.getcode())
    except urllib.error.HTTPError as error:
        status = error.code
    if status != 204:
        raise RuntimeError(f"Worker rotation probe failed with HTTP {status}")


def rotate(repository: str, *, run=subprocess.run, opener=urllib.request.urlopen, token: str | None = None) -> None:
    value = token or secrets.token_urlsafe(48)
    if len(value) < 43:
        raise ValueError("generated Worker API token lacks required entropy")
    npx, gh = _command("npx"), _command("gh")
    launcher = ROOT / "analysis-launcher"
    wrangler = [npx, "--yes", "wrangler@4.129.1", "secret"]
    _stdin_secret([*wrangler, "put", "WORKER_API_TOKEN_NEXT"], value, launcher, run)
    _probe(value, opener)
    _stdin_secret([gh, "secret", "set", "WORKER_API_TOKEN", "--repo", repository], value, ROOT, run)
    _stdin_secret([*wrangler, "put", "WORKER_API_TOKEN"], value, launcher, run)
    _probe(value, opener)
    run([*wrangler, "delete", "WORKER_API_TOKEN_NEXT"], cwd=launcher, input="y\n", text=True, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", default="combustrrr/code-analysis-dashboard")
    parser.add_argument("--confirm-production-rotation", action="store_true")
    args = parser.parse_args()
    if not args.confirm_production_rotation:
        parser.error("refusing to rotate without --confirm-production-rotation")
    rotate(args.repository)
    print("Worker API token rotation completed; no secret value was logged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
