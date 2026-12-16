import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis.adapters import wave_a1_scanners as wave
from scripts.code_analysis.scanner_catalog import applicable, contract_by_channel


FIXTURES = Path("tests/scanner_fixtures/wave_a1")


class WaveA1ParserTests(unittest.TestCase):
    def text(self, name: str) -> str:
        return (FIXTURES / name).read_text(encoding="utf-8")

    def test_all_native_formats_produce_attributed_canonical_findings(self):
        results = {
            "staticcheck": wave.parse_staticcheck(self.text("staticcheck.jsonl")),
            "gosec": wave.parse_gosec(json.loads(self.text("gosec.json"))),
            "govulncheck": wave.parse_govulncheck(self.text("govulncheck.jsonl")),
            "clippy": wave.parse_clippy(self.text("clippy.jsonl")),
            "cargo-audit": wave.parse_cargo_audit(json.loads(self.text("cargo-audit.json"))),
            "whispers": wave.parse_whispers(self.text("whispers.jsonl")),
            "credential-digger": wave.parse_credential_digger(json.loads(self.text("credential-digger.json"))),
        }
        self.assertEqual(set(results), {value.replace("_", "-") for value in wave.CHANNEL_TO_PIN.values()})
        for scanner, findings in results.items():
            with self.subTest(scanner=scanner):
                self.assertEqual(len(findings), 1)
                self.assertTrue({"rule_id", "file", "start_line", "end_line", "message", "severity", "category"} <= findings[0].keys())
        retained_messages = json.dumps([row["message"] for findings in results.values() for row in findings])
        self.assertNotIn("fixture-not-a-real-secret", retained_messages.lower())

    def test_whispers_accepts_its_native_json_array(self):
        findings = wave.parse_whispers(json.dumps([{
            "file": "config/example.yml", "line": 4,
            "message": "Password", "severity": "High",
        }]))
        self.assertEqual(findings[0]["file"], "config/example.yml")
        self.assertEqual(findings[0]["start_line"], 4)
        self.assertNotIn("Password", findings[0]["message"])

    def test_whispers_rejects_empty_output_as_incomplete_evidence(self):
        with self.assertRaisesRegex(ValueError, "no JSON evidence"):
            wave.parse_whispers("\n")

    def test_whispers_clean_native_array_is_complete_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            work = Path(directory) / "work"
            source.mkdir()
            work.mkdir()
            completed = subprocess.CompletedProcess(("python",), 0, "[]", "")
            with patch.object(wave, "_download", return_value=b"wheel"), \
                    patch.object(wave, "_run", return_value=completed) as run:
                findings, version = wave._scan("ext-whispers", source, work)
            self.assertEqual(findings, [])
            self.assertEqual(version, "2.4.0")
            command = run.call_args_list[-1].args[0]
            self.assertEqual(command[1:4], ["-I", "-m", "whispers.main"])

    def test_credential_digger_container_has_bounded_writable_tmpfs(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            work = Path(directory) / "work"
            source.mkdir()
            work.mkdir()
            (source / "example.txt").write_text("safe", encoding="utf-8")
            completed = subprocess.CompletedProcess(("docker",), 0, "", "")
            with (patch.object(wave, "_download", return_value=b"wheel"),
                  patch.object(wave, "required_executable", return_value=str(Path(sys.executable).resolve())),
                  patch.object(wave, "_run", return_value=completed) as run,
                  patch.object(Path, "read_text", return_value="[]")):
                wave._scan("ext-credential-digger", source, work)
            commands = [call.args[0] for call in run.call_args_list]
            container = next(command for command in commands if "run" in command)
            self.assertIn("--read-only", container)
            self.assertIn("--tmpfs", container)
            self.assertIn("/tmp:rw,noexec,nosuid,nodev,size=64m", container)

    def test_go_and_rust_channels_have_exact_capability_gates(self):
        contracts = contract_by_channel()
        groups = {
            "language:go": {"ext-staticcheck", "ext-gosec", "ext-govulncheck"},
            "language:rust": {"ext-clippy", "ext-cargo-audit"},
        }
        for capability, channels in groups.items():
            for channel in channels:
                with self.subTest(channel=channel):
                    self.assertEqual(contracts[channel]["capabilities"], [capability])
                    self.assertTrue(applicable(contracts[channel], {"repository", capability}))
                    self.assertFalse(applicable(contracts[channel], {"repository"}))

    def test_universal_secret_scanners_apply_without_language_capabilities(self):
        contracts = contract_by_channel()
        for channel in ("ext-credential-digger", "ext-whispers"):
            self.assertTrue(applicable(contracts[channel], {"repository"}))

    def test_pin_manifest_is_complete_and_immutable(self):
        self.assertEqual(set(wave.CHANNEL_TO_PIN.values()), set(wave.PINS) - {"schema_version"})
        encoded = json.dumps(wave.PINS, sort_keys=True)
        self.assertNotIn("latest", encoded.lower())
        self.assertRegex(wave.PINS["credential_digger"]["image"], r"@sha256:[0-9a-f]{64}$")
        for scanner in ("whispers", "cargo_audit", "staticcheck", "gosec"):
            self.assertRegex(encoded[encoded.find(scanner):], r"[0-9a-f]{64}")

    def test_native_paths_are_checkout_relative_and_cannot_escape(self):
        source = Path.cwd()
        self.assertEqual(wave.normalize_file(source / "src/main.go", source), "src/main.go")
        self.assertEqual(wave.normalize_file("/source/src/main.rs", source), "src/main.rs")
        with self.assertRaises(ValueError):
            wave.normalize_file("../outside.txt", source)

    def test_process_boundary_rejects_unreviewed_executables_and_arguments(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            with self.assertRaises(ValueError):
                wave._reviewed_command(["python", "-V"], work)
            with self.assertRaises(ValueError):
                wave._reviewed_command([sys.executable, "unsafe\nargument"], work)
            unknown = work / "unreviewed-tool"
            unknown.write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                wave._reviewed_command([str(unknown), "--version"], work)

    def test_process_boundary_uses_shell_free_validated_argv(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            completed = subprocess.CompletedProcess((sys.executable, "-V"), 0, "ok", "")
            with patch.object(wave.subprocess, "run", return_value=completed) as run:
                self.assertIs(wave._run([sys.executable, "-V"], work), completed)
            argv, kwargs = run.call_args
            self.assertEqual(argv[0][0], str(Path(sys.executable).resolve()))
            self.assertFalse(kwargs["shell"])
            self.assertEqual(kwargs["cwd"], work.resolve())


if __name__ == "__main__":
    unittest.main()
