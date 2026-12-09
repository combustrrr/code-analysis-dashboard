import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.code_analysis.repo_profiler import agent_context, from_checkout, from_tree, identity


class RepositoryProfilerTests(unittest.TestCase):
    def test_checkout_profile_records_languages_frameworks_and_infrastructure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "backend").mkdir()
            (root / "web").mkdir()
            (root / "deploy").mkdir()
            (root / ".github/workflows").mkdir(parents=True)
            (root / "backend/main.py").write_bytes(b"x" * 75)
            (root / "web/app.tsx").write_bytes(b"x" * 25)
            (root / "web/package.json").write_text('{"dependencies":{"react":"19"}}', encoding="utf-8")
            (root / "deploy/pod.yaml").write_text("apiVersion: v1\nkind: Pod\n", encoding="utf-8")
            (root / ".github/workflows/ci.yml").write_text("name: CI\n", encoding="utf-8")
            profile = from_checkout(root, {"mode": "portable"}, {"repository_id": 7, "full_name": "owner/repo", "sha": "a" * 40})
            self.assertEqual(sum(row["byte_ratio_ppm"] for row in profile["languages"]), 1_000_000)
            self.assertIn({"name": "React", "evidence": ["web/package.json"]}, profile["frameworks"])
            self.assertEqual(profile["infrastructure"]["kubernetes"], ["deploy/pod.yaml"])
            self.assertIn("surface:ui", profile["capabilities"])
            self.assertRegex(identity(profile)["digest"], r"^[a-f0-9]{64}$")
            self.assertNotIn("capability_evidence", agent_context(profile))
            self.assertEqual(agent_context(profile)["source_paths"],
                             ["backend/main.py", "web/app.tsx"])

    def test_unsafe_checkout_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "main.py").write_text("pass", encoding="utf-8")
            profile = from_checkout(root)
            self.assertEqual(profile["inventory"]["file_count"], 1)

    def test_launcher_and_checkout_profilers_have_identical_canonical_output(self):
        entries = [
            {"type": "blob", "path": "backend/main.py", "size": 75},
            {"type": "blob", "path": "backend/éclair.py", "size": 5},
            {"type": "blob", "path": "web/app.tsx", "size": 25},
            {"type": "blob", "path": "web/package.json", "size": 40},
            {"type": "blob", "path": "deploy/pod.yaml", "size": 20},
        ]
        texts = {"web/package.json": '{"dependencies":{"react":"19"}}',
                 "deploy/pod.yaml": "apiVersion: v1\nkind: Pod\n"}
        source = {"repository_id": 7, "full_name": "owner/repo", "sha": "a" * 40}
        expected = from_tree(entries, texts, {"mode": "portable"}, source)
        script = """import {agentContext,repoProfile} from './analysis-launcher/repo-profiler.mjs';
let raw='';for await(const chunk of process.stdin)raw+=chunk;const input=JSON.parse(raw);
const profile=repoProfile(input.entries,{profile:input.profile,manifest_text:input.texts,source:input.source});
process.stdout.write(JSON.stringify({profile,agent_context:agentContext(profile)}));"""
        completed = subprocess.run(["node", "--input-type=module", "-e", script], cwd=Path(__file__).resolve().parents[2],
                                   input=json.dumps({"entries": entries, "texts": texts, "profile": {"mode": "portable"}, "source": source}),
                                   text=True, encoding="utf-8", capture_output=True, check=True)
        observed = json.loads(completed.stdout)
        self.assertEqual(observed["profile"], expected)
        self.assertEqual(observed["agent_context"], agent_context(expected))


if __name__ == "__main__":
    unittest.main()
