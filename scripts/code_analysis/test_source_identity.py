import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.code_analysis.source_identity import (
    download_artifact_with_retry,
    execution_jobs_with_terminal_conclusions,
    producer_artifacts_with_consistency_wait,
    verify_repository_policy_source,
)


class ExecutionJobConsistencyTests(unittest.TestCase):
    def test_retries_until_selected_jobs_have_terminal_conclusions(self):
        pending = [
            {'name': 'CodeQL (Semantic SAST) (javascript-typescript)', 'conclusion': None},
            {'name': 'Portable osv-scanner', 'conclusion': None},
        ]
        complete = [
            {'name': 'CodeQL (Semantic SAST) (javascript-typescript)', 'conclusion': 'success'},
            {'name': 'Portable osv-scanner', 'conclusion': 'success'},
        ]
        with patch('scripts.code_analysis.source_identity.pages', side_effect=[pending, complete]) as pages, \
                patch('scripts.code_analysis.source_identity.time.sleep') as sleep:
            result = execution_jobs_with_terminal_conclusions(
                'owner/repo', '123', 1, ['codeql', 'osv-scanner'], {'osv-scanner': ['osv']},
            )
        self.assertEqual(result, complete)
        self.assertEqual(pages.call_count, 2)
        sleep.assert_called_once_with(2)

    def test_returns_final_projection_after_bounded_retries(self):
        pending = [{'name': 'CodeQL (Semantic SAST) (python)', 'conclusion': None}]
        with patch('scripts.code_analysis.source_identity.pages', return_value=pending) as pages, \
                patch('scripts.code_analysis.source_identity.time.sleep') as sleep:
            result = execution_jobs_with_terminal_conclusions(
                'owner/repo', '123', 1, ['codeql'], {}, retries=3, delay_seconds=0.5,
            )
        self.assertEqual(result, pending)
        self.assertEqual(pages.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_artifact_projections_are_merged_while_storage_converges(self):
        first = [{'id': 1, 'name': 'coverage'}]
        second = [*first, {'id': 2, 'name': 'schemathesis-report'}]
        with patch('scripts.code_analysis.source_identity.pages', side_effect=[first, second, second]), \
                patch('scripts.code_analysis.source_identity.time.sleep') as sleep:
            result = producer_artifacts_with_consistency_wait(
                'owner/repo', '123', retries=3, delay_seconds=0.5,
            )
        self.assertEqual({row['id'] for row in result}, {1, 2})
        self.assertEqual(sleep.call_count, 2)

    def test_artifact_download_retries_transient_github_failure(self):
        with patch('scripts.code_analysis.source_identity.gh', side_effect=[
                RuntimeError('GitHub request failed (1): api artifact: gh: HTTP 503'),
                b'zip-bytes',
        ]) as gh, patch('scripts.code_analysis.source_identity.time.sleep') as sleep:
            result = download_artifact_with_retry('owner/repo', 42, delay_seconds=0.5)
        self.assertEqual(result, b'zip-bytes')
        self.assertEqual(gh.call_count, 2)
        sleep.assert_called_once_with(0.5)

    def test_artifact_download_does_not_retry_non_transient_failure(self):
        with patch('scripts.code_analysis.source_identity.gh', side_effect=RuntimeError(
                'GitHub request failed (1): api artifact: gh: HTTP 403')) as gh, \
                patch('scripts.code_analysis.source_identity.time.sleep') as sleep:
            with self.assertRaises(RuntimeError):
                download_artifact_with_retry('owner/repo', 42)
        gh.assert_called_once()
        sleep.assert_not_called()


class RepositoryPolicyIdentityTests(unittest.TestCase):
    def test_valid_policy_bytes_match_the_immutable_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            content = b'schema_version: repo-policy-v1\n'
            (root / '.code-analysis.yml').write_bytes(content)
            verify_repository_policy_source(root, {
                'state': 'valid', 'digest': hashlib.sha256(content).hexdigest(),
            })

    def test_policy_drift_and_unplanned_policy_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.code-analysis.yml').write_text(
                'schema_version: repo-policy-v1\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'differs'):
                verify_repository_policy_source(root, {
                    'state': 'valid', 'digest': '0' * 64,
                })
            with self.assertRaisesRegex(ValueError, 'appeared'):
                verify_repository_policy_source(root, {'state': 'absent', 'digest': None})


if __name__ == '__main__':
    unittest.main()
