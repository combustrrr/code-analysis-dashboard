"""One-request OpenAI gateway for the protected PR-Agent provider canary."""

from __future__ import annotations

import argparse
import json
import os
import socket
from decimal import Decimal
from http.client import HTTPSConnection, HTTPException
from pathlib import Path
from socketserver import StreamRequestHandler
from collections.abc import Callable

MODEL = "gpt-5.4-mini-2026-03-17"
PROVIDER_OUTPUT_TOKENS = 1024
MAX_INPUT_BYTES = 12_288
MAX_WIRE_BYTES = 65_536
SOCKET_PATH = "pr-agent-provider.sock"
RECEIPT_PATH = "pr-agent-provider-receipt.json"


class BudgetRejected(ValueError):
    """The reviewer submitted an unsupported or over-budget request."""


def bounded_request(request: object) -> dict:
    if not isinstance(request, dict) or request.get("model") != MODEL:
        raise BudgetRejected("unexpected model")
    if any(request.get(field) for field in ("tools", "tool_choice", "functions", "function_call", "stream")):
        raise BudgetRejected("unsupported reviewer request")
    messages = request.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 4:
        raise BudgetRejected("invalid message count")
    forwarded = []
    byte_count = 0
    for row in messages:
        if (not isinstance(row, dict) or row.get("role") not in ("system", "developer", "user")
                or not isinstance(row.get("content"), str)):
            raise BudgetRejected("only text review messages are allowed")
        byte_count += len(row["content"].encode("utf-8"))
        if byte_count > MAX_INPUT_BYTES:
            raise BudgetRejected("input byte limit reached")
        forwarded.append({"role": row["role"], "content": row["content"]})
    limit = request.get("max_completion_tokens", request.get("max_tokens"))
    if type(limit) is not int or limit <= 0:
        raise BudgetRejected("missing reviewer completion limit")
    return {
        "model": MODEL,
        "messages": forwarded,
        "max_completion_tokens": min(limit, PROVIDER_OUTPUT_TOKENS),
        "reasoning_effort": "none",
        "n": 1,
        "stream": False,
        "store": False,
    }


def usage_receipt(response: object) -> dict:
    if not isinstance(response, dict) or response.get("model") != MODEL:
        raise ValueError("unexpected provider model")
    usage = response.get("usage")
    choices = response.get("choices")
    if not isinstance(usage, dict) or not isinstance(choices, list) or len(choices) != 1:
        raise ValueError("provider reply has no verifiable usage or text choice")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    if (not isinstance(message, dict) or not isinstance(message.get("content"), str)
            or message.get("tool_calls") or message.get("function_call")):
        raise ValueError("provider returned an unsupported response")
    input_tokens, output_tokens = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if (type(input_tokens) is not int or input_tokens <= 0 or type(output_tokens) is not int
            or not 0 < output_tokens <= PROVIDER_OUTPUT_TOKENS):
        raise ValueError("provider returned invalid reviewer usage")
    # Apply the published uncached standard rates. Billing records remain authoritative.
    estimated = (Decimal(input_tokens) * Decimal("0.75") + Decimal(output_tokens) * Decimal("4.50")) / 1_000_000
    return {"model": MODEL, "prompt_tokens": input_tokens, "completion_tokens": output_tokens,
            "cost_status": "estimated", "estimated_usd": format(estimated, ".8f")}


def openai_completion(request: dict, credential: str) -> dict:
    """Use the fixed provider endpoint without a redirect or retry handler."""
    connection = HTTPSConnection("api.openai.com", timeout=30)
    try:
        connection.request("POST", "/v1/chat/completions", body=json.dumps(request).encode("utf-8"),
                           headers={"Authorization": "Bearer " + credential, "Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError("provider rejected the review request")
        body = response.read(MAX_WIRE_BYTES + 1)
        if len(body) > MAX_WIRE_BYTES:
            raise ValueError("provider returned an oversized reply")
        document = json.loads(body)
        if not isinstance(document, dict):
            raise ValueError("invalid provider document")
        return document
    finally:
        connection.close()


def bridge_request(payload: dict) -> dict:
    address = socket.AF_UNIX
    message = json.dumps(payload).encode("utf-8") + b"\n"
    if len(message) > MAX_WIRE_BYTES:
        raise BudgetRejected("request framing exceeds its limit")
    with socket.socket(address, socket.SOCK_STREAM) as connection:
        connection.settimeout(40)
        connection.connect(SOCKET_PATH)
        connection.sendall(message)
        with connection.makefile("rb") as stream:
            response = stream.readline(MAX_WIRE_BYTES + 1)
    if len(response) > MAX_WIRE_BYTES or not response.endswith(b"\n"):
        raise ValueError("invalid provider bridge frame")
    document = json.loads(response)
    if not isinstance(document, dict) or "choices" not in document:
        raise ValueError("provider bridge declined the request")
    return document


class Broker:
    def __init__(self, complete: Callable[[dict], dict], *, synthetic: bool = False) -> None:
        self.complete = complete
        self.synthetic = synthetic
        self.forwarded = 0
        self.receipt: dict = {"model": MODEL, "provider_calls": 0, "cost_status": "unavailable"}

    def review(self, raw: bytes) -> dict:
        if self.forwarded:
            raise BudgetRejected("completion budget exhausted")
        if len(raw) > MAX_WIRE_BYTES or not raw.endswith(b"\n"):
            raise BudgetRejected("invalid reviewer request frame")
        request = bounded_request(json.loads(raw))
        self.forwarded = 1
        self.receipt.update(
            provider_calls=self.forwarded,
            forwarded_completion_limit=request["max_completion_tokens"],
            input_bytes=sum(len(message["content"].encode("utf-8")) for message in request["messages"]),
        )
        response = self.complete(request)
        recorded = usage_receipt(response)
        if self.synthetic:
            recorded.pop("estimated_usd")
            recorded["cost_status"] = "synthetic"
        self.receipt.update(recorded)
        return response


def serve(broker: Broker) -> None:
    from socketserver import UnixStreamServer

    class Handler(StreamRequestHandler):
        def handle(self) -> None:
            self.connection.settimeout(5)
            try:
                response = broker.review(self.rfile.readline(MAX_WIRE_BYTES + 1))
                body = json.dumps(response).encode("utf-8") + b"\n"
                if len(body) > MAX_WIRE_BYTES:
                    raise ValueError("outbound reviewer frame exceeds its bound")
            except (ValueError, HTTPException, OSError):
                body = b'{"error":"provider-bridge-rejected"}\n'
            if broker.forwarded:
                with Path(RECEIPT_PATH).open("x", encoding="utf-8") as receipt:
                    json.dump(broker.receipt, receipt)
            self.wfile.write(body)

    # The parent runs in a private workspace and the child can reach only this Unix socket.
    os.umask(0o077)
    with UnixStreamServer(SOCKET_PATH, Handler) as server:
        server.timeout = 45
        server.handle_request()
    Path(SOCKET_PATH).unlink()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture-response", action="store_true")
    mode = parser.parse_args()
    if mode.fixture_response:
        from scripts.code_analysis.pr_agent_canary import REPLY

        def fixture(payload: dict) -> dict:
            if (payload["max_completion_tokens"] != PROVIDER_OUTPUT_TOKENS or payload["store"]
                    or payload["reasoning_effort"] != "none"):
                raise ValueError("provider request was not bounded")
            return {
                "id": "chatcmpl-provider-fixture", "object": "chat.completion", "created": 1,
                "model": MODEL, "choices": [
                    {"index": 0, "message": {"role": "assistant", "content": REPLY}, "finish_reason": "stop"},
                ],
                "usage": {"prompt_tokens": 37, "completion_tokens": 13, "total_tokens": 50},
            }

        broker = Broker(fixture, synthetic=True)
    else:
        credential = os.environ.pop("PR_AGENT_OPENAI_API_KEY", "")
        if not credential:
            print("Missing dedicated PR-Agent provider credential.")
            return 1
        broker = Broker(lambda payload: openai_completion(payload, credential))

    serve(broker)
    return 0 if broker.receipt.get("cost_status") in {"estimated", "synthetic"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
