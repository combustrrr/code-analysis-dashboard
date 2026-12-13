# ADR-0011: Admit App-installed repositories with fenced lifecycle identities

Status: **Accepted**

Date: 2026-12-13

Issue: [#460](https://github.com/combustrrr/code-analysis-dashboard/issues/460)

## Context

Phase 3B can discover an owner-approved GitHub App repository and propose its managed
bootstrap workflow, but setup is not analysis authority. A repository outside the static
registry needs an independently revocable identity, immutable ref validation, and a
private-source handoff that never gives App credentials to source-executing jobs.

## Decision

The Worker issues `repository-admission-v1` only after live installation/repository admin
reauthorization, a matching setup receipt, and verification that the managed workflow is
merged on the server-derived default branch. The signed record and queue fence are bound
to `(installation_id, repository_id)`, a monotonic generation, and tenant
`ghapp-<installation_id>-<repository_id>`. Dynamic strict-v6 requests repeat that record
and its digest; trusted Python producers reconstruct runtime configuration only after
validating the digest and tuple.

Default branch, named branch, same-repository open pull request, and full commit targets
are resolved with a one-repository installation token. The server canonicalizes every
selection to an exact SHA. Closed/deleted-head PRs, fork PRs without an explicit policy,
lookalike refs, and changed previews fail closed.

For admitted repositories, a coordinator-only handoff job obtains a short-lived
contents-read token, checks out the exact SHA without persisted credentials, validates a
bounded snapshot, and uploads it with one-day retention. Scanner jobs receive the
snapshot through Actions artifact read permission; they never receive the App token.
External vendor lanes are withheld from this path until a separately reviewed private
source-egress policy exists.

Revocation advances the generation, revokes scanner-specific BYOK slots, cancels active
queue records, and rejects subsequent admissions and claims. Deletion additionally
removes repository report/index and state objects, clears the onboarding/admission state,
and retains only a value-free tombstone. Every interactive operation reconciles live App
and repository access; token mint failure stops already queued source handoff after an
installation removal. GitHub webhooks remain disabled, so uninstall detection is
reconciled at use rather than claimed as instantaneous push notification.

## Consequences

- The static registry remains authoritative for its existing projects; dynamic projects
  are derived only from a verified admission carried by strict v6.
- An App installation, setup PR, or setup receipt alone cannot launch analysis.
- Scanner result paths and BYOK tenants use the numeric repository plus admission digest;
  report reads require the matching installation ID and active stored admission.
- Local working trees and cross-repository fork PRs remain unsupported.

## Rollback

Disable the admission UI/routes and stop the coordinator before reverting producers.
Revoke each active scope so requests and BYOK slots are fenced, retain the Durable Object
schema/tombstones, and revert the Worker, generated workflows, and UI together. Existing
static-registry analysis remains available. Report deletion is destructive and is never
part of an automatic code rollback.
