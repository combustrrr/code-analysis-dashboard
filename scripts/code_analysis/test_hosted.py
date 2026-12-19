"""Behavior tests for exact-revision, current-only public report publication."""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.code_analysis import github_service as service
from scripts.code_analysis import hosted as h
from scripts.code_analysis.finding_trust import initial_trust, transition
from scripts.code_analysis.scan_identity import build as build_scan_identity


def snapshot():
    evidence = initial_trust(
        finding_id='f1', repository='owner/repo', path='app.py',
        evidence_source='DETERMINISTIC', scanner_families=['Ruff'],
        scanner_versions=[], observation_ids=['o1'],
        run={'commit_sha': 'a' * 40, 'branch': 'main', 'workflow_run_id': '123',
             'generated_at': '2026-09-07T00:00:00Z'},
    )
    return {'schema_version': 'snapshot-v2', 'publishable': False, 'repository_identity': 'owner/repo',
        'commit_sha': 'a' * 40, 'generated_at': '2026-09-07T00:00:00Z', 'workflow_run_ids': ['123'],
        'analysis_channel_count': 2, 'analysis_channels': [
            {'channel': 'ruff', 'name': 'Ruff', 'class': 'code', 'status': 'COMPLETED', 'findings': 1,
             'observation_count': 1, 'observation_ids': ['o1'], 'reason': ''},
            {'channel': 'codeql', 'name': 'CodeQL', 'class': 'security', 'status': 'INVALID_EVIDENCE',
             'findings': None, 'observation_count': 0, 'observation_ids': [], 'reason': 'No output'}],
        'publication_gate': {'policy': 'static-evidence-v1', 'satisfied': False, 'channel_ids': ['ruff', 'codeql']},
        'finding_count': 1, 'observation_count': 1,
        'canonical_findings': [{'stable_id': 'f1', 'severity': 'HIGH', 'file': 'app.py', 'start_line': 2,
            'message': '<script>alert(1)</script>', 'supporting_scanner_families': ['Ruff'],
            'observation_ids': ['o1'], 'evidence': evidence}],
        'observations': [{'observation_id': 'o1', 'channel': 'ruff', 'scanner_family': 'Ruff', 'rule': 'R1',
                          'file': 'app.py', 'start_line': 2, 'raw_artifact': 'ruff.json'}], 'ai_advisories': []}


class GithubServiceTests(unittest.TestCase):
    def test_gh_timeout_is_bounded_and_fail_closed(self):
        with patch.object(service.subprocess, 'run', side_effect=service.subprocess.TimeoutExpired(['gh', 'api'], service.GH_TIMEOUT_SECONDS)) as run, \
                self.assertRaisesRegex(RuntimeError, r'GitHub request timed out after 120s: api repos/owner/repo'):
            service.gh('api', 'repos/owner/repo')
        self.assertEqual(run.call_args.kwargs['timeout'], service.GH_TIMEOUT_SECONDS)


class IdentityTests(unittest.TestCase):
    def test_branch_pr_and_fork_identities_do_not_collide(self):
        branch = h.target('owner/repo', 'feature/x', 'a' * 40)
        pr = h.target('owner/repo', 'feature/x', 'a' * 40, pr=42, source_repository='fork/repo', base_sha='b' * 40)
        self.assertNotEqual(branch['id'], pr['id'])
        self.assertEqual(pr['source_repository'], 'fork/repo')

    def test_new_head_keeps_previous_report_but_marks_stale(self):
        old = h.target('owner/repo', 'main', 'a' * 40)
        old.update(report='reports/old', status='current', analysis_key='old', scan_run_id=1)
        new = h.target('owner/repo', 'main', 'b' * 40)
        row = h.reconcile({'targets': [old]}, [new], 'now')['targets'][0]
        self.assertEqual(row['report'], 'reports/old')
        self.assertEqual(row['status'], 'stale')
        self.assertNotIn('scan_run_id', row)

    def test_source_analysis_key_excludes_pr_overlay_context(self):
        old = h.target('owner/repo', 'work', 'a' * 40, pr=1, base_sha='b' * 40)
        old['scan_identity'] = build_scan_identity(42, 'work', 1, 'a' * 40)
        new = {**old, 'base_sha': 'c' * 40}
        self.assertEqual(h.analysis_key(old, 'd' * 40, {}), h.analysis_key(new, 'd' * 40, {}))
        forked = {**old, 'source_repository': 'fork/repo'}
        self.assertEqual(h.analysis_key(old, 'd' * 40, {}), h.analysis_key(forked, 'd' * 40, {}))

    def test_reuse_key_isolates_branch_labels(self):
        a = h.target('owner/repo', 'a', 'a' * 40)
        b = h.target('owner/repo', 'b', 'a' * 40)
        a['scan_identity'] = build_scan_identity(42, 'a', 0, 'a' * 40)
        b['scan_identity'] = build_scan_identity(42, 'b', 0, 'a' * 40)
        self.assertNotEqual(h.analysis_key(a, 'd' * 40, {}), h.analysis_key(b, 'd' * 40, {}))

    def test_analysis_key_rejects_missing_scan_identity(self):
        with self.assertRaisesRegex(ValueError, 'scan identity'):
            h.analysis_key(h.target('owner/repo', 'main', 'a' * 40), 'd' * 40, {})

    def test_old_completion_cannot_replace_current_head(self):
        old = h.target('owner/repo', 'main', 'a' * 40)
        current = {**old, 'head_sha': 'b' * 40}
        self.assertFalse(h.accept(current, {'target': old, 'analyzed_sha': old['head_sha']}))

    def test_closed_targets_removed_only_from_complete_inventory(self):
        old = h.target('owner/repo', 'main', 'a' * 40)
        self.assertEqual(h.reconcile({'targets': [old]}, [], 'now')['targets'], [])
        with patch.object(service, 'api', side_effect=RuntimeError('failed page')), self.assertRaises(RuntimeError):
            service.discover({'source_repository': 'owner/repo'})

    def test_pagination_is_exhaustive(self):
        with patch.object(service, 'api', side_effect=[[{}] * 100, [{'last': True}]]) as api:
            self.assertEqual(len(service.pages('repos/o/r/branches')), 101)
            self.assertIn('page=2', api.call_args.args[0])


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.identity = h.target('owner/repo', 'main', 'a' * 40)
        self.identity['scan_identity'] = build_scan_identity(42, 'main', 0, 'a' * 40)

    def tearDown(self):
        self.temp.cleanup()

    def build(self, s=None, **kwargs):
        return h.build(s or snapshot(), self.identity, self.root / 'report', producer_repository='service/host', **kwargs)

    def test_partial_valid_report_preserves_failed_gate(self):
        r = self.build()
        self.assertEqual(r['status'], 'partial')
        self.assertFalse(r['publication_gate']['satisfied'])
        self.assertIsNone(r['channels'][1]['findings'])
        finding = json.loads((self.root / 'report/findings.json').read_text(encoding='utf-8'))[0]
        self.assertEqual(finding['observation_count'], 1)
        self.assertEqual(finding['scanner_family_count'], 1)
        service.validate_bundle(self.root / 'report', r)

    def test_report_generation_timestamp_is_distinct_from_analysis_timestamp(self):
        r = self.build()
        self.assertEqual(r['generated_at'], snapshot()['generated_at'])
        self.assertNotEqual(r['report_generation_timestamp'], r['generated_at'])

    def test_report_counts_use_the_report_evaluation_time(self):
        s = snapshot()
        evidence = initial_trust(
            finding_id='f1', repository='owner/repo', path='app.py',
            evidence_source='DETERMINISTIC', scanner_families=['Ruff'],
            scanner_versions=['1.0'], observation_ids=['o1'],
            run={'commit_sha':'a'*40,'branch':'main','workflow_run_id':123,
                 'workflow_run_attempt':1,'tooling_sha':'b'*40,
                 'profile_digest':'c'*64,'policy_digest':'d'*64,
                 'generated_at':'2026-09-07T00:00:00Z'},
        )
        context = evidence['transition_history'][-1]
        common = {key: context[key] for key in (
            'source_identity', 'scanner_identity', 'policy_identity')}
        evidence = transition(
            evidence, to_state='confirmed', actor='reviewer:1',
            occurred_at='2026-09-07T01:00:00Z', reason='Confirmed with impact evidence.',
            supporting_evidence_refs=['scan:1'], authorized_reviewer=True,
            authorization_ref='review:1', **common)
        evidence = transition(
            evidence, to_state='accepted_risk', actor='reviewer:1',
            occurred_at='2026-09-07T02:00:00Z', reason='Temporary accepted risk.',
            supporting_evidence_refs=['scan:1'], authorized_reviewer=True,
            authorization_ref='review:2', expires_at='2026-09-08T00:00:00Z', **common)
        s['canonical_findings'][0]['evidence'] = evidence
        with patch.object(h, 'now', return_value='2026-09-09T00:00:00Z'):
            report = self.build(s)
        catalog = h.load(self.root / 'report/findings-catalog.json')
        self.assertEqual(report['evidence_state_counts'], {'confirmed': 1})
        self.assertEqual(catalog['evidence_state_counts'], {'confirmed': 1})

    def test_missing_hosted_detail_page_cannot_publish(self):
        report = self.build()
        (self.root / 'report/details/0.json').unlink()
        with self.assertRaisesRegex(ValueError, 'detail pages'):
            service.validate_bundle(self.root / 'report', report)

    def test_complete_policy_findings_are_not_execution_failure(self):
        s = snapshot()
        s['analysis_channels'][1].update(status='POLICY_FINDINGS', findings=0)
        self.assertEqual(self.build(s)['status'], 'current')

    def test_unknown_inapplicability_needs_reason(self):
        s = snapshot()
        s['analysis_channels'][1].update(status='NOT_APPLICABLE', reason='')
        self.assertEqual(self.build(s)['status'], 'partial')

    def test_rejects_mixed_revision(self):
        s = snapshot()
        s['commit_sha'] = 'b' * 40
        with self.assertRaises(ValueError):
            self.build(s)

    def test_rejects_missing_observations(self):
        s = snapshot()
        s['canonical_findings'][0]['observation_ids'] = ['missing']
        with self.assertRaises(ValueError):
            self.build(s)

    def test_rejects_duplicate_canonical_identity(self):
        s = snapshot()
        s['canonical_findings'] *= 2
        s['finding_count'] = 2
        with self.assertRaises(ValueError):
            self.build(s)

    def test_reads_source_without_execution(self):
        (self.root / 'app.py').write_text('first\nraise Exception("must not execute")\nthird')
        self.build(source=self.root)
        d = h.load(self.root / 'report/details/0.json')[0]
        self.assertEqual(d['source_start'], 1)
        self.assertIn('/blob/' + 'a' * 40, d['source_url'])

    def test_secret_findings_do_not_publish_values_or_source(self):
        s = snapshot()
        s['canonical_findings'][0]['message'] = 'secret-value'
        s['observations'][0].update(channel='gitleaks', scanner_family='Gitleaks')
        (self.root / 'app.py').write_text('secret-value')
        self.build(s, source=self.root)
        text = ''.join(p.read_text() for p in (self.root / 'report').rglob('*.json'))
        self.assertNotIn('secret-value', text)
        self.assertFalse((self.root / 'report/source').exists())

    def test_source_traversal_not_read(self):
        s = snapshot()
        s['canonical_findings'][0]['file'] = '../outside'
        self.build(s, source=self.root)
        self.assertIsNone(h.load(self.root / 'report/details/0.json')[0]['source_url'])

    def test_archive_traversal_rejected(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as z:
            z.writestr('../outside', 'payload')
        with self.assertRaises(ValueError):
            service.extract_zip(data.getvalue(), self.root)

    def test_wrong_producer_workflow_rejected_before_download(self):
        row = {**self.identity, 'scan_run_id': 123, 'tooling_sha': 'd' * 40}
        with patch.object(service, 'api', return_value={'path': '.github/workflows/other.yml'}), \
                self.assertRaisesRegex(ValueError, 'producer workflow'):
            service.collect({'analysis_repository': 'service/host'}, row, self.root)

    def test_exact_current_coordinator_may_collect_before_its_workflow_finishes(self):
        row = {**self.identity, 'scan_run_id': 123, 'tooling_sha': 'd' * 40, 'run_attempt': 1}
        run = {'path': '.github/workflows/code-analysis-coordinator.yml', 'head_sha': 'd' * 40, 'status': 'in_progress'}
        config = {'analysis_repository': 'service/host', 'source_workflow': run['path'], 'active_coordinator_run_id': 123}
        with patch.object(service, 'api', return_value=run), patch.object(service, 'pages', return_value=[]), \
                self.assertRaisesRegex(ValueError, 'exact producer report missing'):
            service.collect(config, row, self.root)

    def test_unrelated_in_progress_coordinator_is_rejected(self):
        row = {**self.identity, 'scan_run_id': 123, 'tooling_sha': 'd' * 40, 'run_attempt': 1}
        run = {'path': '.github/workflows/code-analysis-coordinator.yml', 'head_sha': 'd' * 40, 'status': 'in_progress'}
        config = {'analysis_repository': 'service/host', 'source_workflow': run['path'], 'active_coordinator_run_id': 456}
        with patch.object(service, 'api', return_value=run), \
                self.assertRaisesRegex(ValueError, 'producer workflow identity'):
            service.collect(config, row, self.root)

    def test_expired_exact_artifact_is_unavailable(self):
        row = {**self.identity, 'scan_run_id': 123, 'tooling_sha': 'd' * 40, 'run_attempt': 2}
        run = {'path': '.github/workflows/11-source-analysis.yml', 'head_sha': 'd' * 40, 'status': 'completed'}
        with patch.object(service, 'api', return_value=run), patch.object(service, 'pages', return_value=[
                {'name': f'hosted-report-{self.identity["scan_identity"]["key"]}-123-1', 'expired': False},
                {'name': f'hosted-report-{self.identity["scan_identity"]["key"]}-123-2', 'expired': True}]), \
                self.assertRaisesRegex(ValueError, 'missing or expired'):
            service.collect({'analysis_repository': 'service/host'}, row, self.root)

    def test_missing_exact_artifact_is_unavailable(self):
        row = {**self.identity, 'scan_run_id': 123, 'tooling_sha': 'd' * 40, 'run_attempt': 2}
        run = {'path': '.github/workflows/11-source-analysis.yml', 'head_sha': 'd' * 40, 'status': 'completed'}
        with patch.object(service, 'api', return_value=run), patch.object(service, 'pages', return_value=[]), \
                self.assertRaisesRegex(ValueError, r'exact producer report missing'):
            service.collect({'analysis_repository': 'service/host'}, row, self.root)


    def test_snyk_metadata_rejects_executable_requirements(self):
        from scripts.code_analysis.snyk_metadata import metadata, requirements
        path = self.root / 'requirements.txt'
        for unsafe in ['-e .', 'package @ https://example.com/source.tar.gz', '../package']:
            path.write_text(unsafe)
            with self.assertRaises(ValueError):
                requirements(path)
        path.write_text('fastapi==0.110.1\nuvicorn[standard]==0.29.0 # comment')
        self.assertEqual(len(requirements(path)), 2)
        name, text = metadata({'name': 'safe-package', 'version': '1.0', 'requires_dist': ['other>=1']})
        self.assertEqual(name, 'safe_package-1.0.dist-info')
        self.assertIn('Requires-Dist: other>=1', text)
        with self.assertRaises(ValueError):
            metadata({'name': '../bad', 'version': '1.0'})

    def test_scorecard_checks_preserve_unavailable_and_exact_source(self):
        from scripts.code_analysis.scorecard_report import convert
        native = {'repo': {'name': 'github.com/owner/repo', 'commit': 'a' * 40}, 'checks': [
            {'name': 'Branch-Protection', 'score': -1, 'reason': 'Permission unavailable'},
            {'name': 'Pinned-Dependencies', 'score': 4, 'reason': 'Unpinned references'},
            {'name': 'Security-Policy', 'score': 10}]}
        sarif, status = convert(native, 'owner/repo', 'a' * 40)
        self.assertEqual(status['status'], 'CONFIGURED_PARTIAL')
        self.assertEqual(len(sarif['runs'][0]['results']), 1)
        self.assertIn('Branch-Protection', status['reason'])
        with self.assertRaises(ValueError):
            convert(native, 'owner/repo', 'b' * 40)

    def test_javascript_profile_retains_failed_tests_without_credentials(self):
        from scripts.code_analysis import run_profile
        (self.root / 'webui').mkdir()
        sentinel = 'must-not-inherit'
        credential_canaries = {'GH_TOKEN': sentinel, 'VENDOR_SECRET': sentinel}
        with patch('sys.argv', ['profile', 'javascript-test', '--source', str(self.root)]), \
                patch.dict('os.environ', credential_canaries), \
                patch.object(run_profile.subprocess, 'run', return_value=SimpleNamespace(returncode=3)) as run:
            run_profile.main()
        self.assertEqual(h.load(self.root / 'typescript-test-status.json')['test_exit_code'], 3)
        self.assertNotIn('GH_TOKEN', run.call_args.kwargs['env'])
        self.assertNotIn('VENDOR_SECRET', run.call_args.kwargs['env'])

    def test_javascript_profile_bounds_hanging_tests(self):
        from scripts.code_analysis import run_profile
        (self.root / 'webui').mkdir()
        timeout = run_profile.subprocess.TimeoutExpired('npm test', 900)
        with patch('sys.argv', ['profile', 'javascript-test', '--source', str(self.root)]), \
                patch.object(run_profile.subprocess, 'run', side_effect=timeout) as execute:
            run_profile.main()
        status = h.load(self.root / 'typescript-test-status.json')
        self.assertEqual(status['status'], 'OPERATIONAL_FAILURE')
        self.assertIn('900-second', status['reason'])
        self.assertEqual(execute.call_args.kwargs['timeout'], 900)

    def test_python_profile_bounds_hanging_tests_and_records_missing_coverage(self):
        from scripts.code_analysis import run_profile
        (self.root / 'backend').mkdir()
        (self.root / 'backend' / 'coverage.json').write_text('{"stale":true}')
        timeout = run_profile.subprocess.TimeoutExpired('pytest', 1500)
        with patch('sys.argv', ['profile', 'python-test', '--source', str(self.root)]), \
                patch.object(run_profile.subprocess, 'run', side_effect=timeout) as execute:
            run_profile.main()
        status = h.load(self.root / 'backend' / 'coverage-status.json')
        self.assertEqual(status['status'], 'OPERATIONAL_FAILURE')
        self.assertIn('1500-second', status['reason'])
        self.assertEqual(execute.call_args.kwargs['timeout'], 1500)
        self.assertFalse((self.root / 'backend' / 'coverage.json').exists())

    def test_python_profile_accepts_bounded_project_timeout(self):
        from scripts.code_analysis import run_profile
        (self.root / 'backend').mkdir()
        profile = h.load(Path('config/code-analysis/service.json'))['profile']
        profile.update(python_root='backend', python_test_command=['pytest'],
                       python_test_timeout_seconds=1500)
        with patch('scripts.code_analysis.run_profile.load_profile', return_value=profile), \
                patch('sys.argv', ['profile', 'python-test', '--source', str(self.root)]), \
                patch.object(run_profile.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as execute:
            run_profile.main()
        self.assertEqual(execute.call_args.kwargs['timeout'], 1500)

    def test_api_profile_timeout_stops_source_process_and_records_failure(self):
        from scripts.code_analysis import run_profile
        (self.root / 'backend').mkdir()
        with patch('sys.argv', ['profile', 'api-fuzz', '--source', str(self.root)]), \
                patch.object(run_profile.subprocess, 'Popen') as process, \
                patch.object(run_profile.urllib.request, 'urlopen', return_value=io.BytesIO(b'{}')), \
                patch.object(run_profile, 'required_executable', return_value='/usr/bin/schemathesis'), \
                patch.object(run_profile.subprocess, 'run', side_effect=run_profile.subprocess.TimeoutExpired('fuzzer', 300)), \
                self.assertRaises(run_profile.subprocess.TimeoutExpired):
            process.return_value.poll.return_value = None
            run_profile.main()
        process.return_value.terminate.assert_called_once()
        self.assertEqual(h.load(self.root / 'schemathesis-status.json')['status'], 'OPERATIONAL_FAILURE')

    def test_api_profile_uses_schemathesis_four_cli_contract(self):
        from scripts.code_analysis import run_profile
        (self.root / 'backend').mkdir()
        with patch('sys.argv', ['profile', 'api-fuzz', '--source', str(self.root)]), \
                patch.object(run_profile.subprocess, 'Popen') as process, \
                patch.object(run_profile.urllib.request, 'urlopen', return_value=io.BytesIO(b'{}')), \
                patch.object(run_profile, 'required_executable', return_value='/usr/bin/schemathesis'), \
                patch.object(run_profile.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as execute, \
                patch.object(run_profile.ET, 'parse'):
            process.return_value.poll.return_value = None
            run_profile.main()
        command = execute.call_args.args[0]
        self.assertIn('--url', command)
        self.assertIn('--max-examples', command)
        self.assertIn('--report-junit-path=' + str(self.root / 'fuzzing-results.xml'), command)
        self.assertNotIn('--base-url', command)
        self.assertNotIn('--hypothesis-max-examples', command)

    def test_manual_refresh_preserves_collection_and_queues_only_selected_target(self):
        first = {**self.identity, 'status': 'collected', 'scan_run_id': 123, 'request_id': 'old'}
        other = h.target('owner/repo', 'other', 'b' * 40)
        other.update(status='collected', scan_run_id=456)
        state = {'targets': [first, other]}
        service.request_refresh(state, first['label'])
        self.assertTrue(first['manual_refresh'])
        self.assertEqual(first['status'], 'queued')
        self.assertNotIn('scan_run_id', first)
        self.assertEqual(other['scan_run_id'], 456)
        self.assertEqual(len(state['targets']), 2)
        with self.assertRaises(ValueError):
            service.request_refresh(state, 'deleted-branch')

    def test_generated_docs_branch_has_explicit_project_inapplicability(self):
        from scripts.code_analysis.applicability import apply, selection
        config = h.load(Path('config/code-analysis/service.json'))
        jobs, excluded, languages = selection(config, self.root)
        self.assertEqual(languages, [])
        self.assertNotIn('test-coverage', jobs)
        self.assertNotIn('hadolint', jobs)
        self.assertEqual(excluded['hadolint']['status'], 'NOT_APPLICABLE')
        self.assertNotIn('osv-scanner', jobs)
        self.assertEqual(excluded['github-actions-security']['status'], 'NOT_APPLICABLE')
        self.assertIn('github-secret-protection-posture', jobs)
        self.assertNotIn('github-secret-protection-posture', excluded)
        self.assertIn('gitleaks', jobs)
        self.assertIn('openssf-scorecard', jobs)
        self.assertEqual(excluded['coverage']['status'], 'NOT_APPLICABLE')
        snapshot = {'publication_gate': {'satisfied': False}, 'analysis_channels': [
            {'channel': 'coverage', 'observation_count': 0, 'status': 'INVALID_EVIDENCE'}]}
        apply(snapshot, excluded)
        self.assertIsNone(snapshot['analysis_channels'][0]['findings'])
        self.assertFalse(snapshot['publication_gate']['satisfied'])
        snapshot['analysis_channels'][0]['observation_count'] = 1
        with self.assertRaises(ValueError):
            apply(snapshot, excluded)

    def test_request_scope_marks_unselected_channels_without_failure(self):
        from scripts.code_analysis.applicability import apply, selection
        config=h.load(Path('config/code-analysis/service.json'))
        jobs,excluded,_=selection(config,self.root,['gitleaks'])
        self.assertIn('gitleaks',jobs)
        self.assertNotIn('trivy',jobs)
        self.assertEqual(excluded['trivy']['status'],'NOT_SELECTED')
        snapshot={'publication_gate':{'satisfied':True},'analysis_channels':[{'channel':'trivy','status':'FAILED','observation_count':0}]}
        apply(snapshot,excluded)
        self.assertEqual(snapshot['analysis_channels'][0]['status'],'NOT_SELECTED')
        self.assertEqual(snapshot['analysis_channels'][0]['reason'],'Not selected for this request')

    def test_scanner_deferrals_are_explicit_and_shared_producers_cannot_split(self):
        from scripts.code_analysis.applicability import selection
        config = h.load(Path('config/code-analysis/service.json'))
        config['enabled_scanners'].remove('snyk')
        with self.assertRaises(ValueError):
            selection(config, self.root)
        config['deferred_channels']['snyk'] = 'Explicit instance decision'
        jobs, excluded, _ = selection(config, self.root)
        self.assertNotIn('snyk', jobs)
        self.assertEqual(excluded['snyk']['status'], 'DEFERRED')
        config['enabled_scanners'].remove('eslint')
        config['deferred_channels']['eslint'] = 'Cannot split a shared producer'
        with self.assertRaises(ValueError):
            selection(config, self.root)

    def test_closed_pr_retains_exact_head_review_evidence(self):
        from scripts.code_analysis import collect_coderabbit as rabbit
        pr = {'state': 'closed', 'number': 110, 'head': {'sha': 'a' * 40, 'ref': 'feature', 'repo': {'full_name': 'fork/repo'}}}
        review = {'user': {'login': 'coderabbitai[bot]'}, 'commit_id': 'a' * 40}
        with patch.object(rabbit, 'request_json', return_value=pr), patch.object(rabbit, 'paged', side_effect=[[review], []]):
            evidence, status = rabbit.collect('owner/repo', 'feature', 'a' * 40, 'token', pr_number=110)
        self.assertEqual(status['status'], 'NOT_AVAILABLE')
        self.assertEqual(evidence['pull_requests'], [])


class ManualSelectionTests(unittest.TestCase):

    def test_structured_selection_preserves_kind_and_repository(self):
        branch = h.target('owner/repo', 'PR #17', 'a' * 40)
        pr = h.target('owner/repo', 'feature', 'b' * 40, pr=17)
        config = {'source_repository': 'owner/repo'}
        for kind, ref, expected in [('branch', 'PR #17', branch), ('pr', '17', pr)]:
            self.assertEqual(service.resolve_selection(config, json.dumps({'repository': 'owner/repo', 'kind': kind, 'ref': ref}), [branch, pr]), expected)
        with self.assertRaises(ValueError):
            service.resolve_selection(config, json.dumps({'repository': 'other/repo', 'kind': 'branch', 'ref': 'main'}), [])
        sha_branch = h.target('owner/repo', 'a' * 40, 'b' * 40)
        with patch.object(service, 'api', return_value={'sha': 'a' * 40}):
            row = service.resolve_selection(config, json.dumps({'repository': 'owner/repo', 'kind': 'commit', 'ref': 'a' * 40}), [sha_branch])
        self.assertEqual(row['kind'], 'commit')

    def test_commit_is_verified_and_separate_from_branch(self):
        from scripts.code_analysis import github_service as service
        config = {'source_repository': 'owner/repo'}
        with patch.object(service, 'api', return_value={'sha': 'a' * 40}) as api:
            row = service.resolve_selection(config, 'https://github.com/owner/repo/commit/' + 'a' * 40, [])
        self.assertEqual(row['kind'], 'commit')
        self.assertEqual(row, h.target(row['repository'], row['branch'], row['head_sha'], kind=row['kind']))
        self.assertNotEqual(row['id'], h.target('owner/repo', 'Selected commit', 'a' * 40)['id'])
        api.assert_called_once_with('repos/owner/repo/commits/' + 'a' * 40)
        with self.assertRaises(ValueError):
            service.resolve_selection(config, 'https://github.com/foreign/repo/commit/' + 'a' * 40, [])

    def test_manual_pr_preserves_fork_and_base(self):
        from scripts.code_analysis import github_service as service
        with patch.object(service, 'api', return_value={'head': {'ref':'feature','sha':'a'*40,'repo':{'full_name':'fork/repo'}}, 'base': {'ref':'main','sha':'b'*40}}):
            row = service.resolve_selection({'source_repository':'owner/repo'}, 'PR #17', [])
        self.assertEqual((row['source_repository'], row['base_sha'], row['pr']), ('fork/repo', 'b'*40, 17))

    def test_pinned_fork_commit_checks_repository_identity_and_sha(self):
        from scripts.code_analysis import github_service as service
        selection={'repository':'fork/repo','repository_id':99,'kind':'commit','ref':'a'*40}
        def api(path):
            if path=='repos/fork/repo':return {'id':99}
            if path=='repos/fork/repo/commits/'+('a'*40):return {'sha':'a'*40}
            raise AssertionError(path)
        with patch.object(service,'api',side_effect=api):
            row=service.resolve_selection({'source_repository':'owner/repo'},json.dumps(selection),[])
        self.assertEqual((row['repository'],row['source_repository'],row['kind'],row['head_sha']),('owner/repo','fork/repo','commit','a'*40))
        selection['repository_id']=100
        with patch.object(service,'api',side_effect=api),self.assertRaisesRegex(ValueError,'fork identity changed'):
            service.resolve_selection({'source_repository':'owner/repo'},json.dumps(selection),[])

    def test_manual_slot_survives_discovery_and_does_not_duplicate_active_pr(self):
        from scripts.code_analysis import github_service as service
        branch = h.target('owner/repo','main','a'*40)
        manual = h.target('owner/repo','feature','b'*40,pr=12)
        with patch.object(service,'discover',return_value=[branch]):
            self.assertEqual(service.inventory({}, {'manual_target':manual}), [branch,manual])
        with patch.object(service,'discover',return_value=[branch,manual]):
            self.assertEqual(service.inventory({}, {'manual_target':manual}), [branch,manual])


if __name__ == '__main__':
    unittest.main()
