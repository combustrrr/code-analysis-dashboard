"""Adversarial acceptance tests for customer-controlled SARIF evidence."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis import external_sarif as subject
from scripts.code_analysis import hosted
from scripts.code_analysis.normalizer import Finding, SarifExporter, SonarExternalIssuesExporter
from scripts.code_analysis.monitoring import build_snapshot, canonicalize
from scripts.code_analysis.scan_identity import build as scan_identity
from scripts.code_analysis.snapshot import build_analysis_snapshot


class ExternalSarifTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run_id = "123"
        self.request_id = str(uuid.uuid4())
        self.sha = "a" * 40
        self.identity = hosted.target("owner/repo", "main", self.sha)
        self.identity.update(
            request_id=self.request_id,
            scan_identity=scan_identity(42, "main", 0, self.sha),
        )
        self.manifest = {"schema_version": "1", "required_static_channels": [{
            "channel": "baseline", "scanner_family": "Baseline", "surface": "test",
            "workflow": "01-code-quality.yml", "artifact_patterns": ["baseline.json"],
        }]}
        self.catalog = {"tools": [{
            "channel": "baseline", "tool": "Baseline", "class": "code",
            "surface": "test", "workflow": "01-code-quality.yml",
            "evidence_source": "DETERMINISTIC",
        }]}

    def sarif(self, path: str = "src/app.py") -> dict:
        return {
            "version": "2.1.0",
            "runs": [{
                "tool": {"driver": {
                    "name": "Vendor Scanner", "semanticVersion": "4.2.1",
                    "rules": [{"id": "VENDOR-1", "name": "Unsafe input",
                               "defaultConfiguration": {"level": "error"},
                               "properties": {"tags": ["CWE-20", "OWASP-A03"]}}],
                }},
                "automationDetails": {"id": "vendor/sast"},
                "results": [{
                    "ruleId": "VENDOR-1", "level": "error",
                    "message": {"text": "Validate the request before use."},
                    "locations": [{"physicalLocation": {
                        "artifactLocation": {"uri": path},
                        "region": {"startLine": 7, "endLine": 8},
                    }}],
                    "fingerprints": {"vendor/v1": "stable-native-1"},
                }],
            }],
        }

    def write(self, document: dict | None = None, *, mutate: dict | None = None) -> None:
        content = json.dumps(document or self.sarif(), separators=(",", ":")).encode()
        sarif_path = self.root / "vendor.sarif.json"
        sarif_path.write_bytes(content)
        envelope = {
            "schema_version": "external-sarif-envelope-v1",
            "request_id": self.request_id,
            "source_repository": "owner/repo",
            "scan_identity": self.identity["scan_identity"],
            "canonical_run_id": self.run_id,
            "sarif_path": "vendor.sarif.json",
            "sarif_sha256": hashlib.sha256(content).hexdigest(),
            "sarif_bytes": len(content),
            "producer": {"repository": "owner/repo", "workflow": "vendor-scan.yml",
                         "run_id": 987, "run_attempt": 2, "head_sha": self.sha},
        }
        envelope.update(mutate or {})
        hosted.write(self.root / "vendor.external-sarif-envelope.json", envelope)

    def ingest(self):
        return subject.ingest(
            self.root, self.identity, self.run_id, self.manifest, self.catalog
        )

    def test_valid_sarif_has_stable_external_identity_and_provenance(self):
        self.write()
        first, statuses, manifest, catalog = self.ingest()
        second = self.ingest()[0]
        self.assertEqual(first[0]["native_result_id"], second[0]["native_result_id"])
        self.assertRegex(first[0]["native_result_id"], r"^external-sarif-v1:[0-9a-f]{64}$")
        self.assertEqual(first[0]["evidence_source"], "EXTERNAL_SARIF")
        self.assertEqual(first[0]["external_sarif"]["tool_version"], "4.2.1")
        self.assertEqual(statuses[subject.CHANNEL]["status"], "COMPLETED")
        self.assertEqual(statuses[subject.CHANNEL]["external_tools"], [
            {"name": "Vendor Scanner", "version": "4.2.1"}
        ])
        self.assertIn(subject.CHANNEL, [row["channel"] for row in manifest["required_static_channels"]])
        self.assertIn("Vendor Scanner", catalog["tools"][-1]["evidence_families"])

    def test_native_fingerprint_stays_stable_when_vendor_wording_changes(self):
        self.write()
        original = self.ingest()[0][0]["native_result_id"]
        for child in self.root.iterdir():
            child.unlink()
        changed = self.sarif()
        changed["runs"][0]["results"][0]["message"]["text"] = "Equivalent updated wording."
        self.write(changed)
        self.assertEqual(self.ingest()[0][0]["native_result_id"], original)

    def test_path_traversal_encoded_paths_and_absolute_paths_fail_closed(self):
        for path in ("../secret.py", "%2e%2e/secret.py", "C:/secret.py", "/etc/passwd", "src\\app.py"):
            with self.subTest(path=path):
                for child in self.root.iterdir():
                    child.unlink()
                self.write(self.sarif(path))
                findings, statuses, _, _ = self.ingest()
                self.assertEqual(findings, [])
                self.assertEqual(statuses[subject.CHANNEL]["status"], "INVALID_EVIDENCE")

    def test_malformed_extra_fields_and_mixed_identity_fail_closed(self):
        malformed = self.sarif()
        malformed["runs"][0]["results"][0]["arbitrary"] = "ignored-by-lax-parsers"
        self.write(malformed)
        self.assertEqual(self.ingest()[1][subject.CHANNEL]["status"], "INVALID_EVIDENCE")
        for child in self.root.iterdir():
            child.unlink()
        other = scan_identity(42, "other", 0, self.sha)
        self.write(mutate={"scan_identity": other})
        self.assertEqual(self.ingest()[1][subject.CHANNEL]["status"], "INVALID_EVIDENCE")

    def test_oversized_and_digest_mismatched_payloads_fail_closed(self):
        self.write(mutate={"sarif_sha256": "0" * 64})
        self.assertEqual(self.ingest()[1][subject.CHANNEL]["status"], "INVALID_EVIDENCE")
        for child in self.root.iterdir():
            child.unlink()
        self.write()
        with patch.object(subject, "MAX_SARIF_BYTES", 10):
            self.assertEqual(self.ingest()[1][subject.CHANNEL]["status"], "INVALID_EVIDENCE")

    def test_absent_external_evidence_does_not_add_or_degrade_a_channel(self):
        findings, statuses, manifest, catalog = self.ingest()
        self.assertEqual(findings, [])
        self.assertEqual(statuses, {})
        self.assertEqual(manifest, self.manifest)
        self.assertEqual(catalog, self.catalog)

    def test_external_finding_reaches_hosted_report_without_masquerading(self):
        self.write()
        findings, statuses, manifest, catalog = self.ingest()
        current = canonicalize(findings, "owner/repo", {
            "commit_sha": self.sha, "branch": "main", "workflow_run_id": self.run_id,
            "generated_at": "2026-12-15T00:00:00Z",
        }, manifest, catalog)
        gate = {"channels": [{
            **next(row for row in manifest["required_static_channels"] if row["channel"] == subject.CHANNEL),
            **statuses[subject.CHANNEL],
        }]}
        proof = {"commit_sha": self.sha, "workflow_run_ids": [self.run_id],
                 "artifact_hashes": [{"path": "vendor.sarif.json", "sha256": "c" * 64}]}
        snapshot = build_analysis_snapshot(
            build_snapshot(current, gate, proof, allow_partial=True), catalog, self.root
        )
        report_dir = self.root / "report"
        hosted.build(snapshot, self.identity, report_dir, producer_repository="owner/observer")
        finding = hosted.load(report_dir / "findings.json")[0]
        detail = hosted.load(report_dir / "details/0.json")[0]
        coverage = hosted.load(report_dir / "coverage.json")
        self.assertEqual(finding["provenance"], "external_sarif")
        self.assertEqual(detail["external_sarif"]["engine_type"], "external_sarif")
        self.assertEqual(detail["external_sarif"]["tools"], [["Vendor Scanner", "4.2.1"]])
        channel = next(row for row in coverage["channels"] if row["channel"] == subject.CHANNEL)
        self.assertEqual(channel["evidence_source"], "EXTERNAL_SARIF")
        self.assertEqual(channel["external_tools"][0]["name"], "Vendor Scanner")

    def test_external_finding_is_not_republished_as_platform_scanner_output(self):
        finding = Finding(
            id="external-sarif-v1:" + "f" * 64,
            source_tool="Vendor Scanner",
            category="SECURITY",
            severity="HIGH",
            confidence="HIGH",
            file="src/app.py",
            start_line=7,
            end_line=8,
            rule_id="VENDOR-1",
            rule_name="Unsafe input",
            message="Validate the request before use.",
            evidence_source="EXTERNAL_SARIF",
        )
        sarif_path = self.root / "platform.sarif.json"
        sonar_path = self.root / "sonar-external-issues.json"
        SarifExporter().export([finding], sarif_path)
        SonarExternalIssuesExporter().export([finding], sonar_path)
        self.assertEqual(hosted.load(sarif_path)["runs"][0]["results"], [])
        self.assertEqual(hosted.load(sonar_path)["issues"], [])


if __name__ == "__main__":
    unittest.main()
