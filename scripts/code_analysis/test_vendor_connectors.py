"""Fail-closed declarative vendor connector contract tests."""
from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from scripts.code_analysis import vendor_connectors as subject


class VendorConnectorTests(unittest.TestCase):
    def setUp(self):
        self.connector = json.loads(Path(
            "config/code-analysis/vendor-connectors/snyk.example.json"
        ).read_text(encoding="utf-8"))

    def test_example_is_strict_pinned_and_non_exportable(self):
        validated = subject.validate(self.connector)
        self.assertIn("@sha256:", validated["runtime"]["image"])
        self.assertFalse(validated["credential"]["browser_exportable"])
        self.assertFalse(validated["credential"]["source_job_access"])
        self.assertEqual(validated["credential"]["vault_slot"], validated["connector_id"])

    def test_arbitrary_commands_mutable_images_and_cross_slot_keys_are_rejected(self):
        mutations = [
            lambda row: row.update(command="vendor scan --all"),
            lambda row: row["runtime"].update(image="docker.io/vendor/latest"),
            lambda row: row["credential"].update(vault_slot="shared-vendor-key"),
            lambda row: row["credential"].update(source_job_access=True),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                candidate = copy.deepcopy(self.connector)
                mutate(candidate)
                with self.assertRaises(ValueError):
                    subject.validate(candidate)

    def test_unallowlisted_or_insecure_cli_egress_fails_closed(self):
        candidate = copy.deepcopy(self.connector)
        candidate["egress"]["hosts"] = ["attacker.example"]
        with self.assertRaisesRegex(ValueError, "outside the reviewed egress allowlist"):
            subject.validate(candidate)
        candidate = copy.deepcopy(self.connector)
        candidate["runtime"] = {
            "kind": "cli", "package": "vendor", "version": "1.2.3",
            "download_url": "http://api.snyk.io/vendor.exe", "sha256": "b" * 64,
        }
        with self.assertRaisesRegex(ValueError, "credential-free HTTPS"):
            subject.validate(candidate)

    def test_repo_profile_applicability_is_exact_and_auditable(self):
        matched = {"capabilities": ["artifact:dependency-manifest", "language:python"]}
        missing = {"capabilities": ["language:python"]}
        self.assertEqual(subject.applicable(self.connector, matched)[0], True)
        applicable, reason = subject.applicable(self.connector, missing)
        self.assertFalse(applicable)
        self.assertIn("artifact:dependency-manifest", reason)


if __name__ == "__main__":
    unittest.main()
