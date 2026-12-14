import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis.operator_queue import preferred_intents
from scripts.code_analysis.capabilities import detect_paths
from scripts.code_analysis.scanner_catalog import applicable, contract_by_channel, identity as scanner_catalog_identity, security_quarantine_reason
from scripts.code_analysis.executable_surface import WORKFLOW_PATHS


class OperatorQueueTests(unittest.TestCase):
    def test_extension_selection_has_literal_absent_and_present_expectations(self):
        document = {
            'tooling_sha': 'a' * 40,
            'workflow_definition': {'schema_version': 'workflow-definition-v1', 'sha': 'a' * 40,
                                    'digest': 'b' * 64, 'workflows': {path: 'c' * 64 for path in WORKFLOW_PATHS}},
            'execution_repository': {'id': 1},
            'scanner_catalog': scanner_catalog_identity(Path('.')),
            'projects': [{'id': '7', 'source_repository': {'id': 9, 'full_name': 'owner/source'},
                          'preferred_branch': 'main', 'profile': {'mode': 'portable'},
                          'enabled_scanners': ['gitleaks', 'ext-shellcheck'], 'deferred_channels': {}}],
        }

        def selected(tree_path):
            def github(path):
                if path == 'repos/owner/source':
                    return {'id': 9, 'private': False}
                if path == 'repos/owner/source/branches/main':
                    return {'commit': {'sha': 'b' * 40}}
                return {'truncated': False, 'tree': [{'type': 'blob', 'path': tree_path}]}
            with patch.dict(os.environ, {'PROJECT_ID': ''}), patch(
                    'scripts.code_analysis.operator_queue.github', side_effect=github):
                return preferred_intents(document, 'c' * 40)[0]['requested_channels']

        self.assertEqual(selected('src/app.py'), ['gitleaks'])
        self.assertEqual(selected('scripts/check.sh'), ['ext-shellcheck', 'gitleaks'])

    def test_operator_and_launcher_share_capability_inventory_semantics(self):
        paths = ['.github/workflows/ci.yml', 'backend/app.py', 'frontend/package.json',
                 'scripts/check.sh', 'deploy/main.tf', 'Dockerfile', '.mcp/config.json',
                 'native/main.cpp', 'web/site.css', 'web/index.html', 'db/schema.sql',
                 'models/model.pkl', 'pnpm-lock.yaml', 'composer.lock', 'Gemfile.lock']
        profile = {'mode': 'portable', 'python_test_command': ['pytest']}
        script = "import('./analysis-launcher/profile-policy.mjs').then(m=>console.log(JSON.stringify(m.detectedCapabilities(JSON.parse(process.argv[1]),JSON.parse(process.argv[2])))))"
        launcher = json.loads(subprocess.check_output(
            ['node', '-e', script, json.dumps(paths), json.dumps(profile)], text=True))
        self.assertEqual(detect_paths(paths, profile), launcher)
        self.assertIn('artifact:composer-lockfile', launcher['capabilities'])
        self.assertIn('artifact:gem-lockfile', launcher['capabilities'])

    def test_preferred_branch_batch_is_explicit_and_serialized(self):
        workflow = Path('.github/workflows/preferred-branch-analysis.yml').read_text(encoding='utf-8')
        self.assertIn('workflow_dispatch:', workflow)
        self.assertNotIn('schedule:', workflow)
        self.assertNotIn('cron:', workflow)
        self.assertIn('group: preferred-branch-analysis', workflow)
        self.assertIn('cancel-in-progress: false', workflow)

    def test_public_preferred_analysis_includes_approved_vendor_lanes(self):
        document = {
            "tooling_sha": "a" * 40,
            "workflow_definition": {"schema_version": "workflow-definition-v1", "sha": "a" * 40,
                                    "digest": "b" * 64, "workflows": {path: "c" * 64 for path in WORKFLOW_PATHS}},
            "execution_repository": {"id": 1},
            "scanner_catalog": scanner_catalog_identity(Path('.')),
            "projects": [{
                "id": "7",
                "source_repository": {"id": 9, "full_name": "owner/source"},
                "preferred_branch": "main",
                "profile": {"mode": "portable"},
                "enabled_scanners": ["gitleaks", "snyk", "sonarqube-cloud", "coderabbit-ai-advisory"],
                "deferred_channels": {},
            }],
        }

        def github(path):
            if path == "repos/owner/source":
                return {"id": 9, "private": False}
            if path == "repos/owner/source/branches/main":
                return {"commit": {"sha": "b" * 40}}
            return {"truncated": False, "tree": [{"type": "blob", "path": "src/app.py"}]}

        with patch.dict(os.environ, {"PROJECT_ID": ""}), patch(
                "scripts.code_analysis.operator_queue.github", side_effect=github):
            intent = preferred_intents(document, "c" * 40)[0]

        self.assertEqual(intent["requested_channels"], ["gitleaks", "snyk", "sonarqube-cloud"])
        self.assertNotIn("coderabbit-ai-advisory", intent["requested_channels"])
        self.assertEqual(intent['source_capabilities']['capabilities'], ['language:any-codeql', 'language:python', 'repository'])
        self.assertEqual(intent['analysis_key']['source_capability_digest'], intent['source_capabilities']['digest'])

    def test_production_preferred_batch_submits_one_uniform_catalog(self):
        document = json.loads(Path('.github/code-analysis/projects.json').read_text(encoding='utf-8'))
        repositories = {
            project['source_repository']['full_name']: project['source_repository']['id']
            for project in document['projects']
        }

        def github(path):
            parts = path.split('/')
            full_name = '/'.join(parts[1:3])
            if len(parts) == 3:
                return {'id': repositories[full_name], 'private': False}
            if parts[3] == 'branches':
                return {'commit': {'sha': 'b' * 40}}
            if parts[3:5] == ['git', 'blobs']:
                return {'encoding': 'base64', 'content': 'eyJzY3JpcHRzIjp7InRlc3QiOiJ2aXRlc3QifX0='}
            return {'truncated': False, 'tree': [
                {'type': 'blob', 'path': '.github/workflows/ci.yml', 'sha': '1' * 40, 'size': 100},
                {'type': 'blob', 'path': 'src/app.py', 'sha': '2' * 40, 'size': 100},
                {'type': 'blob', 'path': 'package.json', 'sha': '3' * 40, 'size': 29},
            ]}

        with patch.dict(os.environ, {'PROJECT_ID': ''}), patch(
                'scripts.code_analysis.operator_queue.github', side_effect=github):
            intents = preferred_intents(document, 'c' * 40)

        requested = [set(intent['requested_channels']) for intent in intents]
        contracts = contract_by_channel()
        self.assertEqual(len(requested), len(document['projects']))
        for project, intent in zip(document['projects'], intents, strict=True):
            capabilities = set(intent['source_capabilities']['capabilities'])
            expected = {channel for channel in project['enabled_scanners']
                        if channel != 'coderabbit-ai-advisory'
                        and applicable(contracts[channel], capabilities)}
            self.assertEqual(set(intent['requested_channels']), expected)
            active_baseline = {channel for channel in document['scanner_catalog']['baseline_channels']
                               if not security_quarantine_reason(contracts[channel])}
            self.assertTrue(active_baseline <= expected)
            self.assertEqual(intent['schema_version'], 'analysis-request-v6')
            self.assertEqual(intent['repo_profile']['schema_version'], 'repo-profile-identity-v1')
            self.assertEqual(intent['analysis_plan']['schema_version'], 'analysis-plan-v1')
        self.assertTrue(all(intent['scanner_catalog'] == document['scanner_catalog'] for intent in intents))
        self.assertTrue(all(intent['analysis_key']['scanner_catalog_digest'] == document['scanner_catalog']['digest'] for intent in intents))


if __name__ == "__main__":
    unittest.main()
