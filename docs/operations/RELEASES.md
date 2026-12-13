---
title: Versioned releases and verification
description: Build, attest, publish, verify, revoke, and correct immutable releases.
---

# Versioned releases and verification

## Scope and prerequisites

This runbook covers the coordinated UI, Worker, and scanner-contract archives published
by `release.yml`. The scanner archive contains service-owned configuration, generated
workflows, reusable workflows, and scanner adapters. It never copies product backend or
web UI runtime files. The repository currently publishes no container image or package
registry artifact. Any future image, package, manifest, or deployment artifact must be
added to the manifest, hash set, SBOM generation, attestations, and clean consumer test
before it can be distributed as part of a release.

Before the first tag, configure a GitHub Environment named `release` with required
reviewers, deployment restricted to `v*` tags, no long-lived secrets, and the
environment-scoped variable `RELEASE_ENVIRONMENT_GUARD=protected-release-v1`. Both write
jobs fail closed without that marker. Enable immutable GitHub Releases and rules that
prevent version-tag updates or deletion. Require the stable `CI`, `Scanner compatibility`,
and `Dependency review` checks on `main`. Repository settings are prerequisites: a workflow
reference alone does not prove those controls are enabled.

Live setting verification on 2026-12-01 confirmed repository release immutability is
enabled and created the `release` Environment with `combustrrr` as required reviewer, a
tag-only `v*` deployment policy, and the environment guard variable. Recheck this state
before every release; administrators currently retain GitHub's environment-bypass ability.

Only a reviewed commit on `main` may be tagged. The release pull request must update
`CHANGELOG.md`, `SUPPORT.md` when support status changes, dependency exceptions, and the
OSPS assessment where applicable. Never place embargoed vulnerability details in a public
commit or changelog; keep them in the private advisory until disclosure is approved.

## Release contents and trust separation

The tag-triggered workflow accepts only stable `vMAJOR.MINOR.PATCH` identifiers.

1. `build` checks out the exact tag SHA without persisted credentials, installs the UI
   lockfile with lifecycle scripts disabled, builds the UI, creates each archive twice,
   and requires byte-identical outputs. It has read-only repository permission and no
   release, deployment, vendor, or publication credential.
2. Anchore Syft generates one SPDX 2.3 JSON SBOM per staged component. Each archive and
   SBOM is version-named and retained with reviewed release notes, `release-manifest.json`,
   and `SHA256SUMS`.
3. `attest` runs in the protected `release` Environment. GitHub OIDC/Sigstore creates
   SLSA provenance, a release predicate, and an SBOM attestation for each archive. Offline
   Sigstore bundles are retained with the candidate.
4. `consumer-acceptance` starts on a clean hosted runner without a source checkout or
   write permission. It verifies every hash, the exact repository, tag ref, source SHA,
   signer workflow, hosted builder, release predicate, and archive-to-SBOM binding.
5. `publish` re-enters the protected Environment, refuses an existing release, and creates
   the GitHub Release only after clean acceptance succeeds. Its job-scoped
   `contents: write` permission exists solely because `gh release create` must create that
   immutable release and upload the accepted assets; no build or source-executing job
   receives it. It never uses overwrite or clobber behavior.

Test builds remain ordinary CI or workflow artifacts. They cannot enter the release path
without a reviewed changelog entry and immutable tag. A rerun after publication fails
instead of replacing assets. Workflow artifacts are retained for 90 days; the GitHub
Release retains hashes, SBOMs, manifests, notes, and offline attestation bundles.

## Release attestation predicate v1

The custom predicate URI is
`https://github.com/combustrrr/code-analysis-dashboard/attestations/release-manifest/v1`.
It intentionally has no URI fragment because GitHub's attestation query API rejects
fragment-bearing predicate filters. This heading documents that stable identifier. The
JSON predicate is the exact `release-manifest.json` and contains:

- release ID/version and immutable-asset intent;
- repository, exact source SHA, and tag ref;
- workflow ref, run ID, run attempt, and hosted builder;
- locked Node/Python and UI lockfile build inputs; and
- every artifact's name, byte count, kind, and SHA-256 digest.

The signed predicate supplements GitHub-generated SLSA provenance. Predicate content is
workflow-controlled metadata; consumers must also validate certificate identity, signer
workflow, source digest/ref, transparency timestamp, and artifact digest.

## Prepare and publish

1. Move reviewed `Unreleased` entries into `## [X.Y.Z] - YYYY-MM-DD`. Include functional,
   operational, dependency, and safely disclosable security impact plus upgrade action.
2. Update the supported-version table and any compatibility/deprecation statement.
3. Confirm CI, scanner compatibility, dependency review, and the latest Scorecard run.
   Scorecard is an observation source, not proof of security or OSPS conformance.
4. Merge through protected `main`, then create and push an annotated tag at that exact
   SHA. Use a repository-recognized signing identity when one is provisioned; otherwise
   use an unsigned annotated tag and rely on the protected branch plus the separately
   signed artifact attestations. Never create an unverifiable ad hoc signing identity:

   ```shell
   git tag -a vX.Y.Z <exact-40-character-sha> -m "Code Analysis Dashboard vX.Y.Z"
   git push origin vX.Y.Z
   ```

5. Approve only the protected Environment jobs whose displayed tag and SHA match the
   reviewed release. Retain the release URL, exact SHA, workflow run/attempt, hashes, SBOMs,
   attestation bundles, dependency result, Scorecard evidence, and support status.

If any pre-publication job fails, do not move or recreate the tag. Fix the cause through a
new reviewed commit and choose a new patch version. A failed or partial candidate is not an
official release.

The `v1.0.0` candidate at source SHA
`b40970b836138108d7a61fa1c11cc0d82333d24b` stopped at clean consumer verification in
workflow run `46713952789`, attempt `1`: GitHub rejected the fragment-bearing custom
predicate query before publication. The fixed tag and retained signed workflow candidate
remain historical evidence; no GitHub Release was created and the tag must not be reused.

## Consumer verification

Use GitHub CLI 2.98 or later on a clean machine. Download into an empty directory and set
the expected tag and SHA from an independently reviewed source:

```shell
gh release download vX.Y.Z --repo combustrrr/code-analysis-dashboard --dir release-vX.Y.Z
cd release-vX.Y.Z
sha256sum --check SHA256SUMS
gh attestation verify code-analysis-dashboard-ui-vX.Y.Z.tar.gz \
  --repo combustrrr/code-analysis-dashboard \
  --signer-workflow combustrrr/code-analysis-dashboard/.github/workflows/release.yml \
  --source-ref refs/tags/vX.Y.Z \
  --source-digest <exact-40-character-sha> \
  --deny-self-hosted-runners
gh attestation verify code-analysis-dashboard-ui-vX.Y.Z.tar.gz \
  --repo combustrrr/code-analysis-dashboard \
  --signer-workflow combustrrr/code-analysis-dashboard/.github/workflows/release.yml \
  --source-ref refs/tags/vX.Y.Z \
  --source-digest <exact-40-character-sha> \
  --predicate-type https://spdx.dev/Document/v2.3 \
  --deny-self-hosted-runners
```

Repeat both attestation commands for the Worker and scanner-contract archives. Also verify
the custom predicate type from the release manifest and compare its signed predicate to
the downloaded `release-manifest.json`. For offline verification, use the matching
`*.sigstore.json` asset with `--bundle`; acquire the GitHub trusted root independently.
Expected success identifies this repository, `.github/workflows/release.yml`, the tag ref,
the exact SHA, and a GitHub-hosted runner. A hash, identity, source, timestamp, or predicate
mismatch is a hard failure; do not install or deploy the artifact.

Before use, fetch `config/supply-chain/revoked-releases.json` from the currently protected
`main` branch through an independently authenticated channel and confirm that the exact
tag and source SHA are absent. This live status check is separate from verification of the
immutable historical bundle; a cryptographically valid artifact can later be revoked.

## Rollback, revocation, and corrected release exercise

Production rollback changes the deployed revision but never mutates a release. Revert the
responsible commit through protected `main` and use the normal scoped Pages, Worker, or
tooling deployment procedure. Record the deployed rollback SHA separately from the release
status.

For a compromised or incorrect release:

1. Download and retain the original assets, hashes, release metadata, attestation IDs, and
   offline bundles before changing status.
2. Add the exact tag and source SHA to
   `config/supply-chain/revoked-releases.json` through protected `main`, with owner,
   timestamp, reason, advisory, and replacement. Update `SUPPORT.md` in the same review.
   Immutable GitHub Release notes and assets cannot be edited; do not delete or replace
   them. Communicate urgent status through the advisory and repository notice while the
   correction is prepared.
3. When immediate online-verification denial is necessary, remove the affected GitHub
   attestation through the owner-scoped attestation API only after preserving its bundle.
   This is an explicit revocation action, not historical evidence cleanup.
4. Prepare a new patch version from a reviewed fix, new immutable tag, new hashes, new
   SBOMs, and new attestations. Never reuse the revoked tag or version.
5. Run the consumer commands against both versions: the revoked online attestation must
   fail when it was removed, the retained offline bundle must still document historical
   provenance, and the corrected release must pass completely.

After downloading both complete release asset sets, generate machine-readable exercise
evidence without modifying either set:

```shell
python -m scripts.code_analysis.release_governance correction-evidence \
  --revoked-assets revoked-release-assets \
  --corrected-assets corrected-release-assets
```

The command requires a later patch in the same release line, a different exact source SHA,
valid hashes/manifests for both versions, and the full historical asset set still present.
It writes `revocation-correction-evidence.json` in the current directory rather than
accepting an arbitrary destination path.

Exercise this process at least annually and after a release-system change. Store the drill
date, old/new versions and SHAs, workflow run/attempts, verification output, and the fact
that old assets remained present. Never perform a destructive attestation revocation as a
simulation against a healthy production release; use a designated drill release.

## Failure handling and post-change checks

- A build, SBOM, attestation, or clean-verification failure blocks publication.
- A missing or incomplete SBOM is not represented as an empty inventory.
- An existing release or moved tag is an incident to investigate, not a reason to clobber.
- Release credentials never enter source-building or analyzed-source jobs.
- After publication, independently download and verify all three archives, confirm the
  release tag still resolves to the recorded SHA, and confirm historical releases remain.
