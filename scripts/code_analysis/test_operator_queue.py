import json
import os
import subprocess
import unittest
import yaml
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis.operator_queue import preferred_intents, resolve_operator_policy
from scripts.code_analysis.capabilities import detect_paths
from scripts.code_analysis.repo_profiler import profile_manifest_entries
from scripts.code_analysis.scanner_catalog import applicable, contract_by_channel, identity as scanner_catalog_identity, security_quarantine_reason
from scripts.code_analysis.executable_surface import WORKFLOW_PATHS


class OperatorQueueTests(unittest.TestCase):
    @staticmethod
    def operator_document(repo_ids=(9,), channels=('gitleaks',)):
        return {
            'tooling_sha': 'a' * 40,
            'workflow_definition': {'schema_version': 'workflow-definition-v1', 'sha': 'a' * 40,
                                    'digest': 'b' * 64,
                                    'workflows': {path: 'c' * 64 for path in WORKFLOW_PATHS}},
            'execution_repository': {'id': 1},
            'scanner_catalog': scanner_catalog_identity(Path('.')),
            'projects': [
                {'id': str(repo_id),
                 'source_repository': {'id': repo_id, 'full_name': f'owner/source-{repo_id}'},
                 'preferred_branch': 'main', 'profile': {'mode': 'portable'},
                 'enabled_scanners': list(channels), 'deferred_channels': {}}
                for repo_id in repo_ids
            ],
        }

    @staticmethod
    def github_inventory(path, tree=None):
        parts = path.split('/')
        repo_id = int(parts[2].rsplit('-', 1)[-1])
        if len(parts) == 3:
            return {'id': repo_id, 'private': False}
        if parts[3] == 'branches':
            return {'commit': {'sha': 'b' * 40}}
        return {'truncated': False, 'tree': tree or [{'type': 'blob', 'path': 'src/app.py'}]}

    def test_policy_subprocess_receives_no_github_credential(self):
        response = {'channels': [], 'policy': {'schema_version': 'scanner-policy-resolution-v1'}}
        completed = subprocess.CompletedProcess(('node',), 0, json.dumps(response), '')
        with patch.dict(os.environ, {'PATH': 'reviewed-path', 'GH_TOKEN': 'must-not-cross'}, clear=True), \
                patch('scripts.code_analysis.operator_queue.required_executable', return_value='node'), \
                patch('scripts.code_analysis.operator_queue.subprocess.run', return_value=completed) as run:
            self.assertEqual(resolve_operator_policy({'channels': []}), response)
        self.assertEqual(run.call_args.kwargs['env'], {'PATH': 'reviewed-path'})

    def test_policy_subprocess_timeout_is_a_project_scoped_validation_failure(self):
        with patch('scripts.code_analysis.operator_queue.required_executable', return_value='node'), \
                patch('scripts.code_analysis.operator_queue.subprocess.run',
                      side_effect=subprocess.TimeoutExpired('node', 20)), \
                self.assertRaisesRegex(ValueError, 'resolver was unavailable'):
            resolve_operator_policy({'channels': []})

    def test_operator_resolves_the_root_policy_with_the_launcher_engine(self):
        channels = [
            {'id': channel, 'layer': 'extended', 'status': 'READY', 'selectable': True,
             'default_selected': True, 'blocker': None, 'required_capabilities': ['repository']}
            for channel in ('ext-basedpyright', 'ext-pytype', 'ext-type-coverage',
                            'ext-governed-ai-reviewer', 'github-secret-protection-posture', 'gitleaks')
        ]
        resolved = resolve_operator_policy({
            'policy_text': Path('.code-analysis.yml').read_text(encoding='utf-8'),
            'policy_present': True,
            'channels': channels,
            'mandatory_channels': [],
            'repository_private': False,
        })
        by_id = {row['id']: row for row in resolved['channels']}
        for channel in ('ext-basedpyright', 'ext-pytype', 'ext-type-coverage'):
            self.assertEqual(by_id[channel]['status'], 'POLICY_DISABLED')
            self.assertFalse(by_id[channel]['default_selected'])
        for channel in ('ext-governed-ai-reviewer', 'github-secret-protection-posture'):
            self.assertTrue(by_id[channel]['selectable'])
            self.assertFalse(by_id[channel]['default_selected'])
        self.assertTrue(by_id['gitleaks']['default_selected'])

    def test_operator_manifest_selection_excludes_reviewed_fixture_paths_before_bound(self):
        entries = [
            {"type": "blob", "path": f"tests/scanner_benchmark/{index:03}.yaml", "size": 20}
            for index in range(64)
        ]
        entries.append({"type": "blob", "path": "package.json", "size": 20})
        selected = profile_manifest_entries(entries, {
            "mode": "code-analysis-dashboard",
            "capability_excluded_path_prefixes": ["tests/scanner_benchmark/"],
        })
        self.assertEqual([row["path"] for row in selected], ["package.json"])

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

    def test_invalid_project_policy_does_not_block_following_sibling(self):
        document = self.operator_document((9, 10))
        calls = 0
        def policy(payload):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ValueError('invalid policy\n::warning injection')
            return {'channels': payload['channels'], 'policy': {'schema_version': 'scanner-policy-resolution-v1'}}

        failures = []
        with patch.dict(os.environ, {'PROJECT_ID': ''}), \
                patch('scripts.code_analysis.operator_queue.github', side_effect=self.github_inventory), \
                patch('scripts.code_analysis.operator_queue.resolve_operator_policy', side_effect=policy):
            intents = preferred_intents(document, 'c' * 40, failures)
        self.assertEqual([intent['project_id'] for intent in intents], ['10'])
        self.assertEqual(failures, [{'project_id': '9', 'error': 'invalid policy :warning injection'}])

    def test_targeted_policy_rejection_preserves_the_exact_failure(self):
        document = self.operator_document((9, 10))
        failures = []
        with patch.dict(os.environ, {'PROJECT_ID': '9'}), \
                patch('scripts.code_analysis.operator_queue.github',
                      side_effect=self.github_inventory) as github, \
                patch('scripts.code_analysis.operator_queue.resolve_operator_policy',
                      side_effect=ValueError('unknown scanner ext-missing')):
            self.assertEqual(preferred_intents(document, 'c' * 40, failures), [])
        self.assertEqual(failures, [{'project_id': '9', 'error': 'unknown scanner ext-missing'}])
        requested_paths = [call.args[0] for call in github.call_args_list]
        self.assertTrue(requested_paths)
        self.assertTrue(all(path.startswith('repos/owner/source-9') for path in requested_paths))
        self.assertFalse(any(path.startswith('repos/owner/source-10') for path in requested_paths))

    def test_empty_default_policy_isolated_before_valid_sibling_admission(self):
        document = self.operator_document((9, 10))
        calls = 0
        def policy(payload):
            nonlocal calls
            calls += 1
            channels = [{**row, 'selectable': calls > 1, 'default_selected': calls > 1}
                        for row in payload['channels']]
            return {'channels': channels, 'policy': {'schema_version': 'scanner-policy-resolution-v1'}}

        failures = []
        with patch.dict(os.environ, {'PROJECT_ID': ''}), \
                patch('scripts.code_analysis.operator_queue.github', side_effect=self.github_inventory), \
                patch('scripts.code_analysis.operator_queue.resolve_operator_policy', side_effect=policy):
            intents = preferred_intents(document, 'c' * 40, failures)
        self.assertEqual([intent['project_id'] for intent in intents], ['10'])
        self.assertEqual(failures, [{
            'project_id': '9',
            'error': 'resolved repository policy has no usable default scanner channel',
        }])

    def test_oversized_repository_policy_fails_before_admission(self):
        document = self.operator_document()
        tree = [
            {'type': 'blob', 'path': '.code-analysis.yml', 'size': 1_000_001, 'sha': '1' * 40},
            {'type': 'blob', 'path': 'src/app.py', 'size': 20, 'sha': '2' * 40},
        ]

        failures = []
        with patch.dict(os.environ, {'PROJECT_ID': ''}), \
                patch('scripts.code_analysis.operator_queue.github',
                      side_effect=lambda path: self.github_inventory(path, tree)):
            self.assertEqual(preferred_intents(document, 'c' * 40, failures), [])
        self.assertEqual(failures[0]['project_id'], '9')
        self.assertIn('bounded manifest limit', failures[0]['error'])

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
        workflow_document = yaml.safe_load(workflow)
        admission_script = workflow_document['jobs']['enqueue']['steps'][-1]['run']
        self.assertIn('workflow_dispatch:', workflow)
        self.assertNotIn('schedule:', workflow)
        self.assertNotIn('cron:', workflow)
        self.assertIn('group: preferred-branch-analysis', workflow)
        self.assertIn('cancel-in-progress: false', workflow)
        self.assertIn('Install locked policy resolver dependencies', workflow)
        self.assertIn('npm ci --ignore-scripts --prefix analysis-launcher', workflow)
        self.assertIn('path=$(python -m scripts.code_analysis.operator_queue)', workflow)
        self.assertNotIn('echo "path=$(python', workflow)
        self.assertIn('--data-binary "@${request_path}"', admission_script)
        self.assertNotIn('--argjson request', admission_script)
        self.assertLess(admission_script.index('Preferred-branch policy rejected'), admission_script.index('curl --silent'))

    def test_public_preferred_analysis_excludes_quarantined_vendor_lanes(self):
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

        self.assertEqual(intent["requested_channels"], ["gitleaks", "sonarqube-cloud"])
        self.assertNotIn("snyk", intent["requested_channels"])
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
                        and channel not in {'ext-governed-ai-reviewer', 'github-secret-protection-posture'}
                        and applicable(contracts[channel], capabilities)}
            self.assertEqual(set(intent['requested_channels']), expected)
            active_baseline = {channel for channel in document['scanner_catalog']['baseline_channels']
                               if not security_quarantine_reason(contracts[channel])
                               and channel != 'github-secret-protection-posture'}
            self.assertTrue(active_baseline <= expected)
            self.assertEqual(intent['schema_version'], 'analysis-request-v6')
            self.assertEqual(intent['repo_profile']['schema_version'], 'repo-profile-identity-v1')
            self.assertEqual(intent['analysis_plan']['schema_version'], 'analysis-plan-v1')
            self.assertEqual(intent['analysis_plan']['policy']['schema_version'], 'scanner-policy-resolution-v1')
        self.assertTrue(all(intent['scanner_catalog'] == document['scanner_catalog'] for intent in intents))
        self.assertTrue(all(intent['analysis_key']['scanner_catalog_digest'] == document['scanner_catalog']['digest'] for intent in intents))


if __name__ == "__main__":
    unittest.main()
