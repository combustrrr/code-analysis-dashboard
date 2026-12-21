# Fixed-host repository application

The repository-mode dashboard uses one fixed execution host:
`combustrrr/code-analysis-dashboard` (repository ID `1360051890`). The Worker exposes
its authenticated `/api/projects` route to read the two configured public targets from
`.github/code-analysis/projects.json` using the centrally installed GitHub App. Target
identities are validated against `analysis-launcher/target-registry.mjs`; an incomplete
or mismatched registry fails closed instead of silently listing a partial catalog.

The configured targets are this service's self-analysis project (`1360051890`,
`connected`) and Agentic-Kibana (`1278177697`, `observer`). Preferred branches and
project profiles are kept in the versioned registry. Upstream Kavach-AgenticSOC is
deferred and cannot be selected or admitted; issue #194 records its restoration gates.
Native feedback is disabled for observer and connected self-analysis targets alike. The
later configured-source policy supersedes the earlier sign-in rollout's connected-only
feedback allowance: no findings, checks, SARIF, comments, commits, or pull requests are
written to any analyzed source. The execution repository is also the Actions and Release
queue host for every admitted analysis target. A Phase 3B external repository remains a
bootstrap-only target until a repository administrator explicitly creates the separate
Phase 3C admission described below.

## Organization onboarding and Setup PR

Onboarding identity is server-derived from GitHub App installations visible to the
signed-in user. Clients submit numeric installation and repository IDs; the Worker
re-fetches the live repository record and requires admin permission for preview and
setup. Durable organization defaults are keyed by installation ID and setup receipts by
repository ID.

The exact-diff preview profiles the immutable default-branch SHA and combines its
capabilities with organization defaults. Default AI selection is disabled. Private
repositories admit only catalog channels whose `usage_tier` is on the organization
allowlist. The generated workflow calls the promoted
`.github/workflows/reusable-onboarding.yml` at an immutable SHA with `contents: read`.

Setup writes only `.github/workflows/code-analysis-dashboard.yml` on
`code-analysis/setup-<repository_id>`, then opens or reuses a pull request to the
server-derived default branch. An unrelated file at that path, a setup branch without
its matching server receipt and expected PR/head SHA, stale policy/profile/tooling
evidence, or missing App permission fails closed. No operation updates the default
branch ref.

Each bounded GitHub setup write has a 20-second timeout. A timeout or malformed GitHub
response is reported as an unconfirmed setup write, not as an OAuth failure. Before
retrying, refresh discovery and verify whether the dedicated setup branch or pull request
exists; the service never claims success without a matching server-retained setup receipt.

Before enabling setup in production, approve GitHub App `Contents`, `Workflows`, and
`Pull requests` write permissions. Each setup token is narrowed to exactly those three
permissions for one repository; the workflow it writes still runs with `contents: read`.
Promote the exact tooling revision containing
`reusable-onboarding.yml`. Roll back by disabling the onboarding surface, revoking those
three App write permissions, and reverting the application. Retain `OnboardingStore` until
a separate data deletion is approved; repository owners control existing branches/PRs.

## Access roles

The enterprise tenant gate runs before workspace operations. An onboarding-only GitHub
identity without an active organization cannot open the shared workspace until a Platform
Admin or organization administrator provisions membership. PR 1B adds explicit pending
membership invitation, role-change, and revocation routes with immutable audit events.
This fails closed rather than exposing an unbound project context.

- `platform_admin`, `org_admin`, and `developer` memberships can launch configured
  targets; repository `pull` access alone is not launch authority.
- A `viewer` membership can list, select, inspect, and download sanitized evidence, but
  receives `403` for launch, onboarding, BYOK, settings mutations, and membership or
  organization administration.
- Target selection and report refreshes are read-only and never submit a request.
- `admin` access is required for configuration changes. Profiles for executable analysis
  targets remain in the trusted, versioned project registry. The separate onboarding
  flow can propose a credentialless profile workflow for an App-installed repository;
  that proposal does not itself authorize analysis.
- Report visibility is separately controlled by `REPORT_ACCESS`. Its default is
  `collaborators`; disabling dashboard-wide viewer verification never makes private
  report endpoints anonymous.

Worker project and report routes are bound to the execution repository and configured
project IDs. A caller cannot select another execution repository or substitute a
source repository in a URL. The project registry endpoint is authenticated; anonymous
report visibility, if deliberately enabled, does not expose the project list or grant
launch/setup capabilities.

## Arbitrary-repository admission and offboarding

After the managed setup workflow is merged, an installation administrator may explicitly
admit the repository. The Worker re-fetches numeric installation and repository IDs,
requires live admin authority, and creates a signed `repository-admission-v1` scope.
After the caller's identity is established and before any installation-scoped token mint,
repository access, admission mutation, or report access, the installation must be in the active
organization's server-resolved allowlist (`403 organization_installation_scope_required` otherwise; the seed organization's
allowlist comes from `LEGACY_GITHUB_INSTALLATION_IDS`, which must be set before deploying; see
[ADR-0020](../decisions/0020-four-role-rbac-and-viewer-isolation.md)).
That scope is separate from the static registry and is the only authority for dynamic
strict-v6 dispatch and report access. Every organization reaches admission and dynamic reports
through its own installation only ([ADR-0021](../decisions/0021-organization-scoped-projects-reports-and-admission.md));
the reviewed registry and its static reports stay with the seed organization, and
`GET /api/organization-projects` lists the active organization's admitted repositories that the
caller can still reach through GitHub.

Targets are selected as default branch, named branch, open same-repository pull request,
or full 40-character commit SHA. GitHub resolves each value under the selected
installation before preview and again before launch. The sealed preview becomes stale if
the SHA, profile, policy, tooling, or admission generation changes. Fork PRs are rejected
until an explicit cross-repository policy is approved.

Private source enters the execution host through a coordinator-only, contents-read
snapshot job. The token is masked, never persisted, and never enters a scanner job;
scanners receive only the bounded one-day artifact. Revoke cancels the queue scope and
BYOK slots. Delete additionally purges retained report/index and state objects and keeps
only a value-free tombstone. Installation loss is reconciled on every use and token mint;
the service does not currently claim webhook-driven instantaneous uninstall detection.

## Project register contract

`GET /api/projects` returns `project-register-v1` and the same registry is embedded in
`auth-bootstrap-v1`. Each entry carries full published and preferred-branch SHAs, a
seven-character display revision, a `MATCHED`, `BEHIND_HEAD`, `UNKNOWN_REVISION`, or
`UNVERIFIABLE` comparison, typed branch/evidence/activity diagnostics, and route-neutral
actions. Action precedence is active progress, unavailable-provider retry, stale-report
analysis plus prior evidence, current evidence review, then first analysis. The Worker
uses SHA equality only; it does not issue GitHub compare requests or claim commit-behind
counts.

The register performs one bounded Durable Object recent-queue read and concurrently
settles branch-head and lightweight private-R2-manifest reads. A failed provider marks
only the affected diagnostics as temporarily unavailable and preserves healthy sibling
projects. No findings, report bodies, scanner logs, or commit messages are returned by
this endpoint. Legacy capability fields remain during the compatibility period; removal
requires all deployed Pages assets to decode `project-register-v1` and production
telemetry to show no legacy consumers.

New launch admissions are transactionally limited in the existing Durable Object to
three per authenticated GitHub user in a rolling minute. Idempotency is checked first,
so retrying the same key returns its original request without consuming quota. A limited
request receives HTTP 429, `Retry-After`, and `launch_rate_limited`. Existing duplicate
project/SHA admission controls and queue fencing remain authoritative.

## Execution and storage

Source execution is isolated in GitHub Actions jobs against immutable source SHAs.
Portable source-executing jobs receive no vendor or publication credentials. Opt-in
vendor scanners consume a short-lived source snapshot produced by a separate
credentialless checkout job; credentialed vendor jobs cannot check out the repository
or run project-controlled setup/test commands. Trusted validation and publishing run
separately and preserve source, execution host, workflow run, attempt, and tooling
provenance. The service App may be installed on explicitly owner-approved accounts or
organizations for onboarding. Select only intended repositories in GitHub. Installation
alone does not authorize analysis, publication, or native scanner feedback.

Cloudflare R2 stores current reports and the temporary producer-artifact broker prefix;
temporary objects use a one-day lifecycle. GitHub Releases retain the bounded request
queue and Cloudflare KV stores service state. No database or VM is provisioned. Public
GitHub Actions artifacts remain publicly accessible even when dashboard reports are
protected; private artifact handling is a separate workstream.

## Authorization credentials

The Worker omits the OAuth `scope` query parameter. The signed-in user's token provides
identity and is used for repository permission checks and explicit launch requests. A
repository-scoped central App token reads the fixed-host registry and workflow readiness,
checks collaborator membership, and reads reports. Secrets remain in Cloudflare Worker
bindings and are never sent to the UI, source jobs, public reports, or logs.
# Tenant boundary

Repository admission and launch remain repository-scoped compatibility capabilities;
they do not establish tenant or Platform Admin authority. The Worker must first resolve
the signed session's durable organization membership and active organization. Tenant
creation and lifecycle changes use the separate Platform Admin control plane.
