# AI governance control plane

Status: **Current Phase 2B control plane with Phase 2C pilot broker**

This control plane implements credential custody, atomic reservation, provider brokering,
and usage settlement for one read-only Phase 2C pilot. It does not issue reusable
capabilities, return raw keys, or provide a general agent runtime. Broader provider and
cross-scanner observability remains tracked in #161.

## Trust and data flow

```mermaid
flowchart LR
  admin[Authenticated repository admin] -->|bounded set rotate revoke| facade[Browser governance facade]
  facade --> worker[Worker internal API]
  operator[Trusted control-plane caller] -->|WORKER_API_TOKEN| worker
  worker --> tenant[Tenant AiGovernanceStore]
  tenant --> vault[(Per-repo per-scanner ciphertext slots)]
  tenant --> budgets[(Atomic aggregates and cost ledger)]
  root[BYOK_VAULT_KEK Worker secret] --> tenant
  pricing[Versioned pricing table] --> tenant
  source[Source-executing jobs] -. no credential or API token .-> worker
  vendor[Isolated governed reviewer job] -->|DLP context and Worker token| worker
  tenant -->|fixed host allowlist; raw key stays inside DO| provider[Optional BYOK provider]
```

The same-origin browser facade accepts at most 12 KiB, requires a live collaborator
session, and requires repository-admin permission for mutation. It derives tenant and
repository identity from the trusted project registry; the browser supplies neither.
Status responses contain masked metadata and readiness only. During set/rotate, the
operator-entered credential exists only for the bounded request and is cleared before the
response is handled; it is never returned or retained in React state, browser storage,
logs, reports, or source-executing jobs.

Internal vault and budget requests accept at most 16 KiB; the pilot context route accepts at most
96 KiB and then enforces a 64 KiB `agent-context-v1` payload. Every route requires
`WORKER_API_TOKEN`. It routes
each request to a tenant-named Durable Object. The body still carries the tenant identity;
the Durable Object validates it and all repository/scanner identifiers before accessing a
slot. The browser facade exposes no reservation, settlement, decrypt, or provider-broker
operation and cannot select an arbitrary tenant, repository, or scanner slot.

## Vault contract

- Slot identity is `(tenant_id, repo_id, scanner_id)`; versions increase monotonically.
- A fresh random 256-bit DEK encrypts each raw credential with AES-256-GCM.
- `BYOK_VAULT_KEK` wraps the DEK with a separate random 96-bit nonce.
- Canonical authenticated data is `(tenant_id, repo_id, scanner_id, key_version, purpose)`.
- Responses contain only status, version, masked last four characters, a ciphertext-derived
  diagnostic fingerprint, and lifecycle timestamps.
- Rotation and revocation strip wrapped DEKs and ciphertext from prior/current inactive
  records. Historical scan evidence can retain version and fingerprint without a key.
- `decryptCredential` remains an internal primitive. The pilot broker uses it only after
  reservation/scope validation and sends plaintext directly to one reviewed endpoint;
  no routed operation can return plaintext.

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
response, or reusable capability is retained. The broker claims each numbered attempt
once and stores only its state and token counts, not prompt or output content.

## Threat model

| Threat | Control | Residual risk |
|---|---|---|
| Cross-scanner or cross-tenant decryption | Tenant DO partition plus authenticated tenant/repo/scanner/version AAD | A compromised Worker runtime or KEK can access active slots |
| Database/ciphertext disclosure | Random DEK and nonces; KEK remains a Worker secret; inactive ciphertext is removed | KEK compromise requires credential rotation; external KMS custody is not implemented |
| Raw key retained in browser state/storage, responses, logs, artifacts, or source jobs | Uncontrolled password field is cleared before response handling; server responses are metadata-only; diagnostics are bounded; the secret manifest forbids source jobs | A repository admin necessarily enters a new key into a transient browser control and sends it over TLS to the Worker |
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
idempotent retries, settlement overage, release, stale pricing, admin enforcement, and
browser DOM/storage non-retention after submission.

Before the first production migration, rollback is a normal Git revert. After the Durable
Object class has been migrated, disable callers and routes and remove the binding, but keep
the inert class export and migration history until a separately approved `deleted_classes`
migration and tenant-data procedure are safe. Revoke the stored provider credentials before
removing the KEK; removing it earlier intentionally makes active ciphertext unrecoverable.
