import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis.executable_surface import identity
from scripts.code_analysis.queue_contract import (
    main,
    scanner_target,
    workflow_definition_status,
)
from scripts.code_analysis.scanner_catalog import identity as scanner_catalog_identity
from scripts.code_analysis.repo_profiler import analysis_plan, from_tree, identity as repo_profile_identity


class QueueContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        cls.definition = identity(Path('.'), cls.head, ref=cls.head)

    def intent(self):
        request_id = "11111111-1111-4111-8111-111111111111"
        # Fixed sentinel verifies lease propagation; it is not accepted outside this in-memory test.
        lease_token = "lease-token"
        head = self.head
        definition = self.definition.copy()
        definition["workflows"] = self.definition["workflows"].copy()
        provenance = {"status": "pending_validation", "coordinator_head_sha": head,
                      "workflow_path": ".github/workflows/code-analysis-coordinator.yml",
                      "workflow_run_id": 123, "workflow_run_attempt": 2,
                      "approved_tooling_sha": "b" * 40,
                      "workflow_definition_sha": definition["sha"],
                      "workflow_definition_digest": definition["digest"],
                      "called_workflows": definition["workflows"]}
        return {"request_id": request_id, "generation": 4, "lease_token": lease_token,
                "workflow_provenance": provenance, "intent": {
            "schema_version": "analysis-request-v4", "request_id": request_id,
            "idempotency_key": request_id, "actor_id": 73,
            "execution_repository_id": 1360051890,
            "project_id": "1278177697", "source_repository": "combustrrr/Agentic-Kibana",
            "source_repository_id": 1278177697, "source_sha": "a" * 40, "target_sha": "a" * 40,
            "tooling_sha": "b" * 40, "workflow_definition": definition, "profile_digest": "c" * 64,
            "profile_mode": "portable", "selection": {"kind": "branch", "ref": "Testing"},
            "resolved_selection": {"repository": "combustrrr/Agentic-Kibana",
                                   "repository_id": 1278177697, "kind": "commit", "ref": "a" * 40},
            "scanner_catalog": scanner_catalog_identity(Path('.')),
            "source_capabilities": self.capabilities(),
            "requested_channels": ["semgrep"],
        }}

    @staticmethod
    def capabilities():
        inventory = {"schema_version": "source-capabilities-v1", "capabilities": ["repository"],
                     "evidence": {"repository": ["."]}, "file_count": 0}
        digest = hashlib.sha256(json.dumps(
            inventory, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        return {"schema_version": "source-capability-identity-v1",
                "inventory_schema_version": inventory["schema_version"], "digest": digest,
                "capabilities": inventory["capabilities"], "evidence": inventory["evidence"],
                "file_count": inventory["file_count"]}

    def test_claim_becomes_pinned_target_with_embedded_envelope(self):
        claim = self.intent()
        row = scanner_target(claim)
        self.assertEqual(row["head_sha"], "a" * 40)
        self.assertEqual(row["source_repository"], "combustrrr/Agentic-Kibana")
        self.assertEqual(row["queue_intent"]["workflow_provenance"], claim["workflow_provenance"])
        self.assertEqual(row["execution_channels"], ["semgrep"])
        self.assertEqual(row["sonar_organization"], "combustrrr")
        self.assertEqual(row["sonar_project_key"], "combustrrr_Agentic-Kibana-ci-v3")
        self.assertEqual(row["sonar_analysis_mode"], "ci_exact_revision")
        self.assertEqual(row["sonar_main_branch"], "Testing")

    def test_v5_claim_carries_a_digest_bound_profile_and_method_plan(self):
        claim = self.intent()
        intent = claim['intent']
        profile = from_tree([], {}, {'mode': 'portable'}, {
            'repository_id': intent['source_repository_id'],
            'full_name': intent['source_repository'],
            'sha': intent['source_sha'],
        })
        profile_identity = repo_profile_identity(profile)
        plan = analysis_plan([{
            'id': 'semgrep', 'layer': 'baseline', 'status': 'READY',
            'selected': True, 'required_capabilities': ['repository'],
            'reason': None, 'producer_lane': 'semgrep', 'evidence_source': 'DETERMINISTIC',
        }], profile_identity, ['semgrep'], profile_identity['digest'],
            intent['scanner_catalog']['digest'])
        intent.update(schema_version='analysis-request-v5', repo_profile=profile_identity,
                      analysis_plan=plan, source_capabilities={
                          **self.capabilities(), 'capabilities': profile_identity['capabilities'],
                          'evidence': profile_identity['capability_evidence'],
                      })
        inventory = {'schema_version': 'source-capabilities-v1',
                     'capabilities': intent['source_capabilities']['capabilities'],
                     'evidence': intent['source_capabilities']['evidence'], 'file_count': 0}
        intent['source_capabilities']['digest'] = hashlib.sha256(json.dumps(
            inventory, sort_keys=True, separators=(',', ':'), ensure_ascii=False
        ).encode()).hexdigest()

        row = scanner_target(claim)
        self.assertEqual(row['repo_profile']['digest'], profile_identity['digest'])
        self.assertEqual(row['analysis_plan']['digest'], plan['digest'])

        claim['intent']['analysis_plan']['phase_2a']['lanes'][0]['selected'] = False
        with self.assertRaisesRegex(ValueError, 'analysis plan digest'):
            scanner_target(claim)

    def test_incomplete_claim_retains_valid_lease_only_for_terminal_completion(self):
        claim = self.intent()
        claim['lease_token'] = '22222222-2222-4222-8222-222222222222'
        claim['intent'].pop('source_capabilities')
        with tempfile.TemporaryDirectory() as temporary:
            claim_path = Path(temporary) / 'claim.json'
            claim_path.write_text(json.dumps(claim), encoding='utf-8')
            output = Path(temporary) / 'github-output'
            with patch.object(sys, 'argv', ['queue_contract', str(claim_path)]), patch.dict(
                os.environ, GITHUB_OUTPUT=str(output)
            ), patch('builtins.print'):
                main()
            fields = dict(line.split('=', 1) for line in output.read_text(encoding='utf-8').splitlines())
        self.assertEqual(fields, {'request_id': claim['request_id'], 'generation': str(claim['generation']),
                                  'lease_token': claim['lease_token'], 'provenance_valid': 'false',
                                  'provenance_status': 'invalid', 'target': '{}'})

    def test_pre_promotion_old_tooling_remains_launchable_without_catalog_identity(self):
        claim = self.intent()
        claim['intent']['scanner_catalog'] = None
        row = scanner_target(claim)
        self.assertIsNone(row['scanner_catalog'])
        self.assertEqual(row['execution_channels'], ['semgrep'])

    def test_runtime_definition_mismatch_is_explicitly_invalid(self):
        claim = self.intent()
        claim["intent"]["workflow_definition"]["digest"] = "e" * 64
        claim["workflow_provenance"]["workflow_definition_digest"] = "e" * 64
        result = workflow_definition_status(
            claim, Path('.'), claim["workflow_provenance"]["coordinator_head_sha"])
        self.assertEqual(result["status"], "invalid")

    def test_runtime_definition_uses_immutable_commit_bytes(self):
        claim = self.intent()
        result = workflow_definition_status(
            claim, Path('.'), claim["workflow_provenance"]["coordinator_head_sha"])
        self.assertEqual(result["status"], "valid")
        self.assertEqual(result["observed_workflow_definition_digest"],
                         claim["intent"]["workflow_definition"]["digest"])

    def test_missing_definition_provenance_is_explicitly_unavailable(self):
        claim = self.intent()
        claim.pop("workflow_provenance")
        result = workflow_definition_status(
            claim, Path('.'), claim["intent"]["workflow_definition"]["sha"])
        self.assertEqual(result["status"], "unavailable")

    def test_each_project_has_a_trusted_sonar_identity(self):
        expected = {
            "1278177697": ("combustrrr/Agentic-Kibana", "combustrrr_Agentic-Kibana-ci-v3"),
            "1360051890": ("combustrrr/code-analysis-dashboard", "combustrrr_code-analysis-dashboard-ci-v4"),
        }
        for project_id, (repository, sonar_key) in expected.items():
            claim = self.intent()
            claim["intent"].update(project_id=project_id, source_repository=repository,
                                    source_repository_id=int(project_id))
            claim["intent"]["resolved_selection"].update(repository=repository,
                                                             repository_id=int(project_id))
            row = scanner_target(claim)
            self.assertEqual(row["sonar_organization"], "combustrrr")
            self.assertEqual(row["sonar_project_key"], sonar_key)

    def test_deferred_upstream_kavach_identity_is_rejected(self):
        claim = self.intent()
        claim["intent"].update(project_id="1267340546",
                               source_repository="ARYDESTROYER/Kavach-AgenticSOC",
                               source_repository_id=1267340546)
        claim["intent"]["resolved_selection"].update(
            repository="ARYDESTROYER/Kavach-AgenticSOC", repository_id=1267340546)
        with self.assertRaisesRegex(ValueError, "identity is not trusted"):
            scanner_target(claim)

    def test_unpinned_or_identity_changed_claim_fails_closed(self):
        claim = self.intent()
        claim["intent"]["resolved_selection"]["ref"] = "d" * 40
        with self.assertRaises(ValueError):
            scanner_target(claim)
        claim = self.intent()
        claim["intent"]["resolved_selection"]["repository_id"] = 1
        with self.assertRaises(ValueError):
            scanner_target(claim)


if __name__ == "__main__":
    unittest.main()
