# ADR-0021: Organization-scoped projects, reports, and repository admission

Status: **Accepted**
Date: 2026-12-21

## Context

[ADR-0020](0020-four-role-rbac-and-viewer-isolation.md) bound installations to organizations
and left project, report, and admission routes seed-only. Every other organization received
`403 organization_project_scope_required`, so only the migrated seed organization could admit
repositories or read their reports. Issue #254 requires every project, request, and report to
be bound to a server-resolved tenant.

## Decision

Reuse the existing installation boundary instead of adding a second partitioning scheme. A
GitHub App installation belongs to exactly one organization (`installation:{id}` ownership,
ADR-0020), and an admission is addressed by `(installation, repository)`. The Worker therefore
resolves the active organization, requires the installation to be in that organization's
allowlist, and only then reaches the existing admission and report code.

- **Admission** (`/api/admission/*`) requires an active organization, the existing role gates
  (`onboard` for lifecycle changes, `launch` for preview and launch), and the installation
  allowlist before any GitHub, Durable Object, or R2 access. The seed-only gate is removed.
- **Dynamic reports** (`/api/public/*` with `installation_id`) are available to every
  organization through its own installation. The report path authorizes the repository through
  live installation and repository access plus an active admission whose digest matches the
  stored manifest. A request without a valid `installation_id` addresses the reviewed registry
  and stays seed-only.
- **Registry isolation:** non-seed organizations call the report code in admission-only mode, so
  a project ID that also exists in the reviewed registry is authorized as an admission and can
  never be served from the registry path.
- **Projects:** a tenant-bound index of admissions lives in the `EnterpriseTenancyStore`
  (`admitted:{organization}:{installation}:{repository}`). `GET /api/organization-projects`
  returns the active organization's entries that still have a valid stored admission and that
  the caller can still reach through GitHub. The index is a candidate list only; the stored
  admission remains the source of truth, so a stale or orphaned entry is never listed.
- **Audit:** `organization_admission_requested` (operation, installation, repository) is written
  before the facade's repository-administration check, so it records an organization
  administrator's request, not a completed admission. `organization_admission_removed` is written
  when a deleted admission's entry is forgotten.
- **Bounds:** at most 200 indexed repositories per organization (`409 admission_limit_reached`).
  A Worker request may make at most 50 subrequests, so the listing resolves the caller's
  installations once, each distinct installation's inventory once, and spends two further
  subrequests per repository (a live read and the stored admission) within a budget of 36, which
  leaves headroom for a stale session's re-authorization and a retry. When the budget runs out, or
  a repository cannot be read, the response sets `truncated: true` and the page says so. Roughly
  15 repositories fit per request; a larger list needs a cached or paginated design, which is not part of this slice.
- **Safety actions:** `revoke` and `delete` are never blocked by the index; only `admit` fails
  closed when the index cannot record it. The cost is an audit gap: if the control plane is down
  the `organization_admission_requested` event for a revoke or delete is not written.
- **Index slots:** the index is written before the facade's repository-administration check, so
  failed `admit` attempts by an Org Admin occupy slots of their own organization (200 at most)
  until the entry is deleted; no other organization is affected.

The reviewed project registry, `/api/projects`, `/api/project-*`, and `/api/report-export` remain
seed-only: they describe the reviewed configuration of the execution repository, not an
organization's admitted repositories.

## Alternatives considered

Recorded under section 3 of `docs/governance/ENGINEERING-CHANGES.md`:

- **A separate per-organization storage namespace for reports and requests:** not done in this
  slice and possibly needed later. Reports are keyed by repository ID under the execution
  repository, and an installation is exclusive to one organization, so access is bound by the
  installation and live repository access today. Physical partitioning is not claimed.
- **Reuse the installation allowlist and admission digest (chosen):** adds no dependency,
  secret, or Durable Object class, and reuses the facade checks.
- **A native platform capability or an external identity provider:** still not evaluated; see
  ADR-0020.

## Consequences and limits

- Organization-scoped evidence is bound by installation ownership and live GitHub access, not by
  a per-organization storage partition. A user who loses GitHub access to a repository loses its
  listing on the next request and its reports once cached report responses (up to five minutes) expire.
- The dashboard lists an organization's admitted repositories. There is no interface for opening
  a dynamic report in the dashboard yet; dynamic reports are read through the report API.
- Analysis request intents and quotas are not partitioned per organization; the admission scope
  binds an analysis to its repository and installation.
- Removing an installation ID from an organization does not release ownership (ADR-0020); the
  listing and report routes stop honoring it because they require the current allowlist.
- No hosted, live, or real-account evidence exists for this change until the verification in
  `docs/operations/PRODUCTION_READINESS.md` is performed.

## Rollout and rollback

No storage migration or Durable Object class is added; the index appears on the first admission
request. Deploy the Worker and verify before the UI; the UI only adds an additive listing.
Rolling back restores the seed-only gates, which is the safe direction. The index entries and
audit events are left in place and are ignored by the earlier Worker. Existing admissions are
unchanged.
