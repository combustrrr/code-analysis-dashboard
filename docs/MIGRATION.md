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
- No scanner workflow, credential, report publication, or dashboard runtime is copied
  into an upstream/product repository.
- Source-executing jobs use the configured immutable tooling revision and do not receive
  vendor or publication credentials.
- Scheduled update launchers and maintenance outcomes are separate. The versioned
  maintenance policy monitors launcher freshness, candidate validation, and immutable
  tooling adoption; it does not replace required checks or authorize a source write.
- Preferred-branch analysis launches require one explicit Fast Path action. The Worker
  applies the operator-configured default scanner policy and resolves the immutable
  revision before admission. Non-default revisions or channels use the separate
  revision -> scanners -> exact-SHA review custom wizard. The `analysis-request-v4` envelope pins the
  configured project, selected SHA, tooling/profile digests, requested channels, actor,
  and idempotency key; 202 is accepted/preparing, not complete.
- Accepted project/SHA analyses are dispatched immediately and may run concurrently.
  Active duplicates atomically merge missing channels. Each channel claim has a generation
  and opaque lease token, heartbeat renewal, and stale-finalizer rejection. Publication is
  serialized per project and an older analysis cannot replace a newer accepted revision.
  A best-effort wake follows durable admission; scheduled recovery claims accepted work only.
- Each configured repository keeps one current source-only report and at most one
  separately keyed current PR overlay (project, PR, head repository/SHA, base SHA,
  tooling, profile). Same-SHA runs replace only successfully validated selected
  channels; matching channel evidence is reused unless **Run again** is requested.
- No scanner feedback is written to analyzed sources, including the connected
  self-analysis target. Public Actions artifacts remain accessible outside the
  authenticated dashboard; this migration does not make them confidential.

## Storage Boundary

- GitHub Actions executes scanners and dispatch/reconciliation workflows.
- Cloudflare R2 stores current report manifests, compressed report shards, and temporary
  producer artifacts under `temp-runs/`.
- The current manifest references the source-only report and optional PR overlay;
  overlay content is stored in its own content-addressed asset and fetched only when
  named in the current manifest. Superseded report/overlay assets are deleted only after
  the replacement manifest is committed.
- The `temp-runs/` prefix has a one-day lifecycle rule; the Worker enforces 100 MB asset
  and 900 MB compressed-manifest limits.
- Cloudflare KV stores report service state. The SQLite-backed Durable Object stores
  OAuth exchanges, encrypted grants/session metadata, concurrent analysis records,
  channel leases, and duplicate-suppression state. GitHub Releases are not used for admission.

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
6. Deploy the Worker/report reader and trusted workflows before exposing the matching
   UI. Retain backward reading of `analysis-current-v1` manifests through the first
   valid new publication. Preserve the exact Worker version and Pages run in the change
   or release record for each cutover.
7. Do not retire an active host or alter an upstream repository without separate,
   explicit authorization.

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

## Storage Key Compatibility

New KV and R2 writes are qualified as `repositories/<owner>/<repo>/...` to prevent
projects in different execution repositories from colliding. Public report routes and
manifest schemas remain unchanged. Readers try the qualified key first and then the
legacy unqualified key for ordinary manifest/state reads, so existing configured
projects continue to work while their next normal reconciliation publishes qualified
objects. Threat-report asset reads require the immutable asset to be present under the
qualified key; a legacy-only asset is not served.

The migration is write-forward, not a bulk copy: legacy objects are not fabricated or
deleted automatically. A repository that never republishes remains legacy-backed for
the reads that support fallback. Operators should confirm a successful qualified
publication before removing legacy objects. The current repository identity is used
directly; runtime repository remapping is not part of the storage migration.
Roadmap proposals are documented in [roadmap/ROADMAP.md](roadmap/ROADMAP.md) and are not current
deployment requirements.
