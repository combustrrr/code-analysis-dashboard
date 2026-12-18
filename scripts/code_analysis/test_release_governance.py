import json
import tempfile
import unittest
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import Any

from scripts.code_analysis import release_governance as release

SHA = "a" * 40
REPOSITORY = "owner/repository"
TAG = "v1.2.3"


class ReleaseGovernanceTests(unittest.TestCase):
    def _release_fixture(
        self,
        assets: Path,
        tag: str,
        source_sha: str,
        repository: str = REPOSITORY,
        revocations: list[dict[str, str]] | None = None,
    ) -> None:
        assets.mkdir(exist_ok=True)
        source = assets.parent / f"{assets.name}-source.txt"
        source.write_text(f"payload for {tag}", encoding="utf-8")
        for component in release.COMPONENTS:
            rows = [(source, "payload.txt")]
            if component == "scanner-contracts":
                registry = assets.parent / f"{assets.name}-revocations.json"
                registry.write_text(
                    json.dumps(
                        {
                            "schema_version": "1",
                            "revoked_releases": revocations or [],
                        }
                    ),
                    encoding="utf-8",
                )
                rows.append(
                    (registry, "config/supply-chain/revoked-releases.json")
                )
            release._build_archive(
                assets / f"code-analysis-dashboard-{component}-{tag}.tar.gz",
                f"code-analysis-dashboard-{component}-{tag}",
                rows,
                release._metadata(tag, source_sha, repository, component),
                assets / f"stage-{component}",
            )
            (
                assets / f"code-analysis-dashboard-{component}-{tag}.spdx.json"
            ).write_text(json.dumps({"spdxVersion": "SPDX-2.3"}), encoding="utf-8")
        (assets / "release-notes.md").write_text(f"# {tag}\n", encoding="utf-8")
        release.finalize_release(
            tag,
            source_sha,
            repository,
            assets,
            "123",
            "1",
            f"{repository}/.github/workflows/release.yml@refs/tags/{tag}",
        )

    def test_identity_is_strict_stable_semver_and_exact_sha(self):
        self.assertEqual(release.validate_identity(TAG, SHA), "1.2.3")
        for tag in ("1.2.3", "v01.2.3", "v1.2", "v1.2.3-rc.1", "v1.2.3.4"):
            with self.subTest(tag=tag), self.assertRaises(release.ReleaseError):
                release.validate_identity(tag, SHA)
        with self.assertRaises(release.ReleaseError):
            release.validate_identity(TAG, "A" * 40)

    def test_custom_predicate_type_is_query_compatible(self):
        self.assertEqual(
            release.PREDICATE_TYPE,
            "https://github.com/combustrrr/code-analysis-dashboard/attestations/release-manifest/v1",
        )
        self.assertNotIn("#", release.PREDICATE_TYPE)

    def test_changelog_requires_dated_reviewed_category(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CHANGELOG.md"
            path.write_text(
                "# Changelog\n\n## [1.2.3] - 2026-12-01\n\n### Security\n\n- Safe disclosure.\n\n## [1.2.2] - 2026-11-01\n\n### Fixed\n\n- Prior.\n",
                encoding="utf-8",
            )
            notes = release.changelog_notes(TAG, path)
            self.assertIn("Safe disclosure", notes)
            self.assertNotIn("Prior", notes)
            path.write_text(
                "# Changelog\n\n## [1.2.3] - 2026-12-01\n", encoding="utf-8"
            )
            with self.assertRaises(release.ReleaseError):
                release.changelog_notes(TAG, path)

    def test_deterministic_archive_has_normalized_metadata_and_safe_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.txt"
            source.write_text("same bytes\n", encoding="utf-8")
            metadata = b'{"release":{"id":"v1.2.3"}}\n'
            for name in ("one.tar.gz", "two.tar.gz"):
                release._build_archive(
                    root / name,
                    "component-v1.2.3",
                    [(source, "nested/input.txt")],
                    metadata,
                    root / f"stage-{name}",
                )
            self.assertEqual(
                release._sha256(root / "one.tar.gz"),
                release._sha256(root / "two.tar.gz"),
            )
            release.compare_release(
                root / "stage-one.tar.gz", root / "stage-two.tar.gz"
            )

    def test_finalize_and_verify_require_every_archive_sbom_and_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            assets = Path(directory)
            self._release_fixture(assets, TAG, SHA)
            release.verify_release(TAG, SHA, REPOSITORY, assets)
            archive = assets / f"code-analysis-dashboard-ui-{TAG}.tar.gz"
            archive.write_bytes(archive.read_bytes() + b"tampered")
            with self.assertRaisesRegex(release.ReleaseError, "digest mismatch"):
                release.verify_release(TAG, SHA, REPOSITORY, assets)

    def test_corrected_release_exercise_retains_old_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            revoked = root / "revoked"
            corrected = root / "corrected"
            self._release_fixture(revoked, "v1.2.3", "a" * 40)
            self._release_fixture(
                corrected,
                "v1.2.4",
                "b" * 40,
                revocations=[
                    {
                        "release": "v1.2.3",
                        "source_sha": "a" * 40,
                        "revoked_at": "2026-12-01T00:00:00Z",
                        "owner": "maintainer",
                        "reason": "designated correction exercise",
                        "advisory": "https://example.invalid/advisory",
                        "replacement": "v1.2.4",
                    }
                ],
            )
            evidence = release.correction_evidence(
                revoked, corrected, root / "exercise.json"
            )
            self.assertTrue(evidence["historical_provenance_preserved"])
            self.assertIn(
                "release-manifest.json", evidence["revoked"]["retained_assets"]
            )
            self.assertTrue((revoked / "SHA256SUMS").is_file())
            self.assertEqual(
                evidence["revocation_record"]["replacement"], "v1.2.4"
            )
            with self.assertRaisesRegex(release.ReleaseError, "later patch"):
                release.correction_evidence(corrected, revoked)

    def test_policy_rejects_expired_exception_and_missing_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config/supply-chain").mkdir(parents=True)
            (root / ".github").mkdir()
            policy = {
                "vulnerability": {"block_at_or_above": "high", "scopes": ["runtime"]},
                "licenses": {"deny": ["AGPL-3.0-only"]},
                "exceptions": {"maximum_days": 90},
            }
            (root / "config/supply-chain/dependency-policy.json").write_text(
                json.dumps(policy)
            )
            exception = {
                "schema_version": "1",
                "exceptions": [
                    {
                        "id": "temporary",
                        "type": "dependency",
                        "value": "npm/example",
                        "owner": "maintainer",
                        "rationale": "bounded test",
                        "scope": "development",
                        "expires": "2026-11-30",
                    }
                ],
            }
            (root / "config/supply-chain/dependency-exceptions.json").write_text(
                json.dumps(exception)
            )
            (root / ".github/dependency-review-config.yml").write_text("{}")
            (root / "config/supply-chain/osps-baseline.json").write_text("{}")
            (root / "config/supply-chain/revoked-releases.json").write_text(
                json.dumps({"schema_version": "1", "revoked_releases": []})
            )
            with self.assertRaisesRegex(release.ReleaseError, "expired"):
                release.validate_policy(root, today=date(2026, 12, 1))

    def test_checked_in_supply_chain_policy_is_internally_consistent(self):
        release.validate_policy(release.ROOT, today=date(2026, 12, 1))

    def test_policy_accepts_exact_version_license_exception(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config/supply-chain").mkdir(parents=True)
            (root / ".github").mkdir()
            policy = {
                "vulnerability": {"block_at_or_above": "high", "scopes": ["runtime"]},
                "licenses": {"deny": ["GPL-3.0-or-later"]},
                "exceptions": {"maximum_days": 90},
            }
            exception = {
                "schema_version": "1",
                "exceptions": [
                    {
                        "id": "reviewed-copyleft-cli",
                        "type": "dependency_license",
                        "value": "pkg:pypi/example-cli@1.2.3",
                        "owner": "security-maintainers",
                        "rationale": "Isolated CLI, not linked into the application.",
                        "scope": "scanner-installation",
                        "expires": "2027-02-28",
                    }
                ],
            }
            action = {
                "fail-on-severity": "high",
                "fail-on-scopes": ["runtime"],
                "deny-licenses": ["GPL-3.0-or-later"],
                "allow-ghsas": [],
                "allow-dependencies-licenses": ["pkg:pypi/example-cli@1.2.3"],
                "allow-dependencies": [],
                "comment-summary-in-pr": "never",
                "retry-on-snapshot-warnings": True,
                "warn-only": False,
            }
            (root / "config/supply-chain/dependency-policy.json").write_text(
                json.dumps(policy)
            )
            (root / "config/supply-chain/dependency-exceptions.json").write_text(
                json.dumps(exception)
            )
            (root / ".github/dependency-review-config.yml").write_text(
                json.dumps(action)
            )
            (root / "config/supply-chain/osps-baseline.json").write_text(
                json.dumps(
                    {
                        "schema_version": "1",
                        "baseline_version": "2026.08.28",
                        "review_due": "2027-03-01",
                        "controls": [],
                    }
                )
            )
            (root / "config/supply-chain/revoked-releases.json").write_text(
                json.dumps({"schema_version": "1", "revoked_releases": []})
            )

            release.validate_policy(root, today=date(2026, 12, 1))

    def test_workflow_audit_enforces_release_trust_separation(self):
        from scripts.code_analysis.audit_workflows import audit_supply_chain_workflows

        self.assertEqual(audit_supply_chain_workflows(), [])

    def test_threat_report_workflow_guards_reject_each_regression(self):
        from scripts.code_analysis.audit_workflows import audit_report_workflow_guards

        release: dict[str, Any] = {"jobs": {"build": {"steps": [{"uses": "actions/setup-node@sha", "with": {"node-version": "22"}}]}}}
        maintenance: dict[str, Any] = {"jobs": {"evaluate": {"if": (
            "github.event_name != 'workflow_run' || "
            "(github.event.workflow_run.head_repository.full_name == github.repository && "
            "github.event.workflow_run.head_branch == github.event.repository.default_branch)"
        )}}}
        claude_review: dict[str, Any] = {"jobs": {
            "automatic-review": {"if": (
                "github.event_name == 'pull_request' && "
                "github.event.pull_request.head.repo.full_name == github.repository"
            )},
            "comment-response": {"if": (
                "github.event_name == 'issue_comment' && "
                "github.event.issue.pull_request != null && "
                "contains(github.event.comment.body, '@claude') && "
                "contains(fromJSON('[\"OWNER\",\"MEMBER\",\"COLLABORATOR\"]'), "
                "github.event.comment.author_association)"
            )},
        }}
        self.assertEqual(audit_report_workflow_guards(release, maintenance, claude_review), [])

        cache_regression = deepcopy(release)
        cache_regression["jobs"]["build"]["steps"][0]["with"]["cache"] = "npm"
        self.assertTrue(any("mutable package-manager cache" in error for error in
                            audit_report_workflow_guards(cache_regression, maintenance, claude_review)))

        cache_action_regression = deepcopy(release)
        cache_action_regression["jobs"]["publish"] = {
            "steps": [{"uses": "actions/cache@sha"}]
        }
        self.assertTrue(any("mutable package-manager cache" in error for error in
                            audit_report_workflow_guards(cache_action_regression, maintenance, claude_review)))

        cache_restore_regression = deepcopy(release)
        cache_restore_regression["jobs"]["publish"] = {
            "steps": [{"uses": "actions/cache/restore@sha"}]
        }
        self.assertTrue(any("mutable package-manager cache" in error for error in
                            audit_report_workflow_guards(cache_restore_regression, maintenance, claude_review)))

        null_blocks = deepcopy(release)
        null_blocks["jobs"]["build"]["steps"][0]["with"] = None
        null_blocks["jobs"]["publish"] = {"steps": None}
        self.assertEqual(
            audit_report_workflow_guards(null_blocks, maintenance, claude_review),
            [],
        )

        trigger_regression = deepcopy(maintenance)
        trigger_regression["jobs"]["evaluate"]["if"] = "github.event_name == 'workflow_run'"
        self.assertTrue(any("default-branch runs" in error for error in
                            audit_report_workflow_guards(release, trigger_regression, claude_review)))

        trigger_bypass = deepcopy(maintenance)
        trigger_bypass["jobs"]["evaluate"]["if"] += " || true"
        self.assertTrue(any("default-branch runs" in error for error in
                            audit_report_workflow_guards(release, trigger_bypass, claude_review)))

        fork_regression = deepcopy(claude_review)
        fork_regression["jobs"]["automatic-review"]["if"] = "github.event_name == 'pull_request'"
        self.assertTrue(any("reject fork pull requests" in error for error in
                            audit_report_workflow_guards(release, maintenance, fork_regression)))

        fork_prefix_regression = deepcopy(claude_review)
        fork_prefix_regression["jobs"]["automatic-review"]["if"] += "_owner"
        self.assertTrue(any("reject fork pull requests" in error for error in
                            audit_report_workflow_guards(release, maintenance, fork_prefix_regression)))

        comment_regression = deepcopy(claude_review)
        comment_regression["jobs"]["comment-response"]["if"] = "contains(github.event.comment.body, '@claude')"
        self.assertTrue(any("trusted author association" in error for error in
                            audit_report_workflow_guards(release, maintenance, comment_regression)))

        comment_association_regression = deepcopy(claude_review)
        comment_association_regression["jobs"]["comment-response"]["if"] = (
            "github.event.comment.author_association != 'NONE'"
        )
        self.assertTrue(any("trusted author association" in error for error in
                            audit_report_workflow_guards(release, maintenance, comment_association_regression)))


if __name__ == "__main__":
    unittest.main()
