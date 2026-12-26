---
title: Secret management and rotation
description: SESSION_KEY entropy requirements and secret rotation procedures.
---

# Secret management and rotation

`config/secret-manifest-v1.json` is the versioned authority for secret names,
stores, consumers, minimum scope, required/optional state, rotation cadence, and
source-job eligibility. It is a centralized governance contract, not a centralized
secret vault. It contains metadata only, never values; GitHub and Cloudflare remain
the systems of record for the values assigned to them. Validate it with:

```bash
python -m scripts.deployment.secret_contract
python -m scripts.deployment.secret_contract --verify-provider-names
```

The second command reads names only from GitHub and Cloudflare. It also fails if a
manifest secret name has been placed in a GitHub Actions Variable. Worker deployment
performs the Cloudflare name check using the protected `production` Environment.

`RELEASE_ENVIRONMENT_GUARD` is a reviewed, non-secret variable scoped to the protected
`release` Environment. Its fixed value only prevents an absent or auto-created environment
from signing or publishing; it is not an authentication factor and must never replace the
required reviewer, tag deployment policy, or immutable-release setting.

The intended value-store boundaries are:

| Store | Examples | Boundary |
|---|---|---|
| GitHub repository secrets | Scanner tokens, R2 workflow credentials, `SCANNER_UPDATE_TOKEN`, coordinator `WORKER_API_TOKEN`, `CLAUDE_CODE_OAUTH_TOKEN` | Trusted workflow consumers only; Claude is limited to the isolated review job |
| GitHub `production` Environment secrets | `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | Protected Worker deployment only |
| Cloudflare Worker secrets | OAuth/App secrets, `SESSION_KEY`, `BYOK_VAULT_KEK`, Worker `WORKER_API_TOKEN` | Worker runtime only; each cryptographic purpose remains separate |
| GitHub repository variables | `AI_REVIEWER_MODEL_ID` | Reviewed non-secret model selection for the isolated vendor workflow; never a credential |
| Cloudflare Worker plaintext variables | `AI_REVIEWER_MODEL_ID` | Matching reviewed model selection used for browser readiness and fail-closed pricing checks |
| GitHub built-in token | `GITHUB_TOKEN` | Ephemeral job token; never copied into another store |

`WORKER_API_TOKEN` is the deliberate exception that has matching values in the GitHub
repository secret store and Cloudflare Worker store. An identically named secret in a
different GitHub scope is not a third authoritative copy.

## SESSION_KEY entropy requirements

`SESSION_KEY` is a Worker secret used to encrypt and authenticate session cookies. It must meet
the following entropy requirements:

- **Minimum 256 bits (32 bytes) of entropy** — generated via a cryptographically secure
  random source (e.g., `openssl rand -base64 32` or `secrets.token_urlsafe(32)`).
- **Base64 or base64url encoded** — the Worker decodes the secret into the raw key
  bytes; store the encoded string as the secret value in Cloudflare.
- **Unique per environment** — never reuse the same SESSION_KEY across production,
  staging, or development Workers.

Example generation:

```bash
# OpenSSL (cross-platform)
openssl rand -base64 32

# Python
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

The key is used with AES-GCM to encrypt and authenticate session cookies. Rotation invalidates all active
sessions; plan rotations during low-traffic windows.

## Secret rotation procedures

### Worker secrets (Cloudflare)

1. Generate a new value meeting the entropy requirements above.
2. In the Cloudflare dashboard: Workers & Pages → code-analysis-launcher → Settings → Variables & Secrets.
3. Update the secret (e.g., `SESSION_KEY`, `GITHUB_CLIENT_SECRET`, `WORKER_API_TOKEN`).
4. Deploy the Worker (no code change required for secret-only updates).
5. Verify the deployment in the Cloudflare dashboard or with
   `npx --yes wrangler@4.129.1 deployments list`.

Automated deployments use a narrowly scoped `CLOUDFLARE_API_TOKEN` and
`CLOUDFLARE_ACCOUNT_ID` in the GitHub `production` Environment. Restrict that
Environment to `main`; pull-request validation never receives either value. The queue
coordinator uses `WORKER_API_TOKEN` in its claim, publication, and completion jobs. The
governed AI pilot also uses it in one isolated vendor-mode job to reach bounded AI
governance endpoints. Source-checkout jobs never reference or receive this token.
The isolated job reads `AI_REVIEWER_MODEL_ID` only from the maintainer-controlled
repository variable namespace. The Worker reads the same non-secret identifier from its
plaintext deployment variables so readiness and pricing are evaluated against the exact
execution model. Keep both values identical, and keep the deterministic fixture default
until the Worker provider mode, endpoint allowlist, model price revision, and
scanner-specific BYOK slot have all been reviewed together. BYOK mode treats a fixture
model or disagreement between these independently managed settings as not ready.

`WORKER_API_TOKEN` exists in both the GitHub repository secret store and the
Cloudflare Worker secret store. Rotate it without an outage using the checked-in
transition procedure; the generated token is passed to both CLIs through stdin and is
never printed or supplied as a command-line argument:

```bash
python scripts/deployment/rotate_worker_api_token.py \
  --repository combustrrr/code-analysis-dashboard \
  --confirm-production-rotation
```

The procedure installs `WORKER_API_TOKEN_NEXT`, verifies the dedicated authenticated
rotation probe, updates the GitHub repository secret, promotes the same value to the
primary Worker secret, verifies it again, and removes the transition secret. If it
stops before primary promotion, retain `WORKER_API_TOKEN_NEXT`, correct the provider
or network failure, and rerun. Do not manually remove the transition secret until the
new primary probe succeeds. The probe destination is the checked-in canonical production
Worker origin; do not make it an operator-supplied URL or redirect it to an arbitrary
host during a credential-bearing rotation.

This is operator-triggered automation. No scheduled workflow currently invokes the
procedure, so a deployment or successful secret-name audit must not be reported as a
completed live rotation. Scheduled rotation, non-secret due/overdue evidence, and
canonical-scope duplicate enforcement are tracked in
[#202](https://github.com/combustrrr/code-analysis-dashboard/issues/202).

### GitHub App secrets

1. In GitHub: Settings → Developer settings → GitHub Apps → <app> → Generate a new client secret.
2. Run `python scripts/deployment/register_github_app.py --worker-origin <url> --dashboard-url <url> [--application]` to store the new secret via wrangler and update the client ID in `wrangler.jsonc`.
3. The script never prints the client secret; it passes it directly to wrangler stdin.
4. Webhooks are disabled; do not create or retain a webhook secret for this service.
5. Phase 3B uses the same App key; it does not add a secret. The App registration needs
   Actions read, Metadata read, Contents write, and Pull requests write, with no
   Workflows permission. Existing installations must approve that permission update.
   Analysis tokens remain read-only; only the onboarding route mints a one-repository
   write token after live admin reauthorization.
6. To revoke onboarding write capability, remove Contents/Pull requests write in the App
   settings and accept the downgrade on installations after disabling the setup routes.
   Rotating or revoking the App private key affects both read and setup capabilities and
   must follow a coordinated Worker deployment.

### R2 and KV credentials

- R2 access keys (`R2_ACCESS_KEY`, `R2_SECRET_KEY`) are scoped to the analysis bucket.
- Rotate via Cloudflare R2 → Manage API tokens → Create new token → revoke old.
- Update the GitHub repository secrets (`R2_ACCESS_KEY`, `R2_SECRET_KEY`, `R2_ACCOUNT_ID`, `R2_BUCKET_NAME`) used by workflows.
- No Worker redeploy is required; workflows read secrets at runtime.

### Scanner and vendor tokens

- `SNYK_TOKEN` is inactive and withheld from every workflow while the fail-closed
  security quarantine in issue #291 remains active. Revoke any retained provider token;
  do not configure a replacement until a reviewed quarantine clearance restores the lane.
- `SONAR_TOKEN`, `SONAR_API_TOKEN`, `SCANNER_UPDATE_TOKEN` — rotate at the provider,
  then update the GitHub repository secret. `SONAR_API_TOKEN` also serves the protected
  manual Sonar project-governance workflow; it requires project administration only for
  the configured dashboard project and is never exposed to a source-executing job.
- `SCANNER_UPDATE_TOKEN` requires Contents, Pull requests, Workflows, Issues, and
  Commit statuses read/write; metadata, checks, Administration, and **Dependabot alerts:
  read** access. Grant it only for this repository.

`CLAUDE_CODE_OAUTH_TOKEN` is optional until Claude review is enabled. Store it only as a
GitHub repository Actions secret and rotate it
every 90 days or after suspected exposure. The Claude workflow receives this key only
for model inference and receives review-scoped GitHub permissions so it can post its
advisory comments. It must not receive deployment, publication, scanner, or Worker
credentials, and the key must never appear in logs, prompts, comments, or artifacts.

## Bring-your-own-key AI reviewers

The runtime vault serves the governed AI pilot and future AI scanners. A trusted internal
caller or authenticated repository admin may set, rotate, or revoke one provider key per
`(tenant_id, repo_id, scanner_id)`. The browser route accepts only configured platform
scanner slots and derives tenant/repository scope from the trusted registry; admin writes
are reauthorized on every request. The Worker returns only masked last four characters,
status, version, a ciphertext-derived fingerprint, timestamps, and fail-closed readiness.
The transient password control is cleared before response handling; raw values must never
enter React state, browser storage, logs, reports, prompts, metrics, public artifacts,
source-executing jobs, or support output. The internal API token is never sent to the
browser.

`BYOK_VAULT_KEK` is a dedicated Cloudflare Worker secret: exactly 32 random bytes encoded
as base64url, unique per environment, and never equal to `SESSION_KEY`. It wraps random
per-version DEKs; it is not a provider credential. Generate it with a cryptographically
secure source and pass it to `wrangler secret put BYOK_VAULT_KEK` through stdin. Do not
place it in GitHub repository secrets or variables. Credential rotation/revocation does
not rotate this KEK; KEK re-encryption requires a separate reviewed migration.

Existing isolated GitHub Environment credentials remain a separate legacy/vendor-job
boundary. Each enabled reviewer there still gets its own restricted provider inference
key and protected environment so usage and revocation remain independent. Those keys are
not migrated into the runtime vault automatically.

The initial PR-Agent environment is `byok-pr-agent`. It allows only `main` and
uses the optional manifest name `PR_AGENT_OPENAI_API_KEY`. The environment can stay
empty during credentialless validation. Provision this key only after the reviewed
PR-Agent job is ready for live verification and the operator approves a budget.
Launch the native reviewer with an immutable bounded diff through
[PR-Agent plain-diff mode](https://docs.pr-agent.ai/usage-guide/plain_diff_mode/).
Give that job the one reviewer key. Source-executing, publication, and sibling
review jobs receive separate authority.

The Phase 2C broker decrypts the exact active slot only inside the tenant Durable Object,
after a matching reservation is active. It calls only a fixed HTTPS endpoint whose host is
in `AI_REVIEWER_PROVIDER_HOSTS`, rejects redirects, bounds response size and timeout, and
returns no credential metadata beyond a `ready`/`not_required` state. Checked-in
production provider mode remains disabled.

Before enabling a reviewer, verify these controls.

1. Set a provider-enforced limit on the dedicated inference key or its dedicated
   project. Confirm the provider distinguishes a hard limit from a usage alert.
   OpenAI supports monthly per-key hard limits where available. See
   [OpenAI project and API-key controls](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform).
2. Approval covers an exact provider, model, and reviewed input scope. The job
   must enforce its own request count, input and output limits, timeout, and
   concurrency. Quota exhaustion, an unknown model, or missing credentials must
   stop provider calls and produce an explicit status.
3. The reviewer reads a bounded exact-revision diff as untrusted text. It gets no
   source execution, shell or MCP tools, PR write credential, or publication token.
   Retain sanitized advisory findings and report metadata. Exclude raw prompts,
   source excerpts, and provider credentials from durable and public artifacts.
4. Record usage by reviewer, model, exact source revision, and run attempt.
   Preserve provider-reported input and output tokens and billed cost when
   available. Label estimated cost and unavailable cost explicitly. Reconcile the
   account or project against provider usage by key before enabling recurring runs.

The locked PR-Agent runtime supports plain-diff review. It applies a
hash-verified local patch that disables the hosted description renderer, removes
the unused GPL-licensed HTML converter from the installed dependency set, and
updates the installation record. The hosted test verifies the remaining
dependency graph and exercises the pinned native review command.

The standard secret-name audit verifies optional AI Environment separation without
reading secret values. Revoke the provider key first if misuse is suspected, then
remove or rotate that reviewer's Environment secret and reconcile its provider usage.
Other reviewers can keep their own keys and budgets.

Phase 2B does not make a provider call or expose a decrypt route. Before Phase 2C adds a
provider adapter, it must obtain a reviewed audience-bound capability, reserve cost/tokens
atomically, pass Phase 2A DLP, and settle or release the same reservation.

## No-secret logging policy

- Never log secret values, raw tokens, or OAuth callback parameters.
- The Worker emits sanitized custom events: category/method, status, elapsed_ms, and
  a generated request ID. OAuth events are explicitly excluded.
- `register_github_app.py` passes secrets via stdin to wrangler; no secret appears
  in process arguments or logs.
- Workflow steps use `env:` with `${{ secrets.* }}`; avoid `echo` or `print` of secrets.

## Rotation schedule

| Secret | Rotation cadence | Trigger |
|--------|------------------|---------|
| SESSION_KEY | 90 days or on compromise suspicion | Operator-scheduled maintenance window or incident; rotation signs out active sessions |
| BYOK_VAULT_KEK | 90 days or on compromise suspicion | Reviewed re-encryption/credential-rotation incident procedure; never blind-replace while active ciphertext is needed |
| GITHUB_CLIENT_SECRET | 180 days or on compromise suspicion | Operator/provider procedure or incident |
| R2_ACCESS_KEY / R2_SECRET_KEY | 90 days | Operator/provider procedure |
| SNYK_TOKEN | Inactive; revoke any retained token while issue #291 quarantine is active | Reviewed quarantine clearance before any replacement is configured |
| SONAR_TOKEN / SONAR_API_TOKEN | Per provider policy | Provider notification |
| CLAUDE_CODE_OAUTH_TOKEN | 90 days or on compromise suspicion | Claude Code token rotation and GitHub repository secret update |
| SCANNER_UPDATE_TOKEN | 180 days or on personnel change | Operator/provider procedure or offboarding |
| WORKER_API_TOKEN | 180 days | Operator invokes the transition script; unattended scheduling is not implemented |

Document each rotation in the deployment changelog with date, operator, and reason
(without recording the secret value).
