import json
import tempfile
import unittest
from pathlib import Path

from scripts.code_analysis.portfolio_audit import (
    ATTRIBUTIONS,
    AUDIT_JSON,
    AUDIT_MD,
    build,
    render,
    valid_upstream_url,
)


class PortfolioAuditTests(unittest.TestCase):
    def test_upstream_url_rejects_credentials_and_non_https_schemes(self):
        self.assertTrue(valid_upstream_url("https://example.com/tool"))
        self.assertFalse(valid_upstream_url("https://user:secret@example.com/tool"))
        self.assertFalse(valid_upstream_url("http://example.com/tool"))
        self.assertFalse(valid_upstream_url("https:///missing-host"))
        self.assertFalse(valid_upstream_url("https://example.com:99999/tool"))
        self.assertFalse(valid_upstream_url("https://exa mple.com/tool"))
        self.assertFalse(valid_upstream_url("https://[::1/tool"))
        self.assertFalse(valid_upstream_url("https://evil.com\\.good.com/tool"))
        self.assertFalse(valid_upstream_url("https://example.com:/tool"))
        self.assertFalse(valid_upstream_url("https://example.com/\x00tool"))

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
            "usage_tier": {"free_oss", "copyleft", "public_oss_only", "commercial_or_byok"},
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

    def test_reviewed_wave_c_setup_corrections_do_not_regress(self):
        audit, _, _ = build()
        rows = {row["tool_id"]: row for row in audit["tools"]}
        expected = {
            "brakeman": "repo_config_required", "cdxgen": "repo_config_required",
            "find-security-bugs": "repo_config_required", "guarddog": "external_service_required",
            "infer": "repo_config_required", "mcp-scan": "repo_config_required",
            "megalinter": "repo_config_required", "modelaudit": "repo_config_required",
            "octoscan": "auth_or_byok_required", "owasp-dependency-check": "external_service_required",
            "packj": "external_service_required", "pyre": "repo_config_required",
            "pysa": "repo_config_required", "qlty-cli": "repo_config_required",
            "spotbugs": "repo_config_required", "super-linter": "repo_config_required",
        }
        self.assertEqual({tool: rows[tool]["setup_mode"] for tool in expected}, expected)


if __name__ == "__main__":
    unittest.main()
