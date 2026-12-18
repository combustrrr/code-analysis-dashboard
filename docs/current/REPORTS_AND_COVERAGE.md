# Reports and Coverage

Status: **Current production UI contract**

The project workspace separates evidence review into two focused sections:

- **Observations** is the interactive investigation surface for searching, filtering,
  grouping, and opening retained scanner observations and their source evidence. A row is
  not a confirmed defect unless its evidence state explicitly records confirmation.
- **Coverage** contains the status, finding count, and explicit evidence limitation for
  every requested scanner channel. It also classifies the complete proposal catalog into
  four mutually exclusive buckets: **Active & Enabled**, **Ready to Unlock**, **Not
  Applicable**, and **Platform Roadmap**. Unknown or unavailable evidence is not
  presented as zero findings.
- **Reports** is an export center. It provides a direct complete issues PDF plus the
  immutable JSON and Markdown source artifacts. It does not repeat the interactive issue
  register or channel table.

The generated PDF includes every retained observation, its evidence state and source
classification, source locations, scanner attribution, remediation guidance, coverage limitations, and immutable report
provenance. Opening these sections or downloading an artifact is read-only and never
submits analysis, modifies a configured source repository, or publishes source feedback.

New reports use `finding-evidence-state-v1`. Scanner output begins as `observed`.
`reproduced` records retained reproduction evidence, and `confirmed` requires an
authorized review decision with impact and scope plus a retained authorization evidence
reference. A `triage-registry.json` entry is projected only when it names the exact
current source SHA and review scope; legacy and other-revision decisions remain context,
not current evidence. Reviewed entries use a digest-bound transition. Disputed, false-positive, accepted-risk,
fixed, regressed, and incomplete states remain separate. Historical v1 reports have no
inferred review decision; the UI labels their rows `incomplete`.

Production source, generated output, tests, benchmark seeds, security canaries,
third-party artifacts, and unknown paths have separate classifications. They remain
visible for audit and scanner validation, but only complete, exact, production evidence
can become a gate candidate. Multiple scanners strengthen the evidence trail but do not
automatically reproduce or confirm a condition.

Gate candidacy is intrinsic to the observation and is not erased when a row is fixed or
temporarily dispositioned. The effective state determines whether it can block. A later
regression can therefore become eligible again, but only when its latest source, run,
tooling, profile, and policy identities match the exact PR report.

Accepted-risk history remains immutable, but readers evaluate its expiry. After expiry,
the effective state returns to the prior confirmed state. For a truncated threat report,
full-population evidence counts remain separate from retained-row counts; the UI does not
relabel the retained subset as the complete report.

Bucket routing is computed from the versioned catalog metadata, immutable
`repo_profile.json`, execution-channel status, and—only for governed AI slots—masked key,
provider, pricing, and hard-budget readiness. Domain/engine filters are URL-backed. The
Not Applicable drawer retains the exact deterministic profile reason, while pending
catalog entries remain visible in Platform Roadmap instead of disappearing. Ready
repo/runtime tools expose a generated helper only; Phase 3A does not write source config,
install a GitHub App, or open a setup pull request.

**Active & Enabled** means an applicable zero-configuration scanner is automatically
selected, or a configured scanner has complete reviewed readiness. Its card separately
reports whether the latest execution evidence completed or needs attention. **Ready to
Unlock** is reserved for an action the user can take: isolated BYOK setup, reviewed
repository/runtime configuration, or an approved external connection. A runtime failure
therefore does not misleadingly move an automatic scanner into a setup bucket.

Catalog entries and execution channels have different denominators. Catalog entries
describe products and adapters; one execution channel can run or aggregate multiple
tools. Coverage labels both totals, mounts only open catalog buckets, and opens one
execution outcome group at a time so the audit inventory remains complete without
creating hundreds of duplicate cards in the initial document.

Each catalog card exposes its operational usage tier, exact SPDX expression, and upstream
attribution link. These labels are informational boundaries, not legal advice. Scanner
coverage and advisory findings do not guarantee secure, compliant, or defect-free code.
Wave A2 findings retain the exact upstream tool version and rule/native identifier where
available. Raw scanner payloads are not report artifacts; adapters normalize safe
repository-relative paths and retain only bounded, sanitized canonical evidence.

The governed AI reviewer is a selectable advisory channel, with live external provider
mode disabled by default. Accepted rows enter only after exact `ai-finding-v1` validation,
one bounded retry, pre-egress DLP, budget reservation/settlement, and stable advisory
fingerprinting. Issue detail labels them as AI advice. Coverage shows secret-free
execution/token/cost state. Invalid responses are quarantined without raw values and
never appear as findings. Existing CodeRabbit review evidence remains a separate
exact-head `AI_ADVISORY` channel.

Customer-controlled CI can also contribute the repository's bounded SARIF 2.1.0 profile.
Accepted findings are labeled **External SARIF** in Issues and retain upstream driver
name/version plus producer repository, workflow, run, and attempt. Coverage presents an
independent `EXTERNAL_SARIF` channel. This evidence passed schema, path, size, digest, and
strict v6 identity checks, but it was not executed by the platform and is never presented
as platform deterministic or AI evidence. Invalid external packages retain zero external
findings and an explicit `INVALID_EVIDENCE` channel state.
## Current workspace contract

The project analyst loading sequence, `project-overview-v2`, and sanitized collaborator audit ZIP are documented in [PROJECT_ANALYST_WORKSPACE.md](PROJECT_ANALYST_WORKSPACE.md). Version 2 adds observation, reproduced, confirmed, incomplete, source-classification, and gate-candidate counts. Audit ZIPs are prebuilt during publication and remain in private R2; the Worker never assembles them on demand or exposes a browser-supplied object key.

Opening a report begins with one `report-bootstrap-v1` request rather than serial scan
index, manifest, and first-asset requests. The response binds the canonical scan index to
the selected exact manifest and may include one allowlisted compressed overview or
coverage shard up to the 4 MiB hard maximum. Both Worker and browser validate the
target/document membership, byte count, and SHA-256 digest. Larger evidence is omitted
from the batch and read later through its exact scan-qualified asset route; invalid
schema, identity, or integrity fails closed without a legacy-path fallback.

A completed strict `analysis-request-v6` publication is successful only after both
the immutable `analysis-scans/<scan_key>/manifest` and the project scan index are
written. The index is the authoritative selector inventory for branch and pull-request
reports. A requested canonical scan that cannot produce its exact manifest and index
fails the publication job; it is never represented as a successful `published=0` run.
