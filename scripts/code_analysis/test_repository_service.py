import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis.generate_reusable_workflows import reusable_onboarding, reusable_source, reusable_vendor
from scripts.code_analysis.finding_trust import apply_review_decision, initial_trust
from scripts.code_analysis.native_feedback import publish, sarif
from scripts.code_analysis.repository_service import build_pr_diff_documents, report_publication
from scripts.code_analysis.scan_identity import build as build_scan_identity
from scripts.code_analysis.test_projects import config


class RepositoryExecutionTests(unittest.TestCase):
    def test_pr_publication_builds_fingerprint_ratchet_against_preferred_main(self):
        identity = {'repo_id':1360051890,'branch_name':'feature','pr_number':9,
                    'head_sha':'a'*40,'key':'c'*64}
        evidence=initial_trust(finding_id='sid-v1:'+'1'*64,repository='combustrrr/code-analysis-dashboard',
                  path='src/new.py',evidence_source='DETERMINISTIC',scanner_families=['Fixture'],
                  scanner_versions=['1.0'],observation_ids=['obs-v1:'+'4'*64],
                  run={'commit_sha':'a'*40,'branch':'feature','pr_number':9,'workflow_run_id':44,
                       'workflow_run_attempt':1,'tooling_sha':'d'*40,
                       'profile_digest':'f'*64,'policy_digest':'9'*64,
                       'generated_at':'2026-12-18T00:00:00Z'})
        report = {'source_repository':'combustrrr/code-analysis-dashboard','scan_identity':identity,
                  'tooling_sha':'d'*40,'pr_context':{'base_sha':'b'*40},
                  'profile_digest':'f'*64,'status':'current','analyzed_sha':'a'*40,
                  'generated_at':'2026-12-18T00:00:00Z',
                  'publication_gate':{'satisfied':True},
                  'analysis_plan':{'policy':{'source':{'digest':'9'*64},'overrides':{'pr_diff_ratchet':{
                      'enabled':True,'mode':'advisory','severity_threshold':'high',
                      'exclude_paths':['tests/scanner_fixtures/**'],'reason':'Reviewed fixtures'}}}}}
        documents = {'findings.json':[{'id':'sid-v1:'+'1'*64,'severity':'HIGH','file':'src/new.py','line':3,'evidence':evidence},
                                      {'id':'sid-v1:'+'2'*64,'severity':'HIGH','file':'tests/scanner_fixtures/a.py','line':1}]}
        baseline = {'findings.json':[{'id':'sid-v1:'+'3'*64,'severity':'LOW','file':'src/fixed.py','line':2}]}
        manifest = {'scan_identity':{'repo_id':1360051890,'branch_name':'main','pr_number':0},
                    'tooling_sha':'d'*40,
                    'targets':[{'storage_scope':'analysis-scans/'+'e'*64,'assets':{}}]}
        with patch('scripts.code_analysis.repository_service.release_manifest.read',return_value=manifest), \
             patch('scripts.code_analysis.repository_service.load_report_documents',return_value=baseline):
            result = build_pr_diff_documents({}, {'preferred_branch':'main','preferred_scan_key':'e'*64},
                                             report, documents, {'scan_run_id':44,'run_attempt':1})
        self.assertEqual(result['summary']['net_new'],1)
        self.assertEqual(result['summary']['fixed'],1)
        self.assertEqual(result['summary']['blocking'],1)
        self.assertIn('pr-diff-ratchet-sarif.json',documents)
        self.assertEqual(report['pr_diff_ratchet']['mode'],'advisory')

    def test_pr_ratchet_rejects_a_baseline_from_another_tooling_revision(self):
        identity = {'repo_id':1360051890,'branch_name':'feature','pr_number':9,
                    'head_sha':'a'*40,'key':'c'*64}
        report = {'source_repository':'combustrrr/code-analysis-dashboard','scan_identity':identity,
                  'tooling_sha':'d'*40,'pr_context':{'base_sha':'b'*40},
                  'profile_digest':'f'*64,'status':'current','analyzed_sha':'a'*40,
                  'generated_at':'2026-12-18T00:00:00Z',
                  'publication_gate':{'satisfied':True},
                  'analysis_plan':{'policy':{'source':{'digest':'9'*64},'overrides':{'pr_diff_ratchet':{
                      'enabled':True,'mode':'advisory','severity_threshold':'high',
                      'exclude_paths':[],'reason':'Reviewed policy'}}}}}
        documents = {'findings.json':[{'id':'sid-v1:'+'1'*64,'severity':'HIGH',
                                       'file':'src/new.py','line':3}]}
        manifest = {'scan_identity':{'repo_id':1360051890,'branch_name':'main','pr_number':0},
                    'tooling_sha':'c'*40,
                    'targets':[{'storage_scope':'analysis-scans/'+'e'*64,'assets':{}}]}
        with patch('scripts.code_analysis.repository_service.release_manifest.read',
                   return_value=manifest), \
             patch('scripts.code_analysis.repository_service.load_report_documents') as load:
            result = build_pr_diff_documents(
                {}, {'preferred_branch':'main','preferred_scan_key':'e'*64}, report, documents,
                {'scan_run_id':44,'run_attempt':1})
        self.assertEqual(result['evidence_state'],'incomplete_baseline')
        self.assertIsNone(result['baseline_scan_key'])
        load.assert_not_called()

    def test_reusable_vendor_workflow_matches_reviewed_generated_template(self):
        generated = reusable_vendor()
        self.assertEqual(
            Path('.github/workflows/reusable-vendor.yml').read_text(encoding='utf-8'),
            generated,
        )
        workflow = generated.split('\n', 1)[1]
        self.assertNotIn('.requested_channels', workflow)
        self.assertIn('.execution_channels', workflow)

    def test_partial_queue_execution_requires_prior_published_evidence(self):
        from scripts.code_analysis.repository_service import queue_attempt_execution_plan
        requested = ['codeql', 'semgrep']
        cached = [{'channel':'codeql','status':'COMPLETED'}]
        self.assertEqual(
            queue_attempt_execution_plan(requested, cached, ['semgrep']),
            (['semgrep'], ['codeql']),
        )
        with self.assertRaisesRegex(ValueError, 'prior canonical publication evidence'):
            queue_attempt_execution_plan(requested, [], ['semgrep'])
        with self.assertRaisesRegex(ValueError, 'prior canonical publication evidence'):
            queue_attempt_execution_plan(requested, cached, ['semgrep'], run_again=True)
        self.assertEqual(
            queue_attempt_execution_plan(
                requested, cached, ['semgrep'], run_again=True, same_request_evidence=True
            ),
            (['semgrep'], ['codeql']),
        )

    def test_external_queue_reconciliation_is_isolated_to_claimed_project(self):
        from scripts.code_analysis.repository_service import reconciliation_scope
        projects = [{'id':'dashboard'}, {'id':'agentic-kibana'}]
        self.assertEqual(reconciliation_scope(projects, 'dashboard', True),
                         [{'id':'dashboard'}])

    def test_external_queue_reconciliation_rejects_unknown_project(self):
        from scripts.code_analysis.repository_service import reconciliation_scope
        with self.assertRaisesRegex(ValueError, 'not uniquely configured'):
            reconciliation_scope([{'id':'dashboard'}], 'unknown', True)

    def test_external_queue_reconciliation_rejects_duplicate_project(self):
        from scripts.code_analysis.repository_service import reconciliation_scope
        with self.assertRaisesRegex(ValueError, 'not uniquely configured'):
            reconciliation_scope([{'id':'dashboard'}, {'id':'dashboard'}], 'dashboard', True)

    def test_maintenance_reconciliation_retains_all_projects(self):
        from scripts.code_analysis.repository_service import reconciliation_scope
        projects = [{'id':'dashboard'}, {'id':'agentic-kibana'}]
        self.assertEqual(reconciliation_scope(projects, '', False), projects)

    def test_external_queue_keeps_pinned_target_separate_from_moved_branch(self):
        from scripts.code_analysis.repository_service import selected_target_rows
        moved = {'id':'branch-main','kind':'branch','branch':'main','head_sha':'b'*40}
        sibling = {'id':'branch-feature','kind':'branch','branch':'feature','head_sha':'c'*40}
        pinned = {'id':'branch-main','kind':'branch','branch':'main','head_sha':'a'*40}

        rows, retained = selected_target_rows([moved, sibling], pinned, True)

        self.assertTrue(retained)
        self.assertEqual(rows, [sibling, pinned])

    def test_external_queue_recovery_rebinds_the_same_saved_request(self):
        from scripts.code_analysis.repository_service import request_requires_refresh
        self.assertTrue(request_requires_refresh(
            'selection', 'dashboard', 'dashboard', 'request-1', 'request-1', True
        ))
        self.assertFalse(request_requires_refresh(
            'selection', 'dashboard', 'dashboard', 'request-1', 'request-1', False
        ))
        self.assertFalse(request_requires_refresh(
            'selection', 'dashboard', 'other', 'request-1', 'request-1', True
        ))

    def test_maintenance_keeps_current_inventory_row_for_existing_target(self):
        from scripts.code_analysis.repository_service import selected_target_rows
        current = {'id':'branch-main','kind':'branch','branch':'main','head_sha':'b'*40}
        selected = {'id':'branch-main','kind':'branch','branch':'main','head_sha':'a'*40}

        rows, retained = selected_target_rows([current], selected, False)

        self.assertFalse(retained)
        self.assertEqual(rows, [current])

    def test_terminal_queue_request_recovers_published_run_without_target_row(self):
        from scripts.code_analysis.repository_service import terminal_queue_request
        receipt = {'request_id':'request-1','execution_channels':['semgrep'],
                   'remaining_channels':[]}
        recent = {'client_request_id':'request-1','scan_run_id':42,'run_attempt':1,
                  'attempt_channel_statuses':[{'channel':'semgrep','status':'COMPLETED'}]}
        recovered = terminal_queue_request({'targets':[], 'requests':[receipt]},
                                           {'recent_runs':[recent]}, 'request-1')
        if recovered is None:
            self.fail('published run was not recovered')
        self.assertEqual(recovered['status'], 'collected')
        self.assertEqual(recovered['scan_run_id'], 42)

    def test_terminal_queue_request_recovers_from_canonical_target_without_receipt(self):
        from scripts.code_analysis.repository_service import terminal_queue_request
        target = {'client_request_id':'request-1','scan_run_id':42,'run_attempt':1,
                  'execution_channels':['osv'],'remaining_channels':[]}
        recovered = terminal_queue_request({'targets':[], 'requests':[]},
                                           {'targets':[target]}, 'request-1')
        if recovered is None:
            self.fail('canonical target was not recovered')
        self.assertEqual(recovered['scan_run_id'], 42)
        self.assertEqual(recovered['status'], 'collected')

    def test_terminal_queue_request_does_not_guess_from_unmatched_publication(self):
        from scripts.code_analysis.repository_service import terminal_queue_request
        receipt = {'request_id':'request-1'}
        recent = {'client_request_id':'request-2','scan_run_id':43,'run_attempt':1}
        self.assertIsNone(terminal_queue_request({'targets':[], 'requests':[receipt]},
                                                {'recent_runs':[recent]}, 'request-1'))

    def test_terminal_queue_request_rejects_conflicting_recorded_run(self):
        from scripts.code_analysis.repository_service import terminal_queue_request
        receipt = {'request_id':'request-1','scan_run_id':42,'run_attempt':1}
        recent = {'client_request_id':'request-1','scan_run_id':43,'run_attempt':1}
        self.assertIsNone(terminal_queue_request({'targets':[], 'requests':[receipt]},
                                                {'recent_runs':[recent]}, 'request-1'))

    def test_only_exact_accepted_envelope_can_dispatch_retained_target(self):
        from scripts.code_analysis.repository_service import owns_active_request
        self.assertTrue(owns_active_request(
            {'client_request_id': 'current'}, {'request_id': 'current'}))
        self.assertFalse(owns_active_request(
            {'client_request_id': 'historical'}, {'request_id': 'current'}))
        self.assertFalse(owns_active_request({}, {'request_id': 'current'}))

    def test_unrequested_inventory_is_not_given_an_inferred_analysis_identity(self):
        from scripts.code_analysis.repository_service import bind_requested_analysis_key
        row = {'id':'inventory-only','head_sha':'a'*40,'analysis_key':'stale',
               'status':'superseded'}
        self.assertFalse(bind_requested_analysis_key(row, 'b'*40, {}))
        self.assertNotIn('analysis_key', row)
        self.assertEqual(row['status'], 'superseded')

    def test_requested_target_without_v6_scan_identity_is_rejected(self):
        from scripts.code_analysis.repository_service import bind_requested_analysis_key
        row = {'id':'requested','head_sha':'a'*40,'client_request_id':'request-1'}
        with self.assertRaisesRegex(ValueError, 'scan identity'):
            bind_requested_analysis_key(row, 'b'*40, {})

    def test_requested_target_binds_exact_canonical_analysis_key(self):
        from scripts.code_analysis.hosted import analysis_key
        from scripts.code_analysis.repository_service import bind_requested_analysis_key
        row = {'id':'requested','head_sha':'a'*40,'client_request_id':'request-1',
               'request_id':'old-dispatch','scan_run_id':9,
               'scan_identity':build_scan_identity(42,'main',0,'a'*40)}
        expected = analysis_key(row, 'b'*40, {})
        self.assertTrue(bind_requested_analysis_key(row, 'b'*40, {}))
        self.assertEqual(row['analysis_key'], expected)
        self.assertEqual(row['status'], 'queued')
        self.assertNotIn('request_id', row)
        self.assertNotIn('scan_run_id', row)

    def test_queued_v6_uses_pinned_commit_instead_of_mutable_selection(self):
        from scripts.code_analysis.repository_service import queued_selection
        intent = {
            'schema_version':'analysis-request-v6',
            'source_repository':'owner/source','source_repository_id':42,
            'selection': {'kind': 'branch', 'ref': 'Testing'},
            'resolved_selection': {'repository':'owner/source','repository_id':42,'kind':'commit','ref':'a'*40},
            'source_sha':'a'*40,'target_sha':'a'*40,'requested_channels':['semgrep'],
        }
        self.assertEqual(json.loads(queued_selection(intent)), intent['resolved_selection'])

    def test_queued_target_preserves_canonical_branch_identity(self):
        from scripts.code_analysis.repository_service import queued_target
        intent = {'workflow_provenance': {'status': 'valid'}}
        canonical = {'id': 'branch-target', 'kind': 'branch', 'branch': 'main'}
        with patch('scripts.code_analysis.repository_service.scanner_target',
                   return_value=canonical) as build:
            self.assertEqual(queued_target(intent), canonical)
        build.assert_called_once_with({
            'intent': intent,
            'workflow_provenance': intent['workflow_provenance'],
        })

    def test_v6_queue_rejects_a_mismatched_pinned_sha(self):
        from scripts.code_analysis.repository_service import queued_selection
        intent={'schema_version':'analysis-request-v6','source_repository':'owner/source','source_repository_id':42,'resolved_selection':{'repository':'owner/source','repository_id':42,'kind':'commit','ref':'a'*40},'source_sha':'a'*40,'target_sha':'b'*40,'requested_channels':['semgrep']}
        with self.assertRaisesRegex(ValueError,'Pinned request envelope'):
            queued_selection(intent)

    def test_queue_rejects_non_v6_schema(self):
        from scripts.code_analysis.repository_service import queued_selection
        intent={'schema_version':'analysis-request-v5','source_repository':'owner/source','source_repository_id':42,'resolved_selection':{'repository':'owner/source','repository_id':42,'kind':'commit','ref':'a'*40},'source_sha':'a'*40,'target_sha':'a'*40,'requested_channels':['semgrep']}
        with self.assertRaisesRegex(ValueError,'Unsupported queued request schema'):
            queued_selection(intent)

    def test_channel_cache_reuses_matching_evidence_and_run_again_forces_every_lane(self):
        from scripts.code_analysis.repository_service import channel_execution_plan
        cached=[{'channel':'semgrep','status':'COMPLETED'},{'channel':'eslint','status':'COMPLETED'},
                {'channel':'typescript','status':'FAILED'},{'channel':'snyk','status':'NOT_CONFIGURED'},
                {'channel':'codeql','status':'NOT_APPLICABLE'}]
        execution,reused=channel_execution_plan(['semgrep','eslint','typescript','snyk','codeql'],cached)
        self.assertEqual(execution,['eslint','typescript','snyk','codeql'])
        self.assertEqual(reused,['semgrep'])
        forced,forced_reused=channel_execution_plan(['semgrep','snyk'],cached,run_again=True)
        self.assertEqual(forced,['semgrep','snyk'])
        self.assertEqual(forced_reused,[])

    def test_selected_channels_are_dispatched_together_with_deterministic_producer_lanes(self):
        from scripts.code_analysis.repository_service import (
            channel_lanes,
            concurrent_execution_channels,
            producer_dispatch_id,
        )
        channels=['semgrep','eslint','typescript','snyk']
        lanes=channel_lanes(channels)
        self.assertEqual(lanes,[['semgrep'],['eslint','typescript'],['snyk']])
        self.assertEqual(concurrent_execution_channels(channels),channels)
        self.assertEqual(producer_dispatch_id('12345678-1111-4111-8111-111111111111',lanes[0]),
                         producer_dispatch_id('12345678-1111-4111-8111-111111111111',lanes[0]))
        self.assertNotEqual(producer_dispatch_id('12345678-1111-4111-8111-111111111111',lanes[0]),
                            producer_dispatch_id('12345678-1111-4111-8111-111111111111',lanes[1]))

    def test_publication_requires_completed_selected_evidence(self):
        from scripts.code_analysis.repository_service import (
            has_completed_selected_channel,
        )
        rows={
            'semgrep':{'status':'COMPLETED'},
            'codeql':{'status':'NOT_APPLICABLE'},
            'snyk':{'status':'CONFIGURED_PARTIAL'},
        }
        self.assertTrue(has_completed_selected_channel(rows,['semgrep','codeql']))
        self.assertFalse(has_completed_selected_channel(rows,['codeql']))
        self.assertFalse(has_completed_selected_channel(rows,['snyk']))
        self.assertFalse(has_completed_selected_channel(rows,['unknown']))

    def test_generated_producer_is_current(self):
        self.assertEqual(reusable_source(),Path('.github/workflows/reusable-source.yml').read_text(encoding='utf-8-sig'))

    def test_generated_onboarding_profile_workflow_is_current_and_read_only(self):
        generated = reusable_onboarding()
        self.assertEqual(generated, Path('.github/workflows/reusable-onboarding.yml').read_text(encoding='utf-8-sig'))
        self.assertIn('contents: read', generated)
        self.assertNotIn('contents: write', generated)
        self.assertIn("SOURCE_SHA: ${{ github.event.pull_request.head.sha || github.sha }}", generated)

    def test_portable_producer_includes_credentialless_service_extensions(self):
        workflow = reusable_source()
        self.assertIn('ext-github-security-advisories:', workflow)
        self.assertIn('extension_runner ext-github-security-advisories', workflow)
        self.assertNotIn('secrets.GITHUB_TOKEN', workflow)

    def test_observer_never_calls_native_api(self):
        with patch('scripts.code_analysis.native_feedback.github.api') as api:
            result=publish(config(),'2',{}, {}, [],dashboard_url='https://example.test')
            self.assertEqual(result['status'],'not_applicable')
            api.assert_not_called()

    def test_connected_read_only_project_never_calls_native_api(self):
        doc=config();project=doc['projects'][0]
        project.update(id='1',relationship='connected',source_repository=doc['execution_repository'],
                       native_feedback_enabled=False)
        report={'analyzed_sha':'b'*40,'target':{'repository':'owner/runner',
                'source_repository':'owner/runner','head_sha':'b'*40}}
        with patch('scripts.code_analysis.native_feedback.github.api') as api, \
                patch('scripts.code_analysis.native_feedback.github.pages') as pages:
            result=publish(doc,'1',{},report,[],dashboard_url='https://example.test')
        self.assertEqual(result['status'],'not_applicable')
        api.assert_not_called()
        pages.assert_not_called()

    def test_connected_security_never_publishes_native_feedback(self):
        doc=config();project=doc['projects'][0]
        project.update(id='1',relationship='connected',source_repository=doc['execution_repository'])
        report={'analyzed_sha':'b'*40,'target':{'repository':'owner/runner','source_repository':'owner/runner','head_sha':'b'*40},'status':'partial','finding_count':0,'channels':[]}
        row={'id':'target','scan_run_id':2,'run_attempt':1,'kind':'branch','branch':'main'}
        with patch('scripts.code_analysis.native_feedback.github.api',return_value={'id':3}) as api,patch('scripts.code_analysis.native_feedback.github.pages',return_value=[]) as pages:
            result=publish(doc,'1',row,report,[],dashboard_url='https://example.test')
            self.assertEqual(result['status'],'not_applicable')
            api.assert_not_called()
            pages.assert_not_called()

    def test_quality_and_unsafe_paths_not_exported_as_security(self):
        finding={'id':'a','file':'file.py','line':1,'scanners':['Ruff'],'message':'style','rules':['R1']}
        self.assertEqual(sarif([finding])['runs'][0]['results'],[])
        finding.update(scanners=['Bandit'],file='../escape.py')
        self.assertEqual(sarif([finding])['runs'][0]['results'],[])
        finding['file']='safe.py'
        self.assertEqual(len(sarif([finding])['runs'][0]['results']),1)


class TrustedBootstrapTests(unittest.TestCase):
    def test_source_packages_cannot_shadow_trusted_profile_modules(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            package=root/'scripts'/'code_analysis'
            package.mkdir(parents=True)
            (root/'scripts/__init__.py').write_text('')
            (package/'__init__.py').write_text('')
            (package/'snapshot.py').write_text("raise RuntimeError('SOURCE_PACKAGE_EXECUTED')")
            command=[sys.executable,'-I',str(Path('scripts/code_analysis/trusted_entry.py').resolve()),'run_profile','--help']
            result=subprocess.run(command,cwd=root,env={**os.environ,'PYTHONPATH':str(root)},capture_output=True,text=True,check=False)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertNotIn('SOURCE_PACKAGE_EXECUTED',result.stderr)


class PublicationRecoveryTests(unittest.TestCase):
    def test_completed_report_artifact_recovers_lost_dispatch_receipt(self):
        from scripts.code_analysis.repository_service import (
            recover_completed_producer_run,
        )
        scan_identity = build_scan_identity(42, 'main', 0, 'b' * 40)
        row = {'request_id': 'request', 'execution_sha': 'a' * 40,
               'scan_identity': scan_identity}
        runs = [{
            'id': 42, 'path': '.github/workflows/code-analysis-coordinator.yml',
            'head_sha': 'a' * 40, 'status': 'completed', 'run_attempt': 1,
            'created_at': '2026-10-09T17:00:00Z',
        }]
        with patch('scripts.code_analysis.repository_service.github.pages', return_value=[
            {'name': f'hosted-report-{scan_identity["key"]}-42-1', 'expired': False},
        ]):
            self.assertEqual(
                recover_completed_producer_run({'analysis_repository': 'owner/repo'}, row, runs),
                runs[0],
            )

    def test_native_buckets_preserve_all_results_and_have_stable_categories(self):
        import base64
        import gzip
        import json

        from scripts.code_analysis.native_feedback import security_shards
        findings=[{'id':str(i),'file':'safe.py','scanners':['Bandit'],'message':'test','rules':['B1']} for i in range(6000)]
        payloads=[json.loads(gzip.decompress(base64.b64decode(p))) for p in security_shards(findings,'1')]
        self.assertEqual(sum(len(p['runs'][0]['results']) for p in payloads),6000)
        self.assertTrue(all(len(p['runs'][0]['results'])<=5000 for p in payloads))
        empty=[json.loads(gzip.decompress(base64.b64decode(p))) for p in security_shards([],'1')]
        self.assertEqual([p['runs'][0]['automationDetails'] for p in payloads],[p['runs'][0]['automationDetails'] for p in empty])

    def test_native_processing_waits_for_every_upload_and_preserves_failures(self):
        from scripts.code_analysis.native_feedback import processing
        feedback={'uploads':[{'id':str(i),'status':'pending'} for i in range(16)]}
        with patch('scripts.code_analysis.native_feedback.github.api',return_value={'processing_status':'complete'}):
            self.assertEqual(processing('owner/repo',feedback)['status'],'security_published')
        with patch('scripts.code_analysis.native_feedback.github.api',return_value={'processing_status':'failed','errors':['invalid']}):
            self.assertEqual(processing('owner/repo',feedback)['status'],'failed')
        self.assertEqual(feedback['uploads'][0]['status'],'pending')

    def test_artifact_expiry_retries_are_bounded_and_api_failure_is_not_absence(self):
        from scripts.code_analysis.repository_service import recover_expired_evidence
        scan_identity=build_scan_identity(42,'main',0,'b'*40)
        row={'scan_run_id':12,'run_attempt':2,'request_id':'request','scan_identity':scan_identity}
        with patch('scripts.code_analysis.repository_service.github.pages',return_value=[{'name':f'hosted-report-{scan_identity["key"]}-12-2','expired':False}]):
            self.assertFalse(recover_expired_evidence({'analysis_repository':'owner/repo'},row))
        with patch('scripts.code_analysis.repository_service.github.pages',side_effect=RuntimeError('unavailable')), \
                self.assertRaises(RuntimeError):
            recover_expired_evidence({'analysis_repository':'owner/repo'},row)
        self.assertEqual(row['request_id'],'request')
        with patch('scripts.code_analysis.repository_service.github.pages',return_value=[]):
            self.assertTrue(recover_expired_evidence({'analysis_repository':'owner/repo'},row))
        self.assertEqual(row['previous_producer'],{'run_id':12,'attempt':2})
        self.assertEqual(row['status'],'queued')
        row['evidence_retries']=2
        self.assertFalse(recover_expired_evidence({'analysis_repository':'owner/repo'},row))


class ConfigurationSnapshotTests(unittest.TestCase):
    def test_running_analysis_uses_immutable_default_branch_configuration(self):
        from scripts.code_analysis.prepare_project import trusted_configuration_revision
        revision='a'*40
        with patch.dict('os.environ',{'GITHUB_SHA':revision,'GITHUB_REF':'refs/heads/main'}):
            self.assertEqual(trusted_configuration_revision({'default_branch':'main'},{'execution_sha':revision}),revision)
            with self.assertRaises(ValueError):
                trusted_configuration_revision({'default_branch':'main'},{'execution_sha':'b'*40})
        with patch.dict('os.environ',{'GITHUB_SHA':revision,'GITHUB_REF':'refs/pull/1/head'}), \
                self.assertRaises(ValueError):
            trusted_configuration_revision({'default_branch':'main'},{'execution_sha':revision})

    def test_preparation_replaces_pre_promotion_registry_for_source_selection(self):
        from scripts.code_analysis import prepare_project
        from scripts.code_analysis.applicability import selection
        from scripts.code_analysis.projects import service_config, validate
        from scripts.code_analysis.queue_contract import encode_queue_intent

        approved = validate(json.loads(Path('.github/code-analysis/projects.json').read_text(encoding='utf-8')))
        execution = {**approved['execution_repository'], 'default_branch': 'main'}
        project = next(row for row in approved['projects'] if row['relationship'] == 'connected')
        package = Path('config/code-analysis/service.json').read_text(encoding='utf-8')
        revision = 'e' * 40
        channel = 'ext-poutine'
        target = {'execution_sha': revision, 'project_id': project['id'],
                  'repository': project['source_repository']['full_name'],
                  'queue_intent_envelope': encode_queue_intent({
                      'schema_version': 'analysis-request-v6', 'project_id': project['id']})}
        blob = {'content': base64.b64encode(json.dumps(approved).encode()).decode()}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog_path = root / '.github/code-analysis/projects.json'
            catalog_path.parent.mkdir(parents=True)
            stale = json.loads(json.dumps(approved))
            for row in stale['projects']:
                row['enabled_scanners'].remove(channel)
            catalog_path.write_text(json.dumps(stale), encoding='utf-8')
            service_path = root / 'config/code-analysis/service.json'
            service_path.parent.mkdir(parents=True)
            service_path.write_text(package, encoding='utf-8')

            with patch.object(prepare_project, '__file__', str(root / 'scripts/code_analysis/prepare_project.py')), \
                    patch.object(prepare_project, 'fetch', side_effect=[execution, blob, project['source_repository']]) as fetch, \
                    patch.object(prepare_project, 'required_executable', return_value='git'), \
                    patch.object(prepare_project.subprocess, 'check_output', return_value=approved['tooling_sha']), \
                    patch.dict(os.environ, {'GITHUB_REPOSITORY': execution['full_name'], 'GITHUB_SHA': revision,
                                            'GITHUB_REF': 'refs/heads/main', 'TOOLING_SHA': approved['tooling_sha'],
                                            'TARGET_JSON': json.dumps(target), 'EXPECTED_PROFILE': project['profile']['mode']}):
                prepare_project.main()

            self.assertIn(f'ref={revision}', fetch.call_args_list[1].args[0])
            observed = json.loads(catalog_path.read_text(encoding='utf-8'))
            self.assertEqual(observed, approved)
            runtime = service_config(observed, project['id'], json.loads(service_path.read_text(encoding='utf-8')))
            workflow = root / '.source/.github/workflows/check.yml'
            workflow.parent.mkdir(parents=True)
            workflow.write_text('name: test\n', encoding='utf-8')
            jobs, _, _ = selection(runtime, root / '.source', [channel])
            self.assertIn(channel, jobs)


class ExternalServiceBoundaryTests(unittest.TestCase):
    def test_product_execution_is_rejected_even_after_rename(self):
        from scripts.code_analysis.projects import validate
        document=config()
        document['execution_repository']['id']=1278177697
        with self.assertRaises(ValueError):validate(document)

class IndependentSecurityChannelsTests(unittest.TestCase):
    def test_available_security_channels_remain_dashboard_only(self):

        from scripts.code_analysis.native_feedback import publish
        doc=config();project=doc['projects'][0]
        project.update(id='1',relationship='connected',source_repository=doc['execution_repository'])
        report={'analyzed_sha':'b'*40,'target':{'repository':'owner/runner','source_repository':'owner/runner','head_sha':'b'*40},'status':'partial','finding_count':0,'channels':[{'channel':'trivy','name':'Trivy','status':'COMPLETED'}]}
        row={'id':'target','scan_run_id':2,'run_attempt':1,'kind':'branch','branch':'main'}
        with patch('scripts.code_analysis.native_feedback.github.api',return_value={'id':3}) as api,patch('scripts.code_analysis.native_feedback.github.pages',return_value=[]):
            result=publish(doc,'1',row,report,[],dashboard_url='https://example.test')
        self.assertEqual(result['status'],'not_applicable')
        api.assert_not_called()


class PublicationCompletenessTests(unittest.TestCase):
    def test_pr_overlay_is_separately_keyed_and_filters_to_its_channel(self):
        from scripts.code_analysis.repository_service import (
            build_pr_overlay,
            matching_pr_overlay,
            pr_overlay_key,
        )
        context={'number':7,'head_repository':'fork/source','head_repository_id':998,'head_branch':'topic','base_repository':'owner/source','base_branch':'main','base_sha':'b'*40}
        channel={'channel':'coderabbit-ai-advisory','status':'COMPLETED','observation_ids':['cr-1']}
        advisory={'stable_id':'advisory-1','observation_ids':['cr-1'],'severity':'MEDIUM'}
        unrelated={'stable_id':'other-1','observation_ids':['scanner-1'],'severity':'LOW'}
        documents={'snapshot.json':{'analysis_channels':[channel],
                                    'observations':[{'observation_id':'cr-1','scanner_family':'CodeRabbit'},
                                                    {'observation_id':'scanner-1','scanner_family':'Semgrep'}],
                                    'ai_advisories':[advisory,unrelated]},
                   'findings.json':[{'id':'advisory-1'},{'id':'other-1'}],
                   'details/0.json':[{'id':'advisory-1'},{'id':'other-1'}]}
        provenance={'status':'valid','workflow_definition_digest':'e'*64}
        report={'tooling_sha':'c'*40,'workflow_provenance':provenance,'profile_digest':'d'*64,'generated_at':'2026-10-16T00:00:00Z'}
        row={'project_id':'1267340546','repository':'owner/source','head_sha':'a'*40,'pr_context':context}
        overlay=build_pr_overlay(documents,report,row)
        self.assertEqual(overlay['schema_version'],'analysis-pr-overlay-v1')
        self.assertEqual(overlay['advisories'],[advisory])
        self.assertEqual(overlay['findings'],[{'id':'advisory-1'}])
        self.assertEqual(overlay['details'],[{'id':'advisory-1'}])
        self.assertEqual([value['observation_id'] for value in overlay['observations']],['cr-1'])
        self.assertNotEqual(overlay['overlay_key'],pr_overlay_key('1267340546',{**context,'base_sha':'e'*40},'a'*40,'c'*40,'e'*64,'d'*64))
        self.assertNotEqual(overlay['overlay_key'],pr_overlay_key('1267340546',context,'a'*40,'f'*40,'e'*64,'d'*64))
        self.assertNotEqual(overlay['overlay_key'],pr_overlay_key('1267340546',context,'a'*40,'c'*40,'f'*64,'d'*64))
        intent={'project_id':'1267340546','target_sha':'a'*40,'tooling_sha':'c'*40,'workflow_provenance':provenance,'profile_digest':'d'*64,'pr_context':context}
        self.assertTrue(matching_pr_overlay(overlay,intent))
        self.assertFalse(matching_pr_overlay(overlay,{**intent,'pr_context':{**context,'base_sha':'e'*40}}))
        self.assertFalse(matching_pr_overlay(overlay,{**intent,'pr_context':{**context,'head_repository_id':999}}))
        self.assertFalse(matching_pr_overlay(overlay,{**intent,'project_id':'1278177697'}))

    def test_pr_overlay_publication_does_not_replace_the_current_source_report(self):
        from scripts.code_analysis.repository_service import report_publication
        asset='analysis-'+'1'*64+'.json.gz'
        scan_identity=build_scan_identity(999,'topic',7,'a'*40)
        previous_target={'id':'current:1267340546','canonical_target_id':'current:1267340546','original_target_id':'branch-main',
                         'head_sha':'a'*40,'analyzed_sha':'a'*40,'report_status':'complete','status':'complete',
                         'documents':{'report.json':asset},'assets':{asset:{'bytes':10,'sha256':'1'*64}},'collected_run':'10-1',
                         'scan_identity':scan_identity,'storage_scope':f'analysis-scans/{scan_identity["key"]}'}
        previous={'schema_version':'analysis-report-v1','project_id':'1267340546','analysis_repository':'owner/runner',
                  'current_target_id':'current:1267340546','targets':[previous_target],
                  'scan_identity':scan_identity,'storage_scope':f'analysis-scans/{scan_identity["key"]}'}
        index={'schema_version':'analysis-scan-index-v1','project_id':'1267340546','analysis_repository':'owner/runner',
               'preferred_scan_key':scan_identity['key'],'available_scans':[]}
        context={'number':7,'title':'Review','draft':False,'head_repository':'fork/source','head_branch':'topic',
                 'head_sha':'a'*40,'base_repository':'owner/source','base_branch':'main','base_sha':'c'*40}
        channels=[{'channel':'coderabbit-ai-advisory','name':'CodeRabbit','status':'COMPLETED','class':'ai',
                   'findings':1,'observation_count':1,'observation_ids':['cr-1'],'reason':''}]
        snapshot={'schema_version':'snapshot-v2','analysis_channels':channels,'analysis_channel_count':1,
                  'observations':[{'observation_id':'cr-1','scanner_family':'CodeRabbit','rule':'review','file':'src/app.ts','start_line':4}],
                  'canonical_findings':[],'ai_advisories':[{'stable_id':'advisory-1','observation_ids':['cr-1'],'severity':'LOW'}],
                  'finding_count':1,'observation_count':1,'publication_gate':{'satisfied':False,'channel_ids':[]}}
        workflow_provenance={'status':'valid','workflow_definition_digest':'f'*64}
        report={'analyzed_sha':'a'*40,'status':'complete','channels':channels,'tooling_sha':'d'*40,'workflow_provenance':workflow_provenance,
                'profile_digest':'e'*64,'generated_at':'2026-10-16T00:00:00Z'}
        state={'project_id':'1267340546','last_request_id':'request-overlay','targets':[{
            'id':'pr-7','project_id':'1267340546','repository':'owner/source','source_repository':'fork/source',
            'head_sha':'a'*40,'kind':'commit','status':'collected','scan_run_id':12,'run_attempt':1,
            'client_request_id':'request-overlay','requested_channels':['coderabbit-ai-advisory'],
            'execution_channels':['coderabbit-ai-advisory'],'profile_digest':'e'*64,'tooling_sha':'d'*40,'workflow_provenance':workflow_provenance,
            'pr_context':context,'scan_identity':scan_identity}]}

        def collect(_config,_row,destination):
            destination.mkdir(parents=True,exist_ok=True)
            (destination/'snapshot.json').write_text(json.dumps(snapshot),encoding='utf-8')
            (destination/'report.json').write_text(json.dumps(report),encoding='utf-8')
            (destination/'findings.json').write_text(json.dumps([{'id':'advisory-1','message':'Review'}]),encoding='utf-8')
            (destination/'details').mkdir()
            (destination/'details'/'0.json').write_text(json.dumps([{'id':'advisory-1','message':'Review'}]),encoding='utf-8')
            return report

        config={'analysis_repository':'owner/runner','report_release':'analysis-scans/1267340546/index','project_id':'1267340546'}
        with patch('scripts.code_analysis.repository_service.github.collect',side_effect=collect), \
                patch('scripts.code_analysis.repository_service.accept',return_value=True), \
                patch('scripts.code_analysis.repository_service.github.cf_api') as upload, \
                patch('scripts.code_analysis.repository_service.release_manifest.read',side_effect=[index,previous]), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
            result=report_publication(config,state,config['report_release'])

        self.assertEqual(result['current_target_id'],'current:1267340546')
        self.assertEqual(result['targets'][0]['analyzed_sha'],'a'*40)
        overlay=result['current_overlay']
        self.assertEqual(overlay['schema_version'],'analysis-pr-overlay-v1')
        self.assertEqual(overlay['pr_context'],context)
        self.assertIn('pr-overlay.json',overlay['documents'])
        self.assertIn('overlay_key',overlay)
        self.assertNotIn('advisories',overlay)
        self.assertNotIn('findings',overlay)
        self.assertIn('request-overlay',[run.get('client_request_id') for run in result['recent_runs']])
        self.assertTrue(any(call.kwargs.get('method')=='POST' for call in upload.call_args_list))
        report_write=write.call_args_list[0].args[2]
        self.assertEqual(report_write['targets'][0]['analyzed_sha'],'a'*40)
        self.assertEqual(report_write['current_overlay']['overlay_key'],overlay['overlay_key'])

        failed_context={**context,'head_sha':'f'*40,'base_sha':'9'*40}
        failed_channels=[{**channels[0],'status':'FAILED','observation_count':0,'observation_ids':[]}]
        failed_report={**report,'analyzed_sha':'f'*40,'status':'partial','channels':failed_channels}
        failed_snapshot={**snapshot,'analysis_channels':failed_channels,'observations':[],'ai_advisories':[]}
        failed_state={**state,'last_request_id':'request-overlay-failed','targets':[{**state['targets'][0],
            'head_sha':'f'*40,'client_request_id':'request-overlay-failed','pr_context':failed_context}]}

        def collect_failed(_config,_row,destination):
            destination.mkdir(parents=True,exist_ok=True)
            (destination/'snapshot.json').write_text(json.dumps(failed_snapshot),encoding='utf-8')
            (destination/'report.json').write_text(json.dumps(failed_report),encoding='utf-8')
            (destination/'findings.json').write_text('[]',encoding='utf-8')
            (destination/'details').mkdir()
            return failed_report

        with patch('scripts.code_analysis.repository_service.github.collect',side_effect=collect_failed), \
                patch('scripts.code_analysis.repository_service.accept',return_value=True), \
                patch('scripts.code_analysis.repository_service.github.cf_api'), \
                patch('scripts.code_analysis.repository_service.release_manifest.read',side_effect=[index,result]), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as failed_write:
            failed_result=report_publication(config,failed_state,config['report_release'])
        self.assertEqual(failed_result['current_target_id'],'current:1267340546')
        self.assertEqual(failed_result['targets'][0]['analyzed_sha'],'a'*40)
        self.assertEqual(failed_result['current_overlay']['overlay_key'],overlay['overlay_key'])
        self.assertEqual(failed_write.call_args_list[0].args[2]['current_overlay']['overlay_key'],overlay['overlay_key'])

    def test_same_sha_merge_replaces_only_successful_selected_channel(self):
        from scripts.code_analysis.repository_service import merge_channel_documents
        def channel(identity,name,status,observation):
            return {'channel':identity,'name':name,'status':status,'class':'security','findings':1 if observation else 0,
                    'observation_count':1 if observation else 0,'observation_ids':[observation] if observation else [],'reason':''}
        def observation(identity,family):
            return {'observation_id':identity,'scanner_family':family,'rule':'rule','file':'app.py','start_line':1,'raw_artifact':'scan.json'}
        def finding(identity,family,observation_id):
            return {'stable_id':identity,'severity':'HIGH','file':'app.py','start_line':1,'supporting_scanner_families':[family],'observation_ids':[observation_id]}
        old_snapshot={'schema_version':'snapshot-v2','analysis_channels':[channel('semgrep','Semgrep','COMPLETED','old-s'),channel('bandit','Bandit','COMPLETED','old-b')],
                      'observations':[observation('old-s','Semgrep'),observation('old-b','Bandit')],
                      'canonical_findings':[finding('old-semgrep','Semgrep','old-s'),finding('keep-bandit','Bandit','old-b')],
                      'ai_advisories':[],'analysis_channel_count':2,'finding_count':2,'observation_count':2,
                      'publication_gate':{'policy':'static-evidence-v1','channel_ids':['semgrep','bandit'],'satisfied':True}}
        new_snapshot={'schema_version':'snapshot-v2','analysis_channels':[channel('semgrep','Semgrep','COMPLETED','new-s'),channel('bandit','Bandit','NOT_SELECTED',None)],
                      'observations':[observation('new-s','Semgrep')],
                      'canonical_findings':[finding('new-semgrep','Semgrep','new-s')],
                      'ai_advisories':[],'analysis_channel_count':2,'finding_count':1,'observation_count':1,
                      'publication_gate':{'policy':'static-evidence-v1','channel_ids':['semgrep'],'satisfied':True}}
        def documents(snapshot, findings):
            details={row['stable_id']:{'id':row['stable_id'],'message':row['stable_id'],'origins':[]} for row in snapshot['canonical_findings']}
            return {'snapshot.json':snapshot,'report.json':{'status':'partial','channels':snapshot['analysis_channels'],
                                                            'generated_at':'2026-12-18T00:00:00Z'},
                    'findings.json':[{'id':key,'severity':'HIGH','file':'app.py','line':1,'message':key,'scanners':[],'rules':[],'page':0} for key in details],
                    'details/0.json':list(details.values())}
        merged,report=merge_channel_documents(documents(old_snapshot,[]),documents(new_snapshot,[]),['semgrep'])
        snapshot=merged['snapshot.json']
        self.assertEqual({row['stable_id'] for row in snapshot['canonical_findings']},{'new-semgrep','keep-bandit'})
        self.assertEqual({row['observation_id'] for row in snapshot['observations']},{'new-s','old-b'})
        self.assertEqual({row['channel']:row['status'] for row in snapshot['analysis_channels']},{'semgrep':'COMPLETED','bandit':'COMPLETED'})
        self.assertEqual({row['id'] for row in merged['findings.json']},{'new-semgrep','keep-bandit'})
        merged_findings={row['id']:row for row in merged['findings.json']}
        self.assertFalse(merged_findings['new-semgrep']['evidence_reused'])
        self.assertTrue(merged_findings['keep-bandit']['evidence_reused'])
        self.assertTrue(all(row['observation_count']==1 and row['scanner_family_count']==1 for row in merged['findings.json']))
        self.assertEqual(report['finding_count'],2)
        old_collision_finding=finding('same-finding','Bandit','old-b')
        new_collision_finding=finding('same-finding','Semgrep','new-s')
        run={'commit_sha':'a'*40,'branch':'main','workflow_run_id':44,'workflow_run_attempt':1,
             'tooling_sha':'b'*40,'profile_digest':'c'*64,'policy_digest':'d'*64,
             'generated_at':'2026-12-18T00:00:00Z'}
        old_collision_finding['evidence']=initial_trust(
            finding_id='same-finding',repository='owner/repo',path='app.py',
            evidence_source='DETERMINISTIC',scanner_families=['Bandit'],
            scanner_versions=['1.0'],observation_ids=['old-b'],run=run)
        new_collision_finding['evidence']=initial_trust(
            finding_id='same-finding',repository='owner/repo',path='app.py',
            evidence_source='DETERMINISTIC',scanner_families=['Semgrep'],
            scanner_versions=['2.0'],observation_ids=['new-s'],run=run)
        collision_old={**old_snapshot,'canonical_findings':[old_collision_finding],
                       'finding_count':1}
        collision_new={**new_snapshot,'canonical_findings':[new_collision_finding],
                       'finding_count':1}
        collision,_=merge_channel_documents(documents(collision_old,[]),documents(collision_new,[]),['semgrep'])
        collision_row=collision['snapshot.json']['canonical_findings'][0]
        self.assertEqual(collision_row['observation_ids'],['old-b','new-s'])
        self.assertEqual(collision_row['supporting_scanner_families'],['Bandit','Semgrep'])
        self.assertEqual(collision_row['evidence']['transition_history'][-1]['scanner_identity']['scanner_families'],['Bandit'])
        current_support=collision_row['evidence']['current_support']
        self.assertEqual(current_support['scanner_identity']['scanner_families'],['Bandit','Semgrep'])
        self.assertEqual(current_support['scanner_identity']['scanner_versions'],['1.0','2.0'])
        self.assertEqual(current_support['supporting_evidence_refs'],['new-s','old-b'])
        self.assertTrue(collision['findings.json'][0]['evidence_reused'])
        incomplete_collision_finding=deepcopy(new_collision_finding)
        incomplete_collision_finding['evidence']=initial_trust(
            finding_id='same-finding',repository='owner/repo',path='app.py',
            evidence_source='DETERMINISTIC',scanner_families=['Semgrep'],
            scanner_versions=['2.0'],observation_ids=['new-s'],
            run={**run,'policy_digest':None})
        incomplete_collision,_=merge_channel_documents(
            documents(collision_old,[]),
            documents({**collision_new,'canonical_findings':[incomplete_collision_finding]},[]),
            ['semgrep'])
        incomplete_evidence=incomplete_collision['snapshot.json']['canonical_findings'][0]['evidence']
        self.assertFalse(incomplete_evidence['gate_candidate'])
        self.assertIn('incomplete_evidence',incomplete_evidence['gate_reasons'])
        self.assertIsNone(incomplete_evidence['current_support']['policy_identity']['policy_digest'])
        self.assertEqual(incomplete_evidence['transition_history'],
                         old_collision_finding['evidence']['transition_history'])
        retained_finding=finding('retained-finding','Semgrep','old-s')
        retained_finding['observation_ids']=['old-s','old-b']
        retained_finding['supporting_scanner_families']=['Semgrep','Bandit']
        retained_finding['evidence']=initial_trust(
            finding_id='retained-finding',repository='owner/repo',path='app.py',
            evidence_source='DETERMINISTIC',scanner_families=['Semgrep','Bandit'],
            scanner_versions=['semgrep-1','bandit-1'],observation_ids=['old-s','old-b'],run=run)
        retained_old={**old_snapshot,'canonical_findings':[retained_finding],'finding_count':1}
        empty_rerun={**new_snapshot,'canonical_findings':[],'finding_count':0}
        retained,_=merge_channel_documents(documents(retained_old,[]),documents(empty_rerun,[]),['semgrep'])
        retained_row=retained['snapshot.json']['canonical_findings'][0]
        retained_latest=retained_row['evidence']['transition_history'][-1]
        retained_support=retained_row['evidence']['current_support']
        self.assertEqual(retained_row['observation_ids'],['old-b'])
        self.assertEqual(retained_row['supporting_scanner_families'],['Bandit'])
        self.assertEqual(retained_latest['scanner_identity']['scanner_families'],['Bandit','Semgrep'])
        self.assertEqual(retained_latest['scanner_identity']['scanner_versions'],['bandit-1','semgrep-1'])
        self.assertEqual(retained_latest['supporting_evidence_refs'],['old-b','old-s'])
        self.assertEqual(retained_support['scanner_identity']['scanner_families'],['Bandit'])
        self.assertEqual(retained_support['scanner_identity']['scanner_versions'],[])
        self.assertEqual(retained_support['supporting_evidence_refs'],['old-b'])
        self.assertTrue(retained['findings.json'][0]['evidence_reused'])
        many_ids=[f'obs-v1:{index:064x}' for index in range(101)]
        many_identity='sid-v1:'+'7'*64
        many_finding=finding(many_identity,'Semgrep',many_ids[0])
        many_finding['observation_ids']=many_ids
        many_finding['evidence']=initial_trust(
            finding_id=many_identity,repository='owner/repo',path='app.py',
            evidence_source='DETERMINISTIC',scanner_families=['Semgrep'],
            scanner_versions=['2.0'],observation_ids=many_ids,run=run)
        many_channel=channel('semgrep','Semgrep','COMPLETED',many_ids[0])
        many_channel.update(observation_count=len(many_ids),observation_ids=many_ids)
        many_new={**new_snapshot,
                  'analysis_channels':[many_channel,channel('bandit','Bandit','NOT_SELECTED',None)],
                  'observations':[observation(value,'Semgrep') for value in many_ids],
                  'canonical_findings':[many_finding],
                  'finding_count':1,'observation_count':len(many_ids)}
        many_merged,_=merge_channel_documents(
            documents(old_snapshot,[]),documents(many_new,[]),['semgrep'])
        many_row=next(row for row in many_merged['snapshot.json']['canonical_findings']
                      if row['stable_id']==many_identity)
        many_refs=many_row['evidence']['current_support']['supporting_evidence_refs']
        self.assertEqual(len(many_row['observation_ids']),101)
        self.assertEqual(len(many_refs),100)
        self.assertRegex(many_refs[-1],r'^observation-set:sha256:[0-9a-f]{64}:count:101$')
        reviewed_old=deepcopy(old_collision_finding)
        reviewed_old['evidence']=apply_review_decision(
            reviewed_old['evidence'],
            {'stable_id':'same-finding','status':'CONFIRMED','effective_status':'CONFIRMED',
             'reviewed_by':'security-lead:7','reviewed_at':'2026-12-17T00:00:00Z',
             'rationale':'Validated reachability.','source_sha':'a'*40,
             'scope':'Exact stable finding and source revision.','impact':'Production data exposure.'},
            applied_at='2026-12-18T00:00:00Z')
        immutable_history=deepcopy(reviewed_old['evidence']['transition_history'])
        reviewed_collision,_=merge_channel_documents(
            documents({**collision_old,'canonical_findings':[reviewed_old]},[]),
            documents(collision_new,[]),['semgrep'])
        reviewed_evidence=reviewed_collision['snapshot.json']['canonical_findings'][0]['evidence']
        self.assertEqual(reviewed_evidence['state'],'confirmed')
        self.assertEqual(reviewed_evidence['transition_history'],immutable_history)
        self.assertEqual(reviewed_evidence['current_support']['scanner_identity']['scanner_families'],
                         ['Bandit','Semgrep'])
        newly_reviewed=deepcopy(new_collision_finding)
        newly_reviewed['evidence']=apply_review_decision(
            newly_reviewed['evidence'],
            {'stable_id':'same-finding','status':'FALSE_POSITIVE','effective_status':'FALSE_POSITIVE',
             'reviewed_by':'security-lead:8','reviewed_at':'2026-12-17T00:00:00Z',
             'rationale':'Confirmed fixture-only path.','source_sha':'a'*40,
             'scope':'Exact stable finding and source revision.'},
            applied_at='2026-12-18T00:00:00Z')
        new_review_collision,_=merge_channel_documents(
            documents(collision_old,[]),
            documents({**collision_new,'canonical_findings':[newly_reviewed]},[]),['semgrep'])
        new_review_evidence=new_review_collision['snapshot.json']['canonical_findings'][0]['evidence']
        self.assertEqual(new_review_evidence['state'],'false_positive')
        self.assertEqual([row['to_state'] for row in new_review_evidence['transition_history']],
                         ['observed','false_positive'])
        divergent_collision,_=merge_channel_documents(
            documents({**collision_old,'canonical_findings':[reviewed_old]},[]),
            documents({**collision_new,'canonical_findings':[newly_reviewed]},[]),['semgrep'])
        divergent_evidence=divergent_collision['snapshot.json']['canonical_findings'][0]['evidence']
        self.assertEqual(divergent_evidence['transition_history'],immutable_history)
        self.assertFalse(divergent_evidence['gate_candidate'])
        self.assertIn('incomplete_evidence',divergent_evidence['gate_reasons'])
        malformed=deepcopy(retained_finding)
        malformed['evidence']={'schema_version':'finding-evidence-state-v1'}
        recovered,_=merge_channel_documents(
            documents({**retained_old,'canonical_findings':[malformed]},[]),
            documents(empty_rerun,[]),['semgrep'])
        recovered_snapshot=recovered['snapshot.json']['canonical_findings'][0]
        recovered_row=recovered['findings.json'][0]
        self.assertEqual(recovered_snapshot['evidence']['state'],'incomplete')
        self.assertEqual(recovered_row['evidence']['state'],'incomplete')
        self.assertFalse(recovered_row['evidence']['gate_candidate'])
        not_applicable={**new_snapshot,
                        'analysis_channels':[channel('semgrep','Semgrep','NOT_APPLICABLE',None),
                                             channel('bandit','Bandit','NOT_SELECTED',None)],
                        'observations':[],'canonical_findings':[],
                        'finding_count':0,'observation_count':0}
        with self.assertRaisesRegex(ValueError,'No selected scanner channel produced valid evidence'):
            merge_channel_documents(documents(old_snapshot,[]),documents(not_applicable,[]),['semgrep'])

    def test_publication_has_one_scan_key_qualified_canonical_target(self):
        config = {'analysis_repository': 'owner/repo', 'report_release': 'analysis-scans/1/index', 'project_id': '1'}
        scan_identity=build_scan_identity(42,'branch-7',0,'8'*40)
        rows = [{
            'id':'target-7','head_sha':'8'*40,'status':'collected','scan_run_id':8,'run_attempt':1,
            'kind':'branch','branch':'branch-7','source_repository':'owner/source',
            'client_request_id':'request-7','requested_channels':['semgrep'],'scan_identity':scan_identity,
            'workflow_provenance': {'status':'valid','coordinator_head_sha':'c'*40,
                                    'workflow_path':'.github/workflows/code-analysis-coordinator.yml',
                                    'workflow_run_id':99,'workflow_run_attempt':2,
                                    'approved_tooling_sha':'a'*40,'workflow_definition_sha':'d'*40,
                                    'workflow_definition_digest':'e'*64,'called_workflows':{}},
        }]
        state = {'project_id':'1','preferred_branch':'branch-7','last_request_id':'request-7','targets':rows,
                 'requests':[{'request_id':'request-7','head_sha':rows[0]['head_sha'],
                              'scan_run_id':rows[0]['scan_run_id'],'status':'published','scan_identity':scan_identity}]}

        def collect(_config, row, destination):
            destination.mkdir(parents=True, exist_ok=True)
            channels=[{'channel':'semgrep','name':'Semgrep','status':'COMPLETED','class':'security','findings':0,'observation_count':0,'observation_ids':[],'reason':''}]
            report={'analyzed_sha': row['head_sha'], 'status': 'complete','channels':channels,'finding_count':0,'observation_count':0,'tooling_sha':'a'*40,'profile_digest':'b'*64}
            (destination / 'findings.json').write_text('[]',encoding='utf-8')
            (destination / 'snapshot.json').write_text(json.dumps({'schema_version':'snapshot-v2','analysis_channels':channels,'analysis_channel_count':1,'observations':[],'canonical_findings':[],'ai_advisories':[],'finding_count':0,'observation_count':0,'publication_gate':{'policy':'static-evidence-v1','channel_ids':['semgrep'],'satisfied':True}}),encoding='utf-8')
            (destination / 'report.json').write_text(json.dumps(report),encoding='utf-8')
            return {**report,
                    'generated_at': f"2026-10-10T00:{row['scan_run_id']:02d}:00Z",
                    'producer_runs': [{'id': str(row['scan_run_id'])}]}

        with patch('scripts.code_analysis.repository_service.github.collect', side_effect=collect), \
                patch('scripts.code_analysis.repository_service.github.discover', return_value=rows), \
                patch('scripts.code_analysis.repository_service.github.cf_api'), \
                patch('scripts.code_analysis.repository_service.accept', return_value=True), \
                patch('scripts.code_analysis.repository_service.release_manifest.read', return_value={}), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
            result = report_publication(config, state, config['report_release'])

        self.assertEqual(len(result['targets']), 1)
        target = result['targets'][0]
        self.assertEqual(target['id'], 'current:1')
        self.assertEqual(target['original_target_id'], 'target-7')
        self.assertEqual(target['branch'], 'branch-7')
        self.assertEqual(target['head_sha'], rows[0]['head_sha'])
        self.assertEqual(target['workflow_provenance'], rows[0]['workflow_provenance'])
        self.assertEqual(result['storage_scope'],f'analysis-scans/{scan_identity["key"]}')
        self.assertEqual(write.call_args_list[0].args[2]['current_target_id'], 'current:1')
        self.assertEqual(write.call_args_list[-1].args[2]['preferred_scan_key'],scan_identity['key'])

    def test_publication_without_canonical_scan_identity_writes_no_report(self):
        from scripts.code_analysis.repository_service import report_publication
        state={'project_id':'1','analysis_repository':'owner/runner','source_repository':'owner/source',
               'preferred_branch':'main','targets':[],'requests':[]}
        with patch('scripts.code_analysis.repository_service.release_manifest.read',return_value={}), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
            result=report_publication({'project_id':'1','analysis_repository':'owner/runner'},state,'analysis-scans/1/index')
        self.assertEqual(result['targets'],[])
        write.assert_not_called()

    def test_requested_v6_publication_fails_closed_instead_of_reporting_published_zero(self):
        from scripts.code_analysis.repository_service import report_publication
        scan_identity = build_scan_identity(42, 'main', 0, 'a' * 40)
        row = {'id':'main','head_sha':'a'*40,'status':'collected','scan_run_id':12,'run_attempt':1,
               'kind':'branch','branch':'main','scan_identity':scan_identity,
               'requested_channels':['semgrep'],'client_request_id':'request-main'}
        state = {'project_id':'1','preferred_branch':'main','last_request_id':'request-main','targets':[row],
                 'requests':[{'request_id':'request-main','head_sha':'a'*40,'scan_run_id':12,
                              'status':'scanning','scan_identity':scan_identity}]}
        with patch('scripts.code_analysis.repository_service.github.collect',side_effect=RuntimeError('artifact rejected')), \
                patch('scripts.code_analysis.repository_service.recover_expired_evidence',return_value=False), \
                patch('scripts.code_analysis.repository_service.release_manifest.read',return_value={}), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
            with self.assertRaisesRegex(RuntimeError,'Canonical scan publication failed: artifact rejected'):
                report_publication({'project_id':'1','analysis_repository':'owner/repo'},state,
                                   'analysis-scans/1/index',required_request_id='request-main')
        write.assert_not_called()

    def test_historical_request_on_unclaimed_project_does_not_block_active_project_publication(self):
        from scripts.code_analysis.repository_service import report_publication
        scan_identity = build_scan_identity(42, 'main', 0, 'a' * 40)
        stale = {'id':'main','head_sha':'a'*40,'status':'superseded','kind':'branch','branch':'main',
                 'scan_identity':scan_identity,'client_request_id':'historical-request',
                 'error':'Automatic discovery no longer launches scans; submit an explicit request.'}
        state = {'project_id':'other','preferred_branch':'main','last_request_id':'historical-request',
                 'targets':[stale],
                 'requests':[{'request_id':'historical-request','head_sha':'a'*40,
                              'status':'failed','scan_identity':scan_identity}]}
        with patch('scripts.code_analysis.repository_service.release_manifest.read',return_value={}), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
            result = report_publication(
                {'project_id':'other','analysis_repository':'owner/repo'}, state,
                'analysis-scans/other/index')
        self.assertEqual(result['targets'], [])
        write.assert_not_called()

    def test_cached_and_collected_v6_reuse_still_update_the_selectable_scan_index(self):
        scan_identity = build_scan_identity(42, 'main', 0, 'a' * 40)
        asset = 'analysis-' + '1' * 64 + '.json.gz'
        previous_target = {'id':'current:1','canonical_target_id':'current:1','original_target_id':'main',
                           'head_sha':'a'*40,'analyzed_sha':'a'*40,'status':'complete','report_status':'complete',
                           'lifecycle_status':'completed','collected_run':'12-1','documents':{'report.json':asset},
                           'assets':{asset:{'bytes':10,'sha256':'1'*64}},'scan_identity':scan_identity,
                           'storage_scope':f'analysis-scans/{scan_identity["key"]}'}
        previous = {'schema_version':'analysis-report-v1','project_id':'1','analysis_repository':'owner/repo',
                    'current_target_id':'current:1','targets':[previous_target],'scan_identity':scan_identity,
                    'storage_scope':f'analysis-scans/{scan_identity["key"]}'}
        index = {'schema_version':'analysis-scan-index-v1','project_id':'1','analysis_repository':'owner/repo',
                 'preferred_branch':'main','preferred_scan_key':scan_identity['key'],'available_scans':[]}
        for status in ('cached','collected'):
            with self.subTest(status=status):
                row = {'id':'main','head_sha':'a'*40,'status':status,'scan_run_id':12,'run_attempt':1,
                       'kind':'branch','branch':'main','scan_identity':scan_identity,
                       'requested_channels':['semgrep'],'client_request_id':'request-main'}
                state = {'project_id':'1','preferred_branch':'main','last_request_id':'request-main','targets':[row],
                         'requests':[{'request_id':'request-main','head_sha':'a'*40,'scan_run_id':12,
                                      'status':'reused','scan_identity':scan_identity}]}
                with patch('scripts.code_analysis.repository_service.github.collect') as collect, \
                        patch('scripts.code_analysis.repository_service.release_manifest.read',side_effect=[index,previous]), \
                        patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
                    result = report_publication({'project_id':'1','analysis_repository':'owner/repo'},state,'analysis-scans/1/index')
                collect.assert_not_called()
                self.assertEqual(result['targets'][0]['lifecycle_status'],'completed')
                self.assertEqual([call.args[1] for call in write.call_args_list],
                                 [f'analysis-scans/{scan_identity["key"]}/manifest','analysis-scans/1/index'])
                self.assertEqual(write.call_args_list[-1].args[2]['latest_scan_key'],scan_identity['key'])

    def test_publication_failure_persists_bounded_recovery_intent_before_raising(self):
        from scripts.code_analysis.repository_service import publish_and_persist_recovery
        state = {'targets':[{'id':'main','status':'collected'}]}
        def fail(_config, mutable, _report_release, _document, _required_request_id):
            mutable['targets'][0].update(status='queued',evidence_retries=1,recovery_reason='replacement queued')
            raise RuntimeError('publication failed')
        with patch('scripts.code_analysis.repository_service.report_publication',side_effect=fail), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
            with self.assertRaisesRegex(RuntimeError,'publication failed'):
                publish_and_persist_recovery({},state,'analysis-scans/1/index','state-release',{})
        write.assert_called_once_with({},'state-release',state)
        self.assertEqual(state['targets'][0]['evidence_retries'],1)

    def test_report_assets_are_uploaded_under_repository_qualified_keys(self):
        config = {'analysis_repository': 'Owner/Repo', 'report_release': 'analysis-scans/1/index', 'project_id':'1'}
        scan_identity = build_scan_identity(42, 'main', 0, 'a' * 40)
        state = {'last_request_id':'request-one','preferred_branch':'main','targets': [{'id': 'one', 'head_sha': 'a' * 40, 'status': 'collected',
                              'scan_run_id': 12, 'run_attempt': 1, 'kind': 'branch', 'branch': 'main',
                              'scan_identity': scan_identity, 'requested_channels':['semgrep'],
                              'client_request_id':'request-one'}]}
        uploaded = []

        def collect(_config, _row, destination):
            destination.mkdir(parents=True, exist_ok=True)
            channels=[{'channel':'semgrep','name':'Semgrep','status':'COMPLETED','class':'security','findings':0,'observation_count':0,'observation_ids':[],'reason':''}]
            report={'analyzed_sha':'a'*40,'status':'complete','channels':channels,'finding_count':0,'observation_count':0,'tooling_sha':'a'*40,'profile_digest':'b'*64,'generated_at':'2026-12-18T00:00:00Z'}
            (destination/'findings.json').write_text('[]',encoding='utf-8')
            (destination/'snapshot.json').write_text(json.dumps({'schema_version':'snapshot-v2','analysis_channels':channels,'analysis_channel_count':1,'observations':[],'canonical_findings':[],'ai_advisories':[],'finding_count':0,'observation_count':0,'publication_gate':{'policy':'static-evidence-v1','channel_ids':['semgrep'],'satisfied':True}}),encoding='utf-8')
            (destination/'report.json').write_text(json.dumps(report),encoding='utf-8')
            return report

        def upload(_config, path, **kwargs):
            uploaded.append((path, kwargs))

        with patch('scripts.code_analysis.repository_service.github.collect', side_effect=collect), \
                patch('scripts.code_analysis.repository_service.github.discover', return_value=[state['targets'][0]]), \
                patch('scripts.code_analysis.repository_service.github.cf_api', side_effect=upload), \
                patch('scripts.code_analysis.repository_service.accept', return_value=True), \
                patch('scripts.code_analysis.repository_service.release_manifest.read', return_value={}), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
            report_publication(config, state, config['report_release'])

        paths = [row[0] for row in uploaded]
        scope = f'analysis-scans/{scan_identity["key"]}'
        report_assets=[path for path in paths if re.match(rf'^/api/report/repositories/owner/repo/{scope}/analysis-[a-f0-9]{{64}}\.json\.gz$', path)]
        self.assertGreaterEqual(len(report_assets), 4)
        self.assertEqual(sum(bool(re.match(rf'^/api/report/repositories/owner/repo/{scope}/audit-[a-f0-9]{{64}}\.zip$', path)) for path in paths),1)
        self.assertEqual([call.args[1] for call in write.call_args_list],
                         [f'{scope}/manifest', config['report_release']])
        target=write.call_args_list[0].args[2]['targets'][0]
        references=target['documents']
        self.assertEqual(len({references[name] for name in ('project-overview.json','report.json','findings.json')}),3)

    def test_feature_branch_publication_indexes_without_replacing_preferred_branch(self):
        config = {'analysis_repository':'owner/repo','report_release':'analysis-scans/1/index','project_id':'1'}
        main_identity = build_scan_identity(42, 'main', 0, 'a' * 40)
        feature_identity = build_scan_identity(42, 'feature/isolation', 0, 'b' * 40)
        asset = 'analysis-' + '1' * 64 + '.json.gz'
        main = {'id':'current:1','canonical_target_id':'current:1','original_target_id':'branch-main',
                'head_sha':'a'*40,'analyzed_sha':'a'*40,'branch':'main','kind':'branch',
                'status':'complete','report_status':'complete','lifecycle_status':'completed',
                'documents':{'report.json':asset},'assets':{asset:{'bytes':10,'sha256':'1'*64}},
                'scan_identity':main_identity,'storage_scope':f'analysis-scans/{main_identity["key"]}'}
        previous = {'schema_version':'analysis-scan-index-v1','project_id':'1','analysis_repository':'owner/repo',
                    'preferred_branch':'main','preferred_scan_key':main_identity['key'],
                    'available_scans':[{'scan_key':main_identity['key'],'repo_id':42,'branch_name':'main','pr_number':0,'head_sha':'a'*40}]}
        row = {'id':'feature','head_sha':'b'*40,'status':'collected','scan_run_id':12,'run_attempt':1,
               'kind':'branch','branch':'feature/isolation','scan_identity':feature_identity,
               'requested_channels':['semgrep'],'client_request_id':'request-feature'}
        state = {'project_id':'1','analysis_repository':'owner/repo','source_repository':'owner/source',
                 'preferred_branch':'main','last_request_id':'request-feature','targets':[row],'requests':[]}
        def collect(_config, _row, destination):
            destination.mkdir(parents=True, exist_ok=True)
            channels=[{'channel':'semgrep','name':'Semgrep','status':'COMPLETED','class':'security','findings':0,'observation_count':0,'observation_ids':[],'reason':''}]
            report={'analyzed_sha':'b'*40,'status':'complete','channels':channels,'finding_count':0,'observation_count':0,'tooling_sha':'a'*40,'profile_digest':'b'*64,'generated_at':'2026-12-18T00:00:00Z'}
            (destination/'findings.json').write_text('[]',encoding='utf-8')
            (destination/'snapshot.json').write_text(json.dumps({'schema_version':'snapshot-v2','analysis_channels':channels,'analysis_channel_count':1,'observations':[],'canonical_findings':[],'ai_advisories':[],'finding_count':0,'observation_count':0,'publication_gate':{'policy':'static-evidence-v1','channel_ids':['semgrep'],'satisfied':True}}),encoding='utf-8')
            (destination/'report.json').write_text(json.dumps(report),encoding='utf-8')
            return report
        with patch('scripts.code_analysis.repository_service.github.collect',side_effect=collect), \
                patch('scripts.code_analysis.repository_service.github.discover',return_value=[row]), \
                patch('scripts.code_analysis.repository_service.github.cf_api'), \
                patch('scripts.code_analysis.repository_service.accept',return_value=True), \
                patch('scripts.code_analysis.repository_service.release_manifest.read',return_value=previous), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
            result=report_publication(config,state,config['report_release'])
        pointer=write.call_args_list[-1].args[2]
        self.assertEqual(result['scan_identity'],feature_identity)
        self.assertEqual(pointer['preferred_scan_key'],main_identity['key'])
        self.assertEqual(pointer['available_scans'][0]['scan_key'],feature_identity['key'])

    def test_strict_v6_pr_publication_updates_selector_without_replacing_main(self):
        config = {'analysis_repository':'owner/repo','report_release':'analysis-scans/1/index','project_id':'1'}
        main_identity = build_scan_identity(42, 'main', 0, 'a' * 40)
        pr_identity = build_scan_identity(42, 'feat/scanner-portfolio-kotlin', 410, 'b' * 40)
        context = {'number':410,'head_repository':'owner/source','head_repository_id':42,
                   'head_branch':'feat/scanner-portfolio-kotlin','head_sha':'b'*40,
                   'base_repository':'owner/source','base_branch':'main','base_sha':'a'*40}
        index = {'schema_version':'analysis-scan-index-v1','project_id':'1','analysis_repository':'owner/repo',
                 'preferred_branch':'main','preferred_scan_key':main_identity['key'],
                 'available_scans':[{'scan_key':main_identity['key'],'repo_id':42,
                                     'branch_name':'main','pr_number':0,'head_sha':'a'*40}]}
        row = {'id':'pr-410','head_sha':'b'*40,'status':'collected','scan_run_id':410,
               'run_attempt':1,'kind':'pr','branch':'feat/scanner-portfolio-kotlin','pr':410,
               'source_repository':'owner/source','base_sha':'a'*40,'base_branch':'main',
               'pr_context':context,'scan_identity':pr_identity,'requested_channels':['semgrep'],
               'execution_channels':['semgrep'],'client_request_id':'request-pr-410'}
        state = {'project_id':'1','analysis_repository':'owner/repo','source_repository':'owner/source',
                 'preferred_branch':'main','last_request_id':'request-pr-410','targets':[row],
                 'requests':[{'request_id':'request-pr-410','head_sha':'b'*40,
                              'scan_run_id':410,'run_attempt':1,'status':'scanning',
                              'scan_identity':pr_identity}]}

        def collect(_config, _row, destination):
            destination.mkdir(parents=True, exist_ok=True)
            channels=[{'channel':'semgrep','name':'Semgrep','status':'COMPLETED','class':'security',
                       'findings':0,'observation_count':0,'observation_ids':[],'reason':''}]
            report={'analyzed_sha':'b'*40,'status':'complete','channels':channels,'finding_count':0,
                    'observation_count':0,'tooling_sha':'c'*40,'profile_digest':'d'*64,
                    'generated_at':'2026-12-18T00:00:00Z'}
            (destination/'findings.json').write_text('[]',encoding='utf-8')
            (destination/'snapshot.json').write_text(json.dumps({
                'schema_version':'snapshot-v2','analysis_channels':channels,
                'analysis_channel_count':1,'observations':[],'canonical_findings':[],
                'ai_advisories':[],'finding_count':0,'observation_count':0,
                'publication_gate':{'policy':'static-evidence-v1','channel_ids':['semgrep'],
                                    'satisfied':True}}),encoding='utf-8')
            (destination/'report.json').write_text(json.dumps(report),encoding='utf-8')
            return report

        with patch('scripts.code_analysis.repository_service.github.collect',side_effect=collect), \
                patch('scripts.code_analysis.repository_service.github.discover',return_value=[row]), \
                patch('scripts.code_analysis.repository_service.github.cf_api'), \
                patch('scripts.code_analysis.repository_service.accept',return_value=True), \
                patch('scripts.code_analysis.repository_service.release_manifest.read',return_value=index), \
                patch('scripts.code_analysis.repository_service.release_manifest.write') as write:
            result=report_publication(config,state,config['report_release'],
                                      required_request_id='request-pr-410')

        pointer=write.call_args_list[-1].args[2]
        self.assertEqual(result['scan_identity'],pr_identity)
        self.assertEqual(pointer['preferred_scan_key'],main_identity['key'])
        self.assertEqual(pointer['latest_scan_key'],pr_identity['key'])
        self.assertEqual([entry['scan_key'] for entry in pointer['available_scans']],
                         [pr_identity['key'],main_identity['key']])
        self.assertEqual(pointer['available_scans'][0]['pr_number'],410)

    def test_report_document_loading_rejects_unqualified_storage(self):
        from scripts.code_analysis.repository_service import load_report_documents
        with self.assertRaisesRegex(ValueError,'storage scope'):
            load_report_documents({'analysis_repository':'owner/repo'}, {'assets':{},'storage_scope':None})


