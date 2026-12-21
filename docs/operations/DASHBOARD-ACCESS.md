# Dashboard viewer authorization

This deployment requires GitHub sign-in. Full project, report, and launch access also
requires current collaborator membership in `combustrrr/code-analysis-dashboard`.
Removing a collaborator revokes that access without editing a username list or
redeploying. Public repository read access does not qualify. A non-collaborator with a
current installation of this GitHub App may receive only the `onboarding` role; it has no
configured-project, report, or launch access.

DASHBOARD_ACCESS is set to collaborators. The Worker identifies the signed-in
GitHub user and uses its repository-scoped App installation token to check exact
collaborator membership before establishing the bounded read authorization described
below. Mutations and explicit session checks verify live; protected read requests may
reuse only the same identity- and execution-repository-bound verification for at most
60 seconds. Missing App access or GitHub API failures after that window deny access. The
repository owner qualifies through the same check.
Responses use private, no-store caching. Installation on another organization or
account requires that owner's approval and exposes only the repositories selected in
GitHub's installation settings.

The execution host is fixed to `combustrrr/code-analysis-dashboard` (repository ID
`1360051890`). Its versioned `.github/code-analysis/projects.json` registry must contain
exactly these two public project identities: `combustrrr/code-analysis-dashboard`
(`1360051890`, connected self-analysis) and `combustrrr/Agentic-Kibana`
(`1278177697`, observer). Upstream `ARYDESTROYER/Kavach-AgenticSOC` is not an active
target until issue #194's owner-approved onboarding is complete. The Worker
validates IDs, names, relationships, branches, and native-feedback policy and fails
closed on mismatch. Native feedback is disabled for self-analysis and observer targets
alike; all configured targets remain read-only analysis sources.

Current execution-host collaborators with `pull` access can list, select, and inspect configured
projects. Launch requires an active `developer`, `org_admin`, or `platform_admin`
membership in the active organization; `pull` access alone is not launch authority and a
`viewer` membership is read-only (see
[ADR-0020](../decisions/0020-four-role-rbac-and-viewer-isolation.md)). Configuration changes require `admin` and are
made through the trusted versioned registry. Project selection
does not create workflow runs. Application and report routes accept the fixed execution
repository plus a configured project ID, never a user-selected source repository.
The authenticated `/api/projects` route returns the registry and caller capabilities;
there is no anonymous project-list. Authenticated onboarding discovery is separate and
returns only repositories obtained server-side from the signed-in user's current App
installations. Preview and setup require live repository-admin permission.

## Onboarding authorization

`GET /api/onboarding/repositories` is a bounded discovery view, not project admission.
It returns at most ten App installations and 300 repositories per installation and marks
truncation explicitly. Organization defaults may be changed only by the personal
installation owner or an active organization administrator. AI is disabled by default;
private-repository scanner selection honors the stored `usage_tier` allowlist.
`mandatory_scanner_channels` is distinct from the default-enabled list: only baseline
channels in that explicit organization guardrail list are non-overridable by repository
policy or dashboard selection.

Preview and setup accept numeric installation/repository IDs only. The Worker re-resolves
the repository name, default branch, base SHA, current admin permission, repository
profile, organization-policy revision, promoted tooling SHA, and managed workflow digest.
The sealed preview expires after ten minutes. Any drift or an unrelated file at the
managed path fails closed. Setup creates or updates only the deterministic onboarding
branch and reuses its open PR. No raw App/OAuth/installation token reaches the browser.

The OAuth authorization request intentionally omits a `scope` parameter. The user
token supplies identity and GitHub `pull`/`admin` permission checks. The central
App token reads the trusted registry and workflow readiness, checks collaborator
membership, and serves reports. Launches use the user's token and are refused without
current execution-host collaborator access. Do not infer broader access from successful sign-in,
and do not add scopes without reviewing the authorization boundary.

Sign-in uses a same-tab GitHub redirect. OAuth state and PKCE remain validated by the
Worker. An authorized callback returns a two-minute exchange code to the fixed
dashboard origin. A SQLite-backed Durable Object binds that code to a client verifier
and transactionally consumes it once; the UI scrubs the code from the URL before
redemption. The GitHub grant remains sealed in the Worker. The browser stores only the
opaque application handle in `sessionStorage`, so refresh restores the same tab through
`GET /api/bootstrap` while a fresh tab requires GitHub sign-in. The bootstrap response
uses `auth-bootstrap-v1` and atomically returns the verified identity, capabilities, and
trusted project registry. Explicit logout calls `POST /api/auth/logout`, deletes the
Durable Object session first, and then attempts GitHub grant revocation.

Pages bounds callback redemption and same-tab bootstrap restoration to 12 seconds.
If either request stalls, the transition panel becomes a persistent recoverable error
with a retry action instead of leaving the user on "Returning you to Projects"
indefinitely. The opaque session handle is retained for this retry unless the Worker
authoritatively returns a sign-out action.

Successful collaborator and capability verification is cached in that session record
for at most 60 seconds for protected reads, including bootstrap and private report reads.
The Worker may retain a project-register snapshot for at most 15 seconds, scoped by the
opaque handle, verified execution-repository ID, and authorization timestamp; logout
clears it. The browser starts its authenticated chunk and bootstrap request in parallel
but stores no bootstrap response outside memory. Periodic `/api/session` checks and every
mutation verify GitHub live. A confirmed collaborator `404` or identity mismatch deletes
the session and prevents a cached register from being served. Rate limits, GitHub
permission ambiguity, timeouts, and provider failures
fail closed after the cache expires but retain the handle for a bounded retry; they are
not translated into access revocation.

Only an authoritative `/api/session` or `/api/bootstrap` response with `session_invalid` or
`viewer_not_authorized` clears the in-memory session. The UI confirms the session after
another protected endpoint returns either code, so one stale or transient endpoint
response cannot revoke the OAuth grant or create a sign-in loop. A GitHub API, App installation, report asset, rate-limit, or Worker
availability error remains an operation-specific error and must not be translated into
"access revoked." A transient periodic `/api/session` failure leaves an already verified
session active and is retried later; initial verification still fails closed. The Pages
entry keeps scripts same-origin, forbids inline script attributes, and permits API
connections only to the configured Worker. Inline styles remain allowed because the
current React components use bounded style attributes for charts and layout.

`DASHBOARD_ACCESS` and `REPORT_ACCESS` are independent. The current deployment uses
`DASHBOARD_ACCESS=collaborators` and `REPORT_ACCESS=collaborators`. Report API access
defaults to collaborator-only and remains protected if dashboard sign-in is later
disabled. Anonymous report delivery requires the explicit `REPORT_ACCESS=public`
configuration and a separate release decision; do not change that value as a side
effect of changing the dashboard sign-in gate. The configured Durable Object binding
and SQLite migration must be deployed before enabling this sign-in flow.

This is application access control, not a complete confidentiality guarantee. The
public GitHub repository and its Actions artifacts remain publicly accessible through
GitHub; scanner evidence in public artifacts is not protected by the dashboard gate.
GitHub Pages serves the generic static sign-in shell, which contains no live findings.
Private artifact hosting remains a separate prerequisite to claiming Trust Lab-only
confidentiality.

Current acceptance: owner login is confirmed. Production-mode browser tests cover login,
logout, and revoked access; anonymous project-integration access is denied. A second
collaborator live test is deferred by the owner. See
[production readiness](PRODUCTION_READINESS.md) for acceptance evidence.
# Tenant and Platform Admin boundary

The Worker binds every authenticated workspace request to a durable active organization
membership. `PLATFORM_ADMIN_GITHUB_IDS` is the only Platform Admin bootstrap authority;
repository permissions and browser-supplied organization or role values are not used.
Organization and audit administration routes are server-blocked with `403` for non-Platform
users. The membership routes under `/api/admin/organizations/{id}/members` are also
available to an active `org_admin` of that same active organization; every other caller
receives `403`. Rollout prerequisite: set `LEGACY_GITHUB_INSTALLATION_IDS` (numeric installation IDs, not
credentials) for every installation that already serves the seed tenant before deploying, or those
routes return `403` for the missing installation (the onboarding repository list silently omits
it instead). Also have a Platform Admin promote the intended seed administrators to `org_admin`
after deploying, because earlier seed members were stored as `developer`; see
[ADR-0020](../decisions/0020-four-role-rbac-and-viewer-isolation.md). Installation-scoped routes (onboarding, admission, and report reads that carry
`installation_id`) additionally require the installation to be in the active organization's
server-resolved allowlist and otherwise return `403 organization_installation_scope_required`.
The caller's identity is established first (the session, and for onboarding the caller's own GitHub
identity read); the installation scope is checked after that and before any installation-scoped
token mint, repository access, admission mutation, or report or R2 access. The onboarding repository
list is the one exception in shape: it reads only the caller's own installation inventory and filters
it to the allowlist. A Platform Admin removed from the allowlist loses
authority on the next request, and the stored seed role is demoted once to `viewer` with an audit
event. See
[ADR-0019](../decisions/0019-enterprise-tenancy-and-platform-admin-control-plane.md)
for migration and rollback.
