# Migration and Deployment Boundaries

This file defines migration and cutover constraints. The deployed design is maintained in
the [system overview](architecture/SYSTEM_OVERVIEW.md), with acceptance evidence in
[production readiness](operations/PRODUCTION_READINESS.md).

## Current Boundary

- `combustrrr/code-analysis-dashboard` owns scanner execution, orchestration, current
  reports, the Pages application, and the Cloudflare Worker.
- `combustrrr/Agentic-Kibana` is the active read-only external source project for this
  service instance. `ARYDESTROYER/Kavach-AgenticSOC` is deferred pending the explicit
  upstream-owner onboarding and provider prerequisites tracked in issue #194.
- No scanner credential, report publication authority, or dashboard runtime is copied
  into an upstream/product repository. An explicitly approved Setup PR may add only the
  credentialless managed profile workflow pinned to promoted tooling.
- Source-executing jobs use the configured immutable tooling revision and do not receive
  vendor or publication credentials.
- Scheduled update launchers and maintenance outcomes are separate. The versioned
  maintenance policy monitors launcher freshness, candidate validation, and immutable
  tooling adoption; it does not replace required checks or authorize a source write.
- Preferred-branch analysis launches require one explicit Fast Path action. The Worker
  applies the operator-configured default scanner policy and resolves the immutable
  revision before admission. Non-default revisions or channels use the separate
  revision -> scanners -> exact-SHA review custom wizard. The `analysis-request-v6` envelope pins the
  configured project, canonical `(repo_id, branch_name, pr_number, head_sha)` identity,
  scan and slot digests, tooling/profile/catalog/plan/capability digests, requested channels,
  actor, and idempotency key; 202 is accepted/preparing, not complete.
- Accepted project/SHA analyses are dispatched immediately and may run concurrently.
  Active duplicates atomically merge missing channels. Each channel claim has a generation
  and opaque lease token, heartbeat renewal, and stale-finalizer rejection. Publication is
  serialized per project and an older analysis cannot replace a newer accepted revision.
  A best-effort wake follows durable admission; scheduled recovery claims accepted work only.
- Each configured repository keeps immutable scan-key-qualified reports and a bounded
  scan index identifying the preferred-branch report and selectable branch/PR reports.
  PR overlays remain inside their exact scan scope. Same-SHA runs replace only successfully validated selected
  channels; matching channel evidence is reused unless **Run again** is requested.
- No scanner feedback is written to analyzed sources, including the connected
  self-analysis target. Public Actions artifacts remain accessible outside the
  authenticated dashboard; this migration does not make them confidential.

## Storage Boundary

- GitHub Actions executes scanners and dispatch/reconciliation workflows.
- Cloudflare R2 stores immutable `analysis-report-v1` manifests, compressed report shards, a bounded
  `analysis-scan-index-v1` per project, and temporary
  producer artifacts under `temp-runs/`.
- Each scan manifest references its source report and optional PR overlay;
  overlay content is stored in its own content-addressed asset and fetched only when
  named in the current manifest. Superseded report/overlay assets are deleted only after
  the replacement manifest is committed.
- The `temp-runs/` prefix has a one-day lifecycle rule; the Worker enforces 100 MB asset
  and 900 MB compressed-manifest limits.
- Cloudflare KV stores report service state. The SQLite-backed Durable Object stores
  OAuth exchanges, encrypted grants/session metadata, concurrent analysis records,
  channel leases, and duplicate-suppression state. GitHub Releases are not used for admission.
- A separate tenant-keyed SQLite `AiGovernanceStore` Durable Object stores per-scanner
  envelope-encrypted BYOK slots, atomic budget aggregates, and a value-free cost ledger.
  It does not reuse session crypto. Its single Phase 2C provider route requires an active
  scoped reservation, claims each attempt once, and never returns decrypted credential
  material.
- `OnboardingStore` (migration `v3`) stores installation-level default policies and
  repository-level setup receipts. It stores no installation token or source content.

### Construction-state deletion

When the owner explicitly chooses to discard construction-state onboarding and pending
analysis work, use the manual `Execution backbone cutover` workflow. The
`clear-onboarding` operation requires the exact 64-character Durable Object ID from the
Cloudflare `OnboardingStore` namespace and deletes that object's complete storage after
an explicit confirmation. It does not delete GitHub setup branches or pull requests,
R2 reports, Actions artifacts, Worker secrets, sessions, or unrelated Durable Objects.

Use `clear-scheduled-runs` separately. It pauses admission, resets queued/active
control-plane work and its deduplication indexes, then resumes admission. Completed
analysis history and published reports remain available; the operation does not delete
R2 or GitHub Actions artifacts. Do not use the broader `reset` cutover operation unless
current reports are also intentionally being deleted.

## Change Rules

1. Change service code, workflows, profiles, or documentation only in this repository.
2. Preserve source repository, target revision, workflow run, attempt, and tooling
   provenance across changes.
3. Generate workflows 11 and 12 with `generate_source_workflow.py`.
4. Run service tests, workflow audit, launcher tests, and relevant UI checks before
   deployment.
5. Treat a green maintenance launcher as orchestration evidence only. Verify the
   maintenance-health snapshot and resolve blocked, stale, or incomplete candidates
   before declaring the update lane healthy.
6. Deploy the Worker/report reader, trusted workflows, and UI as one v6 cutover. For the
   governed AI pilot, deploy the disabled-by-default Worker broker before promoting the
   vendor workflow and UI; enable a live provider only in a separate reviewed operation. The
   Worker rejects v4/v5 requests and unqualified report reads; there is no compatibility
   window. Preserve the exact Worker version and Pages run in the change or release record.
7. Do not retire an active host or alter an upstream repository without separate,
   explicit authorization. Setup PR creation is that repository-specific proposal
   boundary; merge and analysis admission remain separate owner/reviewer decisions.

## Phase 4B deployment and rollback

Deploy the canonical report reader before accepting identity-bound
`external-sarif-envelope-v1` artifacts. Customer CI retains every vendor credential and
uploads only the bounded SARIF artifact plus its exact v6 identity envelope; no source-
executing platform job receives a vendor credential. Enable a declarative connector only
after its immutable runtime, reviewed egress host, exact applicability, and isolated BYOK
slot pass the connector audit.

Rollback by disabling the external SARIF admission channel and removing active connector
documents while retaining the reader fields for already-published reports. Existing
external findings remain explicitly labeled `external_sarif`; they must never be
reclassified or re-exported as platform deterministic findings. No storage migration or
credential copy is required for rollback.

## Phase 3B deployment and rollback

Deploy the `OnboardingStore` migration and Worker reader/routes before the Pages UI.
Promote the immutable tooling revision containing `reusable-onboarding.yml` before
allowing setup previews, then approve the GitHub App Contents and Pull requests write
permission update for the intended installations. Verify discovery, exact diff, setup PR
creation, and idempotent reuse against a selected canary repository. Do not treat an
installation or open Setup PR as analysis admission.

Rollback by disabling/reverting the onboarding UI and routes, then revoking the two App
write permissions. Keep migration `v3` and its class definition deployed while stored
policy/receipt data exists; deleting the class is a separate destructive migration.
Existing setup branches and PRs are repository-owned Git history and are not deleted by
the service rollback.

## Phase 3C deployment and rollback

Deploy the Worker admission routes/store reader and queue scope fence before promoting
the coordinator and generated source workflows, then deploy the UI. Admit a canary only
after its Phase 3B workflow is merged. Verify default/branch/PR/SHA resolution, distinct
strict-v6 identities, credential-free scanner jobs, report access, revocation, BYOK
revocation, and explicit deletion/tombstoning. Installation removal is reconciled on use;
there is no webhook dependency.

Rollback by disabling new admissions, revoking active scopes, stopping the coordinator,
and reverting UI/workflows/Worker in reverse order. Keep the Durable Object class and
tombstones deployed. Do not delete reports as part of rollback; deletion is a separate
administrator-confirmed destructive operation.

## Four-role RBAC and Viewer isolation deployment and rollback

This change adds no Durable Object class and no storage migration. The existing
`EnterpriseTenancyStore` gains fields on first observation: a seed-organization member's
`repository_access` is written at enrollment and, for an existing member, on the next
tenant-context resolution (any request or bootstrap) that observes a different value of that
member's own read access to the execution repository, so a seed administrator stored before
this change has none until then and does not count as an actionable Org Admin for last-admin
protection until `usable:true` is recorded; a removed Platform Admin's stored seed row is
demoted once to `viewer` with `platform_admin_demoted_at` and a
`platform_admin_membership_demoted` audit event; and `installation:{id}` ownership keys are
written on organization creation and on the seed backfill, with the index healed from
organization records created before it existed. Roles already stored are never re-derived: the
earlier foundation stored every non-allowlisted seed member as `developer`, and a first-seen
seed user is enrolled once from their repository permission (administrator to `org_admin`,
write to `developer`, otherwise `viewer`).

Deploy the Worker before the Pages UI. This change touches both `analysis-launcher/` and `analysis-ui/`, so one merge to `main` starts `worker-deploy.yml` and `pages.yml` together, and the two workflows do not wait for each other. To keep the Worker first, land the Worker and UI changes as two sequential merges (or run the Worker deploy first), and merge the UI only after the Worker deployment has finished and been verified. Set `LEGACY_GITHUB_INSTALLATION_IDS` to every
installation that already serves the seed tenant before the Worker deploy, confirm it persists
across the deploy, and afterwards have a Platform Admin promote the intended seed
administrators and demote read-only members through the audited member routes. See
[CI/CD](operations/CI-CD.md) for the order and
[ADR-0020](decisions/0020-four-role-rbac-and-viewer-isolation.md) for the contract.

Rollback is a revert of this change to the pre-RBAC foundation (`e0efddd2f84420ed7169a21eaeaf6b3989c9577d`),
Worker first and then the UI. `worker-deploy.yml` deploys only on a push to `main` (validation also
runs on pull requests) and has no manual trigger, while `pages.yml` has a manual trigger, so a single
revert touching both areas starts both workflows together; use two sequential merges (Worker, then
UI) or an operator-run deploy of that SHA to keep the order, and merge the UI only after the Worker
deployment has finished and been verified, because the two workflows do not wait for each other. That restores `pull`-based launch and removes the role gates,
Viewer isolation, the facade denials, the installation and seed-organization bindings, the
member routes, and the last-admin and demotion logic. Stored organizations, memberships,
`repository_access`, `platform_admin_demoted_at`, installation ownership keys, and audit events
are left in place and not interpreted (the earlier audit listing returns the new event types as stored), except that the earlier Worker's seed enrollment rewrites the role
of an active seed row (an allowlisted Platform Admin becomes `platform_admin` whatever role it held,
and a non-allowlisted `platform_admin` row becomes `developer`; see ADR-0020), so re-check those
members' roles after a roll-forward, and review any member first seen during the rollback, who is
stored as `developer` and is not re-derived (a repository administrator needs promotion to
`org_admin`, a read-only user demotion to `viewer`). Do not delete the records as part of rollback, so a later
roll-forward resumes from them. No in-repository control preserves Viewer isolation on the
earlier Worker, so prefer rolling forward with a fix. On the earlier Worker any collaborator with
`pull` access can launch, and an active member of any organization, including a Viewer, is no longer
refused the seed routes by organization (the registry and static reports still require read access to
the execution repository, while onboarding, dynamic reports, and admission are bounded only by
that user's live GitHub installation and repository permissions, including repository
administration, with no execution-repository requirement); until you roll forward, limit the
execution repository's collaborator list, installation access and administration rights, and
organization membership as ADR-0020 describes.

## Organization-scoped admission and reports

No storage migration or Durable Object class is added. The admission index
(`admitted:{organization}:{installation}:{repository}`) is written on the first admission
request of an organization, so a repository admitted before this change is not listed in
`GET /api/organization-projects`. Re-admitting it is not a harmless backfill: `admit` creates a
new admission generation with a new digest, and stored reports carry the earlier digest, so they
stay unreadable until the repository is scanned again. The production construction-state reset
removed earlier admissions, so no backfill is planned; admit repositories after this change and
the index is written with the admission. Existing admissions, their reports, and the seed
organization's reviewed registry are otherwise unchanged. Deploy the Worker and verify before the UI. Rolling back restores the seed-only
project, report, and admission gates, which is the safe direction; the index and its audit
events are left in place and ignored. See
[ADR-0021](decisions/0021-organization-scoped-projects-reports-and-admission.md).

## Frontend route cutover

The authenticated information architecture uses `#/projects`, `#/projects/:projectId`,
the project `issues`, `report`, and `run` routes, and the global
`#/settings/<overview|projects|integrations|provenance>?project=<optional-id>` workspace.
The former `#/settings?section=<section>&project=<optional-id>` shape is normalized with
`history.replaceState` during the compatibility window. Other legacy query hashes,
`#/activity`, `#/dashboard`, project-scoped settings, and the old custom-run route remain
removed. Opening projects, changing navigation, filtering, refreshing, and
downloading evidence never enqueue analysis. Only the explicit **Run analysis** action
can create a request.

## Strict Storage Keys

KV and R2 writes are repository-qualified under `repositories/<owner>/<repo>/...`.
Report manifests and assets additionally require `analysis-scans/<scan_key>/`; the
project discovery index is `analysis-scans/<project_id>/index.json`. Readers never try
unqualified keys or `analysis-current-*` objects. Missing scan identities, mismatched
manifest identities, and absent v6 objects fail closed instead of invoking a fallback.
Roadmap proposals are documented in [roadmap/ROADMAP.md](roadmap/ROADMAP.md) and are not current
deployment requirements.
