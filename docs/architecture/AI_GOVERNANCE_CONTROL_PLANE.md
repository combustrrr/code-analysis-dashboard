# AI governance control plane

Status: **Phase 2B foundation; no live LLM provider execution**

This control plane implements the custody and reservation boundaries needed before a
provider adapter can exist. It does not issue reusable capabilities, return raw keys, call
a provider, or claim provider-billing reconciliation. Those remain Phase 2C and #161 work.

## Trust and data flow

```mermaid
flowchart LR
  operator[Trusted control-plane caller] -->|WORKER_API_TOKEN| worker[Worker internal API]
  worker --> tenant[Tenant AiGovernanceStore]
  tenant --> vault[(Per-repo per-scanner ciphertext slots)]
  tenant --> budgets[(Atomic aggregates and cost ledger)]
  root[BYOK_VAULT_KEK Worker secret] --> tenant
  pricing[Versioned pricing table] --> tenant
  source[Source-executing jobs] -. no credential or API token .-> worker
  tenant -. no provider endpoint in Phase 2B .-> provider[Future provider adapter]
```

The internal API accepts at most 16 KiB of JSON and requires `WORKER_API_TOKEN`. It routes
each request to a tenant-named Durable Object. The body still carries the tenant identity;
the Durable Object validates it and all repository/scanner identifiers before accessing a
slot. Browser and public APIs expose none of these routes.

## Vault contract

- Slot identity is `(tenant_id, repo_id, scanner_id)`; versions increase monotonically.
- A fresh random 256-bit DEK encrypts each raw credential with AES-256-GCM.
- `BYOK_VAULT_KEK` wraps the DEK with a separate random 96-bit nonce.
- Canonical authenticated data is `(tenant_id, repo_id, scanner_id, key_version, purpose)`.
- Responses contain only status, version, masked last four characters, a ciphertext-derived
  diagnostic fingerprint, and lifecycle timestamps.
- Rotation and revocation strip wrapped DEKs and ciphertext from prior/current inactive
  records. Historical scan evidence can retain version and fingerprint without a key.
- `decryptCredential` is a tested cryptographic primitive, not a routed API. Phase 2C must
  add a reviewed audience-bound capability broker rather than exposing it directly.

## Budget contract

`model-pricing-v1` uses integer nano-USD per token and an explicit validity interval.
Reservations are serialized inside the tenant Durable Object and enforce:

1. total cost and tokens per scan;
2. total cost and tokens per scanner within one scan;
3. tenant/scanner daily cost and tokens; and
4. tenant/scanner monthly cost and tokens.

The reservation UUID is the idempotency key. Reusing it with the same canonical request
returns the prior decision; changing the request returns `idempotency_conflict`. Settlement
cannot exceed reserved tokens or cost. Release returns unused capacity. Retried settlement,
release, and denial decisions never move aggregates twice.

Every reservation, settlement, release, and denial writes `ai-cost-ledger-v1` with scan,
repository, branch, PR, scanner, model, prompt/completion tokens, estimated USD, pricing
revision, timestamp, and a classified reason. No prompt, source text, provider key, model
response, or reusable capability is retained.

## Threat model

| Threat | Control | Residual risk |
|---|---|---|
| Cross-scanner or cross-tenant decryption | Tenant DO partition plus authenticated tenant/repo/scanner/version AAD | A compromised Worker runtime or KEK can access active slots |
| Database/ciphertext disclosure | Random DEK and nonces; KEK remains a Worker secret; inactive ciphertext is removed | KEK compromise requires credential rotation; external KMS custody is not implemented |
| Raw key in browser, logs, artifacts, or source jobs | Internal-only route, metadata-only response, bounded safe diagnostics, secret manifest forbids source jobs | A trusted control-plane caller necessarily submits a key to the Worker API |
| Replay or duplicate billing | Canonical request digest bound to reservation UUID; atomic transaction | Provider-side usage cannot be reconciled until Phase 2C/#161 |
| Concurrent denial-of-wallet race | All aggregates checked and incremented in one Durable Object transaction | Limits are tenant-DO local; future multi-region/provider limits need acceptance testing |
| Missing/stale price interpreted as free | Missing, invalid, or expired pricing writes a denial and returns 429 | Table maintenance is an operator responsibility |
| Malicious repository triggers provider spend | No source job has internal token; provider execution is absent; reservation is required first | A compromised trusted coordinator could consume configured budget |
| Log/support-bundle leakage | Errors are classified; request bodies and stored ciphertext are never logged | Cloudflare platform access remains governed operationally |

## Failure-mode review

| Failure | Observable result | Recovery |
|---|---|---|
| Missing/invalid KEK | `vault_key_unavailable`; no slot write | Provision the independent 32-byte secret and retry |
| AAD/ciphertext tampering | Authenticated decrypt failure; no plaintext | Rotate/revoke the affected slot and investigate storage/runtime access |
| Durable Object unavailable | Internal API fails; provider dispatch must not proceed | Retry only through the same idempotent operation |
| Missing budget variables | `budget_policy_unavailable`; no reservation | Correct reviewed Worker configuration |
| Stale/missing model price | Ledger denial with `pricing_stale`/`pricing_missing` | Review and deploy a new table revision before dispatch |
| Cap exceeded | 429 with exact classified cap; no aggregate increment | Wait for period reset, release cancelled work, or approve a policy change |
| Settlement exceeds reservation | 409 plus one idempotent denial ledger row | Stop provider calls and investigate estimator/provider evidence |
| Cancellation | Explicit release moves reserved capacity once | Retry the same release safely |

## Verification and rollback

Adversarial tests cover AAD tampering, cross-scanner/tenant/repository/version failure,
rotation/revocation, response leakage, oversized requests, concurrent cap races,
idempotent retries, settlement overage, release, and stale pricing.

Before the first production migration, rollback is a normal Git revert. After the Durable
Object class has been migrated, disable callers and routes and remove the binding, but keep
the inert class export and migration history until a separately approved `deleted_classes`
migration and tenant-data procedure are safe. Revoke the stored provider credentials before
removing the KEK; removing it earlier intentionally makes active ciphertext unrecoverable.
