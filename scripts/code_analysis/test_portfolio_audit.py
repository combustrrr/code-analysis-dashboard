import json
import tempfile
import unittest
from pathlib import Path

from scripts.code_analysis.portfolio_audit import ATTRIBUTIONS, AUDIT_JSON, AUDIT_MD, build, render


class PortfolioAuditTests(unittest.TestCase):
    def test_every_inventory_entry_has_crediting_and_gap_status(self):
        audit, attributions, markdown = build()
        self.assertGreaterEqual(audit["summary"]["tools"], 180)
        self.assertEqual(audit["summary"]["tools"], len(audit["tools"]))
        self.assertEqual(len(attributions["tools"]), len(audit["tools"]))
        self.assertIn("# Portfolio Gap Audit", markdown)
        for row in audit["tools"]:
            self.assertIn(row["implementation_status"], {"Implemented", "Partially Wired", "Pending"})
            self.assertTrue(row["license_spdx"])
            self.assertTrue(row["upstream_url"].startswith("https://"))
            self.assertTrue(row["attribution_notice"])

    def test_generated_artifacts_are_current(self):
        render(check=True)
        audit = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
        self.assertEqual(audit["schema_version"], "portfolio-gap-audit-v1")
        self.assertTrue(ATTRIBUTIONS.exists())
        self.assertTrue(AUDIT_MD.exists())


if __name__ == "__main__":
    unittest.main()
