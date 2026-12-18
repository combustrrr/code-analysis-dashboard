# Free services for this dashboard

The [Ossium directory](https://ossium.in/oss-perks) and primary provider documentation
are discovery sources, not proof that this account has an entitlement. The service does
not assume that a subscription, credit, or paid plan is active.

## In use

| Component | Purpose | Operating boundary |
|---|---|---|
| Cloudflare Workers | GitHub auth, authorization and API/report delivery | Existing deployment; source analysis stays in Actions |
| Workers Logs | Sanitized API failure diagnostics and sampled successful requests | One custom event at most per API request; no OAuth events |
| Built-in Workers metrics | Request volume, errors, CPU and resource-limit investigation | View in the existing Worker dashboard; no new tracking script |
| GitHub Pages | Static Ant Design application | UI builds only; no report data bundled |
| Public GitHub Actions and Releases | Scanner execution, bounded request queue and compatibility state | Existing quotas and retention still apply; current report assets are in R2; deterministic duplicate request assets are reused |
| Codex Code Review | Optional hosted route for exact-head pull-request review | Existing ChatGPT Codex GitHub connector; quota and provider availability never replace deterministic gates or the repository-owned AI-review routes |

Workers Free has a 100,000-request daily account limit. Workers Logs on Free includes
200,000 events daily with three-day retention. These are shared account limits, not
reserved capacity. Diagnostics emits all API errors and samples 5% of successful API
requests, at most one application event per request. Metrics remain useful when logs
are sampled. This does not prevent request-quota exhaustion or guarantee availability.
See [Workers limits](https://developers.cloudflare.com/workers/platform/limits/) and
[Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/).

## Diagnostics operation

Open Cloudflare dashboard -> Workers & Pages -> code-analysis-launcher -> Observability.
Filter custom events by event=analysis_api, category, status and request_id. Clients
receive X-Request-ID; it is safe to share that opaque reference for troubleshooting.
Elapsed time covers response setup, not complete streaming download duration.

Automatic invocation logs and traces are disabled. The application never emits
OAuth callback events, request URLs/query strings, user/repository identifiers,
headers, cookies, bodies, tokens, source or finding text. Custom fields are bounded
category/method, status, elapsed_ms and a generated request ID. Cloudflare still owns
platform metadata; do not enable full request tracing or payload logging casually.
Set SAFE_API_LOGS=false to stop custom logs without changing authorization. Observability
failure must not become authority to bypass collaborator or repository access checks.
No frontend session replay or third-party analytics SDK is installed.

## OSS perks assessed

| Program | Decision for this application |
|---|---|
| [Cloudflare Project Alexandria](https://www.cloudflare.com/en-gb/lp/project-alexandria/) | Optional future credits if free quotas become insufficient. Eligibility and acceptance are discretionary; requires a valid payment method. Not activated. |
| [Sonar OSS plan](https://docs.sonarsource.com/sonarqube-cloud/administering-sonarcloud/managing-subscription/subscription-plans) | Approved for the two active public repositories and selected by default. Upstream Kavach provider onboarding is deferred under issue #194. Availability is still established per exact run: invalid organization/project access, quota, or scanner failure remains incomplete evidence. |
| Snyk Open Source | Approved for the two active public repositories, but temporarily fail-closed under issue #291 because the latest stable CLI bundles a vulnerable dependency. When the quarantine is cleared, the token remains inside the isolated vendor job; its plan and quota are never inferred from repository visibility alone. |
| CodeRabbit OSS review | Optional second-opinion and dashboard `AI_ADVISORY` evidence during the comparison in #425. It is an exact open-PR review, not a branch scanner: the installed app must review the PR, and evidence is accepted only for the resolved head/base context. Same-repository refresh uses the scoped GitHub Actions token; an optional cross-repository GitHub read token is an evidence-access credential, not a CodeRabbit subscription. On 2026-11-04 the hosted app required ten stars for automatic OSS reviews on this repository, and manual reviews can be rate-limited; neither state blocks the provider-independent review gate. |
| [Sentry OSS sponsorship](https://sentry.io/for/open-source/) | Potential future browser error monitoring. Not needed for current Worker diagnostics; no account, SDK, replay or telemetry export added. Sponsorship is not assumed approved. |
| Cloudflare Turnstile | Free bot checks exist, but adding a challenge to an already collaborator-gated launch flow is not currently necessary. Reconsider for public onboarding. |
| R2 and KV | Provisioned to store tracking state (KV) and final reports (R2). KV also stores the bounded Kavach evaluation lock. A strict free-tier policy is enforced: (1) all producer artifacts are uploaded under the temp-runs/<run>/<attempt>/ prefix and must be deleted by a 1-day lifecycle rule; (2) per-object size is capped by the Worker (default 100 MB); (3) manifest compressed-bytes are capped by the Worker (default 900 MB). |
| D1 and Queues | No new database or scheduler provisioned. |
| Additional analytics, search, hosting and CI perks | No migration needed for this request. Current filters run locally and current hosting/CI already work. |

Provider plan changes and application approvals require verification at activation.
No credit card, paid upgrade, external message or upstream installation was submitted.
Public OSS eligibility does not prove a particular run completed. The published channel
status remains authoritative, and repository security-posture access is still separate.

## R2 free-tier guardrails and required operator setup

To ensure R2 usage never exceeds free-tier limits:

- Enable a lifecycle rule on the analysis bucket to permanently delete objects older than 1 day under the prefix `temp-runs/`.
- The Worker rejects asset uploads over `MAX_ASSET_BYTES` (default 100 MB) and manifest writes with `metrics.compressed_bytes` over `MAX_MANIFEST_COMPRESSED_BYTES` (default 900 MB). Adjust via wrangler.jsonc vars if needed.
- Workflows upload only scanner artifacts (SARIF/JSON/logs) and never caches or large binary blobs. The generator and conversion scripts route uploads to `temp-runs/`.
- Publication writes one bounded scan index per project at `analysis-scans/<project>/index.json` and immutable manifests/assets under `analysis-scans/<scan_key>/`. Lifecycle policies may remove scans outside the retained index window.

The entries above describe configured boundaries or possible future programs; they
do not establish an entitlement, reserved capacity, or successful live integration.
Treat a scanner as operational only when the current report contains its actual
evidence and provenance.
