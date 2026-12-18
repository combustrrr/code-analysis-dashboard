# Engineering change governance

Status: **Authoritative**

Last reviewed: 2026-12-18

Owner: repository maintainers

This is the required protocol for changing the Code Analysis Dashboard. It is
deliberately proportional: the service has limited users and maintainers, but it is
publicly deployed and must remain safe to operate and possible to hand over. The policy
uses existing GitHub, CI, release, dependency, and documentation controls before adding
project-specific process.

Following this document does not by itself establish regulatory compliance,
certification, or independent enterprise assurance. It creates a reviewable engineering
record and names the controls that must actually pass.

## Single-source rule

This document is the sole normative procedure for repository changes. Human and automated
contributors follow the same policy.

- Indexes and landing pages may link here but must not restate the procedure.
- Issue and pull-request templates may collect change-specific decisions and evidence;
  they must link here instead of defining a second policy.
- Component and operations guides retain subject-specific contracts and runbooks. They
  must link to the authoritative owner when a shared rule applies rather than copying it.
- Security reporting, license/contribution terms, support promises, and immutable ADR
  history remain in their legally or historically appropriate documents. Those are
  intentional exceptions, not alternate change procedures.
- A root `AGENTS.md` may exist only as a short, provider-neutral routing surface for
  automated contributors and reviewers. It must point here, may contain narrow review
  rules that apply this policy, and must not define a separate lifecycle or duplicate
  this procedure.

When two documents appear to prescribe the same repository-change procedure, consolidate
the rule here and replace the duplicate with a link.

## Non-negotiable rules

1. Change protected `main` through a focused pull request. Do not bypass required checks
   for ordinary work.
2. Link material work to an issue or incident. The pull request is the change record and
   must explain outcome, risk, alternatives, verification, documentation, rollout,
   rollback, and limitations.
3. Prefer a supported existing capability over custom code when it meets the need and
   passes the adoption review below.
4. Change code, tests, generated artifacts, and affected documentation together. A green
   test run does not excuse stale documentation.
5. Preserve repository, target SHA, workflow run and attempt, tooling/profile identity,
   and incomplete evidence. Never expose credentials or detected secret values.
6. Keep source execution credentialless. Vendor and publication credentials remain in
   isolated jobs, and upstream/source repository changes require separate authorization.
7. Deploy in dependency order, retain a rollback, and verify the live frontend and
   backend separately when either changed. A merge or successful build is not live proof.
8. Record findings that affect another open issue on that issue, with a link to the
   implementation or evidence. Do not silently leave important context in chat or local
   notes.
9. Keep security-alert evidence truthful. Do not dismiss, rename, remove, or stop submitting
   a dependency manifest merely to reduce an alert count. Classify the affected execution
   path, retain upstream-blocked evidence, and make unsafe scanner runtimes fail closed.

## Change lifecycle

### 1. Frame the change

- State the observed problem, affected users/operators, current evidence, and measurable
  outcome before choosing an implementation.
- Search issues, pull requests, ADRs, current documentation, and dependencies for an
  existing solution or conflicting decision.
- Use a private vulnerability report for exploitable security information. Never put
  embargoed details, credentials, private report data, or detected secrets in an issue.
- Separate unrelated outcomes. A convenient nearby refactor is not automatically in
  scope.

Trivial spelling, link, or comment corrections may use the pull request as the complete
record. Behavior, security, data, workflow, dependency, deployment, and operational
changes require a linked issue unless they are an emergency correction.

### 2. Classify risk

| Class | Typical change | Required treatment |
|---|---|---|
| Low | Editorial correction, non-behavioral test cleanup | Focused PR, relevant checks, documentation index consistency |
| Normal | Bounded UI behavior, internal service logic, compatible scanner or report change | Linked issue, tests, documentation impact, rollback note, all required CI |
| High | Authentication/authorization, secrets, trust boundaries, data retention, schemas, workflow permissions, deployment, destructive actions, major dependencies, provenance, release controls | Explicit threat/failure review, owner approval, ADR when the decision is consequential, full baseline, staged rollout and live verification |
| Emergency | Active security incident or production outage requiring break-glass action | Smallest safe mitigation, preserved evidence, rollback first, retrospective issue/PR and documentation within 24 hours |

When uncertain, use the higher class. A low-risk implementation can still have a
high-risk rollout.

### 3. Reuse before build

Evaluate candidates in this order:

1. a native GitHub, Cloudflare, browser, language, or platform capability already in use;
2. an existing governed component or dependency already present in this repository;
3. a maintained third-party product, action, library, or standard format; then
4. new custom code.

The issue or pull request records the candidates considered and the decision. For a new
third-party solution, review:

- functional fit and interoperability with current contracts;
- maintenance activity, support horizon, release history, and project ownership;
- license compatibility and dependency-review result;
- known vulnerabilities, update path, provenance, and whether immutable pinning is
  possible;
- permissions, data handling, credential exposure, network access, and failure behavior;
- cost, quota, vendor lock-in, portability, rollback, and replacement path; and
- testability, observability, operational burden, and handover documentation.

Custom implementation is justified only when existing options fail a documented
requirement, create greater risk/cost, or would weaken a required boundary. Consequential
build-versus-adopt or platform decisions require an ADR. Small utility code needs the
decision in the pull request, not a ceremonial ADR.

Do not add a dependency merely to avoid a few clear, tested lines, and do not write a
security, authentication, cryptography, parser, queue, or update mechanism from scratch
when a suitable maintained solution exists.

### 4. Design for failure and handover

Before implementation, identify:

- inputs, outputs, trust boundaries, permissions, and authoritative system of record;
- partial, unavailable, retry, timeout, concurrency, and stale-data behavior;
- migration and backward-reading requirements;
- monitoring, bounded retention, operator action, and recovery path; and
- the previous known-good version and exact rollback trigger.

A handover-ready change does not depend on personal memory, chat history, or an
unversioned local command. A new maintainer must be able to locate the owner, prerequisite,
safe procedure, expected result, failure behavior, rollback, and verification in the
repository. Secret *names and stores* may be documented; secret values may not.

### 5. Implement on a branch

- Start from current `main` and use a descriptive branch such as `fix/...`, `feature/...`,
  `docs/...`, or `security/...`.
- Keep commits reviewable and cohesive. Use an imperative subject that describes the
  outcome; avoid unexplained `WIP`, generated-only, formatting-only, or mixed-purpose
  commits in the final history.
- Preserve unrelated worktree changes. Never rewrite another contributor's work to make
  a change easier to merge.
- Pin workflow actions and governed tools according to the existing supply-chain policy.
- Generate workflows 11 and 12 only through
  `python -m scripts.code_analysis.generate_source_workflow`, and commit their source and
  generated output together.

### 6. Update the authoritative documentation

Use this map; link to one source of truth instead of copying the same contract into
several pages.

| Changed surface | Required documentation review |
|---|---|
| User route, workflow, status, or visible behavior | Matching `docs/current/` guide and component README; update its directory index |
| Architecture, component ownership, trust boundary, or consequential choice | `docs/architecture/SYSTEM_OVERVIEW.md` or the focused architecture page; add/supersede an ADR when needed |
| Authentication, authorization, sessions, or repository admission | `docs/current/AUTHENTICATED_LAUNCHING.md`, `docs/operations/DASHBOARD-ACCESS.md`, `docs/operations/REPOSITORY_APPLICATION.md`, and `SECURITY.md` when the reporting or security boundary changes |
| Scanner, workflow, profile, tooling pin, or evidence state | `.github/README.md`, `docs/architecture/WORKFLOWS.md`, `docs/current/SCANNER_COVERAGE.md`, `docs/operations/SCANNER-MAINTENANCE.md`, and the relevant `config/` or `scripts/` README |
| Report schema, finding semantics, download, or publication | `docs/current/REPORTS_AND_COVERAGE.md`, `docs/current/THREAT_REPORTS.md`, schema/config reference, and compatibility notes |
| Worker, Pages, deployment order, environment, or cutover | `docs/operations/CI-CD.md`, component deployment guide, `docs/MIGRATION.md`, and `docs/operations/PRODUCTION_READINESS.md` |
| Storage, retention, deletion, residency, or migration | `docs/architecture/DATA_HANDLING_INVENTORY.md`, applicable storage RFC/ADR, `docs/MIGRATION.md`, and recovery/operations guide |
| Secret name, owner, store, permission, or rotation | Value-free `config/secret-manifest-v1.json` and `docs/operations/SECRET-MANAGEMENT.md` |
| Dependency, license, SBOM, release, support, deprecation, or revocation | `docs/governance/SUPPLY_CHAIN_BASELINE.md`, `docs/operations/RELEASES.md`, `SUPPORT.md`, and `CHANGELOG.md` as applicable |
| Operational prerequisite, command, alert, recovery, or rollback | The matching `docs/operations/` runbook, including expected result and failure handling |
| Deferred or proposed work | `docs/roadmap/` only; do not describe it as deployed behavior |
| Deprecated documentation | Follow `docs/governance/DOCUMENTATION.md`: mark it, link its replacement, and remove unsafe present-tense instructions |

Architecture-impacting changes must also maintain the repository's visual blueprint:

- keep editable Mermaid source as the authoritative diagram definition and use syntax that
  renders with the repository's pinned Mermaid toolchain and common Mermaid-to-Excalidraw
  converters;
- number the principal nodes and flows (`1`, `2`, `3`, ...) so the end-to-end sequence can
  be followed in prose, reviews, and exported figures;
- regenerate and commit every maintained PNG/SVG figure derived from changed Mermaid source,
  and verify that the generated figures are legible rather than treating successful rendering
  alone as visual approval;
- update captions, links, trust-boundary labels, failure paths, and accompanying accessible
  text whenever the architecture changes; and
- state explicitly in the pull request when no architecture figure is affected. Stale figures
  or exported images without their editable Mermaid source are not acceptable documentation.

No documentation update is acceptable only when the pull request states why no contract,
operator procedure, decision, support promise, or user behavior changed.

### 7. Verify in proportion to risk

Run the focused tests while developing, then the repository baseline for shared scanner,
workflow, deployment, security, or cross-component behavior:

```shell
python -m pip install -r .ci/requirements.txt
python -m unittest discover -s scripts/code_analysis -p "test_*.py"
python -m pytest scripts/deployment -v
python -m scripts.code_analysis.audit_workflows
node --test analysis-launcher/worker.test.mjs
cd analysis-ui
npm ci --ignore-scripts
npm run test:unit
npm run build
```

Add the relevant browser, accessibility, performance, compatibility, dependency, canary,
or release checks for the changed surface. Record exact commands and results in the pull
request. Do not weaken assertions, convert failures to warnings, or skip a gate merely to
merge.

### User-comfort verification

For every user-visible change, include a user-comfort review in the verification evidence:
confirm readable default density, predictable Back/Forward and focus behavior, preserved task
context, bounded notifications, actionable errors, minimum touch targets, reduced-motion behavior,
and the absence of avoidable layout shift or serial waiting. Exercise large, medium, and small
screen profiles. A technically correct flow that is tiring or disorienting in repeated use is not
complete.

### Security-alert and dependency-maintenance verification

Dependency and code-scanning queues are operational inputs, not a score to optimize. A
security-maintenance change must reconcile the live GitHub alert, the exact default-branch
SHA, the named manifest, the resolved lock or SBOM, and the code or workflow that can
actually execute the dependency. Classify each alert as one of:

- an executable product, build, deployment, or vendor runtime exposure;
- an executable isolated scanner-runtime exposure;
- retained evidence for a scanner already under fail-closed security quarantine;
- a stale dependency-graph or submission record that disagrees with the current resolved
  lock;
- a non-vulnerability governance observation;
- a deliberate, non-executable test fixture; or
- a documented platform false positive.

Use the remediation and exception thresholds in
[`SUPPLY_CHAIN_BASELINE.md`](SUPPLY_CHAIN_BASELINE.md) and the scanner procedure in
[`SCANNER-MAINTENANCE.md`](../operations/SCANNER-MAINTENANCE.md). Exact catalog fields,
lock-generation commands, compatibility tests, and producer controls remain defined only
in those subject-specific documents. Apply these dispositions:

- remediate a true-positive first-party code or workflow finding with a focused fix and
  regression test; never dismiss a real finding merely because remediation is difficult;
- remediate executable dependency exposures with a compatible upstream release and a
  regenerated hash- or integrity-pinned lock; do not force an unsupported transitive
  override. For a non-scanner exposure without a compatible fix, use the rollback,
  removal, or bounded exception path in the supply-chain baseline; scanner quarantine
  does not authorize an exposed product runtime;
- apply the scanner quarantine or bounded-exception threshold owned by the supply-chain
  baseline and scanner runbook without restating or weakening it here;
- retain quarantined locks as transparent upstream evidence, but never count the channel
  as completed, applicable, or clean evidence, and continue monitoring the tracking issue;
- treat bundled and vendored dependency trees as part of the runtime: regenerate and
  integrity-verify their lock instead of assuming a top-level pin removes a vulnerable
  nested package;
- when the checked-in lock is vulnerable, regenerate it before resubmission. When the lock
  is already patched but the live graph is stale, preserve the lock and reconcile or
  resubmit under the existing dependency identity. Wait for one completed ingestion or
  recompute cycle, then retain a fresh API/SBOM read. A genuinely retired or renamed
  manifest may be removed only after proving that no executable path or submission still
  references it and preserving before-and-after graph evidence;
- track non-vulnerability governance observations separately and resolve them through the
  applicable repository setting, registration, or review process. If the repository's
  ownership model makes the control unavailable, keep the observation open and record an
  accepted limitation with its owner, evidence, compensating controls, tracking issue, and
  next review date. A named maintainer approves the limitation; when the author is the only
  available maintainer, the tracking issue must also contain an exact-evidence Local
  Adversarial Review and explicitly record the lack of independent approval; and
- dismiss only after the alert classification and evidence are maintainer-approved. Use
  Code Scanning's `used in tests` only for a verified non-executable fixture, Dependabot's
  `not_used` only for a fixture manifest proven absent from every executable runtime,
  `false positive` only for a confirmed code-scanning platform error, and `inaccurate` only
  for a Dependabot graph that remains stale after the reconciliation cycle. Never use
  `tolerable risk`, `no bandwidth`, or an unrelated reason to clean the queue. Every
  dismissal records the alert URL and ID, path and exact SHA, classification-specific
  proof, platform reason, named maintainer, timestamp, and tracking issue. When the author
  is the only available maintainer, self-approval is limited to a non-executable fixture,
  a stale graph proven after reconciliation, or a platform-error classification, and
  requires an exact-evidence Local Adversarial Review posted on the tracking issue; it
  cannot approve an exception for a real vulnerability.
  Never dismiss a governance observation as a code false positive, and never mass-dismiss
  real, upstream-blocked, or inconvenient alerts.

Re-enable a quarantined scanner only through the focused procedure and evidence set in the
scanner runbook, followed by a post-deployment catalog check linked from the pull request or
tracking issue.

The pull request records before-and-after alert counts by severity and manifest, exact GHSA
or code-scanning alert IDs, resolved versions, remaining quarantines, stale-graph findings,
and the linked maintenance issue. A clean `npm audit`, dependency-review diff, or Scorecard
run covers only its measured graph; it must not be represented as proof that every scanner,
application, or retained manifest is vulnerability-free. OpenSSF Scorecard governance
findings such as branch protection, independent review, or badge registration must be
reported separately from application-code vulnerabilities.

### Deterministic merge gate

The deterministic merge gate is provider-independent and mandatory for the exact pull-
request head. It includes the configured aggregate CI and Pyright checks, SonarQube Cloud
with zero new issues and zero new security hotspots, dependency review, workflow/security/
catalog audits, and the repository's Playwright and accessibility checks. A documentation-
only or otherwise inapplicable lane may be omitted only when the workflow's reviewed path
policy makes that state explicit; a failed, cancelled, stale, or unexpectedly skipped
required check is never replaced by AI review or maintainer approval.

### 8. Review, merge, deploy, and verify

- Complete the pull-request template. Required checkboxes are assertions backed by the
  linked diff or evidence, not a substitute for review.
- Inspect the SonarQube Cloud quality-gate result and linked new issues/security hotspots
  for the exact pull-request head. Resolve findings or record a technically supported
  disposition. SonarQube Cloud is static analysis, not reviewer approval; an informational
  zero-coverage measure on a documentation-only diff is not a failed quality gate.
- Satisfy the **Pluggable AI Review Gate** for the exact pull-request head. Available
  external reviewers such as Codex, CodeRabbit, Copilot, or Qodo are welcome, but no one
  hosted provider is the gate. Record one of these evidence routes in the pull request:
  1. an exact-head external AI review that completed successfully;
  2. an `ext-governed-ai-reviewer` run bound to the pull-request diff and head SHA; or
  3. a structured **Local Adversarial Review** posted on the pull request after the
     deterministic gates complete. It names the reviewed head and scope and explicitly
     audits fail-closed behavior, secret and credential boundaries, input validation,
     edge cases and failure modes, and regression coverage, with every finding resolved
     or given a technically supported disposition.
- When a maintainer has a subscription-authenticated local Claude Code CLI, they may
  use it for an exact-head review (for example, Sonnet at medium effort or the local
  `ultrareview` command) and attach its sanitized findings to the selected review route.
  This is optional advisory assistance. Missing CLI access, login, model availability,
  quota, or a failed local run must never block the change and must never require an API
  key to be added to the repository or a workflow.
- Treat a material head change as invalidating the selected AI-review evidence. Re-run the
  chosen route for the new head. A branch review or evidence for an older commit is stale.
- External reviewer quota exhaustion, subscription state, skipped checks, rate limits, or
  provider unavailability must never block a pull request that has passed every mandatory
  deterministic gate and has exact-head evidence from route 2 or 3 above. Do not add
  credentials, loosen isolation, or bypass deterministic checks merely to make a hosted
  reviewer run.
- Any valid finding posted by an external or repository-owned reviewer before merge must
  still be resolved or dispositioned, even when another route already satisfied the gate.
  During the bounded provider comparison in issue #425, CodeRabbit remains a useful
  optional second opinion and separate advisory-evidence source.
- Treat `passed`, `failed`, `completed with findings`, `skipped`, `unavailable`, and
  `quota/subscription blocked` as different states. A skipped or unavailable external
  reviewer is not approval; it is the recorded reason for selecting repository-owned
  route 2 or 3.
- Resolve review findings or record why they do not apply. Put cross-issue findings on
  the affected issue so later work has the context.
- Merge only the reviewed head after required checks pass. Never merge a stale or
  differently tested revision.
- Follow scoped CD and protected promotion. For coordinated changes, deploy backward-
  compatible backend/reader behavior before the UI that depends on it.
- Verify the deployed frontend, backend/readiness, workflow/tooling pin, and operational
  alert as applicable. Retain URLs, exact SHA, run ID/attempt, and observed result in the
  pull request, release, or issue.
- If verification fails, stop rollout or revert to the previous known-good revision.
  Preserve failed evidence; do not relabel it as success.

### 9. Close and hand over

A change is complete only when:

- the issue and acceptance criteria reflect the actual outcome;
- code, tests, generated output, docs, and changelog/support metadata agree;
- CI and applicable protected checks passed for the merged SHA;
- deployment and live verification evidence exists when production changed;
- known limitations, deferred work, and operator actions are explicit;
- related issues contain material findings or dependency status; and
- a new maintainer can operate and roll back the change from checked-in documentation.

## Solo-maintainer and limited-user boundary

The repository may have one active maintainer and only limited application users. That
reduces coordination overhead, not engineering risk. Required checks, immutable evidence,
least privilege, rollback, and documentation still apply. When an independent reviewer is
unavailable, the owner completes the exact-head Local Adversarial Review defined above
after deterministic CI, separates high-risk changes from unrelated work, and obtains
independent review before claims that require it.
Repository settings currently allowing administrator bypass or lacking required approval
remain explicit limitations; checked-in policy must not be described as enforced external
state.

## Standards used as guidance

This protocol is informed by the
[NIST Secure Software Development Framework](https://csrc.nist.gov/pubs/sp/800/218/final)
and [OWASP SAMM](https://owaspsamm.org/model/), while remaining scoped to this repository.
The project does not claim conformance or certification from those references.

## Related controls

- [Documentation governance](DOCUMENTATION.md)
- [Supply-chain baseline](SUPPLY_CHAIN_BASELINE.md)
- [Continuous integration and delivery](../operations/CI-CD.md)
- [Versioned releases](../operations/RELEASES.md)
- [Production readiness](../operations/PRODUCTION_READINESS.md)
- [Security policy](../../SECURITY.md)
- [Version support](../../SUPPORT.md)
