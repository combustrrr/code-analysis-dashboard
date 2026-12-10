import io
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis.adapters import wave_a2_scanners as wave
from scripts.code_analysis.capabilities import detect_paths
from scripts.code_analysis.scanner_catalog import applicable, contract_by_channel


FIXTURES = Path("tests/scanner_fixtures/wave_a2")


class WaveA2ScannerTests(unittest.TestCase):
    def text(self, name: str) -> str:
        return (FIXTURES / name).read_text(encoding="utf-8")

    def test_native_formats_produce_canonical_sanitized_findings(self):
        results = {
            "phpstan": wave.parse_phpstan(json.loads(self.text("phpstan.json"))),
            "psalm": wave.parse_psalm(json.loads(self.text("psalm.json"))),
            "composer-audit": wave.parse_composer_audit(json.loads(self.text("composer-audit.json"))),
            "rubocop": wave.parse_rubocop(json.loads(self.text("rubocop.json"))),
            "bundler-audit": wave.parse_bundler_audit(json.loads(self.text("bundler-audit.json"))),
            "cppcheck": wave.parse_cppcheck(self.text("cppcheck.xml")),
        }
        self.assertEqual(len(results), len(wave.CHANNEL_TO_PIN))
        required = {"rule_id", "file", "start_line", "end_line", "message", "severity", "category"}
        for scanner, findings in results.items():
            with self.subTest(scanner=scanner):
                self.assertEqual(len(findings), 1)
                self.assertLessEqual(required, findings[0].keys())
                self.assertNotIn("secret", json.dumps(findings).lower())

    def test_channels_have_exact_language_and_lockfile_capability_gates(self):
        contracts = contract_by_channel()
        expected = {
            "ext-phpstan": ["language:php"],
            "ext-psalm": ["language:php"],
            "ext-composer-audit": ["language:php", "artifact:composer-lockfile"],
            "ext-rubocop": ["language:ruby"],
            "ext-bundler-audit": ["language:ruby", "artifact:gem-lockfile"],
            "ext-cppcheck": ["language:c-cpp"],
        }
        for channel, capabilities in expected.items():
            with self.subTest(channel=channel):
                self.assertEqual(contracts[channel]["capabilities"], capabilities)
                self.assertTrue(applicable(contracts[channel], {"repository", *capabilities}))
                self.assertFalse(applicable(contracts[channel], {"repository"}))

    def test_lockfile_capabilities_are_exact_and_launcher_parity_is_covered(self):
        detected = detect_paths(["src/main.php", "composer.lock", "lib/main.rb", "Gemfile.lock"])
        self.assertIn("artifact:composer-lockfile", detected["capabilities"])
        self.assertIn("artifact:gem-lockfile", detected["capabilities"])
        self.assertEqual(detected["evidence"]["artifact:composer-lockfile"], ["composer.lock"])
        self.assertEqual(detected["evidence"]["artifact:gem-lockfile"], ["Gemfile.lock"])
        absent = detect_paths(["composer.json", "Gemfile"])
        self.assertNotIn("artifact:composer-lockfile", absent["capabilities"])
        self.assertNotIn("artifact:gem-lockfile", absent["capabilities"])

    def test_non_applicable_reasons_are_deterministic(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            self.assertEqual(wave._applicability("ext-phpstan", source), "No PHP source (.php) was found.")
            self.assertEqual(wave._applicability("ext-rubocop", source), "No Ruby source (.rb) was found.")
            self.assertEqual(wave._applicability("ext-cppcheck", source), "No C or C++ source/header file was found.")
            (source / "main.php").touch()
            (source / "main.rb").touch()
            self.assertEqual(wave._applicability("ext-composer-audit", source), "No composer.lock was found.")
            self.assertEqual(wave._applicability("ext-bundler-audit", source), "No Gemfile.lock was found.")
            (source / "composer.lock").touch()
            (source / "Gemfile.lock").touch()
            self.assertIsNone(wave._applicability("ext-composer-audit", source))
            self.assertIsNone(wave._applicability("ext-bundler-audit", source))

    def test_dependency_scanners_reject_symlinked_lockfiles(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            source = Path(directory)
            (source / "main.php").touch()
            (source / "main.rb").touch()
            try:
                (source / "composer.lock").symlink_to(Path(outside) / "composer.lock")
                (source / "Gemfile.lock").symlink_to(Path(outside) / "Gemfile.lock")
            except OSError:
                self.skipTest("symlinks are unavailable")
            (Path(outside) / "composer.lock").touch()
            (Path(outside) / "Gemfile.lock").touch()
            self.assertEqual(wave._applicability("ext-composer-audit", source), "No composer.lock was found.")
            self.assertEqual(wave._applicability("ext-bundler-audit", source), "No Gemfile.lock was found.")

    def test_pin_manifest_is_complete_and_immutable(self):
        self.assertEqual(set(wave.CHANNEL_TO_PIN.values()), set(wave.PINS) - {"schema_version"})
        encoded = json.dumps(wave.PINS, sort_keys=True)
        self.assertNotIn("latest", encoded.lower())
        for digest in self._digests(wave.PINS):
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertRegex(wave.PINS["bundler_audit"]["advisory_db"]["revision"], r"^[0-9a-f]{40}$")

    def _digests(self, value: object) -> list[str]:
        if isinstance(value, dict):
            return ([str(value["sha256"])] if "sha256" in value else []) + [
                digest for nested in value.values() for digest in self._digests(nested)
            ]
        if isinstance(value, list):
            return [digest for nested in value for digest in self._digests(nested)]
        return []

    def test_native_paths_are_checkout_relative_and_cannot_escape(self):
        source = Path.cwd()
        self.assertEqual(wave.normalize_file(source / "src/example.php", source), "src/example.php")
        with self.assertRaises(ValueError):
            wave.normalize_file("../outside.txt", source)

    def test_archive_extraction_rejects_traversal_and_links(self):
        for member in ("../outside", "safe-link"):
            with self.subTest(member=member), tempfile.TemporaryDirectory() as directory:
                stream = io.BytesIO()
                with tarfile.open(fileobj=stream, mode="w:gz") as archive:
                    info = tarfile.TarInfo(member)
                    if member == "safe-link":
                        info.type = tarfile.SYMTYPE
                        info.linkname = "target"
                    else:
                        info.size = 1
                    archive.addfile(info, None if info.issym() else io.BytesIO(b"x"))
                with self.assertRaises(ValueError):
                    wave._extract_tar(stream.getvalue(), Path(directory))

    def test_process_boundary_is_absolute_allowlisted_and_shell_free(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            executable = work / ("php.exe" if sys.platform == "win32" else "php")
            executable.write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                wave._reviewed_command(["php", "-v"], work)
            with self.assertRaises(ValueError):
                wave._reviewed_command([str(executable), "unsafe\nargument"], work)
            completed = subprocess.CompletedProcess((str(executable), "-v"), 0, "ok", "")
            with patch.object(wave.subprocess, "run", return_value=completed) as run:
                self.assertIs(wave._run([str(executable), "-v"], work), completed)
            argv, kwargs = run.call_args
            self.assertEqual(argv[0][0], str(executable.resolve()))
            self.assertFalse(kwargs["shell"])
            self.assertEqual(kwargs["cwd"], work.resolve())


if __name__ == "__main__":
    unittest.main()
