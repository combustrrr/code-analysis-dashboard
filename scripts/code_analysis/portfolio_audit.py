"""Validate catalog crediting and generate the Phase 0 portfolio gap audit."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "config/code-analysis/proposal-tool-catalog.json"
PROJECTS = ROOT / ".github/code-analysis/projects.json"
SPDX = ROOT / "config/code-analysis/spdx-license-ids.json"
AUDIT_JSON = ROOT / "docs/current/portfolio-gap-audit.json"
AUDIT_MD = ROOT / "docs/current/PORTFOLIO_GAP_AUDIT.md"
ATTRIBUTIONS = ROOT / "config/code-analysis/tool-attributions.json"
EXPORT_SHA256 = "1b9d39147cdab5c94fbb8e3d214997b82d21576049a90e2edcf69dbf1d6ebede"
SOURCE_REFS = ["issue-127-full-portfolio", f"chat-export:{EXPORT_SHA256}"]

LICENSE_MAP = {
    "GitHub API terms": "LicenseRef-GitHub-API-Terms",
    "GitHub CodeQL terms": "LicenseRef-GitHub-CodeQL-Terms",
    "GitHub service terms": "LicenseRef-GitHub-Service-Terms",
    "Google API terms": "LicenseRef-Google-API-Terms",
    "Proprietary service": "LicenseRef-Proprietary-Service",
    "Brakeman Public Use License": "LicenseRef-Brakeman-Public-Use",
    "MIT client and provider terms": "MIT AND LicenseRef-Provider-Terms",
    "Mixed SPDX-compatible tooling": "LicenseRef-Mixed-SPDX-Compatible",
    "Repository-defined dependencies": "LicenseRef-Repository-Defined-Dependencies",
    "Apache-2.0-with-LLVM-exception": "Apache-2.0 WITH LLVM-exception",
    "unreviewed": "NOASSERTION",
}


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def kind(row: dict[str, Any]) -> str:
    capabilities = set(row.get("capabilities", []))
    if row.get("state") == "discovery-source":
        return "discovery_source"
    if "review:orchestration" in capabilities:
        return "ai_orchestrator"
    if any(value.startswith("review:") or value == "runtime:llm-endpoint" for value in capabilities):
        return "ai_agent"
    return "deterministic_scanner"


def spdx_for(value: str) -> str:
    return LICENSE_MAP.get(value, value)


def credited(row: dict[str, Any], *, fallback_tool: str | None = None) -> dict[str, Any]:
    tool = str(row.get("tool") or fallback_tool or "Unknown tool")
    upstream = str(row.get("upstream_url") or row.get("source") or "")
    if upstream == "reviewed-project-profile":
        upstream = "https://github.com/combustrrr/code-analysis-dashboard"
    expression = str(row.get("license_spdx") or spdx_for(str(row.get("license") or "unreviewed")))
    return {**row, "license_spdx": expression, "upstream_url": upstream,
            "attribution_notice": row.get("attribution_notice") or f"Upstream: {tool} ({upstream}). License or terms: {expression}.",
            "source_refs": row.get("source_refs") or SOURCE_REFS}


def update_catalog(path: Path = CATALOG) -> None:
    """Backfill compact catalog rows without reformatting unrelated configuration."""
    lines = path.read_text(encoding="utf-8").splitlines()
    output: list[str] = []
    in_contracts = False
    in_portfolio = False
    for line in lines:
        stripped = line.strip()
        if stripped == '"channel_contracts": {':
            in_contracts = True
        elif in_contracts and stripped == "},":
            in_contracts = False
        if stripped == '"portfolio": [':
            in_portfolio = True
        elif in_portfolio and stripped == "]":
            in_portfolio = False
        contract_match = re.fullmatch(r'(\s*)"([^"]+)":\s*(\{.*\})(,?)', line) if in_contracts else None
        if contract_match:
            indent, channel, raw, comma = contract_match.groups()
            value = credited(json.loads(raw), fallback_tool=channel)
            output.append(f'{indent}"{channel}": {json.dumps(value, separators=(",", ":"), ensure_ascii=False)}{comma}')
            continue
        if in_portfolio and stripped.startswith('{"tool":'):
            comma = stripped.endswith(",")
            row = credited(json.loads(stripped[:-1] if comma else stripped))
            ordered = {"tool_id": row.get("tool_id") or slug(row["tool"]), "tool": row["tool"],
                       "kind": row.get("kind") or kind(row)}
            for key in ("channel", "upstream_url", "source", "observed_version", "license_spdx", "license",
                        "attribution_notice", "source_refs", "capabilities", "state", "activation_evidence",
                        "activation_requirements"):
                if key in row:
                    ordered[key] = row[key]
            output.append("    " + json.dumps(ordered, separators=(",", ":"), ensure_ascii=False) + ("," if comma else ""))
            continue
        output.append(line)
    path.write_text("\n".join(output) + "\n", encoding="utf-8")


def _valid_spdx(expression: str, ids: set[str], exceptions: set[str]) -> bool:
    if expression == "NOASSERTION":
        return True
    tokens = re.findall(r"LicenseRef-[A-Za-z0-9.-]+|[A-Za-z0-9.+-]+|\(|\)", expression)
    if "".join(tokens).replace("(", "").replace(")", "") == "":
        return False
    for token in tokens:
        if token in {"AND", "OR", "WITH", "(", ")"} or token.startswith("LicenseRef-"):
            continue
        if token not in ids and token not in exceptions:
            return False
    return True


def build(root: Path = ROOT) -> tuple[dict[str, Any], dict[str, Any], str]:
    catalog = json.loads((root / CATALOG.relative_to(ROOT)).read_text(encoding="utf-8"))
    service = json.loads((root / "config/code-analysis/service.json").read_text(encoding="utf-8"))
    projects = json.loads((root / PROJECTS.relative_to(ROOT)).read_text(encoding="utf-8"))
    spdx = json.loads((root / SPDX.relative_to(ROOT)).read_text(encoding="utf-8"))
    ids, exceptions = set(spdx["identifiers"]), set(spdx["exceptions"])
    deployed = set(projects["scanner_catalog"]["baseline_channels"] + projects["scanner_catalog"]["extension_channels"])
    workflow = "\n".join((root / path).read_text(encoding="utf-8") for path in
                          (".github/workflows/reusable-source.yml", ".github/workflows/reusable-source-full.yml"))
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    contracts = catalog["channel_contracts"]
    core_ids = {slug(value["tool"]) for value in catalog["tools"]}
    for descriptor in catalog["tools"]:
        contract = credited(contracts[descriptor["channel"]], fallback_tool=descriptor["tool"])
        row = {"tool_id": slug(descriptor["tool"]), "tool": descriptor["tool"], "kind": "ai_agent" if descriptor.get("evidence_source") == "AI_ADVISORY" else "deterministic_scanner",
               "channel": descriptor["channel"], **{key: contract[key] for key in ("license_spdx", "upstream_url", "attribution_notice", "source_refs")}}
        rows.append(row)
    rows.extend(catalog["portfolio"])
    represented_channels = {row.get("channel") for row in rows if row.get("channel")}
    for extension in service.get("scanner_extensions", []):
        if extension.get("channel") in represented_channels:
            continue
        contract = credited(extension.get("catalog_contract", {}), fallback_tool=extension.get("name"))
        rows.append({"tool_id": slug(extension["name"]), "tool": extension["name"],
                     "kind": "ai_agent" if extension.get("evidence_source") == "AI_ADVISORY" else "deterministic_scanner",
                     "channel": extension["channel"], "state": "active",
                     "license_spdx": contract["license_spdx"], "upstream_url": contract["upstream_url"],
                     "attribution_notice": contract["attribution_notice"],
                     "source_refs": ["deployed-service-catalog"],
                     "activation_evidence": "Deployed extension contract and generated producer path."})
    seen: set[str] = set()
    audited = []
    for row in rows:
        identifier = row.get("tool_id") or slug(row["tool"])
        if identifier in seen:
            errors.append(f"duplicate tool_id: {identifier}")
            continue
        seen.add(identifier)
        for field in ("license_spdx", "upstream_url", "attribution_notice"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                errors.append(f"{identifier}: missing {field}")
        if not str(row.get("upstream_url", "")).startswith("https://"):
            errors.append(f"{identifier}: upstream_url must use HTTPS")
        if not _valid_spdx(str(row.get("license_spdx", "")), ids, exceptions):
            errors.append(f"{identifier}: invalid license_spdx")
        channel = row.get("channel")
        in_catalog = channel in deployed if channel else False
        producer = bool(channel and (channel in workflow or identifier in core_ids))
        active_claim = row.get("state") == "active" or identifier in core_ids
        if active_claim and in_catalog and producer:
            status = "Implemented"
        elif active_claim or channel or in_catalog or producer:
            status = "Partially Wired"
        else:
            status = "Pending"
        if status == "Implemented" and row.get("license_spdx") == "NOASSERTION":
            errors.append(f"{identifier}: implemented tools require a reviewed SPDX expression")
        evidence = []
        if in_catalog:
            evidence.append("deployed-catalog-membership")
        if producer:
            evidence.append("generated-producer-path")
        if row.get("activation_evidence"):
            evidence.append("catalog-activation-evidence")
        gaps = []
        if not in_catalog and active_claim:
            gaps.append("missing deployed catalog membership")
        if not producer and active_claim:
            gaps.append("missing generated producer path")
        if status == "Pending":
            gaps.append(str(row.get("activation_requirements") or "implementation and promotion evidence required"))
        audited.append({"tool_id": identifier, "tool": row["tool"], "kind": row.get("kind", kind(row)),
                        "channel": channel, "implementation_status": status,
                        "operational_state": "ACTIVE" if identifier in core_ids else str(row.get("state", "pending")).upper().replace("-", "_"),
                        "license_spdx": row.get("license_spdx"), "upstream_url": row.get("upstream_url"),
                        "attribution_notice": row.get("attribution_notice"), "source_refs": row.get("source_refs", []),
                        "repository_evidence": evidence, "gaps": gaps})
    audited.sort(key=lambda row: (row["kind"], row["tool_id"]))
    summary = {status: sum(row["implementation_status"] == status for row in audited)
               for status in ("Implemented", "Partially Wired", "Pending")}
    document = {"schema_version": "portfolio-gap-audit-v1", "catalog_version": catalog["catalog_version"],
                "generated_from": {"issue": "https://github.com/combustrrr/code-analysis-dashboard/issues/127",
                                   "chat_export_sha256": EXPORT_SHA256,
                                   "chat_message_ids": ["5d92b87f-00e5-4197-9dc4-883f4afb363d", "4208dd7e-189f-4512-af3d-bff7f7d2a4df", "3aca3a6a-795b-4c01-94e8-4c01353848b5"]},
                "summary": {"tools": len(audited), **summary}, "tools": audited}
    attributions = {"schema_version": "tool-attributions-v1", "catalog_version": catalog["catalog_version"],
                    "tools": [{key: row[key] for key in ("tool_id", "tool", "channel", "license_spdx", "upstream_url", "attribution_notice")}
                              for row in audited]}
    lines = ["# Portfolio Gap Audit", "", f"Catalog version: `{catalog['catalog_version']}`", "",
             f"- Tools: {len(audited)}", *[f"- {key}: {value}" for key, value in summary.items()], "",
             "| Tool | Kind | Channel | Implementation | Operational state | Gap |",
             "| --- | --- | --- | --- | --- | --- |"]
    for row in audited:
        gap = "; ".join(row["gaps"]) or "None"
        lines.append(f"| {row['tool']} | `{row['kind']}` | `{row['channel'] or 'none'}` | **{row['implementation_status']}** | `{row['operational_state']}` | {gap.replace('|', '\\|')} |")
    if errors:
        raise ValueError("portfolio audit failed:\n- " + "\n- ".join(errors))
    return document, attributions, "\n".join(lines) + "\n"


def render(root: Path = ROOT, *, check: bool = False) -> None:
    audit, attributions, markdown = build(root)
    expected = {
        root / AUDIT_JSON.relative_to(ROOT): json.dumps(audit, indent=2, ensure_ascii=False) + "\n",
        root / ATTRIBUTIONS.relative_to(ROOT): json.dumps(attributions, indent=2, ensure_ascii=False) + "\n",
        root / AUDIT_MD.relative_to(ROOT): markdown,
    }
    if check:
        stale = [str(path.relative_to(root)) for path, content in expected.items()
                 if not path.exists() or path.read_text(encoding="utf-8") != content]
        if stale:
            raise ValueError("generated portfolio artifacts are stale: " + ", ".join(stale))
        return
    for path, content in expected.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--update-catalog", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.update_catalog:
        update_catalog()
    render(check=args.check)


if __name__ == "__main__":
    main()
