import json
import unittest
from datetime import UTC, datetime
from pathlib import Path

from scripts.code_analysis.monitoring import EvidenceError, effective_triage

ROOT = Path(__file__).resolve().parents[2]


class TriageRegistryTests(unittest.TestCase):
    def test_checked_in_decisions_are_current_and_auditable(self):
        registry = json.loads((ROOT / "config/code-analysis/triage-registry.json").read_text())
        decisions = registry["decisions"]

        self.assertEqual(len(decisions), 54)
        effective = effective_triage(registry, datetime(2026, 11, 2, tzinfo=UTC))
        self.assertEqual(len(effective), len(decisions))
        self.assertEqual({row["effective_status"] for row in effective.values()}, {"FALSE_POSITIVE"})

    def test_duplicate_decisions_fail_closed(self):
        decision = {"stable_id": "sid-v1:test", "status": "UNREVIEWED"}
        with self.assertRaisesRegex(EvidenceError, "duplicate"):
            effective_triage({"decisions": [decision, decision]})

    def test_review_decision_is_not_applied_retroactively(self):
        decision = {
            "stable_id": "sid-v1:test", "status": "FALSE_POSITIVE",
            "reviewed_by": "security-lead:1", "reviewed_at": "2026-11-02T00:00:00Z",
            "rationale": "Reviewed after the historical scan completed.",
        }
        effective = effective_triage(
            {"decisions": [decision]}, datetime(2026, 11, 1, tzinfo=UTC),
        )
        self.assertEqual(effective["sid-v1:test"]["effective_status"], "UNREVIEWED")

    def test_noncanonical_review_timestamp_is_visible_but_never_projected(self):
        decision = {
            "stable_id": "sid-v1:test", "status": "FALSE_POSITIVE",
            "reviewed_by": "security-lead:1", "reviewed_at": "20261101T165702Z",
            "rationale": "Noncanonical timestamp fixture.",
        }
        effective = effective_triage(
            {"decisions": [decision]}, datetime(2026, 11, 2, tzinfo=UTC),
        )
        self.assertEqual(effective["sid-v1:test"]["effective_status"], "UNREVIEWED")
        self.assertEqual(effective["sid-v1:test"]["projection_error"], "invalid_reviewed_at")

    def test_accepted_risk_expiry_must_follow_the_review(self):
        decision = {
            "stable_id": "sid-v1:test", "status": "ACCEPTED_RISK",
            "reviewed_by": "security-lead:1", "reviewed_at": "2026-11-02T00:00:00Z",
            "expires_at": "2026-11-01T00:00:00Z", "rationale": "Invalid ordering fixture.",
        }
        effective = effective_triage(
            {"decisions": [decision]}, datetime(2026, 11, 3, tzinfo=UTC),
        )
        self.assertEqual(effective["sid-v1:test"]["effective_status"], "UNREVIEWED")
        self.assertEqual(effective["sid-v1:test"]["projection_error"],
                         "expiry_not_after_review")


if __name__ == "__main__":
    unittest.main()
