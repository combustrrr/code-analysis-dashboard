# Threat Reports

The dashboard publishes a deterministic Threat Report for each newly collected
analysis. Threat Report is a security-oriented view that also includes dependency,
infrastructure, quality, reliability, advisory, and unknown observations.

## Contents

- Evidence state, source classification, scanner-reported severity, and category
- Scanner message, file, and source line
- Catalog-backed explanation, potential impact, and remediation steps
- Scanner/AI evidence provenance and catalog/fallback guidance provenance
- Coverage, incomplete-channel warnings, report identity, and limitations
- Analysis request identity and report-generation timestamp

Reports are generated during publication from the existing normalized canonical
observations. The report layer does not rediscover or deduplicate observations. Guidance is
advisory and does not generate or apply patches.

Every report is revision-bound evidence, not a statement about the latest default
branch. Reconciliation must compare its repository, target SHA, tooling SHA, coverage
state, and truncation state with current source before treating its counts as current.
Deliberate security canaries and scanner benchmark seeds remain labeled validation
evidence and must not be presented as production vulnerabilities or gate-eligible rows.

`threat-report-v2` carries the strict `finding-evidence-state-v1` object on every
retained row. Scanner output begins as observed. Only an authorized transition can record
confirmation. Review transitions retain a digest-bound authorization evidence reference.
JSON, Markdown, and PDF show the same state and source classification.
Reports created before this contract remain readable as historical evidence, but their
rows are incomplete and cannot be inferred as confirmed.

For large analyses, the Threat Report keeps complete counts and includes the
highest-priority finding details that fit its item and byte limits. It displays
the retained count, and the paginated Findings view retains the full evidence.

Completed producer runs are collected only when the exact run/attempt handoff
artifact is present and usable. Missing or expired handoffs are reported with the
expected artifact identity and re-queued through the bounded recovery path instead
of remaining indefinitely in collection.

## Identity and exports

Stored reports are immutable for the analyzed target SHA, report schema version,
guidance catalog version, and generator version. The dashboard supports authenticated
private links, JSON download, Markdown download, and generated PDF download.

Reports preserve secret redaction and treat scanner-controlled values as untrusted
text. Incomplete channels remain visible and are not interpreted as zero observations.
Future provider-generated AI rows must pass the strict Phase 2A output gate and retained-
text DLP before they may enter this advisory surface; malformed output never reaches the
report. This contract does not claim that a live provider is configured.

The screen is optimized for review and export: severity colors, coverage status tokens,
responsive tables, and high-contrast light/dark themes are provided by the Threat Report
view. PDF output is generated locally from the already fetched, authenticated report JSON;
it does not call a PDF service or refetch evidence. Complete export always contains every
retained observation. Filtered export freezes the active query, severity, evidence state, category, scanner,
rule, file, directory, source location, and guidance
filters at click time and is unavailable until at least one filter is active.

PDF files identify the exact source SHA, analysis, report, tooling, catalog, generator,
coverage state, limitations, and a distinct export timestamp. Source locations link to the
exact GitHub SHA when the repository identity is valid. Every complete or filtered export
is generated as one PDF document. Generation must finish before the download is offered,
so a failed export never produces a partial file. JSON and Markdown remain available as
lossless alternatives for downstream processing.

## Publication and target boundaries

Native SARIF publication is disabled for every configured target. Source-executing and
diagnostic jobs are read-only, reconciliation has no checks or security-events write
authority, and connected self-analysis follows the same no-source-feedback rule as the
observer projects.

Reports are scan-key-only: the Worker serves only the selected immutable manifest and
its assets after exact identity checks. Missing or unpublished targets are not
reconstructed and are not represented as zero findings.
Targets must be a repository branch, open pull request, or full 40-character commit
SHA; local working trees and uncommitted changes are unsupported.

## Evaluation Guardrails

The configured Kavach evaluation accepts only the `Testing` branch, freezes its
resolved commit SHA before dispatch, and uses a deterministic idempotency key that
includes the source repository, target SHA, tooling SHA, and scanner profile digest.
The durable evaluation state records `evaluation_target_sha`,
`evaluation_dispatches_used`, `evaluation_paused`, and the persisted request ID.
The one-dispatch budget remains consumed after completion, failure, timeout, or an
uncertain dispatch; an operator must reset it explicitly. Normal non-evaluation
projects retain the general two-slot reconciliation policy.

Refreshing or reopening the dashboard is read-only. Only an explicit Fast analysis or Configure analysis
action can consume this budget. If a deterministic request asset already exists in the
analysis request release, the Worker returns it as queued instead of uploading a
duplicate. A reset clears only the evaluation lock; it does not delete report evidence.

Threat reports are served only from the exact immutable scan manifest. If a scan did
not publish the required asset, rerun that scan; the Worker does not synthesize one.
