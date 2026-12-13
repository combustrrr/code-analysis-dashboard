"""Deterministic, non-executing repository profiling for immutable source trees."""
from __future__ import annotations

import hashlib
import json
from itertools import chain
from pathlib import Path
from typing import Any

from scripts.code_analysis.capabilities import detect_paths

ROOT = Path(__file__).resolve().parents[2]
RULES_PATH = ROOT / "config/code-analysis/repo-profile-rules.json"
MAX_FILES = 200_000
MAX_EVIDENCE = 100
MAX_MANIFESTS = 64
MAX_MANIFEST_BYTES = 1_000_000
MAX_AGENT_SOURCE_PATHS = 50


def rules(root: Path = ROOT) -> dict[str, Any]:
    path = root / "config/code-analysis/repo-profile-rules.json"
    # The reviewed rules identity is repository-content based, not dependent on
    # a checkout's Windows line-ending conversion.
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    value = json.loads(raw)
    if value.get("schema_version") != "repo-profile-rules-v1":
        raise ValueError("repository profile rules are incompatible")
    value["digest"] = hashlib.sha256(raw).hexdigest()
    return value


def canonical_digest(value: object) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()).hexdigest()


def _safe(path: str) -> bool:
    return bool(path) and len(path) <= 4096 and "\\" not in path and "\x00" not in path and not path.startswith("/") and ".." not in path.split("/")


def _evidence(values: list[str]) -> list[str]:
    return sorted(set(values))[:MAX_EVIDENCE]


def _profile(entries: list[dict[str, Any]], manifest_text: dict[str, str], profile: dict | None,
             source: dict | None, rule_set: dict[str, Any]) -> dict[str, Any]:
    if len(entries) > MAX_FILES:
        raise ValueError("immutable repository profile exceeds the bounded file limit")
    blobs = [row for row in entries if row.get("type") == "blob"]
    if any(not _safe(str(row.get("path", ""))) for row in blobs):
        raise ValueError("immutable repository profile contains an unsafe path")
    files = sorted(({"path": str(row["path"]), "size": max(0, int(row.get("size") or 0))} for row in blobs), key=lambda row: row["path"])
    excluded_names = set(rule_set["excluded_directories"])
    is_excluded = lambda path: any(part in excluded_names for part in path.split("/"))
    extension_language = {suffix: language for language, suffixes in rule_set["languages"].items() for suffix in suffixes}
    language_bytes: dict[str, int] = {}
    language_paths: dict[str, list[str]] = {}
    total = sum(row["size"] for row in files)
    excluded_bytes = 0
    classified = 0
    for row in files:
        if is_excluded(row["path"]):
            excluded_bytes += row["size"]
            continue
        language = extension_language.get(Path(row["path"]).suffix.lower())
        if language:
            language_bytes[language] = language_bytes.get(language, 0) + row["size"]
            language_paths.setdefault(language, []).append(row["path"])
            classified += row["size"]
    languages = [{"name": name, "bytes": count,
                  "byte_ratio_ppm": count * 1_000_000 // classified if classified else 0,
                  "evidence": _evidence(language_paths[name])}
                 for name, count in sorted(language_bytes.items(), key=lambda item: (-item[1], item[0]))]
    if languages and classified:
        languages[-1]["byte_ratio_ppm"] += 1_000_000 - sum(row["byte_ratio_ppm"] for row in languages)
    paths = [row["path"] for row in files]
    managers = []
    for name, names in rule_set["package_managers"].items():
        manifests = _evidence([path for path in paths if Path(path).name in names])
        if manifests:
            managers.append({"name": name, "manifests": manifests,
                             "lockfiles": [path for path in manifests if "lock" in Path(path).name.lower() or "shrinkwrap" in Path(path).name.lower()]})
    frameworks = []
    for name, tokens in rule_set["frameworks"].items():
        hits = _evidence([path for path, text in manifest_text.items()
                          if any(token.lower() in text.lower() for token in tokens)])
        if hits:
            frameworks.append({"name": name, "evidence": hits})
    tooling = []
    for tool, names in rule_set["tool_configs"].items():
        configs = _evidence([path for path in paths if Path(path).name in names])
        if configs:
            tooling.append({"tool": tool, "configs": configs})
    infrastructure = {key: [] for key in ("dockerfiles", "compose", "kubernetes", "terraform", "cloudformation", "helm")}
    for path in paths:
        name, lower, text = Path(path).name, path.lower(), manifest_text.get(path, "")
        if name == "Dockerfile" or name.startswith("Dockerfile."):
            infrastructure["dockerfiles"].append(path)
        if name.lower() in {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}:
            infrastructure["compose"].append(path)
        if lower.endswith(".tf") or lower.endswith(".tf.json"):
            infrastructure["terraform"].append(path)
        if name.lower() in {"chart.yml", "chart.yaml"} or "/charts/" in lower:
            infrastructure["helm"].append(path)
        if lower.endswith((".yml", ".yaml")) and (("apiVersion:" in text and "kind:" in text) or any(part in lower.split("/") for part in ("k8s", "kubernetes", "manifests"))):
            infrastructure["kubernetes"].append(path)
        if lower.endswith((".yml", ".yaml", ".json")) and ("AWSTemplateFormatVersion" in text or "Type: AWS::" in text):
            infrastructure["cloudformation"].append(path)
    infrastructure = {key: _evidence(value) for key, value in infrastructure.items()}
    ci = []
    for provider, candidates in (
        ("GitHub Actions", [path for path in paths if path.lower().startswith(".github/workflows/") and path.lower().endswith((".yml", ".yaml"))]),
        ("GitLab CI", [path for path in paths if Path(path).name == ".gitlab-ci.yml"]),
        ("Azure Pipelines", [path for path in paths if Path(path).name.lower().startswith("azure-pipelines") and path.lower().endswith((".yml", ".yaml"))]),
        ("CircleCI", [path for path in paths if path.lower() in {".circleci/config.yml", ".circleci/config.yaml"}]),
        ("Jenkins", [path for path in paths if Path(path).name == "Jenkinsfile"]),
    ):
        if candidates:
            ci.append({"provider": provider, "configs": _evidence(candidates)})
    capabilities = detect_paths(paths, profile or {})
    if infrastructure["kubernetes"] and "surface:kubernetes" not in capabilities["capabilities"]:
        capabilities["capabilities"].append("surface:kubernetes")
        capabilities["evidence"]["surface:kubernetes"] = infrastructure["kubernetes"]
    if infrastructure["cloudformation"] and "surface:cloudformation" not in capabilities["capabilities"]:
        capabilities["capabilities"].append("surface:cloudformation")
        capabilities["evidence"]["surface:cloudformation"] = infrastructure["cloudformation"]
    if infrastructure["cloudformation"] and "artifact:cloudformation" not in capabilities["capabilities"]:
        capabilities["capabilities"].append("artifact:cloudformation")
        capabilities["evidence"]["artifact:cloudformation"] = infrastructure["cloudformation"]
    agent_frameworks = {"AutoGen", "CrewAI", "LangChain", "LangGraph", "n8n", "OpenAI Agents"}
    agent_evidence = _evidence([path for row in frameworks if row["name"] in agent_frameworks
                                for path in row["evidence"]])
    if agent_evidence and "surface:agentic-workflow" not in capabilities["capabilities"]:
        capabilities["capabilities"].append("surface:agentic-workflow")
        capabilities["evidence"]["surface:agentic-workflow"] = agent_evidence
    if any(row["name"] in {"React", "Vue", "Angular", "Svelte", "Next.js", "Vite"} for row in frameworks) and "surface:ui" not in capabilities["capabilities"]:
        capabilities["capabilities"].append("surface:ui")
        capabilities["evidence"]["surface:ui"] = ["dependency-manifest"]
    capabilities["capabilities"].sort()
    limitations = []
    if any(row["size"] == 0 for row in files):
        limitations.append("One or more Git tree entries did not expose a byte size; their language byte contribution is zero.")
    return {"schema_version": "repo-profile-v1", "rules": {"schema_version": rule_set["schema_version"], "version": rule_set["version"], "digest": rule_set["digest"]},
            "source": source or {}, "inventory": {"file_count": len(files), "total_bytes": total,
            "classified_language_bytes": classified, "unclassified_bytes": max(0, total - excluded_bytes - classified),
            "excluded_bytes": excluded_bytes, "truncated": False}, "languages": languages,
            "package_managers": managers, "frameworks": frameworks, "infrastructure": infrastructure,
            "ci": ci, "tooling": tooling, "capabilities": capabilities["capabilities"],
            "capability_evidence": capabilities["evidence"], "limitations": limitations}


def from_checkout(source: Path, profile: dict | None = None, source_identity: dict | None = None,
                  root: Path = ROOT) -> dict[str, Any]:
    base = source.resolve()
    rule_set = rules(root)
    entries: list[dict[str, Any]] = []
    manifest_text: dict[str, str] = {}
    manifest_names = set(chain.from_iterable(rule_set["package_managers"].values()))
    for path in base.rglob("*"):
        relative = path.relative_to(base).as_posix()
        if ".git" in Path(relative).parts or not path.is_file() or path.is_symlink():
            continue
        if len(entries) >= MAX_FILES:
            raise ValueError("immutable repository profile exceeds the bounded file limit")
        size = path.stat().st_size
        entries.append({"type": "blob", "path": relative, "size": size})
    candidates = sorted(row["path"] for row in entries
                        if (Path(row["path"]).name in manifest_names
                            or Path(row["path"]).suffix.lower() in {".yml", ".yaml", ".json"})
                        and row["size"] <= MAX_MANIFEST_BYTES
                        and not any(part in rule_set["excluded_directories"] for part in Path(row["path"]).parts))
    for relative in candidates[:MAX_MANIFESTS]:
        manifest_text[relative] = (base / relative).read_text(encoding="utf-8", errors="replace")
    return _profile(entries, manifest_text, profile, source_identity, rule_set)


def from_tree(entries: list[dict[str, Any]], manifest_text: dict[str, str] | None = None,
              profile: dict | None = None, source_identity: dict | None = None,
              root: Path = ROOT) -> dict[str, Any]:
    """Profile a complete immutable Git tree with already bounded manifest text."""
    return _profile(entries, manifest_text or {}, profile, source_identity, rules(root))


def identity(profile: dict[str, Any]) -> dict[str, Any]:
    return {"schema_version": "repo-profile-identity-v1", "profile_schema_version": profile["schema_version"],
            "digest": canonical_digest(profile), "rules": profile["rules"], "source": profile["source"],
            "inventory": profile["inventory"], "languages": profile["languages"],
            "package_managers": profile["package_managers"], "frameworks": profile["frameworks"],
            "infrastructure": profile["infrastructure"], "ci": profile["ci"], "tooling": profile["tooling"],
            "capabilities": profile["capabilities"], "capability_evidence": profile["capability_evidence"],
            "limitations": profile["limitations"]}


def agent_context(profile: dict[str, Any]) -> dict[str, Any]:
    evidence = [list(row.get("evidence", [])) for row in profile["languages"]]
    source_paths: list[str] = []
    for index in range(max((len(paths) for paths in evidence), default=0)):
        for paths in evidence:
            if index < len(paths):
                source_paths.append(str(paths[index]))
                if len(source_paths) == MAX_AGENT_SOURCE_PATHS:
                    break
        if len(source_paths) == MAX_AGENT_SOURCE_PATHS:
            break
    return {"schema_version": "agent-context-v1", "source": profile["source"], "rules": profile["rules"],
            "languages": [{key: row[key] for key in ("name", "bytes", "byte_ratio_ppm")} for row in profile["languages"]],
            "source_paths": source_paths,
            "package_managers": profile["package_managers"], "frameworks": profile["frameworks"],
            "infrastructure": profile["infrastructure"], "ci": profile["ci"], "tooling": profile["tooling"],
            "capabilities": profile["capabilities"], "limitations": profile["limitations"]}


def analysis_plan(channel_rows: list[dict[str, Any]], profile: dict[str, Any], selected: list[str],
                  profile_digest: str, catalog_digest: str | None) -> dict[str, Any]:
    chosen = set(selected)
    def lane(row: dict[str, Any]) -> dict[str, Any]:
        return {"id": row["id"], "layer": row["layer"], "status": row["status"],
                "selected": row["id"] in chosen, "required_capabilities": row.get("required_capabilities", []),
                "reason": row.get("reason"), "producer_lane": row.get("producer_lane", row["id"])}
    base = {"schema_version": "analysis-plan-v1",
            "phase_2a": {"method": "deterministic-scanners",
                         "lanes": [lane(row) for row in channel_rows if row.get("evidence_source") != "AI_ADVISORY"]},
            "phase_2b": {"method": "governed-agent-context", "agent_context": agent_context(profile),
                         "lanes": [lane(row) for row in channel_rows if row.get("evidence_source") == "AI_ADVISORY"]},
            "repo_profile_digest": profile_digest, "scanner_catalog_digest": catalog_digest}
    return {**base, "digest": canonical_digest(base)}
