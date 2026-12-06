# ADR-0005: Store current report assets in Cloudflare R2

- Status: Accepted
- Date: 2026-10-16
- Decision owners: service maintainers
- Related: [R2 migration RFC](../architecture/R2_ARTIFACT_MIGRATION_RFC.md), [free services](../operations/FREE_SERVICES.md)

## Context

Large reports and tens of thousands of findings exceeded practical single-asset and
GitHub Pages delivery limits. Rebuilding the application for every publication also
coupled data freshness to UI deployment.

## Decision

Store an immutable manifest and compressed report shards for every four-part scan
identity `(repo_id, branch_name, pr_number, head_sha)` under
`analysis-scans/<scan_key>/`, plus a bounded `analysis-scan-index-v1` discovery document for the preferred
branch. Store PR overlays and temporary producer artifacts under separately qualified
keys. The Worker serves
authorized report reads. Application assets remain on GitHub Pages.

## Consequences

- Report publication is independent of UI deployment.
- Large reports can be sharded with explicit per-asset and per-project limits.
- Branch and PR publications cannot overwrite one another or replace the preferred-branch view.
- Replacement uploads assets before atomically changing manifest references.
- Operators must manage lifecycle, capacity, and strictly qualified keys. Unqualified report reads are rejected.
- GitHub Actions artifacts remain separate execution evidence and are not made private by
  this storage decision.
