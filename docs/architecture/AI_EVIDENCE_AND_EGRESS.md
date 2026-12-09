# AI evidence and egress boundary

Status: **Current; consumed by the Phase 2C governed reviewer pilot**

This boundary makes future AI advisory evidence deterministic enough to validate,
identify, quarantine, and display without granting it deterministic scanner authority.
These Python modules do not hold BYOK credentials or enforce cost aggregates. Phase 2B
supplies those controls through the separate Worker
[AI governance control plane](AI_GOVERNANCE_CONTROL_PLANE.md). The Phase 2C
[governed reviewer](../current/GOVERNED_AI_REVIEWER.md) composes both boundaries without
moving raw provider keys into Python, Actions artifacts, reports, or the browser.

## Trust flow

```mermaid
flowchart LR
  evidence[Canonical deterministic evidence] --> context[Exact agent-context-v1]
  context --> dlp[Schema allowlist and deterministic DLP]
  dlp -->|allowed or redacted| adapter[Governed provider broker]
  dlp -->|blocked| blocked[Safe blocked-egress evidence]
  adapter --> response[Untrusted model response]
  response --> gate[ai-finding-v1 validation gate]
  gate -->|valid| identity[Stable SHA-256 AI advisory IDs]
  gate -->|invalid once| retry[One retry with error codes only]
  retry -->|invalid again| quarantine[Value-free quarantine evidence]
  identity --> advisory[AI_ADVISORY lane]
```

## Output contract

Each model-produced finding must match
`config/code-analysis/ai-finding-v1.schema.json` exactly. Unknown fields, missing fields,
invalid enums, invalid locations, duplicate JSON keys, non-JSON numbers, oversized
responses, and invalid line ranges are rejected. A response wrapper is exactly:

```json
{
  "schema_version": "ai-finding-batch-v1",
  "findings": [{
    "rule_id": "agent.example",
    "category": "SECURITY",
    "severity": "HIGH",
    "confidence": 0.9,
    "file_path": "src/example.py",
    "start_line": 10,
    "end_line": 12,
    "title": "Validated advisory title",
    "evidence": "Bounded advisory evidence",
    "remediation": "Review and remediate the validated data flow",
    "provenance": "ai_agent"
  }]
}
```

The production gate permits at most 100 non-empty findings in a 512 KiB response. It
retries once. If both attempts fail, quarantine contains only attempt number, response
size, error code, and structural path; rejected content and provider exception text are
not retained.

An accepted advisory ID is the SHA-256 of the canonical JSON tuple:

```text
(agent_id, rule_id, normalized file_path, normalized code_window, model_id, prompt_hash)
```

The code window is supplied by the trusted caller, not copied from model output. Unicode,
line endings, path separators, and trailing whitespace are normalized. Changing any of
the six identity dimensions changes the fingerprint. AI IDs remain in the advisory lane
and cannot replace or corroborate deterministic SARIF authority.

## Pre-egress contract

`agent-context-v1` is an exact allowlist. The guard checks the serialized byte limit and
schema before inspecting content. It removes `.env` variants and common key/credential
files as whole code windows. It redacts private-key blocks, authorization headers,
cookies, URL credentials, labelled credentials, known token shapes, signed URLs, split
tokens, encoded secrets, high-entropy candidates, email addresses, government IDs, and
phone numbers from code windows, finding labels, and retained logs.

Evidence names only the structural path, detector, and action (`redacted`, `removed`, or
`blocked`). It never includes the detected value. Sensitive canonical identity blocks
the whole payload because identity cannot be safely rewritten. Only an `allowed` or
`redacted` decision can be serialized; there is no original-content fallback.

The same retained-text sanitizer must be applied to future provider transcripts or
output logs. Provider adapters must not log requests, responses, exception bodies, or
detected values.

## Current integration boundary

- `scripts/code_analysis/ai_contracts.py` owns output validation, one retry, quarantine,
  and AI finding identity.
- `scripts/code_analysis/ai_egress.py` owns context validation, DLP, safe evidence, and
  serialization.
- The former loose Flounder and VulnAgent parsers are removed; those proposed tools must
  adopt this boundary before activation.
- CodeRabbit remains separate exact-head GitHub review evidence collected from GitHub,
  not a model response initiated by this service.

No provider credential exists in these modules. `governed_ai.py` performs the ordered
DLP, reserve, broker, validation, and settlement/release flow. The broker is an internal
Worker route; Python receives only untrusted output and value-free usage metadata. Missing
or stale pricing, an inactive reservation, a duplicate attempt, or an unconfigured
provider fails closed before external egress.

## Rollback

Selectively revert ADR-0007, both JSON schemas, both Python guard modules, their tests,
the dependency pin, and the accompanying layout/documentation entries in one reviewed
change. Use `git revert --no-commit <phase-2a-commit>`, then restore
`scripts/code_analysis/normalizer.py` from `<phase-2a-commit>` before committing the
rollback. This preserves removal of the unsafe loose parsers. Because Phase 2A has no
provider or credential migration, rollback has no external secret cleanup. Restoring a
loose AI parser would reopen an unvalidated finding-ingress path and requires a separate
reviewed decision.
