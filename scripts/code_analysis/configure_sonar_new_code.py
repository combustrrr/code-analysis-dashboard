"""Set and verify a bounded SonarQube Cloud rolling new-code period."""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

try:
    from .network_access import open_url
except ImportError:
    from network_access import open_url


SERVER = "https://sonarcloud.io"
SETTING_KEYS = ("sonar.leak.period", "sonar.leak.period.type")


class GovernanceFailure(SystemExit):
    """A failed provider mutation with sanitized evidence safe to retain."""

    def __init__(self, message: str, evidence: dict[str, object]) -> None:
        super().__init__(message)
        self.evidence = evidence


def _request(path: str, token: str, data: bytes | None = None) -> tuple[int, Any]:
    request = urllib.request.Request(
        f"{SERVER}{path}",
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with open_url(request, timeout=30, allowed_hosts={"sonarcloud.io"}) as response:
            payload = response.read()
            if not payload:
                return response.status, None
            try:
                return response.status, json.loads(payload)
            except json.JSONDecodeError:
                return response.status, None
    except urllib.error.HTTPError as error:
        # Provider bodies may contain account details. Retain only the status code.
        return error.code, None
    except (urllib.error.URLError, OSError, http.client.HTTPException):
        return 0, None


def _setting_values(project: str, token: str) -> tuple[int, dict[str, str]]:
    query = urllib.parse.urlencode(
        {"component": project, "keys": ",".join(SETTING_KEYS)}
    )
    status, payload = _request(f"/api/settings/values?{query}", token)
    values: dict[str, str] = {}
    if status == 200 and isinstance(payload, dict):
        settings = payload.get("settings", [])
        if isinstance(settings, list):
            for row in settings:
                if isinstance(row, dict) and row.get("key") in SETTING_KEYS:
                    value = row.get("value")
                    if isinstance(value, str):
                        values[str(row["key"])] = value
    return status, values


def _set_value(project: str, token: str, key: str, value: str) -> int:
    form = urllib.parse.urlencode(
        {"component": project, "key": key, "value": value}
    ).encode("ascii")
    status, _ = _request("/api/settings/set", token, form)
    return status


def configure(project: str, days: int) -> dict[str, object]:
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", project):
        raise ValueError("invalid Sonar project key")
    if not 1 <= days <= 90:
        raise ValueError("new-code period must be between 1 and 90 days")
    token = os.environ.get("SONAR_API_TOKEN", "")
    if not token:
        raise GovernanceFailure(
            "SONAR_API_TOKEN is required",
            {"schema_version": "1", "provider": "SonarQube Cloud", "project": project, "verified": False, "failure_stage": "authentication"},
        )

    before_status, before = _setting_values(project, token)
    if before_status != 200 or set(before) != set(SETTING_KEYS):
        raise GovernanceFailure(
            "Sonar new-code settings could not be read before mutation",
            {"schema_version": "1", "provider": "SonarQube Cloud", "project": project, "verified": False, "failure_stage": "read_before", "read_status": before_status},
        )

    desired = {
        "sonar.leak.period": str(days),
        "sonar.leak.period.type": "days",
    }
    statuses: dict[str, int] = {}
    try:
        for key in SETTING_KEYS:
            statuses[key] = _set_value(project, token, key, desired[key])
            if statuses[key] not in {200, 204}:
                raise RuntimeError(f"Sonar rejected setting {key}")
        verify_status, after = _setting_values(project, token)
        if verify_status != 200 or after != desired:
            raise RuntimeError("Sonar new-code settings did not verify")
    except RuntimeError as error:
        # The provider API requires two writes. Attempt each restoration independently
        # so one transport failure cannot prevent restoring the sibling setting.
        rollback: dict[str, int] = {}
        for key in SETTING_KEYS:
            rollback[key] = _set_value(project, token, key, before[key])
        restored = all(status in {200, 204} for status in rollback.values())
        evidence: dict[str, object] = {
            "schema_version": "1",
            "provider": "SonarQube Cloud",
            "project": project,
            "verified": False,
            "failure_stage": "configure_or_verify",
            "previous_settings": before,
            "update_statuses": statuses,
            "restoration_statuses": rollback,
            "restored": restored,
        }
        message = (
            "Sonar configuration failed; previous settings restored"
            if restored
            else "Sonar configuration failed and rollback was incomplete"
        )
        raise GovernanceFailure(message, evidence) from error

    result: dict[str, object] = {
        "schema_version": "1",
        "provider": "SonarQube Cloud",
        "project": project,
        "new_code_definition": {"type": "days", "value": str(days)},
        "verified": True,
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--days", required=True, type=int)
    args = parser.parse_args()
    try:
        result = configure(args.project, args.days)
    except GovernanceFailure as error:
        _write_evidence(error.evidence)
        raise
    _write_evidence(result)


def _write_evidence(result: dict[str, object]) -> None:
    # The evidence destination is a trusted constant, not a workflow-dispatch or CLI
    # path. This prevents provider-controlled or operator-supplied path traversal.
    Path("sonar-new-code-governance.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
