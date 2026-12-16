# ADR-0017: Separate immutable requested channels from attempt claims

Status: Accepted

Date: 2026-12-16

## Context

An `analysis-request-v6` analysis plan and its requested channels are digest-bound at
admission. Queue recovery may need to retry only channels that are not already terminal.
Mutating `intent.requested_channels` to that retry subset breaks the immutable plan and
causes a valid request to fail provenance validation. The coordinator also previously
recorded the failed queue state without making the GitHub Actions conclusion fail.

## Decision

Keep the admitted v6 intent unchanged for the request lifetime. Return a separate,
canonical `claimed_channels` list for each fenced attempt. The Python contract accepts
that list only when it is non-empty, sorted, unique, and a subset of the immutable
requested channels. Scanner execution and its dispatch identity use the attempt subset;
the embedded queue intent retains the complete request. Vendor jobs gate on the attempt
subset, and the publisher requires matching completed canonical evidence before reusing any
requested channel outside that subset. A `run_again` request may reuse such evidence only when
it was published by the same durable request; evidence from an older request remains excluded.

Expected validation rejections expose only an allowlisted diagnostic code and field path.
After the coordinator records a failed fenced completion for invalid provenance or
missing publication, it exits non-zero so Actions and the durable queue agree.

## Alternatives considered

- Rewriting the admitted intent for every retry invalidates digest-bound evidence.
- Re-running every completed channel wastes capacity and weakens recovery semantics.
- Logging exception text can disclose untrusted payload values or credentials.
- Leaving the workflow green after a failed queue completion hides operational failure.

## Consequences

New Worker claims include `claimed_channels`. The validator remains compatible with
already-stored claims that omit it by treating the immutable requested set as the full
attempt. Partial recovery has a distinct dispatch identity while publication retains the
canonical request and scan identity. Operators can diagnose the rejected field without
receiving request contents.

## Rollback

Revert the Worker, Python contract, and generated coordinator together, then redeploy the
Worker and promote the matching tooling/workflow definition. Existing Durable Object rows
need no migration because their stored intents are unchanged. Requests created by the
reverted version continue to use the complete requested-channel set.
