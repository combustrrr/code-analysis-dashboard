import copy
import json
from pathlib import Path
import unittest

from scripts.code_analysis.governed_ai_candidates import (
    ASSESSMENTS,
    CATALOG,
    admission_decision,
    load,
    validate,
)


class GovernedAICandidateTests(unittest.TestCase):
    def setUp(self):
        self.document = load(ASSESSMENTS)
        self.catalog = load(CATALOG)
        self.required = set(self.document["policy"]["required_controls"])

    def test_wave_b1_candidates_are_explicitly_fail_closed(self):
        validate(self.document, self.catalog)
        self.assertEqual(
            {row["scanner_id"] for row in self.document["candidates"]},
            {"aider", "continue-cli", "gemini-cli", "goose"},
        )
        self.assertTrue(all(row["decision"] == "fail_closed_excluded" for row in self.document["candidates"]))

    def test_missing_control_cannot_be_relabelled_broker_ready(self):
        document = copy.deepcopy(self.document)
        row = document["candidates"][0]
        row["decision"] = "broker_ready"
        with self.assertRaisesRegex(ValueError, "admission decision"):
            validate(document, self.catalog)

    def test_even_all_controls_require_an_active_bounded_producer(self):
        document = copy.deepcopy(self.document)
        row = document["candidates"][0]
        row["controls"] = dict.fromkeys(self.required, True)
        row["decision"] = admission_decision(row, self.required)
        with self.assertRaisesRegex(ValueError, "requires an active producer channel"):
            validate(document, self.catalog)

    def test_cross_scanner_slot_alias_is_rejected(self):
        document = copy.deepcopy(self.document)
        document["candidates"][1]["scanner_id"] = document["candidates"][0]["scanner_id"]
        with self.assertRaisesRegex(ValueError, "exact Wave B1 identities"):
            validate(document, self.catalog)

    def test_untrusted_repository_agent_configuration_does_not_change_admission(self):
        fixture = json.loads((Path(__file__).resolve().parents[2] / "tests/fixtures/governed_ai_candidates/untrusted-repo-config.json").read_text(encoding="utf-8"))
        self.assertEqual(fixture["schema_version"], "governed-ai-adversarial-fixture-v1")
        self.assertTrue(all(value for value in fixture["repository_agent_configuration"].values()))
        validated = validate(self.document, self.catalog)
        self.assertTrue(all(row["decision"] == "fail_closed_excluded" for row in validated["candidates"]))


if __name__ == "__main__":
    unittest.main()
