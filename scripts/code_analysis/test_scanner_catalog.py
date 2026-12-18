import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from scripts.code_analysis import scanner_benchmark
from scripts.code_analysis.capabilities import detect, detect_paths
from scripts.code_analysis.scanner_benchmark import canonical
from scripts.code_analysis.scanner_catalog import (
    applicable,
    contract_by_channel,
    effective,
    identity,
    security_quarantine_reason,
)


class ScannerCatalogTests(unittest.TestCase):
    def test_kotlin_benchmark_materializes_mixed_case_source_fixture(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            fixture = source / 'Fixture.KT.fixture'
            fixture.touch()

            scanner_benchmark.materialize_generic_fixtures('ext-detekt', source)

            self.assertTrue((source / 'Fixture.KT').is_file())

    def test_benchmark_continues_after_one_producer_fails(self):
        corpus = Path("test-corpus")
        working = {"findings": [{"rule_id": "fixture", "file": "input.py", "start_line": 1}]}
        with patch.object(scanner_benchmark, "CHANNELS", ("ext-pylint", "ext-mypy")), patch.object(
            scanner_benchmark, "execute",
            side_effect=[StopIteration(), (working, {}), (working, {}), ({"findings": []}, {})],
        ) as execute:
            evaluation = scanner_benchmark.evaluate(corpus)

        self.assertEqual(execute.call_args_list, [
            call("ext-pylint", corpus / "seeded" / "ext-pylint"), call("ext-mypy", corpus / "seeded" / "ext-mypy"),
            call("ext-mypy", corpus / "seeded" / "ext-mypy"), call("ext-mypy", corpus / "held-out" / "ext-mypy"),
        ])
        failed, passed = evaluation["channels"]
        self.assertEqual(failed["execution_status"], "OPERATIONAL_FAILURE")
        self.assertEqual(failed["failed_fixture"], "seeded")
        self.assertFalse(failed["promotion_eligible"])
        self.assertTrue(passed["promotion_eligible"])

    def test_benchmark_preserves_tflint_measurements_when_expected_rule_is_absent(self):
        other = {"findings": [{"rule_id": "terraform_required_version", "file": "main.tf", "start_line": 1}]}
        with patch.object(scanner_benchmark, "CHANNELS", ("ext-tflint",)), patch.object(
            scanner_benchmark, "execute",
            side_effect=[(other, {"native_bytes": 40}), (other, {"native_bytes": 40}),
                         ({"findings": []}, {"native_bytes": 2})],
        ):
            evaluation = scanner_benchmark.evaluate(Path("test-corpus"))

        row, = evaluation["channels"]
        self.assertFalse(row["promotion_eligible"])
        self.assertEqual(row["missing_rule"], "terraform_unused_declarations")
        self.assertEqual(row["seeded_detected"], 1)
        self.assertEqual([run["native_bytes"] for run in row["runs"]], [40, 40, 2])

    def test_catalog_preserves_existing_channels_and_adds_measured_adapters(self):
        catalog = effective()
        channels = {row['channel'] for row in catalog['channels']}
        projects = json.loads(Path('.github/code-analysis/projects.json').read_text())
        deployed = projects['scanner_catalog']
        accepted = set(deployed['baseline_channels']) | set(deployed['extension_channels'])
        self.assertEqual(len(channels), 129)
        self.assertEqual(len(accepted), deployed['channel_count'])
        for project in projects['projects']:
            self.assertEqual(set(project['enabled_scanners']), accepted)
        self.assertLessEqual(accepted, channels)
        if deployed == identity():
            self.assertEqual(accepted, channels)
        self.assertLessEqual({'ext-kube-linter', 'ext-pluto', 'ext-eslint-jsx-a11y',
                              'ext-npm-audit', 'ext-kube-score', 'ext-polaris', 'ext-talisman',
                              'ext-git-secrets', 'ext-conftest', 'ext-nosey-parker', 'ext-tach',
                              'ext-import-linter', 'ext-poutine', 'ext-pytype', 'ext-vacuum',
                              'ext-kics', 'ext-frizbee', 'ext-syft', 'ext-tflint', 'ext-tfsec', 'ext-grype',
                              'ext-pmd', 'ext-pa11y', 'ext-scancode', 'ext-csp-evaluator',
                              'ext-detekt', 'ext-ktlint', 'ext-credential-digger', 'ext-whispers',
                              'ext-clippy', 'ext-cargo-audit', 'ext-staticcheck', 'ext-gosec',
                              'ext-govulncheck', 'ext-phpstan', 'ext-psalm', 'ext-composer-audit',
                              'ext-rubocop', 'ext-bundler-audit', 'ext-cppcheck',
                              'ext-agentic-radar', 'ext-ansible-lint', 'ext-cfn-nag', 'ext-dockle',
                              'ext-kubeaudit', 'ext-kubent', 'ext-kubescape', 'ext-terrascan',
                              'ext-modelscan', 'ext-cosign-verify', 'ext-slsa-verifier'}, channels)
        self.assertEqual(identity()['channel_count'], 129)
        self.assertFalse(catalog['selection_policy']['repository_name_rules'])

    def test_every_channel_has_complete_governance_and_immutable_selection_contract(self):
        contracts = contract_by_channel()
        self.assertEqual(len(contracts), 129)
        for channel, contract in contracts.items():
            with self.subTest(channel=channel):
                self.assertIn(contract['layer'], {'baseline', 'extension'})
                self.assertTrue(contract['capabilities'])
                self.assertTrue(contract['license'])
                self.assertTrue(contract['pin_source'])
                self.assertTrue(contract['native_format'])
                self.assertTrue(contract['expected_value'])

    def test_launcher_registry_has_exact_catalog_and_contract_parity(self):
        script = "import('./analysis-launcher/target-registry.mjs').then(m=>console.log(JSON.stringify({channels:m.SUPPORTED_SCANNERS,baseline:[...m.BASELINE_SCANNERS],capabilities:m.SCANNER_CAPABILITIES,unavailable:[...m.UNAVAILABLE_SCANNERS],reasons:m.UNAVAILABLE_SCANNER_REASONS})))"
        launcher = json.loads(subprocess.check_output(['node', '-e', script], text=True))
        contracts = contract_by_channel()
        self.assertEqual(set(launcher['channels']), set(contracts))
        self.assertEqual(set(launcher['baseline']),
                         {channel for channel, row in contracts.items() if row['layer'] == 'baseline'})
        expected = {channel: row['capabilities'] for channel, row in contracts.items()
                    if row['layer'] == 'extension'}
        self.assertEqual(launcher['capabilities'], expected)
        quarantined = {channel: security_quarantine_reason(contract)
                       for channel, contract in contracts.items()
                       if security_quarantine_reason(contract)}
        self.assertEqual(set(launcher['unavailable']), set(quarantined))
        self.assertEqual(launcher['reasons'], quarantined)

    def test_security_quarantined_scanners_fail_closed_even_when_capable(self):
        contracts = contract_by_channel()
        expected = {'checkov', 'semgrep', 'owasp-js', 'snyk'}
        observed = {channel for channel, contract in contracts.items()
                    if security_quarantine_reason(contract)}
        self.assertEqual(observed, expected)
        for channel in expected:
            with self.subTest(channel=channel):
                self.assertFalse(applicable(contracts[channel], {'repository', 'language:javascript-typescript'}))
                self.assertIn('security_quarantine', contracts[channel])
                self.assertEqual(contracts[channel]['security_quarantine']['tracking_issue'], 291)

    def test_capabilities_depend_on_source_not_repository_name(self):
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            for directory in (left, right):
                root = Path(directory)
                (root / '.github/workflows').mkdir(parents=True)
                (root / '.github/workflows/ci.yml').write_text('name: ci\n', encoding='utf-8')
                (root / 'package.json').write_text('{"dependencies":{"react":"1"}}', encoding='utf-8')
                (root / 'src.ts').touch()
                (root / 'component.tsx').touch()
                (root / 'settings.toml').touch()
                (root / 'index.html').touch()
                (root / 'Makefile').touch()
                (root / '.env.example').touch()
                (root / '.editorconfig').touch()
                (root / 'main.tf.json').touch()
            first, second = detect(Path(left)), detect(Path(right))
            self.assertEqual(first['capabilities'], second['capabilities'])
            self.assertIn('language:typescript', first['capabilities'])
            self.assertIn('artifact:jsx-source', first['capabilities'])
            self.assertIn('artifact:toml', first['capabilities'])
            self.assertIn('artifact:html-document', first['capabilities'])
            self.assertIn('artifact:makefile', first['capabilities'])
            self.assertIn('artifact:dotenv-template', first['capabilities'])
            self.assertIn('artifact:editorconfig', first['capabilities'])
            self.assertIn('artifact:terraform', first['capabilities'])
            self.assertEqual(first['evidence'], second['evidence'])

    def test_launcher_and_checkout_keep_the_same_capped_markdown_paths(self):
        paths = [f'{index:03d}.md' for index in range(95)]
        paths += ['Z.md', 'a.md', 'a.MARKDOWN', '\u00e9.md', '\ue000.md', '\U00010000.md']
        paths.reverse()
        script = ("import('./analysis-launcher/profile-policy.mjs').then(m => "
                  "console.log(JSON.stringify(m.detectedCapabilities(JSON.parse(process.argv[1])))))")
        launcher = json.loads(subprocess.check_output(['node', '-e', script, json.dumps(paths)], encoding='utf-8'))
        checkout = detect_paths(paths)
        for capability in ('language:markdown', 'artifact:link-document'):
            self.assertEqual(launcher['evidence'][capability], checkout['evidence'][capability])

    def test_wave_six_capabilities_are_source_evidenced(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'query.sql').write_text('SELECT 1;\n', encoding='utf-8')
            (root / 'native.c').write_text('int main(void) { return 0; }\n', encoding='utf-8')
            (root / 'template.yaml').write_text(
                "AWSTemplateFormatVersion: '2010-09-09'\nResources: {}\n", encoding='utf-8')
            capabilities = set(detect(root)['capabilities'])
            self.assertTrue({'language:sql', 'language:c-cpp',
                             'surface:cloudformation'} <= capabilities)

    def test_benchmark_finding_identity_is_order_independent(self):
        rows = [{'rule_id': 'B', 'file': 'b', 'start_line': 2, 'message': 'b'},
                {'rule_id': 'A', 'file': 'a', 'start_line': 1, 'message': 'a'}]
        self.assertEqual(canonical(rows), canonical(list(reversed(rows))))

    def test_supplied_portfolio_is_single_complete_operational_ledger(self):
        proposal = json.loads(Path('config/code-analysis/proposal-tool-catalog.json').read_text())
        portfolio = proposal['portfolio']
        names = [row['tool'].casefold() for row in portfolio]
        self.assertEqual(len(portfolio), 158)
        self.assertEqual(len(names), len(set(names)))
        self.assertNotIn('queued', {row['state'] for row in portfolio})
        allowed = {'active', 'activation-planned', 'capability-gated',
                   'setup-required', 'discovery-source', 'safety-excluded'}
        self.assertLessEqual({row['state'] for row in portfolio}, allowed)
        active_channels = {row.get('channel') for row in portfolio if row['state'] == 'active'}
        self.assertTrue({'ext-flake8-bugbear', 'ext-dlint', 'ext-dodgy',
                         'ext-interrogate', 'ext-depcheck', 'ext-madge', 'ext-htmlhint',
                         'ext-stylelint', 'ext-html-validate', 'ext-sqlfluff', 'ext-lizard',
                         'ext-flawfinder', 'ext-cfn-lint', 'ext-dependency-cruiser',
                         'ext-type-coverage', 'ext-taplo', 'ext-gitlint',
                         'ext-nu-html-checker', 'ext-checkmake', 'ext-dotenv-linter',
                         'ext-editorconfig-checker', 'ext-vale', 'ext-lychee',
                         'ext-kube-linter', 'ext-pluto', 'ext-eslint-jsx-a11y',
                         'ext-npm-audit', 'ext-kube-score', 'ext-polaris', 'ext-talisman',
                         'ext-git-secrets', 'ext-conftest', 'ext-nosey-parker', 'ext-tach',
                         'ext-import-linter', 'ext-poutine', 'ext-pytype', 'ext-vacuum',
                         'ext-kics', 'ext-frizbee', 'ext-syft', 'ext-tflint', 'ext-tfsec', 'ext-grype',
                         'ext-pmd', 'ext-pa11y', 'ext-scancode', 'ext-csp-evaluator', 'ext-detekt', 'ext-ktlint'} <= active_channels)
        self.assertTrue({'ext-phpstan', 'ext-psalm', 'ext-composer-audit', 'ext-rubocop',
                         'ext-bundler-audit', 'ext-cppcheck'} <= active_channels)


if __name__ == '__main__':
    unittest.main()
