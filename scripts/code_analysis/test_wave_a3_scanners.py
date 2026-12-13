import io
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis.adapters import wave_a3_scanners as wave
from scripts.code_analysis.capabilities import detect, detect_paths
from scripts.code_analysis.scanner_catalog import applicable, contract_by_channel

FIXTURES = Path("tests/scanner_fixtures/wave_a3")


class WaveA3ScannerTests(unittest.TestCase):
    def value(self, name: str):
        return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))

    def test_native_formats_produce_canonical_sanitized_findings(self):
        results = {
            "agentic-radar": wave.parse_agentic_radar(self.value("agentic-radar")),
            "ansible-lint": wave.parse_ansible_lint(self.value("ansible-lint")),
            "cfn-nag": wave.parse_cfn_nag(self.value("cfn-nag")),
            "dockle": wave.parse_dockle(self.value("dockle")),
            "kubeaudit": wave.parse_kubeaudit(self.value("kubeaudit")),
            "kubent": wave.parse_kubent(self.value("kubent")),
            "kubescape": wave.parse_kubescape(self.value("kubescape")),
            "terrascan": wave.parse_terrascan(self.value("terrascan")),
            "modelscan": wave.parse_modelscan(self.value("modelscan")),
            "cosign": wave.parse_verification(
                self.value("cosign"), "cosign", ".code-analysis/signed-containers.json"
            ),
            "slsa": wave.parse_verification(
                self.value("slsa-verifier"),
                "slsa-verifier",
                ".code-analysis/slsa-targets.json",
            ),
        }
        required = {
            "rule_id",
            "file",
            "start_line",
            "end_line",
            "message",
            "severity",
            "category",
        }
        self.assertEqual(len(results), len(wave.CHANNEL_TO_PIN))
        for scanner, findings in results.items():
            with self.subTest(scanner=scanner):
                self.assertEqual(len(findings), 1)
                self.assertLessEqual(required, set(findings[0]))
                self.assertNotIn("secret-value", json.dumps(findings).lower())

    def test_channels_have_exact_capability_gates(self):
        contracts = contract_by_channel()
        for channel, capability in wave.CAPABILITIES.items():
            with self.subTest(channel=channel):
                self.assertEqual(contracts[channel]["capabilities"], [capability])
                self.assertTrue(
                    applicable(contracts[channel], {"repository", capability})
                )
                self.assertFalse(applicable(contracts[channel], {"repository"}))

    def test_checkout_detector_proves_wave_a3_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "roles/api/tasks").mkdir(parents=True)
            (root / "roles/api/tasks/main.yml").write_text(
                "- name: run\n  debug: {}\n", encoding="utf-8"
            )
            (root / "k8s.yaml").write_text(
                "apiVersion: v1\nkind: Pod\n", encoding="utf-8"
            )
            (root / "template.yaml").write_text(
                "AWSTemplateFormatVersion: '2010-09-09'\nResources: {}\n",
                encoding="utf-8",
            )
            (root / "main.tf").write_text("terraform {}\n", encoding="utf-8")
            (root / "model.onnx").write_bytes(b"fixture")
            (root / "requirements.txt").write_text("langgraph==1\n", encoding="utf-8")
            (root / ".code-analysis").mkdir()
            (root / ".code-analysis/shipping-images.json").write_text(
                "[]", encoding="utf-8"
            )
            (root / ".code-analysis/signed-containers.json").write_text(
                "[]", encoding="utf-8"
            )
            (root / ".code-analysis/slsa-targets.json").write_text(
                "[]", encoding="utf-8"
            )
            capabilities = set(detect(root)["capabilities"])
            self.assertLessEqual(set(wave.CAPABILITIES.values()), capabilities)

    def test_ansible_content_detection_uses_exact_bounded_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            playbook = root / "deployment.yml"
            playbook.write_text(" " * 100_000 + "- hosts: all\n", encoding="utf-8")
            prose = root / "notes.yml"
            prose.write_text("description: hosts: is only prose\n", encoding="utf-8")

            self.assertTrue(wave._ansible(playbook))
            self.assertFalse(wave._ansible(prose))
            self.assertIn("artifact:ansible", detect(root)["capabilities"])

    def test_path_only_detector_and_launcher_can_detect_standard_artifacts(self):
        paths = [
            "roles/api/tasks/main.yml",
            "infra/template.yaml",
            "k8s/deployment.yaml",
            "main.tf",
            "models/model.onnx",
            ".code-analysis/shipping-images.json",
            ".code-analysis/signed-containers.json",
            "dist/app.intoto.jsonl",
        ]
        detected = detect_paths(paths)["capabilities"]
        for capability in (
            "artifact:ansible",
            "artifact:ml-model",
            "artifact:shipping-image",
            "artifact:signed-container",
            "artifact:provenance",
            "surface:iac",
        ):
            self.assertIn(capability, detected)

    def test_non_applicable_reasons_are_exact_and_stable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for channel, reason in wave.CAPABILITY_REASONS.items():
                with self.subTest(channel=channel):
                    self.assertFalse(wave._applicable(channel, root))
                    self.assertTrue(reason.endswith("."))

    def test_descriptor_rejects_unbounded_or_non_object_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".code-analysis").mkdir()
            (root / ".code-analysis/signed-containers.json").write_text(
                '["bad"]', encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                wave._descriptor(root, "signed-containers.json")

    def test_pin_manifest_is_complete_and_immutable(self):
        self.assertEqual(
            set(wave.CHANNEL_TO_PIN.values()),
            set(wave.PINS) - {"schema_version", "python_lock"},
        )
        encoded = json.dumps(wave.PINS, sort_keys=True)
        self.assertNotIn("latest", encoded.lower())
        for digest in self._digests(wave.PINS):
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
        for key in ("agentic_radar", "ansible_lint", "modelscan"):
            self.assertRegex(wave.PINS[key]["commit"], r"^[0-9a-f]{40}$")

    def _digests(self, value: object) -> list[str]:
        if isinstance(value, dict):
            return ([str(value["sha256"])] if "sha256" in value else []) + [
                digest for nested in value.values() for digest in self._digests(nested)
            ]
        if isinstance(value, list):
            return [digest for nested in value for digest in self._digests(nested)]
        return []

    def test_native_paths_cannot_escape_checkout(self):
        source = Path.cwd()
        self.assertEqual(
            wave.normalize_file(source / "infra/main.tf", source), "infra/main.tf"
        )
        with self.assertRaises(ValueError):
            wave.normalize_file("../outside.txt", source)

    def test_retained_native_evidence_excludes_unreviewed_scanner_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            request = root / "request.json"
            output = root / "result.json"
            request.write_text(
                json.dumps(
                    {
                        "channel": "ext-modelscan",
                        "target": {
                            "source_repository": "owner/repo",
                            "head_sha": "a" * 40,
                        },
                    }
                ),
                encoding="utf-8",
            )
            finding = wave._finding(
                "rule", "model.onnx", 1, "bounded finding", "HIGH", "ML_MODEL"
            )
            argv = [
                "wave-a3",
                "--request",
                str(request),
                "--output",
                str(output),
                "--source",
                str(source),
            ]
            with (
                patch.object(sys, "argv", argv),
                patch.object(wave, "_applicable", return_value=True),
                patch.object(
                    wave,
                    "_scan",
                    return_value=(
                        [finding],
                        "1.0.0",
                        {"provider_token": "secret-value"},
                    ),
                ),
            ):
                wave.main()
            retained = (root / "native.json").read_text(encoding="utf-8")
            self.assertNotIn("secret-value", retained)
            self.assertIn("bounded finding", retained)

    def test_archive_extraction_rejects_traversal_and_links(self):
        for member in ("../outside", "safe-link"):
            with (
                self.subTest(member=member),
                tempfile.TemporaryDirectory() as directory,
            ):
                stream = io.BytesIO()
                with tarfile.open(fileobj=stream, mode="w:gz") as archive:
                    info = tarfile.TarInfo(member)
                    if member == "safe-link":
                        info.type, info.linkname = tarfile.SYMTYPE, "target"
                    else:
                        info.size = 1
                    archive.addfile(info, None if info.issym() else io.BytesIO(b"x"))
                with self.assertRaises(ValueError):
                    wave._extract(stream.getvalue(), Path(directory))

    def test_process_boundary_is_absolute_allowlisted_and_shell_free(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            executable = work / ("python.exe" if sys.platform == "win32" else "python")
            executable.write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                wave._reviewed_command(["python", "-V"], work)
            with self.assertRaises(ValueError):
                wave._reviewed_command([str(executable), "unsafe\nargument"], work)
            completed = subprocess.CompletedProcess(
                (str(executable), "-V"), 0, "ok", ""
            )
            with patch.object(wave.subprocess, "run", return_value=completed) as run:
                self.assertIs(wave._run([str(executable), "-V"], work), completed)
            self.assertFalse(run.call_args.kwargs["shell"])


if __name__ == "__main__":
    unittest.main()
