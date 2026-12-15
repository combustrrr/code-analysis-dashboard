# ADR-0013: Parallelize authenticated boot and batch the first report read

Status: **Accepted**

Date: 2026-12-15

## Context

An authenticated workspace route loaded the React application chunk before starting
`GET /api/bootstrap`. Opening a report then waited for the scan index, exact manifest,
and first evidence asset in three serial network round trips. Private report requests
also repeated GitHub authorization and project-identity work that a still-fresh,
server-verified session had already completed. The result was avoidable boot and report
latency, especially on higher-latency links.

Performance work must not turn authorization or report evidence into ambient browser or
CDN cache state. Logout, expiry, confirmed revocation, canonical scan identity, and
asset integrity remain fail-closed boundaries.

## Decision

1. When the Pages shell detects a workspace route or opaque session handle, start the
   authenticated application import and the session bootstrap request in parallel. A
   single in-memory promise is shared with the React authentication hook; no credential
   or bootstrap response is written to persistent storage.
2. Reuse the existing Durable Object authorization only while it remains bound to the
   same immutable user, login, execution-repository ID, and 60-second freshness window.
   Cache the resulting project register in Worker memory for at most 15 seconds, keyed
   by opaque session handle, verified repository ID, and authorization timestamp. Clear
   that cache on logout. Mutations, `/api/session`, expired authorization, and confirmed
   revocation still perform live checks; confirmed revocation deletes the session.
3. Add `report-bootstrap-v1`, a read-only endpoint that returns the canonical scan index,
   selected exact manifest, and at most one allowlisted initial evidence asset. The
   initial asset is omitted above the configured bound (4 MiB hard maximum). The Worker
   and browser both validate its manifest membership, declared byte length, and SHA-256
   digest. No legacy path or unverified fallback is attempted.
4. Enforce the behavior with an authenticated Playwright performance budget that checks
   application boot duration, chunk/bootstrap overlap, and a single initial report API
   request. Keep revocation and tampered-evidence tests mandatory.

## Consequences

- Authenticated boot no longer serializes the application chunk and bootstrap network
  delay, and first report open collapses three client round trips into one.
- Worker memory caches are bounded accelerators, not authorities. They disappear on
  isolate eviction and cannot outlive their authorization timestamp or explicit logout.
- A confirmed GitHub revocation can be observed after at most the existing 60-second
  read freshness window. This is the unchanged documented read-access bound; writes and
  explicit session checks remain live.
- Rolling back removes the prefetch, short register cache, and batch consumer. The
  existing exact scan index, manifest, asset objects, and Durable Object sessions need
  no migration or data rollback.

## Rejected alternatives

- Browser, service-worker, or CDN caching of private bootstrap/report responses: it
  creates a broader credential and revocation boundary.
- Extending the authorization TTL: it improves latency by weakening revocation timing.
- Returning an unbounded first report asset: a large report could exhaust Worker or
  browser memory.
- Falling back silently after an invalid batch: integrity or schema failure must remain
  visible and fail closed.
