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

    def test_incidental_agent_names_outside_dependency_manifests_are_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config/code-analysis").mkdir(parents=True)
            (root / ".github/semgrep-rules").mkdir(parents=True)
            (root / "docs").mkdir()
            (root / "generated").mkdir()
            content = '{"examples":["autogen","crewai","langchain","n8n"]}'
            (root / "config/code-analysis/proposal-tool-catalog.json").write_text(content, encoding="utf-8")
            (root / "config/code-analysis/repo-profile-rules.json").write_text(content, encoding="utf-8")
            (root / ".github/semgrep-rules/frameworks.yaml").write_text("patterns: [crewai, langchain]\n", encoding="utf-8")
            (root / "docs/agent-frameworks.md").write_text("autogen crewai langchain n8n\n", encoding="utf-8")
            (root / "generated/metadata.json").write_text(content, encoding="utf-8")

            profile = from_checkout(root)

            self.assertNotIn("surface:agentic-workflow", profile["capabilities"])
            self.assertFalse({"AutoGen", "CrewAI", "LangChain", "n8n"} &
                             {row["name"] for row in profile["frameworks"]})

    def test_structured_agent_dependencies_and_mcp_config_are_admitted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "web").mkdir()
            (root / "services").mkdir()
            (root / ".mcp").mkdir()
            (root / "web/package.json").write_text(
                '{"description":"n8n is only documentation","dependencies":{"crewai":"1"}}',
                encoding="utf-8",
            )
            (root / "services/requirements-agent.txt").write_text("langchain==1.0\n", encoding="utf-8")
            (root / ".mcp/config.json").write_text('{"mcpServers":{}}', encoding="utf-8")

            profile = from_checkout(root)

            self.assertIn("surface:agentic-workflow", profile["capabilities"])
            self.assertIn("surface:mcp", profile["capabilities"])
            self.assertTrue({"CrewAI", "LangChain"} <= {row["name"] for row in profile["frameworks"]})
            self.assertEqual(profile["capability_evidence"]["surface:agentic-workflow"],
                             [".mcp/config.json", "services/requirements-agent.txt", "web/package.json"])

    def test_scanner_benchmarks_do_not_admit_unrelated_repository_surfaces(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            benchmark = root / "tests/scanner_benchmark/held-out"
            (benchmark / "cpp").mkdir(parents=True)
            (benchmark / "cloudformation").mkdir()
            (benchmark / "models").mkdir()
            (benchmark / "openapi").mkdir()
            (benchmark / "cpp/safe.c").write_text("int main(void) { return 0; }", encoding="utf-8")
            (benchmark / "cloudformation/template.yaml").write_text(
                "Resources:\n  Bucket:\n    Type: AWS::S3::Bucket\n", encoding="utf-8")
            (benchmark / "models/clean.pkl").write_bytes(b"fixture")
            (benchmark / "openapi/openapi.yaml").write_text("openapi: 3.1.0\n", encoding="utf-8")
            (root / "app.py").write_text("print('real source')\n", encoding="utf-8")

            profile = from_checkout(root, {
                "mode": "code-analysis-dashboard",
                "capability_excluded_path_prefixes": [
                    "tests/scanner_benchmark/", "tests/scanner_fixtures/"
                ],
            })

            for capability in ("language:c-cpp", "artifact:cloudformation",
                               "artifact:ml-model", "api:openapi"):
                self.assertNotIn(capability, profile["capabilities"])
            self.assertEqual([row["name"] for row in profile["languages"]], ["python"])
            self.assertIn("4 file(s) were excluded", profile["limitations"][0])

    def test_fixture_shaped_paths_remain_visible_without_reviewed_project_exclusion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tests/scanner_fixtures").mkdir(parents=True)
            (root / "vendor").mkdir()
            (root / "tests/scanner_fixtures/model.pkl").write_bytes(b"fixture")
            (root / "tests/scanner_fixtures/Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
            (root / "vendor/native.c").write_text("int main(void) { return 0; }", encoding="utf-8")

            profile = from_checkout(root, {"mode": "portable"})

            for capability in ("artifact:ml-model", "artifact:dockerfile", "language:c-cpp"):
                self.assertIn(capability, profile["capabilities"])

    def test_reviewed_exclusions_precede_the_bounded_manifest_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            benchmark = root / "tests/scanner_benchmark"
            benchmark.mkdir(parents=True)
            for index in range(64):
                (benchmark / f"{index:03}.yaml").write_text("openapi: 3.1.0\n", encoding="utf-8")
            (root / "package.json").write_text('{"dependencies":{"react":"19"}}', encoding="utf-8")

            profile = from_checkout(root, {
                "mode": "code-analysis-dashboard",
                "capability_excluded_path_prefixes": ["tests/scanner_benchmark/"],
            })

            self.assertIn({"name": "React", "evidence": ["package.json"]}, profile["frameworks"])

    def test_launcher_and_checkout_profilers_have_identical_canonical_output(self):
        entries = [
            {"type": "blob", "path": "backend/main.py", "size": 75},
            {"type": "blob", "path": "backend/éclair.py", "size": 5},
            {"type": "blob", "path": "web/app.tsx", "size": 25},
            {"type": "blob", "path": "web/package.json", "size": 40},
            {"type": "blob", "path": "deploy/pod.yaml", "size": 20},
            {"type": "blob", "path": "config/catalog.json", "size": 20},
        ]
        texts = {"web/package.json": '{"dependencies":{"react":"19"}}',
                 "deploy/pod.yaml": "apiVersion: v1\nkind: Pod\n",
                 "config/catalog.json": '{"tools":["crewai","langchain","n8n"]}'}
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
        self.assertNotIn("surface:agentic-workflow", expected["capabilities"])


if __name__ == "__main__":
    unittest.main()
