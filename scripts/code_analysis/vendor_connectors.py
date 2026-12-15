"""Validate declarative vendor connectors without creating a command surface."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "config/code-analysis/vendor-connector-v1.schema.json"
ALLOWLIST = ROOT / "config/code-analysis/vendor-egress-allowlist.json"
CONNECTORS = ROOT / "config/code-analysis/vendor-connectors"


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


VALIDATOR = Draft202012Validator(_load(SCHEMA), format_checker=FormatChecker())
FORBIDDEN_KEYS = {"command", "commands", "args", "arguments", "entrypoint", "script", "shell", "env"}


def _walk_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return {str(key).lower() for key in value} | {
            nested for child in value.values() for nested in _walk_keys(child)
        }
    if isinstance(value, list):
        return {nested for child in value for nested in _walk_keys(child)}
    return set()


def _allowed_hosts(path: Path = ALLOWLIST) -> set[str]:
    value = _load(path)
    if (not isinstance(value, dict) or value.get("schema_version") != "vendor-egress-allowlist-v1"
            or not isinstance(value.get("hosts"), list)):
        raise ValueError("vendor egress allowlist is invalid")
    hosts = value["hosts"]
    if (not hosts or len(hosts) != len(set(hosts))
            or any(not isinstance(host, str) or host != host.lower() for host in hosts)):
        raise ValueError("vendor egress allowlist must contain unique lowercase hosts")
    return set(hosts)


def validate(value: Any, *, allowed_hosts: set[str] | None = None) -> dict:
    errors = sorted(VALIDATOR.iter_errors(value), key=lambda error: list(error.absolute_path))
    if errors:
        path = ".".join(str(part) for part in errors[0].absolute_path) or "<root>"
        raise ValueError(f"vendor connector schema rejected {path}: {errors[0].message}")
    if not isinstance(value, dict):
        raise ValueError("vendor connector must be an object")
    forbidden = sorted(_walk_keys(value) & FORBIDDEN_KEYS)
    if forbidden:
        raise ValueError(f"vendor connector contains forbidden execution keys: {', '.join(forbidden)}")
    connector_id = value["connector_id"]
    if value["credential"]["vault_slot"] != connector_id:
        raise ValueError("vendor connector vault slot must be isolated to its connector ID")
    approved = _allowed_hosts() if allowed_hosts is None else allowed_hosts
    requested = set(value["egress"]["hosts"])
    if not requested <= approved:
        raise ValueError("vendor connector requests a host outside the reviewed egress allowlist")
    runtime = value["runtime"]
    if runtime["kind"] == "cli":
        url = urlsplit(runtime["download_url"])
        if (url.scheme != "https" or not url.hostname or url.username or url.password
                or url.port not in (None, 443) or unquote(url.path) != url.path
                or url.hostname.lower() not in requested):
            raise ValueError("vendor CLI download must use an allowlisted credential-free HTTPS origin")
    capabilities = value["applicability"]
    if not capabilities["all_capabilities"] and not capabilities["any_capabilities"]:
        raise ValueError("vendor connector requires explicit repo_profile applicability")
    return value


def validate_directory(directory: Path = CONNECTORS) -> list[str]:
    if not directory.exists():
        return []
    identities: set[str] = set()
    validated: list[str] = []
    for path in sorted(directory.glob("*.json")):
        if path.name.endswith(".example.json"):
            continue
        value = validate(_load(path))
        connector_id = value["connector_id"]
        if connector_id in identities:
            raise ValueError(f"duplicate vendor connector ID: {connector_id}")
        identities.add(connector_id)
        validated.append(connector_id)
    return validated


def applicable(connector: dict, repo_profile: dict) -> tuple[bool, str]:
    capabilities = set(repo_profile.get("capabilities") or [])
    rule = connector["applicability"]
    missing = sorted(set(rule["all_capabilities"]) - capabilities)
    if missing:
        return False, f"Missing required repo_profile capabilities: {', '.join(missing)}"
    if rule["any_capabilities"] and not capabilities.intersection(rule["any_capabilities"]):
        return False, "No allowed repo_profile capability matched the connector."
    excluded = sorted(capabilities.intersection(rule["excluded_capabilities"]))
    if excluded:
        return False, f"Excluded repo_profile capabilities detected: {', '.join(excluded)}"
    return True, "The strict repo_profile capability rule matched."


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=CONNECTORS)
    args = parser.parse_args()
    validated = validate_directory(args.directory)
    print(f"Validated {len(validated)} declarative vendor connector(s).")


if __name__ == "__main__":
    main()
