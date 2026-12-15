# External SARIF and declarative vendor connectors

Status: **Current foundation**

Last reviewed: 2026-12-15

Owner: repository maintainers

## Outcome and boundary

Phase 4B accepts a bounded SARIF 2.1.0 profile produced in customer-controlled CI and
reconciles it into the existing canonical v6 report. Vendor credentials, source
checkout, arbitrary commands, and publication credentials do not cross this intake
boundary. The external producer keeps its own account and runtime; the platform accepts
only evidence.

```mermaid
flowchart LR
  source["1. Authorized exact source revision"]
  customerci["2. Customer-controlled CI and vendor credential"]
  sarif["3. SARIF 2.1.0 plus v6 evidence envelope"]
  validate["4. Schema, bytes, digest, path, and identity validation"]
  normalize["5. Stable external fingerprint and canonical normalization"]
  report["6. EXTERNAL_SARIF report and Coverage lane"]
  reject["X. INVALID_EVIDENCE with no partial external findings"]
  sourcejob["Boundary. Platform source scanner jobs"]

  source --> customerci
  customerci --> sarif
  sarif --> validate
  validate -->|"Valid"| normalize
  normalize --> report
  validate -->|"Malformed, oversized, traversal, or mixed identity"| reject
  sourcejob -. "No vendor or publication credential" .-> customerci
```

The envelope binds `request_id`, the complete `scan-identity-v1` tuple, canonical
workflow run, source repository, producer repository/workflow/run/attempt/head SHA,
artifact byte count, and SHA-256. The scan identity must exactly match the admitted
`analysis-request-v6`. A missing v6 request ID, stale SHA, different branch/PR, or
different repository is invalid evidence.

## Accepted SARIF profile

[`external-sarif-v1.schema.json`](../../config/code-analysis/external-sarif-v1.schema.json)
is the strict supported SARIF subset. It requires SARIF `2.1.0`, a named and versioned
driver, bounded rules/results, one physical relative location per result, and bounded
messages/fingerprints. Unsupported fields fail closed; they are not silently discarded.

The intake limit is 10 MiB per SARIF document, 64 KiB per envelope, and 16 envelopes per
canonical run. Artifact and source paths must be canonical relative POSIX paths. URI
schemes, drive letters, backslashes, `..`, absolute paths, query/fragment data, control
characters, and percent-encoded path syntax are rejected. Symbolic links and paths that
resolve outside the retained artifact root are rejected.

Messages and descriptions pass the existing deterministic secret/PII sanitizer before
retention. Code snippets are not accepted in the Phase 4B subset. One invalid envelope
invalidates the whole optional external lane and retains zero external findings; healthy
platform scanner lanes remain independent.

## Provenance and fingerprints

Every accepted result receives a full SHA-256 `external-sarif-v1` fingerprint over the
driver name/version, rule, canonical path and region, native fingerprint, and normalized
message. It remains in a separate `EXTERNAL_SARIF` correlation lane. The UI labels the
finding **External SARIF**, shows upstream driver version and producer run provenance,
and never describes it as platform-executed deterministic analysis or AI advice.

External findings are included in the canonical report but excluded from platform SARIF
and Sonar re-export. This prevents customer evidence from being republished under the
platform scanner identity.

## Declarative connector contract

[`vendor-connector-v1.schema.json`](../../config/code-analysis/vendor-connector-v1.schema.json)
describes a future managed connector without introducing an execution language. It has
no command, arguments, shell, environment, or entrypoint fields. A connector must:

1. use `commercial_or_byok`;
2. declare exact `repo_profile.json` capabilities;
3. pin a container by `@sha256` or a CLI version, HTTPS download origin, and SHA-256;
4. request only hosts in the reviewed
   [`vendor-egress-allowlist.json`](../../config/code-analysis/vendor-egress-allowlist.json);
5. emit bounded SARIF 2.1.0; and
6. bind its non-exportable Phase 2B vault slot to its own connector ID, with browser and
   source-job access both disabled.

The Snyk document under `vendor-connectors/` is a non-executable schema example: its
`.example.json` suffix excludes it from the active connector registry, and its invalid
example registry makes that boundary visible. Activating a connector requires a separate
reviewed change with a real immutable digest and approved egress host.

## Failure and rollback

The channel is optional and is added to a report only when an envelope is present. With
no external artifact, existing reports and channel counts are unchanged. Invalid input
publishes `INVALID_EVIDENCE` for this lane without accepted external findings. Roll back
by disabling/removing the intake call and connector configuration; no queue, R2, vault,
or report migration is required, and previously published reports remain readable.

See [ADR-0014](../decisions/0014-external-sarif-and-declarative-connectors.md) for the
decision and [Reports and coverage](../current/REPORTS_AND_COVERAGE.md) for user-visible
semantics.
