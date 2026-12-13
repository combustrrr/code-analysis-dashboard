"""Extension acceptance: identity, partial evidence, secrets and generated jobs."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis import extensions as e
from scripts.code_analysis import hosted as h
from scripts.code_analysis.monitoring import build_snapshot, canonicalize
from scripts.code_analysis.snapshot import build_analysis_snapshot


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.extension = h.load(Path('config/code-analysis/scanner-extension.example.json'))
        self.config = {'scanner_extensions': [self.extension]}
        self.identity = h.target('another/project', 'develop', 'a' * 40)
        self.envelope = {'schema_version': 'channel-evidence-v1', 'channel': 'ext-example',
                         'source_repository': 'another/project', 'source_sha': 'a' * 40,
                         'target_id': self.identity['id'], 'producer_run_id': '123',
                         'status': 'COMPLETED', 'reason': '', 'findings': []}

    def ingest(self):
        h.write(self.root / 'ext-example.channel-evidence', self.envelope)
        return e.ingest(self.config, self.root, self.identity, '123')

    def test_zero_failure_malformed_and_mixed_revision_are_distinct(self):
        self.assertEqual(self.ingest()[1]['ext-example']['status'], 'COMPLETED')
        self.envelope.update(status='COMPLETED_OPTIONAL', reason='No optional observations found')
        self.assertEqual(self.ingest()[1]['ext-example']['status'], 'COMPLETED_OPTIONAL')
        self.envelope.update(status='OPERATIONAL_FAILURE', reason='Unavailable vendor access')
        self.assertEqual(self.ingest()[1]['ext-example']['status'], 'OPERATIONAL_FAILURE')
        for key, value in [('source_sha', 'b'*40), ('producer_run_id', '124'), ('target_id', 'foreign')]:
            old = self.envelope[key]
            self.envelope[key] = value
            self.assertEqual(self.ingest()[1]['ext-example']['status'], 'INVALID_EVIDENCE')
            self.envelope[key] = old

    def test_new_channel_flows_to_hosted_report_without_ui_changes(self):
        self.envelope['scanner_version'] = '1.2.3'
        self.envelope['findings'] = [{'rule_id':'RULE-1', 'message':'Example finding', 'severity':'HIGH',
                                     'file':'src/example.rs', 'start_line':4}]
        raw, status = self.ingest()
        manifest, catalog = e.contracts(self.config, {'schema_version':'1','required_static_channels':[]}, {'tools':[]})
        current = canonicalize(raw, 'another/project', {'commit_sha':'a'*40,'branch':'develop',
                              'workflow_run_id':'123','generated_at':'2026-09-08T00:00:00Z'}, manifest)
        gate = {'channels':[{**manifest['required_static_channels'][0], **status['ext-example'], 'artifact_files':[]}]}
        proof = {'commit_sha':'a'*40,'workflow_run_ids':['123'], 'artifact_hashes':[{'path':'ext-example.channel-evidence','sha256':'c'*64}]}
        snapshot = build_analysis_snapshot(build_snapshot(current, gate, proof, allow_partial=True), catalog, self.root)
        report = h.build(snapshot, self.identity, self.root/'report', producer_repository='observer/host')
        self.assertEqual(report['finding_count'], 1)
        self.assertEqual(report['channels'][0]['channel'], 'ext-example')
        self.assertEqual(report['channels'][0]['scanner_version'], '1.2.3')
        self.assertIn('/another/project/blob/' + 'a'*40, h.load(self.root/'report/details/0.json')[0]['source_url'])

    def test_malformed_rows_do_not_discard_other_channels(self):
        self.envelope['findings'] = [None]
        findings, statuses = self.ingest()
        self.assertEqual(findings, [])
        self.assertEqual(statuses['ext-example']['status'], 'INVALID_EVIDENCE')

    def test_source_credentials_and_path_escapes_are_rejected(self):
        # Sentinel names prove source-mode credential mappings are rejected.
        fake_token = 'TOKEN'
        for update in [{'secrets':{'VENDOR_TOKEN':fake_token}}, {'adapter':'../outside.py'}, {'channel':'ruff'}]:
            with self.assertRaises(ValueError):
                e.registry({'scanner_extensions':[{**self.extension, **update}]})

    def test_generated_vendor_jobs_do_not_checkout_source(self):
        import yaml

        from scripts.code_analysis import generate_source_workflow as generator
        shutil.copytree('.github/workflows', self.root/'.github/workflows')
        shutil.copytree('config/code-analysis/workflow-templates',
                        self.root/'config/code-analysis/workflow-templates')
        shutil.copytree('.ci', self.root/'.ci')
        config = h.load(Path('config/code-analysis/service.json'))
        # The value names a secret variable and contains no secret material.
        secret_variable = 'VENDOR_ACCESS_TOKEN'
        vendor = {**self.extension, 'channel':'ext-vendor', 'name':'Vendor example', 'mode':'vendor',
                  'secrets':{'VENDOR_TOKEN':secret_variable}}
        config['scanner_extensions'] = [self.extension, vendor]
        h.write(self.root/'config/code-analysis/service.json', config)
        with patch.object(generator, 'ROOT', self.root):
            jobs = yaml.safe_load(generator.generate())['jobs']
        self.assertNotIn('secrets.VENDOR_ACCESS_TOKEN', json.dumps(jobs['ext-example']))
        self.assertNotIn('source_repository', json.dumps(jobs['ext-vendor']))
        self.assertIn('secrets.VENDOR_ACCESS_TOKEN', json.dumps(jobs['ext-vendor']))
        self.assertIn('ext-example', jobs['report']['needs'])
        self.assertEqual(jobs['ext-example']['permissions'], {'contents':'read', 'actions':'read'})

    def test_sensitive_adapter_text_is_withheld(self):
        self.extension['sensitive'] = True
        self.envelope['findings'] = [{'rule_id':'SECRET', 'message':'secret-value', 'severity':'HIGH',
                                     'file':'src/config.py', 'start_line':4}]
        raw, _ = self.ingest()
        self.assertNotIn('secret-value', json.dumps(raw))
        self.assertEqual(raw[0]['rule_concept'], 'hardcoded-secret')

    def test_governed_ai_advisory_keeps_stable_identity_provenance_and_telemetry(self):
        service = h.load(Path('config/code-analysis/service.json'))
        extension = next(row for row in service['scanner_extensions']
                         if row['channel'] == 'ext-governed-ai-reviewer')
        config = {'scanner_extensions': [extension]}
        finding_id = 'ai-finding-v1:' + 'd' * 64
        envelope = {
            'schema_version':'channel-evidence-v1','channel':'ext-governed-ai-reviewer',
            'source_repository':'another/project','source_sha':'a'*40,
            'target_id':self.identity['id'],'producer_run_id':'123','status':'POLICY_FINDINGS',
            'reason':'Governed advisory evidence retained','findings':[{
                'rule_id':'ai.review-input','message':'Review input validation','severity':'MEDIUM',
                'file':'src/app.py','start_line':3,'end_line':5,'native_result_id':finding_id,
                'category':'SECURITY','confidence':0.82,'title':'Review input validation',
                'evidence':'A bounded data flow was identified.','remediation':'Validate against a schema.',
                'provenance':'ai_agent','agent_id':'security-reviewer',
                'model_id':'fixture/read-only-reviewer-v1'}],
            'telemetry':{'schema_version':'ai-execution-telemetry-v1','execution_status':'succeeded',
                         'dlp_status':'allowed','budget_status':'settled','provider_status':'called',
                         'finding_status':'accepted','model':'fixture/read-only-reviewer-v1',
                         'prompt_tokens':25,'completion_tokens':10,'estimated_usd':'0.000055000',
                         'actual_usd':'0.000055000','pricing_revision':'test','attempts':1,
                         'redaction_count':0}}
        h.write(self.root/'ext-governed-ai-reviewer.channel-evidence',envelope)
        raw,status=e.ingest(config,self.root,self.identity,'123')
        manifest,catalog=e.contracts(config,{'schema_version':'1','required_static_channels':[]},{'tools':[]})
        current=canonicalize(raw,'another/project',{'commit_sha':'a'*40,'branch':'develop',
            'workflow_run_id':'123','generated_at':'2026-12-09T00:00:00Z'},manifest,catalog)
        gate={'channels':[{**manifest['required_static_channels'][0],**status['ext-governed-ai-reviewer'],'artifact_files':[]}]}
        proof={'commit_sha':'a'*40,'workflow_run_ids':['123'],'artifact_hashes':[{'path':'ext-governed-ai-reviewer.channel-evidence','sha256':'c'*64}]}
        snapshot=build_analysis_snapshot(build_snapshot(current,gate,proof,allow_partial=True),catalog,self.root)
        report=h.build(snapshot,self.identity,self.root/'ai-report',producer_repository='observer/host')
        details=h.load(self.root/'ai-report/details/0.json')
        self.assertEqual(snapshot['ai_advisories'][0]['stable_id'],finding_id)
        self.assertEqual(report['channels'][0]['ai_execution']['budget_status'],'settled')
        self.assertEqual(details[0]['provenance'],'ai_agent')
        self.assertEqual(details[0]['ai_advisory']['remediation'],'Validate against a schema.')

    def test_repository_setup_does_not_reuse_current_repository_identity(self):
        from scripts.code_analysis.configure_instance import configure
        template = h.load(Path('config/code-analysis/service.json'))
        result = configure(template, 'new/source', 'new/observer', 'new/reports', 'develop', {**template['profile'], 'python_root':'src'})
        self.assertEqual(result['source_repository'], 'new/source')
        self.assertEqual(result['preferred_branch'], 'develop')
        self.assertEqual(result['scanner_extensions'], [])
        self.assertEqual(template['source_repository'], 'ARYDESTROYER/Kavach-AgenticSOC')

    def test_extension_runner_verifies_materialized_tooling_not_caller_sha(self):
        from scripts.code_analysis import extension_runner
        git = str(self.root / 'trusted-git')
        with patch.object(extension_runner, 'required_executable', return_value=git), \
                patch.object(extension_runner.subprocess, 'check_output', return_value='b' * 40 + '\n') as check:
            self.assertEqual(extension_runner.checked_out_tooling_sha(self.root), 'b' * 40)
        check.assert_called_once_with(
            [git, '-C', str(self.root), 'rev-parse', 'HEAD'], text=True)

    def test_extension_runner_preserves_only_reviewed_ai_telemetry(self):
        from scripts.code_analysis.extension_runner import merge_adapter_result
        telemetry = {'schema_version':'ai-execution-telemetry-v1',
                     'execution_status':'succeeded','budget_status':'settled'}
        envelope = {'status':'OPERATIONAL_FAILURE'}
        merge_adapter_result(envelope, {'status':'COMPLETED','reason':'','findings':[],
                                        'telemetry':telemetry,'raw_provider_output':'withheld'},
                             {'evidence_source':'AI_ADVISORY'})
        self.assertEqual(envelope['telemetry'],telemetry)
        self.assertNotIn('raw_provider_output',envelope)
        with self.assertRaises(KeyError):
            merge_adapter_result({}, {'status':'COMPLETED','reason':'','findings':[]},
                                 {'evidence_source':'AI_ADVISORY'})

    def test_ai_telemetry_rejects_unbounded_or_secret_bearing_labels(self):
        with self.assertRaises(ValueError):
            e.ai_telemetry({'schema_version':'ai-execution-telemetry-v1',
                            'execution_status':'quarantined',
                            'denial_reason':'Bearer secret-provider-value'})


if __name__ == '__main__':
    unittest.main()
