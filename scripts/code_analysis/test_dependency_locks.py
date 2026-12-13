import unittest
from pathlib import Path

from scripts.code_analysis.dependency_locks import (
    LOCKS,
    install_command,
    validate_all_locks,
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
