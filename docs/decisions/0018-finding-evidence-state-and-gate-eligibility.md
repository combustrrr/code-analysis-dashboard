# ADR-0018: Separate scanner observations from reviewed findings

Status: Accepted

Date: 2026-12-18

## Context

Canonical fingerprints preserve stable scanner identities, but a stable identity does not
prove that a reported condition is reachable, exploitable, or even a defect. The previous
report contract grouped deterministic scanner output, external SARIF, AI advice, fixtures,
and historical rows under a general finding label. The PR ratchet then considered severity
and net-new status without one shared evidence-state predicate. That could make an
incomplete or unverified record appear more authoritative than its retained evidence.

## Decision

Every newly canonicalized scanner row carries strict `finding-evidence-state-v1`
metadata. Its initial state is `observed`. The contract records source classification,
gate candidacy, gate reasons, current scanner support, and a continuous transition history
with actor, time,
reason, exact source identity, scanner and tooling identity, policy identity, expiry, and
supporting evidence references. Review transitions also retain an authorization evidence
reference. Unknown fields, illegal transitions, discontinuous or non-monotonic history,
cross-repository identity changes, and malformed timestamps are rejected. Python producers
and browser readers use the same strict RFC 3339 calendar and precision rules.

The allowed lifecycle is explicit: `observed`, `reproduced`, `confirmed`, `disputed`,
`false_positive`, `accepted_risk`, `incomplete`, `fixed`, and `regressed`. Review states
require an authorized reviewer. Accepted risk requires an expiry. An expired accepted-risk
decision evaluates as its prior state without rewriting history.

Reviewed decisions in `triage-registry.json` are projected only when the decision names
the exact current source SHA and an explicit review scope. Confirmation and accepted risk
also require recorded impact. The transition retains a digest of the exact review record,
the projection time, and the original reviewer and review time in its reason. Legacy or
other-revision decisions remain triage context but do not become current evidence.
Future-dated review decisions cannot be projected before their recorded review time.
Noncanonical review or expiry timestamps remain visible as unreviewed projection errors;
they cannot abort sibling scanner evidence or become authorization.
Expired decisions evaluate as their prior state. A `DEFERRED` scheduling decision does
not infer confirmation or another evidence state.

The registry is a maintainer-controlled file in the protected tooling repository. Its
required review and exact-head merge gates are the authorization boundary for the named
reviewer record. A reviewer string or self-authored digest supplied by a scanned source
repository is not authorization and must never be projected.

Source is classified as production, generated, test, benchmark fixture, security canary,
third-party artifact, or unknown. Fixture, canary, generated, AI-only, external, unknown,
historical, partial, stale, and provenance-incomplete evidence fails closed for enforcement.
The shared gate predicate also requires the exact current source, a complete report,
verified provenance, a stable net-new fingerprint, the configured severity threshold, and
no valid waiver. Exact provenance includes the run attempt, tooling SHA, profile digest,
and policy digest. A per-finding provenance mismatch makes an enforcing ratchet
incomplete, never successful. The retained ratchet and its credential-owning v1 feedback
wire preserve the distinction between incomplete baseline and incomplete finding evidence.
The Worker deploys before the promoted producer; feedback fails closed as unavailable while
their exact identity or evidence-state shapes differ. The report, SARIF, PR check, summary,
and browser use the same predicate and vocabulary.
If any net-new row makes the ratchet evidence incomplete, every row is non-gating for that
evaluation and carries `report_incomplete`; enforcement exits incomplete rather than
publishing a partial blocking count, while bounded PR feedback remains available.

When an unchanged observation is reused within the same immutable revision, the retained
row is marked `evidence_reused`. It keeps its original producer run and attempt while the
repository, branch, pull request, head SHA, tooling SHA, profile digest, and policy digest
must still match the current report exactly. Reuse across a different revision is invalid.
Gate evaluation records and uses the report's deterministic evaluation timestamp, so an
accepted-risk expiry cannot change merely because a consumer opens the same report later.
Missing, malformed, or timezone-free report timestamps stop current evidence publication;
readers treat historical ambiguity as expired or incomplete rather than consulting their
wall clock.
JSON and Markdown exports retain both the recorded lifecycle state and the effective state
at that timestamp. PR feedback preserves each validated `gateEligible` result so its check
conclusion, comment, retained ratchet, and service exit code use the same blocking count.

Reports created before this decision remain readable but are labeled `incomplete`. They
are never inferred to be confirmed and cannot satisfy an enforcing gate. In v1, moving an
AI advisory to `reproduced` records review evidence but does not convert its provenance into
a deterministic gate candidate. A future promotion contract would require a separate ADR,
schema version, and deterministic reproduction identity.

Same-revision channel reconciliation keeps transition history immutable. Current supporting
observations, scanner families, and exact producer provenance are projected separately in
`current_support`, while `evidence_reused` discloses retained same-revision support. The
reconciler does not rewrite or discard a reviewer-authorized transition after the fact.
New authorized transitions produced by the current same-revision scan are appended only
when they form a valid continuation. Conflicting histories remain immutable and make the
finding explicitly incomplete and non-gating.
When a replaced scanner no longer supports a retained row, its observation references and
family are removed from `current_support`. Malformed retained metadata is converted to an
explicit historical `incomplete` state instead of aborting the other valid channel evidence.
Malformed producer identity fields are normalized to non-authoritative placeholders and
recorded as `incomplete_evidence`; they never become candidates or silently stop sibling rows.

## Alternatives considered

- Renaming the UI alone leaves automation and exports semantically inconsistent.
- Treating deterministic scanner output as confirmed confuses repeatability with impact
  validation.
- Treating multiple scanner matches as confidence hides correlated false positives.
- Dropping fixtures or historical rows removes useful validation evidence. Classification
  keeps them visible without adding them to production vulnerability totals.

## Consequences

Headline counts now distinguish scanner observations, reproduced findings, confirmed
findings, and incomplete trust data. Users can filter by evidence state and inspect the
latest transition before acting. JSON, Markdown, PDF, SARIF, and PR feedback preserve the
same semantics. New report documents use `project-overview-v2`,
`findings-catalog-v2`, and `threat-report-v2`; readers accept v1 only as historical,
incomplete evidence.

## Rollback

Revert the producer, reader, and feedback changes together and redeploy the previous
immutable tooling and frontend revisions. Stored reports remain immutable. During a
rollback, reports that lack a valid trust contract must stay historical and non-enforcing;
they must not be converted to confirmed or clean evidence.
