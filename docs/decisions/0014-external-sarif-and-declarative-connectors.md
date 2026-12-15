# ADR-0014: Accept identity-bound external SARIF and declarative connectors

Status: Accepted

Date: 2026-12-15

## Context

Teams need commercial or internal scanners that the platform should not execute with
shared credentials. Reimplementing each vendor parser and credential flow would expand
the trust boundary, while accepting arbitrary scripts or unbound SARIF would allow
cross-repository evidence injection and ambiguous provenance.

## Decision

Use SARIF 2.1.0 as the interchange format and reuse the canonical hosted normalizer,
snapshot, and report pipeline. Accept only the repository's strict bounded SARIF profile
inside an envelope bound to the complete v6 scan identity, request, canonical run,
producer run, byte count, and digest. Keep an `EXTERNAL_SARIF` evidence lane with its own
stable SHA-256 identity and visible vendor provenance.

Define managed vendor integrations as strict JSON data. Require immutable runtime pins,
exact repo-profile capabilities, a reviewed egress-host allowlist, SARIF output, and one
non-exportable Phase 2B vault slot per connector. Do not expose arbitrary command fields.

## Alternatives considered

- GitHub code-scanning upload alone does not feed the dashboard's canonical v6 report or
  preserve its queue/report identity.
- A generic shell connector is flexible but creates an unreviewable execution and secret
  boundary.
- Per-vendor custom parsers duplicate the existing SARIF standard and increase long-term
  maintenance.
- Sending vendor credentials to source jobs violates the repository's credential
  isolation rule.

## Consequences

Customer CI retains custody of vendor credentials and execution. The accepted SARIF
surface is intentionally narrower than the complete SARIF standard; unsupported fields
must be transformed by the producer or are rejected. One bad external envelope prevents
partial acceptance of that external lane but does not cancel sibling scanners. Managed
connector execution remains disabled until a real digest/allowlist entry is separately
reviewed.

## Rollback

Revert the intake integration and connector contract. No durable-state migration is
needed; existing deterministic and AI reports remain readable, and retained external
provenance remains explicit in already-published immutable reports.
