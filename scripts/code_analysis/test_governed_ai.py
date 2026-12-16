import ast
import copy
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from scripts.code_analysis.ai_egress import AIEgressGuard, EgressBlockedError
from scripts.code_analysis.adapters.governed_ai_reviewer import (
    _candidate_paths,
    _fetch_windows,
    completion_status,
)
from scripts.code_analysis.governed_ai import (
    CONTROL_PLANE_TIMEOUT_SECONDS,
    PROMPT,
    PROMPT_HASH,
    PROMPT_VERSION,
    execute_governed_review,
)


def context() -> dict:
    return {
        "schema_version": "agent-context-v1", "request_id": "scan-123", "repo_id": 42,
        "repository": "owner/repository", "branch_name": "feature/pilot", "pr_number": 7,
        "head_sha": "a" * 40, "agent_id": "security-reviewer", "task": "architecture_review",
        "findings": [], "code_windows": [{"file_path": "src/app.py", "start_line": 1,
            "end_line": 2, "content": "def handle(value):\n    return value"}],
        "logs": [{"source": "repo-profiler", "message": "Python repository"}],
    }


def finding() -> dict:
    return {"rule_id": "ai.review-input", "category": "SECURITY", "severity": "MEDIUM",
        "confidence": 0.8, "file_path": "src/app.py", "start_line": 1, "end_line": 2,
        "title": "Review input validation", "evidence": "The bounded context accepts a value.",
        "remediation": "Validate the value against an explicit schema.", "provenance": "ai_agent"}


class FakeGovernance:
    def __init__(self, outputs=None, denied=False):
        self.outputs = list(outputs or [{"schema_version": "ai-finding-batch-v1", "findings": [finding()]}])
        self.denied = denied
        self.calls = []

    def reserve(self, body):
        self.calls.append(("reserve", copy.deepcopy(body)))
        if self.denied:
            return {"status": "denied", "denial_reason": "scanner_scan_cost_cap",
                    "estimated_usd": "0.010000000", "pricing_revision": "test"}
        return {"status": "reserved", "estimated_usd": "0.010000000", "pricing_revision": "test"}

    def invoke(self, body):
        self.calls.append(("invoke", copy.deepcopy(body)))
        output = self.outputs.pop(0) if self.outputs else {"bad": True}
        return {"schema_version": "ai-pilot-provider-response-v1", "prompt_hash": PROMPT_HASH,
                "output": output, "usage": {"prompt_tokens": 25, "completion_tokens": 10}}

    def settle(self, body):
        self.calls.append(("settle", copy.deepcopy(body)))
        return {"status": "settled", "actual_usd": "0.000055000", "pricing_revision": "test"}

    def release(self, body):
        self.calls.append(("release", copy.deepcopy(body)))
        return {"status": "released"}


class UncertainGovernance(FakeGovernance):
    def invoke(self, body):
        from scripts.code_analysis.governed_ai import GovernanceError
        self.calls.append(("invoke", copy.deepcopy(body)))
        raise GovernanceError("provider_usage_uncertain", 502)


class ReleaseFailsGovernance(FakeGovernance):
    def release(self, body):
        from scripts.code_analysis.governed_ai import GovernanceError
        self.calls.append(("release", copy.deepcopy(body)))
        raise GovernanceError("ai_control_plane_unavailable")


class ReserveFailsGovernance(FakeGovernance):
    def reserve(self, body):
        from scripts.code_analysis.governed_ai import GovernanceError
        self.calls.append(("reserve", copy.deepcopy(body)))
        raise GovernanceError("unauthorized", 401)


class BlocksAfterReservation(AIEgressGuard):
    def __init__(self):
        super().__init__()
        self.serializations = 0

    def serialize(self, decision):
        self.serializations += 1
        if self.serializations == 2:
            raise EgressBlockedError("late_policy_block")
        return super().serialize(decision)


class GovernedAIPilotTests(unittest.TestCase):
    def test_only_completed_provider_review_becomes_complete_advisory_evidence(self):
        self.assertEqual(completion_status("succeeded", False), "COMPLETED_OPTIONAL")
        for status in ("redacted", "budget_denied"):
            self.assertEqual(completion_status(status, False), "NOT_AVAILABLE")
        self.assertEqual(completion_status("quarantined", False), "OPERATIONAL_FAILURE")
        self.assertEqual(completion_status("succeeded", True), "POLICY_FINDINGS")
        self.assertEqual(completion_status("provider_failed", False), "OPERATIONAL_FAILURE")

    def test_worker_and_adapter_share_the_versioned_prompt_identity(self):
        worker_source = (
            Path(__file__).resolve().parents[2] / "analysis-launcher" / "ai-governance.mjs"
        ).read_text(encoding="utf-8")
        prompt = re.search(r"^const PILOT_PROMPT = (?P<literal>'.*');$", worker_source, re.MULTILINE)
        version = re.search(
            r"^const PILOT_PROMPT_VERSION = (?P<literal>'.*');$", worker_source, re.MULTILINE
        )
        provider_timeout = re.search(
            r"^const PILOT_PROVIDER_TIMEOUT_MS = (?P<literal>[0-9_]+);$",
            worker_source,
            re.MULTILINE,
        )
        assert prompt is not None
        assert version is not None
        assert provider_timeout is not None
        self.assertEqual(ast.literal_eval(prompt.group("literal")), PROMPT)
        self.assertEqual(ast.literal_eval(version.group("literal")), PROMPT_VERSION)
        timeout_ms = int(provider_timeout.group("literal").replace("_", ""))
        self.assertGreater(CONTROL_PLANE_TIMEOUT_SECONDS, timeout_ms / 1000)

    def test_normal_mock_provider_run_enforces_order_and_settles_usage(self):
        governance = FakeGovernance()
        outcome = execute_governed_review(context(), governance, tenant_id="tenant-1",
                                          reservation_id="11111111-1111-4111-8111-111111111111")
        self.assertEqual(outcome.status, "succeeded")
        self.assertEqual(len(outcome.findings), 1)
        self.assertTrue(outcome.findings[0]["finding_id"].startswith("ai-finding-v1:"))
        self.assertEqual([name for name, _ in governance.calls], ["reserve", "invoke", "settle"])
        self.assertEqual(outcome.telemetry["prompt_tokens"], 25)
        self.assertNotIn("credential", str(outcome.telemetry).lower())

    def test_reviewed_model_is_bound_through_reservation_invocation_and_fingerprint(self):
        governance = FakeGovernance()
        outcome = execute_governed_review(
            context(), governance, tenant_id="tenant-1", model_id="gpt-6-luna",
        )
        self.assertEqual(outcome.status, "succeeded")
        self.assertEqual(outcome.telemetry["model"], "gpt-6-luna")
        self.assertEqual(governance.calls[0][1]["model"], "gpt-6-luna")
        self.assertEqual(governance.calls[1][1]["model"], "gpt-6-luna")

    def test_invalid_model_identifier_is_rejected_before_governance_or_egress(self):
        governance = FakeGovernance()
        with self.assertRaisesRegex(ValueError, "model_id is invalid"):
            execute_governed_review(
                context(), governance, tenant_id="tenant-1", model_id="bad model",
            )
        self.assertEqual(governance.calls, [])

    def test_malformed_outputs_retry_once_quarantine_and_settle_billable_usage(self):
        governance = FakeGovernance(outputs=[{"bad": True}, {"still": "bad"}])
        outcome = execute_governed_review(context(), governance, tenant_id="tenant-1")
        self.assertEqual(outcome.status, "quarantined")
        self.assertEqual([name for name, _ in governance.calls], ["reserve", "invoke", "invoke", "settle"])
        self.assertEqual(outcome.telemetry["attempts"], 2)
        self.assertEqual(outcome.telemetry["finding_status"], "quarantined")
        self.assertNotIn("bad", str(outcome.quarantine))

    def test_findings_outside_supplied_code_windows_are_quarantined(self):
        outside_path = {**finding(), "file_path": "src/unseen.py"}
        outside_lines = {**finding(), "start_line": 3, "end_line": 3}
        for row in (outside_path, outside_lines):
            response = {"schema_version": "ai-finding-batch-v1", "findings": [row]}
            governance = FakeGovernance(outputs=[response, response])
            outcome = execute_governed_review(context(), governance, tenant_id="tenant-1")
            self.assertEqual(outcome.status, "quarantined")
            assert outcome.quarantine is not None
            self.assertEqual(outcome.quarantine["attempts"][0]["errors"][0]["code"],
                             "fingerprint_input_invalid")

    def test_reviewer_prioritizes_source_paths_and_accumulates_bounded_windows(self):
        profile = {
            "schema_version": "agent-context-v1",
            "source": {"full_name": "owner/repository"},
            "source_paths": ["src/app.py", "web/app.ts"],
            "package_managers": [{"manifests": ["pyproject.toml"], "lockfiles": []}],
            "frameworks": [], "infrastructure": {}, "ci": [], "tooling": [],
        }
        paths = _candidate_paths(profile)
        self.assertEqual(paths[:3], ["src/app.py", "web/app.ts", "pyproject.toml"])
        self.assertNotIn("owner/repository", paths)

        class RawResponse:
            status = 200

            def __init__(self, payload: bytes):
                self.payload = payload

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self, size: int) -> bytes:
                return self.payload[:size]

        candidates = [f"src/module_{index}.py" for index in range(6)]
        responses = [RawResponse((f"value_{index} = True\n" * 1000).encode()) for index in range(6)]
        with patch("scripts.code_analysis.adapters.governed_ai_reviewer.urllib.request.urlopen",
                   side_effect=responses) as fetch:
            windows = _fetch_windows("owner/repository", "a" * 40, candidates)
        self.assertEqual([row["file_path"] for row in windows], candidates[:4])
        self.assertEqual(fetch.call_count, 4)
        self.assertTrue(all(len(row["content"].encode()) <= 12_000 for row in windows))

    def test_dlp_block_after_reservation_releases_and_never_calls_provider(self):
        governance = FakeGovernance()
        outcome = execute_governed_review(context(), governance, tenant_id="tenant-1",
                                          guard=BlocksAfterReservation())
        self.assertEqual(outcome.status, "redacted")
        self.assertEqual([name for name, _ in governance.calls], ["reserve", "release"])
        self.assertEqual(outcome.telemetry["provider_status"], "not_called")
        self.assertEqual(outcome.telemetry["budget_status"], "released")

    def test_budget_exhaustion_fails_closed_without_provider_call(self):
        governance = FakeGovernance(denied=True)
        outcome = execute_governed_review(context(), governance, tenant_id="tenant-1")
        self.assertEqual(outcome.status, "budget_denied")
        self.assertEqual([name for name, _ in governance.calls], ["reserve"])
        self.assertEqual(outcome.telemetry["denial_reason"], "scanner_scan_cost_cap")

    def test_uncertain_provider_usage_consumes_reserved_attempt_budget(self):
        governance = UncertainGovernance()
        outcome = execute_governed_review(context(), governance, tenant_id="tenant-1")
        self.assertEqual(outcome.status, "quarantined")
        self.assertEqual([name for name, _ in governance.calls], ["reserve", "invoke", "invoke", "settle"])
        settlement = governance.calls[-1][1]
        self.assertGreater(settlement["prompt_tokens"], 0)
        self.assertEqual(settlement["completion_tokens"], 2048)

    def test_failed_release_is_not_reported_as_released(self):
        governance = ReleaseFailsGovernance()
        outcome = execute_governed_review(context(), governance, tenant_id="tenant-1",
                                          guard=BlocksAfterReservation())
        self.assertEqual(outcome.status, "redacted")
        self.assertEqual(outcome.telemetry["budget_status"], "release_failed")
        self.assertEqual(outcome.telemetry["release_status"], "release_failed")

    def test_control_plane_rejection_is_quarantined_without_provider_call(self):
        governance = ReserveFailsGovernance()
        outcome = execute_governed_review(context(), governance, tenant_id="tenant-1")
        self.assertEqual(outcome.status, "quarantined")
        self.assertEqual([name for name, _ in governance.calls], ["reserve"])
        self.assertEqual(outcome.telemetry["provider_status"], "not_called")


if __name__ == "__main__":
    unittest.main()
