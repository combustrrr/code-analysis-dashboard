# Project analyst workspace

The authenticated project workspace is a current-report command center. One verified report remains authoritative for each configured project. A newer analysis does not hide or replace that report while scanners are running.

The visual hierarchy uses the [responsive screen system](RESPONSIVE_SCREEN_SYSTEM.md)
without changing evidence semantics. The revision rail and analysis action form the command
strip, tab navigation stays on one bounded row, and Overview moves from a 12-column large
canvas to a two-column medium workspace and a focused small task screen. Severity, coverage,
revision freshness, and investigation actions determine emphasis; decorative business
metrics are not introduced. Selected findings replace the list canvas with one full-width
review surface so filters and an empty split column do not compete with source evidence.

## Routes and cutover

- `#/projects/:projectId` opens Overview.
- `/issues`, `/coverage`, and `/report` are the four evidence destinations with Overview.
- `#/projects/:projectId/run` is a dedicated analysis-configuration screen, not a modal over
  a second workspace route.
- `#/projects/:projectId/progress?request=<requestId>` is contextual and is not a fifth tab.
- Starting analysis from a published report leaves the current route and filters intact and shows a sticky progress banner. The banner names both the exact target being analyzed and the separately displayed published target/SHA so an in-flight PR can never make an older `main` report look current.
- The dedicated progress route opens a newly verified target after publication. Other routes present an explicit switch action so an analyst is not interrupted during review.
- Opaque target, request, and issue identifiers are bounded and reject controls, traversal segments, slashes, backslashes, null bytes, and encoded traversal. SHA fields are validated separately by the publication boundary.

## Evidence loading

Publication uses an immutable `analysis-report-v1` manifest and content-addressed gzip assets under the required scan key. `analysis-scan-index-v1` exposes only bounded branch/PR discovery metadata and the preferred scan key. Every publication contains `project-overview.json` with schema `project-overview-v1`.

1. The project shell loads only the manifest.
2. Overview loads the required `project-overview.json` and derives its shell metrics from that compact document. Missing or incompatible documents fail closed.
3. Issues loads the required `findings-catalog.json` and the first immutable 500-row `findings-pages/<page>.json` document. The analyst explicitly loads the remaining pages before report-wide search and filters become available. Remaining pages use at most four concurrent requests, publish progress incrementally, preserve already verified pages after a failure or cancellation, and offer retry for only the missing pages. This prevents both an incomplete result from being presented as complete and an unbounded request fan-out.
4. Issue detail loads its existing 100-finding detail page and then its separate source document when available.
5. Coverage loads the required compact `coverage.json` channel projection. Active and Ready catalog buckets initially mount at most 12 cards each; collapsed buckets mount no cards. Execution evidence begins as outcome counts and mounts only the selected group, also capped at 12 until explicitly expanded. Reports uses the overview metadata and loads export code only after navigation.

`project-overview.json`, `coverage.json`, `findings-catalog.json`, every findings page, every locator bucket, `report.json`, and `findings.json` have independent content-addressed gzip delivery boundaries. Deep-linked findings use one of 16 `finding-locators/<hex>.json` buckets to resolve the existing detail shard without downloading the complete catalog. Existing manifests remain valid, but they retain their original packing until the project is republished.

Overview, Issues, Coverage, Reports, and contextual Progress each have a statically analyzable dynamic-import boundary. The production budget check fails if any tab stops being an independent lazy entry. Reports then loads the threat-report interface only when opened.

PDF generation runs in a dedicated module Web Worker. The worker and jsPDF are absent from the landing, workspace shell, Overview, Issues, and Coverage dependency graphs and are requested only after an analyst starts a PDF export. It reports bounded progress through the existing polite live region, yields after each 20-finding batch, supports cancellation by terminating the worker, and returns only the completed Blob to the UI thread. Navigating away terminates an active export and no partial download is created.

Issues mounts 50 table rows per page on larger screens and 20 evidence cards per page below
700px. Mobile cards replace compressed table columns, while the four workspace destinations
remain on one horizontally bounded navigation row. Opening a finding below the large-screen
breakpoint uses a dedicated route screen with a clear return action and contained source-code
overflow. Source excerpts are React text children, never HTML. GitHub links continue through
the trusted URL helper and open with opener isolation.

The Issues surface follows a read-only evidence-IDE model. The report list is a bounded issue queue with compact filters and scanner-support indicators. Opening a finding hides the queue controls and gives the inspector the full canvas. Source context uses an editor-like frame only to clarify immutable path and line provenance; it remains inert React text, exposes no editing or execution controls, and never introduces syntax parsing or HTML injection.

Remaining modal setup surfaces render outside the application root, mark the background root
inert and hidden from assistive technology, contain keyboard focus, restore focus to the
opener, and restore the document state on close. Navigable Run Analysis and Issue Detail work
use route screens instead. Initial finding hydration uses a loading state rather than a false
empty-result message.

## Sanitized audit bundle

Each new publication creates one content-addressed `audit-<sha256>.zip`. It includes sanitized normalized SARIF, report JSON, coverage status, provenance, a bounded Markdown summary, and a manifest of document hashes and schema versions.

It excludes raw scanner logs, provider responses and headers, environment variables, credentials, detected secret values, source copies, code snippets, bucket keys, account identifiers, and Worker metadata. Gitleaks and secret-rule messages are replaced with a fixed value-withheld explanation.

`GET /api/report-export?project_id=<id>&target_id=<manifest-target>&format=audit-zip` requires an authenticated read-capable collaborator. The Worker resolves the trusted project and exact current-manifest target before reading the private R2 key. It supports one valid byte range, `If-None-Match`, ETag, attachment disposition, and direct R2 body streaming. Responses are `private, no-store`.

The Durable Object permits five newly accepted audit downloads per opaque session per rolling minute. A limit returns `429`, `Retry-After`, and `audit_export_rate_limited`.

## Deployment order

Deploy the strict v6 Cloudflare Worker, workflows, and Pages application as one coordinated cutover. Verify `/api/public/config`, `/api/public/scans`, and an authenticated scan-key-qualified report request, then confirm that hashed entry chunks load without console errors. Missing overview or audit-bundle references are invalid publication states, not compatibility states.

Issue-detail navigation uses element anchors rather than restoring an absolute window
offset. Opening a desktop finding focuses and reveals the detail canvas below the sticky
header. Closing the detail restores focus to the originating finding when it remains on
the active page, with the Issues heading as the fallback. Small and medium profiles use a
dedicated detail screen and restore the same finding without retaining an off-screen list
or modal layer. Dynamic
Issues content opts out of native scroll anchoring to prevent catalog and polling updates
from moving the analyst's viewport.

## Compatibility and removal

Every v6 scan manifest must include `project-overview-v1` before the workspace presents
overview, issue, or report evidence. Missing documents fail closed and require a new
scan. Targets without an `audit_bundle` do not advertise an unavailable ZIP.
