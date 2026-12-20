# ADR-0020: Four-role RBAC and viewer isolation

Status: **Accepted**
Date: 2026-12-19

## Context

PR 1A established a durable tenant boundary, but repository `pull` permission and
legacy capability flags could still be mistaken for authority to mutate or launch.
Enterprise members need explicit role semantics, immediate revocation checks, and a
safe invariant for the last active Org Admin.

## Decision

The Worker evaluates one centralized policy matrix for the explicit membership roles:

| Role | Read evidence | Launch | Onboard / mutate | Manage members | Platform control plane |
| --- | --- | --- | --- | --- | --- |
| `platform_admin` | yes | yes | yes | yes | yes |
| `org_admin` | yes | yes | yes | yes, active tenant only | no |
| `developer` | yes | yes | no | no | no |
| `viewer` | yes | no | no | no | no |

The active organization and role are resolved from the signed server session and the
Durable Object membership record. Client headers, route parameters, and repository
`pull`/`push` permissions cannot elevate a role. Every member mutation is serialized
and appended to the immutable audit stream. Revocation and suspension are checked on
the next request, and an active organization is never accepted across tenants.

Project and report routes are also bound to the active organization. The migrated
managed-registry tenant retains its existing project set; a newly created tenant has
no project set until a future organization-scoped admission provisions one. The Worker
fails closed rather than exposing the managed registry to another tenant.

The managed-registry seed is a one-time compatibility migration: a fresh explicit
repository-administrator migration creates an `org_admin` membership, a fresh
write-capable migration creates `developer`, while read-only migration creates
`viewer`. The optional server-side `LEGACY_GITHUB_INSTALLATION_IDS` binding supplies
the seed tenant's explicit GitHub App installation allowlist; no installation is
implicitly available to the seed tenant. Once stored, membership role is authoritative and is not silently
rewritten by transient GitHub permission-cache state; administrators must perform
subsequent role changes through the audited membership lifecycle.

This means removal of GitHub `push` permission alone does not revoke an already
assigned `developer` membership. The supported revocation action is an audited role
change or membership revoke; this explicit-membership limitation avoids silently
changing tenant policy from a transient collaborator-cache result.

An organization cannot demote or revoke its sole active `org_admin`. Invitations are
created as `pending`; `/members/assign` activates the membership only through the
protected membership route, while `/members/role` cannot activate a pending invite.
GitHub App installation IDs are globally unique across organizations. Viewer exports and evidence reads remain available, while launch,
onboarding, BYOK, settings mutations, and administration return `403`.

A server-allowlisted Platform Admin is evaluated as `platform_admin` by every Worker gate,
even when an earlier seed membership stored a lower role that the store intentionally does
not rewrite.

## Authorization layering

The Worker is the authoritative tenant-role boundary: it resolves the active membership
and returns `403 role_forbidden` before `applicationApi` runs. `repositoryApi` and
`admissionApi` are lower-level facades that verify GitHub repository access and identity
only; their collaborator-based tests do not claim end-user authorization. As defense in
depth the Worker passes its decision as `session.tenant_launch_allowed` and
`session.tenant_onboard_allowed`; an explicit `false` makes the facades return
`role_forbidden`, report `can_launch:false` from `/api/projects`, and is never overridden by
repository `pull` access. A facade call that carries no tenant decision is unsupported
outside the Worker and must not be exposed directly.

## Limitations of this slice

- Membership `suspended` is a recognized, fail-closed state (excluded from context, from
  role resolution, and from role changes), but this slice exposes no route that suspends or
  reactivates an individual membership. Organization-level suspension is available to
  Platform Admins. Individual access removal uses revoke.
- Invitations have no invitee-acceptance step: an administrator activates a pending
  invitation through `/members/assign`.
- Only the migrated seed organization has projects, reports, and repository admission. A
  newly created organization receives `403 organization_project_scope_required` for those
  routes until organization-scoped admission is delivered under issue #254.
- `LEGACY_GITHUB_INSTALLATION_IDS` backfill is additive. Removing an ID from the binding
  does not release an installation already claimed by the seed organization.
- Membership audit events are readable only through the Platform Admin audit route; Org
  Admins have no audit view in this slice.
- A membership created by the earlier PR 1A foundation keeps its stored role (PR 1A stored
  `developer` for every seed member). Review seed memberships after rollout and demote
  read-only users through the audited role route.

## Rollback

Stop the new UI/API rollout and revert to the last known-good PR 1A merge
`e0efddd2f84420ed7169a21eaeaf6b3989c9577d`. Keep the v4 Durable Object migration,
membership records, and audit events intact. Re-enable PR 1B only after replaying the
role-policy, cross-tenant, suspension, and revocation tests; no tenant data deletion is
part of rollback.
