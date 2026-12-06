"""Canonical branch and pull-request scan identity contracts."""
from __future__ import annotations

import hashlib
import json
import re
from typing import cast

SHA = re.compile(r"^[0-9a-f]{40}$")
KEY = re.compile(r"^[0-9a-f]{64}$")


def _digest(parts: list[object]) -> str:
    payload = json.dumps(parts, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build(repo_id: int, branch_name: str, pr_number: int | None, head_sha: str) -> dict:
    """Return the immutable four-part identity and its deterministic keys."""
    pr = 0 if pr_number is None else pr_number
    if (type(repo_id) is not int or repo_id <= 0
            or not isinstance(branch_name, str) or not branch_name or len(branch_name) > 255
            or any(ord(character) < 32 or ord(character) == 127 for character in branch_name)
            or type(pr) is not int or pr < 0
            or not SHA.fullmatch(head_sha)):
        raise ValueError("invalid scan identity")
    components = [repo_id, branch_name, pr, head_sha]
    return {
        "schema_version": "scan-identity-v1",
        "repo_id": repo_id,
        "branch_name": branch_name,
        "pr_number": pr,
        "head_sha": head_sha,
        "key": _digest(components),
        # Head SHA is intentionally excluded from the slot. A newer push to the
        # same branch/PR cancels stale work while unrelated targets stay isolated.
        "slot_key": _digest(components[:3]),
    }


def validate(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("scan identity must be an object")
    expected = build(cast(int, value.get("repo_id")),
                     cast(str, value.get("branch_name")),
                     cast(int | None, value.get("pr_number")),
                     cast(str, value.get("head_sha")))
    if value != expected or not KEY.fullmatch(str(value.get("key", ""))) or not KEY.fullmatch(str(value.get("slot_key", ""))):
        raise ValueError("scan identity does not match its components")
    return expected


