# ADR-0009: Broker governed AI provider calls inside the Worker control plane

Status: **Accepted**

Date: 2026-12-09

Issues: [#130](https://github.com/combustrrr/code-analysis-dashboard/issues/130),
[#161](https://github.com/combustrrr/code-analysis-dashboard/issues/161)

## Context

Phase 2A supplied exact AI input/output contracts, DLP, quarantine, and stable finding
identity. Phase 2B supplied per-scanner encrypted BYOK slots and atomic cost reservations.
Calling a provider directly from an Actions adapter would undo those boundaries: the job
would need the raw key, could bypass the reservation ledger, and could send source before
the service applies policy.

The pilot needs one end-to-end path without creating a general agent runtime or granting
source execution, tools, repository writes, or browser-visible credentials.

## Decision

Use a two-part, fail-closed pilot:

1. an isolated vendor-mode Actions adapter builds and DLP-inspects a bounded
   `agent-context-v1`, reserves capacity, validates model output, and settles or releases
   the reservation; and
2. the tenant `AiGovernanceStore` verifies the active reservation and invokes either the
   deterministic CI fixture or a fixed, HTTPS, host-allowlisted BYOK endpoint. It decrypts
   the exact scanner slot only inside the Durable Object and never returns the key.

The broker claims each `(reservation_id, attempt)` once, permits at most two attempts,
and checks their combined token budgets against the reservation. Provider response
content is returned only to the validation gate and is not retained by the Worker.
Accepted rows remain `AI_ADVISORY` with `provenance: ai_agent`; their Phase 2A finding ID
is the canonical report ID. Secret-free channel telemetry records execution, DLP,
reservation, usage, cost, and quarantine state.

The checked-in production configuration leaves live provider mode disabled. CI uses the
deterministic fixture. A live BYOK endpoint requires a separate reviewed configuration of
the fixed endpoint/host and a current model-pricing entry.

## Alternatives considered

- **Provider call from a source scanner job:** rejected because raw BYOK and internal
  authority would enter a source-executing trust domain.
- **Provider call from the browser:** rejected because keys, prompts, budgets, and output
  validation could be bypassed or exposed.
- **A new third-party orchestration framework:** rejected for this single read-only pilot;
  it would add a larger dependency and tool-execution surface without replacing the
  existing Phase 2A/2B controls.
- **Store provider output in the Durable Object for retry convenience:** rejected because
  it would create a new source/prompt retention store. Duplicate attempts fail closed.

## Consequences

- The Worker internal token enters only the dedicated vendor adapter job. It is not a
  provider credential and source-checkout jobs do not reference it.
- Provider outages and malformed outputs cannot block sibling scanners; they publish an
  explicit channel limitation or quarantine status.
- An in-flight external call cannot be made exactly-once by an arbitrary provider. The
  broker therefore refuses duplicate attempt claims rather than risk a double charge.
- The pilot is advisory and read-only. It cannot mutate source, comments, checks, issues,
  or deterministic findings.

## Rollback

Disable the governed channel in project configuration and set provider mode to disabled
before reverting the adapter, broker route, generated workflows, UI metadata, and this
ADR. Release or settle any active reservations and revoke the `governed-ai-reviewer`
vault slots. Retain the Phase 2B Durable Object class/migration and cost ledger; deleting
them is a separate data-lifecycle change.
