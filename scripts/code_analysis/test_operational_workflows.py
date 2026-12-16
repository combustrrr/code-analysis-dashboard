import unittest
from pathlib import Path

import yaml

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
