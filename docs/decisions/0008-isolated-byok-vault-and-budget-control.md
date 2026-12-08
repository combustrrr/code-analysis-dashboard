# ADR-0008: Isolate BYOK custody and reserve billable AI capacity before dispatch

- Status: Accepted
- Date: 2026-12-08
- Decision owners: service maintainers
- Related: issues #151 and #152; [AI governance control plane](../architecture/AI_GOVERNANCE_CONTROL_PLANE.md)

## Context

Future AI scanners need independently revocable provider credentials and hard service-side
spend limits. Browser storage, GitHub source jobs, the OAuth session cipher, floating-point
cost arithmetic, and best-effort usage alerts are not acceptable custody or enforcement
boundaries. Phase 2B must establish those controls without making a provider call.

## Decision

Create a separate SQLite Durable Object class, `AiGovernanceStore`, keyed by tenant. Store
one versioned slot per repository and scanner. Each credential is encrypted with a random
256-bit data-encryption key under AES-256-GCM; that key is independently wrapped with the
Cloudflare Worker secret `BYOK_VAULT_KEK`. Both operations authenticate canonical AAD
containing tenant, repository, scanner, key version, and purpose. OAuth `SESSION_KEY` is
not reused. Rotation and revocation delete the prior encrypted key material while retaining
non-secret lifecycle metadata.

Expose only authenticated internal set, rotate, revoke, and metadata operations. Do not
expose a credential read/decrypt or provider-dispatch endpoint in Phase 2B. Source-executing
jobs receive neither `WORKER_API_TOKEN` nor `BYOK_VAULT_KEK`.

Use a checked-in versioned pricing table and integer nano-USD arithmetic. Every future
billable dispatch must first make an atomic, idempotent reservation covering scan,
scan/scanner, scanner/day, and scanner/month USD and token ceilings. Missing or stale
pricing, missing policy, storage failure, and cap exhaustion fail closed. Settlement and
release move the same reservation rather than charging again, and every decision enters a
value-free cost ledger.

## Reuse review and alternatives

- Reuse Cloudflare Worker Secrets, native WebCrypto, and SQLite Durable Object transactions.
  Do not implement a cipher, nonce generator, or transaction coordinator.
- Reusing OAuth session encryption was rejected because it couples compromise, rotation,
  lifecycle, and audit scope across unrelated trust boundaries.
- GitHub Environment keys were retained only for existing isolated vendor jobs; they cannot
  provide per-tenant runtime set/rotate/revoke APIs or atomic service budgets.
- Browser-managed keys, one shared AI key, alerts without reservations, floating-point USD,
  and provider execution before settlement controls were rejected.
- A provider/KMS-specific broker remains a possible later deployment variant. Phase 2B keeps
  the root key at the existing approved Worker-secret boundary and records the portability
  limitation explicitly instead of claiming external KMS custody.

## Consequences

- Provisioning `BYOK_VAULT_KEK` is a deployment prerequisite. It must be an independent
  base64url-encoded 32-byte value.
- Deleting or replacing the KEK without a reviewed re-encryption migration makes active
  ciphertext unrecoverable. Phase 2B therefore supports credential version rotation, not
  KEK re-encryption.
- Pricing expires on 2027-03-01 and must be reviewed before Phase 2C or any live model is
  added. The only current model is a non-network fixture.
- The ledger is operational evidence for #161, not an invoice or provider reconciliation.

## Rollback

Before the first production migration, revert this change normally. After v2 has deployed,
disable callers and routes and remove the `AI_GOVERNANCE` binding, but retain the inert
class export and migration history until a separately approved `deleted_classes` migration
and tenant-data deletion procedure are safe. Revoke stored provider credentials before
removing `BYOK_VAULT_KEK`; early removal intentionally makes active ciphertext
unrecoverable. No provider calls or vendor-side resources exist in Phase 2B.
