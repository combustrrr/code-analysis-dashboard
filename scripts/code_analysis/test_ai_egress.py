import base64
import json
import unittest

from scripts.code_analysis.ai_egress import (
    REDACTION,
    AIEgressGuard,
    EgressBlockedError,
    EgressDecision,
    sanitize_retained_text,
)


def valid_context() -> dict:
    return {
        "schema_version": "agent-context-v1",
        "request_id": "req-001",
        "repo_id": 1234,
        "repository": "combustrrr/code-analysis-dashboard",
        "branch_name": "feature/phase-2a",
        "pr_number": 410,
        "head_sha": "a" * 40,
        "agent_id": "security-reviewer",
        "task": "finding_review",
        "findings": [{
            "finding_id": "deterministic:123",
            "rule_id": "B101",
            "category": "SECURITY",
            "severity": "HIGH",
            "file_path": "src/handler.py",
            "start_line": 10,
            "end_line": 12,
            "title": "Validate this data flow",
            "evidence_hash": "b" * 64,
        }],
        "code_windows": [{
            "file_path": "src/handler.py",
            "start_line": 8,
            "end_line": 14,
            "content": "def handler(request):\n    return parse(request.body)",
        }],
        "logs": [{"source": "bandit", "message": "B101 at src/handler.py:10"}],
    }


def private_key_fixture(body: str = "fixture-material") -> str:
    """Build an adversarial marker without storing key-shaped repository content."""
    label = "PRIVATE" + " KEY"
    return f"-----BEGIN {label}-----\n{body}\n-----END {label}-----"


class AIEgressGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.guard = AIEgressGuard()

    def test_clean_allowlisted_payload_is_serializable_without_mutation(self):
        context = valid_context()
        decision = self.guard.inspect(context)
        self.assertEqual(decision.status, "allowed")
        self.assertEqual(decision.payload, context)
        self.assertEqual(decision.evidence["blocked_egress_items"], [])
        self.assertEqual(json.loads(self.guard.serialize(decision)), context)

    def test_unknown_top_level_and_nested_fields_are_blocked(self):
        cases = []
        top = valid_context()
        top["provider_options"] = {"unsafe": True}
        cases.append(top)
        nested = valid_context()
        nested["code_windows"][0]["raw_environment"] = "not allowed"
        cases.append(nested)
        for context in cases:
            with self.subTest(keys=context.keys()):
                decision = self.guard.inspect(context)
                self.assertEqual(decision.status, "blocked")
                self.assertIsNone(decision.payload)
                self.assertEqual(decision.evidence["reason"], "context_schema_invalid")
                with self.assertRaisesRegex(EgressBlockedError, "context_schema_invalid"):
                    self.guard.serialize(decision)

    def test_deeply_nested_context_fails_closed(self):
        context = valid_context()
        nested: object = "leaf"
        for _ in range(10_000):
            nested = [nested]
        context["unexpected"] = nested

        decision = self.guard.inspect(context)

        self.assertEqual(decision.status, "blocked")
        self.assertIsNone(decision.payload)
        self.assertEqual(decision.evidence["reason"], "context_not_json")

    def test_env_and_private_key_files_are_removed_whole(self):
        env_secret = "env-" + "A1b2C3d4E5f6G7h8I9j0"
        private_material = private_key_fixture()
        docker_auth = "YWxpY2U6cGFzc3dvcmQ="
        context = valid_context()
        context["code_windows"].extend([
            {"file_path": ".env.production", "start_line": 1, "end_line": 1,
             "content": "API_KEY=" + env_secret},
            {"file_path": "certs/service.pem", "start_line": 1, "end_line": 3,
             "content": private_material},
            {"file_path": ".npmrc", "start_line": 1, "end_line": 1,
             "content": "registry credential material"},
            {"file_path": ".docker/config.json", "start_line": 1, "end_line": 1,
             "content": '{"auth":"' + docker_auth + '"}'},
        ])
        context["logs"][0]["message"] = '{"auth":"' + docker_auth + '"}'
        decision = self.guard.inspect(context)
        serialized = self.guard.serialize(decision).decode("utf-8")
        self.assertEqual(decision.status, "redacted")
        self.assertIsNotNone(decision.payload)
        payload = decision.payload or {}
        self.assertEqual(len(payload["code_windows"]), 1)
        self.assertNotIn(env_secret, serialized)
        self.assertNotIn(private_material, serialized)
        self.assertNotIn(docker_auth, serialized)
        actions = {item["action"] for item in decision.evidence["blocked_egress_items"]}
        self.assertIn("removed", actions)

    def test_adversarial_secrets_and_pii_never_reach_prompt_or_evidence(self):
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        password = "correct-" + "horse-battery-staple-9381"
        high_entropy = "Q7vZ2mK9xP4rT8wN3cL6sH1j"
        email = "owner" + "@example.invalid"
        phone = "+1 (202) 555-0147"
        private_key = private_key_fixture("abc123")
        encoded = base64.b64encode(("api_key=" + token).encode()).decode()
        percent = "Authorization%3A%20Bearer%20" + token
        split = "ghp_" + "' + '" + "A1b2C3d4E5f6G7h8I9j0K1l2"
        context = valid_context()
        context["code_windows"][0]["content"] = "\n".join([
            "token = " + token,
            "password=" + password,
            "opaque=" + high_entropy,
            "contact=" + email,
            "phone=" + phone,
            private_key,
            "encoded=" + encoded,
            "percent=" + percent,
            "split='" + split + "'",
        ])
        context["logs"][0]["message"] = "Authorization: Bearer " + token
        decision = self.guard.inspect(context)
        retained = json.dumps({"payload": decision.payload, "evidence": decision.evidence},
                              sort_keys=True)
        self.assertEqual(decision.status, "redacted")
        self.assertIn(REDACTION, retained)
        for value in (token, password, high_entropy, email, phone, private_key, encoded, percent):
            self.assertNotIn(value, retained)
        detectors = {item["detector"] for item in
                     decision.evidence["blocked_egress_items"]}
        self.assertTrue({"known_token", "labelled_credential", "high_entropy", "email",
                         "phone", "private_key", "encoded_secret", "authorization"}
                        <= detectors)

    def test_quoted_and_over_bound_headers_are_redacted_to_end_of_line(self):
        authorization = "Bearer low-entropy-secret"
        cookie = "session=low-entropy-cookie"
        oversized = "secret" + "x" * 5000
        context = valid_context()
        context["logs"][0]["message"] = "\n".join([
            '{"Authorization": "' + authorization + '"}',
            '{"cookie": "' + cookie + '"}',
            'document.cookie = "' + cookie + '"',
            'SECRET_KEY="abc"',
            'AWS_SECRET_ACCESS_KEY="correct horse battery staple"',
            "password=correct horse battery staple",
            "REDIS_URL=redis://:secret@cache:6379/0",
            'DB_CREDENTIALS="alice:secret"',
            "x://user:secret@cache",
            "password: |\n  correct horse battery staple",
            "Authorization:" + " " * 100 + "short-secret",
        ])
        context["code_windows"][0]["content"] = "Authorization: " + oversized

        decision = self.guard.inspect(context)
        retained = json.dumps(decision.payload)

        self.assertEqual(decision.status, "redacted")
        self.assertNotIn(authorization, retained)
        self.assertNotIn(cookie, retained)
        self.assertNotIn("abc", retained)
        self.assertNotIn("correct horse battery staple", retained)
        self.assertNotIn("redis://:secret@", retained)
        self.assertNotIn("alice:secret", retained)
        self.assertNotIn("user:secret@", retained)
        self.assertNotIn(oversized, retained)
        detectors = {item["detector"] for item in
                     decision.evidence["blocked_egress_items"]}
        self.assertTrue({"authorization", "cookie"} <= detectors)

    def test_sensitive_canonical_identity_blocks_instead_of_mutating(self):
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        context = valid_context()
        context["branch_name"] = "feature/" + token
        decision = self.guard.inspect(context)
        self.assertEqual(decision.status, "blocked")
        self.assertIsNone(decision.payload)
        self.assertNotIn(token, json.dumps(decision.evidence))
        self.assertEqual(decision.evidence["reason"], "sensitive_identity")

    def test_sensitive_finding_identity_and_invalid_line_range_block(self):
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        sensitive = valid_context()
        sensitive["findings"][0]["finding_id"] = "finding-" + token
        decision = self.guard.inspect(sensitive)
        self.assertEqual(decision.status, "blocked")
        self.assertNotIn(token, json.dumps(decision.evidence))
        invalid_range = valid_context()
        invalid_range["code_windows"][0]["end_line"] = 1
        decision = self.guard.inspect(invalid_range)
        self.assertEqual(decision.status, "blocked")
        self.assertEqual(decision.evidence["reason"], "context_semantic_invalid")

    def test_output_and_log_retention_use_the_same_zero_leakage_sanitizer(self):
        token = "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        output = "model echoed token=" + token + " to admin@example.invalid"
        sanitized = sanitize_retained_text(output)
        self.assertNotIn(token, sanitized.text)
        self.assertNotIn("admin@example.invalid", sanitized.text)
        self.assertIn("known_token", sanitized.detectors)
        self.assertIn("email", sanitized.detectors)

    def test_quoted_passphrases_and_alphabetic_high_entropy_values_are_fully_redacted(self):
        passphrase = "correct horse battery staple"
        alphabetic_secret = "AbCdEfGhIjKlMnOpQrStUvWxYz"
        retained = sanitize_retained_text(
            f'password="{passphrase}"\nopaque={alphabetic_secret}'
        )
        self.assertNotIn(passphrase, retained.text)
        self.assertNotIn("horse battery staple", retained.text)
        self.assertNotIn(alphabetic_secret, retained.text)
        self.assertIn("labelled_credential", retained.detectors)
        self.assertIn("high_entropy", retained.detectors)

    def test_unlabelled_lowercase_alphanumeric_high_entropy_value_is_redacted(self):
        candidate = "k7m2q9v4x8p3r6t1w5z0n4c8"
        retained = sanitize_retained_text(f"opaque {candidate}")

        self.assertNotIn(candidate, retained.text)
        self.assertIn("high_entropy", retained.detectors)

    def test_unterminated_quoted_credential_is_redacted_to_end_of_line(self):
        passphrase = "correct horse battery staple"
        retained = sanitize_retained_text(
            f'password="{passphrase}\nnext_setting=true'
        )
        self.assertNotIn(passphrase, retained.text)
        self.assertNotIn("horse battery staple", retained.text)
        self.assertIn("next_setting=true", retained.text)
        self.assertIn("labelled_credential", retained.detectors)

    def test_triple_quoted_credentials_are_consumed_through_the_full_delimiter(self):
        passphrase = "correct horse battery staple"
        for value in (
            f'password="""{passphrase}"""\nnext_setting=true',
            f"password='''first line\n{passphrase}\nlast line'''\nnext_setting=true",
            f'password="""{passphrase}',
        ):
            with self.subTest(value=value[:20]):
                retained = sanitize_retained_text(value)
                self.assertNotIn(passphrase, retained.text)
                self.assertNotIn("horse battery staple", retained.text)
                self.assertIn("labelled_credential", retained.detectors)

    def test_concatenated_quoted_credential_fragments_are_not_retained(self):
        retained = sanitize_retained_text(
            'password="correct horse" + " battery staple"\nnext_setting=true'
        )

        self.assertNotIn("correct horse", retained.text)
        self.assertNotIn("battery staple", retained.text)
        self.assertIn("next_setting=true", retained.text)

    def test_multiline_credential_forms_fail_closed_through_the_field(self):
        passphrase = "correct horse battery staple"
        cases = (
            f"password=\n  {passphrase}",
            f"password=<<EOF\n{passphrase}\nEOF",
            f"password={{\n  value: {passphrase}\n}}",
            f"password=first-part\\\n{passphrase}",
        )
        for value in cases:
            with self.subTest(value=value[:20]):
                retained = sanitize_retained_text(value)
                self.assertNotIn(passphrase, retained.text)
                self.assertNotIn("horse battery staple", retained.text)
                self.assertIn("labelled_credential", retained.detectors)

    def test_compound_and_quoted_credential_labels_are_redacted(self):
        passphrase = "correct horse battery staple"
        retained = sanitize_retained_text(
            f'DB_PASSWORD="{passphrase}"\n"service_auth_token": "{passphrase}"\n'
            f'backup-passphrase="{passphrase}"\nclientSecret="{passphrase}"\n'
            f'APIKey="{passphrase}"\nAWSSecretAccessKey="{passphrase}"\n'
            f'passPhrase="{passphrase}"\nCLIENTSECRET="{passphrase}"\n'
            f'"client.secret": "{passphrase}"'
        )
        self.assertNotIn(passphrase, retained.text)
        self.assertNotIn("horse battery staple", retained.text)
        self.assertEqual(retained.text.count(REDACTION), 9)
        self.assertIn("labelled_credential", retained.detectors)

    def test_master_key_label_variants_are_redacted(self):
        passphrase = "correct horse battery staple"
        retained = sanitize_retained_text(
            f'MASTER_KEY="{passphrase}"\nmasterKey="{passphrase}"\n'
            f'MASTERKEY="{passphrase}"'
        )

        self.assertNotIn(passphrase, retained.text)
        self.assertEqual(retained.text.count(REDACTION), 3)
        self.assertIn("labelled_credential", retained.detectors)

    def test_security_key_label_families_are_redacted(self):
        passphrase = "correct horse battery staple"
        labels = (
            "ROOT_KEY", "sessionKey", "auth_key", "clientKey", "provider_key",
            "webhookKey", "HMAC_KEY", "jwtKey", "SSH_KEY", "tlsKey",
        )
        retained = sanitize_retained_text("\n".join(
            f'{label}="{passphrase}"' for label in labels
        ))

        self.assertNotIn(passphrase, retained.text)
        self.assertEqual(retained.text.count(REDACTION), len(labels))

    def test_application_and_unknown_compound_keys_fail_closed_but_structural_keys_remain(self):
        passphrase = "correct horse battery staple"
        sensitive = ("APP_KEY", "applicationKey", "service_key", "vendorKey")
        structural = ("cache_key", "primary_key", "sortKey", "partition_key")
        retained = sanitize_retained_text("\n".join((
            *(f'{label}="{passphrase}"' for label in sensitive),
            *(f'{label}="ordinary identifier"' for label in structural),
        )))

        self.assertNotIn(passphrase, retained.text)
        self.assertEqual(retained.text.count(REDACTION), len(sensitive))
        for label in structural:
            self.assertIn(label, retained.text)

    def test_credential_pairs_are_detected_before_label_suffixes(self):
        passphrase = "correct horse battery staple"
        labels = ("SECRET_KEY_BASE", "API_KEY_VALUE", "CLIENT_SECRET_VALUE")
        retained = sanitize_retained_text("\n".join(
            f'{label}="{passphrase}"' for label in labels
        ))

        self.assertNotIn(passphrase, retained.text)
        self.assertEqual(retained.text.count(REDACTION), len(labels))

    def test_nested_percent_encoding_is_bounded_and_fails_closed(self):
        nested = "%" + "25" * 500
        context = valid_context()
        context["code_windows"][0]["content"] = nested
        decision = self.guard.inspect(context)
        self.assertEqual(decision.status, "redacted")
        payload = decision.payload or {}
        retained = payload["code_windows"][0]["content"]
        self.assertNotIn(nested, retained)
        self.assertIn(REDACTION, retained)

    def test_truncated_private_key_block_is_redacted_to_end_of_text(self):
        label = "PRIVATE" + " KEY"
        truncated = f"prefix -----BEGIN {label}-----\nfixture-material-without-an-end-marker"
        retained = sanitize_retained_text(truncated)
        self.assertEqual(retained.text, "prefix [REDACTED]")
        self.assertIn("private_key", retained.detectors)

    def test_oversized_context_and_retained_text_fail_closed(self):
        guard = AIEgressGuard(max_context_bytes=32)
        decision = guard.inspect(valid_context())
        self.assertEqual(decision.status, "blocked")
        self.assertEqual(decision.evidence["reason"], "context_too_large")
        with self.assertRaisesRegex(EgressBlockedError, "retained_text_too_large"):
            sanitize_retained_text("x" * 20, max_bytes=8)
        with self.assertRaisesRegex(EgressBlockedError, "retained_text_invalid_unicode"):
            sanitize_retained_text("\ud800")
        context = valid_context()
        context["code_windows"][0]["content"] = "😀" * 16_385
        decision = self.guard.inspect(context)
        self.assertEqual(decision.status, "blocked")
        self.assertEqual(decision.evidence["reason"], "retained_text_too_large")
        self.assertIsNone(decision.payload)

    def test_serialization_revalidates_mutated_or_constructed_payloads(self):
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        decision = self.guard.inspect(valid_context())
        payload = decision.payload or {}
        payload["code_windows"][0]["content"] = "token=" + token
        serialized = self.guard.serialize(decision).decode("utf-8")
        self.assertNotIn(token, serialized)
        self.assertIn(REDACTION, serialized)

        forged_payload = valid_context()
        forged_payload["provider_options"] = {"unsafe": True}
        forged = EgressDecision("allowed", forged_payload, {})
        with self.assertRaisesRegex(EgressBlockedError, "context_schema_invalid"):
            self.guard.serialize(forged)

    def test_redaction_that_expands_a_bounded_field_fails_closed(self):
        context = valid_context()
        context["findings"][0]["title"] = "x" * 489 + " password=a"
        self.assertEqual(len(context["findings"][0]["title"]), 500)

        decision = self.guard.inspect(context)

        self.assertEqual(decision.status, "blocked")
        self.assertEqual(decision.evidence["reason"], "context_schema_invalid")
        self.assertIsNone(decision.payload)
        with self.assertRaisesRegex(EgressBlockedError, "context_schema_invalid"):
            self.guard.serialize(decision)


if __name__ == "__main__":
    unittest.main()
