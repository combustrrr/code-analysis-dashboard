import json
import tempfile
import unittest
from pathlib import Path

from scripts.code_analysis.onboarding_profile import build


class OnboardingProfileTests(unittest.TestCase):
    def environment(self):
        return {
            "EXPECTED_REPOSITORY_ID": "77",
            "GITHUB_REPOSITORY_ID": "77",
            "GITHUB_REPOSITORY": "example/secure-service",
            "SOURCE_SHA": "a" * 40,
            "BASELINE_PROFILE_DIGEST": "b" * 64,
            "ENABLED_CHANNELS_JSON": json.dumps(["ext-semgrep", "ext-trivy"]),
            "PR_DIFF_RATCHET_MODE": "advisory",
        }

    def test_profile_binds_server_authorized_repository_and_sorted_channels(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / "package.json").write_text('{"dependencies":{"react":"19"}}', encoding="utf-8")
            result = build(source, self.environment())
        self.assertEqual(result["schema_version"], "onboarding-repo-profile-v1")
        self.assertEqual(result["selected_channels"], ["ext-semgrep", "ext-trivy"])
        self.assertEqual(result["pr_diff_ratchet_mode"], "advisory")
        self.assertEqual(result["repo_profile"]["source"]["repository_id"], 77)
        self.assertEqual(result["repo_profile"]["source"]["sha"], "a" * 40)

    def test_profile_rejects_repository_identity_tampering(self):
        environment = self.environment()
        environment["GITHUB_REPOSITORY_ID"] = "78"
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "repository identity"):
                build(Path(directory), environment)

    def test_profile_rejects_unbounded_or_duplicate_channel_policy(self):
        environment = self.environment()
        environment["ENABLED_CHANNELS_JSON"] = json.dumps(["ext-semgrep", "ext-semgrep"])
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "channel policy"):
                build(Path(directory), environment)

    def test_profile_rejects_unreviewed_ratchet_modes(self):
        environment = self.environment()
        environment["PR_DIFF_RATCHET_MODE"] = "run-shell"
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "ratchet mode"):
                build(Path(directory), environment)


if __name__ == "__main__":
    unittest.main()
