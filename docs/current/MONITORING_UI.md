# Using the code-analysis application

Open the [dashboard](https://combustrrr.github.io/code-analysis-dashboard/) and sign
in with GitHub. Accepted collaborators of the service repository may view it;
scan and configuration permissions are checked separately. Both themes are supported.
The landing page and signed-in shell use a calm evidence palette: Ink and Slate surfaces,
Trust Blue navigation and actions, Evidence Teal completion, and Attention Amber for
incomplete coverage. Light mode uses Paper surfaces without changing status meaning.
Manrope is bundled for interface copy, Sora is used for headings, and IBM Plex Mono is reserved for immutable
identifiers.

1. Projects is the only signed-in home. After access is verified, opening the site root
   is normalized to `#/projects`; the public landing page is only shown before sign-in.
   Its compact summary shows active analyses,
   projects needing attention, and the last refresh; each of the three cards shows
   repository relationship, preferred branch, one of the four public lifecycle states,
   immutable published SHA, live preferred-branch head, publication time, channel coverage, limitations, and Review evidence plus
   Configure analysis or View progress actions. There is no Activity route or API.
2. Select one of the two configured source projects. The project overview distinguishes
   the current source-only report from an optional separately retained PR overlay and
   shows compact readiness, active work, source/analyzed SHA, and timestamps. Opening a
   project or browsing revisions is read-only.
2. Authorized collaborators use **Fast analysis** to repeat their most recent revision and
   recompute every approved-default scanner for that exact target. With no usable history it selects
   the latest preferred-branch SHA. **Configure analysis** accepts a full 40-character
   commit SHA or any available branch or open pull request. Independent scanner lanes run
   concurrently; Fast analysis does not impose serial execution.
   Branch and open-PR selection, including drafts, is available as a fallback.
   Configured analysis then chooses scanner producer groups.
   Every available channel is visible; CodeRabbit, the governed AI reviewer, and secret-protection posture
   require explicit opt-in, while all other approved-default channels start selected. Shared producer
   groups must be selected together. The scanner list is expanded by default and reports
   selected, available, and total configured counts. Every enabled or explicitly deferred
   channel is visible; disabled channels explain whether they are deferred,
   unavailable, not applicable, or require setup. CodeRabbit is available only for an
   open PR.
3. **Review exact revision** resolves the branch/PR/SHA server-side and displays the full
   immutable SHA, fork head and base provenance where applicable, selected channels,
   readiness, matching cached evidence, and the GitHub Actions/vendor usage caveat. No
   work starts until **Confirm and start analysis**. A moved branch or PR invalidates
   the preview; refresh it rather than silently retargeting. **Run again** explicitly
   forces selected channels instead of reusing matching evidence.
4. Follow request, producer, and per-channel progress through **Preparing**, **Analyzing**,
   **Ready**, or **Needs attention**. A 202 means accepted/preparing, never completed.
   While work is active, the project tracker shows elapsed time, completed and active
   channel counts, and a direct link to the exact GitHub Actions run. Runtime varies with
   repository size, selected scanners, and GitHub runner availability.
   Different projects, revisions, and selected scanner lanes may execute concurrently;
   active project/SHA duplicates merge missing channels. `NOT_SELECTED`, `NOT_APPLICABLE`,
   `DEFERRED`, failures, and validated completion are separate states. Not-run states do
   not increase completion totals, satisfy a selected lane, or enter the reuse cache. Same-SHA results
   replace only successfully validated selected-channel evidence; failed attempts do not
   erase the previous valid evidence.
   Only the newest accepted request is tracked for a project. If its retained producer
   identity does not match, the obsolete tracker becomes terminal **Superseded** instead
   of polling indefinitely or appearing beside the authoritative request.
5. The source-only report remains one current report per configured repository. A new SHA
   replaces it only after the first valid channel result; preparing/analyzing work and failures
   preserve the prior report and its SHA. PR review evidence is stored in a separate
   current overlay keyed by project, PR, head repository/SHA, base SHA, tooling, and
   profile; it is never merged into source-only findings. Readers can inspect reports;
   only writers can submit, and no cancel control is provided.
3. Overview places report-derived visual evidence near the top: actionable severity,
   category, scanner, rule, scanner-completion, scanner-overlap, and affected-directory
   views, followed by
   cautious investigation suggestions. Empty values remain zero or unavailable exactly
   as reported. Missing category metadata is labelled unavailable instead of being drawn
   as a misleading empty chart. Coverage limitation counts use the same channel set as
   the accompanying names, including deferred and not-applicable channels. Display labels
   remove runner-local prefixes and Markdown URL syntax while filters and evidence retain
   the exact underlying scanner values. No invented quality score or proven-root-cause claim.
4. Issues combines text, severity, category, scanner, rule, multiple exact file paths, directory, source-location
   and scanner-overlap filters. Severity, category, scanner, rule, file, and directory selectors accept multiple
   values. Values within one selector use OR semantics; separate selectors combine with AND semantics. Selectors are searchable where useful. Clear filters
   resets the selection; overview shortcuts clear unrelated filters. Group by rule,
   scanner, category, file, directory, or an exact searchable `file:line` location. The file picker supports
   searching and retaining several paths at once; repeated `file` URL parameters preserve that scope in shared links.
   The filtered PDF uses the same multi-value selection rules and records every selected value in its frozen filter provenance. Location also supports
   all located findings and missing-location evidence. Filters remain in the project URL. Open an issue for explanation, source line highlighting,
   immutable GitHub links, reporting scanners, applied rules, scanner-family and retained-observation counts, supporting observations,
   and related evidence. Shared rules/locations mean
   related findings, not proof that one fix resolves the entire group.
5. Scanners shows usable evidence, unavailable/setup-required channels, execution
   failures and deferrals separately from source findings. Unknown counts are not zero.
6. Connections verifies the selected project through the live project-integration
   API, including App access and both workflows. An unavailable check disables its
   launch shortcut. Settings identifies the selected project's configured or portable
   source profile, reports how many channels can be submitted together, separates vendor
   lanes, and groups terminal evidence using the versioned
   [channel status contract](CHANNEL_STATUS_CONTRACT.md) rather than
   treating only literal `COMPLETED` as healthy. Successful routing does not prove all
   scanners completed.
7. Repositories lists only the fixed trusted projects. Authorized collaborators can inspect
   reports, preview revisions, and explicitly submit; administrators alone
   manage the central registry. The connected self-analysis target does not publish native
   findings back to its source repository.

Results refresh from published data, not directly from partially written scanner
outputs. The static UI is not rebuilt for a report. Matching channel evidence is reused
unless the user selects **Run again**. Superseded full-SHA assets are removed only after
the replacement manifest is committed. Scheduled reconciliation recovers accepted
requests but never starts scans from discovered refs. Source-executing jobs receive no
vendor/publication credentials, and no findings, comments, checks, SARIF, commits, or PRs
are written to any source. GitHub Actions artifacts in the public service repository
remain publicly accessible outside the signed-in dashboard. See the
[system architecture](../architecture/SYSTEM_OVERVIEW.md) and
[production readiness](../operations/PRODUCTION_READINESS.md) for boundaries and verification status.

The Projects register consumes `project-register-v1`. It refreshes every eight seconds
while any project is preparing or analyzing, every 90 seconds while all projects are
idle, pauses while the tab is hidden, and refreshes immediately when visibility returns.
Manual refresh has a three-second cooldown and shares the in-flight request. Publication
invalidates both the registry and report-manifest caches through one refresh signal.
The UI retains the last valid register if a refresh fails, reconciles entries by project
ID so unchanged cards keep object identity, and announces lifecycle or scanner-count
changes through a polite live region. After launch it immediately marks that project as
Preparing and then forces an authoritative refresh.

Report validity is independent of repository freshness: a partial report remains
reviewable at its immutable published revision while a different preferred-branch head
offers **Run analysis** and **Review prior evidence**. The Worker, rather than the UI,
resolves the primary and secondary actions. Revision, coverage, publication time, and
report status are always read from the same canonical report object.

Deep project links begin fetching the lazy workspace bundle while authorization is
verified. Concurrent report consumers share one in-flight manifest read per project;
the completed manifest keeps its 60-second browser cache. Report assets still require
the authorized session and retain their compressed-byte length and SHA-256 integrity
checks before decompression and parsing.

In-workspace tab, finding, and evidence-filter routes use history navigation while
preserving the reader's viewport. They do not assign `location.hash` directly, because
native hash navigation scrolls the document before the replacement view is committed.
The live analysis tracker also opts out of browser scroll anchoring so polling updates
cannot pull the report away from the evidence currently being reviewed.

## Public landing bootstrap

The unauthenticated root page uses a lightweight public entry so the landing page can
render without loading React or authenticated workspace modules. OAuth callbacks and
workspace hashes dynamically load the existing React application; authentication,
session verification, and registry access remain owned by that application. The UI
build enforces initial landing JavaScript, CSS, and font budgets from the Vite manifest.

For repository deployments, the authenticated entry knows at build time that access is
required and does not repeat the public configuration request during same-tab session
restoration. The verified `auth-bootstrap-v1` response remains the only source of the
session and trusted registry. Header branding uses the bundled responsive WebP assets,
and repeated project actions expose repository-qualified accessible names while keeping
their concise visible labels.
