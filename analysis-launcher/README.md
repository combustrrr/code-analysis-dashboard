# Analysis Launcher

Cloudflare Worker boundary for authentication, fixed-host authorization, configured
project discovery, analysis launch, request activity, and report delivery.

| Area | Files |
|---|---|
| Worker entrypoint | `worker.mjs` |
| Request/application API | `application.mjs` |
| Report access | `reports.mjs` |
| Fixed host and targets | `target-registry.mjs`, `repository-api.mjs` |
| Organization onboarding | `onboarding-api.mjs`, `onboarding-workflow.mjs`, `onboarding-store.mjs` |
| GitHub App/auth helpers | `github-app.mjs`, `viewer-access.mjs` |
| AI BYOK and budget control | `ai-governance.mjs`, `model-pricing.mjs` |
| Diagnostics | `diagnostics.mjs` |
| Deployment contract | `wrangler.jsonc` |
| Tests | `*.test.mjs` |

The Worker owns API delivery and access checks. Scanner execution remains in GitHub
Actions. Source analysis remains read-only; the separate onboarding boundary can write
one managed workflow only on a dedicated setup branch and open/reuse its pull request.
`dist/`, `.wrangler/`, and local
development variables are generated or ignored and must not be committed.

Repository mode fixes the execution host to `combustrrr/code-analysis-dashboard` and
validates the three centrally configured public projects by repository ID, name,
relationship, branch, and native-feedback policy. Read access lists and inspects
targets; launch requires an active `developer`, `org_admin`, or `platform_admin` tenant
membership (collaborator `pull` access alone does not grant it, and `viewer` is read-only;
see [ADR-0020](../docs/decisions/0020-four-role-rbac-and-viewer-isolation.md)); `admin` is required for configuration changes.
The Worker applies the tenant role before the repository and admission facades, which re-check an explicit tenant denial; the admission and onboarding facades also enforce the installation allowlist.
Target profiles are managed in the versioned central registry. A setup PR does not admit
an installed repository as an executable target.

Before previewing an admitted revision, the Worker reads an optional root
`.code-analysis.yml`, validates the strict `repo-policy-v1` contract, and resolves it
between immutable repository profiling and non-overridable organization guardrails.
The result and raw source digest are part of the immutable analysis-plan digest. Unknown
fields, unsafe paths, arbitrary flags, stale previews, missing locked scanners, and
attempts to bypass quarantine or usage-tier rules fail closed. Raw policy text is not
returned as a report contract; sanitized decisions, reasons, expiries, and reviewed
options are.

## Operational guards

- **Per-endpoint request body limits** fail closed (`request-limits.mjs`):
  preview and fast-launch inputs 2 KiB, confirmed `/api/project-launch` inputs
  32 KiB, application API JSON 64 KiB, KV state writes 25 MiB, report manifest
  JSON 16 MiB, report assets 100 MiB, webhooks 1 MiB. The confirmed-launch
  ceiling accommodates the full scanner catalog and strict v6 identity digests
  without making the general launch-input boundary broader.
  Overrides: `MAX_LAUNCH_BYTES`, `MAX_PROJECT_LAUNCH_BYTES`,
  `MAX_APPLICATION_JSON_BYTES`, `MAX_STATE_BYTES`,
  `MAX_MANIFEST_JSON_BYTES`, `MAX_ASSET_BYTES`, `MAX_MANIFEST_COMPRESSED_BYTES`,
  `MAX_WEBHOOK_BYTES`. A declared `Content-Length` above the cap rejects before
  any bytes are buffered; streamed bodies are counted and cancelled at the cap.
- **Onboarding scope**: onboarding JSON is capped at 32 KiB. Discovery is bounded to
  ten installations and 300 repositories per installation. Preview/setup reauthorize
  live numeric IDs, admin permission, base SHA, policy, profile, promoted tooling, and
  workflow digest. The write allowlist permits only the deterministic setup branch,
  managed workflow path, and setup PR.
- **Report freshness**: immutable scan manifests remain reviewable. The Worker adds
  freshness guidance using `REPORT_STALE_AFTER_MS` without changing report identity.
- Threat Reports are served only from immutable stored assets. If the published
  asset is absent, the live endpoint fails closed instead of synthesizing legacy content.
- **Installation token hygiene**: cached GitHub App installation tokens are
  invalidated when GitHub answers 401/403, and the rejected call is retried
  once with a freshly minted token before failing closed.
- **Bounded repository profiling**: manifest candidates remain capped at 64 and
  their contents are fetched through two read-only GitHub GraphQL batches of at
  most 32 blobs. Profiling therefore does not consume one Worker subrequest per
  manifest; missing, binary, truncated, or size-mismatched blobs fail closed.
- **Diagnostics**: failures log a fixed-shape `error_code` (never free-form
  upstream text) when `SAFE_API_LOGS=true`, and error responses carry
  `request_id` for correlation with the `X-Request-ID` response header.
- **AI governance**: internal vault/budget JSON operations are capped at 16 KiB; the
  governed pilot route is capped at 96 KiB and enforces a 64 KiB exact context. Every
  route requires `WORKER_API_TOKEN`. `AiGovernanceStore` is a separate tenant-keyed
  Durable Object that returns vault metadata only, atomically reserves integer
  nano-USD/tokens, and brokers one fixed-host read-only provider call. BYOK plaintext is
  decrypted only inside that object and is never returned. `BYOK_VAULT_KEK` is independent
  of `SESSION_KEY`. Checked-in provider mode is disabled; CI uses a deterministic fixture.
  See `docs/architecture/AI_GOVERNANCE_CONTROL_PLANE.md`.
  The authenticated browser facade at `/api/project-ai-governance` is separately capped
  at 12 KiB. Read collaborators may inspect masked readiness; set, rotate, and revoke
  require current repository-admin permission. The facade accepts only a configured
  project ID and reviewed platform-scanner ID, derives tenant/repository scope from the
  trusted registry, and never returns a credential.

- **Webhook replay protection**: supported signed deliveries require `ANALYSIS_STATE`; a 24-hour delivery marker is written before dispatch so replays return 202 without a second dispatch. KV has no atomic compare-and-set, so strict concurrent replay exclusion is not available; this fails closed when state is unavailable, and hourly reconciliation remains the recovery path for dispatch failures.

## GitHub authorization

Repository mode uses the installed GitHub App. The sign-in redirect intentionally
omits an OAuth `scope` parameter: the signed-in user token establishes identity,
while registry/workflow reads, collaborator checks, and reports use a scoped central
installation token. Explicit launches verify the user's current `push` permission, then commit an immutable request to the Durable Object queue. The App registration requires
`actions: read`, `metadata: read`, `contents: write`, `pull_requests: write`,
`issues: write`, `checks: write`, and `security_events: write`. The last three are used
only by the Worker PR-ratchet adapter after exact repository and PR revalidation.
Analysis tokens remain read-only; setup tokens are minted for one repository and are
restricted again by the application write allowlist. The App does not require
`workflows: write`. App permissions are distinct from OAuth
scopes and are approved when the App is installed on the execution repository.

Legacy mode is separate and requires the explicit Worker variable
GitHub App authorization is defined by the centrally managed App registration;
the Worker does not request a repository OAuth scope or support another mode.

## Report and target boundaries

- Source execution is read-only and receives no publication credential. SARIF
  publication is limited to the explicitly scoped reconciliation/native-publication
  job with `security-events: write`; generated source and diagnostic jobs cannot
  publish SARIF. Observer projects do not upload findings to their source unless the
  repository explicitly opts into PR-diff feedback. In that case only the Worker, not a
  source job, writes one scoped comment/check and net-new-only SARIF after live identity
  validation.
- Reports are scan-key-only. The Worker first serves a bounded project scan index,
  then requires the selected 64-character scan key for manifest, asset, and export
  reads. Missing reports are not reconstructed or served as empty results.
- Analysis targets are repository branches, open pull requests, or full 40-character
  commit SHAs. A local working tree, uncommitted changes, or an arbitrary local path
  is not a supported target because it has no immutable repository provenance.
- Threat Report PDF output is the browser's print/save-to-PDF action from the report
  view. It is not a server-generated PDF asset and does not alter scanner evidence.
