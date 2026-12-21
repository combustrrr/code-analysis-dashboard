# Post-merge handoff: enterprise tenancy (#254)

State at merge commit `da474b2` (PR #530) on `main`. This is a handover, not acceptance
evidence: it separates what is built, what was verified live, and what still needs an owner.
Authoritative design lives in [ADR-0019](../decisions/0019-enterprise-tenancy-and-platform-admin-control-plane.md),
[ADR-0020](../decisions/0020-four-role-rbac-and-viewer-isolation.md) and
[ADR-0021](../decisions/0021-organization-scoped-projects-reports-and-admission.md).

## Completed work

| Area | Delivered | Where |
| --- | --- | --- |
| Tenancy | Durable organizations, memberships, per-session active organization, exclusive installation ownership | PR 1A, ADR-0019 |
| Roles | Four roles (`platform_admin`, `org_admin`, `developer`, `viewer`), Viewer isolation, member lifecycle, last-Org-Admin protection, audit stream | PR #528, ADR-0020 |
| Construction state | Owner-confirmed reset of onboarding data and queued/active runs | PR #529 |
| Admission | Any organization admits repositories through its own installation allowlist; role gates first | PR #530, ADR-0021 |
| Dynamic reports | Any organization reads reports for its own installations; registry never served through the dynamic path | PR #530, ADR-0021 |
| Project listing | `GET /api/organization-projects` and the Projects page section; subrequest-bounded, reports `truncated` | PR #530, ADR-0021 |

## Verification status

Executed and recorded on #254: required checks on each PR, three exact-head local reviews of
PR #530, Worker and Pages deploy runs for `da474b2`, Pages `200` with the new endpoint in the
deployed chunk, `401` with no data from every protected Worker route without a session, and the
sign-in button reaching GitHub's login page.

Not executed (no credentials for these identities were available to the automation):

| Check | State |
| --- | --- |
| Org Admin, developer and Viewer behavior in a non-seed organization | BLOCKED |
| Platform Admin creating an organization with its installation | BLOCKED |
| Admission of a real repository on that installation | BLOCKED |
| Organization project listing with real data | BLOCKED |
| Dynamic report for the admitted repository | BLOCKED |
| Cross-organization denial with two real organizations | BLOCKED |
| GitHub App installed on the target repositories | BLOCKED (needs an App JWT; the key is a Worker secret) |

Owner checklist to close them (record account roles, SHA, and observed status codes, never
tokens or installation IDs):

1. As Platform Admin, create organization A with the numeric installation ID of an App
   installation you control, and organization B with a different installation.
2. Invite one user per role into A; sign in as each and confirm Viewer and developer receive
   `403 role_forbidden` on `POST /api/admission/lifecycle` and Org Admin does not.
3. As A's Org Admin admit a repository, then confirm it appears for all three roles in the
   Projects page section and `GET /api/organization-projects`.
4. Open its dynamic report (`/api/public/*` with A's `installation_id`); confirm B's members
   receive `403 organization_installation_scope_required` for A's installation.

## `LEGACY_GITHUB_INSTALLATION_IDS`

Not obsolete in the code: it is still the only source of the seed organization's installation
allowlist (ADR-0020). It has never been set in production and no legacy data exists after the
reset, so nothing needs restoring. Recommended replacement for new work: create an ordinary
organization through the Platform Admin control plane and give it the installation IDs
there; leave the variable unset. Keep it only if the seed organization itself must admit
repositories or serve dynamic reports. Removing the code path is a separate change that needs
its own ADR because it alters the seed organization's behavior.

## Current user-facing issues and proposed solutions

| Issue | Effect | Proposed solution |
| --- | --- | --- |
| Listing shows about 15 repositories per request | Larger organizations see `truncated` | Cache an installation inventory per organization or paginate the listing |
| No dashboard view for a dynamic report | Reports are read through the API only | Add a report route to the Projects section |
| Failed `admit` attempts occupy index slots | An Org Admin can fill their own 200 slots | Record the index entry after a successful admit, or forget on failure |
| Pre-change admissions are not indexed | Not listed; re-admission changes the digest | None needed: the reset removed them |
| Seed members default to `developer` | Over-broad until promoted | Platform Admin reviews seed roles after rollout |

## Accepted limitations

- Evidence is bound by installation ownership and live GitHub access, not by a
  per-organization storage partition.
- Reviewed registry, static reports and `/api/project-*` are seed-only.
- Analysis requests and quotas are not partitioned per organization.
- An audit event for `revoke` or `delete` is not written during a control-plane outage.
- GitHub retries are not counted in the listing's subrequest budget (about one retry of margin).
- Report responses are cached up to five minutes after access is lost.

## Remaining priorities

Recommended order (the first unblocks the others):

1. **Storage partitioning:** per-organization namespaces for reports, request intents and
   evidence, so isolation no longer rests on installation exclusivity alone.
2. **Registry support:** organization-owned project registries replacing the seed-only
   reviewed registry.
3. **Quotas:** per-organization limits on admissions, analyses and exports.
4. **Service credentials:** organization-scoped credentials for automation, with rotation
   and audit.
5. **Tenant deletion:** an owner-confirmed, audited deletion that removes tenancy,
   admissions, index and stored evidence.
6. **SSO/SCIM:** external identity provisioning on top of the numeric-ID membership model.

Each is High risk under [ENGINEERING-CHANGES.md](../governance/ENGINEERING-CHANGES.md): owner
approval, an ADR, the full baseline, staged rollout and live verification.
