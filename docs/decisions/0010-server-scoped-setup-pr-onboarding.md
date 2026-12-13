# ADR-0010: Use server-scoped GitHub App installations for setup pull requests

Status: **Accepted**

Date: 2026-12-13

Issues: [#137](https://github.com/combustrrr/code-analysis-dashboard/issues/137),
[#148](https://github.com/combustrrr/code-analysis-dashboard/issues/148)

## Context

The fixed project registry remains the authority for analysis and report publication,
but administrators need a safe way to prepare other repositories for later admission.
Client-supplied organization names, repository names, permissions, workflow content, or
tooling revisions cannot be trusted. Direct default-branch writes would also bypass
repository review and protection rules.

The existing GitHub App, OAuth identity, repository profiler, immutable tooling registry,
and Cloudflare Durable Objects already provide most of the required control plane. The
missing capability is one narrowly constrained repository-write operation.

## Decision

Use the signed-in user's current GitHub App installation inventory as the discovery
boundary. On every preview and mutation the Worker re-resolves the selected numeric
installation and repository IDs through GitHub, requires live repository-admin access,
and derives the organization/account, repository name, default branch, base SHA, and
permissions server-side.

Organization defaults are stored per installation in `OnboardingStore`. AI remains
disabled by default. Private-repository scanner selection is filtered by the stored
`usage_tier` allowlist and the immutable repository profile.

Preview profiles the default-branch SHA, reads the promoted tooling SHA from the
validated central project registry, generates the complete managed workflow, detects an
unrelated-path conflict, and returns an exact diff plus a sealed ten-minute preview.
Setup revalidates every identity and digest, then mints a single-repository installation
token limited to `contents: write` and `pull_requests: write`. It may only:

- create `refs/heads/code-analysis/setup-<repository_id>` from the previewed base SHA;
- write `.github/workflows/code-analysis-dashboard.yml` on that branch; and
- open or reuse a pull request to the server-derived default branch.

Reuse is allowed only when the open pull request, deterministic branch, and current head
SHA match the last server-stored setup receipt. A lookalike branch or pull request fails
closed rather than being adopted or modified.

The central GitHub App registration therefore requests Contents and Pull requests write,
but the application allowlist and per-repository token narrow each operation. No
Workflows permission is requested. The installed organization/repository scope remains
an owner-controlled GitHub setting.

## Alternatives considered

- **User OAuth repository scope:** rejected because it would grant a broad user token and
  mix sign-in identity with repository mutation authority.
- **Direct default-branch commit:** rejected because it bypasses owner review, branch
  protection, and conflict resolution.
- **Install a second write-only App:** operationally cleaner in some enterprises, but
  rejected for this limited service because it adds another key, installation, and
  rotation path. Reconsider before broad multi-tenant rollout.
- **Hard-code workflow text in the browser:** rejected because clients cannot authorize
  repository identity, policy, or immutable tooling.

## Consequences

- Existing installations must approve the GitHub App permission upgrade before setup PR
  creation works. Discovery and preview fail closed if required installation access is
  absent.
- Discovery is capped at ten installations and 300 repositories per installation to
  remain below Worker subrequest limits; the UI identifies a truncated inventory.
- The setup workflow is a credentialless repository-profile bootstrap. Adding a repo to
  the central analysis/report registry remains a separate reviewed admission step.
- Setup receipts contain repository and PR metadata but no token or source content.

## Rollback

Disable the onboarding routes/UI, revoke Contents and Pull requests write in GitHub App
settings, and revert the Worker/UI/workflow changes. Leave the `OnboardingStore` class
and migration in place until a separate data-lifecycle change removes stored policies
and receipts. Existing setup branches and pull requests remain ordinary GitHub history;
close or delete them only through repository-owner action. The previous fixed registry,
scanner execution, and reports continue independently.
