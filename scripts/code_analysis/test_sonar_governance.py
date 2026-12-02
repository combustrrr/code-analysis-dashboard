import http.client
import json
import os
import tempfile
import unittest
import urllib.error
from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts.code_analysis import configure_sonar_new_code as governance


class SonarGovernanceTests(unittest.TestCase):
    def test_transport_disconnect_is_classified_without_provider_content(self):
        with patch.object(
            governance, "open_url", side_effect=http.client.RemoteDisconnected("closed")
        ):
            status, payload = governance._request("/api/settings/values", "secret")
        self.assertEqual(status, 0)
        self.assertIsNone(payload)

    def test_provider_error_is_classified_without_retaining_response(self):
        error = urllib.error.HTTPError(
            "https://sonarcloud.io/api/settings/values",
            403,
            "Forbidden",
            Message(),
            BytesIO(b'{"errors":[{"msg":"private account detail"}]}'),
        )
        with patch.object(governance, "open_url", side_effect=error):
            status, payload = governance._request("/api/settings/values", "secret")
        self.assertEqual(status, 403)
        self.assertIsNone(payload)

    def test_configure_sets_and_verifies_bounded_days_without_token_evidence(self):
        values = {
            "sonar.leak.period": "previous_version",
            "sonar.leak.period.type": "previous_version",
        }

        def request(path, _token, data=None):
            if path.startswith("/api/settings/values"):
                return 200, {
                    "settings": [
                        {"key": key, "value": value} for key, value in values.items()
                    ]
                }
            assert data is not None
            form = governance.urllib.parse.parse_qs(data.decode("ascii"))
            values[form["key"][0]] = form["value"][0]
            return 204, None

        with patch.dict(
            os.environ, {"SONAR_API_TOKEN": "must-not-be-retained"}, clear=True
        ), patch.object(governance, "_request", side_effect=request):
            result = governance.configure("combustrrr_code-analysis-dashboard", 30)
            self.assertTrue(result["verified"])
            evidence = json.dumps(result)
            self.assertNotIn("must-not-be-retained", evidence)
            self.assertEqual(result["new_code_definition"], {"type": "days", "value": "30"})

    def test_configure_restores_previous_values_after_partial_failure(self):
        values = {
            "sonar.leak.period": "previous_version",
            "sonar.leak.period.type": "previous_version",
        }
        failed_once = False

        def request(path, _token, data=None):
            nonlocal failed_once
            if path.startswith("/api/settings/values"):
                return 200, {"settings": [{"key": key, "value": value} for key, value in values.items()]}
            assert data is not None
            form = governance.urllib.parse.parse_qs(data.decode("ascii"))
            key, value = form["key"][0], form["value"][0]
            if key == "sonar.leak.period.type" and value == "days" and not failed_once:
                failed_once = True
                return 403, None
            values[key] = value
            return 204, None

        with patch.dict(
            os.environ, {"SONAR_API_TOKEN": "secret"}, clear=True
        ), patch.object(
            governance, "_request", side_effect=request
        ), self.assertRaisesRegex(SystemExit, "previous settings restored"):
            governance.configure("combustrrr_code-analysis-dashboard", 30)
        self.assertEqual(values, {
            "sonar.leak.period": "previous_version",
            "sonar.leak.period.type": "previous_version",
        })

    def test_incomplete_restoration_retains_sanitized_evidence(self):
        values = {
            "sonar.leak.period": "previous_version",
            "sonar.leak.period.type": "previous_version",
        }
        calls: list[tuple[str, str]] = []

        def request(path, _token, data=None):
            if path.startswith("/api/settings/values"):
                return 200, {"settings": [{"key": key, "value": value} for key, value in values.items()]}
            assert data is not None
            form = governance.urllib.parse.parse_qs(data.decode("ascii"))
            key, value = form["key"][0], form["value"][0]
            calls.append((key, value))
            if value == "days":
                return 403, None
            if key == "sonar.leak.period":
                return 0, None
            values[key] = value
            return 204, None

        with patch.dict(
            os.environ, {"SONAR_API_TOKEN": "must-not-be-retained"}, clear=True
        ), patch.object(governance, "_request", side_effect=request), self.assertRaises(
            governance.GovernanceFailure
        ) as raised:
            governance.configure("combustrrr_code-analysis-dashboard", 30)

        self.assertEqual(len(calls), 3)
        self.assertFalse(raised.exception.evidence["restored"])
        self.assertEqual(
            raised.exception.evidence["restoration_statuses"],
            {"sonar.leak.period": 0, "sonar.leak.period.type": 204},
        )
        self.assertNotIn("must-not-be-retained", json.dumps(raised.exception.evidence))

    def test_failure_evidence_is_written_to_the_trusted_path(self):
        evidence = {"verified": False, "failure_stage": "configure_or_verify"}
        with tempfile.TemporaryDirectory() as directory, patch.object(
            governance.Path, "cwd", return_value=Path(directory)
        ):
            output = Path(directory) / "sonar-new-code-governance.json"
            with patch.object(governance, "Path", return_value=output):
                governance._write_evidence(evidence)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), evidence)

    def test_rejects_unbounded_days_and_invalid_project(self):
        with self.assertRaises(ValueError):
            governance.configure("bad/project", 30)
        with self.assertRaises(ValueError):
            governance.configure("valid_project", 91)

    def test_workflow_is_manual_protected_and_checks_out_default_branch(self):
        workflow = yaml.safe_load(Path(".github/workflows/sonar-governance.yml").read_text(encoding="utf-8"))
        trigger = workflow.get("on", workflow.get(True))
        self.assertEqual(set(trigger), {"workflow_dispatch"})
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        job = workflow["jobs"]["configure-new-code"]
        self.assertEqual(job["environment"], "production")
        checkout = next(step for step in job["steps"] if str(step.get("uses", "")).startswith("actions/checkout@"))
        self.assertEqual(checkout["with"]["ref"], "${{ github.event.repository.default_branch }}")
        self.assertFalse(checkout["with"]["persist-credentials"])
        self.assertIn("SONAR_API_TOKEN", job["steps"][2]["env"])
        self.assertEqual(job["steps"][3]["if"], "${{ always() }}")

    def test_branch_push_feedback_is_credentialless_and_pr_complete(self):
        ci = yaml.safe_load(Path(".github/workflows/ci.yml").read_text(encoding="utf-8"))
        ci_trigger = ci.get("on", ci.get(True))
        self.assertIsNone(ci_trigger["push"])
        self.assertIn("pull_request", ci_trigger)
        self.assertEqual(ci["permissions"], {"contents": "read"})

        compatibility = yaml.safe_load(
            Path(".github/workflows/14-scanner-compatibility.yml").read_text(encoding="utf-8")
        )
        compatibility_trigger = compatibility.get("on", compatibility.get(True))
        self.assertIn("push", compatibility_trigger)
        self.assertIn("pull_request", compatibility_trigger)
        self.assertNotIn("paths", compatibility_trigger["pull_request"] or {})
        self.assertEqual(compatibility["permissions"], {"contents": "read"})
        self.assertNotIn("secrets.", yaml.safe_dump(compatibility))


if __name__ == "__main__":
    unittest.main()
