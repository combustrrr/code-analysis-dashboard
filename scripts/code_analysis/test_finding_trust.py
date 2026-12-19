import unittest
from datetime import UTC, datetime

from scripts.code_analysis.finding_trust import (
    FindingTrustError,
    apply_review_decision,
    classify_source,
    effective_state,
    evaluation_time,
    gate_eligibility,
    initial_trust,
    transition,
    validate_trust,
)


def context(head_sha="a" * 40):
    return {
        "source_identity": {
            "repository": "owner/repo", "branch_name": "main", "pr_number": None,
            "head_sha": head_sha, "workflow_run_id": 10, "workflow_run_attempt": 1,
        },
        "scanner_identity": {
            "scanner_families": ["Semgrep"], "scanner_versions": ["1.0"],
            "tooling_sha": "b" * 40, "profile_digest": "c" * 64,
        },
        "policy_identity": {"policy_digest": "d" * 64},
    }


def observed(path="src/app.py", evidence_source="DETERMINISTIC"):
    return initial_trust(
        finding_id="sid-v1:" + "1" * 64, repository="owner/repo", path=path,
        evidence_source=evidence_source, scanner_families=["Semgrep"],
        scanner_versions=["1.0"], observation_ids=["obs-v1:" + "2" * 64],
        run={"commit_sha": "a" * 40, "branch": "main", "workflow_run_id": 10,
             "workflow_run_attempt": 1, "tooling_sha": "b" * 40,
             "profile_digest": "c" * 64, "policy_digest": "d" * 64,
             "generated_at": "2026-12-18T00:00:00Z"},
    )


def gate_identity(head_sha="a" * 40):
    return {
        "repository": "owner/repo", "branch_name": "main", "pr_number": None,
        "head_sha": head_sha, "workflow_run_id": 10, "workflow_run_attempt": 1,
        "tooling_sha": "b" * 40, "profile_digest": "c" * 64,
        "policy_digest": "d" * 64,
    }


class FindingTrustTests(unittest.TestCase):
    def test_report_evaluation_time_requires_an_explicit_zoned_timestamp(self):
        self.assertEqual(
            evaluation_time({"report_generation_timestamp": "2026-12-18T00:00:00Z"}),
            datetime(2026, 12, 18, tzinfo=UTC),
        )
        invalid = [
            "", "2026-12-18T00:00:00", "2026-12-18T00:00:00+0000",
            "2026-02-30T00:00:00Z", "2026-01-01T24:00:00Z",
            "Thu, 01 Jan 2026 00:00:00 Z", "2026-01-01 00:00:00Z",
            "20260101T000000Z", "2026-01-01T00:00:00.1234567Z",
        ]
        for value in invalid:
            with self.subTest(value=value), self.assertRaisesRegex(FindingTrustError, "strict RFC 3339"):
                evaluation_time({"generated_at": value})

    def test_classifies_production_test_benchmark_canary_and_generated_sources(self):
        self.assertEqual(classify_source("src/app.py"), "production_source")
        self.assertEqual(classify_source("tests/unit/test_app.py"), "test_source")
        self.assertEqual(classify_source("tests/scanner_benchmark/seeded/bad.py"), "benchmark_fixture")
        self.assertEqual(classify_source("tests/security_canary/token.txt"), "security_canary")
        self.assertEqual(classify_source("src/scanner_benchmark/seeded/runtime.py"), "production_source")
        self.assertEqual(classify_source("src/security_canary/runtime.py"), "production_source")
        self.assertEqual(classify_source("dist/app.js"), "unknown")
        self.assertEqual(classify_source("build/handwritten.py"), "unknown")
        self.assertEqual(classify_source("coverage/runtime.py"), "unknown")
        self.assertEqual(classify_source("node_modules/pkg/index.js"), "generated_source")
        self.assertEqual(classify_source(".next/server/app.js"), "generated_source")
        self.assertEqual(classify_source("src/build/pipeline.py"), "production_source")
        self.assertEqual(classify_source("src/app.spec.ts"), "test_source")
        self.assertEqual(classify_source("src/__mocks__/client.ts"), "test_source")
        self.assertEqual(classify_source("e2e/login.ts"), "test_source")
        self.assertEqual(classify_source("pkg/parser_test.go"), "test_source")
        self.assertEqual(classify_source("pkg/parser_spec.py"), "test_source")
        self.assertEqual(classify_source("pkg/parser_test.d.ts"), "test_source")
        self.assertEqual(classify_source("pkg/parser_spec.rb.erb"), "test_source")
        self.assertEqual(classify_source("src/panel.test.js.snap"), "test_source")
        self.assertEqual(classify_source("src/main/java/FooTest.java"), "test_source")
        self.assertEqual(classify_source("spec/services/account_spec.rb"), "test_source")
        self.assertEqual(classify_source("testdata/malformed.json"), "test_source")
        self.assertEqual(classify_source("app/__snapshots__/panel.snap"), "test_source")
        self.assertEqual(classify_source("app/__fixtures__/report.json"), "test_source")
        self.assertEqual(classify_source("conftest.py"), "test_source")
        self.assertEqual(classify_source("tests.py"), "test_source")
        self.assertEqual(classify_source("Latest.java"), "production_source")
        self.assertEqual(classify_source("Contest.java"), "production_source")
        self.assertEqual(classify_source("server/spec/handler.py"), "production_source")
        self.assertEqual(classify_source("app/e2e/shell.py"), "production_source")
        self.assertEqual(classify_source("src/latest_foo.py"), "production_source")
        self.assertEqual(classify_source("src/contest_x.py"), "production_source")
        self.assertEqual(classify_source("package/tests/test_service.py"), "test_source")
        self.assertEqual(classify_source("src/test/java/Helper.java"), "test_source")
        self.assertEqual(classify_source("vendor/library.js"), "third_party_artifact")
        self.assertEqual(classify_source("src/vendor/library.js"), "third_party_artifact")
        self.assertEqual(classify_source("../outside"), "unknown")
        self.assertEqual(classify_source("."), "unknown")
        self.assertEqual(classify_source("./."), "unknown")

    def test_large_observation_sets_keep_bounded_refs_and_complete_identity(self):
        observation_ids = [f"obs-v1:{index:064x}" for index in range(101)]
        trust = initial_trust(
            finding_id="sid-v1:" + "7" * 64, repository="owner/repo", path="src/app.py",
            evidence_source="DETERMINISTIC", scanner_families=["Semgrep"],
            scanner_versions=["1.0"], observation_ids=observation_ids,
            run={"commit_sha": "a" * 40, "branch": "main", "workflow_run_id": 10,
                 "workflow_run_attempt": 1, "tooling_sha": "b" * 40,
                 "profile_digest": "c" * 64, "policy_digest": "d" * 64,
                 "generated_at": "2026-12-18T00:00:00Z"},
        )
        refs = trust["transition_history"][0]["supporting_evidence_refs"]
        self.assertEqual(len(refs), 100)
        self.assertRegex(refs[-1], r"^observation-set:sha256:[0-9a-f]{64}:count:101$")
        self.assertTrue(trust["gate_candidate"])

    def test_scanner_observation_is_not_automatically_confirmed(self):
        trust = observed()
        self.assertEqual(trust["state"], "observed")
        self.assertTrue(trust["gate_candidate"])
        self.assertEqual(trust["transition_history"][0]["actor"], "system:canonicalizer")

    def test_scanner_agreement_remains_an_observation(self):
        trust = initial_trust(
            finding_id="sid-v1:" + "3" * 64, repository="owner/repo", path="src/app.py",
            evidence_source="DETERMINISTIC", scanner_families=["CodeQL", "Semgrep"],
            scanner_versions=["2.0", "1.0"], observation_ids=["obs:codeql", "obs:semgrep"],
            run={"commit_sha": "a" * 40, "branch": "main", "workflow_run_id": 10,
                 "workflow_run_attempt": 1, "tooling_sha": "b" * 40,
                 "profile_digest": "c" * 64, "policy_digest": "d" * 64,
                 "generated_at": "2026-12-18T00:00:00Z"},
        )
        self.assertEqual(trust["state"], "observed")
        self.assertEqual(trust["transition_history"][0]["scanner_identity"]["scanner_families"],
                         ["CodeQL", "Semgrep"])

    def test_incomplete_provenance_and_extra_fields_fail_closed(self):
        trust = observed()
        invalid = {**trust, "invented_confidence": 1.0}
        with self.assertRaisesRegex(FindingTrustError, "Additional properties"):
            validate_trust(invalid)
        incomplete = initial_trust(
            finding_id="sid-v1:" + "4" * 64, repository="owner/repo", path="src/app.py",
            evidence_source="DETERMINISTIC", scanner_families=["Semgrep"],
            scanner_versions=["1.0"], observation_ids=["obs:1"],
            run={"commit_sha": "a" * 40, "branch": "main", "workflow_run_id": 10,
                 "generated_at": "2026-12-18T00:00:00Z"},
        )
        self.assertFalse(incomplete["gate_candidate"])
        self.assertIn("incomplete_evidence", incomplete["gate_reasons"])

    def test_malformed_producer_identity_becomes_explicit_incomplete_evidence(self):
        base_run = {"commit_sha": "a" * 40, "branch": "main", "workflow_run_id": 10,
                    "workflow_run_attempt": 1, "tooling_sha": "b" * 40,
                    "profile_digest": "c" * 64, "policy_digest": "d" * 64,
                    "generated_at": "2026-12-18T00:00:00Z"}
        cases = [
            ("bad-repository", {**base_run}, ["Semgrep"], "unknown/unknown", 10),
            ("owner/repo", {**base_run, "workflow_run_id": 0}, ["Semgrep"], "owner/repo", None),
            ("owner/repo", {**base_run, "workflow_run_id": "latest"}, ["Semgrep"], "owner/repo", None),
            ("owner/repo", {**base_run}, [], "owner/repo", 10),
        ]
        for repository, run, families, expected_repository, expected_run in cases:
            with self.subTest(repository=repository, run_id=run["workflow_run_id"], families=families):
                trust = initial_trust(
                    finding_id="sid-v1:" + "4" * 64, repository=repository, path="src/app.py",
                    evidence_source="DETERMINISTIC", scanner_families=families,
                    scanner_versions=["1.0"], observation_ids=["obs:1"], run=run,
                )
                self.assertEqual(trust["state"], "observed")
                self.assertFalse(trust["gate_candidate"])
                self.assertIn("incomplete_evidence", trust["gate_reasons"])
                self.assertEqual(trust["current_support"]["source_identity"]["repository"],
                                 expected_repository)
                self.assertEqual(trust["current_support"]["source_identity"]["workflow_run_id"],
                                 expected_run)
                if not families:
                    self.assertEqual(trust["current_support"]["scanner_identity"]["scanner_families"],
                                     ["Unknown"])

    def test_fixture_and_ai_observations_are_not_gate_candidates(self):
        fixture = observed("tests/scanner_fixtures/insecure.py")
        ai = observed(evidence_source="AI_ADVISORY")
        self.assertFalse(fixture["gate_candidate"])
        self.assertIn("non_production_source", fixture["gate_reasons"])
        self.assertFalse(ai["gate_candidate"])
        self.assertIn("ai_advisory", ai["gate_reasons"])

    def test_review_states_require_authorized_actor_and_continuous_history(self):
        with self.assertRaisesRegex(FindingTrustError, "authorized reviewer"):
            transition(observed(), to_state="confirmed", actor="user:1",
                       occurred_at="2026-12-18T01:00:00Z", reason="Reviewed impact",
                       supporting_evidence_refs=["reproduction:1"], **context())
        confirmed = transition(observed(), to_state="confirmed", actor="user:1",
                               occurred_at="2026-12-18T01:00:00Z", reason="Reviewed impact",
                               supporting_evidence_refs=["reproduction:1"],
                               authorized_reviewer=True, authorization_ref="rbac-decision:1",
                               **context())
        self.assertEqual(validate_trust(confirmed)["state"], "confirmed")
        tampered = {**confirmed, "state": "observed"}
        with self.assertRaisesRegex(FindingTrustError, "latest transition"):
            validate_trust(tampered)

    def test_direct_validation_rejects_forged_history_authorization_and_time(self):
        forged = observed()
        forged["state"] = "accepted_risk"
        forged["transition_history"].append({
            **forged["transition_history"][0],
            "from_state": "observed", "to_state": "accepted_risk",
            "actor": "attacker", "occurred_at": "2026-12-18T01:00:00Z",
            "reason": "Forged waiver", "expires_at": None,
        })
        with self.assertRaisesRegex(FindingTrustError, "not allowed"):
            validate_trust(forged)
        confirmed = transition(observed(), to_state="confirmed", actor="user:1",
                               occurred_at="2026-12-18T01:00:00Z", reason="Reviewed impact",
                               supporting_evidence_refs=["reproduction:1"],
                               authorized_reviewer=True, authorization_ref="rbac-decision:1",
                               **context())
        confirmed["transition_history"][-1]["authorization"] = {
            "kind": "system", "evidence_ref": None,
        }
        with self.assertRaisesRegex(FindingTrustError, "reviewer authorization"):
            validate_trust(confirmed)
        bad_time = observed()
        bad_time["transition_history"][0]["occurred_at"] = "not-a-date"
        with self.assertRaisesRegex(FindingTrustError, "timestamp must use strict RFC 3339"):
            validate_trust(bad_time)
        foreign = transition(observed(), to_state="fixed", actor="system:reconciler",
                             occurred_at="2026-12-18T01:00:00Z", reason="Absent from rerun",
                             supporting_evidence_refs=["scan:11"], **context("e" * 40))
        foreign["transition_history"][-1]["source_identity"]["repository"] = "evil/other"
        with self.assertRaisesRegex(FindingTrustError, "cross repository"):
            validate_trust(foreign)
        cross_support = observed()
        cross_support["current_support"]["source_identity"]["repository"] = "evil/other"
        with self.assertRaisesRegex(FindingTrustError, "latest immutable source identity"):
            validate_trust(cross_support)

    def test_direct_validation_rejects_inconsistent_gate_metadata(self):
        inconsistent = observed()
        inconsistent["gate_reasons"] = ["ai_advisory"]
        with self.assertRaisesRegex(FindingTrustError, "gate candidates require"):
            validate_trust(inconsistent)
        incomplete_identity = observed()
        incomplete_identity["transition_history"][-1]["source_identity"]["workflow_run_id"] = None
        with self.assertRaisesRegex(FindingTrustError, "exact scan provenance"):
            validate_trust(incomplete_identity)
        non_numeric_run = observed()
        non_numeric_run["transition_history"][-1]["source_identity"]["workflow_run_id"] = "run-latest"
        with self.assertRaisesRegex(FindingTrustError, "invalid at transition_history"):
            validate_trust(non_numeric_run)
        inconsistent = observed()
        inconsistent["source_classification"] = "test_source"
        with self.assertRaisesRegex(FindingTrustError, "gate candidates require"):
            validate_trust(inconsistent)

    def test_accepted_risk_requires_expiry_and_expires_back_to_prior_state(self):
        confirmed = transition(observed(), to_state="confirmed", actor="user:1",
                               occurred_at="2026-12-18T01:00:00Z", reason="Reviewed impact",
                               supporting_evidence_refs=["reproduction:1"],
                               authorized_reviewer=True, authorization_ref="rbac-decision:1",
                               **context())
        with self.assertRaisesRegex(FindingTrustError, "requires an expiry"):
            transition(confirmed, to_state="accepted_risk", actor="user:2",
                       occurred_at="2026-12-18T02:00:00Z", reason="Temporary exception",
                       supporting_evidence_refs=["waiver:1"], authorized_reviewer=True,
                       authorization_ref="rbac-decision:2", **context())
        waived = transition(confirmed, to_state="accepted_risk", actor="user:2",
                            occurred_at="2026-12-18T02:00:00Z", reason="Temporary exception",
                            expires_at="2026-12-19T02:00:00Z",
                            supporting_evidence_refs=["waiver:1"], authorized_reviewer=True,
                            authorization_ref="rbac-decision:2", **context())
        self.assertEqual(effective_state(waived, now=datetime(2026, 12, 18, 3, tzinfo=UTC)), "accepted_risk")
        self.assertEqual(effective_state(waived, now=datetime(2026, 12, 20, tzinfo=UTC)), "confirmed")

    def test_fixed_observation_reopens_as_regressed_with_continuous_history(self):
        fixed = transition(observed(), to_state="fixed", actor="system:scanner-reconciliation",
                           occurred_at="2026-12-18T01:00:00Z", reason="Absent from exact rerun",
                           supporting_evidence_refs=["scan:11"], **context("e" * 40))
        regressed = transition(fixed, to_state="regressed", actor="system:scanner-reconciliation",
                               occurred_at="2026-12-19T01:00:00Z", reason="Stable identity returned",
                               supporting_evidence_refs=["scan:12"], **context("f" * 40))
        self.assertEqual(regressed["state"], "regressed")
        self.assertEqual([row["to_state"] for row in regressed["transition_history"]],
                         ["observed", "fixed", "regressed"])
        self.assertTrue(regressed["gate_candidate"])
        gate = gate_eligibility({"id": "sid-v1:" + "1" * 64, "file": "src/app.py",
                                 "evidence": regressed}, report_complete=True,
                                exact_source=True, provenance_complete=True, net_new=True,
                                meets_threshold=True, expected_identity=gate_identity("f" * 40))
        self.assertTrue(gate["eligible"])

    def test_fixed_and_regressed_require_later_exact_source_identity(self):
        with self.assertRaisesRegex(FindingTrustError, "later source identity"):
            transition(observed(), to_state="fixed", actor="system:scanner-reconciliation",
                       occurred_at="2026-12-18T01:00:00Z", reason="Absent from rerun",
                       supporting_evidence_refs=["scan:11"], **context())

    def test_ai_observation_stays_non_gateable_after_reproduction(self):
        reproduced = transition(observed(evidence_source="AI_ADVISORY"), to_state="reproduced",
                                actor="system:reproducer", occurred_at="2026-12-18T01:00:00Z",
                                reason="Independent deterministic reproduction",
                                supporting_evidence_refs=["reproduction:1"], **context())
        self.assertFalse(reproduced["gate_candidate"])

    def test_repository_review_decision_is_retained_as_an_authorized_transition(self):
        decision = {
            "stable_id": "sid-v1:" + "1" * 64, "status": "FALSE_POSITIVE",
            "effective_status": "FALSE_POSITIVE", "reviewed_by": "security-lead:7",
            "reviewed_at": "2026-12-17T00:00:00Z", "rationale": "Reviewed unreachable path.",
            "source_sha": "a" * 40, "scope": "Exact stable finding and source revision.",
            "expires_at": "2027-01-01T00:00:00Z",
        }
        reviewed = apply_review_decision(observed(), decision,
                                         applied_at="2026-12-18T00:00:00Z")
        self.assertEqual(reviewed["state"], "false_positive")
        latest = reviewed["transition_history"][-1]
        self.assertEqual(latest["authorization"]["kind"], "authorized_reviewer")
        self.assertRegex(latest["authorization"]["evidence_ref"],
                         r"^triage-registry-v1:[0-9a-f]{64}$")
        self.assertEqual(latest["actor"], "system:triage-projection")
        self.assertIn("security-lead:7", latest["reason"])
        self.assertTrue(reviewed["gate_candidate"])

    def test_future_review_decision_cannot_be_projected(self):
        decision = {
            "stable_id": "sid-v1:" + "1" * 64, "status": "CONFIRMED",
            "effective_status": "CONFIRMED", "reviewed_by": "security-lead:7",
            "reviewed_at": "2027-01-01T00:00:00Z", "rationale": "Future decision.",
            "source_sha": "a" * 40, "scope": "Exact stable finding and source revision.",
            "impact": "Production impact.",
        }
        with self.assertRaisesRegex(FindingTrustError, "later than its application"):
            apply_review_decision(observed(), decision, applied_at="2026-12-18T00:00:00Z")

    def test_legacy_or_other_revision_review_is_not_projected(self):
        legacy = {
            "stable_id": "sid-v1:" + "1" * 64, "status": "FALSE_POSITIVE",
            "effective_status": "FALSE_POSITIVE", "reviewed_by": "security-lead:7",
            "reviewed_at": "2026-12-17T00:00:00Z", "rationale": "Old review.",
        }
        self.assertEqual(apply_review_decision(
            observed(), legacy, applied_at="2026-12-18T00:00:00Z")["state"], "observed")
        other = {**legacy, "source_sha": "f" * 40, "scope": "Other revision."}
        self.assertEqual(apply_review_decision(
            observed(), other, applied_at="2026-12-18T00:00:00Z")["state"], "observed")

    def test_accepted_risk_review_requires_expiry_and_deferred_does_not_infer_state(self):
        base = {
            "stable_id": "sid-v1:" + "1" * 64, "reviewed_by": "security-lead:7",
            "reviewed_at": "2026-12-17T00:00:00Z", "rationale": "Reviewed decision.",
        }
        with self.assertRaisesRegex(FindingTrustError, "requires an expiry"):
            apply_review_decision(observed(), {**base, "status": "ACCEPTED_RISK",
                                               "effective_status": "ACCEPTED_RISK"},
                                  applied_at="2026-12-18T00:00:00Z")
        deferred = apply_review_decision(observed(), {**base, "status": "DEFERRED",
                                                      "effective_status": "DEFERRED"},
                                         applied_at="2026-12-18T00:00:00Z")
        self.assertEqual(deferred["state"], "observed")

    def test_gate_predicate_fails_closed_on_partial_stale_and_fixture_evidence(self):
        row = {"id": "sid-v1:" + "1" * 64, "file": "src/app.py", "evidence": observed()}
        self.assertTrue(gate_eligibility(row, report_complete=True, exact_source=True,
                                         provenance_complete=True, net_new=True,
                                         meets_threshold=True,
                                         expected_identity=gate_identity())["eligible"])
        result = gate_eligibility(row, report_complete=False, exact_source=False,
                                  provenance_complete=False, net_new=True,
                                  meets_threshold=True, expected_identity=gate_identity())
        self.assertFalse(result["eligible"])
        self.assertIn("report_incomplete", result["reasons"])
        fixture = {**row, "evidence": observed("tests/scanner_benchmark/seeded/bad.py")}
        self.assertFalse(gate_eligibility(fixture, report_complete=True, exact_source=True,
                                          provenance_complete=True, net_new=True,
                                          meets_threshold=True,
                                          expected_identity=gate_identity())["eligible"])
        missing_identity = gate_eligibility(
            row, report_complete=True, exact_source=True, provenance_complete=True,
            net_new=True, meets_threshold=True, expected_identity=None,
        )
        self.assertFalse(missing_identity["eligible"])
        self.assertIn("finding_expected_identity_incomplete", missing_identity["reasons"])
        stale = gate_eligibility(
            row, report_complete=True, exact_source=True, provenance_complete=True,
            net_new=True, meets_threshold=True,
            expected_identity={**gate_identity(), "head_sha": "f" * 40},
        )
        self.assertFalse(stale["eligible"])
        self.assertIn("finding_source_identity_mismatch", stale["reasons"])
        provenance_mismatch = gate_eligibility(
            row, report_complete=True, exact_source=True, provenance_complete=True,
            net_new=True, meets_threshold=True,
            expected_identity={**gate_identity(), "profile_digest": "e" * 64,
                               "policy_digest": "f" * 64},
        )
        self.assertFalse(provenance_mismatch["eligible"])
        self.assertIn("finding_profile_identity_mismatch", provenance_mismatch["reasons"])
        self.assertIn("finding_policy_identity_mismatch", provenance_mismatch["reasons"])


if __name__ == "__main__":
    unittest.main()
