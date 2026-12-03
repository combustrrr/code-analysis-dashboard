import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.code_analysis.capabilities import detect
from scripts.code_analysis.scanner_benchmark import canonical
from scripts.code_analysis.scanner_catalog import (
    contract_by_channel,
    effective,
    identity,
)


class ScannerCatalogTests(unittest.TestCase):
    def test_catalog_preserves_existing_channels_and_adds_measured_adapters(self):
        catalog = effective()
        channels = {row['channel'] for row in catalog['channels']}
        projects = json.loads(Path('.github/code-analysis/projects.json').read_text())
        accepted = set(projects['projects'][0]['enabled_scanners'])
        additions = {'ext-mypy', 'ext-pylint', 'ext-deptry', 'ext-basedpyright',
                     'ext-oxlint', 'ext-biome', 'ext-knip', 'ext-lockfile-lint'}
        self.assertEqual(len(channels), 47)
        if projects.get('scanner_catalog') != identity():
            self.assertEqual(len(accepted), 39)
            self.assertEqual(channels - accepted, additions)
        else:
            self.assertEqual(len(accepted), 47)
            self.assertEqual(accepted, channels)
            self.assertEqual(projects['scanner_catalog'], identity())
        self.assertEqual(identity()['channel_count'], 47)
        self.assertFalse(catalog['selection_policy']['repository_name_rules'])

    def test_every_channel_has_complete_governance_and_immutable_selection_contract(self):
        contracts = contract_by_channel()
        self.assertEqual(len(contracts), 47)
        for channel, contract in contracts.items():
            with self.subTest(channel=channel):
                self.assertIn(contract['layer'], {'baseline', 'extension'})
                self.assertTrue(contract['capabilities'])
                self.assertTrue(contract['license'])
                self.assertTrue(contract['pin_source'])
                self.assertTrue(contract['native_format'])
                self.assertTrue(contract['expected_value'])

    def test_launcher_registry_has_exact_catalog_and_contract_parity(self):
        script = "import('./analysis-launcher/target-registry.mjs').then(m=>console.log(JSON.stringify({channels:m.SUPPORTED_SCANNERS,baseline:[...m.BASELINE_SCANNERS],capabilities:m.SCANNER_CAPABILITIES})))"
        launcher = json.loads(subprocess.check_output(['node', '-e', script], text=True))
        contracts = contract_by_channel()
        self.assertEqual(set(launcher['channels']), set(contracts))
        self.assertEqual(set(launcher['baseline']),
                         {channel for channel, row in contracts.items() if row['layer'] == 'baseline'})
        expected = {channel: row['capabilities'] for channel, row in contracts.items()
                    if row['layer'] == 'extension'}
        self.assertEqual(launcher['capabilities'], expected)

    def test_capabilities_depend_on_source_not_repository_name(self):
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            for directory in (left, right):
                root = Path(directory)
                (root / '.github/workflows').mkdir(parents=True)
                (root / '.github/workflows/ci.yml').write_text('name: ci\n', encoding='utf-8')
                (root / 'package.json').write_text('{"dependencies":{"react":"1"}}', encoding='utf-8')
                (root / 'src.ts').touch()
            first, second = detect(Path(left)), detect(Path(right))
            self.assertEqual(first['capabilities'], second['capabilities'])
            self.assertEqual(first['evidence'], second['evidence'])

    def test_benchmark_finding_identity_is_order_independent(self):
        rows = [{'rule_id': 'B', 'file': 'b', 'start_line': 2, 'message': 'b'},
                {'rule_id': 'A', 'file': 'a', 'start_line': 1, 'message': 'a'}]
        self.assertEqual(canonical(rows), canonical(list(reversed(rows))))


if __name__ == '__main__':
    unittest.main()
