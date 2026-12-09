import json
import tempfile
import unittest
from pathlib import Path

from scripts.code_analysis.portfolio_audit import ATTRIBUTIONS, AUDIT_JSON, AUDIT_MD, build, render


class PortfolioAuditTests(unittest.TestCase):
    def test_every_inventory_entry_has_crediting_and_gap_status(self):
        audit, attributions, markdown = build()
        self.assertEqual(audit["summary"]["tools"], 158)
        self.assertEqual(audit["summary"]["tools"], len(audit["tools"]))
        self.assertEqual(len(attributions["tools"]), 206)
        self.assertIn("# Portfolio Gap Audit", markdown)
        self.assertIn("## Deterministic Scanners", markdown)
        self.assertIn("## Agentic AI Scanners", markdown)
        expected_categories = {
            "engine_type": {"deterministic", "agentic_ai", "hybrid"},
            "setup_mode": {"zero_config_direct", "repo_config_required", "auth_or_byok_required", "external_service_required"},
            "target_domain": {"security_sast", "security_secrets", "security_sca_sbom", "security_iac",
                              "code_quality", "licensing_compliance", "accessibility", "performance",
                              "architecture_review"},
            "project_scope": {"universal_any_repo", "language_specific", "framework_or_iac_specific"},
        }
        self.assertEqual(set(audit["summary"]["categories"]), set(expected_categories))
        for row in audit["tools"]:
            self.assertIn(row["implementation_status"], {"Implemented", "Partially Wired", "Pending"})
            self.assertTrue(row["license_spdx"])
            self.assertTrue(row["upstream_url"].startswith("https://"))
            self.assertTrue(row["attribution_notice"])
            for field, values in expected_categories.items():
                self.assertIn(row[field], values)
            self.assertEqual(row["project_scope_targets"], sorted(set(row["project_scope_targets"])))
            self.assertEqual(row["project_scope"] == "universal_any_repo",
                             row["project_scope_targets"] == [])

    def test_generated_artifacts_are_current(self):
        render(check=True)
        audit = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
        self.assertEqual(audit["schema_version"], "portfolio-gap-audit-v1")
        self.assertTrue(ATTRIBUTIONS.exists())
        self.assertTrue(AUDIT_MD.exists())


if __name__ == "__main__":
    unittest.main()
