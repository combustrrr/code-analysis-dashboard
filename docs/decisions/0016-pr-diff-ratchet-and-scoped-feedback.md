# ADR-0016: Ratchet PR findings against an immutable main baseline

Status: Accepted

Date: 2026-12-16

## Context

Large existing finding inventories cannot be made useful by failing every pull request.
The platform already assigns stable canonical finding identities and publishes reports
under exact branch, PR, SHA, tooling, and profile identities. Pull-request feedback must
reuse those identities without giving comment, Checks, or code-scanning credentials to a
job that executes repository source.

## Decision

Compare the canonical PR finding set with the preferred-branch canonical report by stable
fingerprint. Classify exact set differences as `net_new`, `fixed`, or
`existing_baseline`. Existing findings never block. An enforcing policy blocks only
net-new findings at or above its threshold; the initial repository policy is advisory.
Missing, corrupt, or identity-mismatched baseline evidence is explicit incomplete
evidence and fails closed when enforcement is enabled.

Run comparison during fenced report publication. Store the bounded comparison and its
net-new-only SARIF beside the exact canonical report. Send a bounded feedback envelope to
the Worker. The Worker revalidates active repository admission, same-repository PR scope,
and exact base/head SHAs before minting a one-repository GitHub App token. It then updates
one marker comment, one check run, and the SARIF upload idempotently. Fork PRs are denied
before any write. Source-executing jobs remain credentialless.

## Alternatives considered

- Blocking on all current findings preserves noise and makes adoption impractical.
- Comparing messages or line numbers instead of stable identities causes movement churn.
- Posting from scanner jobs exposes write credentials to untrusted source execution.
- Treating a missing baseline as zero findings falsely labels every current finding new.
- Using only a PR comment loses inline annotations and machine-readable gate status.

## Consequences

The GitHub App needs repository-scoped Issues, Checks, and Security events write
permissions before live feedback can be enabled. Existing installations may need to
approve the permission change. Advisory mode records feedback outages without failing a
scan; enforcing mode requires complete baseline evidence and a successful gate result.
SARIF contains only net-new findings and GitHub maps eligible locations to PR annotations.

## Rollback

Set `pr_diff_ratchet.enabled` to `false` or remove the setup opt-in, then revert the
publisher/Worker adapter. Existing `pr-diff-ratchet-v1` report assets remain inert,
auditable evidence. Revoke the added GitHub App permissions if no other feature uses
them. No Durable Object or R2 migration is required.
