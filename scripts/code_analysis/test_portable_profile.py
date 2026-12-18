import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts.code_analysis.portable_profile import readiness, validate
from scripts.code_analysis.portable_runner import execute
from scripts.code_analysis.snapshot import build_analysis_channels


def schemathesis_profile(*, install=True):
    command = {
        'argv': ['node', 'tests/security_canary/dashboard_schemathesis_campaign.mjs'],
        'output': 'fuzzing-results.xml',
    }
    if install:
        command['install'] = [['python', '-m', 'pip', 'install', 'schemathesis==4.36.3']]
    return {'mode': 'portable', 'commands': {'schemathesis': command}}


class PortableTests(unittest.TestCase):
    def test_distinct_layouts_and_missing_commands(self):
        for profile in ({'mode':'portable','python_root':'pkg'},{'mode':'portable','javascript_root':'frontend'}):
            validate(profile)
            self.assertIn('codeql',readiness(profile))
            self.assertNotIn('coverage',readiness(profile))
        self.assertIn('bandit',readiness({'mode':'portable','python_root':'.'}))

    def test_reviewed_schemathesis_campaign_is_available(self):
        profile = schemathesis_profile()
        self.assertIn('schemathesis', readiness(profile))
        self.assertEqual(validate(profile), profile)

    def test_schemathesis_campaign_receives_resolved_scanner_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            seen = []
            def run(argv, **kwargs):
                seen.append((argv, kwargs.get('env')))
                if argv[0] == 'node':
                    (source / 'fuzzing-results.xml').write_text('<testsuite tests="1"/>')
                return subprocess.CompletedProcess(argv, 0)
            profile = schemathesis_profile()
            with patch('scripts.code_analysis.portable_runner.required_executable', return_value='/trusted/bin/schemathesis'), \
                    patch('scripts.code_analysis.portable_runner._supports_process_groups', return_value=False), \
                    patch('scripts.code_analysis.portable_runner.subprocess.run', side_effect=run):
                result = execute('schemathesis', profile, source, source / 'output')
            self.assertEqual(result['status'], 'COMPLETED')
            self.assertEqual(seen[-1][1]['SCHEMATHESIS_EXECUTABLE'], '/trusted/bin/schemathesis')

    def test_schemathesis_failure_report_completes_with_retained_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            def run(argv, **kwargs):
                if argv[0] == 'node':
                    (source / 'fuzzing-results.xml').write_text(
                        '<testsuite tests="1"><testcase name="GET /api/public/config">'
                        '<failure message="status code: 500"/></testcase></testsuite>')
                    return subprocess.CompletedProcess(argv, 1)
                return subprocess.CompletedProcess(argv, 0)
            profile = schemathesis_profile()
            with patch('scripts.code_analysis.portable_runner.required_executable', return_value='/trusted/bin/schemathesis'), \
                    patch('scripts.code_analysis.portable_runner._supports_process_groups', return_value=False), \
                    patch('scripts.code_analysis.portable_runner.subprocess.run', side_effect=run):
                result = execute('schemathesis', profile, source, source / 'output')
            self.assertEqual(result['status'], 'COMPLETED')
            self.assertTrue((source / 'output' / 'fuzzing-results.xml').is_file())

    def test_schemathesis_timeout_kills_the_campaign_process_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            process = MagicMock(pid=4312)
            process.wait.side_effect = [subprocess.TimeoutExpired(['node'], 900), 0]
            profile = schemathesis_profile(install=False)
            with patch('scripts.code_analysis.portable_runner.required_executable', return_value='/trusted/bin/schemathesis'), \
                    patch('scripts.code_analysis.portable_runner._supports_process_groups', return_value=True), \
                    patch('scripts.code_analysis.portable_runner.subprocess.Popen', return_value=process), \
                    patch('scripts.code_analysis.portable_runner._kill_process_group') as kill_group:
                result = execute('schemathesis', profile, source, source / 'output')
            self.assertEqual(result['status'], 'FAILED')
            kill_group.assert_called_once_with(4312)

    def test_reject_escape_and_malformed_commands(self):
        for profile in [
                {'mode':'portable','python_root':'../secret'},
                {'mode':'portable','commands':{'coverage':{'argv':'pytest'}}},
                {'mode':'portable','commands':{'coverage':{'argv':['pytest'],'cwd':'C:/host'}}},
                {'mode':'portable','capability_excluded_path_prefixes':['../source/']},
                {'mode':'portable','capability_excluded_path_prefixes':['tests/','tests/']},
                {'mode':'portable','capability_excluded_path_prefixes':['tests']},
        ]:
            with self.assertRaises(ValueError):validate(profile)

    def test_coverage_retains_failed_test_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';source.mkdir();out=root/'out'
            def run(argv,**kwargs):
                if 'json' in argv:(out/'coverage.json').write_text('{"files":{}}')
                return subprocess.CompletedProcess(argv,1 if 'run' in argv else 0)
            with patch('scripts.code_analysis.portable_runner.subprocess.run',side_effect=run):
                result=execute('coverage',{'mode':'portable','commands':{'coverage':{'argv':['python','-m','coverage','run','tests.py']}}},source,out)
            self.assertEqual(result['status'],'INVALID_EVIDENCE');self.assertEqual(result['test_exit_code'],1)
            self.assertEqual(result['coverage_exit_code'],0)
            self.assertEqual(result['reason'],'Tests exited with code 1. Coverage output was retained but cannot be accepted as successful evidence. Finding count is unknown; other scanner results remain available.')

    def test_missing_native_output_never_counts_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch('scripts.code_analysis.portable_runner.subprocess.run',return_value=subprocess.CompletedProcess([],0)):
                result=execute('eslint',{'mode':'portable','commands':{'eslint':{'argv':['eslint','.']}}},root,root/'output')
            self.assertEqual(result['status'],'FAILED')

    def test_eslint_rule_pack_ids_require_successful_canary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';source.mkdir();out=root/'output'
            def successful(argv,**kwargs):
                if '--eval' not in argv:
                    (source/'eslint-results.json').write_text('[]')
                return subprocess.CompletedProcess(argv,0)
            profile={'mode':'portable','commands':{'eslint':{
                'argv':['npx','--no-install','eslint','src','--format','json','--output-file','eslint-results.json']}}}
            with patch('scripts.code_analysis.portable_runner.subprocess.run',side_effect=successful):
                verified=execute('eslint',profile,source,out)
            self.assertEqual(verified['executed_tool_ids'],[
                'eslint-plugin-no-unsanitized','eslint-plugin-security'])

            nested={'mode':'portable','commands':{'eslint':{
                'argv':['npx','--no-install','eslint','client','--format','json',
                        '--output-file','eslint-results.json']}}}
            calls=[]
            def nested_target(argv,**kwargs):
                calls.append(argv)
                (source/'eslint-results.json').write_text('[]')
                return subprocess.CompletedProcess(argv,0)
            with patch('scripts.code_analysis.portable_runner.subprocess.run',side_effect=nested_target):
                nested_result=execute('eslint',nested,source,out)
            self.assertIn('client/security-rule-canary.js',next(argv[-1] for argv in calls if '--eval' in argv))
            self.assertIn('eslint-plugin-security',nested_result['executed_tool_ids'])

            def missing_rule_pack(argv,**kwargs):
                if '--eval' not in argv:
                    (source/'eslint-results.json').write_text('[]')
                return subprocess.CompletedProcess(argv,1 if '--eval' in argv else 0)
            with patch('scripts.code_analysis.portable_runner.subprocess.run',side_effect=missing_rule_pack):
                unverified=execute('eslint',profile,source,out)
            self.assertEqual(unverified['status'],'COMPLETED')
            self.assertNotIn('executed_tool_ids',unverified)

            overridden={'mode':'portable','commands':{'eslint':{
                'argv':['npx','--no-install','eslint','src','--config','alternate.config.mjs',
                        '--format','json','--output-file','eslint-results.json']}}}
            calls=[]
            def alternate_config(argv,**kwargs):
                calls.append(argv)
                (source/'eslint-results.json').write_text('[]')
                return subprocess.CompletedProcess(argv,0)
            with patch('scripts.code_analysis.portable_runner.subprocess.run',side_effect=alternate_config):
                withheld=execute('eslint',overridden,source,out)
            self.assertEqual(withheld['status'],'COMPLETED')
            self.assertNotIn('executed_tool_ids',withheld)
            self.assertFalse(any('--eval' in argv for argv in calls))

    def test_execution_failure_overrides_retained_static_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'execution-status.json').write_text(json.dumps({'scanner_family':'Bandit','status':'FAILED'}))
            result=build_analysis_channels({'tools':[{'tool':'Bandit','channel':'bandit','class':'security'}]},root,{'channel_status':[{'channel':'bandit','scanner_family':'Bandit','status':'COMPLETED','artifact_files':['bandit-results.json']}]})
            self.assertEqual(result[0]['status'],'FAILED');self.assertIsNone(result[0]['findings'])

    def test_analysis_channel_preserves_exact_executed_tool_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'execution-status.json').write_text(json.dumps({
                'scanner_family':'ESLint','status':'COMPLETED',
                'executed_tool_ids':['eslint-plugin-security']}))
            result=build_analysis_channels(
                {'tools':[{'tool':'ESLint','channel':'eslint','class':'security'}]},root,
                {'channel_status':[{'channel':'eslint','scanner_family':'ESLint','status':'COMPLETED'}]})
            self.assertEqual(result[0]['executed_tool_ids'],['eslint-plugin-security'])

    def test_real_bandit_canary_detects_issue_in_non_product_layout(self):
        try:__import__('bandit')
        except ImportError:self.skipTest('Bandit not installed')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';(source/'pkg').mkdir(parents=True)
            (source/'pkg/example.py').write_text('import subprocess\nsubprocess.call("echo test", shell=True)\n')
            result=execute('bandit',{'mode':'portable','python_root':'pkg'},source,root/'output')
            self.assertEqual(result['status'],'COMPLETED')
            data=json.loads((root/'output/bandit-results.json').read_text())
            self.assertTrue(any(r['test_id']=='B602' for r in data['results']))


class NativePathTests(unittest.TestCase):
    def test_nested_typescript_diagnostics_keep_repository_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'client').mkdir()
            def run(argv,**kwargs):
                kwargs['stdout'].write('src/index.ts(2,3): error TS1234: canary\n')
                return subprocess.CompletedProcess(argv,2)
            with patch('scripts.code_analysis.portable_runner.subprocess.run',side_effect=run):
                result=execute('typescript',{'mode':'portable','commands':{'typescript':{'cwd':'client','argv':['tsc']}}},root,root/'output')
            self.assertEqual(result['status'],'COMPLETED')
            self.assertIn('client/src/index.ts(2,3)',(root/'output/tsc-results.txt').read_text())


class SetupFailureTests(unittest.TestCase):
    def test_missing_compiler_cannot_be_clean_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def run(argv,**kwargs):
                kwargs['stdout'].write('npm error: executable unavailable\n')
                return subprocess.CompletedProcess(argv,1)
            with patch('scripts.code_analysis.portable_runner.subprocess.run',side_effect=run):
                result=execute('typescript',{'mode':'portable','commands':{'typescript':{'argv':['npx','tsc']}}},root,root/'output')
            self.assertEqual(result['status'],'FAILED')


class ArtifactRetentionTests(unittest.TestCase):
    def test_portable_evidence_is_not_hidden_from_artifact_upload(self):
        from scripts.code_analysis.portable_workflow import scanner_jobs
        for job in scanner_jobs().values():
            upload=job['steps'][-1]['with']
            self.assertFalse(upload['path'].startswith('.'))
            self.assertEqual(upload['retention-days'],7)
            self.assertTrue(
                any('--output '+upload['path'] in step.get('run','') for step in job['steps'])
                or any(step.get('with', {}).get('scan-args', '').find('--output=') >= 0
                       for step in job['steps'])
            )


class NativeSyntaxEvidenceTests(unittest.TestCase):
    def test_ruff_null_rule_preserves_syntax_diagnostic(self):
        from scripts.code_analysis.normalizer import RuffParser
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'ruff-results.json'
            path.write_text(json.dumps([{'code':None,'filename':'pkg/bad.py','message':'SyntaxError: missing quote','location':{'row':2}}]))
            findings=RuffParser().parse(path)
            self.assertEqual(findings[0].rule_id,'syntax-error')
            self.assertEqual(findings[0].start_line,2)

    def test_ruff_only_classifies_numeric_bandit_rules_as_security(self):
        from scripts.code_analysis.normalizer import RuffParser
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'ruff-results.json'
            path.write_text(json.dumps([
                {'code':'S105','filename':'pkg/security.py','message':'Possible hardcoded password','location':{'row':2}},
                {'code':'B005','filename':'pkg/quality.py','message':'Misleading strip call','location':{'row':3}},
                {'code':'BLE001','filename':'pkg/quality.py','message':'Blind exception','location':{'row':4}},
                {'code':'SIM117','filename':'pkg/quality.py','message':'Combine with statements','location':{'row':5}},
            ]))
            findings=RuffParser().parse(path)
            self.assertEqual([(finding.rule_id,finding.category,finding.severity) for finding in findings],[
                ('S105','SECURITY','HIGH'),
                ('B005','QUALITY','LOW'),
                ('BLE001','QUALITY','LOW'),
                ('SIM117','QUALITY','LOW'),
            ])

    def test_radon_parse_errors_are_native_diagnostics(self):
        from scripts.code_analysis.normalizer import RadonParser
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'radon-cc.json'
            path.write_text(json.dumps({'pkg/bad.py':{'error':'invalid syntax'}}))
            findings=RadonParser().parse(path)
            self.assertEqual(findings[0].rule_id,'radon-source-parse-error')
            self.assertEqual(findings[0].file,'pkg/bad.py')

    def test_radon_parse_failure_is_not_completed_complexity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def run(argv,**kwargs):
                kwargs['stdout'].write('{"bad.py":{"error":"invalid syntax"}}')
                return subprocess.CompletedProcess(argv,0)
            with patch('scripts.code_analysis.portable_runner.subprocess.run',side_effect=run):
                result=execute('radon',{'mode':'portable','python_root':'.'},root,root/'output')
            self.assertEqual(result['status'],'FAILED')
