# Acceptance and remaining limitations

This document records deployment acceptance and remaining limitations. The UI/API rollout
is deployed; full scanner acceptance is not claimed. Stable boundaries are defined by the
[system architecture](../architecture/SYSTEM_OVERVIEW.md).

## Workflow annotation readiness

Before treating annotation evidence as complete, confirm the publisher has
`actions: read`, the report contains `workflow-annotation-evidence-v1`, and the
run ID and attempt match the admitted request. Permission, rate-limit, partial,
truncated, and unavailable states are limitations, never zero findings. Canary
acceptance must reconcile retained, correlated, excluded, and unavailable rows
with GitHub's visible annotations for the same run and attempt.
Confirm retained annotations redact Basic Authorization and labelled R2/S3-compatible
credential environment values. Because the GitHub check-run annotation API does not
provide step identity, confirm every retained record carries an explicit unavailable
step-provenance reason rather than an unexplained null.

Verified: product/service separation, current-release storage, exact producer/source
provenance, login/launch/report round trip, no-source-write behavior for the two active
configured projects, validated update adoption, combined issue filters,
source details, charts/themes/mobile navigation, connection verification, configuration
preview/confirmation, retry behavior and login/logout/revocation regression coverage.

The deployment secret contract is centralized in
`config/secret-manifest-v1.json`. CI rejects undeclared workflow secrets, secrets used
as ordinary variables, production credentials entering source-executing jobs, required
Worker binding drift, and tracked token/private-key-like content. Provider checks read
names only. `WORKER_API_TOKEN` has a transition-probed, stdin-only dual-store rotation
procedure documented in `SECRET-MANAGEMENT.md`. The procedure is operator-triggered;
there is no unattended rotation schedule. The 2026-11-01 deployment proved the
contract, required secret names, and Worker deployment, but did not prove that a live
coordinated token rotation occurred. A same-named `WORKER_API_TOKEN` is also present in
the GitHub `production` Environment even though the manifest designates the repository
secret and Cloudflare Worker secret as the authoritative pair. It is not consumed by
the current deployment workflow; canonical-scope enforcement, safe cleanup, and
scheduled rotation are tracked in issue #202.

Sonar's OSS plan accepts the project main branch, not arbitrary long-lived branches. The
service-owned Agentic-Kibana and dashboard scanner identities therefore use dedicated CI
projects whose Sonar main branch is set to the configured preferred branch before the
first analysis. Each admitted target must declare `ci_exact_revision`; the workflow
rejects any other Sonar analysis mode. These dedicated API-created projects are not
configured for Sonar Automatic Analysis. Upstream Kavach is absent from the active registry until issue #194 is
completed; do not delete or rewrite its existing Sonar branch history.

Still incomplete and intentionally deferred under issue #194: Kavach Sonar main-branch
onboarding and upstream repository-security-posture permissions. Inspect actual channel evidence rather than
workflow color. Unknown findings are unavailable, not zero; a valid partial report
remains useful and preserves the failed strict gate as evidence.

Owner login is verified; another accepted collaborator's live login is deferred.
Independent external-owner installation is not live-proven. Broad self-service abuse,
quota and provider entitlement acceptance must be assessed before expanding beyond
the current service-owned fork and self-analysis scope. Triage/suppression, SLA tracking, DAST/mobile
scanning and enforcement-mode blocking remain future work. Free hosting is not
unlimited usage. No automatic purchases, upstream writes or branch-protection
bypasses are authorized.

Phase 3B adds a bounded Setup PR path, not automatic analysis admission. Production
acceptance requires evidence that the intended installation approved Contents and Pull
requests write, discovery returned only server-authorized repositories, the diff pinned
the promoted tooling SHA, no default-branch write occurred, and a repeated request reused
the same open PR. Until that canary is retained, describe the flow as deployed but not
live-proven for arbitrary external organizations. The fixed analysis registry remains
the only source of executable/reporting targets.

Dashboard login does not privatize the public GitHub Release assets. Keep scanner
secret redaction and source/script credential isolation intact. See
[access](DASHBOARD-ACCESS.md) and [architecture](../architecture/SYSTEM_OVERVIEW.md).

## Smoke-test scope

The repository deployment checks cover service tests, workflow policy, launcher tests,
UI build/browser coverage, and configuration-level deployment validation. The live
anonymous check confirms that sign-in is visible and that an unauthenticated
project-integration request is denied; it is not a successful authenticated scan.
Playwright runs are serialized with one worker against a clean-checkout,
deterministically generated fixture plus a separately built authenticated-access
suite. They prove the checked-in browser contract is reproducible, but do not
validate concurrent browser workers or by themselves prove the deployed
Pages/Worker pair is healthy.

The governed AI reviewer is code-complete but its live external-provider path is not
production-accepted. Checked-in provider mode is disabled. Before claiming live AI review,
retain a real strict-v6 run showing DLP state, an active reservation, provider-reported
usage settlement, advisory-only report publication, and Coverage telemetry for the same
scan identity. The deterministic CI fixture proves contracts and failure behavior; it is
not evidence that a provider key, endpoint, billing account, or live model works.

Four-role RBAC and Viewer isolation is covered locally by the launcher, Worker, facade,
tenancy, and Playwright access and enterprise suites against mocked GitHub and Durable Object
bindings. That is not live evidence. Before claiming production acceptance, an authorized owner
must verify the merged SHA with real accounts, Worker first and then the frontend: a Viewer can
read evidence but is denied every non-GET application request (sign-out and active-organization
selection remain available), launch, onboarding, settings, and member
action; a developer can launch but not onboard or manage members; an Org Admin can run the
member lifecycle and cannot demote the last actionable Org Admin; a Platform Admin removed from
`PLATFORM_ADMIN_GITHUB_IDS` loses authority on the next request; each installation that serves
the seed tenant lists in onboarding and returns the status of an admitted repository, which
also confirms `LEGACY_GITHUB_INSTALLATION_IDS` survived the deploy; and a member of another
organization is denied the seed organization's projects and reviewed-registry reports. For
organization-scoped admission ([ADR-0021](../decisions/0021-organization-scoped-projects-reports-and-admission.md)),
also verify in a non-seed organization that an Org Admin admits a repository on the
organization's own installation, a Viewer and a developer list it through
`GET /api/organization-projects` and cannot admit, an installation of another organization is
refused with `403 organization_installation_scope_required`, and a dynamic report for the admitted
repository opens only through the organization's own installation. Record the SHA,
accounts' roles, and observed results.

External deployment verification remains outstanding where it requires credentials or
provider state: an authorized owner must validate the installed GitHub App, Worker
secrets and R2/KV bindings, Pages-to-Worker routing, and a real launch through
publication. The resulting source repository, target revision, workflow run and
attempt must be inspected before claiming external deployment success. Independent
external-owner setup and later registry admission remain outside the current live-proven
scope until the Phase 3B canary and a separately reviewed analysis admission are retained.
