import copy
import hashlib
import json
import unittest

from scripts.code_analysis.repository_admission import project_for_intent, validate_admission


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def admission():
    row = {
        'schema_version': 'repository-admission-v1', 'status': 'active',
        'installation_id': 17, 'repository_id': 42, 'repository': 'Acme/outside-registry',
        'repository_private': True, 'default_branch': 'main', 'generation': 1,
        'scope_key': digest([17, 42]), 'tenant_id': 'ghapp-17-42',
    }
    row['digest'] = digest(row)
    return row


class RepositoryAdmissionTests(unittest.TestCase):
    def test_dynamic_project_is_derived_from_verified_admission(self):
        scope = admission()
        intent = {'project_id': '42', 'source_repository_id': 42,
                  'source_repository': 'Acme/outside-registry', 'admission': scope,
                  'analysis_key': {'admission_digest': scope['digest']}}
        document = {'projects': [{'enabled_scanners': ['semgrep'], 'report_budget_bytes': 12}]}
        project = project_for_intent(document, intent)
        self.assertIsNotNone(project)
        assert project is not None
        self.assertEqual(project['id'], '42')
        self.assertEqual(project['source_repository']['full_name'], 'Acme/outside-registry')
        self.assertEqual(project['admission']['scope_key'], scope['scope_key'])

    def test_tuple_and_digest_tampering_are_rejected(self):
        for field, value in [('installation_id', 18), ('repository_id', 43),
                             ('repository', 'Acme/lookalike'), ('tenant_id', 'ghapp-17-43')]:
            with self.subTest(field=field):
                changed = admission()
                changed[field] = value
                with self.assertRaises(ValueError):
                    validate_admission(changed)

    def test_intent_cannot_rebind_verified_scope(self):
        scope = admission()
        base = {'project_id': '42', 'source_repository_id': 42,
                'source_repository': 'Acme/outside-registry', 'admission': scope,
                'analysis_key': {'admission_digest': scope['digest']}}
        document = {'projects': [{'enabled_scanners': []}]}
        for key, value in [('project_id', '43'), ('source_repository_id', 43),
                           ('source_repository', 'Acme/other')]:
            changed = copy.deepcopy(base)
            changed[key] = value
            with self.assertRaises(ValueError):
                project_for_intent(document, changed)


if __name__ == '__main__':
    unittest.main()
