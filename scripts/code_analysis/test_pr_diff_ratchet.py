import json
import unittest
from unittest.mock import patch

from scripts.code_analysis.pr_diff_ratchet import RatchetEvidenceError, build_ratchet, exit_code
from scripts.code_analysis.repository_service import publish_pr_diff_feedback


def identity():
    return {
        "repo_id": 1360051890, "repository": "combustrrr/code-analysis-dashboard",
        "branch_name": "feature/ratchet", "pr_number": 490, "head_sha": "a" * 40,
        "base_sha": "b" * 40, "scan_key": "c" * 64, "tooling_sha": "d" * 40,
        "workflow_run_id": 123, "workflow_run_attempt": 1,
    }


def finding(key, severity="HIGH", path="src/app.py", line=3):
    return {"id": "sid-v1:" + key * 64, "severity": severity, "file": path, "line": line,
            "rule_id": "RULE-1", "message": "Fixture finding"}


class PrDiffRatchetTests(unittest.TestCase):
    def test_classifies_exact_fingerprints_and_emits_only_net_new_sarif(self):
        existing, new, fixed = finding("1"), finding("2", "CRITICAL"), finding("3", "LOW")
        document, sarif = build_ratchet(current_findings=[existing, new],
                                         baseline_findings=[existing, fixed], identity=identity(),
                                         baseline_scan_key="e" * 64)
        self.assertEqual(document["summary"], {
            "net_new": 1, "fixed": 1, "existing_baseline": 1, "blocking": 1,
            "by_severity": {
                "net_new": {"critical": 1, "high": 0, "medium": 0, "low": 0, "info": 0,
                            "unknown": 0},
                "fixed": {"critical": 0, "high": 0, "medium": 0, "low": 1, "info": 0,
                          "unknown": 0},
                "existing_baseline": {"critical": 0, "high": 1, "medium": 0, "low": 0,
                                      "info": 0, "unknown": 0},
            },
        })
        self.assertEqual([row["partialFingerprints"]["codeAnalysisFindingId/v1"]
                          for row in sarif["runs"][0]["results"]], ["sid-v1:" + "2" * 64])
        self.assertEqual(exit_code(document), 0)

    def test_advisory_and_enforcing_exit_codes_are_explicit(self):
        advisory, _ = build_ratchet(current_findings=[finding("2")], baseline_findings=[],
                                    identity=identity(), baseline_scan_key="e" * 64)
        enforcing, _ = build_ratchet(current_findings=[finding("2")], baseline_findings=[],
                                     identity=identity(), baseline_scan_key="e" * 64,
                                     mode="enforcing")
        incomplete, _ = build_ratchet(current_findings=[finding("2")], baseline_findings=None,
                                      identity=identity(), mode="enforcing")
        self.assertEqual(exit_code(advisory), 0)
        self.assertEqual(exit_code(enforcing), 1)
        self.assertEqual(exit_code(incomplete), 2)
        self.assertEqual(incomplete["evidence_state"], "incomplete_baseline")

    def test_exclusions_remove_deliberate_fixture_and_generated_noise(self):
        document, sarif = build_ratchet(
            current_findings=[finding("1", path="tests/scanner_fixtures/tool/bad.py"),
                              finding("2", path="src/real.py")], baseline_findings=[], identity=identity(),
            baseline_scan_key="e" * 64, exclude_paths=["tests/scanner_fixtures/**"])
        self.assertEqual(document["summary"]["net_new"], 1)
        self.assertEqual(sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"], "src/real.py")

    def test_unknown_canonical_severity_is_advisory_note_and_enforcement_blocker(self):
        document, sarif = build_ratchet(
            current_findings=[finding("1", severity="UNKNOWN", line=0)], baseline_findings=[],
            identity=identity(), baseline_scan_key="e" * 64, mode="enforcing")
        self.assertEqual(document["summary"]["net_new"], 1)
        self.assertEqual(document["summary"]["blocking"], 1)
        self.assertEqual(document["summary"]["by_severity"]["net_new"]["unknown"], 1)
        self.assertEqual(document["classifications"]["net_new"][0]["severity"], "UNKNOWN")
        self.assertEqual(sarif["runs"][0]["results"][0]["level"], "note")
        self.assertEqual(exit_code(document), 1)

        advisory, _ = build_ratchet(
            current_findings=[finding("1", severity="UNKNOWN", line=0)], baseline_findings=[],
            identity=identity(), baseline_scan_key="e" * 64, mode="advisory")
        self.assertEqual(advisory["conclusion"], "neutral")
        self.assertEqual(exit_code(advisory), 0)

    def test_unknown_is_not_an_allowed_enforcement_threshold(self):
        with self.assertRaisesRegex(RatchetEvidenceError, "mode or severity threshold"):
            build_ratchet(current_findings=[], baseline_findings=[], identity=identity(),
                          baseline_scan_key="e" * 64, severity_threshold="unknown")

    def test_feedback_wire_contract_strips_internal_unknown_bucket(self):
        document, sarif = build_ratchet(
            current_findings=[finding("1", severity="UNKNOWN", line=0)], baseline_findings=[],
            identity=identity(), baseline_scan_key="e" * 64, mode="advisory")
        published = {
            "source_repository": identity()["repository"], "admission": None,
            "targets": [{"pr_context": {"number": identity()["pr_number"]},
                         "storage_scope": "canonical"}],
        }
        response = json.dumps({"schema_version": "pr-diff-feedback-result-v1"}).encode()
        with patch("scripts.code_analysis.repository_service.load_report_documents",
                   return_value={"pr-diff-ratchet.json": document,
                                 "pr-diff-ratchet-sarif.json": sarif}), \
             patch("scripts.code_analysis.repository_service.github.cf_api",
                   return_value=response) as api:
            publish_pr_diff_feedback(object(), published)

        payload = json.loads(api.call_args.kwargs["data"])
        self.assertEqual(document["summary"]["by_severity"]["net_new"]["unknown"], 1)
        self.assertNotIn("unknown", payload["summary"]["by_severity"]["net_new"])
        self.assertEqual(payload["repository"], document["identity"]["repository"])
        self.assertNotIn("repository", payload["identity"])

    def test_rejects_path_traversal_and_duplicate_fingerprints(self):
        with self.assertRaises(RatchetEvidenceError):
            build_ratchet(current_findings=[finding("1", path="../secret")], baseline_findings=[],
                          identity=identity(), baseline_scan_key="e" * 64)
        with self.assertRaises(RatchetEvidenceError):
            build_ratchet(current_findings=[finding("1"), finding("1")], baseline_findings=[],
                          identity=identity(), baseline_scan_key="e" * 64)


if __name__ == "__main__":
    unittest.main()
