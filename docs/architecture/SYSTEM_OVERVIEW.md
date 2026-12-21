# System architecture

Status: **Authoritative for the deployed architecture**

Last reviewed: 2026-12-15

This document explains the stable structure of the Code Analysis Dashboard. It
describes responsibilities and trust boundaries, not individual deployment events.
For a maintained set of converter-friendly system, runtime, end-to-end, onboarding,
evidence, AI, and delivery diagrams, see the
[architecture blueprint](ARCHITECTURE_BLUEPRINT.md).
For deployment acceptance and known limitations, see
[Production readiness](../operations/PRODUCTION_READINESS.md). For the reasoning behind
major choices, see the [architecture decisions](../decisions/README.md).

## Purpose

The service analyzes explicitly configured repositories at immutable Git SHAs and
publishes reviewable scanner evidence without scanner-driven source modification. A
separate administrator-only onboarding boundary may propose one managed, read-only
workflow through a dedicated setup branch and pull request; it never writes the default
branch. Its main
users are developers and reviewers who need to answer four questions:

1. What exact source revision was analyzed?
2. Which scanner channels completed, failed, or were unavailable?
3. What findings and source locations did those scanners report?
4. Which workflow run, attempt, tooling revision, and profile produced the evidence?

## System context

```mermaid
flowchart LR
  developer[Developer or reviewer]
  operator[Service operator]
  dashboard[Code Analysis Dashboard]
  github[GitHub APIs and Actions]
  cloudflare[Cloudflare Worker, state, and storage]
  sources[Configured source repositories]
  vendors[Optional scanner vendors]
  customerci[Customer-controlled CI]

  developer -->|uses and previews setup| dashboard
  operator -->|operates| dashboard
  dashboard -->|authenticates and coordinates| github
  dashboard -->|sessions, queue state, reports| cloudflare
  github -->|read-only exact-SHA checkout; reviewed setup PR| sources
  github -->|isolated snapshot| vendors
  customerci -->|strict identity-bound SARIF evidence| github
```

## Containers

```mermaid
flowchart LR
  user[Authorized collaborator] -->|HTTPS| ui[Pages application]
  ui -->|JSON API| worker[Cloudflare Worker]
  worker --> control[(Durable Object control plane)]
  worker --> tenancy[(Enterprise tenancy and audit Durable Object)]
  worker --> aiControl[(Tenant AI vault and budget control)]
  worker --> r2[(R2 evidence storage)]
  worker --> kv[(KV service state)]
  worker --> registry[Trusted GitHub project registry]
  worker --> onboarding[(Organization policy and setup receipts)]
  worker -->|best-effort wake| actions[Actions coordinator]
  actions -->|claim and heartbeat| control
  actions --> scanners[Isolated scanner jobs]
  scanners -->|temporary evidence| r2
  actions -->|validated publication| r2
```

## Primary request flow

```mermaid
sequenceDiagram
  actor User
  participant UI as Pages UI
  participant API as Worker API
  participant DO as Durable Object
  participant GH as GitHub Actions
  participant Jobs as Scanner jobs
  participant R2 as R2 evidence

  User->>UI: Choose project and Run analysis
  UI->>API: Launch request with idempotency key
  API->>API: Authorize collaborator and resolve exact SHA
  API->>DO: Admit strict analysis-request-v6 with canonical scan identity and bound digests
  DO-->>API: Accepted request and generation
  API-->>UI: 202 Preparing
  API->>GH: Best-effort coordinator wake
  GH->>DO: Claim channel leases
  par Independent scanner lanes
    GH->>Jobs: Configured or portable source scanners
    GH->>Jobs: Isolated vendor scanners
    GH->>Jobs: Validate optional customer-CI SARIF evidence
  end
  Jobs-->>GH: Bounded artifacts and explicit channel status
  GH->>DO: Check newest accepted revision and publication fence
  GH->>R2: Upload assets, then atomically replace manifest
  GH->>DO: Complete fenced request
  UI->>API: Poll activity, scan index, and exact scan manifest
  API->>R2: Read current evidence
  API-->>UI: Ready or Needs attention
```

## Trust boundaries

| Boundary | Allowed | Prohibited |
|---|---|---|
| Browser to Worker | Opaque session handle and bounded API requests | GitHub access token, vendor secrets, raw service credentials |
| Tenant role boundary | Active organization and role resolved by the Worker from an active `EnterpriseTenancyStore` membership and applied through the central policy in `authorization-policy.mjs` before application routing; Platform Admin authority evaluated live from `PLATFORM_ADMIN_GITHUB_IDS` | Trusting browser-supplied role, organization, installation, or repository IDs; repository `pull` or `push` permission as launch or mutation authority; a stored `platform_admin` role as authority; any Viewer mutation |
| Installation scope | Onboarding, admission, and dynamic report reads for an installation in the active organization's server-resolved allowlist, checked after the caller's identity is established and before any installation-scoped token mint, repository access, admission mutation, or report or R2 access (the onboarding repository list reads the caller's own installation inventory and filters it) | Another organization's installation; the reviewed registry, its static reports, and `/api/project-*` for a non-seed organization; dynamic reports without a valid installation |
| Worker to GitHub | OAuth identity checks, App-backed registry reads, workflow wake | Source execution |
| Worker onboarding write | One repository token; one dedicated setup ref, one managed workflow path, and one pull request after live admin reauthorization | Direct default-branch writes, arbitrary paths/refs, workflow overwrite, scanner execution, or client-supplied repository claims |
| Source scanner job | Read exact source SHA and approved tooling | Vendor credentials, publication credentials, source writes |
| Vendor job | Read credentialless source snapshot and its own vendor secret | Repository checkout credentials, publication credentials |
| External SARIF intake | Read bounded SARIF plus exact v6 envelope from customer-controlled CI | Vendor credentials, arbitrary commands, absolute/traversal paths, mixed repository or revision evidence |
| Publisher | Read producer artifacts and write validated report objects | Execute source-controlled commands |
| Public report API | Return authorized, bounded, sanitized evidence | Detected secret values or session material |
| Future AI provider adapter | Receive only serialized `agent-context-v1` after deterministic DLP; return only `ai-finding-v1` | Raw repository context, secret-bearing files, unknown fields, unvalidated output, or deterministic finding authority |
| AI governance control plane | Internal key lifecycle metadata and atomic budget operations | Browser/source-job access, raw-key export, OAuth-key reuse, live provider calls in Phase 2B |

## Credential ownership

The repository owns a value-free, versioned secret governance manifest. It does not
store or broker the secret values themselves. GitHub repository secrets hold trusted
workflow credentials, the protected GitHub `production` Environment holds Worker
deployment credentials, and Cloudflare Worker secrets hold runtime OAuth, App, session,
Worker authentication material, and the independent `BYOK_VAULT_KEK` used only to wrap
per-scanner vault DEKs. The ephemeral GitHub-provided `GITHUB_TOKEN` is
never persisted or copied between stores.

`WORKER_API_TOKEN` is intentionally duplicated only across the GitHub repository secret
store and Cloudflare Worker secret store because both the coordinator and Worker must
authenticate the same internal request. Its checked-in two-secret transition procedure
is operator-triggered; unattended rotation is future work tracked in issue #202.

## Consistency and concurrency

- Admission is durable before the coordinator is woken.
- Different projects and revisions may analyze concurrently.
- Scanner lanes for one request run concurrently after identity validation.
- Scanner routing resolves immutable profile detection, strict repository overrides, and
  non-overridable organization guardrails in that order. The source policy digest and
  sanitized decision set are part of the analysis-plan digest and published report.
- Every admission pins both the scanner implementation (`tooling_sha`) and a separate
  workflow-definition identity. The latter contains an approved revision, an aggregate
  digest of every governed executable surface, and exact hashes for the coordinator and
  each reusable source/vendor workflow.
- Coordinator dispatch uses the protected default branch so the run's exact `GITHUB_SHA`
  is also the authoritative project-configuration revision. The claim gate hashes that
  revision's executable surface against the promoted workflow-definition identity;
  source-executing and publishing checkouts remain pinned to `tooling_sha`. A
  configuration-only promotion may therefore advance the default-branch SHA without
  changing executable identity, while unpromoted executable changes fail closed.
- Matching active requests merge missing channels rather than duplicate work.
- Channel claims use generation and opaque lease-token fencing.
- Publication alone is serialized per project.
- A superseded or mixed-revision result cannot replace newer current evidence.
- A partial but valid report may publish; incomplete evidence remains explicit.
- The coordinator records its head SHA, workflow path, run ID, attempt, called-workflow
  identities, and tooling pin in the durable claim. Scanner jobs do not start unless the
  checked-out definitions match the approved aggregate identity. Missing, stale, or
  mismatched definition evidence terminates the request as unavailable or invalid.

## Maintenance control plane

Scheduled scanner and dependency launchers propose changes; they do not establish that
maintenance completed successfully. The independent maintenance-health workflow reads
only GitHub workflow, check, and pull-request metadata and evaluates a versioned policy.
It records launcher cadence separately from candidate creation, validation, merge, and
immutable tooling adoption. Missing schedules, stale candidates, validation failures,
and unavailable vulnerability-alert access remain explicit operational failures.

Maintenance health can open or update one marker-owned alert issue, but it cannot merge
an update, publish scanner evidence, or bypass branch protection. Source-executing jobs
still receive neither maintenance nor publication credentials. Exact update and tooling
pins remain governed by generated workflows and the protected promotion path.
Maintenance may report tooling as adopted only when the canonical executable-surface
inventory has no change after both approved pins and the checked-out aggregate identity
matches the recorded workflow-definition digest.

## Data ownership and retention

| Data | System of record | Retention behavior |
|---|---|---|
| Project configuration | `.github/code-analysis/projects.json` | Reviewed Git history |
| Organization onboarding defaults and setup receipts | `OnboardingStore` Durable Object, keyed by installation/repository ID | Retained until a separately approved deletion; no token or source content |
| Organizations, memberships, active-organization pointers, installation ownership, and tenant audit events | `EnterpriseTenancyStore` Durable Object | Retained until a separately approved deletion; audit events have no update/delete API; no OAuth grant or source content |
| Dynamic repository admissions and tombstones | `OnboardingStore` plus queue scope keyed by installation/repository tuple | Active until revoke; deletion clears metadata and retains a value-free tombstone |
| OAuth exchange and session metadata | Durable Object | Short-lived exchange, idle/grant expiry, explicit logout deletion |
| Analysis requests and leases | Durable Object | Bounded operational ledger and terminal history |
| BYOK slots and AI cost ledger | Tenant `AiGovernanceStore` Durable Object | Active ciphertext until rotate/revoke; inactive metadata and value-free budget history |
| Temporary producer evidence | R2 `temp-runs/` | One-day lifecycle |
| Current reports and PR overlays | Repository-qualified R2 keys | Replace-after-upload; delete only unreferenced assets |
| Workflow execution evidence | GitHub Actions | GitHub-configured artifact retention |
| Application assets | GitHub Pages | Current and recently referenced deployment assets |

## Failure behavior

- Authorization and identity ambiguity fail closed.
- Stale setup previews, repository/admin scope drift, unrelated workflow conflicts, and
  missing promoted tooling fail before any repository write.
- A failed scanner does not erase healthy sibling evidence.
- A failed publication retains the previous valid current report.
- A requested canonical publication is complete only after its immutable scan manifest
  and selector index are both written; an empty publication fails the durable request.
- Missing, oversized, or corrupt assets are reported as unavailable, not as zero findings.
- A failed best-effort wake leaves the accepted request recoverable by reconciliation.
- Rate limits and transient GitHub failures are bounded and surfaced; they do not trigger
  unbounded retry loops.
- Invalid AI output gets one bounded retry and is then quarantined without retaining the
  rejected values. It never reaches report or UI finding records.
- Pre-egress AI context fails closed on unknown fields, oversized payloads, or sensitive
  canonical identity. Redacted content never falls back to the original value.
- AI credential operations fail closed on invalid scope, unavailable KEK, or authenticated
  data mismatch. Budget operations fail closed on missing policy, stale/missing pricing,
  cap exhaustion, storage ambiguity, or settlement above reservation.

## Code map

| Responsibility | Primary location |
|---|---|
| Browser application | `analysis-ui/` |
| Worker routing and OAuth | `analysis-launcher/worker.mjs` |
| Repository application API | `analysis-launcher/repository-api.mjs` |
| Tenant roles, route gates, and installation allowlist check | `analysis-launcher/authorization-policy.mjs` and the gates in `analysis-launcher/worker.mjs` |
| Organizations, memberships, installation ownership, and tenant audit stream | `analysis-launcher/enterprise-tenancy.mjs` |
| Organization discovery and setup PR API | `analysis-launcher/onboarding-api.mjs`, `onboarding-workflow.mjs`, and `onboarding-store.mjs` |
| Arbitrary repository admission, target resolution, and lifecycle | `analysis-launcher/admission-api.mjs`, `repository-admission.mjs`, and `scripts/code_analysis/repository_admission.py` |
| Three-layer scanner policy | `analysis-launcher/scanner-policy.mjs`, `config/code-analysis/repo-policy-v1.schema.json`, and `scripts/code_analysis/source_identity.py` |
| Durable sessions and analysis ledger | `analysis-launcher/auth-exchange.mjs` |
| Per-scanner BYOK vault and AI budgets | `analysis-launcher/ai-governance.mjs` and `model-pricing.mjs` |
| Report reading and validation | `analysis-launcher/reports.mjs` |
| Trusted project registry | `.github/code-analysis/projects.json` and `analysis-launcher/target-registry.mjs` |
| Coordinator | `.github/workflows/code-analysis-coordinator.yml` |
| Governed executable-surface inventory | `scripts/code_analysis/executable_surface.py` |
| Scanner workflow generators | `scripts/code_analysis/generate_source_workflow.py` and `generate_reusable_workflows.py` |
| Evidence assembly and publication | `scripts/code_analysis/` |
| AI finding and egress boundaries | `scripts/code_analysis/ai_contracts.py`, `scripts/code_analysis/ai_egress.py`, and the schemas in `config/code-analysis/` |
| Exact-run workflow annotations | `scripts/code_analysis/workflow_annotations.py` |
| Scanner contracts and templates | `config/code-analysis/` |
| Maintenance outcome policy and evaluator | `config/code-analysis/maintenance-policy.json` and `scripts/code_analysis/maintenance_health.py` |
| Security fixtures | `tests/security_canary/` |

## Related documents

- [Architecture blueprint](ARCHITECTURE_BLUEPRINT.md)
- [Workflow architecture](WORKFLOWS.md)
- [Data handling inventory](DATA_HANDLING_INVENTORY.md)
- [AI evidence and egress](AI_EVIDENCE_AND_EGRESS.md)
- [AI governance control plane](AI_GOVERNANCE_CONTROL_PLANE.md)
- [Integration catalog](INTEGRATIONS.md)
- [Repository layout](repository-layout.md)
- [Authenticated launching](../current/AUTHENTICATED_LAUNCHING.md)
- [Read-only analysis runbook](../operations/READ_ONLY_ANALYSIS.md)
- [Migration boundaries](../MIGRATION.md)
- [Four-role RBAC and Viewer isolation (ADR-0020)](../decisions/0020-four-role-rbac-and-viewer-isolation.md)
