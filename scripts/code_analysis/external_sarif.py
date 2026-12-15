"""Strict, identity-bound ingestion for SARIF produced in customer-controlled CI."""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlsplit

from jsonschema import Draft202012Validator, FormatChecker

from scripts.code_analysis.ai_egress import sanitize_retained_text
from scripts.code_analysis.normalizer import normalize_category, normalize_severity
from scripts.code_analysis.scan_identity import validate as validate_scan_identity

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "config/code-analysis/external-sarif-v1.schema.json"
ENVELOPE_SCHEMA = ROOT / "config/code-analysis/external-sarif-envelope-v1.schema.json"
CHANNEL = "ext-external-sarif"
MAX_SARIF_BYTES = 10 * 1024 * 1024
MAX_ENVELOPE_BYTES = 64 * 1024
MAX_ENVELOPES = 16
FINGERPRINT_VERSION = "external-sarif-v1"


def _load_schema(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


SARIF_VALIDATOR = Draft202012Validator(_load_schema(SCHEMA), format_checker=FormatChecker())
ENVELOPE_VALIDATOR = Draft202012Validator(
    _load_schema(ENVELOPE_SCHEMA), format_checker=FormatChecker()
)


def _validate(validator: Draft202012Validator, value: Any, label: str) -> None:
    errors = sorted(validator.iter_errors(value), key=lambda error: list(error.absolute_path))
    if errors:
        path = ".".join(str(part) for part in errors[0].absolute_path) or "<root>"
        raise ValueError(f"{label} schema rejected {path}: {errors[0].message}")


def safe_relative_path(value: object) -> str:
    """Return one canonical repository/artifact-relative POSIX path or fail closed."""
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ValueError("external SARIF path is missing or too long")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError("external SARIF path contains control characters")
    decoded = unquote(value)
    if decoded != value or unquote(decoded) != decoded:
        raise ValueError("external SARIF path must not use percent-encoded path syntax")
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError("external SARIF path must be repository-relative")
    if "\\" in value or ":" in value or value.startswith(("/", "~")):
        raise ValueError("external SARIF path must be canonical POSIX relative syntax")
    path = PurePosixPath(value)
    if (path.is_absolute() or value != path.as_posix()
            or any(part in {"", ".", ".."} for part in path.parts)):
        raise ValueError("external SARIF path escapes or is not canonical")
    return value


def _inside(root: Path, relative: str) -> Path:
    path = root.joinpath(*PurePosixPath(safe_relative_path(relative)).parts)
    resolved_root = root.resolve()
    resolved = path.resolve(strict=True)
    if path.is_symlink() or not resolved.is_relative_to(resolved_root):
        raise ValueError("external SARIF artifact escapes the retained artifact root")
    return resolved


def _identity_text(value: object, label: str, *, max_bytes: int) -> str:
    retained = sanitize_retained_text(str(value), max_bytes=max_bytes)
    if not retained.text or retained.detectors:
        raise ValueError(f"external SARIF {label} contains sensitive or invalid identity text")
    return retained.text


def _fingerprint(tool: str, version: str, rule_id: str, result: dict,
                 path: str, region: dict) -> str:
    native = result.get("guid") or next(iter(sorted({
        **(result.get("fingerprints") or {}),
        **(result.get("partialFingerprints") or {}),
    }.items())), ("", ""))[1]
    message_fallback = re.sub(r"\s+", " ", result["message"]["text"].strip())
    fields = [
        FINGERPRINT_VERSION, tool, version, rule_id, path,
        region["startLine"], region.get("endLine", region["startLine"]),
        region.get("startColumn", 0), region.get("endColumn", 0), native or message_fallback,
    ]
    payload = json.dumps(fields, ensure_ascii=False, separators=(",", ":"))
    return f"{FINGERPRINT_VERSION}:{hashlib.sha256(payload.encode()).hexdigest()}"


def parse_sarif(document: dict, raw_artifact: str, producer: dict) -> tuple[list[dict], list[dict]]:
    _validate(SARIF_VALIDATOR, document, "external SARIF")
    findings: list[dict] = []
    tools: list[dict] = []
    for run in document["runs"]:
        driver = run["tool"]["driver"]
        tool = _identity_text(driver["name"], "driver name", max_bytes=512)
        version = _identity_text(
            driver.get("semanticVersion") or driver.get("version") or "",
            "driver version", max_bytes=512,
        )
        rules = {rule["id"]: rule for rule in driver["rules"]}
        tools.append({"name": tool, "version": version})
        for result in run["results"]:
            location = result["locations"][0]["physicalLocation"]
            path = safe_relative_path(location["artifactLocation"]["uri"])
            region = location["region"]
            if region.get("endLine", region["startLine"]) < region["startLine"]:
                raise ValueError("external SARIF result has a reversed line range")
            if region.get("endColumn", region.get("startColumn", 0)) < region.get("startColumn", 0):
                raise ValueError("external SARIF result has a reversed column range")
            rule = rules.get(result["ruleId"], {"id": result["ruleId"]})
            rule_id = _identity_text(result["ruleId"], "rule ID", max_bytes=2048)
            tags = [sanitize_retained_text(tag, max_bytes=1024).text
                    for tag in (rule.get("properties") or {}).get("tags") or []]
            message = sanitize_retained_text(result["message"]["text"], max_bytes=16000).text
            if not message:
                raise ValueError("external SARIF result message was removed by sanitization")
            finding_id = _fingerprint(tool, version, rule_id, result, path, region)
            findings.append({
                "source_tool": tool,
                "category": normalize_category(tool, rule_id, tags),
                "severity": normalize_severity(
                    result.get("level")
                    or (rule.get("defaultConfiguration") or {}).get("level", "warning")
                ),
                "confidence": "MEDIUM",
                "file": path,
                "start_line": region["startLine"],
                "end_line": region.get("endLine", region["startLine"]),
                "start_col": region.get("startColumn", 0),
                "end_col": region.get("endColumn", 0),
                "rule_id": rule_id,
                "rule_name": sanitize_retained_text(
                    str(rule.get("name") or rule_id), max_bytes=2048
                ).text,
                "message": message,
                "description": sanitize_retained_text(
                    ((rule.get("fullDescription") or rule.get("shortDescription") or {}).get("text") or ""),
                    max_bytes=16000,
                ).text,
                "cwe": [tag for tag in tags if tag.startswith("CWE-")],
                "owasp": [tag for tag in tags if "OWASP" in tag or tag.startswith("A0")],
                "tags": tags,
                "native_result_id": finding_id,
                "analysis_category": sanitize_retained_text(
                    str((run.get("automationDetails") or {}).get("id") or ""), max_bytes=1024
                ).text,
                "tool_version": version,
                "raw_artifact": raw_artifact,
                "evidence_source": "EXTERNAL_SARIF",
                "external_sarif": {
                    "engine_type": "external_sarif",
                    "tool_name": tool,
                    "tool_version": version,
                    "producer_repository": producer["repository"],
                    "producer_workflow": _identity_text(
                        producer["workflow"], "producer workflow", max_bytes=1024
                    ),
                    "producer_run_id": producer["run_id"],
                    "producer_run_attempt": producer["run_attempt"],
                },
            })
    return findings, sorted(tools, key=lambda row: (row["name"], row["version"]))


def _contracts(manifest: dict, catalog: dict) -> tuple[dict, dict]:
    manifest, catalog = deepcopy(manifest), deepcopy(catalog)
    if any(row.get("channel") == CHANNEL for row in manifest["required_static_channels"]):
        raise ValueError("external SARIF channel collides with the channel manifest")
    manifest["required_static_channels"].append({
        "channel": CHANNEL,
        "scanner_family": "External SARIF",
        "surface": "customer-ci-sarif",
        "workflow": "customer-controlled-ci",
        "artifact_patterns": ["*.external-sarif-envelope.json", "*.sarif.json"],
        "evidence_source": "EXTERNAL_SARIF",
    })
    if any(row.get("channel") == CHANNEL for row in catalog.get("tools", [])):
        raise ValueError("external SARIF channel collides with the tool catalog")
    catalog.setdefault("tools", []).append({
        "channel": CHANNEL,
        "tool": "External SARIF",
        "class": "security",
        "surface": "customer-ci-sarif",
        "workflow": "customer-controlled-ci",
        "evidence_source": "EXTERNAL_SARIF",
        "evidence_families": [],
    })
    return manifest, catalog


def ingest(artifacts: Path, identity: dict, run_id: str, manifest: dict, catalog: dict) -> tuple[list, dict, dict, dict]:
    envelopes = sorted(artifacts.rglob("*.external-sarif-envelope.json"))
    if not envelopes:
        return [], {}, manifest, catalog
    manifest, catalog = _contracts(manifest, catalog)
    status = {
        "status": "INVALID_EVIDENCE",
        "reason": "Missing, malformed, oversized, or mixed-identity external SARIF evidence",
        "artifact_files": [],
        "evidence_source": "EXTERNAL_SARIF",
    }
    try:
        if len(envelopes) > MAX_ENVELOPES:
            raise ValueError("too many external SARIF envelopes")
        scan_identity = validate_scan_identity(identity.get("scan_identity"))
        if identity.get("request_id") is None:
            raise ValueError("external SARIF requires strict analysis-request-v6 identity")
        findings: list[dict] = []
        tools: list[dict] = []
        retained: list[str] = []
        seen_paths: set[str] = set()
        artifact_root = artifacts.resolve()
        for envelope_path in envelopes:
            resolved_envelope = envelope_path.resolve(strict=True)
            if (envelope_path.is_symlink() or not resolved_envelope.is_relative_to(artifact_root)
                    or envelope_path.stat().st_size > MAX_ENVELOPE_BYTES):
                raise ValueError("unsafe or oversized external SARIF envelope")
            envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
            _validate(ENVELOPE_VALIDATOR, envelope, "external SARIF envelope")
            if (envelope["request_id"] != identity["request_id"]
                    or envelope["source_repository"].lower() != identity["source_repository"].lower()
                    or validate_scan_identity(envelope["scan_identity"]) != scan_identity
                    or envelope["canonical_run_id"] != str(run_id)
                    or envelope["producer"]["head_sha"] != scan_identity["head_sha"]
                    or envelope["producer"]["repository"].lower() != identity["source_repository"].lower()):
                raise ValueError("external SARIF evidence identity mismatch")
            relative = safe_relative_path(envelope["sarif_path"])
            if relative in seen_paths:
                raise ValueError("duplicate external SARIF artifact reference")
            seen_paths.add(relative)
            sarif_path = _inside(artifacts, relative)
            size = sarif_path.stat().st_size
            if size <= 0 or size > MAX_SARIF_BYTES or size != envelope["sarif_bytes"]:
                raise ValueError("external SARIF artifact size mismatch or bound exceeded")
            content = sarif_path.read_bytes()
            if hashlib.sha256(content).hexdigest() != envelope["sarif_sha256"]:
                raise ValueError("external SARIF artifact digest mismatch")
            document = json.loads(content.decode("utf-8"))
            parsed, drivers = parse_sarif(document, relative, envelope["producer"])
            findings.extend(parsed)
            tools.extend(drivers)
            retained.extend([envelope_path.relative_to(artifacts).as_posix(), relative])
        unique_tools = [
            {"name": name, "version": version}
            for name, version in sorted({(row["name"], row["version"]) for row in tools})
        ]
        for tool in unique_tools:
            catalog["tools"][-1].setdefault("evidence_families", []).append(tool["name"])
        status = {
            "status": "COMPLETED",
            "reason": "Strict identity-bound SARIF 2.1.0 evidence was validated from customer-controlled CI.",
            "artifact_files": sorted(retained),
            "findings": len(findings),
            "evidence_source": "EXTERNAL_SARIF",
            "external_tools": unique_tools,
            "executed_tool_ids": [f"external-sarif:{row['name']}@{row['version']}" for row in unique_tools],
        }
        return findings, {CHANNEL: status}, manifest, catalog
    except (ValueError, TypeError, KeyError, OSError, RuntimeError, UnicodeError,
            json.JSONDecodeError, RecursionError):
        return [], {CHANNEL: status}, manifest, catalog
