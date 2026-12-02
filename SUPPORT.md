# Version support policy

## Release scope and versioning

An official release is a coordinated snapshot of the dashboard UI, Cloudflare Worker,
scanner contracts, deployment manifests, documentation, and verification evidence.
Official releases use stable Semantic Versioning tags in the exact form
`vMAJOR.MINOR.PATCH`. Branches, workflow artifacts, deployments from `main`, and tags
that do not have a published GitHub Release are test or development builds, not releases.

- **Major**: an incompatible API, report, authentication, configuration, deployment, or
  consumer-verification change.
- **Minor**: backward-compatible functionality, scanner-contract additions, or an
  additive deployment capability.
- **Patch**: backward-compatible defect, dependency, documentation, or security fixes.

The three release archives share one version because they are tested and operated as one
service. No compatibility is promised between components from different release IDs.
Report and request schema compatibility is documented with the change that introduces it;
unknown schema versions fail closed.

## Supported versions

The current release status is:

| Version | Status | Functional fixes | Security fixes | End of support |
|---|---|---|---|---|
| `v1.0.1` | Current | Yes | Yes | Not scheduled |
| `v1.0.0` | Failed candidate; never published | No | No | Not applicable |

The standing support policy is:

| Release line | Functional fixes | Security fixes | Support window |
|---|---|---|---|
| Latest patch of the latest minor | Yes | Yes | Until 90 days after a newer minor is released |
| Latest patch of the previous minor in the same major | Critical/high only | Critical/high only | 90-day transition window |
| Older minor or major | No | No | End of life |

Only the latest patch in a supported minor is supported. Consumers must upgrade from an
older patch before requesting a fix. A major release receives at least 180 days' notice
before end of life when a safe transition is possible. An actively exploited or unsafe
interface may be disabled sooner; the security notice will explain the exception.

The release table in this document must be updated by the pull request that prepares each
release or support transition. Deprecations are announced in the changelog at least one
minor release before removal unless continued operation creates a material security risk.

## Security-update commitments

Privately report vulnerabilities through [SECURITY.md](SECURITY.md). After validation,
the maintainers target a corrected release or documented mitigation within seven days for
critical reachable issues, 30 days for high severity, 90 days for moderate severity, and
the next planned maintenance cycle for low severity. These are remediation targets, not
availability guarantees. Coordinated disclosure, affected versions, and upgrade guidance
are published only when doing so will not expose users prematurely.

## End of life and revocation

End-of-life releases remain available with their hashes, SBOMs, attestations, and release
notes, but receive no fixes. If an artifact must be revoked, maintainers add its exact tag
and source SHA to `config/supply-chain/revoked-releases.json`, update this file, preserve
the immutable original assets and offline attestation bundles, and publish a new patch
release. Historical provenance is never silently replaced or deleted.
