"""Validate a claimed external queue envelope and emit an immutable scanner target."""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import os
import re
import zlib
from pathlib import Path
from typing import NoReturn

from scripts.code_analysis.executable_surface import runtime_status
from scripts.code_analysis.hosted import target
from scripts.code_analysis.scan_identity import build as build_scan_identity, validate as validate_scan_identity
from scripts.code_analysis.scanner_catalog import (
    contract_by_channel,
    security_quarantine_reason,
    validate_identity as validate_scanner_catalog,
)

EXECUTION_REPOSITORY_ID = 1360051890
PROJECTS = {
    "1278177697": ("combustrrr/Agentic-Kibana", 1278177697),
    "1360051890": ("combustrrr/code-analysis-dashboard", 1360051890),
}
SONAR_PROJECTS = {
    "1278177697": ("combustrrr", "combustrrr_Agentic-Kibana-ci-v3"),
    "1360051890": ("combustrrr", "combustrrr_code-analysis-dashboard-ci-v4"),
}
SONAR_MANAGED_MAIN_BRANCH = {"1278177697", "1360051890"}
QUEUE_INTENT_ENVELOPE_SCHEMA = "analysis-request-envelope-v1"
MAX_QUEUE_INTENT_BYTES = 512 * 1024
MAX_COMPRESSED_QUEUE_INTENT_BYTES = 128 * 1024
MAX_BASE64_QUEUE_INTENT_CHARS = ((MAX_COMPRESSED_QUEUE_INTENT_BYTES + 2) // 3) * 4
MAX_COORDINATOR_TARGET_BYTES = 64 * 1024


class QueueContractValidationError(ValueError):
    """A non-secret, allowlisted queue-contract rejection."""

    def __init__(self, code: str, field: str):
        self.code = code
        self.field = field
        super().__init__(f"{code}:{field}")


def reject(code: str, field: str) -> NoReturn:
    raise QueueContractValidationError(code, field)


def validate_claimed_channels(value: object, requested: list[str]) -> list[str]:
    """Return a canonical attempt subset without inspecting or logging payload values."""
    if (not isinstance(value, list) or not value
            or not all(isinstance(channel, str) and channel for channel in value)
            or value != sorted(set(value))):
        reject("noncanonical_field", "claimed_channels")
    if not set(value) <= set(requested):
        reject("identity_mismatch", "claimed_channels")
    return value


def encode_queue_intent(intent: dict) -> dict:
    """Encode one strict v6 request for a bounded workflow handoff."""
    if not isinstance(intent, dict) or intent.get("schema_version") != "analysis-request-v6":
        raise ValueError("only analysis-request-v6 may enter the workflow handoff")
    raw = json.dumps(intent, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False).encode("utf-8")
    if len(raw) > MAX_QUEUE_INTENT_BYTES:
        raise ValueError("analysis-request-v6 exceeds the workflow handoff limit")
    compressed = gzip.compress(raw, compresslevel=9, mtime=0)
    if len(compressed) > MAX_COMPRESSED_QUEUE_INTENT_BYTES:
        raise ValueError("compressed analysis-request-v6 exceeds the workflow handoff limit")
    return {
        "schema_version": QUEUE_INTENT_ENVELOPE_SCHEMA,
        "encoding": "gzip+base64",
        "uncompressed_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "payload": base64.b64encode(compressed).decode("ascii"),
    }


def decode_queue_intent(value: object) -> dict:
    """Decode a bounded handoff and reject corruption or non-v6 content."""
    if (not isinstance(value, dict)
            or set(value) != {"schema_version", "encoding", "uncompressed_bytes", "sha256", "payload"}
            or value.get("schema_version") != QUEUE_INTENT_ENVELOPE_SCHEMA
            or value.get("encoding") != "gzip+base64"):
        raise ValueError("queue intent handoff is unavailable")
    expected_size = value.get("uncompressed_bytes")
    digest = value.get("sha256")
    payload = value.get("payload")
    if (type(expected_size) is not int or not 0 < expected_size <= MAX_QUEUE_INTENT_BYTES
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or not isinstance(payload, str) or len(payload) > MAX_BASE64_QUEUE_INTENT_CHARS):
        raise ValueError("queue intent handoff metadata is invalid")
    try:
        compressed = base64.b64decode(payload, validate=True)
    except (ValueError, TypeError) as error:
        raise ValueError("queue intent handoff payload is invalid") from error
    if not compressed or len(compressed) > MAX_COMPRESSED_QUEUE_INTENT_BYTES:
        raise ValueError("compressed queue intent handoff exceeds its limit")
    try:
        stream = zlib.decompressobj(16 + zlib.MAX_WBITS)
        raw = stream.decompress(compressed, MAX_QUEUE_INTENT_BYTES + 1)
        if stream.unconsumed_tail or len(raw) > MAX_QUEUE_INTENT_BYTES:
            raise ValueError("queue intent handoff exceeds its decompression limit")
        raw += stream.flush(MAX_QUEUE_INTENT_BYTES + 1 - len(raw))
    except zlib.error as error:
        raise ValueError("queue intent handoff compression is invalid") from error
    if not stream.eof or stream.unused_data:
        raise ValueError("queue intent handoff compression is not canonical")
    if len(raw) != expected_size or len(raw) > MAX_QUEUE_INTENT_BYTES:
        raise ValueError("queue intent handoff size is invalid")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("queue intent handoff digest is invalid")
    try:
        intent = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("queue intent handoff JSON is invalid") from error
    if not isinstance(intent, dict) or intent.get("schema_version") != "analysis-request-v6":
        raise ValueError("queue intent handoff is not analysis-request-v6")
    return intent


def scanner_target(claim: dict) -> dict:
    intent = claim.get("intent")
    if not isinstance(intent, dict) or intent.get("schema_version") != "analysis-request-v6":
        reject("schema_mismatch", "intent.schema_version")
    required = ("request_id", "project_id", "source_repository", "source_repository_id",
                "source_sha", "tooling_sha", "profile_digest", "profile_mode",
                "source_capabilities")
    missing = next((key for key in required if not intent.get(key)), None)
    if missing:
        reject("missing_required_field", f"intent.{missing}")
    if not isinstance(intent.get("workflow_definition"), dict):
        reject("invalid_document", "intent.workflow_definition")
    try:
        catalog = validate_scanner_catalog(intent.get("scanner_catalog"))
    except (KeyError, TypeError, ValueError) as error:
        raise QueueContractValidationError(
            "invalid_document", "intent.scanner_catalog"
        ) from error
    capabilities = intent["source_capabilities"]
    if (not isinstance(capabilities, dict)
            or capabilities.get("schema_version") != "source-capability-identity-v1"
            or capabilities.get("inventory_schema_version") != "source-capabilities-v1"
            or not re.fullmatch(r"[a-f0-9]{64}", str(capabilities.get("digest", "")))
            or not isinstance(capabilities.get("file_count"), int)
            or not 0 <= capabilities["file_count"] <= 200_000
            or not isinstance(capabilities.get("capabilities"), list)
            or capabilities["capabilities"] != sorted(set(capabilities["capabilities"]))
            or not all(isinstance(value, str) and value for value in capabilities["capabilities"])
            or not isinstance(capabilities.get("evidence"), dict)
            or set(capabilities["evidence"]) != set(capabilities["capabilities"])
            or any(not isinstance(paths, list) or paths != sorted(set(paths)) or len(paths) > 100
                   or not all(isinstance(path, str) and path for path in paths)
                   for paths in capabilities["evidence"].values())):
        reject("invalid_identity", "intent.source_capabilities")
    inventory = {"schema_version": capabilities["inventory_schema_version"],
                 "capabilities": capabilities["capabilities"],
                 "evidence": capabilities["evidence"], "file_count": capabilities["file_count"]}
    observed_digests = {
        hashlib.sha256(json.dumps(
            inventory, sort_keys=True, separators=(",", ":"), ensure_ascii=ascii_only
        ).encode()).hexdigest()
        for ascii_only in (False, True)
    }
    if capabilities["digest"] not in observed_digests:
        reject("digest_mismatch", "intent.source_capabilities.digest")
    repo_profile = intent.get("repo_profile")
    analysis_plan = intent.get("analysis_plan")
    if (not isinstance(repo_profile, dict)
            or repo_profile.get("schema_version") != "repo-profile-identity-v1"
            or repo_profile.get("profile_schema_version") != "repo-profile-v1"
            or not re.fullmatch(r"[a-f0-9]{64}", str(repo_profile.get("digest", "")))
            or not isinstance(repo_profile.get("inventory"), dict)
            or not isinstance(repo_profile.get("capabilities"), list)
            or not set(repo_profile.get("capabilities", [])) <= set(capabilities["capabilities"])
            or set(capabilities["capabilities"]) - set(repo_profile.get("capabilities", []))
               - {"target:pull-request"}
            or not isinstance(repo_profile.get("capability_evidence"), dict)
            or any(capabilities["evidence"].get(name) != paths
                   for name, paths in repo_profile["capability_evidence"].items())):
        reject("invalid_identity", "intent.repo_profile")
    profile_document = {"schema_version": repo_profile["profile_schema_version"],
                        **{key: value for key, value in repo_profile.items()
                           if key not in {"schema_version", "profile_schema_version", "digest"}}}
    if hashlib.sha256(json.dumps(profile_document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest() != repo_profile["digest"]:
        reject("digest_mismatch", "intent.repo_profile.digest")
    if (not isinstance(analysis_plan, dict)
            or analysis_plan.get("schema_version") != "analysis-plan-v1"
            or not re.fullmatch(r"[a-f0-9]{64}", str(analysis_plan.get("digest", "")))
            or analysis_plan.get("repo_profile_digest") != repo_profile["digest"]):
        reject("invalid_identity", "intent.analysis_plan")
    plan_document = {key: value for key, value in analysis_plan.items() if key != "digest"}
    if hashlib.sha256(json.dumps(plan_document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest() != analysis_plan["digest"]:
        reject("digest_mismatch", "intent.analysis_plan.digest")
    phase_2a, phase_2b = analysis_plan.get("phase_2a"), analysis_plan.get("phase_2b")
    if (not isinstance(phase_2a, dict) or not isinstance(phase_2b, dict)
            or not isinstance(phase_2a.get("lanes"), list)
            or not isinstance(phase_2b.get("lanes"), list)):
        reject("invalid_field", "intent.analysis_plan.lanes")
    lanes = [*phase_2a["lanes"], *phase_2b["lanes"]]
    if (any(not isinstance(row, dict) or not isinstance(row.get("id"), str)
            or type(row.get("selected")) is not bool for row in lanes)
            or len({row["id"] for row in lanes}) != len(lanes)):
        reject("invalid_field", "intent.analysis_plan.lanes")
    if (not isinstance(intent.get("requested_channels"), list)
            or not all(isinstance(channel, str) and channel
                       for channel in intent["requested_channels"])):
        reject("invalid_field", "intent.requested_channels")
    contracts = contract_by_channel()
    if any(
        channel in contracts and security_quarantine_reason(contracts[channel]) is not None
        for channel in intent["requested_channels"]
    ):
        reject("security_quarantine", "intent.requested_channels")
    selected = sorted(row["id"] for row in lanes if row["selected"])
    if selected != intent["requested_channels"]:
        reject("identity_mismatch", "intent.requested_channels")
    if sorted(intent["requested_channels"]) != intent["requested_channels"]:
        reject("noncanonical_field", "intent.requested_channels")
    if not set(intent["requested_channels"]) <= set(catalog["baseline_channels"] + catalog["extension_channels"]):
        reject("catalog_mismatch", "intent.requested_channels")
    policy = analysis_plan.get("policy")
    if policy is not None:
        if not isinstance(policy, dict):
            reject("invalid_document", "intent.analysis_plan.policy")
        source = policy.get("source")
        organization = policy.get("organization")
        decisions = policy.get("decisions")
        overrides = policy.get("overrides")
        unsafe_option = re.compile(r"[;&|$`<>()[\]{}!\\\x00-\x1f\x7f]")
        def valid_options(value: object) -> bool:
            if value is None:
                return True
            if not isinstance(value, dict) or not set(value) <= {"paths", "exclude_paths", "severity_threshold"}:
                return False
            for key in ("paths", "exclude_paths"):
                paths = value.get(key)
                if paths is not None and (not isinstance(paths, list) or len(paths) > 100
                        or paths != sorted(set(paths))
                        or any(not isinstance(path, str) or not path or len(path) > 512
                               or path.startswith("/") or ".." in path.split("/")
                               or unsafe_option.search(path) for path in paths)):
                    return False
            return value.get("severity_threshold") in {None, "info", "low", "medium", "high", "critical"}
        ratchet = overrides.get("pr_diff_ratchet") if isinstance(overrides, dict) else None
        valid_ratchet = (isinstance(ratchet, dict)
                         and set(ratchet) == {"enabled", "mode", "severity_threshold", "exclude_paths", "reason"}
                         and type(ratchet.get("enabled")) is bool
                         and ratchet.get("mode") in {"advisory", "enforcing"}
                         and ratchet.get("severity_threshold") in {"info", "low", "medium", "high", "critical"}
                         and isinstance(ratchet.get("exclude_paths"), list)
                         and len(ratchet["exclude_paths"]) <= 100
                         and ratchet["exclude_paths"] == sorted(set(ratchet["exclude_paths"]))
                         and all(isinstance(path, str) and path and len(path) <= 512
                                 and not path.startswith("/") and ".." not in path.split("/")
                                 and not unsafe_option.search(path) for path in ratchet["exclude_paths"])
                         and (isinstance(ratchet.get("reason"), str) and 8 <= len(ratchet["reason"]) <= 500
                              if ratchet["enabled"] else ratchet.get("reason") is None))
        if (policy.get("schema_version") != "scanner-policy-resolution-v1"
                or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(policy.get("evaluation_date", "")))
                or not isinstance(source, dict) or source.get("path") != ".code-analysis.yml"
                or source.get("state") not in {"absent", "valid"}
                or source.get("state") == "valid" and not re.fullmatch(r"[a-f0-9]{64}", str(source.get("digest", "")))
                or source.get("state") == "absent" and source.get("digest") is not None
                or not isinstance(organization, dict)
                or not isinstance(organization.get("mandatory_channels"), list)
                or organization["mandatory_channels"] != sorted(set(organization["mandatory_channels"]))
                or not isinstance(decisions, list)
                or any(not isinstance(row, dict) for row in decisions)
                or not valid_ratchet
                or len(decisions) != len(lanes)
                or sorted(row.get("channel") for row in decisions) != sorted(row["id"] for row in lanes)
                or any(not isinstance(row.get("reason"), str)
                       or type(row.get("org_locked")) is not bool
                       or not valid_options(row.get("options")) for row in decisions)):
            reject("invalid_document", "intent.analysis_plan.policy")
        locked = {row["channel"] for row in decisions if row["org_locked"]
                  and next((lane for lane in lanes if lane["id"] == row["channel"]), {}).get("status") == "READY"}
        if not locked <= set(selected):
            reject("guardrail_violation", "intent.requested_channels")
    admission = intent.get('admission')
    if admission is not None:
        from scripts.code_analysis.repository_admission import validate_admission
        try:
            admission = validate_admission(admission)
        except (KeyError, TypeError, ValueError) as error:
            raise QueueContractValidationError(
                "invalid_document", "intent.admission"
            ) from error
        expected = (admission['repository'], admission['repository_id'])
        if str(intent['project_id']) != str(admission['repository_id']):
            reject("identity_mismatch", "intent.admission.repository_id")
    else:
        expected = PROJECTS.get(str(intent["project_id"]))
    if (intent.get("execution_repository_id") != EXECUTION_REPOSITORY_ID
            or expected != (intent["source_repository"], intent["source_repository_id"])
            or not isinstance(intent.get("actor_id"), int)
            or not re.fullmatch(r"[0-9a-f-]{36}", intent.get("idempotency_key", ""))
            or not re.fullmatch(r"[0-9a-f]{40}", intent["source_sha"])
            or not re.fullmatch(r"[0-9a-f]{40}", intent["tooling_sha"])
            or not re.fullmatch(r"[0-9a-f]{64}", intent["profile_digest"])
            or intent["profile_mode"] not in {"portable", "code-analysis-dashboard", "agentic-soc"}
            or not isinstance(intent.get("requested_channels"), list)
            or not intent["requested_channels"]):
        reject("untrusted_identity", "intent")
    claimed_channels = validate_claimed_channels(
        claim.get("claimed_channels", intent["requested_channels"]),
        intent["requested_channels"],
    )
    resolved = intent.get("resolved_selection") or {}
    selection = intent.get("selection") or {}
    context = intent.get("pr_context") or {}
    if not isinstance(resolved, dict):
        reject("invalid_document", "intent.resolved_selection")
    if not isinstance(selection, dict):
        reject("invalid_document", "intent.selection")
    if not isinstance(context, dict):
        reject("invalid_document", "intent.pr_context")
    if resolved.get("kind") != "commit" or resolved.get("ref") != intent["source_sha"] or intent.get("target_sha") != intent["source_sha"]:
        reject("identity_mismatch", "intent.resolved_selection")
    if resolved.get("repository_id") != (context.get("head_repository_id") or intent["source_repository_id"]):
        reject("identity_mismatch", "intent.resolved_selection.repository_id")
    kind = selection.get("kind")
    branch = context.get("head_branch") or selection.get("ref") or intent["target_sha"]
    expected_repo_id = context.get("head_repository_id") or intent["source_repository_id"]
    expected_pr = context.get("number") if kind == "pr" else 0
    expected_identity = build_scan_identity(expected_repo_id, branch, expected_pr, intent["source_sha"])
    try:
        scan_identity = validate_scan_identity(intent.get("scan_identity"))
    except (KeyError, TypeError, ValueError) as error:
        raise QueueContractValidationError(
            "invalid_identity", "intent.scan_identity"
        ) from error
    if scan_identity != expected_identity:
        reject("identity_mismatch", "intent.scan_identity")
    analysis_key = intent.get("analysis_key")
    expected_digests = {
        "project_id": str(intent["project_id"]),
        "source_repository_id": intent["source_repository_id"],
        "target_sha": intent.get("target_sha"),
        "tooling_sha": intent["tooling_sha"],
        "scan_identity_key": scan_identity["key"],
        "workflow_definition_digest": intent.get("workflow_definition", {}).get("digest"),
        "scanner_catalog_digest": catalog["digest"],
        "repo_profile_digest": repo_profile["digest"],
        "analysis_plan_digest": analysis_plan["digest"],
        "source_capability_digest": capabilities["digest"],
        "profile_digest": intent["profile_digest"],
    }
    if admission is not None:
        expected_digests['admission_digest'] = admission['digest']
    if not isinstance(analysis_key, dict) or any(analysis_key.get(key) != value for key, value in expected_digests.items()):
        reject("digest_mismatch", "intent.analysis_key")
    row = target(intent["source_repository"], branch, intent["source_sha"],
                 pr=context.get("number") if kind == "pr" else None,
                 source_repository=resolved.get("repository"),
                 base_sha=context.get("base_sha") if kind == "pr" else None,
                 base_branch=context.get("base_branch") if kind == "pr" else None,
                 kind=kind)
    workflow_provenance = claim.get("workflow_provenance")
    queue_intent = {**intent, "scan_identity": scan_identity,
                    "workflow_provenance": workflow_provenance}
    try:
        queue_intent_envelope = encode_queue_intent(queue_intent)
    except ValueError as error:
        raise QueueContractValidationError(
            "handoff_too_large", "intent"
        ) from error
    row.update(project_id=intent["project_id"], tooling_sha=intent["tooling_sha"],
               scan_identity=scan_identity, scan_key=scan_identity["key"],
               pr_context=context if kind == "pr" else None,
               profile_digest=intent["profile_digest"], profile_mode=intent["profile_mode"],
               requested_channels=intent.get("requested_channels", []),
               execution_channels=claimed_channels,
               dispatch_id=expected_dispatch_id(intent["request_id"], claimed_channels),
               workflow_provenance=workflow_provenance,
               admission=admission,
               queue_intent_envelope=queue_intent_envelope)
    if str(intent['project_id']) in SONAR_PROJECTS:
        sonar_organization, sonar_project_key = SONAR_PROJECTS[str(intent["project_id"])]
    else:
        sonar_organization, repository_name = intent['source_repository'].split('/', 1)
        sonar_project_key = f'{sonar_organization}_{repository_name}'
    row.update(sonar_organization=sonar_organization, sonar_project_key=sonar_project_key,
               sonar_main_branch=branch if str(intent["project_id"]) in SONAR_MANAGED_MAIN_BRANCH else "",
               sonar_analysis_mode="ci_exact_revision")
    return row


def workflow_definition_status(claim: dict, root: Path, execution_sha: str) -> dict:
    raw_intent = claim.get("intent")
    intent: dict = raw_intent if isinstance(raw_intent, dict) else {}
    provenance = claim.get("workflow_provenance")
    if not isinstance(provenance, dict):
        return {"status": "unavailable", "reason": "workflow claim provenance is unavailable"}
    raw_expected = intent.get("workflow_definition")
    expected: dict = raw_expected if isinstance(raw_expected, dict) else {}
    required_match = {
        "coordinator_head_sha": execution_sha,
        "workflow_path": ".github/workflows/code-analysis-coordinator.yml",
        "approved_tooling_sha": intent.get("tooling_sha"),
        "workflow_definition_sha": expected.get("sha"),
        "workflow_definition_digest": expected.get("digest"),
        "called_workflows": expected.get("workflows"),
    }
    if any(provenance.get(key) != value for key, value in required_match.items()):
        return {**provenance, "status": "invalid", "reason": "workflow claim provenance mismatches the admitted request"}
    if type(provenance.get("workflow_run_id")) is not int or provenance["workflow_run_id"] <= 0:
        return {**provenance, "status": "unavailable", "reason": "workflow run identity is unavailable"}
    if type(provenance.get("workflow_run_attempt")) is not int or provenance["workflow_run_attempt"] <= 0:
        return {**provenance, "status": "unavailable", "reason": "workflow run attempt is unavailable"}
    status, reason, observed = runtime_status(root, expected, execution_sha)
    return {**provenance, "status": status, "reason": reason or None,
            "observed_workflow_definition_digest": observed.get("digest") if observed else None}


def expected_dispatch_id(request_id: str, channels: list[str]) -> str:
    import hashlib
    return request_id[:8] + "-" + hashlib.sha256((request_id + ":" + ",".join(channels)).encode()).hexdigest()[:16]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("claim", type=Path)
    args = parser.parse_args()
    claim = json.loads(args.claim.read_text(encoding="utf-8"))
    output = os.environ.get("GITHUB_OUTPUT")
    lease_outputs = {}
    if output:
        request_id, lease_token = claim.get("request_id"), claim.get("lease_token")
        generation = claim.get("generation")
        uuid_pattern = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
        if (not re.fullmatch(uuid_pattern, str(request_id or ""))
                or not re.fullmatch(uuid_pattern, str(lease_token or ""))
                or type(generation) is not int or generation <= 0):
            raise ValueError("queue claim does not have a valid completion lease")
        lease_outputs = {"request_id": request_id, "generation": generation, "lease_token": lease_token}
    try:
        row = scanner_target(claim)
    except QueueContractValidationError as error:
        if not output:
            raise
        # Let the normal fenced completion step terminate this invalid request.
        # No scanner job receives a target from the rejected envelope.
        write_outputs(output, {**lease_outputs, "provenance_valid": "false",
                              "provenance_status": "invalid",
                              "validation_code": error.code,
                              "validation_field": error.field, "target": "{}"})
        print(f"::error title=Queue contract rejected::code={error.code},field={error.field}")
        return
    except (AttributeError, KeyError, TypeError, ValueError):
        if not output:
            raise
        write_outputs(output, {**lease_outputs, "provenance_valid": "false",
                              "provenance_status": "invalid",
                              "validation_code": "internal_validation_error",
                              "validation_field": "request", "target": "{}"})
        print("::error title=Queue contract rejected::code=internal_validation_error,field=request")
        return
    execution_sha = os.environ.get("GITHUB_SHA", "").lower()
    if not re.fullmatch(r"[0-9a-f]{40}", execution_sha):
        raise ValueError("coordinator execution revision is unavailable")
    provenance = workflow_definition_status(claim, Path.cwd(), execution_sha)
    row["execution_sha"] = execution_sha
    row["workflow_provenance"] = provenance
    try:
        queue_intent = decode_queue_intent(row["queue_intent_envelope"])
        queue_intent["workflow_provenance"] = provenance
        row["queue_intent_envelope"] = encode_queue_intent(queue_intent)
        target_json = json.dumps(row, separators=(",", ":"))
        if len(target_json.encode("utf-8")) > MAX_COORDINATOR_TARGET_BYTES:
            raise ValueError("coordinator target exceeds the bounded workflow handoff limit")
    except ValueError:
        if not output:
            raise
        write_outputs(output, {**lease_outputs, "provenance_valid": "false",
                              "provenance_status": "invalid",
                              "validation_code": "handoff_too_large",
                              "validation_field": "target", "target": "{}"})
        print("::error title=Queue contract rejected::code=handoff_too_large,field=target")
        return
    if output:
        validation_code = "valid" if provenance["status"] == "valid" else "workflow_provenance_invalid"
        validation_field = "" if provenance["status"] == "valid" else "intent.workflow_definition"
        write_outputs(output, {**lease_outputs, "project_id": str(row["project_id"]),
                              "tooling_sha": row["tooling_sha"],
                              "scan_key": row["scan_identity"]["key"],
                              "scan_slot": row["scan_identity"]["slot_key"],
                              "provenance_valid": "true" if provenance["status"] == "valid" else "false",
                              "provenance_status": provenance["status"],
                              "validation_code": validation_code,
                              "validation_field": validation_field,
                              "profile_mode": row["profile_mode"],
                              "target": target_json})
    else:
        print(json.dumps(row, separators=(",", ":")))


def write_outputs(filename: str, values: dict) -> None:
    with open(filename, "a", encoding="utf-8") as stream:
        for name, value in values.items():
            stream.write(f"{name}={value}\n")


if __name__ == "__main__":
    main()
