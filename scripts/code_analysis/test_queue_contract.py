import copy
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
    MAX_COORDINATOR_TARGET_BYTES,
    MAX_QUEUE_INTENT_BYTES,
    QueueContractValidationError,
    decode_queue_intent,
    encode_queue_intent,
    main,
    scanner_target,
    workflow_definition_status,
)
from scripts.code_analysis.scanner_catalog import identity as scanner_catalog_identity
from scripts.code_analysis.repo_profiler import analysis_plan, from_tree, identity as repo_profile_identity
from scripts.code_analysis.scan_identity import build as build_scan_identity
from scripts.code_analysis.source_identity import restore_target_capabilities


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
        catalog = scanner_catalog_identity(Path('.'))
        profile_identity = repo_profile_identity(from_tree([], {}, {'mode': 'portable'}, {
            'repository_id': 1278177697, 'full_name': 'combustrrr/Agentic-Kibana', 'sha': 'a' * 40,
        }))
        capabilities = {**self.capabilities(), 'capabilities': profile_identity['capabilities'],
                        'evidence': profile_identity['capability_evidence']}
        inventory = {'schema_version': 'source-capabilities-v1',
                     'capabilities': capabilities['capabilities'],
                     'evidence': capabilities['evidence'], 'file_count': 0}
        capabilities['digest'] = hashlib.sha256(json.dumps(
            inventory, sort_keys=True, separators=(',', ':'), ensure_ascii=False
        ).encode()).hexdigest()
        plan = analysis_plan([{
            'id': 'gitleaks', 'layer': 'baseline', 'status': 'READY',
            'selected': True, 'required_capabilities': ['repository'],
            'reason': None, 'producer_lane': 'gitleaks', 'evidence_source': 'DETERMINISTIC',
        }], profile_identity, ['gitleaks'], profile_identity['digest'], catalog['digest'])
        scan_identity = build_scan_identity(1278177697, 'Testing', 0, 'a' * 40)
        intent = {
            "schema_version": "analysis-request-v6", "request_id": request_id,
            "idempotency_key": request_id, "actor_id": 73,
            "execution_repository_id": 1360051890,
            "project_id": "1278177697", "source_repository": "combustrrr/Agentic-Kibana",
            "source_repository_id": 1278177697, "source_sha": "a" * 40, "target_sha": "a" * 40,
            "tooling_sha": "b" * 40, "workflow_definition": definition, "profile_digest": "c" * 64,
            "profile_mode": "portable", "selection": {"kind": "branch", "ref": "Testing"},
            "resolved_selection": {"repository": "combustrrr/Agentic-Kibana",
                                   "repository_id": 1278177697, "kind": "commit", "ref": "a" * 40},
            "scanner_catalog": catalog, "repo_profile": profile_identity,
            "analysis_plan": plan, "source_capabilities": capabilities,
            "scan_identity": scan_identity,
            "requested_channels": ["gitleaks"],
        }
        intent['analysis_key'] = {
            'project_id': intent['project_id'],
            'source_repository_id': intent['source_repository_id'],
            'target_sha': intent['target_sha'],
            'tooling_sha': intent['tooling_sha'],
            'scan_identity_key': scan_identity['key'],
            'workflow_definition_digest': definition['digest'],
            'scanner_catalog_digest': catalog['digest'],
            'repo_profile_digest': profile_identity['digest'],
            'analysis_plan_digest': plan['digest'],
            'source_capability_digest': capabilities['digest'],
            'profile_digest': intent['profile_digest'],
        }
        return {"request_id": request_id, "generation": 4, "lease_token": lease_token,
                "workflow_provenance": provenance, "intent": intent}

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

    def pr_capability_claim(self):
        claim = self.intent()
        intent = claim['intent']
        intent['selection'] = {'kind': 'pr', 'ref': '410'}
        intent['pr_context'] = {
            'number': 410,
            'head_repository': intent['source_repository'],
            'head_repository_id': intent['source_repository_id'],
            'head_branch': 'feat/scanner-portfolio-kotlin',
            'head_sha': intent['source_sha'],
            'base_repository': intent['source_repository'],
            'base_branch': 'main',
            'base_sha': 'd' * 40,
        }
        identity = build_scan_identity(
            intent['source_repository_id'], intent['pr_context']['head_branch'],
            intent['pr_context']['number'], intent['source_sha'])
        intent['scan_identity'] = identity
        intent['analysis_key']['scan_identity_key'] = identity['key']
        capabilities = intent['source_capabilities']
        capabilities['capabilities'] = sorted([*capabilities['capabilities'], 'target:pull-request'])
        capabilities['evidence'] = {**capabilities['evidence'],
                                    'target:pull-request': ['pull-request:410']}
        inventory = {'schema_version': capabilities['inventory_schema_version'],
                     'capabilities': capabilities['capabilities'],
                     'evidence': capabilities['evidence'], 'file_count': capabilities['file_count']}
        capabilities['digest'] = hashlib.sha256(json.dumps(
            inventory, sort_keys=True, separators=(',', ':'), ensure_ascii=False
        ).encode()).hexdigest()
        intent['analysis_key']['source_capability_digest'] = capabilities['digest']
        return claim

    def test_claim_becomes_pinned_target_with_embedded_envelope(self):
        claim = self.intent()
        row = scanner_target(claim)
        self.assertEqual(row["kind"], "branch")
        self.assertEqual(row["branch"], "Testing")
        self.assertEqual(row["id"], "82ae4ef624596f4586a5627c")
        self.assertEqual(row["head_sha"], "a" * 40)
        self.assertEqual(row["source_repository"], "combustrrr/Agentic-Kibana")
        decoded = decode_queue_intent(row["queue_intent_envelope"])
        self.assertEqual(decoded["workflow_provenance"], claim["workflow_provenance"])
        self.assertNotIn("queue_intent", row)
        self.assertNotIn("repo_profile", row)
        self.assertNotIn("analysis_plan", row)
        self.assertEqual(row["execution_channels"], ["gitleaks"])
        self.assertEqual(row["sonar_organization"], "combustrrr")
        self.assertEqual(row["sonar_project_key"], "combustrrr_Agentic-Kibana-ci-v3")
        self.assertEqual(row["sonar_analysis_mode"], "ci_exact_revision")
        self.assertEqual(row["sonar_main_branch"], "Testing")

    def test_security_quarantined_channel_is_rejected_before_execution(self):
        claim = self.intent()
        claim["intent"]["requested_channels"] = ["gitleaks", "snyk"]
        claim["claimed_channels"] = ["gitleaks", "snyk"]

        with self.assertRaises(QueueContractValidationError) as raised:
            scanner_target(claim)

        self.assertEqual(raised.exception.code, "security_quarantine")
        self.assertEqual(raised.exception.field, "intent.requested_channels")

    def test_pr_claim_preserves_canonical_pr_identity_while_checkout_is_pinned(self):
        claim = self.intent()
        intent = claim['intent']
        intent['selection'] = {'kind': 'pr', 'ref': '410'}
        intent['pr_context'] = {
            'number': 410,
            'head_repository': intent['source_repository'],
            'head_repository_id': intent['source_repository_id'],
            'head_branch': 'feat/scanner-portfolio-kotlin',
            'base_repository': intent['source_repository'],
            'base_branch': 'main',
            'base_sha': 'd' * 40,
        }
        identity = build_scan_identity(
            intent['source_repository_id'], intent['pr_context']['head_branch'],
            intent['pr_context']['number'], intent['source_sha'])
        intent['scan_identity'] = identity
        intent['analysis_key']['scan_identity_key'] = identity['key']

        row = scanner_target(claim)

        self.assertEqual(row['kind'], 'pr')
        self.assertEqual(row['pr'], 410)
        self.assertEqual(row['branch'], 'feat/scanner-portfolio-kotlin')
        self.assertEqual(row['base_branch'], 'main')
        self.assertEqual(row['base_sha'], 'd' * 40)
        self.assertEqual(row['scan_identity'], identity)
        self.assertEqual(row['pr_context'], intent['pr_context'])

    def test_reconstructed_pr_target_restores_pull_request_capability(self):
        claim = self.pr_capability_claim()
        intent = claim['intent']
        row = scanner_target(claim)
        runtime = self.capabilities()
        restored = restore_target_capabilities(row, intent, runtime)

        self.assertEqual(row['kind'], 'pr')
        self.assertEqual(row['pr'], 410)
        self.assertEqual(row['pr_context'], intent['pr_context'])
        self.assertIn('target:pull-request', restored['capabilities'])
        self.assertEqual(restored['evidence']['target:pull-request'], ['pull-request:410'])

    def test_reconstructed_pr_target_rejects_every_canonical_identity_mismatch(self):
        claim = self.pr_capability_claim()
        row = scanner_target(claim)
        intent = claim['intent']
        identity = intent['scan_identity']
        mutations = {
            'selection kind': lambda target, envelope: envelope['selection'].update(kind='branch'),
            'positive integer PR number': lambda target, envelope: envelope['pr_context'].update(number='410'),
            'target kind': lambda target, envelope: target.update(kind='branch'),
            'target PR number': lambda target, envelope: target.update(pr=411),
            'target nested PR context': lambda target, envelope: target['pr_context'].update(base_sha='e' * 40),
            'identity PR number': lambda target, envelope: envelope.update(scan_identity=build_scan_identity(
                identity['repo_id'], identity['branch_name'], 411, identity['head_sha'])),
            'identity branch': lambda target, envelope: envelope.update(scan_identity=build_scan_identity(
                identity['repo_id'], 'other-branch', identity['pr_number'], identity['head_sha'])),
            'identity head SHA': lambda target, envelope: envelope.update(scan_identity=build_scan_identity(
                identity['repo_id'], identity['branch_name'], identity['pr_number'], 'c' * 40)),
            'target head SHA': lambda target, envelope: target.update(head_sha='c' * 40),
        }

        for label, mutate in mutations.items():
            with self.subTest(field=label):
                invalid_row = copy.deepcopy(row)
                invalid_intent = copy.deepcopy(intent)
                runtime = self.capabilities()
                mutate(invalid_row, invalid_intent)
                with self.assertRaisesRegex(ValueError, 'canonical scan identity|no longer proves'):
                    restore_target_capabilities(invalid_row, invalid_intent, runtime)
                self.assertNotIn('target:pull-request', runtime['capabilities'])
                self.assertNotIn('target:pull-request', runtime['evidence'])

    def test_branch_target_cannot_restore_pull_request_capability(self):
        claim = self.intent()
        row = scanner_target(claim)
        claim['intent']['source_capabilities']['capabilities'].append('target:pull-request')
        with self.assertRaisesRegex(ValueError, 'no longer proves'):
            restore_target_capabilities(row, claim['intent'], self.capabilities())

    def test_commit_claim_preserves_detached_commit_identity(self):
        claim = self.intent()
        intent = claim['intent']
        intent['selection'] = {'kind': 'commit', 'ref': intent['source_sha']}
        identity = build_scan_identity(
            intent['source_repository_id'], intent['source_sha'], 0, intent['source_sha'])
        intent['scan_identity'] = identity
        intent['analysis_key']['scan_identity_key'] = identity['key']

        row = scanner_target(claim)

        self.assertEqual(row['kind'], 'commit')
        self.assertEqual(row['branch'], intent['source_sha'])
        self.assertIsNone(row['pr'])
        self.assertEqual(row['scan_identity'], identity)

    def test_v6_claim_carries_a_digest_bound_profile_and_method_plan(self):
        claim = self.intent()
        intent = claim['intent']
        row = scanner_target(claim)
        decoded = decode_queue_intent(row['queue_intent_envelope'])
        self.assertEqual(decoded['repo_profile']['digest'], intent['repo_profile']['digest'])
        self.assertEqual(decoded['analysis_plan']['digest'], intent['analysis_plan']['digest'])

        claim['intent']['analysis_plan']['phase_2a']['lanes'][0]['selected'] = False
        with self.assertRaisesRegex(QueueContractValidationError,
                                    'digest_mismatch:intent.analysis_plan.digest'):
            scanner_target(claim)

    def test_resolved_policy_requires_locked_scanners_and_is_digest_bound(self):
        claim = self.intent()
        intent = claim['intent']
        plan = intent['analysis_plan']
        plan['policy'] = {
            'schema_version': 'scanner-policy-resolution-v1',
            'evaluation_date': '2026-12-15',
            'source': {'path': '.code-analysis.yml', 'state': 'valid',
                       'digest': 'd' * 64, 'schema_version': 'repo-policy-v1'},
            'repository_private': False,
            'organization': {'revision': 1, 'mandatory_channels': ['gitleaks'],
                             'private_repo_usage_tiers': ['free_oss'],
                             'ai_default_enabled': False},
            'overrides': {'schema_version': 'repo-policy-v1', 'disabled_scanners': [],
                          'enabled_scanners': [], 'scanner_options': {},
                          'pr_diff_ratchet': {'enabled': False, 'mode': 'advisory',
                                              'severity_threshold': 'high',
                                              'exclude_paths': [], 'reason': None}},
            'decisions': [{'scanner_id': 'gitleaks', 'channel': 'gitleaks',
                           'decision': 'org_locked', 'reason': 'Mandatory baseline.',
                           'org_locked': True, 'expires_at': None, 'options': None}],
        }
        plan['digest'] = hashlib.sha256(json.dumps(
            {key: value for key, value in plan.items() if key != 'digest'},
            sort_keys=True, separators=(',', ':'), ensure_ascii=False,
        ).encode()).hexdigest()
        intent['analysis_key']['analysis_plan_digest'] = plan['digest']
        scanner_target(claim)
        intent['requested_channels'] = []
        plan['phase_2a']['lanes'][0]['selected'] = False
        plan['digest'] = hashlib.sha256(json.dumps(
            {key: value for key, value in plan.items() if key != 'digest'},
            sort_keys=True, separators=(',', ':'), ensure_ascii=False,
        ).encode()).hexdigest()
        intent['analysis_key']['analysis_plan_digest'] = plan['digest']
        with self.assertRaisesRegex(QueueContractValidationError,
                                    'guardrail_violation:intent.requested_channels'):
            scanner_target(claim)

    def test_queue_intent_handoff_is_deterministic_bounded_and_digest_checked(self):
        intent = self.intent()['intent']
        first = encode_queue_intent(intent)
        self.assertEqual(first, encode_queue_intent(intent))
        self.assertEqual(decode_queue_intent(first), intent)

        damaged = first.copy()
        damaged['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'digest'):
            decode_queue_intent(damaged)

        trailing = first.copy()
        trailing['payload'] += 'AAAA'
        with self.assertRaisesRegex(ValueError, 'canonical|invalid'):
            decode_queue_intent(trailing)

        legacy = first.copy()
        legacy['schema_version'] = 'analysis-request-v5'
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            decode_queue_intent(legacy)

        oversized = {'schema_version': 'analysis-request-v6',
                     'padding': 'x' * MAX_QUEUE_INTENT_BYTES}
        with self.assertRaisesRegex(ValueError, 'exceeds'):
            encode_queue_intent(oversized)

    def test_emitted_coordinator_target_stays_below_runner_environment_limit(self):
        claim = self.intent()
        claim['lease_token'] = '22222222-2222-4222-8222-222222222222'
        with tempfile.TemporaryDirectory() as temporary:
            claim_path = Path(temporary) / 'claim.json'
            claim_path.write_text(json.dumps(claim), encoding='utf-8')
            output = Path(temporary) / 'github-output'
            with patch.object(sys, 'argv', ['queue_contract', str(claim_path)]), patch.dict(
                os.environ, GITHUB_OUTPUT=str(output), GITHUB_SHA=self.head
            ), patch('builtins.print'):
                main()
            fields = dict(line.split('=', 1) for line in output.read_text(encoding='utf-8').splitlines())
        target_bytes = len(fields['target'].encode('utf-8'))
        self.assertLessEqual(target_bytes, MAX_COORDINATOR_TARGET_BYTES)
        emitted = json.loads(fields['target'])
        self.assertEqual(decode_queue_intent(emitted['queue_intent_envelope'])['request_id'],
                         claim['request_id'])

    def test_oversized_coordinator_handoff_is_terminally_rejected(self):
        claim = self.intent()
        claim['lease_token'] = '22222222-2222-4222-8222-222222222222'
        claim['intent']['opaque_test_padding'] = ''.join(
            hashlib.sha256(str(index).encode()).hexdigest() for index in range(1_600)
        )
        with tempfile.TemporaryDirectory() as temporary:
            claim_path = Path(temporary) / 'claim.json'
            claim_path.write_text(json.dumps(claim), encoding='utf-8')
            output = Path(temporary) / 'github-output'
            with patch.object(sys, 'argv', ['queue_contract', str(claim_path)]), patch.dict(
                os.environ, GITHUB_OUTPUT=str(output), GITHUB_SHA=self.head
            ), patch('builtins.print'):
                main()
            fields = dict(line.split('=', 1) for line in output.read_text(encoding='utf-8').splitlines())
        self.assertEqual(fields['request_id'], claim['request_id'])
        self.assertEqual(fields['generation'], str(claim['generation']))
        self.assertEqual(fields['lease_token'], claim['lease_token'])
        self.assertEqual(fields['provenance_valid'], 'false')
        self.assertEqual(fields['provenance_status'], 'invalid')
        self.assertEqual(fields['target'], '{}')

    def test_oversized_intent_is_terminally_rejected_before_target_encoding(self):
        claim = self.intent()
        claim['lease_token'] = '22222222-2222-4222-8222-222222222222'
        claim['intent']['opaque_test_padding'] = 'x' * (MAX_QUEUE_INTENT_BYTES + 1)
        with tempfile.TemporaryDirectory() as temporary:
            claim_path = Path(temporary) / 'claim.json'
            claim_path.write_text(json.dumps(claim), encoding='utf-8')
            output = Path(temporary) / 'github-output'
            with patch.object(sys, 'argv', ['queue_contract', str(claim_path)]), patch.dict(
                os.environ, GITHUB_OUTPUT=str(output)
            ), patch('builtins.print') as printed:
                main()
            fields = dict(line.split('=', 1) for line in output.read_text(encoding='utf-8').splitlines())
        self.assertEqual(fields['validation_code'], 'handoff_too_large')
        self.assertEqual(fields['validation_field'], 'intent')
        self.assertEqual(fields['target'], '{}')
        self.assertNotIn('opaque_test_padding', str(printed.call_args_list))

    def test_non_string_claimed_channel_is_a_safe_terminal_rejection(self):
        claim = self.intent()
        claim['lease_token'] = '22222222-2222-4222-8222-222222222222'
        claim['claimed_channels'] = [{}]
        with tempfile.TemporaryDirectory() as temporary:
            claim_path = Path(temporary) / 'claim.json'
            claim_path.write_text(json.dumps(claim), encoding='utf-8')
            output = Path(temporary) / 'github-output'
            with patch.object(sys, 'argv', ['queue_contract', str(claim_path)]), patch.dict(
                os.environ, GITHUB_OUTPUT=str(output)
            ), patch('builtins.print'):
                main()
            fields = dict(line.split('=', 1) for line in output.read_text(encoding='utf-8').splitlines())
        self.assertEqual(fields['validation_code'], 'noncanonical_field')
        self.assertEqual(fields['validation_field'], 'claimed_channels')

    def test_unexpected_validator_error_is_terminal_and_never_echoed(self):
        for error_type in (AttributeError, ValueError):
            with self.subTest(error=error_type.__name__):
                claim = self.intent()
                claim['lease_token'] = '22222222-2222-4222-8222-222222222222'
                secret = 'ghp_unexpected_error_must_stay_private'
                with tempfile.TemporaryDirectory() as temporary:
                    claim_path = Path(temporary) / 'claim.json'
                    claim_path.write_text(json.dumps(claim), encoding='utf-8')
                    output = Path(temporary) / 'github-output'
                    with patch.object(sys, 'argv', ['queue_contract', str(claim_path)]), patch.dict(
                        os.environ, GITHUB_OUTPUT=str(output)
                    ), patch('scripts.code_analysis.queue_contract.scanner_target',
                             side_effect=error_type(secret)), patch('builtins.print') as printed:
                        main()
                    fields = dict(line.split('=', 1) for line in output.read_text(encoding='utf-8').splitlines())
                self.assertEqual(fields['validation_code'], 'internal_validation_error')
                self.assertEqual(fields['validation_field'], 'request')
                self.assertNotIn(secret, str(printed.call_args_list))

    def test_nested_queue_documents_reject_wrong_types_with_exact_fields(self):
        cases = (
            ('workflow_definition', lambda intent: intent.update(workflow_definition=None),
             'invalid_document:intent.workflow_definition'),
            ('resolved_selection', lambda intent: intent.update(resolved_selection='main'),
             'invalid_document:intent.resolved_selection'),
            ('selection', lambda intent: intent.update(selection='main'),
             'invalid_document:intent.selection'),
            ('pr_context', lambda intent: intent.update(pr_context='not-an-object'),
             'invalid_document:intent.pr_context'),
        )
        for label, mutate, expected in cases:
            with self.subTest(field=label):
                claim = self.intent()
                mutate(claim['intent'])
                with self.assertRaisesRegex(QueueContractValidationError, expected):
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
            ), patch('builtins.print') as printed:
                main()
            fields = dict(line.split('=', 1) for line in output.read_text(encoding='utf-8').splitlines())
        self.assertEqual(fields, {'request_id': claim['request_id'], 'generation': str(claim['generation']),
                                  'lease_token': claim['lease_token'], 'provenance_valid': 'false',
                                  'provenance_status': 'invalid',
                                  'validation_code': 'missing_required_field',
                                  'validation_field': 'intent.source_capabilities', 'target': '{}'})
        printed.assert_called_once_with(
            '::error title=Queue contract rejected::code=missing_required_field,'
            'field=intent.source_capabilities')

    def test_validation_diagnostic_never_echoes_rejected_catalog_content(self):
        claim = self.intent()
        claim['lease_token'] = '22222222-2222-4222-8222-222222222222'
        secret = 'ghp_never_print_this_value'
        claim['intent']['scanner_catalog'] = {'secret': secret}
        with tempfile.TemporaryDirectory() as temporary:
            claim_path = Path(temporary) / 'claim.json'
            claim_path.write_text(json.dumps(claim), encoding='utf-8')
            output = Path(temporary) / 'github-output'
            with patch.object(sys, 'argv', ['queue_contract', str(claim_path)]), patch.dict(
                os.environ, GITHUB_OUTPUT=str(output)
            ), patch('builtins.print') as printed:
                main()
            fields = dict(line.split('=', 1) for line in output.read_text(encoding='utf-8').splitlines())
        self.assertEqual(fields['validation_code'], 'invalid_document')
        self.assertEqual(fields['validation_field'], 'intent.scanner_catalog')
        self.assertNotIn(secret, '\n'.join(str(call) for call in printed.call_args_list))

    def test_non_v6_or_incomplete_identity_is_rejected(self):
        for mutation in (
            lambda intent: intent.update(schema_version='analysis-request-v4'),
            lambda intent: intent.update(schema_version='analysis-request-v5'),
            lambda intent: intent.pop('scan_identity'),
            lambda intent: intent.pop('analysis_key'),
            lambda intent: intent.update(scanner_catalog=None),
        ):
            claim = self.intent()
            mutation(claim['intent'])
            with self.assertRaises((KeyError, TypeError, ValueError)):
                scanner_target(claim)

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

    def test_default_branch_configuration_revision_is_distinct_from_tooling_revision(self):
        claim = self.intent()
        configuration_revision = 'f' * 40
        claim['workflow_provenance']['coordinator_head_sha'] = configuration_revision
        observed = {'digest': claim['intent']['workflow_definition']['digest']}
        with patch('scripts.code_analysis.queue_contract.runtime_status',
                   return_value=('valid', '', observed)) as status:
            result = workflow_definition_status(claim, Path('.'), configuration_revision)
        self.assertEqual(result['status'], 'valid')
        status.assert_called_once_with(
            Path('.'), claim['intent']['workflow_definition'], configuration_revision)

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
            identity = build_scan_identity(int(project_id), 'Testing', 0, 'a' * 40)
            claim['intent']['scan_identity'] = identity
            claim['intent']['analysis_key'].update(
                project_id=project_id,
                source_repository_id=int(project_id),
                scan_identity_key=identity['key'],
            )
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
        with self.assertRaisesRegex(QueueContractValidationError, "untrusted_identity:intent"):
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
