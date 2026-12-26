"""Prepare the hash-pinned PR-Agent distribution for plain-diff review only."""

from __future__ import annotations

import ast
import base64
import csv
import hashlib
import io
import sys
import sysconfig
from pathlib import Path

UTILS = "pr_agent/algo/utils.py"
DIST_INFO = "pr_agent-0.51.0.dist-info"
METADATA = f"{DIST_INFO}/METADATA"
EXPECTED = {
    UTILS: "0d88b317952cb02460f283703a3a6668b881fce9b824420c412b9461506d3ee5",
    METADATA: "5509e6b6995623797817e481fa2f7f66ca0bd096bcaaa502ae3ba7a48f8a2fb9",
}


def patch_plain_diff_runtime() -> None:
    if sys.prefix == sys.base_prefix:
        raise ValueError("PR-Agent preparation needs a dedicated virtual environment")
    root = Path(sysconfig.get_path("purelib"))
    original = {name: (root / name).read_bytes() for name in EXPECTED}
    if any(hashlib.sha256(value).hexdigest() != EXPECTED[name] for name, value in original.items()):
        raise ValueError("Unexpected upstream PR-Agent sources or package metadata")
    if (root / "html2text").exists() or list(root.glob("html2text-*.dist-info")):
        raise ValueError("GPL renderer is outside the approved plain-diff runtime")

    source = original[UTILS].decode("utf-8")
    description_parser, = (
        node for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name == "process_description"
    )
    if description_parser.end_lineno is None:
        raise ValueError("Cannot isolate the hosted description parser")
    lines = source.splitlines(keepends=True)
    lines[description_parser.lineno - 1:description_parser.end_lineno] = [
        "def process_description(description_full: str) -> tuple[str, list]:\n",
        "    # Plain-diff reviews have no hosted description markup or walkthrough state.\n",
        "    return description_full, []\n",
    ]
    utils = "".join(lines).replace("import html2text\n", "", 1)
    if "html2text" in utils:
        raise ValueError("Unexpected references to the hosted GPL renderer")

    metadata = original[METADATA].replace(b"Requires-Dist: html2text==2025.4.15\n", b"", 1)
    if metadata == original[METADATA]:
        raise ValueError("Expected hosted renderer requirement is missing")
    updated = {UTILS: utils.encode("utf-8"), METADATA: metadata}

    record = root / DIST_INFO / "RECORD"
    with record.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    if {name for name, *_ in rows} & set(updated) != set(updated):
        raise ValueError("PR-Agent installation record does not contain both modified files")
    for row in rows:
        if row[0] in updated:
            value = updated[row[0]]
            digest = base64.urlsafe_b64encode(hashlib.sha256(value).digest()).decode("ascii").rstrip("=")
            row[1:] = [f"sha256={digest}", str(len(value))]

    record_output = io.StringIO(newline="")
    csv.writer(record_output, lineterminator="\n").writerows(rows)
    for name, value in updated.items():
        (root / name).write_bytes(value)
    record.write_text(record_output.getvalue(), encoding="utf-8", newline="")


if __name__ == "__main__":
    patch_plain_diff_runtime()
