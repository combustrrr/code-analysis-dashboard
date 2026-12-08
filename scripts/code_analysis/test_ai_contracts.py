import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.code_analysis.ai_contracts import (
    BATCH_SCHEMA_VERSION,
    AIFindingGate,
    FingerprintInput,
    finding_fingerprint,
)

PROMPT_HASH = hashlib.sha256(b"review prompt v1").hexdigest()


def valid_finding() -> dict:
    return {
        "rule_id": "agent.unsafe-deserialization",
        "category": "SECURITY",
        "severity": "HIGH",
        "confidence": 0.91,
        "file_path": "src/handler.py",
        "start_line": 10,
        "end_line": 13,
        "title": "Untrusted input reaches a deserializer",
        "evidence": "The request body flows into the deserializer.",
        "remediation": "Use a constrained parser and validate the input schema.",
        "provenance": "ai_agent",
    }


def batch(*rows: dict) -> dict:
    return {"schema_version": BATCH_SCHEMA_VERSION, "findings": list(rows)}


class AIFindingSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.gate = AIFindingGate()

    def test_exact_finding_contract_is_accepted(self):
        rows, errors, _ = self.gate.validate_response(batch(valid_finding()))
        self.assertEqual(errors, [])
        self.assertEqual(rows, [valid_finding()])

    def test_missing_extra_and_invalid_fields_are_rejected(self):
        cases = []
        missing = valid_finding()
        missing.pop("remediation")
        cases.append(missing)
        extra = valid_finding()
        extra["provider_note"] = "not allowed"
        cases.append(extra)
        invalid = valid_finding()
        invalid["provenance"] = "provider"
        cases.append(invalid)
        invalid_range = valid_finding()
        invalid_range["end_line"] = 2
        cases.append(invalid_range)
        for row in cases:
            with self.subTest(row=row):
                accepted, errors, _ = self.gate.validate_response(batch(row))
                self.assertEqual(accepted, [])
                self.assertTrue(errors)

    def test_duplicate_json_keys_and_non_json_numbers_are_rejected(self):
        duplicate = '{"schema_version":"ai-finding-batch-v1","findings":[],"findings":[]}'
        _, duplicate_errors, _ = self.gate.validate_response(duplicate)
        self.assertEqual(duplicate_errors[0]["code"], "duplicate_json_key")
        row = valid_finding()
        row["confidence"] = float("nan")
        _, number_errors, _ = self.gate.validate_response(batch(row))
        self.assertEqual(number_errors[0]["code"], "response_not_json")

    def test_single_retry_accepts_second_valid_response(self):
        attempts = []

        def producer(attempt, previous_codes):
            attempts.append((attempt, previous_codes))
            if attempt == 1:
                return {"schema_version": BATCH_SCHEMA_VERSION, "findings": []}
            return batch(valid_finding())

        result = self.gate.run(
            producer,
            agent_id="security-reviewer",
            model_id="fixture-model-v1",
            prompt_hash=PROMPT_HASH,
            code_window_for=lambda _: "dangerous(request.body)\n",
        )
        self.assertEqual(result.status, "accepted")
        self.assertEqual(result.attempts, 2)
        self.assertEqual(len(result.findings), 1)
        self.assertTrue(result.findings[0]["finding_id"].startswith("ai-finding-v1:"))
        self.assertIn("finding_count_invalid", attempts[1][1])

    def test_valid_model_output_is_dlp_sanitized_before_ui_handoff(self):
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        row = valid_finding()
        row["evidence"] = "The provider echoed token=" + token
        row["remediation"] = "Contact owner@example.invalid after rotating " + token
        result = self.gate.run(
            lambda *_: batch(row),
            agent_id="security-reviewer",
            model_id="fixture-model-v1",
            prompt_hash=PROMPT_HASH,
            code_window_for=lambda _: "dangerous(request.body)",
        )
        retained = json.dumps(result.findings)
        self.assertEqual(result.status, "accepted")
        self.assertNotIn(token, retained)
        self.assertNotIn("owner@example.invalid", retained)
        self.assertIn("[REDACTED]", retained)

    def test_redaction_expansion_is_revalidated_and_quarantined(self):
        row = valid_finding()
        row["title"] = "x" * 189 + " password=a"
        self.assertEqual(len(row["title"]), 200)

        result = self.gate.run(
            lambda *_: batch(copy.deepcopy(row)),
            agent_id="security-reviewer",
            model_id="fixture-model-v1",
            prompt_hash=PROMPT_HASH,
            code_window_for=lambda _: "dangerous(request.body)",
        )

        self.assertEqual(result.status, "quarantined")
        codes = {item["code"] for attempt in (result.quarantine or {})["attempts"]
                 for item in attempt["errors"]}
        self.assertEqual(codes, {"sanitized_schema_maxLength"})

    def test_sensitive_or_invalid_gate_metadata_is_rejected_before_producer(self):
        producer_called = False

        def producer(*_):
            nonlocal producer_called
            producer_called = True
            return batch(valid_finding())

        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        with self.assertRaisesRegex(ValueError, "model identity"):
            self.gate.run(
                producer,
                agent_id="security-reviewer",
                model_id="model-" + token,
                prompt_hash=PROMPT_HASH,
                code_window_for=lambda _: "unused",
            )
        self.assertFalse(producer_called)

    def test_sensitive_finding_identity_is_quarantined_without_leakage(self):
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        row = valid_finding()
        row["file_path"] = "src/" + token + ".py"
        result = self.gate.run(
            lambda *_: batch(row),
            agent_id="security-reviewer",
            model_id="fixture-model-v1",
            prompt_hash=PROMPT_HASH,
            code_window_for=lambda _: "unused",
        )
        self.assertEqual(result.status, "quarantined")
        self.assertNotIn(token, json.dumps(result.quarantine))
        codes = {item["code"] for attempt in (result.quarantine or {})["attempts"]
                 for item in attempt["errors"]}
        self.assertIn("sensitive_finding_identity", codes)

    def test_two_invalid_responses_are_quarantined_without_payload_content(self):
        secret = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        with tempfile.TemporaryDirectory() as directory:
            quarantine = Path(directory) / "quarantine.json"
            outcome = self.gate.run(
                lambda *_: {"schema_version": BATCH_SCHEMA_VERSION,
                            "findings": [{"unexpected": secret}]},
                agent_id="security-reviewer",
                model_id="fixture-model-v1",
                prompt_hash=PROMPT_HASH,
                code_window_for=lambda _: "unused",
                quarantine_path=quarantine,
            )
            retained = quarantine.read_text(encoding="utf-8")
        self.assertEqual(outcome.status, "quarantined")
        self.assertEqual(outcome.attempts, 2)
        self.assertEqual(outcome.findings, ())
        self.assertNotIn(secret, retained)
        self.assertNotIn("unexpected", retained)
        self.assertEqual(json.loads(retained)["status"], "quarantined")

    def test_lone_surrogate_is_retried_then_quarantined(self):
        row = valid_finding()
        row["title"] = "invalid-\ud800-title"
        encoded_response = json.dumps(batch(row))
        outcome = self.gate.run(
            lambda *_: encoded_response,
            agent_id="security-reviewer",
            model_id="fixture-model-v1",
            prompt_hash=PROMPT_HASH,
            code_window_for=lambda _: "unused",
        )
        self.assertEqual(outcome.status, "quarantined")
        codes = {item["code"] for attempt in (outcome.quarantine or {})["attempts"]
                 for item in attempt["errors"]}
        self.assertEqual(codes, {"response_invalid_unicode"})

    def test_deep_json_nesting_is_retried_then_quarantined(self):
        nested_response = "[" * 1100 + "0" + "]" * 1100
        outcome = self.gate.run(
            lambda *_: nested_response,
            agent_id="security-reviewer",
            model_id="fixture-model-v1",
            prompt_hash=PROMPT_HASH,
            code_window_for=lambda _: "unused",
        )
        self.assertEqual(outcome.status, "quarantined")
        codes = {item["code"] for attempt in (outcome.quarantine or {})["attempts"]
                 for item in attempt["errors"]}
        self.assertEqual(codes, {"response_nesting_invalid"})

    def test_response_limit_and_duplicate_fingerprint_fail_closed(self):
        small_gate = AIFindingGate(max_response_bytes=32)
        _, errors, _ = small_gate.validate_response(batch(valid_finding()))
        self.assertEqual(errors[0]["code"], "response_too_large")
        result = self.gate.run(
            lambda *_: batch(valid_finding(), valid_finding()),
            agent_id="security-reviewer",
            model_id="fixture-model-v1",
            prompt_hash=PROMPT_HASH,
            code_window_for=lambda _: "same code",
        )
        self.assertEqual(result.status, "quarantined")
        self.assertIsNotNone(result.quarantine)
        quarantine = result.quarantine or {}
        codes = {item["code"] for attempt in quarantine["attempts"]
                 for item in attempt["errors"]}
        self.assertIn("duplicate_fingerprint", codes)


class FindingFingerprintTests(unittest.TestCase):
    def identity(self) -> FingerprintInput:
        return FingerprintInput(
            agent_id="security-reviewer",
            rule_id="agent.unsafe-deserialization",
            file_path="./src\\handler.py",
            code_window="\nname = 'Cafe\u0301'  \r\nrun(name)\r\n",
            model_id="fixture-model-v1",
            prompt_hash=PROMPT_HASH,
        )

    def test_fingerprint_is_stable_across_platform_normalization(self):
        first = self.identity()
        equivalent = FingerprintInput(
            agent_id=first.agent_id,
            rule_id=first.rule_id,
            file_path="src/handler.py",
            code_window="name = 'Caf\u00e9'\nrun(name)",
            model_id=first.model_id,
            prompt_hash=first.prompt_hash,
        )
        self.assertEqual(finding_fingerprint(first), finding_fingerprint(equivalent))

    def test_each_canonical_identity_dimension_causes_drift(self):
        original = self.identity()
        baseline = finding_fingerprint(original)
        changes = {
            "agent_id": "architecture-reviewer",
            "rule_id": "agent.other-rule",
            "file_path": "src/other.py",
            "code_window": "different()",
            "model_id": "fixture-model-v2",
            "prompt_hash": hashlib.sha256(b"review prompt v2").hexdigest(),
        }
        for field, value in changes.items():
            values = copy.copy(original.__dict__)
            values[field] = value
            with self.subTest(field=field):
                self.assertNotEqual(baseline, finding_fingerprint(FingerprintInput(**values)))


if __name__ == "__main__":
    unittest.main()
