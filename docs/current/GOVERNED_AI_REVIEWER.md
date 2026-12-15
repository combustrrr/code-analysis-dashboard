# Governed AI reviewer pilot

Status: **Current implementation; live external provider disabled by default**

Issues: [#130](https://github.com/combustrrr/code-analysis-dashboard/issues/130),
[#161](https://github.com/combustrrr/code-analysis-dashboard/issues/161)

`ext-governed-ai-reviewer` is one read-only advisory channel. It proves the complete
Phase 2A/2B enforcement path without treating model output as deterministic evidence.

It is also the only currently executable governed-AI channel. The Wave B1 review of
Aider, Continue CLI, Gemini CLI, and Goose found no safe credentialless integration
that also proves an immutable no-tool/no-shell boundary. Those four remain fail-closed
portfolio entries; see [the candidate review](WAVE_B1_GOVERNED_AI_CANDIDATE_REVIEW.md).

## Execution order

1. The isolated vendor adapter builds at most 64 KiB of exact `agent-context-v1` context
   from immutable v6 identity and bounded repository-profile/source evidence.
2. `ai_egress.py` validates the allowlist and removes or redacts secrets and PII. Blocked
   context never reaches a provider.
3. The adapter atomically reserves enough prompt/completion capacity for at most two
   attempts through the tenant `AiGovernanceStore`.
4. The Worker broker verifies reservation, repository, branch, PR, scanner, model, and
   attempt scope. CI uses a deterministic fixture. Optional BYOK mode decrypts only the
   exact `governed-ai-reviewer` slot inside the Worker and calls one reviewed HTTPS
   endpoint with redirects disabled.
5. `ai_contracts.py` accepts exact `ai-finding-v1`, retries once with structural error
   codes only, or creates value-free quarantine evidence.
6. Billable usage is settled even when malformed output is quarantined. A failure before
   billable usage releases the reservation.

## Report and UI contract

Accepted findings have `provenance: ai_agent`, retain the six-field Phase 2A fingerprint
as their report ID, and appear only in the `AI_ADVISORY` lane. They never merge into or
masquerade as deterministic SARIF findings. Issue detail labels them **AI advisory** and
shows sanitized evidence, remediation, confidence, agent, and model.

Coverage exposes a value-free `ai-execution-telemetry-v1` record:

- execution: `succeeded`, `redacted`, `quarantined`, or `budget_denied`;
- DLP, budget, provider, and finding state;
- model and pricing revision;
- prompt/completion token counts and estimated/actual USD; and
- retry, redaction, denial, and release state.

Prompts, code windows, raw responses, rejected values, raw provider keys, masked key
identifiers, and authorization headers are not report metadata.

## Provider modes

- No checked-in production provider mode is enabled. The channel reports a classified
  unavailable state rather than making an ungoverned call.
- Tests set `AI_REVIEWER_PROVIDER_MODE=fixture`; this mode is deterministic and requires
  no key.
- Local/reviewed BYOK verification sets `AI_REVIEWER_PROVIDER_MODE=byok`, one fixed
  `AI_REVIEWER_PROVIDER_URL`, and an exact comma-separated
  `AI_REVIEWER_PROVIDER_HOSTS` allowlist. Maintainers select the model with the
  non-secret `AI_REVIEWER_MODEL_ID` repository variable; source content cannot choose
  it. The default remains `fixture/read-only-reviewer-v1`, so enabling BYOK without an
  explicit reviewed live model fails at the provider boundary rather than silently
  changing execution.
- The first reviewed live entry is `gpt-6-luna`, priced at $0.10 per million input
  tokens and $0.50 per million output tokens as reviewed from the official model page
  on 2026-12-09. The versioned price table expires on 2027-03-01 and fails closed after
  that point; operators must review current pricing and publish a new revision first.
- Every selected model must have a non-stale `model-pricing-v1` entry and an active
  per-scanner vault slot. Provider 5xx, timeout, oversized response, invalid JSON, and
  missing usage are usage-uncertain: the caller settles the full reserved attempt rather
  than refunding a potentially billable request.

## Failure and recovery

| Failure | Visible result | Recovery |
|---|---|---|
| DLP blocks before reservation | `redacted`; provider not called | Remove sensitive input or narrow context |
| DLP blocks after reservation | `redacted`; reservation released | Investigate context mutation/policy drift |
| Cost/token cap or stale price | `budget_denied`; provider not called | Correct policy/price or wait for the period reset |
| Provider unavailable before usage | `quarantined`; reservation released | Correct reviewed endpoint/key and launch a new request |
| Invalid output twice | `quarantined`; actual usage settled | Fix provider/prompt contract; rejected content is unavailable by design |
| Settlement exceeds reservation | `quarantined`; fail closed | Stop the channel and inspect estimator/provider usage evidence |
| Reservation release cannot be confirmed | `release_failed`; reserved capacity remains charged | Restore the control plane and inspect the reservation ledger before retrying |

Rollback follows [ADR-0009](../decisions/0009-governed-ai-provider-broker.md). The
Phase 2B vault/ledger remains forward-only infrastructure after its migration.
