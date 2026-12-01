# Changelog

All material changes to official releases are recorded here. Entries follow
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) categories and the project
uses Semantic Versioning.

## [Unreleased]

## [1.0.0] - 2026-12-01

### Added

- First supported coordinated release of the dashboard UI, Cloudflare Worker, and
  scanner contracts.
- Deterministic release archives, per-artifact SPDX SBOMs, signed provenance and SBOM
  attestations, retained offline Sigstore bundles, and clean consumer verification.
- Enforced dependency vulnerability and license review, OpenSSF Scorecard observation,
  an evidence-linked OSPS baseline, and immutable release-revocation records.

### Security

- Removed a critical transitive build-tool vulnerability and added a high-severity
  dependency audit gate for both runtime and development inputs. No secret values or
  embargoed vulnerability details are disclosed by this entry.

### Changed

- Clarified that release tags use a repository-recognized signing identity when one is
  provisioned and otherwise remain annotated, while artifact attestations are always
  signed and independently verified.

### Fixed

- Pinned OpenSSF Scorecard v2.6.0 and the CodeQL SARIF uploader v4.39.5 to their
  peeled repository commits rather than annotated tag objects so upstream
  workflow-identity verification can succeed.

Before creating a tag, move reviewed entries into a dated `## [X.Y.Z] - YYYY-MM-DD`
section. Security entries describe user impact and upgrade action only after coordinated
disclosure is approved; embargoed details remain in the private advisory.
