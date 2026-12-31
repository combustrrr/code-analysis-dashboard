# Changelog

All material changes to official releases are recorded here. Entries follow
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) categories and the project
uses Semantic Versioning.

## [Unreleased]

- Fix repository revoke and delete, which failed with "BYOK slots could not be revoked" when no
  key had ever been stored. Explain refused membership and organization changes, and stop reporting
  server errors as an interrupted GitHub sign-in.

- Fall back to pinned, checksum-verified GitHub releases when the Maven mirrors cannot serve the
  Kotlin scanners.
- Update UI development dependencies and the IBM Plex Mono font; separate the organization name,
  role and initials in the switcher so its accessible name matches what is visible.
- Make two organization journeys completable from the UI. A Platform Admin can bind GitHub App
  installation IDs when creating an organization (without one, onboarding was always refused), and
  Org Admins and developers can start an analysis of an admitted repository from Projects (developers
  previously had no way to start one).
- Fix signed-in layouts that depended on which page was opened first: Members, Organizations and
  report pages keep the navigation sidebar on direct load and reload, the onboarding dialog dims
  the whole page and is centred, the administration forms are styled, and revision details no
  longer overlap.

- Add owner-confirmed construction-state cleanup for onboarding Durable Object data and
  queued/active analysis runs without deleting published reports or Actions artifacts.

### Added

- Scope repository admission, dynamic reports, and project listing to the active organization's
  own GitHub App installations: `GET /api/organization-projects` lists the repositories an
  organization admitted that the caller can still reach, admission requests are recorded in a
  bounded, audited, tenant-bound index, and the Projects page shows an "Organization repositories"
  section. See ADR-0021.

- Added four-role RBAC (`platform_admin`, `org_admin`, `developer`, `viewer`) evaluated by one
  central Worker policy, an Organization Admin member lifecycle (invite, assign, change role,
  revoke) with immutable audit events, last-actionable-Org-Admin protection, an audited demotion
  of a removed Platform Admin's stored seed row, and a Members page. Platform Admin authority
  remains live from `PLATFORM_ADMIN_GITHUB_IDS`. See ADR-0020.
- Added strict `finding-evidence-state-v1` lifecycle metadata, deterministic source
  classification, authorization-evidence-backed transition validation, repository triage
  projection, expiring accepted-risk decisions, and one fail-closed gate predicate shared
  by reports, SARIF, and PR feedback.
- Added observation, reproduced, confirmed, and incomplete counts plus evidence-state
  filtering across the workspace and JSON, Markdown, and PDF exports. Historical reports
  remain readable as incomplete evidence and are never inferred to be confirmed.
- Made per-finding provenance mismatches an explicit incomplete PR-gate result, bound
  triage projection to an exact SHA and scope, evaluated accepted-risk expiry consistently,
  and kept truncated full-report counts separate from retained-row counts.

- Added an identity-bound, size-bounded SARIF 2.1.0 evidence channel for findings
  produced in customer-controlled CI, with stable fingerprints and explicit external
  tool/version provenance in canonical reports and Coverage.
- Added a strict declarative vendor-connector contract requiring immutable runtime pins,
  exact repository-profile applicability, reviewed egress hosts, connector-specific
  non-exportable BYOK slots, and SARIF-only output.
- Added server-derived GitHub App organization/account discovery, installation-level
  onboarding defaults, immutable repository profiling, exact managed-workflow diff
  preview, and idempotent one-click Setup PR creation on a dedicated branch.
- Added six checksum-pinned, capability-gated Wave A2 scanners: PHPStan, Psalm,
  composer-audit, RuboCop, bundler-audit, and cppcheck, with sanitized native parsers,
  exact language/lockfile applicability, upstream attribution, and independent jobs.
- Added a catalog-driven enterprise scanner inventory that classifies all 158 proposal
  tools plus the governed platform reviewer into Active & Running, Ready to Unlock,
  Not Applicable, or Platform Roadmap using immutable repository-profile evidence.
- Added URL-backed domain and engine filters, deterministic not-applicable reasons,
  guided repo/runtime setup, and an admin-only per-scanner BYOK setup surface backed by
  the existing Phase 2B vault and fail-closed budget readiness contracts.
- Added provider-neutral `ai-finding-v1` and `agent-context-v1` contracts, bounded
  single-retry/quarantine behavior, stable six-part SHA-256 AI advisory fingerprints,
  and deterministic pre-egress secret/PII redaction. That Phase 2A slice introduced no
  provider, BYOK storage, or spend enforcement.
- Added one governed read-only AI reviewer pilot that composes pre-egress DLP, atomic
  reservations, an internal per-scanner BYOK broker, strict retry/quarantine, usage
  settlement, advisory-only report publication, and secret-free UI telemetry. Live
  external provider mode remains disabled by default; CI uses a deterministic fixture.

### Security

- Non-seed organizations reach dynamic reports and admission only through their own installation;
  a project ID that also exists in the reviewed registry is authorized as an admission and is
  never served from the registry path, and the reviewed registry and its static reports stay
  seed-only.

- Viewer sessions are read-only: every non-GET application request is denied server-side
  (sign-out and active-organization selection stay available), as are launch, onboarding,
  admission changes, and BYOK access, and repository `pull` permission no longer grants launch.
  Onboarding, admission, and dynamic report reads are bound to the active organization's
  server-resolved installation allowlist (`403 organization_installation_scope_required`), and
  project, report, and admission routes fail closed for non-seed organizations.
- Hardened browser navigation by rejecting non-HTTPS or credential-bearing scanner
  attribution URLs and invalid GitHub sign-in service endpoints. Fork pull requests can no
  longer enter the secret-backed hosted Claude review job, maintenance `workflow_run`
  handling is restricted to default-branch runs from this repository, and
  credentialless release builds no longer restore a mutable package-manager cache.
- Detect-secrets now excludes Git administrative metadata from its all-files walk while
  continuing to scan tracked source and fixtures, preventing `.git` state from entering
  finding evidence or inflating secret results.
- Upgraded Schemathesis to 4.36.3 and its hash-locked pytest runtime to 9.2.0. Snyk remains
  pinned to the latest stable 1.1309.1 release but is now fail-closed because that upstream
  bundle retains vulnerable semver 7.5.2; no unsupported transitive override is used.
- External SARIF ingestion rejects malformed schemas, mixed scan identities, path
  traversal, oversized or digest-mismatched artifacts, while connector validation rejects
  command fields, mutable runtimes, cross-scanner vault slots, and unreviewed egress.
- Upgraded the dashboard lint toolchain so every resolved `minimatch` is patched, moved
  preferred-branch dispatch permission to its one privileged job, added a direct private
  vulnerability-reporting link, and enforced SHA-256 hash locks for workflow Python
  dependencies.
- Setup PR mutations require live repository-admin reauthorization and a sealed,
  short-lived preview bound to installation, repository, base SHA, policy, profile,
  promoted tooling, path, and content digests. Per-repository App tokens are restricted
  to Contents/Pull requests write and cannot update the default branch or another path.
- Added a bounded same-origin browser facade for per-scanner vault metadata and
  set/rotate/revoke operations. Repository identity is derived server-side, writes
  require live admin permission, and responses expose only masked metadata.
- Removed loose Flounder and VulnAgent JSON finding ingestion so proposed AI tools cannot
  bypass strict validation, and ensured retained model text passes the same zero-leakage
  sanitizer used for prompts and logs.

### Fixed

- Install the hash-locked scanner dependency set in the coordinator `publish` job before it runs the publication
  service. `finding_trust` began importing `jsonschema` (#524), so publication crashed with `ModuleNotFoundError`
  and every otherwise valid analysis was recorded as `publication_status: failure` and never published. A regression
  test now pins the install step and that every third-party import reachable from the publication entrypoint is locked.

### Changed

- Present organization onboarding, admission, repository listing, and reports as one coherent flow: an admitted repository
  is never shown beside "no repositories are connected", a non-seed organization's project-scope denial becomes an
  explanation instead of an error, the sidebar shows a readable organization mark, name and role with labelled narrow
  navigation, and onboarding is a four-step dialog (repository, setup pull request, admission, analysis) with a
  persistent summary and collapsed organization defaults and scanner lists. No route, role gate, or API contract changed.
- Deploying the RBAC change requires setting `LEGACY_GITHUB_INSTALLATION_IDS` to every installation
  that serves the seed tenant, confirming it persists across the Worker deploy, and having a
  Platform Admin promote the intended seed administrators to `org_admin`, because the earlier
  foundation stored non-allowlisted seed members as `developer`. Bootstrap now reports launch
  capability from the member's role and actual project scope. See ADR-0020.
- Codified security-alert triage in the authoritative engineering procedure: changes must
  reconcile live alerts with resolved locks and executable paths, retain fail-closed
  scanner quarantines, repair stale dependency-graph evidence, govern fixture and platform
  dismissals, and retain reviewed limitations for unavailable governance controls.
- Moved Woven design-inspiration and Google Fonts source credits from the public landing footer to
  repository documentation so visitors cannot mistake those references for product affiliations.
- Made Overview, Findings, Coverage, and Exports distinct canonical project routes with coherent
  browser Back/Forward behavior, non-looping finding-detail returns, and an explicit bare project
  URL canonicalization to Findings.
- Unified loading-button semantics and accessible inline/short-lived notification treatments
  across workspace and Settings flows.
- Split the Trust Lab and Mphasis endorsement into independent semantic mark components while
  retaining the existing sub-5 KB WebP assets and Lighthouse performance budgets.
- Rebuilt the product as a task-based Evidence Workbench across large, medium, and small
  screens: Findings is now the project default, Run Analysis and small/medium Issue Detail
  use dedicated route compositions, mutation actions follow server capabilities, and the
  anonymous sign-in surface uses one GitHub action and a deliberately open, single-column hero
  without exposing configured repository identity or report data. Its self-hosted Instrument Sans
  and Source Sans 3 type system, neutral GitHub action, and bounded entrance/section motion stay
  within the landing performance budget and disable completely for reduced-motion users.
- Restored the separately sized Trust Lab and Mphasis institutional marks from the deferred UI
  study, using a transparent divided lockup and theme-aware rendering instead of a combined
  white badge.
- Replaced the clipped static provenance words with a seamless duplicated marquee, including
  faded edges, hover plus keyboard/touch pause controls, responsive sizing, and a fitted
  reduced-motion fallback.
- Rebuilt the GitHub authorization transition as the same responsive editorial shell, replacing
  its legacy teal card with an unboxed identity handoff and ordered access-provenance rail.
- Replaced authenticated route, project, evidence, findings, report, and Settings transition
  placeholders with one responsive journey-state system that distinguishes loading, empty, and
  unavailable evidence without inventing backend progress, including reduced-motion behavior.
- Published `repo_profile.json` and the browser-safe versioned scanner-portfolio
  projection with Coverage documents, and replaced the hidden issue-detail focus style
  with a high-contrast visible focus indicator.
- Added an authoritative, risk-based engineering change protocol covering
  reuse-before-build decisions, documentation ownership, verification, rollout,
  rollback, cross-issue findings, and handover-ready change records, with one normative
  source shared by human and automated contributors.
- Required exact-head SonarQube Cloud result inspection and Codex Code Review on
  maintainer-authored pull requests, with CodeRabbit retained as an optional second
  opinion and skipped, unavailable, stale, and quota-blocked states kept distinct from
  completed review.
- Added credentialless CI feedback for every branch push, scanner compatibility on
  scanner-relevant commits, and a protected manual workflow that verifies the SonarQube
  Cloud rolling new-code policy without running a conflicting second analysis method.

### Fixed

- Close a tooling rollout PR once the default branch has advanced past its pin and open a fresh
  one, so a left-over rollout no longer blocks every later promotion; the blocked promotion
  left analyses failing with `workflow_provenance_invalid`.
- Allowed the protected tooling-promotion reconciler to accept a one-file managed update
  when regenerated portfolio audit files are already byte-identical.

## [1.0.1] - 2026-12-02

### Added

- First published supported release for the coordinated dashboard UI,
  Cloudflare Worker, and scanner-contract archives, including their hashes, SPDX SBOMs,
  signed attestations, offline bundles, and clean consumer verification.

### Fixed

- Replaced the fragment-bearing custom release-predicate URI with a stable query-compatible
  URI. The `v1.0.0` candidate stopped safely at clean verification and was never published;
  its fixed tag and workflow evidence remain intact.

## [1.0.0] - 2026-12-01

**Failed candidate:** the clean consumer gate rejected the custom predicate query, so no
GitHub Release was published and this version is not supported.

### Added

- Prepared coordinated release archives for the dashboard UI, Cloudflare Worker, and
  scanner contracts.
- Deterministic release archives, per-artifact SPDX SBOMs, signed provenance and SBOM
  attestations, retained offline Sigstore bundles, and clean consumer verification.
- Enforced dependency vulnerability and license review, OpenSSF Scorecard observation,
  an evidence-linked OSPS baseline, and immutable release-revocation records.

### Security

- Removed a critical transitive build-tool vulnerability and added a high-severity
  dependency audit gate for both runtime and development inputs. No secret values or
  embargoed vulnerability details are disclosed by this entry.

### Changed

- Clarified that release tags use a repository-recognized signing identity when one is
  provisioned and otherwise remain annotated, while artifact attestations are always
  signed and independently verified.

### Fixed

- Pinned OpenSSF Scorecard v2.6.0 and the CodeQL SARIF uploader v4.39.5 to their
  peeled repository commits rather than annotated tag objects so upstream
  workflow-identity verification can succeed.

Before creating a tag, move reviewed entries into a dated `## [X.Y.Z] - YYYY-MM-DD`
section. Security entries describe user impact and upgrade action only after coordinated
disclosure is approved; embargoed details remain in the private advisory.
