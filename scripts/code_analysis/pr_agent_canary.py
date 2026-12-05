"""Drive native PR-Agent against a bounded, synthetic loopback provider."""

import argparse
import hashlib
from http.client import HTTPConnection
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import subprocess
import tempfile
import sys
from threading import Thread
from scripts.code_analysis.network_access import open_url
from scripts.code_analysis.pr_agent_provider import MODEL as PROVIDER_MODEL, bridge_request

MODEL = "gpt-4.1-mini-2025-04-14"
# PR-Agent 0.51.0 applies this floor even when the setting is smaller.
OUTPUT_TOKEN_LIMIT = 4096
DIFF = """diff --git a/arithmetic.py b/arithmetic.py
--- a/arithmetic.py
+++ b/arithmetic.py
@@ -1,2 +1,2 @@
 def add(left, right):
-    return left + right
+    return left - right
"""
REPLY = """review:
  estimated_effort_to_review_[1-5]: 1
  risk_level: low
  merge_recommendation: no_concerns_found
  relevant_tests: No tests were changed.
  key_issues_to_review:
    - relevant_file: arithmetic.py
      issue_header: Incorrect arithmetic
      issue_content: This change subtracts the two inputs.
      start_line: 2
      end_line: 2
      existing_code: return left - right
      improved_code: return left + right
      confidence: 10
  security_concerns: "No"
"""
RUNTIME = r"""
import runpy
import sys
port = int(sys.argv[1])
def network(event, args):
    if event == "socket.connect" and args[1] != ("127.0.0.1", port):
        raise PermissionError("Only the mock provider is available")
    if event == "socket.getaddrinfo" and args[0] not in ("127.0.0.1", b"127.0.0.1"):
        raise PermissionError("Canary external name lookup denied")
sys.addaudithook(network)
sys.argv = ["pr_agent.cli", "--diff-file", "input.diff", "--json-output", "native.json", "review"]
runpy.run_module("pr_agent.cli", run_name="__main__")
"""
class ReviewEndpoint(BaseHTTPRequestHandler):
    local_bearer: str
    model = MODEL
    use_broker = False
    requests = 0
    over_budget = 0
    rejected: list[dict] = []

    def log_message(self, format: str, *args: object) -> None:
        pass

    def do_POST(self) -> None:
        size = int(self.headers.get("Content-Length", "0"))
        envelope = {
            "endpoint_matches": self.path == "/v1/chat/completions",
            "mock_authorization_matches": self.headers.get("Authorization") == "Bearer " + self.local_bearer,
            "request_bytes": size,
        }
        if (not envelope["endpoint_matches"] or not envelope["mock_authorization_matches"]
                or not 0 < size <= 65_536):
            self.rejected.append(envelope)
            self.send_error(403)
            return
        if self.requests:
            type(self).over_budget += 1
            self.send_error(429, "Completion budget exhausted")
            return
        request = json.loads(self.rfile.read(size))
        tokens = request.get("max_tokens", request.get("max_completion_tokens"))
        messages = request.get("messages")
        checks = {
            "model_matches": request.get("model") == self.model,
            "output_token_limit": tokens if type(tokens) is int else None,
            "tools_present": bool(request.get("tools") or request.get("functions")),
            "streaming": bool(request.get("stream")),
            "fixture_present": isinstance(messages, list) and "return left - right" in json.dumps(messages),
        }
        if (not checks["model_matches"] or tokens != OUTPUT_TOKEN_LIMIT or checks["tools_present"]
                or checks["streaming"] or not checks["fixture_present"]):
            self.rejected.append({**envelope, **checks})
            self.send_error(403)
            return
        type(self).requests += 1
        response = {
            "id": "chatcmpl-keyless-canary",
            "object": "chat.completion",
            "created": 1,
            "model": MODEL,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": REPLY}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 37, "completion_tokens": 13, "total_tokens": 50},
        }
        if self.use_broker:
            try:
                response = bridge_request(request)
            except (OSError, ValueError):
                self.send_error(502, "Provider bridge declined the request")
                return
        body = json.dumps(response).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def prepare_cache() -> None:
    cache = Path("pr-agent-tokenizer")
    cache.mkdir()
    for name, digest in (
        ("o200k_base", "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"),
        ("cl100k_base", "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"),
    ):
        url = f"https://openaipublic.blob.core.windows.net/encodings/{name}.tiktoken"
        with open_url(url, allowed_hosts={"openaipublic.blob.core.windows.net"}, timeout=25) as response:
            content = response.read(4_000_001)
        if len(content) > 4_000_000 or hashlib.sha256(content).hexdigest() != digest:
            raise ValueError("Pinned tokenizer checksum or size failure")
        cache_key = hashlib.sha1(url.encode(), usedforsecurity=False).hexdigest()
        with (cache / cache_key).open("xb") as destination:
            destination.write(content)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--broker", action="store_true")
    options = parser.parse_args()
    if options.prepare:
        prepare_cache()
        return 0
    cache_path = Path("pr-agent-tokenizer").resolve(strict=True)
    ReviewEndpoint.local_bearer = secrets.token_urlsafe(24)
    ReviewEndpoint.use_broker = options.broker
    if options.broker:
        ReviewEndpoint.model = PROVIDER_MODEL
    allowed_env = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMSPEC", "SYSTEMDRIVE"}
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed_env}
    with tempfile.TemporaryDirectory(prefix="pr-agent-canary-") as directory:
        work = Path(directory)
        (work / "input.diff").write_text(DIFF, encoding="utf-8")
        with HTTPServer(("127.0.0.1", 0), ReviewEndpoint) as server:
            service = Thread(target=server.serve_forever, daemon=True)
            service.start()
            try:
                port = server.server_address[1]
                env.update({
                    "HOME": str(work), "USERPROFILE": str(work),
                    "TIKTOKEN_CACHE_DIR": str(cache_path),
                    "LITELLM_LOCAL_MODEL_COST_MAP": "True",
                    "OPENAI__KEY": ReviewEndpoint.local_bearer,
                    "OPENAI__API_BASE": f"http://127.0.0.1:{port}/v1",
                    "CONFIG__MODEL": ReviewEndpoint.model,
                    "CONFIG__FALLBACK_MODELS": "@json []",
                    "CONFIG__MAX_MODEL_TOKENS": "8192",
                    "CONFIG__MAX_OUTPUT_TOKENS": str(OUTPUT_TOKEN_LIMIT),
                    "CONFIG__NUM_RETRIES": "0",
                    "CONFIG__AI_TIMEOUT": "20",
                    "CONFIG__RETRY_SAME_MODEL_ON_TIMEOUT": "false",
                    "CONFIG__USE_REPO_SETTINGS_FILE": "false",
                    "CONFIG__USE_GLOBAL_SETTINGS_FILE": "false",
                    "CONFIG__REPO_CONTEXT_FILES": "@json []",
                    "CONFIG__OUTPUT_RUN_COST": "false",
                    "PUSH_OUTPUTS__ENABLE": "false",
                    "PR_REVIEWER__REQUIRE_FAILURE_MODES": "false",
                    "PR_REVIEWER__REQUIRE_ARTIFACT_FINDINGS": "false",
                    "PR_REVIEWER__REQUIRE_PRIORITY_FILES": "false",
                    "PR_REVIEWER__REQUIRE_CAN_BE_SPLIT_REVIEW": "false",
                    "PR_REVIEWER__REQUIRE_ESTIMATE_CONTRIBUTION_TIME_COST": "false",
                    "PR_REVIEWER__REQUIRE_TODO_SCAN": "false",
                })
                result = subprocess.run([sys.executable, "-I", "-c", RUNTIME, str(port)],
                                        cwd=work, env=env, capture_output=True, text=True,
                                        encoding="utf-8", errors="replace", timeout=90)
                if not result.returncode and ReviewEndpoint.requests == 1 and not ReviewEndpoint.over_budget:
                    replay = HTTPConnection("127.0.0.1", port, timeout=5)
                    try:
                        replay.request("POST", "/v1/chat/completions", body=b"{}",
                                       headers={"Authorization": "Bearer " + ReviewEndpoint.local_bearer})
                        if replay.getresponse().status != 429 or ReviewEndpoint.over_budget != 1:
                            raise ValueError("PR-Agent canary accepted a request over its one-call budget")
                    finally:
                        replay.close()
            finally:
                server.shutdown()
                service.join()
        native = work / "native.json"
        if (result.returncode or ReviewEndpoint.requests != 1 or ReviewEndpoint.over_budget != 1
                or ReviewEndpoint.rejected or not native.is_file()):
            # The isolated process receives a constant fixture and a fake credential.
            print(
                f"PR-Agent canary failed (exit {result.returncode}, "
                f"accepted calls {ReviewEndpoint.requests}, rejected calls {len(ReviewEndpoint.rejected)}).",
                file=sys.stderr,
            )
            if ReviewEndpoint.rejected:
                print(json.dumps(ReviewEndpoint.rejected[:4]), file=sys.stderr)
            if result.stderr:
                print(result.stderr[-3000:].replace(ReviewEndpoint.local_bearer, "[mock credential]"), file=sys.stderr)
            return 1
        if native.stat().st_size > 100_000:
            raise ValueError("PR-Agent native canary output exceeds its limit")
        evidence = json.loads(native.read_text(encoding="utf-8"))
        findings = evidence["review"]["key_issues_to_review"]
        usage = evidence["usage"]
        expected_usage = {"prompt_tokens": 37, "completion_tokens": 13, "total_tokens": 50}
        if options.broker:
            verified = bool(findings) and bool(usage)
            advisory_paths = [
                {"file": "arithmetic.py", "start_line": 2} for finding in findings
                if finding.get("relevant_file", "").strip() == "arithmetic.py" and finding.get("start_line") == 2
            ]
            verified = verified and bool(advisory_paths)
        else:
            advisory_paths = [{"file": "arithmetic.py", "start_line": 2}]
            verified = (len(findings) == 1 and findings[0]["relevant_file"].strip() == "arithmetic.py"
                        and findings[0]["start_line"] == 2 and usage == expected_usage)
        if not verified:
            raise ValueError("PR-Agent did not preserve the seeded advisory and synthetic usage")
        summary = {
            "tool": "PR-Agent", "scanner_version": "0.51.0",
            "mode": "synthetic-provider-bridge-canary" if options.broker else "synthetic-loopback-canary",
            "model": ReviewEndpoint.model, "provider_calls": ReviewEndpoint.requests,
            "reviewer_output_token_limit": OUTPUT_TOKEN_LIMIT,
            "fixture_sha256": hashlib.sha256(DIFF.encode("utf-8")).hexdigest(),
            "usage": usage, "billed_cost": None, "over_budget_probe_rejected": True,
            "advisories": advisory_paths,
        }
        with Path("pr-agent-canary.json").open("x", encoding="utf-8") as result_file:
            result_file.write(json.dumps(summary, indent=2) + "\n")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
