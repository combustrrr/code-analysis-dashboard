import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts.code_analysis import ensure_sonar_browse as ensure_browse
from scripts.code_analysis import probe_sonar_access as probe
from scripts.code_analysis.generate_source_workflow import diagnostics, generate
from scripts.code_analysis.sonar_identity import project_identity


class ScannerAccessTests(unittest.TestCase):
    def test_reusable_source_inputs_match_trusted_caller(self):
        for path in ('.github/workflows/reusable-source.yml',
                     '.github/workflows/reusable-source-full.yml'):
            workflow = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
            trigger = workflow.get('on', workflow.get(True))
            self.assertNotIn('concurrency', workflow)
            self.assertEqual(
                set(trigger['workflow_call']['inputs']),
                {'target', 'tooling_sha', 'request_id'},
            )

    def test_source_profiles_run_independently_from_vendor_evidence(self):
        workflow = yaml.safe_load(Path('.github/workflows/code-analysis-coordinator.yml').read_text(encoding='utf-8'))
        for name in ('dashboard_profile', 'agentic_profile'):
            condition = workflow['jobs'][name]['if']
            self.assertIn('always()', condition)
        self.assertEqual(workflow['jobs']['dashboard_profile']['needs'], ['claim', 'source_snapshot'])
        self.assertEqual(workflow['jobs']['agentic_profile']['needs'], 'claim')
        self.assertIn("needs.source_snapshot.result == 'success'", workflow['jobs']['dashboard_profile']['if'])
        self.assertEqual(workflow['jobs']['dashboard_profile']['name'],
                         'Source scanners · Code Analysis Dashboard profile')
        self.assertEqual(workflow['jobs']['agentic_profile']['name'],
                         'Source scanners · Agentic-Kibana profile')
        self.assertIn("profile_mode == 'code-analysis-dashboard'", workflow['jobs']['dashboard_profile']['if'])
        self.assertIn("profile_mode == 'agentic-soc'", workflow['jobs']['agentic_profile']['if'])

    def test_report_artifacts_are_bound_to_the_four_part_scan_identity(self):
        for path in ('.github/workflows/reusable-source.yml',
                     '.github/workflows/reusable-source-full.yml'):
            workflow = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
            report = workflow['jobs']['report']
            upload = next(step for step in report['steps']
                          if step.get('uses', '').startswith('actions/upload-artifact@'))
            self.assertIn('fromJSON(inputs.target).scan_identity.key', upload['with']['name'])

    def test_vendor_diagnostics_cannot_publish_a_target_report(self):
        workflow = yaml.safe_load(diagnostics())
        self.assertEqual(set(workflow['jobs']), {'identity'})
        self.assertEqual(workflow['permissions'], {'contents': 'read'})
        self.assertNotIn('--assemble', diagnostics())
        self.assertEqual(Path('.github/workflows/12-scanner-diagnostics.yml').read_text(encoding='utf-8'), diagnostics())

    def test_snyk_resolver_imports_its_helpers_without_importing_source(self):
        from scripts.code_analysis.snyk_python import resolver_path
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, staged = root/'source', root/'staged'
            source.mkdir(); staged.mkdir()
            (source/'sitecustomize.py').write_text('raise RuntimeError("source imported")')
            (staged/'sibling.py').write_text('value="trusted resolver helper"')
            script = staged/'pip_resolve.py'
            script.write_text('import sibling; print(sibling.value)')
            helper = Path('scripts/code_analysis/snyk_python.py').resolve()
            result = subprocess.run([sys.executable,'-I',str(helper),str(source),str(script)], cwd=source,
                                    env={**os.environ,'PYTHONPATH':str(source)},capture_output=True,text=True,check=False)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('trusted resolver helper',result.stdout)
            bad = source/'pip_resolve.py'; bad.write_text('')
            with self.assertRaises(ValueError): resolver_path(str(bad),source)

    def test_branch_entitlement_is_distinct_from_token_failure(self):
        for message, kind in [('Organization is not allowed to access data from non main branches.', 'branch_entitlement'), ('private provider data', 'access_denied')]:
            error = urllib.error.HTTPError('https://sonarcloud.io', 403, 'Forbidden', Message(), io.BytesIO(json.dumps({'errors':[{'msg':message}]}).encode()))
            with patch.object(probe.urllib.request, 'urlopen', side_effect=error):
                status, document = probe._request('https://sonarcloud.io', 'do-not-log')
            self.assertEqual(status, 403)
            self.assertEqual(document, {'access_failure':kind})
            self.assertNotIn(message, json.dumps(document))

    def test_vendor_scanners_are_absent_from_source_checkout_jobs(self):
        jobs = yaml.safe_load(generate())['jobs']
        self.assertNotIn('scanner-1-sonarqube-cloud', jobs)
        self.assertNotIn('scanner-3-snyk', jobs)
        for job in jobs.values():
            if 'fromJSON(inputs.target).source_repository' in yaml.safe_dump(job):
                self.assertNotIn('${{ secrets.', yaml.safe_dump(job))

    def test_governed_ai_worker_token_is_confined_to_vendor_job(self):
        vendor = yaml.safe_load(Path('.github/workflows/reusable-vendor.yml').read_text())
        pilot = vendor['jobs']['governed-ai-reviewer']
        self.assertIn("contains(fromJSON(inputs.target).execution_channels, 'ext-governed-ai-reviewer')", pilot['if'])
        self.assertIn('WORKER_API_TOKEN', vendor.get('on', vendor.get(True))['workflow_call']['secrets'])
        self.assertIn('${{ secrets.WORKER_API_TOKEN }}', yaml.safe_dump(pilot))
        runner = next(step for step in pilot['steps']
                      if step.get('name') == 'Run the credential-brokered read-only reviewer')
        self.assertEqual(runner['env']['AI_REVIEWER_MODEL_ID'],
                         "${{ vars.AI_REVIEWER_MODEL_ID || 'fixture/read-only-reviewer-v1' }}")
        self.assertNotIn('fromJSON(inputs.target).source_repository', yaml.safe_dump(pilot))
        for path in ('.github/workflows/reusable-source.yml', '.github/workflows/reusable-source-full.yml'):
            text = Path(path).read_text(encoding='utf-8')
            self.assertNotIn('WORKER_API_TOKEN', text)
            self.assertNotIn('ext-governed-ai-reviewer', text)

    def test_sonar_identity_is_source_scoped_and_rejects_missing_environment(self):
        self.assertEqual(project_identity('owner/other-repo'), ('owner', 'owner_other-repo'))
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit):
                probe.probe(Path(tempfile.mkdtemp()) / 'probe.json')
            with self.assertRaises(SystemExit):
                ensure_browse.ensure(Path(tempfile.mkdtemp()) / 'grant.json')

    def test_vendor_jobs_are_opt_in_and_receive_a_credentialless_pinned_snapshot(self):
        workflow = yaml.safe_load(Path('.github/workflows/reusable-vendor.yml').read_text())
        posture = workflow['jobs']['security-posture']
        self.assertIn('SECURITY_POSTURE_TOKEN', workflow.get('on', workflow.get(True))['workflow_call']['secrets'])
        self.assertIn("contains(fromJSON(inputs.target).execution_channels, 'github-secret-protection-posture')", posture['if'])
        self.assertEqual(posture['permissions'], {'contents': 'read', 'security-events': 'read'})
        self.assertEqual(posture['env']['GH_TOKEN'], '${{ secrets.SECURITY_POSTURE_TOKEN || github.token }}')
        self.assertNotIn('actions/checkout@', yaml.safe_dump(posture))
        self.assertNotIn('secret-scanning-alert-numbers', yaml.safe_dump(posture))
        self.assertIn("--jq 'length'", yaml.safe_dump(posture))
        posture_script = next(step['run'] for step in posture['steps']
                              if step.get('name') == 'Observe secret scanning and push protection without alert contents')
        self.assertIn('status=CONFIGURED_PARTIAL', posture_script)
        upload = next(step for step in posture['steps'] if step.get('uses', '').startswith('actions/upload-artifact@'))['with']
        self.assertIn('fromJSON(inputs.target).scan_identity.key', upload['name'])
        self.assertTrue(upload['name'].endswith('-${{ inputs.request_id }}'))
        self.assertEqual(upload['path'], 'repository-security-posture-status.json')
        coordinator = yaml.safe_load(Path('.github/workflows/code-analysis-coordinator.yml').read_text())
        self.assertEqual(coordinator['jobs']['vendor']['secrets']['SECURITY_POSTURE_TOKEN'],
                         '${{ secrets.SECURITY_POSTURE_TOKEN }}')
        expected_snyk_gate = "${{ false && contains(fromJSON(inputs.target).execution_channels, 'snyk') }}"
        self.assertEqual(workflow['jobs']['snyk']['if'], expected_snyk_gate)
        template = yaml.safe_load(Path('config/code-analysis/workflow-templates/reusable-vendor.yml').read_text())
        self.assertEqual(template['jobs']['snyk']['if'], expected_snyk_gate)
        workflow_secrets = workflow.get('on', workflow.get(True))['workflow_call']['secrets']
        self.assertNotIn('SNYK_TOKEN', workflow_secrets)
        self.assertEqual(workflow['jobs']['snyk']['env']['SNYK_TOKEN'], '')
        self.assertNotIn('SNYK_TOKEN', coordinator['jobs']['vendor']['secrets'])
        secret_manifest = json.loads(Path('config/secret-manifest-v1.json').read_text())
        snyk_secret = next(row for row in secret_manifest['secrets'] if row['name'] == 'SNYK_TOKEN')
        self.assertIn('withheld from all workflows', snyk_secret['consumers'][0])
        self.assertIn('Inactive while quarantined', snyk_secret['required_scope'])
        self.assertIn("contains(fromJSON(inputs.target).execution_channels, 'sonarqube-cloud')", workflow['jobs']['sonar']['if'])
        self.assertIn("contains(fromJSON(inputs.target).execution_channels, 'coderabbit-ai-advisory')", workflow['jobs']['coderabbit']['if'])
        snapshot = workflow['jobs']['source-snapshot']
        checkout = next(step for step in snapshot['steps'] if step.get('uses', '').startswith('actions/checkout@'))
        self.assertEqual(checkout['with']['repository'], '${{ fromJSON(inputs.target).source_repository }}')
        self.assertEqual(checkout['with']['ref'], '${{ fromJSON(inputs.target).head_sha }}')
        self.assertFalse(checkout['with']['persist-credentials'])
        self.assertNotIn('${{ secrets.', yaml.safe_dump(snapshot))
        package = next(step for step in snapshot['steps'] if step.get('name') == 'Package source without checkout metadata')
        self.assertIn('--exclude=.git', package['run'])
        tooling_checkout = next(step for step in snapshot['steps']
                                if step.get('name') == 'Checkout immutable Snyk runtime lock')
        self.assertEqual(tooling_checkout['with']['ref'], '${{ inputs.tooling_sha }}')
        self.assertEqual(tooling_checkout['with']['sparse-checkout'], '.ci/npm-locks/snyk-cli')
        self.assertFalse(tooling_checkout['with']['persist-credentials'])
        for job_name in ('snyk', 'sonar'):
            job = workflow['jobs'][job_name]
            self.assertEqual(job['needs'], 'source-snapshot')
            self.assertEqual(job['permissions']['contents'], 'none')
            self.assertFalse(any(step.get('uses', '').startswith('actions/checkout@') and step.get('with', {}).get('path') == '.source' for step in job['steps']))
            self.assertTrue(any(step.get('uses', '').startswith('actions/download-artifact@') for step in job['steps']))
        self.assertFalse(any(step.get('uses', '').startswith('actions/checkout@')
                             for step in workflow['jobs']['snyk']['steps']))
        snyk_install = next(step for step in workflow['jobs']['snyk']['steps']
                            if step.get('name') == 'Install SHA-512 locked Snyk CLI')
        self.assertIn('npm ci --ignore-scripts', snyk_install['run'])
        self.assertNotIn('npm install --global', yaml.safe_dump(workflow['jobs']['snyk']))
        self.assertEqual(yaml.safe_dump(workflow['jobs']['snyk']).count('/node_modules/.bin/snyk'), 2)
        sonar_finalizer = workflow['jobs']['sonar-finalize']
        self.assertEqual(sonar_finalizer['needs'], 'sonar')
        self.assertEqual(sonar_finalizer['permissions']['contents'], 'none')
        self.assertNotIn('${{ secrets.', yaml.safe_dump(sonar_finalizer))

    def test_portable_sonar_does_not_trust_source_controlled_project_properties(self):
        workflow = yaml.safe_load(Path('.github/workflows/reusable-vendor.yml').read_text())
        steps = workflow['jobs']['sonar']['steps']
        settings = next(step for step in steps if step.get('name') == 'Prepare isolated Sonar project settings')
        scan = next(step for step in steps if step.get('name') == 'Run SonarQube analysis')
        self.assertIn('sonar.sources=.', settings['run'])
        self.assertEqual(settings['env']['SONAR_ORGANIZATION'], '${{ fromJSON(inputs.target).sonar_organization }}')
        self.assertEqual(settings['env']['SONAR_PROJECT_KEY'], '${{ fromJSON(inputs.target).sonar_project_key }}')
        self.assertEqual(settings['env']['SONAR_ANALYSIS_MODE'], '${{ fromJSON(inputs.target).sonar_analysis_mode }}')
        self.assertIn('[[ "$SONAR_ANALYSIS_MODE" == "ci_exact_revision" ]]', settings['run'])
        self.assertIn('sonar.organization=$SONAR_ORGANIZATION', settings['run'])
        self.assertIn('sonar.projectKey=$SONAR_PROJECT_KEY', settings['run'])
        self.assertIn('sonar.branch.name=$SOURCE_BRANCH', settings['run'])
        self.assertIn('${{ runner.temp }}/sonar-project.properties', scan['with']['args'])
        self.assertNotIn('sonar.projectKey=${{', scan['with']['args'])
        export = next(step for step in steps if step.get('name') == 'Export Sonar findings')
        self.assertIn('--project "$SONAR_PROJECT_KEY"', export['run'])
        self.assertEqual(workflow['jobs']['sonar']['env']['SONAR_TOKEN'],
                         '${{ secrets.SONAR_TOKEN }}')
        self.assertEqual(workflow['jobs']['sonar']['env']['SONAR_API_TOKEN'],
                         '${{ secrets.SONAR_API_TOKEN }}')
        self.assertIn('SONAR_API_TOKEN',
                      workflow.get('on', workflow.get(True))['workflow_call']['secrets'])
        bootstrap = next(step for step in steps if step.get('name') == 'Ensure trusted public Sonar project')
        self.assertEqual(bootstrap['env']['SONAR_ORGANIZATION'],
                         '${{ fromJSON(inputs.target).sonar_organization }}')
        self.assertEqual(bootstrap['env']['SONAR_PROJECT_KEY'],
                         '${{ fromJSON(inputs.target).sonar_project_key }}')
        self.assertEqual(bootstrap['env']['SONAR_ANALYSIS_MODE'],
                         '${{ fromJSON(inputs.target).sonar_analysis_mode }}')
        self.assertNotIn('SONAR_API_TOKEN', yaml.safe_dump(bootstrap))

    def test_reconciliation_cannot_publish_checks_or_security_events_to_sources(self):
        for path in ('.github/workflows/code-analysis-coordinator.yml',):
            workflow = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
            for job in workflow['jobs'].values():
                permissions = job.get('permissions', {})
                self.assertNotIn('checks', permissions)
                self.assertNotEqual(permissions.get('security-events'), 'write')

    def test_scanner_compatibility_runs_the_patched_schemathesis_canary(self):
        workflow = yaml.safe_load(Path('.github/workflows/14-scanner-compatibility.yml').read_text())
        steps = workflow['jobs']['compatibility']['steps']
        launcher_install = next(row for row in steps
                                if row.get('name') == 'Install launcher dependencies from the reviewed lockfile')
        self.assertEqual(launcher_install['run'],
                         'npm ci --ignore-scripts --prefix analysis-launcher')
        step = next(row for row in steps
                    if row.get('name') == 'Exercise patched Schemathesis runtime against the Worker canary')
        self.assertIn('--require-hashes --only-binary=:all:', step['run'])
        self.assertIn('.ci/python-locks/schemathesis-py311.txt', step['run'])
        self.assertIn('SCHEMATHESIS_EXECUTABLE=', step['run'])
        self.assertIn('dashboard_schemathesis_campaign.mjs', step['run'])


if __name__ == '__main__':
    unittest.main()
