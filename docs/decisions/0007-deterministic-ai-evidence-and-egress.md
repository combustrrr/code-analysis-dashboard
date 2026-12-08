# ADR-0007: Validate AI evidence and sanitize context at provider-neutral boundaries

- Status: Accepted
- Date: 2026-12-07
- Decision owners: service maintainers
- Related: [AI evidence and egress](../architecture/AI_EVIDENCE_AND_EGRESS.md), issues #264 and #153

## Context

Future AI reviewers may receive repository evidence and return findings. Provider-shaped
payloads are non-deterministic and untrusted; repository context can also contain source
secrets or personal data. Passing either directly into reports, logs, or a provider would
create injection, leakage, unstable-identity, and pipeline-availability risks.

Phase 2A must establish these boundaries without selecting a provider, storing keys,
making network calls, or implementing spend controls.

## Decision

Adopt maintained JSON Schema Draft 2020-12 validation through pinned `jsonschema` and two
provider-neutral contracts:

1. `agent-context-v1` is an exact pre-egress allowlist. A deterministic DLP guard removes
   secret-bearing files, redacts detected secrets and PII, emits value-free evidence, and
   serializes only allowed or redacted decisions.
2. `ai-finding-v1` is the exact output row. A bounded gate rejects malformed responses,
   retries once, quarantines a second failure without raw content, and derives advisory
   IDs from a canonical six-part SHA-256 fingerprint.

AI evidence remains `AI_ADVISORY`; it cannot rewrite deterministic findings. Remove the
legacy loose Flounder and VulnAgent ingestion paths so proposed AI tools cannot bypass
the new contract. Treat CodeRabbit's exact-head GitHub review collection as a separate
external-review channel, not a response produced through this provider boundary.

## Alternatives considered

- Provider-specific response models were rejected because they couple evidence identity
  and retention to one vendor and make cross-provider reconciliation inconsistent.
- Best-effort parsing or logging invalid responses was rejected because it can expose
  values and permits malformed content to reach the UI.
- Regex-only validation without an exact schema was rejected because unknown or nested
  fields could bypass the intended egress and output contracts.
- Building a generic JSON Schema validator was rejected in favor of the maintained,
  MIT-licensed `jsonschema` implementation.

## Consequences

- Future providers must integrate behind both guards and their bounded serialization.
- A false-positive DLP match may remove context or block a request; evidence remains
  explicit, and no unsafe fallback is allowed.
- Stable IDs intentionally drift when agent, rule, path, normalized code, model, or prompt
  changes.
- BYOK isolation, pricing, token accounting, and live provider behavior remain unresolved
  until Phase 2B/2C and cannot be implied by this decision.

## Rollback

Use a selective no-commit revert of the Phase 2A change, but keep
`scripts/code_analysis/normalizer.py` at its post-Phase-2A version so loose AI ingestion
is not restored. Revert the contracts, guard modules, dependency pin, tests, layout, and
documentation as one reviewed rollback. There is no provider state or key material to
migrate.
