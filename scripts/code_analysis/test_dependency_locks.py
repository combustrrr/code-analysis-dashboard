import unittest
from pathlib import Path

from scripts.code_analysis.dependency_locks import (
    LOCKS,
    install_command,
    validate_all_locks,
)
from scripts.code_analysis.npm_locks import (
    SNYK_BUNDLED_SEMVER,
    SNYK_BUNDLED_SEMVER_PATH,
    SNYK_INTEGRITY,
    SNYK_VERSION,
    snyk_install_command,
    validate_snyk_lock,
)


class DependencyLockTests(unittest.TestCase):
    def test_every_registered_lock_is_complete_and_hashed(self):
        self.assertEqual(validate_all_locks(), [])

    def test_install_command_is_fail_closed_and_hash_enforced(self):
        command = install_command("ci-py311", "$RUNNER_TEMP/analysis-tooling")
        self.assertIn("--require-hashes", command)
        self.assertIn("--only-binary=:all:", command)
        self.assertIn(
            "$RUNNER_TEMP/analysis-tooling/.ci/python-locks/ci-py311.txt", command
        )
        self.assertNotIn("requirements.txt", command)
        with self.assertRaises(ValueError):
            install_command("unreviewed")

    def test_lock_registry_is_explicit(self):
        self.assertEqual(len(LOCKS), 10)

    def test_uv_lock_compiler_is_exactly_pinned(self):
        requirements = Path(".ci/requirements.txt").read_text(encoding="utf-8")
        self.assertRegex(requirements, r"(?m)^uv==[0-9]+\.[0-9]+\.[0-9]+$")

    def test_snyk_runtime_is_npm_ci_locked_to_sha512(self):
        lock = validate_snyk_lock()
        self.assertEqual(lock["packages"]["node_modules/snyk"]["version"], SNYK_VERSION)
        self.assertEqual(lock["packages"]["node_modules/snyk"]["integrity"], SNYK_INTEGRITY)
        self.assertEqual(
            lock["packages"][SNYK_BUNDLED_SEMVER_PATH]["version"],
            SNYK_BUNDLED_SEMVER,
        )
        command = snyk_install_command("$GITHUB_WORKSPACE/.analysis-tooling")
        self.assertIn("npm ci --ignore-scripts --no-audit --no-fund", command)
        self.assertIn(".analysis-tooling/.ci/npm-locks/snyk-cli", command)
        self.assertNotIn("npm install --global", command)

    def test_scanner_runtime_security_upgrade_versions_are_locked(self):
        expected = {
            "checkov-py311.txt": "checkov==3.4.15",
            "njsscan-py311.txt": "njsscan==1.0.2",
            "semgrep-py311.txt": "semgrep==1.189.0",
            "schemathesis-py311.txt": "schemathesis==4.36.3",
        }
        for name, pin in expected.items():
            with self.subTest(lock=name):
                content = Path(".ci/python-locks", name).read_text(encoding="utf-8")
                self.assertIn(pin, content)
                self.assertIn("--hash=sha256:", content)
        schemathesis = Path(".ci/python-locks/schemathesis-py311.txt").read_text(encoding="utf-8")
        self.assertNotIn("\nstarlette==", schemathesis)
        self.assertIn("\npytest==9.2.0", schemathesis)
