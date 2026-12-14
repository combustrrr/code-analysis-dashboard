"""Versioned scanner catalog, governance contracts, and immutable identity."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = "config/code-analysis/proposal-tool-catalog.json"
SERVICE_PATH = "config/code-analysis/service.json"
IDENTITY_SCHEMA = "scanner-catalog-identity-v1"
VERSION = re.compile(r"[0-9]{4}\.[0-9]{1,2}\.[0-9]+")
DIGEST = re.compile(r"[a-f0-9]{64}")
REQUIRED_CONTRACT_FIELDS = {
    "profile", "layer", "capabilities", "license", "source", "pin_source",
    "native_format", "sarif", "overlap", "expected_value",
}
REQUIRED_PROFILE_FIELDS = {"execution", "network", "credentials", "cost", "reproducibility"}
QUARANTINE_FIELDS = {"state", "reason", "upstream_version", "blocked_advisories", "tracking_issue"}


def _read(root: Path, path: str, ref: str | None) -> bytes:
    if ref is None:
        return (root / path).read_bytes()
    if not re.fullmatch(r"[a-f0-9]{40}", ref):
        raise ValueError("catalog revision must be immutable")
    return subprocess.check_output(["git", "show", f"{ref}:{path}"], cwd=root)


def _document(root: Path, path: str, ref: str | None) -> dict[str, Any]:
    value = json.loads(_read(root, path, ref))
    if not isinstance(value, dict):
        raise TypeError(f"{path} must contain an object")
    return value


def effective(root: Path = ROOT, *, ref: str | None = None) -> dict[str, Any]:
    """Resolve built-ins and extensions into one non-project-specific catalog."""
    catalog = _document(root, CATALOG_PATH, ref)
    service = _document(root, SERVICE_PATH, ref)
    if catalog.get("schema_version") != "3" or not VERSION.fullmatch(str(catalog.get("catalog_version", ""))):
        raise ValueError("unsupported scanner catalog version")
    profiles = catalog.get("contract_profiles")
    contracts = catalog.get("channel_contracts")
    tools = catalog.get("tools")
    if not isinstance(profiles, dict) or not isinstance(contracts, dict) or not isinstance(tools, list):
        raise TypeError("scanner catalog contracts are unavailable")
    for name, profile in profiles.items():
        if not isinstance(name, str) or not isinstance(profile, dict) or not REQUIRED_PROFILE_FIELDS <= set(profile):
            raise ValueError("scanner contract profile is incomplete")
    rows: list[dict[str, Any]] = []
    for tool in tools:
        if not isinstance(tool, dict) or not isinstance(tool.get("channel"), str):
            raise TypeError("scanner catalog tool is invalid")
        contract = contracts.get(tool["channel"])
        rows.append(_resolve(tool, contract, profiles))
    for extension in service.get("scanner_extensions", []):
        if not isinstance(extension, dict):
            raise TypeError("scanner extension is invalid")
        descriptor = {
            "channel": extension.get("channel"), "tool": extension.get("name"),
            "class": extension.get("class"), "surface": extension.get("surface", extension.get("class")),
            "workflow": extension.get("workflow", "11-source-analysis.yml"),
            "evidence_source": extension.get("evidence_source", "DETERMINISTIC"),
        }
        rows.append(_resolve(descriptor, extension.get("catalog_contract"), profiles))
    channels = [row["channel"] for row in rows]
    if len(channels) != len(set(channels)):
        raise ValueError("scanner catalog channels must be unique")
    if set(contracts) != {row["channel"] for row in rows if row["channel"] in contracts}:
        raise ValueError("scanner catalog contains orphan governance contracts")
    policy = catalog.get("selection_policy")
    if not isinstance(policy, dict) or policy.get("strategy") != "coverage-maximizing" or policy.get("repository_name_rules") is not False:
        raise ValueError("scanner selection policy must maximize capability-backed coverage")
    return {
        "schema_version": "scanner-catalog-v1",
        "catalog_version": catalog["catalog_version"],
        "selection_policy": policy,
        "channels": sorted(rows, key=lambda row: row["channel"]),
        "portfolio": catalog.get("portfolio", []),
    }


def _resolve(descriptor: dict[str, Any], contract: object,
             profiles: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(contract, dict) or not REQUIRED_CONTRACT_FIELDS <= set(contract):
        raise ValueError(f"scanner governance contract is incomplete: {descriptor.get('channel')}")
    profile_name = contract.get("profile")
    if not isinstance(profile_name, str):
        raise TypeError("scanner contract profile name is invalid")
    profile = profiles.get(profile_name)
    if not isinstance(profile, dict):
        raise TypeError(f"scanner contract profile is unknown: {profile_name}")
    if contract.get("layer") not in {"baseline", "extension"}:
        raise ValueError("scanner layer must be baseline or extension")
    capabilities = contract.get("capabilities")
    overlap = contract.get("overlap")
    if (not isinstance(capabilities, list) or not capabilities
            or not all(isinstance(value, str) and value for value in capabilities)
            or not isinstance(overlap, list) or not all(isinstance(value, str) for value in overlap)
            or type(contract.get("sarif")) is not bool):
        raise ValueError("scanner capability or evidence contract is invalid")
    quarantine = contract.get("security_quarantine")
    if quarantine is not None:
        if (not isinstance(quarantine, dict) or set(quarantine) != QUARANTINE_FIELDS
                or quarantine.get("state") != "fail_closed"
                or not isinstance(quarantine.get("reason"), str) or not quarantine["reason"].strip()
                or not isinstance(quarantine.get("upstream_version"), str)
                or not isinstance(quarantine.get("blocked_advisories"), list)
                or not quarantine["blocked_advisories"]
                or not all(isinstance(value, str) and value.startswith("GHSA-")
                           for value in quarantine["blocked_advisories"])
                or type(quarantine.get("tracking_issue")) is not int
                or quarantine["tracking_issue"] <= 0):
            raise ValueError("scanner security quarantine contract is invalid")
    return {**descriptor, "contract": {**profile, **contract}}


def identity(root: Path = ROOT, *, ref: str | None = None) -> dict[str, Any]:
    document = effective(root, ref=ref)
    encoded = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    channels = document["channels"]
    return {
        "schema_version": IDENTITY_SCHEMA,
        "version": document["catalog_version"],
        "digest": hashlib.sha256(encoded).hexdigest(),
        "channel_count": len(channels),
        "baseline_channels": [row["channel"] for row in channels if row["contract"]["layer"] == "baseline"],
        "extension_channels": [row["channel"] for row in channels if row["contract"]["layer"] == "extension"],
    }


def validate_identity(value: object) -> dict[str, Any]:
    if not isinstance(value, dict) or value.get("schema_version") != IDENTITY_SCHEMA:
        raise ValueError("scanner catalog identity is unavailable")
    if not VERSION.fullmatch(str(value.get("version", ""))) or not DIGEST.fullmatch(str(value.get("digest", ""))):
        raise ValueError("scanner catalog identity is invalid")
    baseline, extensions = value.get("baseline_channels"), value.get("extension_channels")
    if (not isinstance(baseline, list) or not isinstance(extensions, list)
            or not all(isinstance(channel, str) and channel for channel in baseline + extensions)
            or len(set(baseline + extensions)) != len(baseline + extensions)
            or value.get("channel_count") != len(baseline + extensions)):
        raise ValueError("scanner catalog membership is invalid")
    return {
        "schema_version": IDENTITY_SCHEMA, "version": value["version"],
        "digest": value["digest"], "channel_count": value["channel_count"],
        "baseline_channels": sorted(baseline), "extension_channels": sorted(extensions),
    }


def contract_by_channel(root: Path = ROOT, *, ref: str | None = None) -> dict[str, dict[str, Any]]:
    return {row["channel"]: row["contract"] for row in effective(root, ref=ref)["channels"]}


def applicable(contract: dict[str, Any], capabilities: set[str]) -> bool:
    """Baseline always runs; extensions require every declared capability."""
    return (security_quarantine_reason(contract) is None
            and (contract["layer"] == "baseline" or set(contract["capabilities"]) <= capabilities))


def security_quarantine_reason(contract: dict[str, Any]) -> str | None:
    quarantine = contract.get("security_quarantine")
    if isinstance(quarantine, dict) and quarantine.get("state") == "fail_closed":
        return str(quarantine["reason"])
    return None
