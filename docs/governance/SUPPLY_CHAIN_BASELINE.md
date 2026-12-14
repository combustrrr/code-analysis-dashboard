# Supply-chain and dependency baseline

Status: assessed 2026-12-14; review due 2027-03-14.

## Dependency policy

Every pull request runs GitHub Dependency Review against the policy in
`config/supply-chain/dependency-policy.json`. New critical or high vulnerabilities in
runtime, development, or unknown scope block the change. Critical findings target seven
days to remediation, high 30 days, moderate 90 days, and low 180 days. Release preparation
must also review existing `npm audit`, scanner, and SBOM evidence; a clean pull-request diff
does not prove the full dependency graph is safe.

AGPL, GPL, SSPL, and Business Source License identifiers listed in the policy are denied
because their obligations or restrictions are not approved for this proprietary service.
This is an automated intake threshold, not legal advice. Unknown, custom, or dual-license
terms require owner review before merge. SBOMs and lockfiles retain package/version/license
provenance for each release component.

An exception is valid only when the JSON register supplies a unique ID, exact GHSA or
dependency, accountable owner, rationale, bounded scope, and ISO expiry date. Exceptions
may last at most 90 days. CI rejects expired, overlong, malformed, or action-config-divergent
entries. Renewal is a new review; it is never automatic.

Scanner runtimes follow the same threshold. Python producers install complete
SHA-256 `--require-hashes` locks, while the Snyk CLI installs a SHA-512 npm lock with
`npm ci --ignore-scripts`. When the newest compatible upstream release still retains a
critical or high advisory, the channel is catalogued as a fail-closed security quarantine
and is not selectable. A quarantine is explicit unavailable evidence, not an exception,
waiver, successful scan, or reason to force an unsupported transitive version.

## OpenSSF Scorecard

`scorecard.yml` runs on `main`, branch-protection changes, a weekly schedule, and manual
dispatch. It pins the action, retains exact SARIF with run/attempt identity, and publishes
observations to code scanning. Operational failure fails the workflow. Individual low
checks remain tracked observations for owner triage rather than being converted into a
misleading pass/fail aggregate.

A Scorecard score is neither proof of security nor proof of OSPS conformance. Some controls
need privileged repository-setting evidence or human assessment, and this proprietary,
publicly viewable repository is not claiming to be an open-source project.

## OSPS Baseline assessment

The machine-readable assessment is pinned to OSPS Baseline `2026.08.28` and intentionally
scoped to release and dependency governance. It records `met`, `partial`, `gap`,
`not_applicable`, or `unverified` with repository evidence. CI fails when its review date
expires or evidence paths disappear.

`OSPS-VM-05.03` is met for this scoped baseline: a live 2026-12-02 check confirmed that
`Dependency review` is a required status check on strict `main` protection, and hosted
runs retain the governed vulnerability and license result. Recheck the external setting
before relying on it because checked-in workflow text cannot prove current protection.

`OSPS-AC-03.01` remains unverified in the repository because primary-branch protection is
privileged external state. The live check found strict `CI`, `Scanner compatibility`, and
`Dependency review` status requirements, but no required pull-request review and no
administrator enforcement; keep this item unverified until the intended protection policy
is explicitly chosen.

Release controls for unique versions, reviewed change logs, standardized dependency
management, signed hashes, verification instructions, support/EOL, and remediation policy
map to `SUPPORT.md`, `CHANGELOG.md`, the release runbook, and the protected workflow. The
assessment is a point-in-time evidence map, not certification, audit, score, or guarantee.
