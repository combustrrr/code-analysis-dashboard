# ADR-0019: Enterprise tenancy and Platform Admin control plane

Status: **Accepted**
Date: 2026-12-19

## Context

The repository service had collaborator authorization but no durable organization
boundary or auditable organization lifecycle. This is a high-risk authorization change
and must fail closed when membership or organization state is unavailable or stale.

## Decision

Add one `EnterpriseTenancyStore` SQLite Durable Object. It stores Organizations,
Memberships, and append-only `AdminAuditEvent` records. Tenant-bound requests resolve
the user's active organization and verified role server-side; browser organization or
role headers are ignored. The bootstrap response explicitly carries the active tenant,
role, organization list, and `is_platform_admin` state.

Platform Admin authority comes only from the server-side `PLATFORM_ADMIN_GITHUB_IDS`
allowlist of immutable numeric GitHub user IDs. Repository permissions, login text, and
browser claims cannot create that authority. Organization creation verifies the numeric
initial administrator ID and login against GitHub before durable assignment.

The migration seeds `code-analysis-dashboard` and grants an active developer
membership only to an already repository-authorized user, preserving managed-registry
dogfooding without making repository permission the long-term tenant boundary.
Compatibility-seed visibility follows current server-verified repository access. When
that access is absent, the seed is hidden from active tenant context. These transitions
are migration bookkeeping, not member CRUD; PR 1B must make member mutations explicit
and append their audit events.

## Alternatives rejected

Repository permissions are mutable and repository-scoped; browser headers are
attacker-controlled; and KV-only records cannot serialize lifecycle, membership, and
append-only audit updates as one durable transaction.

## Rollback

Revert the Worker/UI deployment to `d6d493323ac6cb06783cc195d92a27275446a20c` and
disable the new routes. Keep the v4 Durable Object migration and data intact; never
delete tenant or audit data during rollback. Restore after re-verifying the allowlist,
binding, and managed-registry seed.

Slice 3 member CRUD and Slice 4 viewer launch revocation remain deferred to PR 1B and
must extend this same membership and audit boundary.

PR 1A establishes the authorization gate and active-tenant session contract; the
existing managed project registry and report store remain shared service data during
this migration. They are not presented as per-organization data partitions. PR 1B must
introduce organization-scoped project/admission keys and enforce membership roles for
those operations before customer tenant data is introduced.
