"""Build the credentialless profile artifact for an onboarded repository."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.code_analysis.repo_profiler import from_checkout, identity

SHA256 = re.compile(r"[a-f0-9]{64}")
CHANNEL = re.compile(r"[a-z0-9][a-z0-9.-]{0,127}")


def build(source: Path, environment: dict[str, str] | None = None) -> dict:
    env = environment or os.environ
    expected_id = env.get("EXPECTED_REPOSITORY_ID", "")
    actual_id = env.get("GITHUB_REPOSITORY_ID", "")
    repository = env.get("GITHUB_REPOSITORY", "")
    source_sha = env.get("SOURCE_SHA", "").lower()
    baseline_digest = env.get("BASELINE_PROFILE_DIGEST", "").lower()
    if not expected_id.isdigit() or expected_id != actual_id:
        raise ValueError("workflow repository identity does not match the server-authorized setup")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("workflow repository name is invalid")
    if not re.fullmatch(r"[a-f0-9]{40}", source_sha) or not SHA256.fullmatch(baseline_digest):
        raise ValueError("workflow source or baseline profile identity is invalid")
    try:
        channels = json.loads(env.get("ENABLED_CHANNELS_JSON", ""))
    except json.JSONDecodeError as exc:
        raise ValueError("enabled channel policy is invalid") from exc
    if (not isinstance(channels, list) or not channels or len(channels) > 256
            or len(set(channels)) != len(channels)
            or any(not isinstance(value, str) or not CHANNEL.fullmatch(value) for value in channels)):
        raise ValueError("enabled channel policy is invalid")
    ratchet_mode = env.get("PR_DIFF_RATCHET_MODE", "off")
    if ratchet_mode not in {"off", "advisory", "enforcing"}:
        raise ValueError("PR diff ratchet mode is invalid")
    profile = identity(from_checkout(source, {"mode": "portable"}, {
        "repository_id": int(actual_id), "full_name": repository, "sha": source_sha,
    }))
    return {
        "schema_version": "onboarding-repo-profile-v1",
        "baseline_profile_digest": baseline_digest,
        "selected_channels": sorted(channels),
        "pr_diff_ratchet_mode": ratchet_mode,
        "repo_profile": profile,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.source)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
