"""Validate catalog crediting and generate the Phase 0 portfolio gap audit."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from scripts.code_analysis.governed_ai_candidates import validate as validate_ai_candidates

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "config/code-analysis/proposal-tool-catalog.json"
PROJECTS = ROOT / ".github/code-analysis/projects.json"
SPDX = ROOT / "config/code-analysis/spdx-license-ids.json"
AUDIT_JSON = ROOT / "docs/current/portfolio-gap-audit.json"
AUDIT_MD = ROOT / "docs/current/PORTFOLIO_GAP_AUDIT.md"
ATTRIBUTIONS = ROOT / "config/code-analysis/tool-attributions.json"
EXPORT_SHA256 = "1b9d39147cdab5c94fbb8e3d214997b82d21576049a90e2edcf69dbf1d6ebede"
SOURCE_REFS = ["issue-127-full-portfolio", f"chat-export:{EXPORT_SHA256}"]
ENGINE_TYPES = {"deterministic", "agentic_ai", "hybrid"}
SETUP_MODES = {"zero_config_direct", "repo_config_required", "auth_or_byok_required", "external_service_required"}
TARGET_DOMAINS = {"security_sast", "security_secrets", "security_sca_sbom", "security_iac",
                  "code_quality", "licensing_compliance", "accessibility", "performance",
                  "architecture_review"}
PROJECT_SCOPES = {"universal_any_repo", "language_specific", "framework_or_iac_specific"}
USAGE_TIERS = {"free_oss", "copyleft", "public_oss_only", "commercial_or_byok"}


def valid_upstream_url(value: object) -> bool:
    """Accept only credential-free HTTPS attribution URLs with a host."""
    if not isinstance(value, str) or not value.strip():
        return False
    candidate = value.strip()
    if (
        not re.match(r"^https://[^/]", candidate, re.IGNORECASE)
        or re.search(r"[\\\x00-\x20\x7f]", candidate)
    ):
        return False
    try:
        parsed = urlsplit(candidate)
        parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and not parsed.netloc.endswith(":")
        and parsed.username is None
        and parsed.password is None
    )

SETUP_MODE_OVERRIDES = {
    "Brakeman": "repo_config_required",
    "cdxgen": "repo_config_required",
    "Find Security Bugs": "repo_config_required",
    "GuardDog": "external_service_required",
    "Infer": "repo_config_required",
    "MCP-Scan": "repo_config_required",
    "MegaLinter": "repo_config_required",
    "ModelAudit": "repo_config_required",
    "octoscan": "auth_or_byok_required",
    "OWASP Dependency-Check": "external_service_required",
    "Packj": "external_service_required",
    "Pyre": "repo_config_required",
    "Pysa": "repo_config_required",
    "Qlty CLI": "repo_config_required",
    "SpotBugs": "repo_config_required",
    "Super-Linter": "repo_config_required",
}

EXTERNAL_SERVICE_TOOLS = {"Codacy", "DeepSource", "deps.dev API", "FOSSA", "Mozilla HTTP Observatory", "Socket.dev"}
AGENT_EXTERNAL_SERVICE_TOOLS = {"GitHub Copilot CLI", "GitHub Copilot code review", "Kodus", "Qodo PR-Agent"}
HYBRID_TOOLS = {"garak", "Giskard", "promptfoo", "promptmap", "PyRIT", "Vigil"}
SECRET_TOOLS = {"Credential Digger", "dotenv-linter", "ggshield", "git-secrets", "Nosey Parker",
                "secretlint", "Talisman", "Whispers"}
SCA_TOOLS = {"auditjs", "bundler-audit", "cargo-audit", "cdxgen", "composer audit", "cosign verify",
             "deps.dev API", "Grype", "GuardDog", "npm audit", "OWASP Dependency-Check", "Packj",
             "Safety CLI", "slsa-verifier", "Socket.dev", "Syft", "govulncheck"}
LICENSE_TOOLS = {"FOSSA", "pip-licenses", "ScanCode Toolkit"}
ACCESSIBILITY_TOOLS = {"eslint-plugin-jsx-a11y", "Pa11y"}
PERFORMANCE_TOOLS = {"size-limit"}
IAC_TOOLS = {"ansible-lint", "cfn-lint", "cfn-nag", "Conftest", "Dockle", "Frizbee", "KICS",
             "kube-linter", "kube-score", "kubeaudit", "kubent", "Kubescape", "Legitify", "octoscan",
             "Pluto", "Polaris", "poutine", "Terrascan", "tfsec", "TFLint"}
ARCHITECTURE_TOOLS = {"Agentic Radar", "dependency-cruiser", "import-linter", "LangGraph", "Madge",
                      "PydanticAI", "smolagents", "Tach"}
SECURITY_SAST_TOOLS = {"Brakeman", "CAI", "cargo-fuzz", "ClusterFuzzLite", "cppcheck", "Fickling",
                       "Cline headless", "CSP Evaluator", "Dlint", "eslint-plugin-no-unsanitized",
                       "eslint-plugin-security", "Find Security Bugs", "Flawfinder", "Flounder", "garak",
                       "Giskard", "gosec", "Infer", "is-website-vulnerable", "MCP-Scan",
                       "Jazzer", "libFuzzer", "ModelAudit", "ModelScan", "Nikto", "Nuclei", "OWASP ZAP",
                       "OpenHands", "picklescan", "promptfoo", "promptmap", "Pysa", "PyRIT", "RepoAudit",
                       "RESTler", "Shannon", "Strix", "SWE-agent", "Vigil", "VulnAgent", "Wapiti",
                       "xvulnhuntr", "claude-code-security-review", "EnIGMA"}

LANGUAGE_TARGETS = {
    "python": ["Python"], "javascript-typescript": ["JavaScript", "TypeScript"],
    "typescript": ["TypeScript"], "html": ["HTML"], "css": ["CSS"], "sql": ["SQL"],
    "markdown": ["Markdown"], "go": ["Go"], "rust": ["Rust"], "ruby": ["Ruby"],
    "php": ["PHP"], "jvm": ["Java", "JVM bytecode"], "kotlin": ["Kotlin"],
    "c-cpp": ["C", "C++"], "c-cpp-jvm": ["C", "C++", "Java", "JVM bytecode"],
}
STACK_TARGETS = {
    "artifact:ansible": ["Ansible playbooks"], "artifact:cloudformation": ["AWS CloudFormation templates"],
    "artifact:dependency-manifest": ["package manifests and lockfiles"],
    "artifact:dotenv-template": ["dotenv template files"], "artifact:editorconfig": ["EditorConfig files"],
    "artifact:html-document": ["HTML documents"], "artifact:jsx-source": ["JSX and TSX sources"],
    "artifact:link-document": ["Markdown and HTML documents"], "artifact:makefile": ["Makefiles"],
    "artifact:ml-model": ["machine-learning model files"], "artifact:npm-lockfile": ["npm lockfiles"],
    "artifact:pickle-model": ["Pickle, Joblib, NumPy, and PyTorch model files"],
    "artifact:provenance": ["SLSA provenance documents"], "artifact:shipping-image": ["container images"],
    "artifact:signed-container": ["signed container images"], "artifact:terraform": ["Terraform modules"],
    "artifact:toml": ["TOML documents"], "api:openapi": ["OpenAPI documents"],
    "configured:frontend-profile": ["configured frontend applications"], "framework:rails": ["Ruby on Rails"],
    "runtime:llm-endpoint": ["LLM endpoints"], "runtime:loopback-app": ["locally runnable web applications"],
    "runtime:ml-model": ["runnable machine-learning models"], "surface:agentic-workflow": ["agentic workflows"],
    "runtime:fuzz-target": ["configured fuzz targets"],
    "surface:cloudformation": ["AWS CloudFormation templates"], "surface:github-actions": ["GitHub Actions workflows"],
    "surface:github-configuration": ["GitHub repository configuration"],
    "surface:iac": ["infrastructure-as-code projects"], "surface:kubernetes": ["Kubernetes manifests"],
    "surface:mcp": ["Model Context Protocol configurations"], "surface:ui": ["web user interfaces"],
    "surface:yaml": ["YAML manifests"],
}
TOOL_STACK_TARGETS = {
    "KICS": ["infrastructure-as-code files"], "Terrascan": ["infrastructure-as-code files"],
    "Conftest": ["policy-backed configuration manifests"], "Legitify": ["GitHub repository configuration"],
    "poutine": ["GitHub Actions workflows"], "octoscan": ["GitHub Actions workflows"],
    "Frizbee": ["GitHub Actions workflows"], "TFLint": ["Terraform modules"], "tfsec": ["Terraform modules"],
    "kube-linter": ["Kubernetes manifests"], "Polaris": ["Kubernetes manifests"],
    "Kubescape": ["Kubernetes manifests"], "kubeaudit": ["Kubernetes manifests"],
    "kube-score": ["Kubernetes manifests"], "Pluto": ["Kubernetes manifests"],
    "kubent": ["Kubernetes manifests"], "Dockle": ["container images"],
    "cfn-lint": ["AWS CloudFormation templates"], "cfn-nag": ["AWS CloudFormation templates"],
    "ansible-lint": ["Ansible playbooks"], "ClusterFuzzLite": ["configured fuzz targets"],
}
TOOL_LANGUAGE_TARGETS = {"markdownlint-cli2": ["Markdown"]}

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


def usage_tier(row: dict[str, Any], *, categories: dict[str, Any] | None = None) -> str:
    """Classify operational use without weakening the independent SPDX credit."""
    tool = str(row.get("tool") or "")
    expression = str(row.get("license_spdx") or spdx_for(str(row.get("license") or "unreviewed")))
    setup_mode = str((categories or categorization(row)).get("setup_mode"))
    if tool == "Brakeman" or "Brakeman-Public-Use" in expression:
        return "public_oss_only"
    if setup_mode in {"auth_or_byok_required", "external_service_required"} or expression == "NOASSERTION" or any(
        token in expression for token in ("Proprietary", "Provider-Terms", "Service-Terms", "API-Terms", "BSL")
    ):
        return "commercial_or_byok"
    if any(token in expression for token in ("GPL-", "AGPL-", "LGPL-", "MPL-")):
        return "copyleft"
    return "free_oss"


def categorization(row: dict[str, Any]) -> dict[str, Any]:
    """Return reviewed, deterministic category fields for one proposal row."""
    tool = str(row["tool"])
    row_kind = str(row.get("kind") or kind(row))
    capabilities = set(row.get("capabilities", []))
    engine_type = ("hybrid" if tool in HYBRID_TOOLS else
                   "agentic_ai" if row_kind in {"ai_agent", "ai_orchestrator"} else "deterministic")
    if tool in SETUP_MODE_OVERRIDES:
        setup_mode = SETUP_MODE_OVERRIDES[tool]
    elif engine_type == "agentic_ai" and tool in AGENT_EXTERNAL_SERVICE_TOOLS:
        setup_mode = "external_service_required"
    elif engine_type == "agentic_ai":
        setup_mode = "auth_or_byok_required"
    elif tool in EXTERNAL_SERVICE_TOOLS:
        setup_mode = "external_service_required"
    elif str(row.get("state")) == "setup-required":
        setup_mode = "auth_or_byok_required"
    elif any(value.startswith(("build:", "runtime:", "configured:")) for value in capabilities):
        setup_mode = "repo_config_required"
    else:
        setup_mode = "zero_config_direct"

    if tool in LICENSE_TOOLS:
        target_domain = "licensing_compliance"
    elif tool in ACCESSIBILITY_TOOLS:
        target_domain = "accessibility"
    elif tool in PERFORMANCE_TOOLS:
        target_domain = "performance"
    elif tool in SECRET_TOOLS:
        target_domain = "security_secrets"
    elif tool in SCA_TOOLS:
        target_domain = "security_sca_sbom"
    elif tool in IAC_TOOLS:
        target_domain = "security_iac"
    elif tool in ARCHITECTURE_TOOLS or row_kind == "ai_orchestrator":
        target_domain = "architecture_review"
    elif tool in SECURITY_SAST_TOOLS or any(value.startswith("runtime:llm") for value in capabilities):
        target_domain = "security_sast"
    elif engine_type == "agentic_ai":
        target_domain = "architecture_review"
    else:
        target_domain = "code_quality"

    stacks = sorted({*TOOL_STACK_TARGETS.get(tool, []),
                     *(target for capability in capabilities for target in STACK_TARGETS.get(capability, []))})
    languages = sorted({target for capability in capabilities if capability.startswith("language:")
                        for target in LANGUAGE_TARGETS.get(capability.split(":", 1)[1], [])})
    if "build:pip" in capabilities or "runtime:python-tests" in capabilities:
        languages.append("Python")
    if "build:npm" in capabilities:
        languages.extend(["JavaScript", "TypeScript"])
    if "runtime:jvm-fuzz-target" in capabilities:
        languages.extend(["Java", "JVM bytecode"])
    if "runtime:rust-fuzz-target" in capabilities:
        languages.append("Rust")
    if "runtime:native-fuzz-target" in capabilities:
        languages.extend(["C", "C++"])
    if "artifact:npm-lockfile" in capabilities or "artifact:jsx-source" in capabilities:
        languages.extend(["JavaScript", "TypeScript"])
    languages.extend(TOOL_LANGUAGE_TARGETS.get(tool, []))
    languages = sorted(set(languages))
    if stacks:
        project_scope, scope_targets = "framework_or_iac_specific", stacks
    elif languages:
        project_scope, scope_targets = "language_specific", languages
    else:
        project_scope, scope_targets = "universal_any_repo", []
    return {"engine_type": engine_type, "setup_mode": setup_mode, "target_domain": target_domain,
            "project_scope": project_scope, "project_scope_targets": scope_targets}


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
        if stripped in {'"portfolio": [', '"platform_tools": ['}:
            in_portfolio = True
        elif in_portfolio and stripped == "]":
            in_portfolio = False
        contract_match = re.fullmatch(r'(\s*)"([^"]+)":\s*(\{.*\})(,?)', line) if in_contracts else None
        if contract_match:
            indent, channel, raw, comma = contract_match.groups()
            value = credited(json.loads(raw), fallback_tool=channel)
            output.append(f'{indent}"{channel}": {json.dumps(value, separators=(",", ":"), ensure_ascii=False)}{comma}')
            continue
        if in_portfolio and (stripped.startswith('{"tool":') or stripped.startswith('{"tool_id":')):
            comma = stripped.endswith(",")
            row = credited(json.loads(stripped[:-1] if comma else stripped))
            categories = categorization(row)
            row.update(categories)
            row["usage_tier"] = usage_tier(row, categories=categories)
            ordered = {"tool_id": row.get("tool_id") or slug(row["tool"]), "tool": row["tool"],
                       "kind": row.get("kind") or kind(row)}
            for key in ("engine_type", "setup_mode", "target_domain", "project_scope", "project_scope_targets", "usage_tier",
                        "channel", "upstream_url", "source", "observed_version", "license_spdx", "license",
                        "attribution_notice", "source_refs", "capabilities", "state", "activation_evidence",
                        "activation_requirements", "execution_evidence_id"):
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


def build(
    root: Path = ROOT,
    *,
    projects_document: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    catalog = json.loads((root / CATALOG.relative_to(ROOT)).read_text(encoding="utf-8"))
    candidate_assessments = json.loads(
        (root / "config/code-analysis/governed-ai-candidate-assessments.json").read_text(encoding="utf-8")
    )
    validate_ai_candidates(candidate_assessments, catalog)
    service = json.loads((root / "config/code-analysis/service.json").read_text(encoding="utf-8"))
    projects = projects_document
    if projects is None:
        projects = json.loads((root / PROJECTS.relative_to(ROOT)).read_text(encoding="utf-8"))
    spdx = json.loads((root / SPDX.relative_to(ROOT)).read_text(encoding="utf-8"))
    ids, exceptions = set(spdx["identifiers"]), set(spdx["exceptions"])
    category_schema = catalog.get("categorization_schema", {})
    if (category_schema.get("schema_version") != "proposal-tool-categorization-v1"
            or set(category_schema.get("engine_type", [])) != ENGINE_TYPES
            or set(category_schema.get("setup_mode", [])) != SETUP_MODES
            or set(category_schema.get("target_domain", [])) != TARGET_DOMAINS
            or set(category_schema.get("project_scope", [])) != PROJECT_SCOPES
            or set(category_schema.get("usage_tier", [])) != USAGE_TIERS):
        raise ValueError("proposal categorization schema is invalid")
    deployed = set(projects["scanner_catalog"]["baseline_channels"] + projects["scanner_catalog"]["extension_channels"])
    workflow = "\n".join((root / path).read_text(encoding="utf-8") for path in
                          (".github/workflows/reusable-source.yml", ".github/workflows/reusable-source-full.yml"))
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    contracts = catalog["channel_contracts"]
    core_ids = {slug(value["tool"]) for value in catalog["tools"]}
    proposal_ids = {str(value["tool_id"]) for value in catalog["portfolio"]}
    for descriptor in catalog["tools"]:
        contract = credited(contracts[descriptor["channel"]], fallback_tool=descriptor["tool"])
        row = {"tool_id": slug(descriptor["tool"]), "tool": descriptor["tool"], "kind": "ai_agent" if descriptor.get("evidence_source") == "AI_ADVISORY" else "deterministic_scanner",
               "channel": descriptor["channel"], **{key: contract[key] for key in ("license_spdx", "upstream_url", "attribution_notice", "source_refs")}}
        row["usage_tier"] = usage_tier(row)
        rows.append(row)
    rows.extend(catalog["portfolio"])
    represented_channels = {row.get("channel") for row in rows if row.get("channel")}
    for extension in service.get("scanner_extensions", []):
        if extension.get("channel") in represented_channels:
            continue
        contract = credited(extension.get("catalog_contract", {}), fallback_tool=extension.get("name"))
        extension_row = {"tool_id": slug(extension["name"]), "tool": extension["name"],
                     "kind": "ai_agent" if extension.get("evidence_source") == "AI_ADVISORY" else "deterministic_scanner",
                     "channel": extension["channel"], "state": "active",
                     "license_spdx": contract["license_spdx"], "upstream_url": contract["upstream_url"],
                     "attribution_notice": contract["attribution_notice"],
                     "source_refs": ["deployed-service-catalog"],
                     "activation_evidence": "Deployed extension contract and generated producer path."}
        extension_row["usage_tier"] = usage_tier(extension_row)
        rows.append(extension_row)
    seen: set[str] = set()
    audited = []
    for row in rows:
        identifier = row.get("tool_id") or slug(row["tool"])
        if identifier in seen:
            errors.append(f"duplicate tool_id: {identifier}")
            continue
        seen.add(identifier)
        for field in ("license_spdx", "upstream_url", "attribution_notice", "usage_tier"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                errors.append(f"{identifier}: missing {field}")
        if not valid_upstream_url(row.get("upstream_url")):
            errors.append(
                f"{identifier}: upstream_url must use credential-free HTTPS"
            )
        if not _valid_spdx(str(row.get("license_spdx", "")), ids, exceptions):
            errors.append(f"{identifier}: invalid license_spdx")
        categories = {key: row.get(key) for key in
                      ("engine_type", "setup_mode", "target_domain", "project_scope", "project_scope_targets")}
        if identifier in proposal_ids:
            expected_categories = categorization(row)
            if categories != expected_categories:
                errors.append(f"{identifier}: categorization differs from reviewed rules")
            if categories["engine_type"] not in ENGINE_TYPES:
                errors.append(f"{identifier}: invalid engine_type")
            if categories["setup_mode"] not in SETUP_MODES:
                errors.append(f"{identifier}: invalid setup_mode")
            if categories["target_domain"] not in TARGET_DOMAINS:
                errors.append(f"{identifier}: invalid target_domain")
            if categories["project_scope"] not in PROJECT_SCOPES:
                errors.append(f"{identifier}: invalid project_scope")
            if row.get("usage_tier") != usage_tier(row, categories=expected_categories):
                errors.append(f"{identifier}: usage_tier differs from reviewed rules")
            if row.get("usage_tier") not in USAGE_TIERS:
                errors.append(f"{identifier}: invalid usage_tier")
            targets = categories["project_scope_targets"]
            if (not isinstance(targets, list) or targets != sorted(set(targets))
                    or not all(isinstance(value, str) and value for value in targets)
                    or (categories["project_scope"] == "universal_any_repo") != (targets == [])):
                errors.append(f"{identifier}: invalid project_scope_targets")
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
                        **(categories if identifier in proposal_ids else {}),
                        "usage_tier": row.get("usage_tier"),
                        "license_spdx": row.get("license_spdx"), "upstream_url": row.get("upstream_url"),
                        "attribution_notice": row.get("attribution_notice"), "source_refs": row.get("source_refs", []),
                        "repository_evidence": evidence, "gaps": gaps})
    audited.sort(key=lambda row: (row["kind"], row["tool_id"]))
    proposal_audit = [row for row in audited if row["tool_id"] in proposal_ids]
    if len(proposal_audit) != 158:
        errors.append(f"proposal audit must contain 158 tools, observed {len(proposal_audit)}")
    summary = {status: sum(row["implementation_status"] == status for row in proposal_audit)
               for status in ("Implemented", "Partially Wired", "Pending")}
    category_counts = {
        dimension: {value: sum(row[dimension] == value for row in proposal_audit) for value in values}
        for dimension, values in (
            ("engine_type", ("deterministic", "agentic_ai", "hybrid")),
            ("setup_mode", ("zero_config_direct", "repo_config_required", "auth_or_byok_required", "external_service_required")),
            ("target_domain", ("security_sast", "security_secrets", "security_sca_sbom", "security_iac",
                               "code_quality", "licensing_compliance", "accessibility", "performance",
                               "architecture_review")),
            ("project_scope", ("universal_any_repo", "language_specific", "framework_or_iac_specific")),
            ("usage_tier", ("free_oss", "copyleft", "public_oss_only", "commercial_or_byok")),
        )
    }
    document = {"schema_version": "portfolio-gap-audit-v1", "catalog_version": catalog["catalog_version"],
                "generated_from": {"issue": "https://github.com/combustrrr/code-analysis-dashboard/issues/127",
                                   "chat_export_sha256": EXPORT_SHA256,
                                   "chat_message_ids": ["5d92b87f-00e5-4197-9dc4-883f4afb363d", "4208dd7e-189f-4512-af3d-bff7f7d2a4df", "3aca3a6a-795b-4c01-94e8-4c01353848b5"]},
                "summary": {"tools": len(proposal_audit), **summary, "categories": category_counts},
                "tools": proposal_audit}
    attributions = {"schema_version": "tool-attributions-v1", "catalog_version": catalog["catalog_version"],
                    "tools": [{key: row[key] for key in ("tool_id", "tool", "channel", "usage_tier", "license_spdx", "upstream_url", "attribution_notice")}
                              for row in audited]}
    lines = ["# Portfolio Gap Audit", "", f"Catalog version: `{catalog['catalog_version']}`", "",
             "This audit covers the 158 tools in the extended proposal portfolio. Deployed built-in and extension",
             "aliases remain in `tool-attributions.json`, but are excluded from these proposal counts.", "",
             f"- Tools: {len(proposal_audit)}", *[f"- {key}: {value}" for key, value in summary.items()], "",
             "## Categorization Summary", ""]
    for dimension, counts in category_counts.items():
        lines.extend([f"### `{dimension}`", "", "| Category | Count |", "| --- | ---: |",
                      *[f"| `{value}` | {count} |" for value, count in counts.items()], ""])
    scope_order = {"universal_any_repo": 0, "language_specific": 1, "framework_or_iac_specific": 2}
    def master_table(title: str, values: list[dict[str, Any]]) -> list[str]:
        result = [f"## {title}", ""]
        if title == "Deterministic Scanners":
            result.extend(["This table also retains deterministic discovery-source proposals so all 158 catalog tools are represented exactly once.", ""])
        else:
            result.extend(["This table includes `agentic_ai` and any future `hybrid` engines so every AI-bearing proposal remains in one review lane.", ""])
        result.extend(["| Tool | Engine | Project scope | Exact languages / stacks / manifests | Setup mode | Target domain | Usage tier | SPDX | Executable status |",
                       "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"])
        for row in sorted(values, key=lambda value: (scope_order[value["project_scope"]], value["tool"].casefold())):
            targets = ", ".join(row["project_scope_targets"]) or "Any repository"
            result.append(f"| {row['tool']} | `{row['engine_type']}` | `{row['project_scope']}` | {targets} | "
                          f"`{row['setup_mode']}` | `{row['target_domain']}` | `{row['usage_tier']}` | `{row['license_spdx']}` | "
                          f"**{row['implementation_status']}** |")
        result.append("")
        return result
    lines.extend(master_table("Deterministic Scanners", [row for row in proposal_audit
                                                           if row["engine_type"] == "deterministic"]))
    lines.extend(master_table("Agentic AI Scanners", [row for row in proposal_audit
                                                       if row["engine_type"] != "deterministic"]))
    if errors:
        raise ValueError("portfolio audit failed:\n- " + "\n- ".join(errors))
    return document, attributions, "\n".join(lines).rstrip() + "\n"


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
