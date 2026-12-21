# Security Policy

## Enterprise tenancy boundary

Tenant membership, active organization, and Platform Admin authority are resolved by
the Worker from the `EnterpriseTenancyStore` Durable Object. Platform Admin bootstrap
uses only the server-side `PLATFORM_ADMIN_GITHUB_IDS` numeric GitHub-ID allowlist.

The Worker applies one explicit four-role policy (`platform_admin`, `org_admin`,
`developer`, `viewer`) after resolving the active membership. Repository `pull`/`push`
permissions and client-supplied role or organization values cannot change an existing
member's role (the seed organization enrolls a first-seen user once, from their repository
permission, and the stored role governs afterwards); suspended and revoked memberships fail closed. Viewer sessions are
read-only for evidence and sanitized exports, and every membership lifecycle mutation
is appended to the tenant audit stream. Installation-scoped routes are checked against the active
organization's installation allowlist after the caller's identity is established and before any
installation-scoped token mint, repository access, admission mutation, or report or storage access
(the onboarding repository list only filters the caller's own installation inventory). Every organization uses repository admission and dynamic reports only through its own installation, and the reviewed registry and its static reports stay seed-only; a project ID in the reviewed registry is never served through the dynamic path. The last
actionable Org Admin cannot be removed. See [ADR-0020](docs/decisions/0020-four-role-rbac-and-viewer-isolation.md).

## Supported versions

The current support windows, end-of-life rules, and security remediation targets are
defined in [SUPPORT.md](SUPPORT.md). Until the first official GitHub Release is published,
security fixes are applied to the current `main` branch and its production deployment.
Historical revisions, revoked releases, and archived scanner artifacts remain available
for provenance but are not supported unless `SUPPORT.md` explicitly says otherwise.

## Reporting a vulnerability

Use GitHub's **Report a vulnerability** option in the repository Security tab or open the
[private vulnerability report form](https://github.com/combustrrr/code-analysis-dashboard/security/advisories/new).
This creates a private vulnerability report for the maintainers. Do not include
credentials, detected secret values, personal data, or exploit details in a
public issue, discussion, pull request, workflow log, or dashboard report.

Include:

- the affected component and revision;
- reproduction steps or a minimal proof of concept;
- expected and observed behavior;
- likely impact and prerequisites; and
- any suggested mitigation.

You should receive an acknowledgement within seven days. Maintainers will
validate the report, agree on disclosure timing when applicable, and provide
status updates as material facts change. Scanner findings are observations, not
confirmation of exploitability; reports are assessed against reachable runtime
behavior and trust boundaries.

Please do not access data that is not yours, degrade the service, or publish a
vulnerability before maintainers have had a reasonable opportunity to respond.

## Security boundaries

The dashboard is an external, read-only analysis service. Scanner jobs operate
on immutable source snapshots and must not receive vendor or publication
credentials. Reports must preserve provenance and must never expose credential
values or detected secret values. The separate onboarding control plane may create one
managed workflow on a dedicated setup branch and open/reuse its pull request only after
server-side installation, repository, and admin authorization. It must never write the
default branch, accept client-asserted repository authority, or expose an installation
token to the browser or source-executing job.
