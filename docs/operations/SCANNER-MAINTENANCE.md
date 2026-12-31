---
title: Scanner maintenance
description: Independent scanner adapters and validated dependency updates.
---

# Adding scanners and keeping them current

Each scanner is an independent producer. Adding a channel does not require a new
dashboard page, a fixed scanner enum, or changes to the other scanner adapters.
The existing finding and observation contract remains the dashboard interface.

## Add a channel

The service uses a coverage-maximizing portfolio. Do not remove or replace an
accepted scanner merely because another tool overlaps it. Prefer an existing maintained
adapter or upstream output format over building a scanner. A new entry must declare its
layer, immutable-source capabilities, execution/network/credential/cost profile, license,
pin source, native format, SARIF support, overlap, and expected incremental value.

1. Copy `config/code-analysis/scanner-extension.example.json` into a new entry in
   `scanner_extensions` in `config/code-analysis/service.json`. Use a unique
   `ext-...` channel and scanner name. Commit the entry with its trusted adapter.
2. Implement the adapter under `scripts/code_analysis/adapters/`. The JSON and
   SARIF examples demonstrate the result contract. Accept `--request`, `--output`,
   and, for source scanners, `--source`. Pin installation dependencies.
3. Source adapters run on an exact checkout without vendor or publishing secrets.
   Vendor adapters run separately and must verify the export'"'"'s actual revision.
   They must not execute code from the source repository.
4. Emit a result with source repository, source SHA, status, reason, and findings.
   Each finding has rule ID, explanation, severity, file, and line; include native
   IDs and tool/ruleset versions where supplied by the scanner. Never invent them.
5. Add seeded and held-out cases, then run
   `python -m scripts.code_analysis.scanner_benchmark --install --output <path>`.
   Promotion requires full seeded recall, zero held-out findings, reproducible results,
   and credentialless execution unless a separately reviewed isolated-vendor profile
   applies. Record resource and artifact bounds; do not call an unmeasured discovery
   candidate operational.
6. Run `python -m scripts.code_analysis.generate_source_workflow`, the extension
   tests, and workflow policy checks. Commit the config, adapter, and generated
   workflows together. Validate a real branch and an applicable PR before claiming
   the channel is operational.

The protected tooling promotion is the activation boundary. It advances the tooling
and workflow identities, catalog digest, and identical project membership in one PR.
Never manually enable a new adapter in only one project. Rollback reverts the executable
change and promotes the last complete compatible identity; retained reports are never
relabeled.

Each extension gets its own job, timeout, artifact, and private working directory.
Wave A1 pins are reviewed in `config/code-analysis/wave-a1-pins.json`. Release assets
and the Whispers wheel are checked by SHA-256, Credential Digger uses an immutable image
digest, the Rust channel manifest is hash checked, and govulncheck uses an exact module
version with the public Go checksum database enabled. Updating any of these identities
requires fixtures, workflow regeneration, catalog audit, and scanner compatibility.
Wave A2 pins are reviewed in `config/code-analysis/wave-a2-pins.json`. PHPStan, Psalm,
and Composer PHARs and the cppcheck source archive are SHA-256 checked. RuboCop and
bundler-audit install only their enumerated, checksum-locked gem closure; bundler-audit
also uses one immutable ruby-advisory-db commit and checksum. Updating a version,
dependency closure, advisory revision, or checksum requires sanitized native fixtures,
applicability tests, workflow regeneration, portfolio audit, and scanner compatibility.
Wave A3 identities are reviewed in `config/code-analysis/wave-a3-pins.json`; Python tools
use the complete hash-locked wheel set in `wave-a3-python-requirements.txt`, cfn-nag uses
an enumerated checksum-locked gem closure, and native release assets are SHA-256 checked.
The shipping-image, signed-container, and SLSA descriptor files are data-only allowlists:
they must retain immutable digests or checkout-contained paths and must never introduce a
shell command, mutable tag, cluster credential, or provider credential.

Detekt and ktlint use exact fat-JAR versions and SHA-256 identities. Acquisition tries
the two fixed Maven Central endpoints with bounded retries, then the matching immutable
official GitHub release asset. The ktlint release launcher is accepted only after its
full asset hash passes, its fixed shell preamble is removed, and the embedded JAR still
matches the Maven JAR hash. Detekt's official release JAR has its own checked-in hash.
No candidate is cached or executed until its size and applicable hash pass; exhaustion
of every pinned source remains an operational failure for that scanner. Updating a
version, endpoint, preamble size, or either distribution hash requires native execution,
fallback/tamper fixtures, the full scanner corpus, and protected tooling promotion.

Workflow-owned Python environments use purpose-specific input and resolved lock files in
`.ci/python-locks/`. Every resolved dependency must carry a SHA-256 distribution hash,
and generated workflows install with both `--require-hashes` and
`--only-binary=:all:`. Regenerate a changed profile with the reviewed `uv==0.9.26`
compiler for the workflow's declared Python version and the
`x86_64-manylinux_2_34` runner platform, inspect the complete transitive diff, regenerate
the source/reusable workflows, and run compatibility before promotion. A missing wheel,
hash, or registered lock fails closed; do not fall back to an unhashed install.
The uv compiler itself is excluded from automatic dependency updates because an updater
cannot safely replace the executable currently generating its own candidate lock. Review
and update its direct pin and regenerated locks together in a focused maintenance change.
The Snyk CLI is the corresponding npm exception: its reviewed source is
`.ci/npm-locks/snyk-cli/package.json`, and `package-lock.json` must retain SHA-512
integrity for every downloaded package (bundled children are covered by the parent Snyk
tarball integrity). Generated source and vendor workflows install it only with
`npm ci --ignore-scripts`; global npm installs and an unpinned `npx` fallback are
prohibited. Validate the lock with `python -m unittest
scripts.code_analysis.test_dependency_locks` and execute `snyk --version` from the
installed lock directory before promotion.

If the newest upstream scanner release still requires a critical or high vulnerable
dependency, do not force a transitive override. Add a `security_quarantine` contract to
the governed channel catalog with its exact upstream version, GHSA identifiers, tracking
issue, and operator-facing reason. Canonical selection, onboarding defaults, fast launch,
and manual producer entry points must all fail closed while retaining the channel as
visible `NOT_AVAILABLE` evidence. Clear the quarantine only in a focused change that
regenerates the lock, passes native compatibility, and removes every recorded blocker.
An adapter crash, timeout, missing result, malformed result, or wrong revision is
reported for that channel. Healthy sibling evidence remains publishable. A rerun
cannot borrow the adapter'"'"'s old output. Vendor checks unavailable through a plan
or credential stay unavailable; they are not silently deferred.

When a repository deliberately stores scanner fixtures that mimic unrelated project
surfaces, add a unique directory prefix to the trusted project's
`capability_excluded_path_prefixes` only after reviewing the fixture boundary. Prefixes
must be relative directories ending in `/`; traversal, absolute paths, duplicates, and
unbounded lists are rejected. Admission, operator, and checkout profiling must share the
same pre-batch selector, and tests must prove both that the named project's fixtures are
excluded and that the same path in an unrelated repository remains detectable. Rollback
removes the prefix and promotes the previous profile identity; do not implement this as
a global path-name heuristic.

There is no application-maintained fixed list of extension slots. This is not
unlimited compute or storage: GitHub workflow/runner limits, vendor quotas, the
50 MB per-envelope bound, and the 900,000,000-byte current-report budget per project still
apply. Large inventories may need batched workflows or sharded adapter output;
those are capacity changes, not extra UI implementations.

## Automatic maintenance

`13-scanner-updates.yml` reconciles dependencies daily and can be run manually.
It uses self-hosted Renovate on Actions; no hosted Renovate account is required.
It groups the available scanner changes into one update PR, keeps exact pins,
ignores unstable releases, and waits three days after a release. Failed checks leave current pins
and current reports in place. A failure to check for updates is an Actions failure,
not evidence that the scanners are current.

Coverage includes scanner Actions, `.ci` Python requirements and npm runtime locks, authoritative workflow
templates, inline pinned Python scanner packages, service-owned JavaScript tools,
Snyk CLI, Gitleaks images, and Scorecard and TruffleHog releases. Scorecard and
TruffleHog updates fetch their official release checksum and retain verification at
installation. Generated workflows, portable action constants, and generator action
constants are synchronized in the same PR. Future scanner pins must be added to an
existing dependency pattern or a new Renovate manager plus compatibility test.
SaaS-owned engines update at the provider. Source-owned ESLint/TypeScript
versions follow the selected repository'"'"'s lockfile; the service does not rewrite
upstream dependencies to force a newer compiler.

### Maintenance outcomes and freshness SLOs

Launcher completion is not maintenance completion. The governed policy in
`config/code-analysis/maintenance-policy.json` records the expected UTC cadence,
maximum start delay, retained-run gap, time-to-triage, candidate age, branch prefix,
and required checks for each lane. The current operational targets are:

| Lane | Expected cadence | Freshness | Maximum start delay | Failed-check triage |
| --- | --- | --- | --- | --- |
| Scanner dependency updates | Daily at 04:23 UTC | 36 hours | 12 hours | 24 hours |
| Validated tooling adoption | Daily at 04:53 UTC | 36 hours | 12 hours | 24 hours |
| UI Dependabot updates | Monday 04:47 Asia/Kolkata (Sunday 23:17 UTC) | 192 hours | 12 hours | 48 hours |

`maintenance-health.yml` runs after the scanner-update and tooling-rollout workflows
and once daily after the allowed start-delay window. It retains a 30-day
`maintenance-health-v1` JSON artifact and reports these states separately:

- launcher cadence: healthy, delayed, missing, running, or failed;
- update outcome: no-op, candidate opened, validation failed, blocked, superseded,
  or merged; and
- tooling outcome: pending candidate or adopted immutable tooling.

Scanner updates and tooling adoption use Actions workflow runs as cadence evidence.
Native Dependabot version-update jobs are not Actions runs, so the monitor uses creation
of a `dependabot/` candidate on the configured weekly cycle as positive cadence evidence.
If no candidate is observable, cadence stays explicitly missing rather than inventing a
successful launcher or no-op. Historical closed candidates count as the current outcome
only when they were updated during the latest cycle; an open candidate remains visible
until it is resolved. Candidate-to-candidate gaps are not treated as missed native runs,
because an up-to-date week legitimately produces no PR.

A newly opened candidate may wait for required checks or Renovate's stability period
without making launcher execution false. A failed required check is immediately
actionable. Missing or pending checks are `in_progress` until their triage SLO expires;
the lane is not fully healthy during that window. An open candidate that exceeds its
maximum age, a missing scheduled invocation, an unhealthy launcher, or validated
tooling with no rollout candidate makes the maintenance snapshot need attention. The
workflow then creates or updates one marker-owned `[maintenance-health]` issue and fails
its own run. It closes that issue once no actionable breach remains, while any young
blocked candidate stays explicitly `in_progress`. It never bypasses branch protection
or creates duplicate update pull requests.

GitHub schedules are best effort. The workflow-run trigger gives each completed
launcher a second evaluation path, while the independent daily health schedule detects
a missing launcher. If GitHub suppresses every repository schedule and workflow-run
event simultaneously, the alert issue's last update also becomes stale; an external
availability monitor remains a separate platform-reliability concern.

Dependabot separately owns version updates for the dashboard application's npm
manifest and lockfile under `analysis-ui/`. It checks weekly, groups compatible
minor and patch updates into production and development PRs, and leaves major
updates separate for explicit review. Its open PR count is bounded. Dependabot
does not manage `.ci` scanner requirements, generated workflows, GitHub Action
pins, scanner images, or inline scanner versions; Renovate retains those surfaces
so update proposals are not duplicated and scanner changes continue through the
compatibility and immutable-tooling promotion gates.

Python and Node runtime lines are deliberately excluded from scanner dependency
updates. Runtime migrations are compatibility decisions of their own; mixing a
`3.11` patch pin with a `3.15` migration creates ambiguous upgrade targets and can
hide a scanner change. Setup actions remain managed, but runtime versions change
only in an explicit, separately tested maintenance change.

`14-scanner-compatibility.yml` runs service/extension regression tests, workflow
checks, and native-output canaries with read-only permissions and no scanner or
publication secrets. It runs for every pull request and for scanner-relevant branch
pushes so intermediate commits receive native compatibility feedback before merge.
Stable major, minor, patch, digest, and pin updates can
auto-merge only after that required check and every other branch protection passes.
The grouped PR makes the exact scanner stack the unit that is tested and promoted.
Add a scanner's real compatibility test before registering its pin for automatic merge.
Update the Semgrep and Click pins in the standalone SAST workflow template and
`.ci/python-locks/semgrep-py311.in` together.
Check Semgrep's published Click requirement, resolve the candidate pair in an isolated
Python 3.11 environment, and update the matching service test. Renovate leaves this pair
to maintainers and continues updating Click where the service pins it separately.
Passing tests reduces upgrade risk; it cannot guarantee that arbitrary future
scanner versions or source projects will never break.

### Immutable executable identity

`.github/code-analysis/projects.json` carries two explicit pins. `tooling_sha` selects
the checked-out scanner and publisher implementation. `workflow_definition` separately
records the approved definition revision, one aggregate digest for the governed
executable-surface inventory, and exact hashes for the coordinator plus every reusable
source/vendor workflow. The canonical inventory is
`scripts/code_analysis/executable_surface.py`; the tooling-rollout path filter,
promotion relevance check, runtime gate, and maintenance classifier are regression-tested
against it.

The governed boundary includes `.ci`, `analysis-launcher`, scanner scripts and policy,
generated compatibility/diagnostic workflows 11 and 12, the 0x producer workflows, the
coordinator, and all reusable source/vendor workflows. A queue claim records the actual
coordinator head SHA, workflow path, run ID and attempt alongside the approved tooling and
called-workflow identities. The retained report and audit export preserve that same
record. A missing or mismatched identity is `unavailable` or `invalid`; no source or
vendor lane runs and the request cannot publish clean evidence.

Project preparation loads the approved registry from the exact execution workflow
revision and installs it in the isolated tooling checkout. Source planning,
reviewed frontend adapters, and report assembly read that same registry, including
scanner membership added by the protected promotion.

Rollout remains two-phase. Main-branch compatibility validates the candidate aggregate,
then `15-tooling-rollout.yml` opens a protected, pin-only PR that advances both identities.
The promotion job allows up to 30 minutes for the exact-head checks on that PR,
including browser acceptance and scanner compatibility.
Between an executable merge and that pin adoption, new work fails closed rather than
silently running the new definition under an old tooling label. Already admitted work
retains its pinned pair. To roll back, revert the executable change and promote the last
complete compatible tooling/definition pair; never rewrite a retained report or advance
only one identity.

The service CI also runs the pinned Pyright version against `scripts/code_analysis`.
Dynamic JSON, YAML, and provider responses must be narrowed at their consumption
boundary or represented as explicitly dynamic JSON; do not restore a green check
with broad exclusions. A malformed provider object or generated workflow shape
must fail explicitly while valid incomplete scanner evidence remains publishable.

### One-time updater access

Set `SCANNER_UPDATE_TOKEN` in the analysis host, scoped to that repository only.
Use a fine-grained token with Contents, Pull requests, Workflows, Issues, and Commit
statuses read/write; metadata, checks, Administration, and **Dependabot alerts read**
access. The default branch must require the `Scanner compatibility` check. The updater
verifies branch protection and Dependabot-alert access before doing any work, and
Renovate waits for all checks to pass. Missing vulnerability-alert access is a failed,
incomplete maintenance run rather than a warning hidden inside an otherwise green job.
The token belongs only to the trusted updater job, never scanner execution or the
browser. The workflow explicitly fails with setup guidance while this is absent.
The default `GITHUB_TOKEN` cannot provide the required workflow-editing access.

Official references:
[Renovate GitHub permissions](https://docs.renovatebot.com/modules/platform/github/),
[custom dependency managers](https://docs.renovatebot.com/modules/manager/regex/),
[automatic merge checks](https://docs.renovatebot.com/key-concepts/automerge/).

To recover a bad upgrade, revert its maintenance PR in the analysis host and request
a fresh scan. The new tooling revision preserves attribution; never relabel a
previous report as though it came from the reverted scanner version.

Portable scanner pins in `portable_workflow.py` and repository project commands are
included in maintenance. Merged dependency changes must be promoted through a tested,
immutable tooling revision before existing installations execute them.

## Generated source workflows

`11-source-analysis.yml` and `12-scanner-diagnostics.yml` are generated by
`python -m scripts.code_analysis.generate_source_workflow`. Do not edit these files
by hand; they are regenerated from the non-runnable scanner recipes under
`config/code-analysis/workflow-templates/` and the extension registry. The generator
header in each file identifies the source script.

The generator also produces reusable workflows `reusable-source.yml` and
`reusable-source-full.yml` used by portable profile execution.

### Actions runtime and annotation hygiene

Production workflows use the explicit `ubuntu-24.04` runner image so a future
`ubuntu-latest` migration cannot silently change scanner behavior. Artifact,
Pages, and CodeQL actions are pinned to reviewed Node 24-compatible commits.
CodeQL source lanes preserve their local SARIF for report assembly and set both
`upload: never` and `upload-database: false`; they must not request Code Scanning
publication access. Their job token has read-only `security-events` access because
CodeQL v4 reads its feature configuration API; it never has write access. Ruff's
advisory console pass uses concise output so findings
remain in its JSON report without also becoming workflow error annotations.
Do not suppress genuine scanner execution failures: those belong in the scanner
status evidence and remain operationally visible.

### Reviewed finding triage

Scanner-native output first enters the canonical report as an `observed` row under
`finding-evidence-state-v1`. Deterministic execution is not confirmation. Record any
reproduction, confirmation, dispute, false positive, accepted risk, fix, or regression as
an authorized, continuous state transition with the exact source, run and attempt,
tooling/profile/policy identities, reason, actor, time, authorization evidence reference,
and supporting evidence. Accepted risk requires an expiry. Missing metadata is
`incomplete`, not clean evidence. Illegal, non-monotonic, or cross-repository history is
invalid evidence and must stop publication rather than being relabeled as historical.

The PR gate uses `finding_trust.gate_eligibility`; do not reproduce its logic inside a
scanner adapter, workflow expression, or browser component. Synthetic fixtures, generated
output, canaries, AI-only observations, external artifacts, stale revisions, incomplete
channels, and historical rows remain visible but fail closed for enforcement.
Same-revision cached observations may retain their original producer run and attempt only
when they are explicitly marked `evidence_reused` and every immutable source, tooling,
profile, and policy identity still matches. The gate uses the report evaluation timestamp
for expiry decisions. Never substitute the reader's wall clock or silently carry evidence
across a different revision.

Scanner-native output remains unchanged by triage. Record a reviewed disposition in
`config/code-analysis/triage-registry.json` against the canonical stable finding ID;
do not add inline scanner suppressions merely to obtain a zero count. Every disposition
other than `UNREVIEWED` requires a reviewer identifier, review timestamp, and explicit
rationale. To project a disposition into `finding-evidence-state-v1`, also record the
exact `source_sha` and `scope`; confirmation and accepted risk require `impact`. A legacy
decision without those bindings remains visible triage context but does not authorize a
current evidence-state transition. Time-bounded decisions become `UNREVIEWED` after `expires_at`, and duplicate
stable IDs fail closed. A source or rule change that produces a new stable ID requires a
new review; decisions are never transferred by substring or approximate identity.
Authorization comes from review and exact-head merge of the registry in the protected
tooling repository, not from the free-text reviewer name or a source-repository claim.
Never project a triage record supplied by the repository being scanned.

For the November 2026 Bandit baseline, 54 retained low-severity B404, B603, and B105
observations were reviewed individually and expire on 2027-02-06. They remain present in
Bandit's native artifact while the dashboard can distinguish the reviewed disposition.
Because these legacy records predate exact-SHA and scope binding, they are not projected
as current false-positive evidence until each current source revision is reviewed and
rebound.
The executable-boundary changes that preceded review removed B607, B101, and B107
findings without suppressions. Re-run native Bandit and reconcile every current stable ID
before extending or replacing these decisions.

Report assembly waits briefly for the Actions jobs API to expose terminal
conclusions. The report job already depends on every producer, but the REST
projection can lag the workflow scheduler; a missing conclusion must not be
converted into a false scanner failure. Artifact-list projections are likewise
merged across a bounded consistency window before report assembly so a newly
finalized scanner artifact is not misclassified as absent. Individual GitHub artifact
downloads retry only bounded transient HTTP 429 and 5xx failures; authorization,
identity, expiry, and malformed-evidence failures still fail closed. Sparse tooling
checkouts for isolated vendor jobs must include every trusted helper imported by their
entrypoints, and the Sonar lane regression test enforces its network helper dependency.
Trusted Python coverage profiles may set
`python_test_timeout_seconds` from 60 through 2400 seconds. The two larger
configured sources use 1500 seconds, within the generated 40-minute coverage
job boundary, so their progressing test suites can finish and retain current-run
coverage rather than being cut off at the former 900-second default.

The project scan index is bounded, while each immutable scan manifest retains channel progress
status, counts, scanner identity, and artifact provenance, while finding bodies
and observation identifiers live only in the integrity-addressed report shards.
This avoids duplicating multi-megabyte evidence in polling history and keeps
publication below the Worker request-body limit.

## Adoption of validated tooling

Research issues and user-supplied source inventories must be reconciled into the single
`portfolio` in `proposal-tool-catalog.json` before the research issue is closed.
Every named candidate must be active, activation-planned, capability-gated,
setup-required, or identified as an aggregator/discovery source with its bundled
engines reconciled individually. These are truthful execution states, not permission to
omit a compatible scanner; a small promoted subset is not evidence that the broader
inventory was completed. Do not create a second scanner-roadmap document.

Scanner overlap is allowed and often desirable. Promotion may be justified by unique
findings, independent corroboration, or useful disagreement that exposes false-positive
or false-negative differences. The evidence pipeline still deduplicates canonical
findings while retaining every scanner's provenance. Cost, runtime, license, sandbox,
and credential gates remain mandatory even when redundancy is the reason for adoption.

15-tooling-rollout.yml validates trusted main with scanner tests and canaries, then proposes an exact tooling-pin PR. A main tooling change or daily reconciliation merges only matching managed files after exact-head Scanner compatibility and remaining branch protections pass. Stale rollout branches are compared with current main and refreshed before their checks are trusted. No default-branch force updates are used. The publisher uses the maintenance token separately from scanner validation. Main advancing during validation postpones promotion. New connections read the adopted revision from the service profile rather than requiring a Worker redeploy. Existing external execution repositories keep their own reviewed pins; this instance currently hosts both active projects itself.

Registration must be wired into the selected execution profile and reusable producer,
not only a legacy catalog entry. Missing adapters remain `setup_required`; UI rendering
is generic. Exact adoption evidence belongs in the tooling change or release record.
## Generated workflow parity

`11-source-analysis.yml` and `12-scanner-diagnostics.yml` are generated by
`python -m scripts.code_analysis.generate_source_workflow`; do not edit them by
hand. The generator output must remain byte-for-byte equal to the checked-in
files, enforced by `test_portability.py` and `test_scanner_access.py`.

The built-in credentialless community jobs live in
`scripts/code_analysis/community_workflow.py`. Their versions are pinned alongside
their evidence-conversion code. They must remain source-only, carry no secret
references, and upload a scanner-family status document even when the valid native
report contains zero findings. Regenerate workflow 11 and both reusable source
workflows after changing these jobs. Workflow 12 remains vendor-diagnostics-only.

The reusable workflows are generated separately by
`python -m scripts.code_analysis.generate_reusable_workflows`:
`reusable-source.yml` (portable) and `reusable-source-full.yml` (full profile).
The portable producer retains every reviewed credentialless service extension so
an enabled extension always has a runnable job; extensions requiring secrets remain
outside source-executing portable jobs.
Regenerate both sets after changing scanner workflows, profiles, or extensions,
inspect the complete diff, and run the relevant parity checks before claiming a
workflow change is live.
