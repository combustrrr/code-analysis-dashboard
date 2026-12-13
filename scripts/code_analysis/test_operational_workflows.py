import unittest
from pathlib import Path

import yaml

from scripts.code_analysis.generate_operational_workflows import (
    preferred_branch_analysis,
)


class OperationalWorkflowTests(unittest.TestCase):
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
