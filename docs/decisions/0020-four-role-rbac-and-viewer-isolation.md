# ADR-0020: Four-role RBAC and viewer isolation

Status: **Accepted**
Date: 2026-12-19

## Context

PR 1A established a durable tenant boundary, but repository `pull` permission and
legacy capability flags could still be mistaken for authority to mutate or launch.
Enterprise members need explicit role semantics, immediate revocation checks, and a
safe invariant for the last active Org Admin.

## Alternatives considered

Recorded under section 3 of `docs/governance/ENGINEERING-CHANGES.md`:

- **Keep repository permission as authority (the PR 1A behavior):** rejected. GitHub `pull` and
  `push` permission cannot express a read-only Viewer, and it let pull-only collaborators launch,
  which is the inconsistency this decision removes.
- **A central in-repository policy enforced by the Worker, with the role stored in the
  `EnterpriseTenancyStore` membership (chosen):** it reuses the existing Durable Object and audit
  stream, adds no dependency, secret, or Durable Object migration, and enforces at the one boundary
  that already resolves the tenant context.
- **A native platform capability or an external identity provider (for example Cloudflare Access
  or an enterprise IdP) for roles and member management:** not evaluated in this slice, so no
  conclusion about their suitability is recorded. Section 3 prefers a supported existing capability
  when it meets the need; whether one does is an open question for the maintainers, to be recorded
  here when answered.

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
`pull`/`push` permissions cannot change the role of an existing member. The one exception is
the seed organization's first-observation role seeding described below. Every member mutation is serialized
and appended to the immutable audit stream. Revocation and suspension are checked on
the next request, and an active organization is never accepted across tenants.

Project and report routes are also bound to the active organization. The migrated
managed-registry tenant retains its existing project set; a newly created tenant has
no project set until a future organization-scoped admission provisions one. The Worker
fails closed rather than exposing the managed registry to another tenant.

The managed-registry seed is a compatibility migration that stays active for every user the
seed organization has not seen before, not only a one-time pass. A user with no seed membership
row is enrolled on first authorized request, and from then on the stored role governs: a later
change in GitHub permission never changes it. A fresh explicit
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

An organization cannot demote or revoke its sole actionable `org_admin` (defined below). Invitations are
created as `pending`; `/members/assign` activates the membership only through the
protected membership route, while `/members/role` cannot activate a pending invite.
GitHub App installation IDs are unique across organizations for every create and backfill made
by this code (see Installation scope for the one exception). Viewer exports and evidence reads remain available, while launch,
onboarding, BYOK, settings mutations, and administration return `403`.

## Authorization layering

The Worker is the authoritative tenant-role boundary: it resolves the active membership
and returns `403 role_forbidden` before `applicationApi` runs. `repositoryApi` and
`admissionApi` are lower-level facades that verify GitHub repository access and identity;
their collaborator-based tests do not claim end-user authorization. `admissionApi` and
`onboardingApi` additionally enforce the installation allowlist (see Installation scope);
`repositoryApi` has no installation check and only honors the tenant launch denial. As defense in
depth the Worker passes its decision as `session.tenant_launch_allowed` and
`session.tenant_onboard_allowed`; an explicit `false` makes the facades return
`role_forbidden`, report `can_launch:false` from `/api/projects`, and is never overridden by
repository `pull` access. A facade call that carries no tenant decision is unsupported
outside the Worker and must not be exposed directly.

## Platform Admin lifecycle

Platform authority is evaluated live from `PLATFORM_ADMIN_GITHUB_IDS` on every request and
is never read from a stored role. A server-allowlisted Platform Admin is therefore treated
as `platform_admin` by every Worker gate even if the stored seed membership row holds a
lower role.

When a numeric ID is removed from the allowlist:

1. Authority fails closed on the very next request: the stored `platform_admin` row is hidden
   from context, rejected by `/active-organization`, and grants no member or administration
   route.
2. The next time the tenancy store sees that user (any context, bootstrap, or member-route
   check), it demotes the durable seed row once to `viewer`, stamps
   `platform_admin_demoted_at`, and appends a `platform_admin_membership_demoted` audit event
   (actor `0`, reason `allowlist_removed`). Repeating the call changes nothing and writes no
   second event. `viewer` is chosen for least privilege and so the result does not depend on
   transient GitHub permission state. An Org Admin can promote the member through the audited
   role route.
3. A removed user without repository read access is demoted the same way but remains hidden
   from the seed organization.
4. Re-adding the ID restores Platform authority from the allowlist, not from the stored row.
   The row stays `viewer` and no event is written. The session still reports the stored role
   `viewer`, so the UI treats `is_platform_admin` as authoritative for Settings and Members
   navigation.

A user who never makes another request keeps an inert `platform_admin` row until they do.
It confers no authority.

## Actionable Org Admin and last-admin protection

The last-admin rule counts only **actionable** Org Admins, so an administrator who cannot
act never satisfies it. An actionable Org Admin is an `active` membership with role
`org_admin`. In a non-seed organization nothing further is required. In the seed
organization, where access also requires repository read access, the member must also have
been observed with usable repository read access on their most recent authenticated
request (`repository_access.usable`). A member who has never been observed, such as a
freshly invited administrator, does not count until their first authorized request.

A demotion or revocation is refused with `409 last_org_admin` when the target is actionable
and is the only actionable Org Admin, whoever the actor is. Removing a non-actionable
administrator is allowed.

The store sees only what each member's own requests show. An administrator who loses
repository access and never returns stays counted until they next sign in. A Platform Admin
can recover an organization left without an effective administrator. Seed memberships that
existed before this change have no observation, so they count only after that member's next
authorized request; until then the protection is stricter than necessary, not weaker.

## Installation scope

Installation IDs, repository IDs, organization IDs, and roles supplied by the browser are
never trusted. Every installation-scoped route requires the installation to be in the
ACTIVE organization's allowlist resolved by the Worker from the tenancy store. That covers
onboarding (enforced in its facade), `/api/admission/{lifecycle,preview,launch,status,targets,activity}`, and
report reads that carry `installation_id`. The Platform Admin role is bound by the same
allowlist. A denied installation returns `403 organization_installation_scope_required`.

Enforcement points differ by route family:

- **Admission routes and report reads that carry `installation_id`:** the Worker checks
  after the role gates and before the live GitHub re-authorization of mutating requests, any
  installation-token
  mint, any GitHub read or write for the installation, any admission Durable Object read,
  and any R2 read, delete, or publication. For a POST the Worker parses the installation
  from a clone of the request body. The admission facade repeats the check before its own
  identity read.
- **Onboarding routes:** the check lives only in the onboarding facade. It runs after the
  caller's own identity read (`GET /user`). `GET /api/onboarding/repositories` first reads
  the caller's installation inventory, then returns only allowlisted installations instead of
  denying. The other onboarding routes are denied with `403` before any installation-scoped
  read or token mint.

The guarantee is therefore: a denied installation reaches no installation-scoped GitHub
read or write, no installation-token mint, no admission Durable Object read, and no R2
access. It is not a claim that no GitHub call occurs at all. The session's freshness check of
the caller's own token against the execution repository, which resolves the caller's tenant
role, and the identity or inventory reads named above can occur earlier. None names a
denied installation.

Installation ownership is resolved from the `installation:{id}` index or, for organizations
created before that index existed (PR 1A), from the organization record itself, and the index
is repaired on first use. Creating an organization, or backfilling the seed allowlist, therefore
never claims an installation another organization already holds. Duplicates already stored
before this change (PR 1A did not check ownership on create), or created by a later rollback to
that version, are not reconciled: each organization holding the ID stays authorized for it
until a Platform Admin removes the duplicate, and the index records only the first owner found.

The seed organization keeps its explicit legacy migration: `LEGACY_GITHUB_INSTALLATION_IDS`
is backfilled into the seed allowlist and never takes an installation already owned by
another organization.

## Rollout prerequisite

`LEGACY_GITHUB_INSTALLATION_IDS` is the only source of the seed organization's installation
allowlist. It is a Worker environment binding holding a comma-separated list of positive
numeric GitHub App installation IDs. These are identifiers, not credentials, so it is not
in `config/secret-manifest-v1.json`. This change does not declare it in
`analysis-launcher/wrangler.jsonc`, and `.github/workflows/worker-deploy.yml` runs a plain
`wrangler deploy` without `--keep-vars`. This slice did not verify whether a deploy removes a
plaintext variable that was set only in the Cloudflare dashboard, so the operator must choose a
mechanism that persists across deploys and confirm after the deploy that the value is still set.
Only decimal digits are accepted: entries such as `1e3`, `0x10`, `12abc`, an empty entry, or a
leading-zero value are ignored rather than interpreted as another number.

Before deploying the Worker to the existing seed tenant, set it to every installation that
already serves that tenant, including the installation of every already-admitted repository.
Installation IDs appear in the GitHub App installation settings URL. If it is unset or
incomplete, the seed organization's admission and dynamic report routes, and the onboarding
policy, preview, and setup routes, return `403 organization_installation_scope_required` for
each missing installation, including for repositories that were admitted earlier. The onboarding
repository listing does not return `403`: it silently omits the missing installations, so an
empty or short list is the symptom. After deploying, verify one onboarding listing and one
admitted repository's status for each installation, using a Worker-first, frontend-second order.
The value is read on each context resolution and added to the stored seed allowlist; removing an
ID later does not release it.

## Limitations of this slice

This slice does not deliver complete enterprise tenancy or private-evidence isolation.
Evidence confidentiality, per-organization storage partitioning, and retention are tracked
separately.

- At the time of this ADR only the migrated seed organization had projects, reports, and
  repository admission; [ADR-0021](0021-organization-scoped-projects-reports-and-admission.md)
  later scoped repository admission, dynamic reports, and project listing to every
  organization's own installations. The reviewed registry stays seed-only, and reports and
  evidence are still not partitioned per organization in storage.
- Seed-organization access also requires current repository read access. An invited seed
  member without it does not see the organization until that access exists.
- Membership `suspended` is recognized and fails closed, but no route suspends or
  reactivates an individual member. Organization-level suspension is a Platform Admin
  action; individual access removal uses revoke.
- Invitations have no invitee-acceptance step: an administrator activates a pending
  invitation through `/members/assign`.
- `LEGACY_GITHUB_INSTALLATION_IDS` backfill is additive. Removing an ID from the binding
  does not release an installation already claimed by the seed organization. Its deployment
  configuration is not declared in this repository yet (see Rollout prerequisite).
- Membership audit events are readable only through the Platform Admin audit route; Org
  Admins have no audit view.
- Memberships written by the earlier foundation keep their stored role. It created every
  non-allowlisted seed member as `developer`, including repository administrators, and stored
  allowlisted Platform Admins as `platform_admin` (handled by the Platform Admin lifecycle
  above). After rollout, demote read-only users through the audited role route, and have a
  Platform Admin promote the intended seed administrators to `org_admin`: until then no seed
  member except a Platform Admin can onboard, change admission, use BYOK, or manage members.
- Last-admin protection depends on the last observed repository access, as described above.
- Rollout order is not enforced by the pipeline: this change touches both `analysis-launcher/`
  and `analysis-ui/`, so one merge starts the Worker and Pages deployments together, and they
  do not wait for each other. Use two sequential merges (or run the Worker deploy first) and
  merge the UI only after the Worker deployment has finished and been verified.
- Internal Worker-token routes that resolve a stored admission are outside the user-session
  boundary and are unchanged.
- No hosted CI, SonarQube, dependency-review, or live Worker and frontend evidence exists
  for this change yet.

## Rollback

Roll back by redeploying the last known-good foundation, PR 1A merge commit
`e0efddd2f84420ed7169a21eaeaf6b3989c9577d`, Worker first and then the frontend. Stored data
is not deleted or migrated back.

**Reverting restores** the 1A authorization behavior:

- Repository `pull` access again grants launch (`can_launch` is computed from `pull`) and
  every collaborator is treated as able to launch.
- Project, report, and admission routes are no longer bound to the seed organization. The only
  tenant gate left is `organization_context_required`, which needs some active organization.
  An active member of any organization, including a newly created one, is no longer refused
  the seed project, report, and admission routes by organization. The registry and static reports
  still require read access to the execution repository; dynamic reports and admission follow live
  GitHub installation and repository access plus the admission record, with no execution-repository
  read requirement.
- An active member of any organization, including a Viewer or a user whose GitHub access
  reaches an installation, can again reach the seed organization's onboarding, admission, and
  dynamic report routes without an installation allowlist, which is the exposure the
  installation-scope check removes. A user with no active organization is still refused by
  `organization_context_required`, except an allowlisted Platform Admin, who is not refused
  without an active organization and so reaches those routes with no installation allowlist.
- A new seed member is created as `developer`. Because stored roles are never re-derived, a
  member first seen during a rollback keeps `developer` after roll-forward, where the new code
  would have enrolled a repository administrator as `org_admin` and a read-only user as
  `viewer`; review each such member and promote or demote them through the audited role route.
- A non-allowlisted user with a stored active `platform_admin` row is rewritten to `developer`,
  and an allowlisted Platform Admin's active row is rewritten to `platform_admin`. The rewrite
  runs only on a request where the user is allowlisted or currently has repository read access;
  without that, the stored row is left as it is and is inert because the user is excluded from
  the context.
- After rolling forward again, re-check every active member's role and repair it through the
  audited role route where necessary. In particular, re-check `platform_admin` rows and every
  member first observed during the rollback; do not assume the new Worker has retroactively
  corrected rows that received no request while 1A was active.

**Reverting removes**:

- the central role policy and every Worker role gate, so Viewer isolation and
  developer-only launch disappear, `role_forbidden` is no longer returned, and a `viewer`
  membership is displayed but not enforced;
- the facade tenant denials, the installation-scope binding, and the fail-closed
  seed-organization binding of project, report, and admission routes
  (`organization_project_scope_required`);
- the member invite, assign, role, and revoke routes and the Members page. Memberships can
  no longer be managed, and a `pending` invitation is simply not active;
- the last-admin and Platform Admin demotion logic.
- the new role protection on BYOK slot-status reads. A collaborator with `pull` access to the
  execution repository may read slot status again under 1A, so disable or restrict BYOK before
  rollback and keep that precaution in place until the role gates are restored and re-checked.

**Left in place and not interpreted by 1A**: memberships (including `pending`, `org_admin`, and
`viewer`), the new audit event types, `repository_access`, `platform_admin_demoted_at`, and
installation ownership keys. Nothing is lost, so a later roll-forward resumes from the same
records.

There is no in-repository control that preserves Viewer isolation or the installation
binding on the 1A Worker. If a rollback cannot be avoided, treat every collaborator with
`pull` access to the execution repository as able to launch, treat every member of any
organization who has read access to the execution repository as able to read the seed registry
and static reports, treat every member of any organization as able to use the onboarding,
admission, and dynamic report routes bounded only by that user's live GitHub installation and
repository permissions (including repository administration for onboarding setup and admission
lifecycle), treat an allowlisted Platform Admin with no active organization the same way, and
limit that GitHub collaborator list, installation access and administration rights, and
organization membership for the duration. Prefer rolling forward with a fix over rolling back.
After a rollback, re-run the role-policy, cross-tenant, installation-scope, suspension,
and revocation tests before re-enabling this change.
