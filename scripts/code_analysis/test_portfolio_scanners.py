import base64
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote
from unittest.mock import patch

from scripts.code_analysis.adapters import release_scanners
from scripts.code_analysis.adapters.portfolio_scanners import (
    ScannerEvidenceError,
    actionlint,
    biome,
    checkmake,
    clean_sarif_path,
    conftest,
    detect_secrets,
    dotenv_linter,
    editorconfig_checker,
    grype,
    gitlint,
    import_linter_config,
    kotlin_sources,
    kube_linter,
    kubernetes_manifests,
    lockfile_lint,
    main,
    nosey_parker_locations,
    npm_audit,
    pluto,
    polaris,
    pmd,
    poutine_evidence,
    poutine_workflows,
    pylint,
    pytype,
    secretlint,
    stage_python_sources,
    tach_config,
    tach_diagnostics,
    taplo,
    vale,
    vacuum,
)


class PortfolioScannerAdapterTests(unittest.TestCase):
    def test_detect_secrets_excludes_git_metadata_without_hiding_tracked_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            native = source / 'native.json'
            observed = []

            def run(command, **_kwargs):
                observed.extend(command)
                return subprocess.CompletedProcess(command, 0, json.dumps({
                    'version': '1.5.0', 'plugins_used': [],
                    'results': {'src/app.py': [{'type': 'Fixture Secret',
                                                'line_number': 4, 'is_verified': False}]},
                }), '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       side_effect=run):
                finding_row, = detect_secrets(['detect-secrets'], source, native)

            self.assertIn('--exclude-files', observed)
            exclusion = observed[observed.index('--exclude-files') + 1]
            self.assertRegex('.git/FETCH_HEAD', exclusion)
            self.assertNotRegex('src/app.py', exclusion)
            self.assertEqual(finding_row['file'], 'src/app.py')
            self.assertNotIn('secret_value', native.read_text(encoding='utf-8'))

    def test_secretlint_normalizes_text_severity_and_missing_location(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            native = source / 'native.json'

            def run(command, **_kwargs):
                report = Path(next(value.split('=', 1)[1] for value in command
                                   if value.startswith('--output=')))
                report.write_text(json.dumps([{
                    'filePath': str(source / 'example.txt'),
                    'messages': [{'ruleId': '@secretlint/test', 'message': 'value withheld',
                                  'severity': 'error', 'line': None, 'column': None}],
                }]), encoding='utf-8')
                return subprocess.CompletedProcess(command, 0, '', '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       side_effect=run):
                finding_row, = secretlint(['secretlint'], source, native)

            self.assertEqual(finding_row['severity'], 'HIGH')
            self.assertEqual(finding_row['start_line'], 0)
            retained = json.loads(native.read_text(encoding='utf-8'))
            self.assertEqual(retained[0]['messages'][0]['severity'], 'error')
            self.assertEqual(finding_row['message'], 'value withheld')

    def test_secretlint_preserves_nested_location_and_distinguishes_locationless_messages(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            native = source / 'native.json'

            def run(command, **_kwargs):
                report = Path(next(value.split('=', 1)[1] for value in command
                                   if value.startswith('--output=')))
                report.write_text(json.dumps([{
                    'filePath': str(source / 'example.txt'),
                    'messages': [
                        {'ruleId': '@secretlint/test', 'message': 'first withheld',
                         'severity': 'warning', 'loc': {'start': {'line': 7, 'column': 0}}},
                        {'ruleId': '@secretlint/test', 'message': 'second withheld',
                         'severity': 'error', 'line': None, 'column': None},
                    ],
                }]), encoding='utf-8')
                return subprocess.CompletedProcess(command, 0, '', '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       side_effect=run):
                findings = secretlint(['secretlint'], source, native)

            self.assertEqual([row['start_line'] for row in findings], [7, 0])
            self.assertEqual([row['severity'] for row in findings], ['MEDIUM', 'HIGH'])
            self.assertNotEqual(findings[0]['native_result_id'], findings[1]['native_result_id'])
            retained = json.loads(native.read_text(encoding='utf-8'))
            self.assertEqual(retained[0]['messages'][0]['line'], 7)
            self.assertEqual(retained[0]['messages'][0]['column'], 0)

    def test_secretlint_locationless_identity_is_stable_when_an_earlier_message_is_added(self):
        def scan(messages):
            with tempfile.TemporaryDirectory() as temporary:
                source = Path(temporary)
                native = source / 'native.json'

                def run(command, **_kwargs):
                    report = Path(next(value.split('=', 1)[1] for value in command
                                       if value.startswith('--output=')))
                    report.write_text(json.dumps([{'filePath': str(source / 'example.txt'),
                                                   'messages': messages}]), encoding='utf-8')
                    return subprocess.CompletedProcess(command, 0, '', '')

                with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                           side_effect=run):
                    return secretlint(['secretlint'], source, native)

        target = {'ruleId': '@secretlint/test', 'message': 'target withheld',
                  'severity': 'info', 'line': None, 'column': None}
        added = {'ruleId': '@secretlint/other', 'message': 'earlier withheld',
                 'severity': 'warning', 'line': None, 'column': None}
        original, = scan([target])
        with_earlier = scan([added, target])[1]
        self.assertEqual(original['native_result_id'], with_earlier['native_result_id'])
        self.assertEqual(original['severity'], 'INFO')

    def test_secretlint_rejects_indistinguishable_locationless_findings(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            native = source / 'native.json'
            message = {'ruleId': '@secretlint/test', 'message': 'value withheld',
                       'severity': 'error', 'line': None, 'column': None}

            def run(command, **_kwargs):
                report = Path(next(value.split('=', 1)[1] for value in command
                                   if value.startswith('--output=')))
                report.write_text(json.dumps([{'filePath': str(source / 'example.txt'),
                                               'messages': [message, message]}]), encoding='utf-8')
                return subprocess.CompletedProcess(command, 0, '', '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       side_effect=run), self.assertRaisesRegex(
                           ScannerEvidenceError, 'indistinguishable findings'):
                secretlint(['secretlint'], source, native)

    def test_secretlint_distinguishes_messages_at_the_same_location(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            native = source / 'native.json'
            messages = [
                {'ruleId': '@secretlint/test', 'message': 'first withheld',
                 'severity': 'error', 'line': 4, 'column': 0},
                {'ruleId': '@secretlint/test', 'message': 'second withheld',
                 'severity': 'error', 'line': 4, 'column': 0},
            ]

            def run(command, **_kwargs):
                report = Path(next(value.split('=', 1)[1] for value in command
                                   if value.startswith('--output=')))
                report.write_text(json.dumps([{'filePath': str(source / 'example.txt'),
                                               'messages': messages}]), encoding='utf-8')
                return subprocess.CompletedProcess(command, 0, '', '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       side_effect=run):
                findings = secretlint(['secretlint'], source, native)
            self.assertEqual(len(findings), 2)
            self.assertNotEqual(findings[0]['native_result_id'], findings[1]['native_result_id'])

    def test_secretlint_rejects_unreviewed_native_severity(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            native = source / 'native.json'

            def run(command, **_kwargs):
                report = Path(next(value.split('=', 1)[1] for value in command
                                   if value.startswith('--output=')))
                report.write_text(json.dumps([{
                    'filePath': str(source / 'example.txt'),
                    'messages': [{'ruleId': '@secretlint/test', 'message': 'value withheld',
                                  'severity': 'fatal', 'line': 1, 'column': 1}],
                }]), encoding='utf-8')
                return subprocess.CompletedProcess(command, 0, '', '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       side_effect=run), self.assertRaisesRegex(ValueError, 'unsupported native severity'):
                secretlint(['secretlint'], source, native)

    def test_gitlint_uses_a_valid_virtual_commit_message_location(self):
        revision = subprocess.CompletedProcess(['git'], 0, 'subject\n', '')
        diagnostic = subprocess.CompletedProcess(['gitlint'], 1, '1: B1\n', '')
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            native = source / 'native.json'
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       side_effect=[revision, diagnostic]):
                findings = gitlint(['gitlint'], source, native)
        self.assertEqual(findings[0]['file'], 'COMMIT_MESSAGE')
        self.assertEqual(findings[0]['start_line'], 1)

    def test_kotlin_source_inventory_normalizes_mixed_case_suffixes(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            uppercase = source / 'Uppercase.KT'
            mixed_case = source / 'Script.KtS'
            java = source / 'Ignored.JAVA'
            uppercase.touch()
            mixed_case.touch()
            java.touch()

            self.assertEqual(kotlin_sources(source), [mixed_case, uppercase])

    def test_grype_retains_manifest_and_database_from_file_backed_json(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            native = source / 'native.json'
            database = {'built': '2026-12-04T00:00:00Z', 'schemaVersion': '6.1.0'}

            def run(command, *, stdout, **_kwargs):
                json.dump({
                    'descriptor': {'name': 'grype', 'db': {'status': {**database, 'valid': True}}},
                    'matches': [{
                        'vulnerability': {'id': 'ADVISORY-TEST', 'severity': 'High'},
                        'artifact': {'name': 'example-package', 'version': '1.0.0',
                                     'locations': [{'path': '/app/package-lock.json'}]},
                    }],
                }, stdout)
                return subprocess.CompletedProcess(command, 0, None, '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.syft_inventory',
                       return_value=(source / 'inventory.json', {'app/package-lock.json'})), patch(
                           'scripts.code_analysis.adapters.portfolio_scanners.subprocess.run', side_effect=run):
                findings = grype(['grype', 'syft'], source, native)

            finding, = findings
            self.assertEqual(finding['file'], 'app/package-lock.json')
            self.assertEqual(finding['severity'], 'HIGH')
            self.assertEqual(json.loads(native.read_text(encoding='utf-8'))['database'], database)

    def test_pmd_accepts_only_reported_paths_in_the_staged_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            java = source / 'Example.java'
            java.touch()
            native = source / 'native.json'
            reported = './Example.java'

            def run(command, **_kwargs):
                output = Path(command[command.index('--report-file') + 1])
                output.write_text(json.dumps({'files': [{
                    'filename': reported, 'violations': [{'rule': 'UseEqualsToCompareStrings',
                                                          'beginline': 3, 'begincolumn': 8, 'priority': 3}],
                }]}), encoding='utf-8')
                return subprocess.CompletedProcess(command, 4, '', '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run', side_effect=run):
                match, = pmd(['java'], source, native, [java])
                self.assertEqual(match['file'], 'Example.java')
                reported = '../Example.java'
                with self.assertRaisesRegex(ValueError, 'outside the staged JVM sources'):
                    pmd(['java'], source, native, [java])

    def test_pytype_retains_completed_diagnostics_and_identifies_an_incomplete_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'source'
            source.mkdir()
            (source / 'missing.py').touch()
            (source / 'slow.py').touch()
            native = root / 'native.json'
            attempts = []

            missing_attempts = []

            def run(command, *, timeout, **_kwargs):
                if Path(command[-1]).name == 'missing.py':
                    missing_attempts.append((timeout, '--quick' in command))
                    return subprocess.CompletedProcess(command, 1, '', '')
                quick = '--quick' in command
                attempts.append((timeout, quick))
                if not quick:
                    raise subprocess.TimeoutExpired(command, timeout)
                report = next(arg.split('=', 1)[1] for arg in command if arg.startswith('--output-errors-csv='))
                Path(report).write_text(f'{command[-1]},1,ignored-type-comment,Test warning,\n', encoding='utf-8')
                return subprocess.CompletedProcess(command, 0, '', '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run', side_effect=run):
                with self.assertRaisesRegex(ValueError, 'could not check 1 of 2'):
                    pytype(['pytype'], source, native)
            retained = json.loads(native.read_text(encoding='utf-8'))
            self.assertEqual(attempts, [(180, False), (300, False), (180, True)])
            self.assertEqual(missing_attempts, attempts)
            self.assertEqual(retained['diagnostics'][0]['file'], 'slow.py')
            self.assertEqual(retained['quick_checked_files'], ['slow.py'])
            self.assertEqual(retained['incomplete_files'], [{'file': 'missing.py', 'reason': 'missing-report'}])

    def test_pytype_keeps_warning_rows_when_native_exit_is_zero(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            (source / 'example.py').touch()
            native = source / 'native.json'

            def run(command, **_kwargs):
                report = next(arg.split('=', 1)[1] for arg in command if arg.startswith('--output-errors-csv='))
                Path(report).write_text(f'{command[-1]},1,ignored-type-comment,Test warning,\n', encoding='utf-8')
                return subprocess.CompletedProcess(command, 0, '', '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run', side_effect=run):
                findings = pytype(['pytype'], source, native)
            self.assertEqual(findings[0]['file'], 'example.py')
            self.assertEqual(findings[0]['severity'], 'LOW')

    def test_actionlint_keeps_colons_in_the_message_and_discards_snippets(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            relative = '.github/workflows/check.yml'
            workflow = source / relative
            workflow.parent.mkdir(parents=True)
            workflow.touch()
            native = source / 'native.json'
            diagnostic = {'filepath': relative, 'line': 6, 'column': 7, 'kind': 'shellcheck',
                          'message': 'shellcheck: SC1009: message', 'snippet': 'example source text'}
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=subprocess.CompletedProcess([], 1, json.dumps([diagnostic]), '')):
                findings = actionlint(['actionlint'], source, native)
            self.assertEqual(findings[0]['file'], relative)
            self.assertEqual(findings[0]['message'], diagnostic['message'])
            self.assertNotIn('snippet', json.loads(native.read_text(encoding='utf-8'))[0])

    def test_polaris_keeps_whole_source_audit_and_attributes_resource_to_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            manifest = source / 'pod.yaml'
            manifest.write_text('apiVersion: v1\nkind: Pod\nmetadata:\n  name: example\n',
                                encoding='utf-8')
            native = source / 'native.json'
            check = {'Success': False, 'ID': 'example-rule', 'Severity': 'danger', 'Message': 'Example'}
            result = {'Kind': 'Pod', 'Name': 'example', 'Namespace': '',
                      'Results': {'example-rule': check}, 'PodResult': None}
            report = {'SourceType': 'Path', 'SourceName': '.', 'Score': 50, 'Results': [result]}
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=subprocess.CompletedProcess([], 0, json.dumps(report), '')) as run:
                findings = polaris(['polaris'], source, native, [manifest])
                self.assertIn('--audit-path', run.call_args.args[0])
                self.assertEqual(run.call_args.args[0][run.call_args.args[0].index('--audit-path') + 1], '.')
            self.assertEqual(findings[0]['file'], manifest.name)
            self.assertEqual(findings[0]['native_result_id'], 'Pod//example:resource')

    def test_vacuum_does_not_lint_after_reference_bundling_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            spec = source / 'openapi.yaml'
            spec.write_text('openapi: 3.0.3\n', encoding='utf-8')
            adapter = 'scripts.code_analysis.adapters.portfolio_scanners'
            with patch(f'{adapter}.shutil.which', side_effect=lambda name: name), patch(
                f'{adapter}.subprocess.run',
                side_effect=[subprocess.CompletedProcess([], 0, '', ''),
                             subprocess.CompletedProcess([], 1, '', 'reference blocked')],
            ) as run:
                with self.assertRaisesRegex(ValueError, 'could not safely bundle'):
                    vacuum(['vacuum'], source, source / 'native.json', [spec])
                self.assertEqual(run.call_count, 2)
                self.assertFalse((source / 'native.json').exists())

    def test_poutine_evidence_attributes_workflows_and_omits_native_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workflow = root / '.github' / 'workflows' / 'audit.yml'
            workflow.parent.mkdir(parents=True)
            workflow.touch()
            self.assertEqual(poutine_workflows(root), [workflow])
            relative = workflow.relative_to(root).as_posix()
            artifact = {'uri': relative}
            document = {'runs': [{'results': [{
                'ruleId': 'debug_enabled', 'level': 'note', 'message': {'text': 'example source detail'},
                'locations': [{'physicalLocation': {
                    'artifactLocation': artifact, 'region': {'startLine': 2},
                }}],
            }]}]}
            self.assertEqual(poutine_evidence(document, root, {relative}), [{
                'file': relative, 'rule': 'debug_enabled', 'line': 2, 'level': 'note',
            }])
            artifact['uri'] = 'outside.yml'
            with self.assertRaisesRegex(ValueError, 'outside the staged workflows'):
                poutine_evidence(document, root, {relative})

    def test_import_linter_resolves_explicit_policies_and_stages_python_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, snapshot = root / 'source', root / 'snapshot'
            source.mkdir()
            pyproject = source / 'pyproject.toml'
            pyproject.write_text('[project]\nname = "fixture"\n', encoding='utf-8')
            self.assertIsNone(import_linter_config(source))
            pyproject.write_text('[tool.importlinter]\nroot_packages = ["sample"]\n', encoding='utf-8')
            self.assertEqual(import_linter_config(source), pyproject)
            legacy = source / 'setup.cfg'
            legacy.write_text('[importlinter]\nroot_package = sample\n', encoding='utf-8')
            self.assertEqual(import_linter_config(source), legacy)
            standalone = source / '.importlinter'
            standalone.write_text('[importlinter]\nroot_package = sample\n', encoding='utf-8')
            self.assertEqual(import_linter_config(source), standalone)
            (source / 'sample.py').write_text('VALUE = 1\n', encoding='utf-8')
            (source / '.venv').mkdir()
            (source / '.venv' / 'excluded.py').touch()
            stage_python_sources(source, snapshot)
            self.assertEqual([path.name for path in snapshot.iterdir()], ['sample.py'])

    def test_tach_uses_explicit_policies_and_attributes_native_diagnostics(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            self.assertIsNone(tach_config(source))
            pyproject = source / 'pyproject.toml'
            pyproject.write_text('[tool.tach]\nsource_roots = ["."]\n', encoding='utf-8')
            self.assertEqual(tach_config(source), pyproject)
            config = source / 'tach.toml'
            config.write_text('source_roots = ["."]\n', encoding='utf-8')
            self.assertEqual(tach_config(source), config)
            module = source / 'sample.py'
            module.touch()
            report = [{'Located': {'file_path': str(module), 'line_number': 1, 'severity': 'Error',
                                   'details': {'Code': {'InvalidDependency': {'dependency': 'restricted'}}}}}]
            self.assertEqual(tach_diagnostics(report, source), [{
                'file': 'sample.py', 'line': 1, 'rule': 'InvalidDependency',
                'severity': 'MEDIUM', 'details': {'dependency': 'restricted'},
            }])
            with self.assertRaisesRegex(ValueError, 'could not evaluate'):
                tach_diagnostics([{'Global': {'severity': 'Error', 'details': {
                    'Configuration': {'ModuleNotFound': {'file_mod_path': 'missing'}},
                }}}], source)

    def test_nosey_parker_retains_locations_and_discards_content_identifiers(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = (Path(directory) / 'inputs').resolve()
            snapshot.mkdir()
            provenance = [{'kind': 'file', 'path': 'inputs/000001.txt'}]
            report = [{'rule_text_id': 'np.pem.1', 'finding_id': 'content-identifier', 'matches': [{
                'location': {'source_span': {'start': {'line': 2, 'column': 3}}},
                'provenance': provenance, 'snippet': 'sample content',
                'groups': ['capture'], 'structural_id': 'match-identifier',
            }]}]
            paths = {'000001.txt': 'app/example.txt'}
            self.assertEqual(nosey_parker_locations(report, snapshot, paths), [{
                'file': 'app/example.txt', 'rule': 'np.pem.1', 'line': 2, 'column': 3,
            }])
            provenance[0]['path'] = 'outside/000001.txt'
            with self.assertRaisesRegex(ValueError, 'outside the staged files'):
                nosey_parker_locations(report, snapshot, paths)

    def test_conftest_report_identifies_the_policy_and_all_staged_manifests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / 'pod.yaml'
            manifest.write_text('apiVersion: v1\nkind: Pod\n', encoding='utf-8')
            native = root / 'native.json'
            rows = [{'filename': 'manifests/pod.yaml', 'failures': [{
                'msg': 'Container explicitly requests privileged mode.',
                'metadata': {'rule': 'privileged-container', 'resource': 'Pod/default/demo',
                             'scope': 'containers/worker'},
            }]}]

            def scanner_result(command, *, cwd, **kwargs):
                self.assertEqual((cwd / 'manifests' / 'pod.yaml').read_bytes(), manifest.read_bytes())
                self.assertIn('--policy', command)
                self.assertTrue((cwd / 'kubernetes.rego').is_file())
                return subprocess.CompletedProcess(command, 1, json.dumps(rows), '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       side_effect=scanner_result):
                findings = conftest(['conftest'], root, native, [manifest])
                self.assertEqual([item['rule_id'] for item in findings], ['privileged-container'])
                evidence = json.loads(native.read_text(encoding='utf-8'))
                self.assertRegex(evidence['policy_sha256'], r'^[0-9a-f]{64}$')
                rows.clear()
                with self.assertRaisesRegex(ValueError, 'do not account'):
                    conftest(['conftest'], root, native, [manifest])

    def test_git_secrets_download_uses_the_pinned_blob_when_raw_host_is_unavailable(self):
        script = b'#!/usr/bin/env bash\n'
        blob = json.dumps({'sha': release_scanners.GIT_SECRETS_BLOB, 'encoding': 'base64',
                           'content': base64.b64encode(script).decode()}).encode()
        with tempfile.TemporaryDirectory() as directory, patch.object(
            release_scanners, 'GIT_SECRETS_DIGEST', hashlib.sha256(script).hexdigest()
        ), patch.object(release_scanners, 'open_url',
                        side_effect=[URLError('connection reset'), io.BytesIO(blob)]) as request:
            self.assertEqual(release_scanners.install_git_secrets(Path(directory)).read_bytes(), script)
            self.assertEqual(request.call_count, 2)
            self.assertEqual(request.call_args.kwargs['allowed_hosts'], {'api.github.com'})

    def test_kotlin_scanner_retries_transport_failure_before_checksum_validation(self):
        payload = b'pinned-kotlin-jar-fixture'
        pin = ('fixture/group', 'fixture-cli', '1.2.3', hashlib.sha256(payload).hexdigest())
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            release_scanners.KOTLIN_JARS, {'ext-ktlint': pin}
        ), patch.object(
            release_scanners, 'open_url', side_effect=[URLError('connection reset'), io.BytesIO(payload)]
        ) as request, patch.object(release_scanners.time, 'sleep') as sleep:
            jar, version = release_scanners.install_kotlin_scanner(Path(directory), 'ext-ktlint')
            self.assertEqual(jar.read_bytes(), payload)
            self.assertEqual(version, '1.2.3')
            self.assertEqual(request.call_count, 2)
            sleep.assert_called_once_with(0.5)

    def test_kotlin_scanner_falls_back_to_second_pinned_maven_endpoint(self):
        payload = b'pinned-kotlin-jar-fixture'
        pin = ('fixture/group', 'fixture-cli', '1.2.3', hashlib.sha256(payload).hexdigest())
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            release_scanners.KOTLIN_JARS, {'ext-ktlint': pin}
        ), patch.object(
            release_scanners, 'open_url',
            side_effect=[URLError('primary unavailable'), URLError('primary unavailable'), io.BytesIO(payload)]
        ) as request, patch.object(release_scanners.time, 'sleep'):
            jar, version = release_scanners.install_kotlin_scanner(Path(directory), 'ext-ktlint')
            self.assertEqual(jar.read_bytes(), payload)
            self.assertEqual(version, '1.2.3')
            self.assertEqual(request.call_count, 3)
            self.assertEqual(
                [call.kwargs['allowed_hosts'] for call in request.call_args_list],
                [{'repo.maven.apache.org'}, {'repo.maven.apache.org'}, {'repo1.maven.org'}],
            )

    def test_kotlin_scanner_falls_back_to_normalized_pinned_upstream_release(self):
        payload = b'pinned-kotlin-jar-fixture'
        launcher = b'fixed-shell-prefix' + payload
        pin = ('fixture/group', 'fixture-cli', '1.2.3', hashlib.sha256(payload).hexdigest())
        release = (
            'fixture/ktlint', '1.2.3', 'fixture-launcher', hashlib.sha256(launcher).hexdigest(),
            len(b'fixed-shell-prefix'), hashlib.sha256(payload).hexdigest(),
        )
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            release_scanners.KOTLIN_JARS, {'ext-ktlint': pin}
        ), patch.dict(
            release_scanners.KOTLIN_GITHUB_RELEASES, {'ext-ktlint': release}
        ), patch.object(
            release_scanners, 'open_url', side_effect=URLError('Maven unavailable')
        ) as request, patch.object(
            release_scanners, 'verified_release', return_value=launcher
        ) as verified, patch.object(release_scanners.time, 'sleep'):
            jar, version = release_scanners.install_kotlin_scanner(Path(directory), 'ext-ktlint')
            self.assertEqual(jar.read_bytes(), payload)
            self.assertEqual(version, '1.2.3')
            self.assertEqual(request.call_count, 4)
            verified.assert_called_once_with(
                'fixture/ktlint', '1.2.3', 'fixture-launcher',
                hashlib.sha256(launcher).hexdigest(), max_bytes=80_000_018,
            )

    def test_kotlin_scanner_accepts_separately_pinned_upstream_release_jar(self):
        maven_payload = b'maven-kotlin-jar'
        release_payload = b'github-release-kotlin-jar'
        pin = ('fixture/group', 'fixture-cli', '1.2.3', hashlib.sha256(maven_payload).hexdigest())
        release_digest = hashlib.sha256(release_payload).hexdigest()
        release = ('fixture/detekt', 'v1.2.3', 'fixture.jar', release_digest, 0, release_digest)
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as cache, patch.dict(
            release_scanners.KOTLIN_JARS, {'ext-detekt': pin}
        ), patch.dict(
            release_scanners.KOTLIN_GITHUB_RELEASES, {'ext-detekt': release}
        ), patch.dict(
            'os.environ', {'SCANNER_BENCHMARK_KOTLIN_CACHE': cache}
        ), patch.object(
            release_scanners, 'open_url', side_effect=URLError('Maven unavailable')
        ), patch.object(
            release_scanners, 'verified_release', return_value=release_payload
        ) as verified, patch.object(release_scanners.time, 'sleep'):
            first, version = release_scanners.install_kotlin_scanner(Path(directory), 'ext-detekt')
            second, repeated_version = release_scanners.install_kotlin_scanner(
                Path(directory), 'ext-detekt')
            self.assertEqual(first, second)
            self.assertEqual(first.read_bytes(), release_payload)
            self.assertEqual((version, repeated_version), ('1.2.3', '1.2.3'))
            verified.assert_called_once()

    def test_kotlin_scanner_rejects_invalid_normalized_release_bytes(self):
        payload = b'pinned-kotlin-jar-fixture'
        launcher = b'fixed-shell-prefix' + b'tampered-jar'
        pin = ('fixture/group', 'fixture-cli', '1.2.3', hashlib.sha256(payload).hexdigest())
        release = (
            'fixture/ktlint', '1.2.3', 'fixture-launcher', hashlib.sha256(launcher).hexdigest(),
            len(b'fixed-shell-prefix'), hashlib.sha256(payload).hexdigest(),
        )
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            release_scanners.KOTLIN_JARS, {'ext-ktlint': pin}
        ), patch.dict(
            release_scanners.KOTLIN_GITHUB_RELEASES, {'ext-ktlint': release}
        ), patch.object(
            release_scanners, 'open_url', side_effect=URLError('Maven unavailable')
        ), patch.object(
            release_scanners, 'verified_release', return_value=launcher
        ), patch.object(release_scanners.time, 'sleep'):
            with self.assertRaisesRegex(ValueError, 'checksum or size'):
                release_scanners.install_kotlin_scanner(Path(directory), 'ext-ktlint')

    def test_kotlin_scanner_fails_closed_when_every_pinned_source_is_unavailable(self):
        payload = b'pinned-kotlin-jar-fixture'
        pin = ('fixture/group', 'fixture-cli', '1.2.3', hashlib.sha256(payload).hexdigest())
        release = (
            'fixture/ktlint', '1.2.3', 'fixture-launcher', hashlib.sha256(payload).hexdigest(),
            0, hashlib.sha256(payload).hexdigest(),
        )
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            release_scanners.KOTLIN_JARS, {'ext-ktlint': pin}
        ), patch.dict(
            release_scanners.KOTLIN_GITHUB_RELEASES, {'ext-ktlint': release}
        ), patch.object(
            release_scanners, 'open_url', side_effect=URLError('Maven unavailable')
        ) as request, patch.object(
            release_scanners, 'verified_release', side_effect=URLError('release unavailable')
        ) as verified, patch.object(release_scanners.time, 'sleep'):
            with self.assertRaisesRegex(URLError, 'release unavailable'):
                release_scanners.install_kotlin_scanner(Path(directory), 'ext-ktlint')
            self.assertEqual(request.call_count, 4)
            verified.assert_called_once()

    def test_kotlin_benchmark_reuses_verified_cache_without_per_run_jar_copies(self):
        payload = b'pinned-kotlin-jar-fixture'
        pin = ('fixture/group', 'fixture-cli', '1.2.3', hashlib.sha256(payload).hexdigest())
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as cache, \
                patch.dict(release_scanners.KOTLIN_JARS, {'ext-ktlint': pin}), \
                patch.dict('os.environ', {'SCANNER_BENCHMARK_KOTLIN_CACHE': cache}), \
                patch.object(release_scanners, 'open_url', return_value=io.BytesIO(payload)) as request:
            output = Path(directory)
            first, version = release_scanners.install_kotlin_scanner(output, 'ext-ktlint')
            second, repeated_version = release_scanners.install_kotlin_scanner(output, 'ext-ktlint')
            self.assertEqual(first, second)
            self.assertEqual(first.parent, Path(cache))
            self.assertEqual(first.read_bytes(), payload)
            self.assertEqual((version, repeated_version), ('1.2.3', '1.2.3'))
            self.assertEqual(list(output.iterdir()), [])
            self.assertEqual(request.call_count, 1)

    def test_npm_audit_uses_shrinkwrap_precedence_in_a_credentialless_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for filename in ('package.json', 'package-lock.json', 'npm-shrinkwrap.json', '.npmrc'):
                (root / filename).touch()
            report = {'auditReportVersion': 2, 'vulnerabilities': {},
                      'metadata': {'vulnerabilities': {'total': 0}}}

            def scanner_result(command, *, cwd, env, **options):
                self.assertEqual({path.name for path in cwd.iterdir()}, {'package.json', 'npm-shrinkwrap.json'})
                self.assertNotIn('NODE_AUTH_TOKEN', env)
                self.assertNotIn('NPM_CONFIG_OMIT', env)
                self.assertEqual(env['NPM_CONFIG_REGISTRY'], 'https://registry.npmjs.org/')
                self.assertEqual(env['NPM_CONFIG_IGNORE_SCRIPTS'], 'true')
                return subprocess.CompletedProcess(command, 0, json.dumps(report), '')

            with patch.dict('os.environ', NODE_AUTH_TOKEN='test-placeholder', NPM_CONFIG_OMIT='dev'), patch(
                'scripts.code_analysis.adapters.portfolio_scanners.subprocess.run', side_effect=scanner_result
            ):
                self.assertEqual(npm_audit(['npm'], root, root / 'native.json'), [])

    def test_vale_input_limit_produces_a_safe_operational_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'example.md').write_bytes(b'x' * 1_000_001)
            request, result = root / 'request.json', root / 'result.json'
            request.write_text(json.dumps({'channel': 'ext-vale', 'target': {
                'source_repository': 'example/sample', 'head_sha': 'a' * 40,
            }}), encoding='utf-8')
            args = ['portfolio_scanners', '--request', str(request), '--output', str(result),
                    '--source', str(root)]
            with patch.object(sys, 'argv', args), patch(
                'scripts.code_analysis.adapters.portfolio_scanners.install', return_value=(['vale'], '3.29.0')
            ):
                main()
            evidence = json.loads(result.read_text(encoding='utf-8'))
            self.assertEqual(evidence['status'], 'OPERATIONAL_FAILURE')
            self.assertIn('up to 1 MB', evidence['reason'])

    def test_native_error_reports_exit_status_without_retaining_process_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request, result = root / 'request.json', root / 'result.json'
            request.write_text(json.dumps({'channel': 'ext-mypy', 'target': {
                'source_repository': 'example/sample', 'head_sha': 'a' * 40,
            }}), encoding='utf-8')
            args = ['portfolio_scanners', '--request', str(request), '--output', str(result),
                    '--source', str(root)]
            adapter = 'scripts.code_analysis.adapters.portfolio_scanners'
            with patch.object(sys, 'argv', args), patch(f'{adapter}.install', return_value=(['mypy'], '2.4.1')), patch(
                f'{adapter}.subprocess.run', return_value=subprocess.CompletedProcess([], 2, '', 'private input detail')
            ):
                main()
            evidence = json.loads(result.read_text(encoding='utf-8'))
            self.assertEqual(evidence['status'], 'OPERATIONAL_FAILURE')
            self.assertEqual(evidence['reason'], 'Scanner execution exited with status 2.')
            self.assertEqual(evidence['native_artifacts'], [])

    def test_pluto_keeps_target_version_and_normalizes_removed_apis(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / 'deployment.yaml'
            manifest.touch()
            native = root / 'native.json'

            def scanner_result(command, *, cwd, **options):
                self.assertEqual(command[command.index('--directory') + 1], '.')
                self.assertTrue((cwd / manifest.name).is_file())
                item = {'filePath': str(cwd / manifest.name), 'removed': True,
                        'api': {'kind': 'Deployment', 'version': 'extensions/v1beta1',
                                'replacement-api': 'apps/v1'}}
                report = {'target-versions': {'k8s': 'v1.35.0'}, 'items': [item]}
                return subprocess.CompletedProcess(command, 3, json.dumps(report), '')

            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       side_effect=scanner_result):
                findings = pluto(['pluto'], root, native, [manifest])
            self.assertEqual(findings[0]['rule_id'], 'removed-api')
            self.assertEqual(findings[0]['file'], 'deployment.yaml')
            self.assertEqual(json.loads(native.read_text(encoding='utf-8'))['target_version'],
                             'v1.35.0')

    def test_kube_linter_reports_file_scope_and_skips_unrelated_yaml(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / 'pod.yaml'
            manifest.write_text('apiVersion: v1\nkind: Pod\n', encoding='utf-8')
            (root / 'settings.yaml').write_text('kind: local-config\n', encoding='utf-8')
            files = kubernetes_manifests(root)
            self.assertEqual(files, [manifest])
            result = {'ruleId': 'no-read-only-root-fs', 'message': {'text': 'Mutable root FS'},
                      'locations': [{'physicalLocation': {'artifactLocation': {'uri': 'pod.yaml'},
                                                          'region': {'startLine': 1}}}]}
            completed = subprocess.CompletedProcess(['kube-linter'], 1,
                                                    json.dumps({'runs': [{'results': [result]}]}), '')
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=completed):
                findings = kube_linter(['kube-linter'], root, root / 'native.json', files)
            self.assertEqual(findings[0]['file'], 'pod.yaml')
            self.assertEqual(findings[0]['start_line'], 0)

    def test_vale_normalizes_native_json_with_managed_markdown_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / 'example.md').touch()
            (source / 'ignored.txt').touch()
            native = source / 'native.json'
            alert = {'Check': 'Vale.Repetition', 'Line': 2, 'Span': [6, 8],
                     'Message': 'Repeated word'}
            result = subprocess.CompletedProcess(['vale'], 0, json.dumps({'example.md': [alert]}), '')
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=result) as invocation:
                findings = vale(['vale'], source, native)
            self.assertEqual(invocation.call_args.args[0][-2:], ['--', './example.md'])
            self.assertIn('Vale.Repetition = YES', (source / 'vale.ini').read_text(encoding='utf-8'))
            self.assertEqual([(item['rule_id'], item['file'], item['start_line']) for item in findings],
                             [('Vale.Repetition', 'example.md', 2)])
            self.assertEqual(json.loads(native.read_text(encoding='utf-8'))[0]['column'], 6)

    def test_editorconfig_checker_normalizes_code_climate_without_fixing_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / '.editorconfig').touch()
            (source / 'example.txt').touch()
            row = {'check_name': 'editorconfig-checker', 'description': 'Wrong indentation',
                   'location': {'path': 'example.txt', 'lines': {'begin': 3, 'end': 3}}}
            result = subprocess.CompletedProcess(['editorconfig-checker'], 1, json.dumps([row]), '')
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=result) as invocation:
                findings = editorconfig_checker(['editorconfig-checker'], source, source / 'native.json')
            self.assertNotIn('-fix', invocation.call_args.args[0])
            self.assertEqual([(item['file'], item['start_line']) for item in findings],
                             [('example.txt', 3)])

    def test_dotenv_linter_drops_native_message_and_limits_input_to_templates(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / '.env.example').touch()
            (source / '.env').touch()
            native = source / 'native.json'
            result = subprocess.CompletedProcess(
                ['dotenv-linter'], 1, '.env.example:2 DuplicatedKey: example-value\n', '',
            )
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=result) as invocation:
                rows = dotenv_linter(['dotenv-linter'], source, native)
            self.assertEqual(invocation.call_args.args[0][-1], './.env.example')
            self.assertNotIn('./.env', invocation.call_args.args[0])
            self.assertEqual(rows[0]['start_line'], 2)
            self.assertNotIn('example-value', native.read_text(encoding='utf-8'))

    def test_portfolio_adapter_starts_in_isolated_script_mode(self):
        adapter = Path('scripts/code_analysis/adapters/portfolio_scanners.py').resolve()
        with tempfile.TemporaryDirectory() as directory:
            completed = subprocess.run([sys.executable, '-I', str(adapter), '--help'],
                                       cwd=directory, capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_checkmake_normalizes_native_json(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            makefile = source / 'Makefile'
            makefile.touch()
            violation = {'rule': 'minphony', 'file_name': str(makefile),
                         'line_number': 1, 'violation': 'Required target test is missing.'}
            result = subprocess.CompletedProcess(['checkmake'], 1, json.dumps([violation]), '')
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=result) as invocation:
                rows = checkmake(['checkmake'], source, source / 'native.json')
            self.assertIn('--output', invocation.call_args.args[0])
            self.assertEqual([(row['rule_id'], row['file'], row['start_line']) for row in rows],
                             [('minphony', 'Makefile', 1)])
            clean = subprocess.CompletedProcess(['checkmake'], 0, '', '')
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=clean):
                self.assertEqual(checkmake(['checkmake'], source, source / 'native.json'), [])

    def test_taplo_preserves_location_without_retaining_source_excerpt(self):
        output = 'error: conflicting keys\n  ┌─ -:2:1\n2 │ key = "fixture-value"\n'
        completed = subprocess.CompletedProcess(['taplo'], 1, '', output)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / 'settings.toml').touch()
            native = source / 'native.json'
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=completed):
                findings = taplo(['taplo'], source, native)
            self.assertEqual(findings[0]['start_line'], 2)
            self.assertEqual(json.loads(native.read_text(encoding='utf-8')), [{
                'file': 'settings.toml', 'rule': 'toml-duplicate-key', 'line': 2, 'column': 1,
            }])

    def test_sarif_paths_are_decoded_and_restricted_to_source(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            target = source / 'unsafe.c'
            encoded = quote(target.as_posix(), safe='/')
            self.assertEqual(clean_sarif_path(source, target.as_uri()), 'unsafe.c')
            self.assertEqual(clean_sarif_path(source, encoded), 'unsafe.c')

    def test_pylint_fails_instead_of_silently_truncating_source_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            with patch.object(Path, 'rglob', return_value=[source / f'{index}.py' for index in range(5001)]):
                with self.assertRaisesRegex(ValueError, 'bounded file limit'):
                    pylint(['pylint'], source, source / 'native.json')

    def test_lockfile_lint_fails_instead_of_silently_truncating_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            with patch.object(Path, 'rglob', return_value=[source / f'{index}' / 'package-lock.json'
                                                          for index in range(101)]):
                with self.assertRaisesRegex(ValueError, 'bounded file limit'):
                    lockfile_lint(['lockfile-lint'], source, source / 'native.json')

    def test_biome_preserves_reported_line_and_column_identity(self):
        document = {'diagnostics': [{'category': 'lint/suspicious/noDebugger',
                                     'description': 'Unexpected debugger statement.',
                                     'location': {'path': 'bad.js',
                                                  'start': {'line': 7, 'column': 3}}}]}
        completed = subprocess.CompletedProcess(['biome'], 1, json.dumps(document), '')
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            native = source / 'native.json'
            with patch('scripts.code_analysis.adapters.portfolio_scanners.subprocess.run',
                       return_value=completed):
                findings = biome(['biome'], source, native)
        self.assertEqual(findings[0]['start_line'], 7)
        self.assertEqual(findings[0]['native_result_id'], '7:3:lint/suspicious/noDebugger')


if __name__ == '__main__':
    unittest.main()
