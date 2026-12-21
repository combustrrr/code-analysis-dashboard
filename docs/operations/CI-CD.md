---
title: CI and CD
description: Repository validation, protected promotion, and production deployment paths.
---

# Continuous integration and delivery

## Scope

The repository uses one general CI workflow and three narrowly scoped CD paths.
CI never receives deployment or scanner-vendor credentials. Deployment credentials
remain confined to their protected jobs and environments.

CodeRabbit advisory collection starts only from a completed `CodeRabbit` check run
owned by GitHub App ID `347564`. The collector resolves the check's exact head SHA
to exactly one open, same-repository pull request before any vendor or publication
credential is made available. Comment text and actor display names are not trusted
as an authorization boundary. For this public repository, CodeRabbit's OSS review
does not require a paid service token. The refresh collector reads the resulting
same-repository review and check metadata with the scoped GitHub Actions token.
CodeRabbit may still mark the automatic check `SKIPPED` under its hosted OSS
eligibility policy. On 2026-11-04 it reported that automatic reviews require ten
repository stars. A maintainer can use the check comment's **Trigger review** action
or post the static `@coderabbitai review` command; the resulting completed App check
then enters the same exact-head evidence path. Do not treat the initial skipped check
as a completed review. Automatic reviews are deliberately scoped to pull requests
targeting `main`; pull requests targeting other branches require a manual review
request. Completed same-repository reviews are retained as pull-request overlays
regardless of target branch, and the `overlay_only` boundary keeps them out of
canonical branch publication.

Pull requests targeting `main` use the provider-independent Pluggable AI Review Gate in
the authoritative [engineering-change policy](../governance/ENGINEERING-CHANGES.md).
Codex, CodeRabbit, Copilot, and Qodo may provide exact-head external review, while the
repository-owned governed reviewer or a structured Local Adversarial Review prevents
hosted quota from becoming a merge dependency. All valid findings remain actionable;
none of these routes replaces deterministic checks or maintainer approval.

The optional secret-backed hosted Claude workflow runs automatically only for pull
requests whose head repository is this repository. Fork pull requests use the
credentialless deterministic gates and another Pluggable AI Review Gate route. Comment
invocations remain restricted to repository owners, members, and collaborators.

Maintainers may also run a subscription-authenticated Claude Code CLI review locally,
using the exact pull-request diff and a bounded model/effort setting, then include its
sanitized findings in the selected review evidence. This local aid is optional and is
never a required credential, workflow, or merge gate; do not add the CLI OAuth token or
an API key to GitHub Actions for this purpose.

## Continuous integration

`.github/workflows/ci.yml` runs on every pull request and every branch push. This gives
each pushed commit a credentialless repository result before or after a pull request is
opened. Concurrency cancels an older run for the same branch when a newer commit arrives;
it does not substitute the newer result for the exact head that is eventually reviewed.
Its independent jobs validate:

- Python service and scanner-contract tests;
- generated workflow and workflow-security policy;
- deployment isolation contracts;
- launcher authentication, report, and durable-queue behavior;
- locked UI installation and production dependency audit; and
- UI unit tests, TypeScript validation, production build, clean-checkout
  Playwright workspace acceptance, and authenticated access acceptance.

The browser fixtures are generated from a tracked, bounded script into an ignored
test-only directory. Production builds use a separate static directory and cannot
copy report fixtures into Pages output.

CI runs the functional Playwright contract on hosted Ubuntu. Pixel baselines remain
a fixed-host check because text rasterization varies across ephemeral GitHub runners;
the cross-runner visual-regression gate remains tracked in issue #159. Failed browser
runs upload bounded `test-results/` diagnostics for seven days.

The issue-detail acceptance test protects panel-local scrolling, stable page position,
deep links, and focus restoration. The panel resets to its top only when the selected
issue route changes. A later asynchronous detail/source response must not schedule a
second reset after the panel becomes interactive; this removes hosted-runner timing
dependence without retrying or weakening the protected behavior.

The final `CI` job succeeds only when every lane succeeds. Scanner-relevant branch pushes
also run `14-scanner-compatibility.yml`; pull requests run that check for every diff so
branch protection always receives its stable result. Both workflows are read-only and
receive no vendor, publication, or deployment credential. Branch protection requires
the aggregate `CI` status together with `Scanner compatibility` before ordinary pull
requests can merge.

SonarQube Cloud automatic analysis is the single Sonar analysis method for this
repository. It analyzes pull requests and `main` commits outside GitHub Actions. Do not
add a concurrent CI-based SonarScanner job: SonarQube Cloud rejects CI analysis while
automatic analysis is enabled. For each pull request and merged `main` commit, inspect
the quality-gate conclusion plus linked new issues and security hotspots for the exact
SHA. A passing gate is analysis evidence, not human or AI approval. Documentation-only
diffs may report zero new-code coverage without failing because they add no executable
lines; the gate conclusion and linked issues remain authoritative for that analysis.

The project uses a 30-day rolling new-code definition because automatic analysis does
not supply a meaningful `sonar.projectVersion`; a `previous_version` definition would
otherwise keep historical issues classified as new indefinitely. This period implements
clean-as-you-code gating only. It does not delete, accept, resolve, or hide overall
findings, whose reconciliation remains tracked in issue #205. A maintainer may reconcile
the setting with `sonar-governance.yml`. That workflow is manual, runs behind the
protected `production` environment, checks out only the default-branch helper, reads the
existing `SONAR_API_TOKEN`, retains secret-free success or failure evidence, and attempts
best-effort restoration of both previous settings if the provider's required two-step
update fails partway. If evidence reports incomplete restoration, inspect and reconcile
both settings before relying on the new-code policy. Values must remain between 1 and 90
days.

Hosted reviewers are open-pull-request reviewers rather than branch-commit scanners.
Every material commit receives CI feedback when pushed; once proposed to `main`, record
one exact-head Pluggable AI Review Gate route. Do not represent a branch push as reviewed
before actual PR evidence exists. CodeRabbit evidence remains a separate optional overlay.

### Feedback stages

| Stage | Required feedback | Meaning |
| --- | --- | --- |
| Local change | Focused tests and the documented repository baseline | Developer feedback before push; not hosted evidence |
| Branch push | `CI`; `Scanner compatibility` when scanner surfaces changed | Exact pushed-commit compatibility without credentials |
| Pull request | Required CI/Pyright, compatibility, dependency, workflow/security/catalog, Playwright/accessibility and Sonar gates; one Pluggable AI Review Gate route | Proposed-merge evidence for the exact head |
| Protected `main` | CI, Sonar automatic analysis, applicable Scorecard/tooling workflows | Post-merge release/deployment readiness evidence |
| CD | Scoped Pages, Worker, tooling, or release workflow | Destination-specific validation and deployment evidence |

## Continuous delivery

| Changed surface | Workflow | Destination |
|---|---|---|
| `analysis-ui/**` | `pages.yml` | GitHub Pages production environment |
| `analysis-launcher/**` or queue contract | `worker-deploy.yml` | Cloudflare Worker production environment |
| Scanner workflows, coordinator/reusable definitions, launcher control plane, profiles, adapters, or pins | `15-tooling-rollout.yml` | Protected immutable tooling and workflow-definition promotion PR |

Pages builds the application without report assets and retains the current asset list
from up to twenty preceding successful deployments. This bounded compatibility window
keeps lazy-loaded chunks available to browser tabs that still hold a recently cached
application shell. Historical artifacts can expire or be removed independently; the
retention step records and skips those unavailable runs instead of blocking publication
of the newly validated application. Worker deployment runs tests, deployment validation,
and a Wrangler dry run before the production job. Tooling changes pass compatibility
tests and are adopted through an exact-head promotion instead of being executed directly
from an unvalidated commit.
The protected PR advances `tooling_sha` and the independently recorded
`workflow_definition` revision/digest as one compatible pair. Runtime compares the local
coordinator and reusable definitions with that approved identity before scanner jobs run.
The protected reconciler creates a lightweight `tooling-approved/<tooling_sha>` tag only
for the adopted commit and rejects an existing tag that points anywhere else. The tag is
an auditable immutable marker and rollback reference; it is not the coordinator's
configuration source. Every initial or recovery wake dispatches the coordinator on the
protected default branch. The run's exact `GITHUB_SHA` is the authoritative
`.github/code-analysis/projects.json` revision, and the claim gate hashes the governed
executable surface at that revision against the request's promoted workflow-definition
digest. Scanner, source-snapshot, and publisher checkouts remain pinned to the request's
immutable `tooling_sha`. A configuration-only promotion can advance the default-branch
SHA without changing executable identity; an unpromoted executable change leaves the
durable request unexecuted for recovery rather than weakening provenance.
A rollout PR is pinned to the default-branch head it was created from. When the default
branch advances before that PR merges (for example when the 30-minute wait expires), the
reconciler closes the superseded PR and opens a fresh one for the new head; it never merges
or edits a rollout whose pin is not the current head, and the immutable rollout branch and
approved tags are left in place. Before this behavior a left-over rollout PR stopped every
later reconciliation with a review-required error, so executable changes were never promoted
and analyses failed with `workflow_provenance_invalid`.
The isolated `approved_ref` reconciliation job verifies the already-adopted pin before
candidate scanner benchmarks run, so a failed candidate cannot remove or advance the
last known-good runtime ref. It may create a missing lightweight tag but never updates or
deletes an existing ref.
The coordinator also caps its internal target JSON at 64 KiB. The complete strict v6
request is transported once in a standard-library gzip/base64 envelope with an explicit
uncompressed length and SHA-256 digest, preventing large repository-profile evidence
from exceeding the runner process-environment limit. Envelope validation failure is a
terminal request failure; operators must not bypass it by dropping identity or digest
fields.
Queue recovery never rewrites those immutable fields. The Worker returns retry-specific
`claimed_channels` beside the original intent, and the coordinator accepts only a canonical
subset of the digest-bound `requested_channels`. Rejections expose a non-secret validation
code and field path. The completion job writes the fenced failed queue state first and then
returns a non-zero exit code, keeping the Actions conclusion consistent with the request state.
The publisher computes analysis keys only for inventory rows bound to a durable request.
An unrequested discovered branch or PR remains visible inventory but cannot execute;
a requested row missing canonical v6 scan identity fails closed instead of receiving an
inferred identity.
For every requested canonical scan, publication also fails closed unless the validated
target matches the request's exact scan key and both its immutable manifest and the
selectable scan index are written. The coordinator consequently records the durable
request as failed when artifact collection or index publication fails; a zero-target
publisher result cannot be reported as successful completion. CodeRabbit-only overlays
remain isolated from this canonical-report rule and cannot replace a branch report.

Documentation-only changes run CI but do not trigger a production deployment.

The governed AI pilot spans the Worker broker, `reusable-vendor.yml`, report schema, and
UI. Deploy the Worker first with provider mode disabled, then promote the immutable
tooling/workflow definition, then deploy the UI. Do not enable BYOK mode until the exact
model has current reviewed pricing and the fixed endpoint host is allowlisted. Roll back
by disabling the channel/provider mode first; retain the Phase 2B Durable Object migration
and cost ledger.

Phase 3B onboarding spans a new SQLite Durable Object, Worker authorization/write
boundary, generated `reusable-onboarding.yml`, and Pages UI. Deploy the Durable Object
migration and Worker first, promote the immutable tooling revision second, approve the
GitHub App Contents/Pull requests write permission update only for intended
installations, and deploy the UI last. A stale or unpromoted tooling pin blocks preview;
do not work around it with a branch name. Roll back UI/routes and revoke the two App
write permissions before reverting application code; retain the Durable Object class
while stored policies or receipts exist.

Four-role RBAC and Viewer isolation spans the Worker policy and route gates, the
`EnterpriseTenancyStore` records, and the Pages UI. It adds no Durable Object class or
migration. Deploy the Worker first and the UI last. This change touches both `analysis-launcher/` and `analysis-ui/`, so one merge to `main` starts `worker-deploy.yml` and `pages.yml` together, and the two workflows do not wait for each other. To keep the Worker first, land the Worker and UI changes as two sequential merges (or run the Worker deploy first), and merge the UI only after the Worker deployment has finished and been verified. Before the Worker deploy, set
`LEGACY_GITHUB_INSTALLATION_IDS` (comma-separated decimal GitHub App installation IDs, not
credentials) to every installation that already serves the seed tenant, including the
installation of each admitted repository; otherwise the seed organization's admission,
dynamic report, and onboarding policy, preview, and setup routes return
`403 organization_installation_scope_required` and the onboarding repository list omits the
missing installation. `worker-deploy.yml` runs a plain `wrangler deploy` without
`--keep-vars`, and whether a deploy removes a variable that exists only in the Cloudflare
dashboard has not been verified, so confirm after the deploy that the value is still set.
After the Worker deploy, a Platform Admin must promote the intended seed administrators to
`org_admin` and demote read-only members, because the earlier foundation stored every
non-allowlisted seed member as `developer`. Verify the deployed Worker first, then deploy the
UI and verify it against that Worker; a build or merge is not live verification. Rollback and
its consequences are in
[ADR-0020](../decisions/0020-four-role-rbac-and-viewer-isolation.md).

## Scheduled maintenance health

`maintenance-health.yml` is an operational monitor rather than a deployment path. It
uses only the repository-scoped `GITHUB_TOKEN` with Actions, Checks, Contents, Pull
requests read access plus Issues write access for one owned alert. It checks the policy
in `config/code-analysis/maintenance-policy.json`, retains a JSON snapshot, and
distinguishes launcher execution from update-candidate validation, merge, and tooling
adoption. Scanner and publication credentials are not available to this workflow.

Actions lanes use workflow-run cadence evidence. Because native Dependabot scheduling
does not create an Actions run, its weekly candidate creation is recorded as candidate
cadence evidence; absence remains a visible missing signal. Closed historical candidates
are not carried forward as the outcome of a later no-op cycle, while unresolved open
candidates remain actionable.

The monitor is triggered both by completed scanner-update/tooling-rollout workflows and
by an independent daily schedule. Workflow-run triggers are accepted only from this
repository's default branch; the monitor still evaluates failed runs so broken
maintenance does not disappear from operational evidence. A blocked candidate
inside its triage window is `in_progress`, never fully healthy, but does not alert
yet. An actionable
`needs_attention` snapshot reconciles a single marker-owned
`[maintenance-health]` issue while the monitor run remains green when evaluation,
snapshot retention, and alert publication all completed successfully. This keeps an
operational finding distinct from an implementation failure. When no actionable breach remains, the monitor closes
that issue. Required CI and Scanner compatibility checks remain authoritative;
monitoring never merges a pull request or weakens branch protection.

## Failure and rollback

- A failed CI lane blocks the aggregate `CI` status; do not bypass it for an ordinary PR.
- A failed Pages or Worker validation job prevents its deployment job from starting.
- A failed tooling or workflow-definition validation retains the previously adopted
  compatible pair. New admissions never substitute the unapproved main definition.
- Roll back application or Worker changes by reverting the responsible commit and
  allowing the corresponding scoped CD workflow to validate and redeploy it. A revert touching both
  `analysis-launcher/` and `analysis-ui/` starts both workflows together and `worker-deploy.yml` has
  no manual trigger, so for the RBAC change use two sequential merges (Worker, then UI) or an
  operator-run deploy to keep the Worker first, and merge the UI only after the Worker deployment
  has finished and been verified, because the two workflows do not wait for each other.
- Roll back scanner tooling through the documented procedure in
  [scanner maintenance](SCANNER-MAINTENANCE.md); never relabel old evidence.
- Rolling the Worker back to the pre-RBAC foundation (`e0efddd2f84420ed7169a21eaeaf6b3989c9577d`)
  removes the role gates and Viewer isolation, the facade denials, the installation binding, and
  the member routes, while leaving the stored tenancy and audit records in place; no seed-organization
  or installation binding remains, so the registry and static reports are limited only by read
  access to the execution repository, and onboarding, dynamic reports, and admission only by the
  user's live GitHub installation and repository permissions, including repository administration. Prefer rolling
  forward with a fix; see [ADR-0020](../decisions/0020-four-role-rbac-and-viewer-isolation.md)
  for the exact behavior and interim precautions.

## Verification

For each change, retain the CI run URL and any applicable Pages, Worker, or tooling
promotion run. After deployment, verify the public Pages response and the relevant
application health/readiness behavior rather than treating a successful build alone as
production proof.

## Construction-state reset

The manual `Execution backbone cutover` workflow has two owner-approved cleanup
operations. `clear-onboarding` deletes the complete storage of the exact
`OnboardingStore` Durable Object ID supplied to the run. `clear-scheduled-runs` pauses
admission, clears queued/active control-plane work and deduplication indexes, and
resumes admission. Neither operation deletes published R2 reports or GitHub Actions
artifacts. The existing `reset` operation is broader and also deletes current reports;
do not use it for onboarding or pending-run cleanup alone.
