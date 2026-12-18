import json
import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.code_analysis.applicability import (
    PORTABLE_JOBS,
    VENDOR_JOBS,
    discover_capabilities,
    selection,
)
from scripts.code_analysis.configure_instance import bundle, configure
from scripts.code_analysis.generate_source_workflow import generate
from scripts.code_analysis.hosted import load


class PortabilityTests(unittest.TestCase):
    def config(self):
        return configure(load(Path('config/code-analysis/service.json')), 'example/source', 'example/scanners',
                         'example/dashboard', 'main', {'mode': 'portable'})

    def test_unrelated_layouts_do_not_require_python_or_javascript(self):
        for files in (['src/main.rs', 'Cargo.toml'], ['Main.java', 'pom.xml'], ['index.js', 'package.json'], ['README.md']):
            with self.subTest(files=files), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for name in files:
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.touch()
                jobs, excluded, _ = selection(self.config(), root)
                expected = (PORTABLE_JOBS | VENDOR_JOBS | {'owasp-iac-secrets'}) - {
                    'coderabbit', 'semgrep', 'checkov', 'owasp-js', 'snyk'}
                self.assertTrue(expected <= set(jobs))
                if any(name in files for name in ('Cargo.toml', 'package.json')):
                    self.assertIn('osv-scanner', jobs)
                self.assertEqual(excluded['coderabbit-ai-advisory']['status'], 'NOT_APPLICABLE')
                self.assertEqual(excluded['atheris']['status'], 'NOT_APPLICABLE')
                self.assertNotIn('DEFERRED', {v['status'] for v in excluded.values()})

    def test_portable_capabilities_discover_generic_manifests_and_dockerfiles(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'services/api/requirements.txt').parent.mkdir(parents=True)
            (root / 'services/api/requirements.txt').touch()
            (root / 'Dockerfile.release').touch()
            (root / 'node_modules/ignored/package-lock.json').parent.mkdir(parents=True)
            (root / 'node_modules/ignored/package-lock.json').touch()
            capabilities = discover_capabilities(root)
            self.assertEqual(capabilities['dependency_manifests'], ['services/api/requirements.txt'])
            self.assertEqual(capabilities['dockerfiles'], ['Dockerfile.release'])
            self.assertIn('artifact:dependency-manifest', capabilities['capabilities'])
            self.assertIn('artifact:dockerfile', capabilities['capabilities'])
            self.assertNotIn('node_modules/ignored/package-lock.json', capabilities['dependency_manifests'])

    def test_portable_selection_enables_generic_scanners_from_capabilities(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'requirements.txt').touch()
            (root / 'Dockerfile').touch()
            jobs, excluded, _ = selection(self.config(), root)
            self.assertIn('osv-scanner', jobs)
            self.assertNotIn('osv', excluded)
            self.assertIn('hadolint', excluded)
            self.assertEqual(excluded['hadolint']['status'], 'NOT_APPLICABLE')
            self.assertIn('not declared shipping artifacts', excluded['hadolint']['reason'])
            self.assertEqual(excluded['shipping-image-cves']['status'], 'NOT_APPLICABLE')
            self.assertEqual(excluded['sbom-license-provenance']['status'], 'NOT_APPLICABLE')

    def test_unrequested_inapplicable_extension_keeps_applicability_reason(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.config()
            extensions = load(Path('config/code-analysis/service.json'))['scanner_extensions']
            config['scanner_extensions'] = extensions
            config['enabled_scanners'].append('ext-shellcheck')
            jobs, excluded, _ = selection(config, Path(directory), ['gitleaks'])
            self.assertIn('gitleaks', jobs)
            self.assertEqual(excluded['ext-shellcheck']['status'], 'NOT_APPLICABLE')
            self.assertIn('language:shell', excluded['ext-shellcheck']['reason'])

    def test_portable_selection_keeps_safe_vendor_scanners_and_quarantines_snyk(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'scripts/code_analysis').mkdir(parents=True)
            (root / 'analysis-ui').mkdir()
            (root / '.ci').mkdir()
            (root / '.ci/requirements.txt').touch()
            (root / 'analysis-ui/package-lock.json').touch()
            config = self.config()
            config['profile'].update(python_root='scripts/code_analysis', javascript_root='analysis-ui')
            jobs, excluded, _ = selection(config, root)
            self.assertNotIn('snyk', jobs)
            self.assertIn('sonarqube-cloud', jobs)
            self.assertIn('github-secret-protection-posture', jobs)
            self.assertEqual(excluded['snyk']['status'], 'NOT_AVAILABLE')
            self.assertIn('Security quarantine', excluded['snyk']['reason'])
            self.assertNotIn('sonarqube-cloud', excluded)
            self.assertNotIn('github-secret-protection-posture', excluded)

    def test_portable_javascript_selection_runs_typescript_quality(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'analysis-ui').mkdir()
            (root / 'analysis-ui/index.ts').touch()
            config = self.config()
            config['profile'].update(javascript_root='analysis-ui', commands={
                'eslint': {'cwd': 'analysis-ui', 'argv': ['eslint', '.']},
                'typescript': {'cwd': 'analysis-ui', 'argv': ['tsc', '--noEmit']},
            })
            jobs, excluded, languages = selection(config, root)
            self.assertIn('typescript-quality', jobs)
            self.assertNotIn('eslint', excluded)
            self.assertNotIn('typescript', excluded)
            self.assertIn('javascript-typescript', languages)

    def test_portable_workflow_contains_no_original_project_harness(self):
        workflow = generate(self.config())
        jobs = yaml.safe_load(workflow)['jobs']
        for name in ('backend/', 'webui/', 'combustrrr', 'ARYDESTROYER', 'agentic-soc-backend'):
            self.assertNotIn(name, workflow)
        self.assertNotIn('scanner-7-atheris-state-machine', jobs)
        self.assertIn(' --output=semgrep-results.json .', workflow)
        self.assertEqual(jobs['scanner-3-gitleaks']['permissions'], {'contents':'read', 'actions':'read'})

    def test_portable_osv_prepares_its_nested_output_directory(self):
        from scripts.code_analysis.portable_workflow import scanner_jobs
        steps = scanner_jobs()['portable-osv-scanner']['steps']
        self.assertIn({'name':'Prepare OSV output directory',
                       'run':'mkdir -p portable-output/osv'}, steps)

    def test_current_workflow_is_unchanged(self):
        self.assertEqual(generate(), Path('.github/workflows/11-source-analysis.yml').read_text(encoding='utf-8'))

    def test_portable_pytest_pin_matches_authoritative_inventory(self):
        authoritative = next(line.split('==', 1)[1] for line in Path('.ci/requirements.txt').read_text(encoding='utf-8').splitlines() if line.startswith('pytest=='))
        lock = Path('.ci/python-locks/ci-py311.txt').read_text(encoding='utf-8')
        self.assertIn(f'pytest=={authoritative} \\', lock)

    def test_portable_python_installs_are_exactly_pinned_binary_distributions(self):
        from scripts.code_analysis.portable_workflow import scanner_jobs
        for name, job in scanner_jobs().items():
            if name == 'portable-osv-scanner':
                continue
            install = next(step['run'] for step in job['steps']
                           if step.get('name') == 'Install hash-locked scanner dependencies')
            self.assertIn('--only-binary=:all:', install)
            self.assertIn('--require-hashes', install)
            self.assertIn('.ci/python-locks/', install)
            self.assertNotIn('==', install)

    def test_portable_schemathesis_uses_its_dedicated_runtime_lock(self):
        from scripts.code_analysis.portable_workflow import scanner_jobs
        steps = scanner_jobs()['portable-schemathesis-fuzz']['steps']
        install = next(step['run'] for step in steps
                       if step.get('name') == 'Install hash-locked scanner dependencies')
        self.assertIn('.ci/python-locks/schemathesis-py311.txt', install)
        self.assertNotIn('.ci/python-locks/ci-py311.txt', install)

    def test_trusted_profile_runner_installs_its_pinned_runtime(self):
        jobs = yaml.safe_load(generate())['jobs']
        for name in ('scanner-1-typescript-quality', 'scanner-4-test-coverage',
                     'scanner-7-schemathesis-fuzz'):
            steps = jobs[name]['steps']
            runner = next(index for index, step in enumerate(steps)
                          if 'trusted_entry.py' in str(step.get('run', '')))
            runtime = next(index for index, step in enumerate(steps)
                           if step.get('name') == 'Install hash-locked trusted analysis runtime')
            self.assertLess(runtime, runner)
            self.assertIn('--require-hashes', steps[runtime]['run'])
            self.assertIn('$RUNNER_TEMP/analysis-tooling/.ci/python-locks/ci-py311.txt', steps[runtime]['run'])
        upload = next(step for step in jobs['scanner-7-schemathesis-fuzz']['steps']
                      if step.get('with', {}).get('name') == 'schemathesis-report')
        self.assertEqual(upload['with']['path'],
                         'fuzzing-results.xml\nschema.json\nschemathesis-status.json')

    def test_bundle_synchronizes_all_services_without_overwriting(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / 'new'
            args = (self.config(), destination, 'https://new-worker.example', 'https://example.github.io/dashboard/', 'Iv-test', 'new-launcher')
            bundle(*args)
            a = load(destination / 'analysis/config/code-analysis/service.json')
            b = load(destination / 'dashboard/config/code-analysis/service.json')
            launcher = load(destination / 'launcher/wrangler.jsonc')
            self.assertEqual(a, b)
            self.assertNotIn('SOURCE_REPOSITORY', launcher['vars'])
            self.assertEqual(launcher['vars']['DASHBOARD_ORIGIN'], 'https://example.github.io')
            self.assertEqual(launcher['vars']['DASHBOARD_BASE_PATH'], '/dashboard/')
            self.assertNotIn('combustrrr', json.dumps(launcher))
            with self.assertRaises(FileExistsError):
                bundle(*args)

    def test_colliding_repositories_and_invalid_origins_are_rejected(self):
        template = load(Path('config/code-analysis/service.json'))
        with self.assertRaises(ValueError):
            configure(template, 'Owner/Repo', 'owner/repo', 'owner/site', 'main', {'mode':'portable'})
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            bundle(self.config(), Path(directory)/'new', 'https://user:password@worker.example', 'https://example.github.io', 'id', 'worker')


if __name__ == '__main__':
    unittest.main()
