import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote
from unittest.mock import patch

from scripts.code_analysis.adapters.portfolio_scanners import (
    biome,
    clean_sarif_path,
    lockfile_lint,
    pylint,
)


class PortfolioScannerAdapterTests(unittest.TestCase):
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
