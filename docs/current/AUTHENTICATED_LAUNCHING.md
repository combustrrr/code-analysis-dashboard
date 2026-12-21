# GitHub authentication and direct analysis launch

The deployed application has one repository-service mode; discovery workflow 10 no longer exists.
The [Worker](https://code-analysis-launcher.icsarthak9.workers.dev) handles login,
viewer authorization, fixed-host APIs, explicit launch requests and report delivery.
`combustrrr/code-analysis-dashboard` is the only execution host for the two trusted
project-registry entries. Users do not choose or install an execution repository.

Users sign in to **Projects**, the only workspace home. It contains the three fixed
projects, aggregate Preparing/Analyzing/Needs-attention counts, last refresh time, and
each project's current evidence state. Opening Projects or a project remains read-only.
Every successful sign-in opens the Projects register, including sign-ins started from a
previously copied project URL. Users select the project they want to review from the
current trusted registry; authentication never drops them directly into a project.
Developers see product-level progress only: Preparing, Analyzing, Preparing report, Ready, or Needs attention.
Coordinator runs, lease state, scanner job
links, and individual channel scheduling remain operational details. The exact selected
revision remains visible throughout.
On a project, **Fast analysis** is the one-click path: one action asks the Worker to reuse that
user's most recent branch, pull request, or commit for the project and recompute every channel
that is ready and applicable to that revision. With no usable history it selects the preferred
branch. The Worker
verifies current collaborator access, resolves a moving selection to its current exact SHA, and
starts that immutable revision. The retained report stays visible while the request is active.
Its speed refers to automatic selection; independent scanner lanes run concurrently, and Fast
never carries forward a reduced scanner subset from the previous request.
**Configure analysis** opens a three-step flow that asks for a full commit SHA first and
offers branch or pull-request selection as a fallback. It initially selects every currently
available channel while allowing explicit customization by producer group. Selecting vendor channels requires
an explicit usage confirmation before preview and submission. The immutable-SHA review is
the final confirmation boundary. The Worker
checks collaborator access and transactionally persists a strict immutable `analysis-request-v6` envelope in the SQLite-backed Durable Object with source
and fork identities, original/resolved selection, pinned SHA, optional PR context,
requested channels, tooling/profile digests, a deterministic `repo-profile-identity-v1`,
an `analysis-plan-v1` containing the resolved three-layer scanner policy, actor, and idempotency key. A 202 means
accepted/preparing, never scanner completion. Retries with the same idempotency key return
the existing durable request.

After sign-in, the Worker resolves the session against the durable enterprise tenant
control plane. One active organization is selected automatically; multiple active
memberships open the Organization Selector, and users without membership see an
actionable no-membership state rather than an empty Projects table. The persistent
shell shows the active organization and verified role. Suspended organizations and
revoked memberships clear usable workspace context and fail closed.

The canonical client routes are `#/projects`, `#/projects/:projectId`,
`#/projects/:projectId/issues`,
`#/projects/:projectId/report`, `#/projects/:projectId/run`, and global
`#/settings?section=<section>&project=<optional-id>`. No retired query-hash, dashboard,
custom-run, Activity, or project-settings route implementation remains. Unsupported
hashes, including legacy `#/activity`, fall through to Projects. Settings owns
General, Projects, Connections & readiness, and Evidence provenance; read-only values
remain informational. The GitHub configuration history link is visible only when current
access includes `can_configure`.

The Durable Object starts accepted project/SHA analyses immediately. Different projects and
revisions may run concurrently; active duplicates merge only missing channels. Selected channel
producers run concurrently and independently fenced claims remain active until their lanes are
terminal. The Worker signals the coordinator after admission or channel expansion. The 15-minute
schedule is recovery-only. `preferred-branch-analysis.yml` is an explicit administrator
batch action and is not scheduled. `code-analysis-coordinator.yml` claims exact unclaimed channels,
invokes reusable jobs, and serializes publication per project. GitHub Releases are not used for
admission. A missing optional normalized-findings directory does
not fail an otherwise completed scanner lane, while required raw evidence and assembled
reports still fail closed when absent. Each lane
checks out the same immutable SHA. Matching channel evidence is reused automatically.
Same-SHA publication replaces only successfully
validated selected channels; other statuses remain distinct, including `NOT_SELECTED`,
`NOT_APPLICABLE`, `DEFERRED`, and failure. Keep one current source-only report per
configured project and one separately keyed PR overlay (project, PR, head repository/SHA,
base SHA, tooling, profile). Source-only report replacement waits for the first valid
new-SHA channel result; failures preserve the previous report.
Each project has one reviewed source-execution profile for safe paths, commands, and build
recipes, but every project receives the same service-wide scanner catalog. Source channels
fan out together with separately isolated vendor lanes when the user selects the full catalog;
the user may instead submit any valid individual channel or shared producer group.
Revision-inapplicable and credential-limited outcomes remain visible in the resulting evidence
and never mutate the catalog for that project.
The immutable pre-scan inventory detects language byte ratios, package managers,
frameworks, infrastructure-as-code, CI providers, and existing tool configuration. The
result is published as `repo_profile.json`. `analysis_plan.json` separates applicable
deterministic Phase 2A lanes from governed Phase 2B advisory lanes, whose prompt context is
the bounded architecture summary rather than an undifferentiated full-repository prompt.
Profile-runner jobs install the pinned trusted tooling runtime before executing a reviewed
project command. Frontend build, test, axe, and Lighthouse adapters resolve their commands,
root, preview URL, and budgets from the selected trusted project entry rather than from a
service-wide default profile. This keeps both active projects independently executable without
allowing a browser-supplied path or command to cross the source boundary.
Each frontend adapter passes the trusted project ID to that resolver. Preview-based adapters
use the reviewed executable command directly, so they do not depend on an optional source
package script being present. Adapter installs continue to disable package lifecycle scripts.
Reviewed Python coverage and JavaScript test commands have a 900-second subprocess bound.
A coverage timeout retains any document already written; other timeouts record explicit
operationally incomplete evidence, allowing healthy sibling evidence to proceed to publication.
Before a coverage command starts, the runner removes coverage outputs already present in the
source checkout. Only documents materialized by the current bounded command can satisfy the
coverage channel; committed or otherwise stale source artifacts are never adopted as evidence.
When a current-run coverage shard is retained after the test deadline, its observations remain
available, but the native `OPERATIONAL_FAILURE` status takes precedence over the generic
artifact-retention gate. The report therefore keeps useful partial coverage while still listing
the coverage channel as incomplete.
The coordinator heartbeat renews the fenced lease once per minute and exits when terminal
completion invalidates that lease, so a published Actions run should not remain visibly active
for more than one renewal interval solely because of its heartbeat job.
Recovery claims preserve the immutable `intent.requested_channels` list and carry the current
retry subset separately as `claimed_channels`. Python contract validation requires that subset
to be canonical and contained by the original request before exposing it as execution channels.
Reusable source and vendor jobs gate only on those execution channels. Publication reuses an
earlier channel only when the matching canonical report contains completed evidence; a partial
claim with missing prior evidence fails closed.
Expected contract rejections emit only an allowlisted code and field path; request values,
headers, tokens, and credential material are never included in the diagnostic.

## Report and completion semantics

Before any workspace or launch operation, the Worker resolves the signed session's
active organization and explicit membership role. `developer` may launch, while
`viewer` is limited to report, findings, coverage, and sanitized export reads; viewer
mutation and launch requests fail closed with `403`. See [ADR-0020](../decisions/0020-four-role-rbac-and-viewer-isolation.md).

- A request is **Ready** when its validated report was published. Individual scanner
  failures remain explicit channel limitations and do not turn a successfully published
  partial report into a failed request.
- A request is **Needs attention** at the request level when publication did not finish,
  the request was cancelled, or no reviewable report was produced. Activity responses
  retain publication state, failed channels, and the coordinator run when known.
- After recording the fenced failed terminal state, the coordinator exits non-zero for invalid
  provenance or skipped/failed publication. The GitHub Actions conclusion therefore cannot be
  green when the durable request was rejected.
- Published immutable reports remain reviewable until a validated replacement is
  committed. Report age is returned separately as `current`, `older`, or `unknown`; age
  does not invalidate otherwise verifiable evidence.
- Publication labels use `report_generation_timestamp`. The separate `generated_at`
  value remains the source-analysis timestamp in report provenance and must not make a
  newly published same-revision report appear old.
- Project identity and preferred branch come from the trusted project registry, not from
  report availability. Fast analysis therefore remains usable before the first report and
  while an existing report is older.
- While analysis is active, the activity API combines durable queue state with current
  coordinator jobs so the UI can show parallel channel progress.
- Project register, project review, and settings use one authenticated application shell.
  Opening Settings from a project preserves that project ID so configuration and
  provenance do not silently switch to the first registry entry.
- Those authenticated surfaces share one token-scoped project-registry request and a
  five-minute cache. A successful publication invalidates the snapshot so updated
  lifecycle and coverage state can be fetched without route-by-route duplication.

## Dashboard sign-in and report visibility

GitHub sign-in is a same-tab redirect. The Worker validates OAuth state and dual PKCE,
checks the immutable user ID and current collaborator membership, then redirects to the
configured dashboard base path with a short-lived exchange code. The UI removes that
code from the URL before redeeming it. `AUTH_EXCHANGES` is a SQLite-backed Durable
Object: redemption is transactionally single-use, bound to a verifier held temporarily
in the current tab's `sessionStorage`, and expires after two minutes. The pending browser
transaction and sealed Worker OAuth state expire after ten minutes.

`POST /api/auth/redeem` returns the versioned `auth-bootstrap-v1` identity,
capabilities, and trusted project registry in one response. The opaque application
handle is retained in `sessionStorage`; `GET /api/bootstrap` restores the same tab after
a refresh. On a workspace route or when that handle exists, the static Pages shell starts
the authenticated React chunk and `GET /api/bootstrap` in parallel; the authentication
hook consumes the same in-memory bootstrap promise instead of issuing a duplicate request.
A new tab has no handle and must sign in. Return hashes are parsed through
the application's route contract and project IDs are checked against the trusted
registry before restoration. `/api/session`, `/api/projects`, `/api/logout`, and the
legacy redeem fields remain available during the bounded cached-asset compatibility
window.

Read-only requests may reuse a successful collaborator verification for 60 seconds.
Bootstrap and private report reads honor that identity- and execution-repository-bound
freshness window. The Worker may reuse the verified project register for at most 15
seconds, keyed to the opaque session and authorization timestamp, to avoid repeating the
GitHub, queue, branch-head, and report fan-out during initial navigation. Logout clears
the register cache. Periodic `/api/session` access polling, analysis launch,
configuration changes, expired authorization, and every other mutation verify GitHub
live. GitHub rate limits, ambiguous 403 responses, timeouts,
and 5xx responses retain the session for retry; a confirmed collaborator 404 or identity
change revokes it. `POST /api/auth/logout` deletes the durable session before attempting
GitHub token revocation.

The first report open uses `report-bootstrap-v1` to retrieve the canonical scan index,
selected strict-v6 manifest, and one allowlisted initial evidence shard in one request.
The optional shard is capped at a 4 MiB hard maximum and omitted when larger. It is accepted
only when its target/document membership, compressed byte count, and SHA-256 digest
match the manifest; the browser repeats the byte and digest verification before
decompression. Later assets retain the exact scan-qualified endpoint and integrity
checks. Batch validation failure does not fall back to a legacy report path.

Repository mode normally requires current execution-host collaborator access for
project-registry and launch APIs. A signed-in user who is not an execution-host
collaborator may receive the narrow `onboarding` role only when GitHub confirms at least
one current installation of this App. That role has no project/report/launch capability;
it can discover only installation-authorized repositories and use the setup-PR flow.
The enterprise tenant gate applies before workspace routes: an onboarding-only identity
without an active organization receives an explicit organization-context response and
must have membership provisioned by a Platform Admin or organization administrator;
member CRUD is part of PR 1B.
Current execution-host collaborator access is sufficient to browse configured projects
and explicitly launch; repository-admin access is required for project configuration.
`REPORT_ACCESS` is a
separate control and defaults to `collaborators`; only the explicit value `public`
allows anonymous report API reads. Keep reports private when changing or disabling the
dashboard-wide sign-in gate. Public report access is a separate release decision, not
an implication of changing `DASHBOARD_ACCESS`. Configure the Durable Object binding
and migration in `wrangler.jsonc` before deploying this flow.

This application authorization does not make public GitHub Releases or Actions
artifacts confidential. Scanner outputs in public repository artifacts remain
accessible outside the dashboard until the separate private-artifact workstream is
completed.

## Source-write and artifact boundaries

Native feedback is disabled for all configured projects, including service
self-analysis. No scanner findings, comments, checks, SARIF, commits, or pull requests
are written to an analyzed source repository. Source-executing jobs receive no vendor or
publication credentials. A credentialless job snapshots the pinned source for opt-in
vendor lanes; credential-bearing vendor jobs cannot check out the repository or run
project-controlled setup/test commands. The only separate source mutation is an
administrator-confirmed onboarding proposal: after exact diff preview, the Worker may
write the managed `.github/workflows/code-analysis-dashboard.yml` file to
`code-analysis/setup-<repository_id>` and open/reuse a pull request. It cannot push to
the default branch, write another path, or run scanners with that token. GitHub
Actions artifacts in the public execution repository remain publicly accessible outside
the authenticated dashboard. Dashboard sign-in and report authorization do not make
those artifacts confidential; private artifact handling is a separate workstream.

## Deployment configuration

`analysis-launcher/wrangler.jsonc` is the non-secret deployment configuration.
Production uses `APPLICATION_MODE=repositories`, `DASHBOARD_ACCESS=collaborators`,
`TOOLING_FROM_SERVICE=true` and the service execution repository. New installation
previews read the adopted tooling pin from the service project profile. The fallback
TOOLING_SHA is not the authority when TOOLING_FROM_SERVICE is enabled.

Keep `DASHBOARD_ORIGIN` set to the HTTPS site origin for CORS, and set
`DASHBOARD_BASE_PATH` to the deployed Pages app path, including its trailing slash.
For this repository that is `https://combustrrr.github.io/code-analysis-dashboard/`,
so OAuth success and error redirects return to the app rather than the account root.

The GitHub App may be installed on selected service-owned or customer-approved
organizations/accounts. GitHub installation scope is the outer repository boundary;
the Worker never accepts a browser-supplied organization or repository name as
authority.
Its credentials are stored in Cloudflare using the canonical GITHUB_* production
bindings; the Worker uses those bindings in application mode. Never put App keys,
OAuth secrets, session keys or vendor credentials in browser code, logs or docs.
Consult worker.mjs and wrangler.jsonc before changing bindings. App installation or
permission changes require GitHub's approval flow; never install it without the target
owner's explicit approval.
The sign-in redirect deliberately sends no OAuth `scope` parameter. The user token is
used for identity and GitHub's read/write/admin permission checks. A repository-scoped
central App token reads the trusted project registry and Actions readiness, checks
collaborator membership, and serves reports. Launch admission uses the signed-in user's
server-held token only for read/permission checks and is refused without current
collaborator access. Analysis tokens request read-only Actions and contents access.
Setup tokens are minted for one server-resolved repository with only `contents: write`
and `pull_requests: write`; application code further restricts them to the dedicated
setup ref, managed workflow path, and setup PR. The App does not request Workflows
permission. Accept the installation permission update before live setup verification,
and treat every scope change as an authorization-boundary change.

An opted-in PR ratchet uses a separate one-repository token with `issues: write`,
`checks: write`, and `security_events: write`. The Worker first verifies active admission,
same-repository PR ownership, and exact head/base SHAs. Scanner and source-executing jobs
never receive this token. Fork PRs and stale identities fail before any write.


Pages builds with VITE_APPLICATION_MODE=repositories and the matching
VITE_LAUNCH_ENDPOINT. The Worker origin must match the configured dashboard origin.
Only an explicit `vite build --mode fixtures` test build may omit VITE_LAUNCH_ENDPOINT
and use the static `data/index.json` contract. Normal and repository builds fail closed when
the Worker endpoint is missing and exclude the checked-in `public/` report fixtures.
`worker-deploy.yml` validates pull requests and deploys the Worker plus Durable Object
migrations only from trusted `main` using the `production` Environment. Pages remains a
separate deployment in `pages.yml`.

Read [dashboard access](../operations/DASHBOARD-ACCESS.md) before changing authorization.
Project configuration is versioned in the execution-host registry; dashboard APIs do
not admit an onboarded repository into analysis merely because a setup PR exists. Scan
requests remain limited to the reviewed central registry and require current collaborator
access.
Current reports are served through the Worker/R2 path and require the
independent `REPORT_ACCESS=collaborators` policy. Public GitHub Releases and Actions
artifacts may still expose scanner outputs; this is not complete Trust Lab-only
confidentiality. Owner login and launch are verified; a second collaborator live login
remains deliberately deferred. See [production readiness](../operations/PRODUCTION_READINESS.md).
