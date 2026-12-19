import json
import unittest
from unittest.mock import patch

from scripts.code_analysis.pr_diff_ratchet import RatchetEvidenceError, build_ratchet as _build_ratchet, exit_code
from scripts.code_analysis.finding_trust import initial_trust
from scripts.code_analysis.repository_service import publish_pr_diff_feedback


def identity():
    return {
        "repo_id": 1360051890, "repository": "combustrrr/code-analysis-dashboard",
        "branch_name": "feature/ratchet", "pr_number": 490, "head_sha": "a" * 40,
        "base_sha": "b" * 40, "scan_key": "c" * 64, "tooling_sha": "d" * 40,
        "profile_digest": "f" * 64, "policy_digest": "9" * 64,
        "workflow_run_id": 123, "workflow_run_attempt": 1,
    }


def finding(key, severity="HIGH", path="src/app.py", line=3):
    finding_id = "sid-v1:" + key * 64
    evidence = initial_trust(
        finding_id=finding_id, repository=identity()["repository"], path=path,
        evidence_source="DETERMINISTIC", scanner_families=["Fixture scanner"],
        scanner_versions=["1.0.0"], observation_ids=["obs-v1:" + key * 64],
        run={"commit_sha": identity()["head_sha"], "branch": identity()["branch_name"],
             "pr_number": identity()["pr_number"], "workflow_run_id": identity()["workflow_run_id"],
             "workflow_run_attempt": identity()["workflow_run_attempt"],
             "tooling_sha": identity()["tooling_sha"], "profile_digest": "f" * 64,
             "policy_digest": "9" * 64,
             "generated_at": "2026-12-18T00:00:00Z"},
    )
    return {"id": finding_id, "severity": severity, "file": path, "line": line,
            "rule_id": "RULE-1", "message": "Fixture finding", "evidence": evidence}


def legacy_finding(key):
    return {"id": "sid-v1:" + key * 64, "severity": "HIGH", "file": "src/legacy.py",
            "line": 1, "rule_id": "LEGACY", "message": "Legacy row"}


def build_ratchet(**kwargs):
    """Keep ordinary fixtures explicit while preserving required production arguments."""
    kwargs.setdefault("report_complete", True)
    kwargs.setdefault("exact_source", True)
    kwargs.setdefault("provenance_complete", True)
    kwargs.setdefault("evaluated_at", "2026-12-18T00:00:00Z")
    return _build_ratchet(**kwargs)


class PrDiffRatchetTests(unittest.TestCase):
    def test_completeness_inputs_are_required(self):
        with self.assertRaises(TypeError):
            _build_ratchet(current_findings=[], baseline_findings=[], identity=identity())  # pyright: ignore[reportCallIssue]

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

    def test_historical_row_without_trust_metadata_fails_closed(self):
        document, sarif = build_ratchet(
            current_findings=[legacy_finding("9")], baseline_findings=[], identity=identity(),
            baseline_scan_key="e" * 64, mode="enforcing")
        self.assertEqual(document["evidence_state"], "incomplete_finding_evidence")
        self.assertEqual(document["summary"]["blocking"], 0)
        self.assertEqual(exit_code(document), 2)
        self.assertFalse(sarif["runs"][0]["results"][0]["properties"]["gateEligible"])

    def test_unknown_source_classification_makes_enforcement_evidence_incomplete(self):
        unknown = finding("7")
        unknown["evidence"]["source_classification"] = "unknown"
        unknown["evidence"]["gate_candidate"] = False
        unknown["evidence"]["gate_reasons"] = ["unknown_source_classification"]
        document, _ = build_ratchet(
            current_findings=[unknown], baseline_findings=[], identity=identity(),
            baseline_scan_key="e" * 64, mode="enforcing")
        self.assertEqual(document["evidence_state"], "incomplete_finding_evidence")
        self.assertEqual(document["conclusion"], "incomplete")
        self.assertEqual(exit_code(document), 2)

    def test_one_incomplete_row_makes_all_mixed_report_rows_non_gateable(self):
        valid = finding("6", severity="HIGH")
        unknown = finding("7", severity="CRITICAL")
        unknown["evidence"]["source_classification"] = "unknown"
        unknown["evidence"]["gate_candidate"] = False
        unknown["evidence"]["gate_reasons"] = ["unknown_source_classification"]
        document, sarif = build_ratchet(
            current_findings=[valid, unknown], baseline_findings=[], identity=identity(),
            baseline_scan_key="e" * 64, mode="enforcing")
        self.assertEqual(document["evidence_state"], "incomplete_finding_evidence")
        self.assertEqual(document["summary"]["blocking"], 0)
        self.assertEqual(document["conclusion"], "incomplete")
        self.assertEqual(exit_code(document), 2)
        self.assertTrue(all(not row["gate_eligibility"]["eligible"]
                            for row in document["classifications"]["net_new"]))
        self.assertTrue(all("report_incomplete" in row["gate_eligibility"]["reasons"]
                            for row in document["classifications"]["net_new"]))
        self.assertTrue(all(result["properties"]["gateEligible"] is False
                            for result in sarif["runs"][0]["results"]))

    def test_stale_per_finding_identity_makes_enforcing_gate_incomplete(self):
        stale = finding("8", severity="CRITICAL")
        stale["evidence"]["current_support"]["source_identity"]["workflow_run_id"] = 999
        stale["evidence"]["current_support"]["source_identity"]["workflow_run_attempt"] = 2
        document, _ = build_ratchet(
            current_findings=[stale], baseline_findings=[], identity=identity(),
            baseline_scan_key="e" * 64, mode="enforcing")
        self.assertEqual(document["evidence_state"], "incomplete_finding_evidence")
        self.assertEqual(document["conclusion"], "incomplete")
        self.assertEqual(document["summary"]["blocking"], 0)
        self.assertEqual(exit_code(document), 2)
        self.assertIn("finding_source_identity_mismatch",
                      document["classifications"]["net_new"][0]["gate_eligibility"]["reasons"])

    def test_same_revision_reused_evidence_keeps_exact_producer_identity(self):
        reused = finding("6", severity="HIGH")
        reused["evidence"]["current_support"]["source_identity"]["workflow_run_id"] = 99
        reused["evidence"]["current_support"]["source_identity"]["workflow_run_attempt"] = 3
        reused["evidence_reused"] = True
        document, _ = build_ratchet(
            current_findings=[reused], baseline_findings=[], identity=identity(),
            baseline_scan_key="e" * 64, mode="enforcing")
        row = document["classifications"]["net_new"][0]
        self.assertEqual(document["evidence_state"], "complete")
        self.assertEqual(document["summary"]["blocking"], 1)
        self.assertTrue(row["gate_eligibility"]["reused_evidence"])
        self.assertEqual(row["evidence"]["current_support"]["source_identity"]["workflow_run_id"], 99)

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
        self.assertEqual(payload["identity"]["profile_digest"], document["identity"]["profile_digest"])
        self.assertEqual(payload["identity"]["policy_digest"], document["identity"]["policy_digest"])

    def test_feedback_wire_maps_new_incomplete_detail_to_v1_value(self):
        unknown = finding("7", severity="UNKNOWN")
        unknown["evidence"]["source_classification"] = "unknown"
        unknown["evidence"]["gate_candidate"] = False
        unknown["evidence"]["gate_reasons"] = ["unknown_source_classification"]
        document, sarif = build_ratchet(
            current_findings=[unknown], baseline_findings=[], identity=identity(),
            baseline_scan_key="e" * 64, mode="enforcing")
        published = {"source_repository": identity()["repository"], "admission": None,
                     "targets": [{"pr_context": {"number": identity()["pr_number"]},
                                  "storage_scope": "canonical"}]}
        response = json.dumps({"schema_version": "pr-diff-feedback-result-v1"}).encode()
        with patch("scripts.code_analysis.repository_service.load_report_documents",
                   return_value={"pr-diff-ratchet.json": document,
                                 "pr-diff-ratchet-sarif.json": sarif}), \
             patch("scripts.code_analysis.repository_service.github.cf_api",
                   return_value=response) as api:
            publish_pr_diff_feedback(object(), published)
        payload = json.loads(api.call_args.kwargs["data"])
        self.assertEqual(document["evidence_state"], "incomplete_finding_evidence")
        self.assertEqual(document["summary"]["blocking"], 0)
        self.assertEqual(payload["evidence_state"], "incomplete_finding_evidence")
        self.assertEqual(payload["summary"]["blocking"], 0)
        self.assertFalse(payload["sarif"]["runs"][0]["results"][0]["properties"]["gateEligible"])

    def test_rejects_path_traversal_and_duplicate_fingerprints(self):
        with self.assertRaises(RatchetEvidenceError):
            build_ratchet(current_findings=[finding("1", path="../secret")], baseline_findings=[],
                          identity=identity(), baseline_scan_key="e" * 64)
        with self.assertRaises(RatchetEvidenceError):
            build_ratchet(current_findings=[finding("1"), finding("1")], baseline_findings=[],
                          identity=identity(), baseline_scan_key="e" * 64)


if __name__ == "__main__":
    unittest.main()
