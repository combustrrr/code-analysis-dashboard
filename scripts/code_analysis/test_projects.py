import copy
import json
import unittest
from pathlib import Path

from scripts.code_analysis.executable_surface import WORKFLOW_PATHS
from scripts.code_analysis.executable_surface import identity as workflow_identity
from scripts.code_analysis.projects import (
    native_feedback_allowed,
    service_config,
    validate,
)
from scripts.code_analysis.report_assets import shard, verify_asset


def config():
    return {'schema_version': 'analysis-projects-v1',
            'execution_repository': {'id': 1, 'full_name': 'owner/runner', 'private': False},
            'tooling_sha': 'a' * 40,
            'workflow_definition': {'schema_version': 'workflow-definition-v1', 'sha': 'a' * 40,
                                    'digest': 'b' * 64, 'workflows': {path: 'c' * 64 for path in WORKFLOW_PATHS}},
            'projects': [{'id': '2', 'source_repository': {'id': 2, 'full_name': 'source/project', 'private': False},
                          'relationship': 'observer', 'preferred_branch': 'main', 'profile': {'mode': 'portable'},
                          'enabled_scanners': ['semgrep'], 'deferred_channels': {}}]}


class ProjectTests(unittest.TestCase):
    def test_approved_workflow_definition_matches_its_pinned_revision(self):
        document = json.loads(Path('.github/code-analysis/projects.json').read_text())
        approved = document['workflow_definition']
        self.assertEqual(approved, workflow_identity(Path('.'), approved['sha'], ref=approved['sha']))

    def test_every_project_uses_the_full_service_scanner_catalog(self):
        from scripts.code_analysis.applicability import GROUPS
        from scripts.code_analysis.extensions import registry

        document = validate(json.loads(Path('.github/code-analysis/projects.json').read_text()))
        service = json.loads(Path('config/code-analysis/service.json').read_text())
        builtins = {channel for channels in GROUPS.values() for channel in channels}
        effective = builtins | {row['channel'] for row in registry(service)}
        accepted = set(document['projects'][0]['enabled_scanners'])
        pending_promotion = {
            'ext-mypy', 'ext-pylint', 'ext-deptry', 'ext-basedpyright',
            'ext-oxlint', 'ext-biome', 'ext-knip', 'ext-lockfile-lint',
        }
        from scripts.code_analysis.scanner_catalog import identity as scanner_catalog_identity
        promoted = document.get('scanner_catalog') == scanner_catalog_identity()
        if not promoted:
            self.assertEqual(effective - accepted, pending_promotion)
        else:
            self.assertEqual(accepted, effective)
        for project in document['projects']:
            # New adapters become active only through the protected tooling
            # promotion that updates the catalog identity and membership atomically.
            self.assertEqual(set(project['enabled_scanners']), accepted)
            if not promoted:
                self.assertLess(set(project['enabled_scanners']), effective)
            else:
                self.assertEqual(set(project['enabled_scanners']), effective)
            self.assertEqual(project['deferred_channels'], {})

    def test_project_specific_scanner_catalogs_and_deferrals_are_rejected(self):
        document = config()
        second = copy.deepcopy(document['projects'][0])
        second.update(id='3', source_repository={'id': 3, 'full_name': 'source/second', 'private': False})
        document['projects'].append(second)
        document['projects'][1]['enabled_scanners'].append('snyk')
        with self.assertRaisesRegex(ValueError, 'same service-wide scanner catalog'):
            validate(document)
        document['projects'][1]['enabled_scanners'] = ['semgrep']
        document['projects'][1]['deferred_channels'] = {'snyk': 'project-specific restriction'}
        with self.assertRaisesRegex(ValueError, 'Project-specific scanner deferrals are prohibited'):
            validate(document)

    def test_dashboard_enables_bounded_schemathesis_campaign(self):
        document = validate(json.loads(Path('.github/code-analysis/projects.json').read_text()))
        project = next(row for row in document['projects']
                       if row['source_repository']['full_name'] == 'combustrrr/code-analysis-dashboard')
        command = project['profile']['commands']['schemathesis']
        self.assertEqual(project['profile']['mode'], 'code-analysis-dashboard')
        self.assertIn('schemathesis', project['enabled_scanners'])
        self.assertNotIn('schemathesis', project['deferred_channels'])
        self.assertEqual(command['output'], 'fuzzing-results.xml')
        self.assertEqual(command['argv'],
                         ['node', 'tests/security_canary/dashboard_schemathesis_campaign.mjs'])

    def test_legacy_application_parallel_limit_is_ignored(self):
        doc=config();doc['max_parallel_analyses']=1
        self.assertNotIn('max_parallel_analyses', validate(doc))
        doc['max_parallel_analyses']=2
        self.assertNotIn('max_parallel_analyses', validate(doc))

    def test_observer_cannot_publish_native_findings(self):
        self.assertFalse(native_feedback_allowed(config(), '2', {}))

    def test_protected_upstream_never_executes(self):
        doc = config()
        doc['execution_repository']['full_name'] = 'ARYDESTROYER/Kavach-AgenticSOC'
        with self.assertRaises(ValueError):
            validate(doc)

    def test_connected_project_cannot_enable_native_feedback(self):
        doc = config()
        project = doc['projects'][0]
        project.update(id='1', relationship='connected', source_repository=doc['execution_repository'])
        report = {'analyzed_sha': 'b' * 40, 'target': {'repository': 'owner/runner',
                  'source_repository': 'owner/runner', 'head_sha': 'b' * 40}}
        self.assertFalse(native_feedback_allowed(doc, '1', report))
        project['native_feedback_enabled'] = True
        with self.assertRaisesRegex(ValueError, 'Native feedback must remain disabled'):
            validate(doc)

    def test_connected_read_only_project_disables_github_feedback(self):
        doc = config()
        project = doc['projects'][0]
        project.update(id='1', relationship='connected', source_repository=doc['execution_repository'],
                       native_feedback_enabled=False)
        report = {'analyzed_sha': 'b' * 40, 'target': {'repository': 'owner/runner',
                  'source_repository': 'owner/runner', 'head_sha': 'b' * 40}}
        self.assertFalse(native_feedback_allowed(doc, '1', report))

    def test_native_feedback_policy_must_be_boolean(self):
        doc = config()
        doc['projects'][0]['native_feedback_enabled'] = 'false'
        with self.assertRaisesRegex(ValueError, 'Native feedback must remain disabled'):
            validate(doc)

    def test_fast_analysis_cannot_define_a_reduced_scanner_subset(self):
        doc = config()
        doc['projects'][0]['fast_scanners'] = ['semgrep']
        with self.assertRaisesRegex(ValueError, 'every available enabled scanner'):
            validate(doc)

    def test_rename_preserves_project_namespace(self):
        original = config()
        renamed = copy.deepcopy(original)
        renamed['projects'][0]['source_repository']['full_name'] = 'new/name'
        self.assertEqual(service_config(original, '2', {})['report_release'],
                         service_config(renamed, '2', {})['report_release'])

    def test_private_duplicate_and_relationship_mismatch(self):
        for mutation in ('private', 'duplicate', 'relationship'):
            doc = config()
            if mutation == 'private':
                doc['projects'][0]['source_repository']['private'] = True
            elif mutation == 'duplicate':
                doc['projects'].append(copy.deepcopy(doc['projects'][0]))
            else:
                doc['projects'][0]['relationship'] = 'connected'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate(doc)

    def test_shared_execution_publication_host(self):
        from pathlib import Path

        from scripts.code_analysis.configure_instance import configure
        from scripts.code_analysis.hosted import load
        output = configure(load(Path('config/code-analysis/service.json')), 'source/project',
                           'owner/runner', 'owner/runner', 'main', {'mode': 'portable'})
        self.assertEqual(output['analysis_repository'], output['publishing_repository'])


class AssetTests(unittest.TestCase):
    def test_shards_round_trip_and_integrity(self):
        documents: dict[str, object] = {f'details/{i}.json': {'value': str(i) * 20} for i in range(20)}
        documents['threat-report.md'] = '# Threat report\n'
        manifest, assets = shard(documents, asset_limit=120)
        self.assertGreater(len(assets), 1)
        recovered = {}
        for name, content in assets.items():
            recovered.update(verify_asset(name, content, manifest['assets'][name]))
            with self.assertRaises(ValueError):
                verify_asset(name, content + b'x', manifest['assets'][name])
        self.assertEqual(recovered, documents)
        self.assertEqual((manifest, assets), shard(documents, asset_limit=120))

    def test_ui_loading_boundaries_are_separate_assets(self):
        documents = {
            'project-overview.json': {'schema_version': 'project-overview-v1', 'findings': {'total': 2}},
            'report.json': {'schema_version': 'analysis-report-v1', 'channels': [1, 2]},
            'findings.json': [{'id': 'one'}, {'id': 'two'}],
            'details/0.json': [{'id': 'one'}],
        }
        manifest, assets = shard(documents)
        references = manifest['documents']
        self.assertNotEqual(references['project-overview.json'], references['report.json'])
        self.assertNotEqual(references['project-overview.json'], references['findings.json'])
        self.assertNotEqual(references['report.json'], references['findings.json'])
        for path in ('project-overview.json', 'report.json', 'findings.json'):
            self.assertEqual(set(verify_asset(references[path], assets[references[path]],
                                              manifest['assets'][references[path]])), {path})

    def test_capacity_and_unsafe_paths_fail_before_publication(self):
        for docs, kwargs in [({'../escape.json': {}}, {}), 
 ({'a.json': {}}, {'asset_limit': 1})]:
            with self.assertRaises(ValueError):
                shard(docs, **kwargs)


if __name__ == '__main__':
    unittest.main()
