import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts.code_analysis import maintenance_health as health

NOW = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)


def scheduled_run(identifier, created, *, conclusion="success", status="completed"):
    return {
        "id": identifier,
        "status": status,
        "conclusion": conclusion,
        "created_at": created,
        "updated_at": created,
        "html_url": f"https://github.example/runs/{identifier}",
    }


def candidate(number, ref, created, *, state="open", merged_at=None, checks=()):
    return {
        "number": number,
        "state": state,
        "created_at": created,
        "updated_at": created,
        "merged_at": merged_at,
        "html_url": f"https://github.example/pull/{number}",
        "head": {"ref": ref, "sha": f"{number:040x}"},
        "check_runs": [
            {"name": name, "status": "completed", "conclusion": conclusion}
            for name, conclusion in checks
        ],
    }


class MaintenanceHealthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = health.load_policy(Path("config/code-analysis/maintenance-policy.json"))
        cls.lanes = {row["id"]: row for row in cls.policy["lanes"]}

    def test_daily_and_weekly_expected_times_are_explicit_utc(self):
        daily = health.expected_at_or_before(NOW, self.lanes["scanner-updates"]["schedule"])
        weekly = health.expected_at_or_before(NOW, self.lanes["dependabot-ui"]["schedule"])
        self.assertEqual(daily.isoformat(), "2026-12-01T04:23:00+00:00")
        self.assertEqual(weekly.isoformat(), "2026-11-29T23:17:00+00:00")

    def test_cadence_separates_success_from_freshness_and_delivery(self):
        healthy = health.cadence(self.lanes["scanner-updates"], [
            scheduled_run(2, "2026-12-01T13:15:00Z"),
            scheduled_run(1, "2026-11-30T13:30:00Z"),
        ], NOW)
        self.assertEqual(healthy["status"], "healthy")
        self.assertEqual(healthy["start_delay_hours"], 8.87)
        self.assertEqual(healthy["largest_gap_hours"], 23.75)

        missing = health.cadence(self.lanes["scanner-updates"], [
            scheduled_run(1, "2026-11-30T13:30:00Z"),
        ], NOW)
        self.assertEqual(missing["status"], "missing")
        self.assertTrue(any("expected invocation" in problem for problem in missing["problems"]))

        failed = health.cadence(self.lanes["scanner-updates"], [
            scheduled_run(3, "2026-12-01T13:15:00Z", conclusion="failure"),
        ], NOW)
        self.assertTrue(any("completed/failure" in problem for problem in failed["problems"]))

    def test_candidate_states_preserve_validation_and_adoption_distinctions(self):
        lane = self.lanes["scanner-updates"]
        opened = health.candidate_state(lane, candidate(
            1, "scanner-updates/validated", "2026-12-01T16:00:00Z",
            checks=(("CI", "success"), ("Scanner compatibility", "success")),
        ), NOW)
        self.assertEqual(opened["status"], "candidate_opened")
        self.assertEqual(opened["problems"], [])

        failed = health.candidate_state(lane, candidate(
            2, "scanner-updates/validated", "2026-11-29T12:00:00Z",
            checks=(("CI", "failure"), ("Scanner compatibility", "success")),
        ), NOW)
        self.assertEqual(failed["status"], "validation_failed")
        self.assertEqual(failed["required_checks"]["failed"], ["CI"])
        self.assertTrue(failed["problems"])

        blocked = health.candidate_state(lane, candidate(
            4, "scanner-updates/validated", "2026-12-01T16:00:00Z",
            checks=(("Scanner compatibility", "success"),),
        ), NOW)
        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(blocked["problems"], [])

        merged = health.candidate_state(lane, candidate(
            3, "scanner-updates/validated", "2026-11-30T12:00:00Z", state="closed",
            merged_at="2026-11-30T15:00:00Z",
        ), NOW)
        self.assertEqual(merged["status"], "merged")

    def test_snapshot_keeps_launcher_cadence_and_candidate_outcome_separate(self):
        runs = {
            "scanner-updates": [scheduled_run(1, "2026-12-01T13:15:00Z")],
            "tooling-rollout": [scheduled_run(2, "2026-12-01T13:20:00Z")],
            "dependabot-ui": [scheduled_run(3, "2026-11-29T23:21:00Z")],
        }
        pulls = [candidate(
            96, "scanner-updates/validated", "2026-11-20T12:00:00Z",
            checks=(("CI", "failure"), ("Scanner compatibility", "success")),
        )]
        snapshot = health.evaluate(
            self.policy, runs, pulls, NOW, pending_tooling=False,
            tooling_sha="a" * 40, repository="owner/repo",
        )
        scanner = next(row for row in snapshot["lanes"] if row["id"] == "scanner-updates")
        tooling = next(row for row in snapshot["lanes"] if row["id"] == "tooling-rollout")
        self.assertEqual(scanner["cadence"]["status"], "healthy")
        self.assertEqual(scanner["outcome"]["status"], "validation_failed")
        self.assertEqual(scanner["status"], "needs_attention")
        self.assertEqual(tooling["outcome"]["status"], "adopted")
        self.assertEqual(snapshot["status"], "needs_attention")

    def test_blocked_candidate_is_in_progress_not_fully_healthy_before_triage_slo(self):
        runs = {
            "scanner-updates": [scheduled_run(1, "2026-12-01T13:15:00Z")],
            "tooling-rollout": [scheduled_run(2, "2026-12-01T13:20:00Z")],
            "dependabot-ui": [scheduled_run(3, "2026-11-29T23:21:00Z")],
        }
        pulls = [
            candidate(
                96, "scanner-updates/validated", "2026-12-01T16:00:00Z",
                checks=(("Scanner compatibility", "success"),),
            ),
            candidate(
                270, "dependabot/npm_and_yarn/analysis-ui/main/ui-development",
                "2026-11-29T23:23:20Z",
                checks=(("CI", "success"), ("Scanner compatibility", "success")),
            ),
        ]
        snapshot = health.evaluate(self.policy, runs, pulls, NOW, tooling_sha="a" * 40)
        scanner = next(row for row in snapshot["lanes"] if row["id"] == "scanner-updates")
        self.assertEqual(scanner["outcome"]["status"], "blocked")
        self.assertEqual(scanner["status"], "in_progress")
        self.assertEqual(snapshot["status"], "in_progress")

    def test_native_dependabot_candidate_is_cadence_evidence(self):
        pull = candidate(
            270, "dependabot/npm_and_yarn/analysis-ui/main/ui-development",
            "2026-11-29T23:23:20Z",
            checks=(("CI", "success"), ("Scanner compatibility", "success")),
        )
        previous = candidate(
            260, "dependabot/npm_and_yarn/analysis-ui/main/ui-runtime",
            "2026-11-08T23:23:20Z", state="closed",
        )
        snapshot = health.evaluate(self.policy, {
            "scanner-updates": [scheduled_run(1, "2026-12-01T13:15:00Z")],
            "tooling-rollout": [scheduled_run(2, "2026-12-01T13:20:00Z")],
            "dependabot-ui": [],
        }, [pull, previous], NOW, tooling_sha="a" * 40)
        dependabot = next(row for row in snapshot["lanes"] if row["id"] == "dependabot-ui")
        self.assertEqual(dependabot["cadence"]["status"], "healthy")
        self.assertEqual(dependabot["cadence"]["last_run"]["evidence_kind"], "candidate")
        self.assertEqual(dependabot["outcome"]["status"], "candidate_opened")

    def test_successful_scanner_cycle_without_candidate_is_no_op(self):
        snapshot = health.evaluate(self.policy, {
            "scanner-updates": [scheduled_run(1, "2026-12-01T13:15:00Z")],
            "tooling-rollout": [scheduled_run(2, "2026-12-01T13:20:00Z")],
            "dependabot-ui": [],
        }, [], NOW, tooling_sha="a" * 40)
        scanner = next(row for row in snapshot["lanes"] if row["id"] == "scanner-updates")
        self.assertEqual(scanner["cadence"]["status"], "healthy")
        self.assertEqual(scanner["outcome"]["status"], "no_op")

    def test_historical_closed_candidate_does_not_mask_current_no_op(self):
        old = candidate(
            251, "tooling-rollout/" + "a" * 40, "2026-11-04T07:41:24Z",
            state="closed", merged_at="2026-11-04T07:44:31Z",
        )
        snapshot = health.evaluate(self.policy, {
            "scanner-updates": [scheduled_run(1, "2026-12-01T13:15:00Z")],
            "tooling-rollout": [scheduled_run(2, "2026-12-01T13:20:00Z")],
            "dependabot-ui": [scheduled_run(3, "2026-11-29T23:21:00Z")],
        }, [old], NOW, pending_tooling=False, tooling_sha="a" * 40)
        tooling = next(row for row in snapshot["lanes"] if row["id"] == "tooling-rollout")
        self.assertEqual(tooling["outcome"]["status"], "adopted")

    def test_pending_tooling_without_a_rollout_candidate_is_unhealthy(self):
        runs = {
            "scanner-updates": [scheduled_run(1, "2026-12-01T13:15:00Z")],
            "tooling-rollout": [scheduled_run(2, "2026-12-01T13:20:00Z")],
            "dependabot-ui": [scheduled_run(3, "2026-11-29T23:21:00Z")],
        }
        snapshot = health.evaluate(
            self.policy, runs, [], NOW, pending_tooling=True,
            tooling_sha="a" * 40, repository="owner/repo",
        )
        tooling = next(row for row in snapshot["lanes"] if row["id"] == "tooling-rollout")
        self.assertEqual(tooling["outcome"]["status"], "pending_candidate")
        self.assertEqual(tooling["status"], "needs_attention")

    def test_merged_rollout_becomes_adopted_only_when_the_configured_pin_matches(self):
        promoted = "a" * 40
        rollout = candidate(
            288, "tooling-rollout/" + promoted, "2026-12-01T16:00:00Z",
            state="closed", merged_at="2026-12-01T17:00:00Z",
        )
        runs = {
            "scanner-updates": [scheduled_run(1, "2026-12-01T13:15:00Z")],
            "tooling-rollout": [scheduled_run(2, "2026-12-01T13:20:00Z")],
            "dependabot-ui": [],
        }
        snapshot = health.evaluate(self.policy, runs, [rollout], NOW, tooling_sha=promoted)
        tooling = next(row for row in snapshot["lanes"] if row["id"] == "tooling-rollout")
        self.assertEqual(tooling["outcome"]["candidate_status"], "merged")
        self.assertEqual(tooling["outcome"]["status"], "adopted")

        mismatch = health.evaluate(self.policy, runs, [rollout], NOW, tooling_sha="b" * 40)
        tooling = next(row for row in mismatch["lanes"] if row["id"] == "tooling-rollout")
        self.assertEqual(tooling["outcome"]["status"], "merged")
        self.assertEqual(tooling["status"], "needs_attention")

    def test_alert_reconciliation_uses_one_marker_owned_issue(self):
        snapshot = {"status": "needs_attention", "lanes": [], "generated_at": "2026-12-01T18:00:00Z"}
        with patch.object(health.github, "api", side_effect=[[], {"number": 10}]) as api:
            health.publish_alert(self.policy, snapshot, "owner/repo")
        create_payload = api.call_args_list[1].args[1]
        self.assertIn(health.ALERT_MARKER, create_payload["body"])
        self.assertEqual(create_payload["labels"], ["bug", "dependencies"])

        existing = [{
            "number": 10, "title": self.policy["alert"]["title"], "state": "open",
            "body": health.ALERT_MARKER,
        }]
        with patch.object(health.github, "api", side_effect=[existing, {}]) as api:
            health.publish_alert(self.policy, {"status": "healthy", "lanes": []}, "owner/repo")
        self.assertEqual(api.call_args_list[1].args[1]["state"], "closed")

        unrelated = [{
            "number": 11, "title": self.policy["alert"]["title"], "state": "open",
            "body": "operator-owned issue with a coincidentally matching title",
        }]
        with patch.object(health.github, "api", side_effect=[unrelated, {"number": 12}]) as api:
            health.publish_alert(self.policy, snapshot, "owner/repo")
        self.assertEqual(api.call_args_list[1].args[0], "repos/owner/repo/issues")

    def test_workflow_is_bounded_and_uses_repository_token_only(self):
        workflow = yaml.safe_load(Path(".github/workflows/maintenance-health.yml").read_text(encoding="utf-8"))
        self.assertEqual(workflow["permissions"], {
            "actions": "read", "checks": "read", "contents": "read", "issues": "write",
            "pull-requests": "read",
        })
        serialized = json.dumps(workflow)
        self.assertNotIn("secrets.", serialized)
        self.assertEqual(
            workflow["jobs"]["evaluate"]["steps"][0]["with"]["ref"],
            "refs/heads/main",
        )
        self.assertIn("head_repository.full_name", workflow["jobs"]["evaluate"]["if"])
        self.assertIn("head_branch == github.event.repository.default_branch", workflow["jobs"]["evaluate"]["if"])
        self.assertIn("maintenance_health evaluate", serialized)
        self.assertIn("maintenance_health publish", serialized)
        self.assertNotIn("maintenance_health assert", serialized)
        self.assertIn("maintenance_health publish", serialized)

    def test_updater_fails_closed_without_dependabot_alert_access(self):
        workflow = Path(".github/workflows/13-scanner-updates.yml").read_text(encoding="utf-8")
        self.assertIn("dependabot/alerts?per_page=1", workflow)
        self.assertIn("Dependabot alerts read access", workflow)
        guide = Path("docs/operations/SCANNER-MAINTENANCE.md").read_text(encoding="utf-8")
        self.assertIn("Dependabot alerts read", guide)
        secret_guide = Path("docs/operations/SECRET-MANAGEMENT.md").read_text(encoding="utf-8")
        self.assertIn("Dependabot alerts:", secret_guide)
        manifest = json.loads(Path("config/secret-manifest-v1.json").read_text(encoding="utf-8"))
        updater = next(secret for secret in manifest["secrets"] if secret["name"] == "SCANNER_UPDATE_TOKEN")
        self.assertIn("Dependabot alerts read", updater["required_scope"])
        self.assertIn("Repository-scoped", updater["required_scope"])


if __name__ == "__main__":
    unittest.main()
