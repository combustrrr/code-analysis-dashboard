import json
import unittest
from unittest.mock import Mock, patch

from scripts.code_analysis.pr_agent_provider import (
    MODEL,
    MAX_INPUT_BYTES,
    PROVIDER_OUTPUT_TOKENS,
    Broker,
    BudgetRejected,
    openai_completion,
)


def request(**items):
    return {
        "model": MODEL,
        "messages": [{"role": "user", "content": "Review this synthetic arithmetic example."}],
        "max_tokens": 4096,
        **items,
    }


def provider_reply():
    return {
        "model": MODEL,
        "choices": [{"message": {"content": "Synthetic reply."}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50},
    }


class ProviderBudgetTests(unittest.TestCase):
    def test_preset_bounds_and_repeat_after_success(self):
        forward = Mock(return_value=provider_reply())
        gate = Broker(forward)
        gate.review(json.dumps(request(proxy_url="https://invalid.example", n=300)).encode() + b"\n")
        wire = forward.call_args.args[0]
        self.assertNotIn("proxy_url", wire)
        self.assertIs(wire["store"], False)
        self.assertEqual(wire["reasoning_effort"], "none")
        self.assertEqual(wire["n"], 1)
        self.assertEqual(wire["max_completion_tokens"], PROVIDER_OUTPUT_TOKENS)
        self.assertEqual(gate.receipt["estimated_usd"], "0.00030000")
        self.assertEqual(gate.receipt["forwarded_completion_limit"], 1024)
        with self.assertRaises(BudgetRejected):
            gate.review(b"{}\n")
        forward.assert_called_once()

    def test_invalid_model_tools_oversize_and_retry_after_transport_failure(self):
        forward = Mock(side_effect=OSError("synthetic network failure"))
        gate = Broker(forward)
        for blocked in (
            request(model="unexpected"),
            request(tools=[{}]),
            request(messages=[{"role": "user", "content": "x" * (MAX_INPUT_BYTES + 1)}]),
        ):
            with self.assertRaises(BudgetRejected):
                gate.review(json.dumps(blocked).encode() + b"\n")
        forward.assert_not_called()
        with self.assertRaises(OSError):
            gate.review(json.dumps(request()).encode() + b"\n")
        with self.assertRaises(BudgetRejected):
            gate.review(json.dumps(request()).encode() + b"\n")
        self.assertEqual(gate.receipt["cost_status"], "unavailable")
        self.assertEqual(gate.receipt["provider_calls"], 1)

    @patch("scripts.code_analysis.pr_agent_provider.HTTPSConnection")
    def test_no_redirect_fallback_and_no_retry(self, connection):
        client = connection.return_value
        client.getresponse.return_value.status = 307
        with self.assertRaisesRegex(ValueError, "provider rejected"):
            openai_completion(request(), "fixture-only")
        connection.assert_called_once_with("api.openai.com", timeout=30)
        self.assertEqual(client.request.call_args.args, ("POST", "/v1/chat/completions"))
        client.request.assert_called_once()
        client.close.assert_called_once()
