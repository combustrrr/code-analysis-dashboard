import json
import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.code_analysis.finalize_sonar_status import build_status
from scripts.code_analysis.retain_sonar_exit_code import exit_code


class SonarStatusTests(unittest.TestCase):
    def test_native_scanner_exit_is_extracted_without_retaining_annotation_text(self):
        annotations = [{'message': "Action failed: The process '/opt/sonar-scanner' failed with exit code 3"}]
        self.assertEqual(exit_code(annotations), 3)
        self.assertIsNone(exit_code([{'message': 'Process completed with exit code 1.'}]))

    def test_scanner_exit_three_is_unknown_not_completed_zero(self):
        result = build_status('failure', 'skipped', Path('missing.json'), scanner_exit_code=3)
        self.assertEqual(result['status'], 'OPERATIONAL_FAILURE')
        self.assertEqual(result['scanner_exit_code'], 3)
        self.assertEqual(
            result['reason'],
            'Sonar analysis failed with exit code 3. Successful compute processing and native issue export were not proven. Sonar findings are unknown.',
        )
        self.assertNotIn('native_issue_count', result)

    def test_export_denial_reason_is_preserved_without_claiming_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            error = Path(directory) / 'sonar-export-forbidden'
            error.touch()
            result = build_status('success', 'failure', Path('missing.json'),
                                  export_forbidden_path=error)
        self.assertEqual(result['status'], 'OPERATIONAL_FAILURE')
        self.assertIn('HTTP 403', result['reason'])
        self.assertIn('findings are unknown', result['reason'])
        self.assertNotIn('native_issue_count', result)

    def test_completion_requires_valid_native_export(self):
        with tempfile.TemporaryDirectory() as directory:
            native = Path(directory) / 'sonar-native-issues.json'
            native.write_text(json.dumps({
                'scanner_family': 'SonarQube Cloud', 'analysis_id': 'analysis-1',
                'native_issue_count': 0, 'issues': [],
            }), encoding='utf-8')
            result = build_status('success', 'success', native)
            self.assertEqual(result['status'], 'CONFIGURED_COMPLETE')
            self.assertEqual(result['native_issue_count'], 0)

            native.write_text('{}', encoding='utf-8')
            self.assertEqual(build_status('success', 'success', native)['status'], 'INVALID_EVIDENCE')

    def test_vendor_workflow_finalizes_after_export(self):
        workflow = yaml.safe_load(Path('.github/workflows/reusable-vendor.yml').read_text(encoding='utf-8'))
        steps = workflow['jobs']['sonar']['steps']
        tooling_checkout = next(
            step for step in steps
            if step.get('uses', '').startswith('actions/checkout@')
            and step.get('with', {}).get('path') == '.analysis-tooling'
        )
        self.assertIn('scripts/code_analysis/network_access.py',
                      tooling_checkout['with']['sparse-checkout'])
        scan = next(step for step in steps if step.get('name') == 'Run SonarQube analysis')
        export = next(step for step in steps if step.get('name') == 'Export Sonar findings')
        finalize = next(step for step in steps if step.get('name') == 'Finalize truthful Sonar status')
        self.assertEqual(scan['id'], 'sonar_scan')
        self.assertEqual(export['id'], 'sonar_export')
        self.assertIn('steps.sonar_scan.outcome', finalize['env']['SONAR_SCAN_OUTCOME'])
        self.assertIn('steps.sonar_export.outcome', finalize['env']['SONAR_EXPORT_OUTCOME'])
        self.assertNotIn('CONFIGURED_COMPLETE', yaml.safe_dump(steps))

        finalizer = workflow['jobs']['sonar-finalize']
        self.assertEqual(finalizer['needs'], 'sonar')
        self.assertEqual(finalizer['permissions']['contents'], 'none')
        finalizer_checkout = next(
            step for step in finalizer['steps']
            if step.get('uses', '').startswith('actions/checkout@')
        )
        self.assertIn('scripts/code_analysis/network_access.py',
                      finalizer_checkout['with']['sparse-checkout'])
        reconcile = next(step for step in finalizer['steps'] if step.get('name') == 'Reconcile completed Sonar job')
        self.assertIn('retain_sonar_exit_code.py', reconcile['run'])
        self.assertIn('SONAR_SCANNER_EXIT_CODE', reconcile['run'])
        upload = next(step for step in finalizer['steps'] if step.get('uses', '').startswith('actions/upload-artifact@'))
        self.assertIn('fromJSON(inputs.target).scan_identity.key', upload['with']['name'])
        self.assertTrue(upload['with']['name'].endswith('-${{ inputs.request_id }}'))


if __name__ == '__main__':
    unittest.main()
