import ast
import sys
import unittest
from pathlib import Path

import yaml

from scripts.code_analysis.dependency_locks import install_command
from scripts.code_analysis.generate_operational_workflows import (
    coordinator,
    preferred_branch_analysis,
)


class OperationalWorkflowTests(unittest.TestCase):
    def test_coordinator_is_generated_and_fails_after_recording_terminal_state(self):
        generated = coordinator()
        checked_in = Path(".github/workflows/code-analysis-coordinator.yml").read_text(
            encoding="utf-8"
        )
        self.assertEqual(checked_in, generated)
        workflow = yaml.safe_load(generated)
        claim_outputs = workflow["jobs"]["claim"]["outputs"]
        self.assertIn("validation_code", claim_outputs)
        self.assertIn("validation_field", claim_outputs)
        publish_env = workflow["jobs"]["publish"]["steps"][-1]["env"]
        self.assertIn("QUEUE_EXECUTION_CHANNELS", publish_env)
        terminal = workflow["jobs"]["complete"]["steps"][0]["run"]
        self.assertLess(terminal.index("/api/internal/queue/complete"), terminal.index("exit 1"))
        self.assertIn('if [[ "$status" != published ]]', terminal)

    def test_preferred_branch_workflow_has_job_scoped_dispatch_permission(self):
        generated = preferred_branch_analysis()
        checked_in = Path(".github/workflows/preferred-branch-analysis.yml").read_text(
            encoding="utf-8"
        )
        self.assertEqual(checked_in, generated)
        workflow = yaml.safe_load(generated)
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        self.assertEqual(
            workflow["jobs"]["enqueue"]["permissions"],
            {"contents": "read", "actions": "write"},
        )


def _third_party_imports(entrypoint: str) -> set[str]:
    """Statically collect non-stdlib, non-repository modules reachable from an entrypoint."""
    seen: set[str] = set()
    third_party: set[str] = set()
    pending = [entrypoint]
    local = {path.stem for path in Path("scripts/code_analysis").glob("*.py")}
    while pending:
        module = pending.pop()
        if module in seen:
            continue
        seen.add(module)
        path = Path(module.replace(".", "/") + ".py")
        if not path.exists():
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module] + [f"{node.module}.{alias.name}" for alias in node.names]
            for name in names:
                top = name.split(".")[0]
                if top == "scripts":
                    pending.append(name)
                elif top not in sys.stdlib_module_names and top not in local:
                    third_party.add(top)
    return third_party


class PublicationDependencyTests(unittest.TestCase):
    def test_publish_job_installs_the_hash_locked_dependencies_before_running_the_service(self):
        steps = yaml.safe_load(coordinator())["jobs"]["publish"]["steps"]
        run_index = next(
            index for index, step in enumerate(steps)
            if "scripts.code_analysis.repository_service" in step.get("run", "")
        )
        installs = [
            index for index, step in enumerate(steps)
            if install_command("ci-py311") in step.get("run", "")
        ]
        self.assertEqual(len(installs), 1, "publish must install the reviewed ci lock exactly once")
        self.assertLess(installs[0], run_index)
        self.assertIn("--require-hashes", steps[installs[0]]["run"])

    def test_every_third_party_import_of_the_publication_entrypoint_is_in_the_installed_lock(self):
        lock = Path(".ci/python-locks/ci-py311.txt").read_text(encoding="utf-8").lower()
        distributions = {"yaml": "pyyaml"}
        imports = _third_party_imports("scripts.code_analysis.repository_service")
        self.assertIn("jsonschema", imports)
        for module in sorted(imports):
            distribution = distributions.get(module, module)
            self.assertRegex(lock, rf"(?m)^{distribution}==", f"{module} is imported but not locked")
