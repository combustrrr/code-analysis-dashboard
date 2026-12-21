import json
import unittest

from scripts.code_analysis.executable_surface import (
    GOVERNED_WORKFLOW_PATHS,
    TRIGGER_PATTERNS,
    WORKFLOW_PATHS,
    relevant,
)
from scripts.code_analysis.promote_tooling import (
    AUDIT_JSON,
    AUDIT_MD,
    FILES,
    PROJECTS_FILE,
    expected_changed_files,
    ensure_approved_ref,
    replacement,
    supersede_stale_rollouts,
)
from scripts.code_analysis.scanner_catalog import identity as scanner_catalog_identity


class PromotionTests(unittest.TestCase):
    def test_approved_dispatch_ref_is_created_idempotently_and_never_moved(self):
        pin='b'*40
        calls=[]
        def api(path,body=None):
            calls.append((path,body))
            self.assertIsNotNone(body)
            assert body is not None
            return {'ref':body['ref'],'object':{'sha':body['sha']}}
        self.assertEqual(ensure_approved_ref(api,lambda _name:[],pin),'tooling-approved/'+pin)
        self.assertEqual(calls[-1],('git/refs',{'ref':'refs/tags/tooling-approved/'+pin,'sha':pin}))
        existing=lambda _name:[{'ref':'refs/tags/tooling-approved/'+pin,'object':{'sha':pin}}]
        self.assertEqual(ensure_approved_ref(api,existing,pin),'tooling-approved/'+pin)
        tampered=lambda _name:[{'ref':'refs/tags/tooling-approved/'+pin,'object':{'sha':'c'*40}}]
        with self.assertRaisesRegex(ValueError,'does not match'):
            ensure_approved_ref(api,tampered,pin)

    def test_identical_generated_audits_allow_one_file_promotion(self):
        current = {
            PROJECTS_FILE: '{"tooling_sha":"old"}\n',
            AUDIT_JSON: '{"same":true}\n',
            AUDIT_MD: '# Same\n',
        }
        expected = {
            **current,
            PROJECTS_FILE: '{"tooling_sha":"new"}\n',
        }
        self.assertEqual(expected_changed_files(current, expected), {PROJECTS_FILE})

    def test_a_rollout_pinned_to_an_older_head_is_closed_not_left_to_wedge_reconciliation(self):
        current,older='c'*40,'a'*40
        stale={'number':527,'head':{'ref':'tooling-rollout/'+older}}
        fresh={'number':540,'head':{'ref':'tooling-rollout/'+current}}
        calls=[]
        def api(path,body=None,method=None):
            calls.append((path,body,method))
            return {}
        self.assertEqual(supersede_stale_rollouts(api,[stale,fresh],current),[fresh])
        self.assertEqual(calls,[('pulls/527',{'state':'closed'},'PATCH')])
        calls.clear()
        self.assertEqual(supersede_stale_rollouts(api,[fresh],current),[fresh])
        self.assertEqual(supersede_stale_rollouts(api,[],current),[])
        self.assertEqual(calls,[])
        with self.assertRaisesRegex(ValueError,'Unrecognized rollout branch'):
            supersede_stale_rollouts(api,[{'number':1,'head':{'ref':'tooling-rollout/main'}}],current)
        self.assertEqual(calls,[])

    def test_managed_file_comparison_rejects_incomplete_inputs(self):
        with self.assertRaises(ValueError):
            expected_changed_files({PROJECTS_FILE: "old"}, {PROJECTS_FILE: "new"})

    def test_changes_only_exact_immutable_pins(self):
        files={PROJECTS_FILE:json.dumps({'tooling_sha':'a'*40,'projects':[{'id':'1'}]})}
        definition={'schema_version':'workflow-definition-v1','sha':'b'*40,'digest':'c'*64,
                    'workflows':{path:'d'*64 for path in WORKFLOW_PATHS}}
        catalog=scanner_catalog_identity()
        result=replacement(files,'b'*40,definition,catalog)
        self.assertEqual(set(result),set(FILES))
        promoted=json.loads(result[PROJECTS_FILE])
        self.assertEqual(promoted['projects'][0]['id'],'1')
        self.assertEqual(promoted['projects'][0]['enabled_scanners'],sorted(catalog['baseline_channels']+catalog['extension_channels']))
        self.assertEqual(promoted['scanner_catalog'],catalog)
        self.assertEqual(json.loads(result[AUDIT_JSON])['schema_version'],'portfolio-gap-audit-v1')
        self.assertTrue(result[AUDIT_MD].startswith('# Portfolio Gap Audit\n'))
        self.assertTrue(all('a'*40 not in x for x in result.values()))
        with self.assertRaises(ValueError):replacement(files,'main',definition,catalog)
    def test_docs_and_pin_only_commits_do_not_loop(self):
        for path in ['Journal.md','.github/code-analysis/projects.json']:
            self.assertFalse(relevant(path))
        for path in ['.ci/requirements.txt','scripts/code_analysis/portable_runner.py','.github/workflows/reusable-source.yml']:
            self.assertTrue(relevant(path))

    def test_every_executable_surface_is_governed(self):
        for path in [
            *GOVERNED_WORKFLOW_PATHS,
            '.github/workflows/06-canary-validation.yml',
            '.github/workflows/09-coderabbit-advisory-refresh.yml',
            'analysis-launcher/auth-exchange.mjs',
            'scripts/code_analysis/portable_runner.py',
            'config/code-analysis/service.json',
            '.ci/requirements.txt',
            'sonar-project.properties',
        ]:
            self.assertTrue(relevant(path), path)

    def test_rollout_filter_has_exact_canonical_parity(self):
        from pathlib import Path

        import yaml

        workflow=yaml.safe_load(Path('.github/workflows/15-tooling-rollout.yml').read_text())
        events=workflow.get(True,workflow.get('on'))
        self.assertEqual(tuple(events['push']['paths']),TRIGGER_PATTERNS)

    def test_sonar_profile_retains_vendor_identity(self):
        from pathlib import Path
        content=Path('sonar-project.properties').read_text()
        self.assertIn('sonar.projectKey=combustrrr_code-analysis-dashboard',content)
        self.assertIn('sonar.organization=combustrrr',content)

    def test_promotion_is_separate_from_credential_free_validation(self):
        from pathlib import Path

        import yaml
        workflow=yaml.safe_load(Path('.github/workflows/15-tooling-rollout.yml').read_text())
        self.assertEqual(workflow['permissions'],{'contents':'read'})
        self.assertNotIn('secrets.',json.dumps(workflow['jobs']['validate']))
        self.assertEqual(workflow['jobs']['promote']['needs'],['approved_ref','validate'])
        approved=json.dumps(workflow['jobs']['approved_ref'])
        self.assertIn('--ensure-approved-ref',approved)
        self.assertIn('SCANNER_UPDATE_TOKEN',approved)
        self.assertIn('scanner_smoke',json.dumps(workflow['jobs']['validate']))
        reconcile=json.dumps(workflow['jobs']['promote'])
        self.assertIn('deadline=$((SECONDS + 30 * 60))',reconcile)
        self.assertIn('while (( SECONDS < deadline ))',reconcile)
        self.assertGreater(workflow['jobs']['promote']['timeout-minutes'],30)
        self.assertIn('startswith(\\"tooling-rollout/\\")',reconcile)
        self.assertNotIn('workflow_run',json.dumps(workflow.get(True,workflow.get('on'))))

    def test_unapproved_definition_cannot_start_scanners_or_publication(self):
        from pathlib import Path

        import yaml

        workflow=yaml.safe_load(Path('.github/workflows/code-analysis-coordinator.yml').read_text())
        jobs=workflow['jobs']
        for name in ('heartbeat','vendor','dashboard_profile','agentic_profile','publish'):
            self.assertIn("provenance_valid == 'true'",jobs[name]['if'],name)
        self.assertIn('workflow_provenance_status',json.dumps(jobs['complete']))
        claim=json.dumps(jobs['claim'])
        for field in ('coordinator_head_sha','workflow_path','workflow_run_id','workflow_run_attempt'):
            self.assertIn(field,claim)
