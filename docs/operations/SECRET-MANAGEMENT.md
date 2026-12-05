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
| GitHub repository secrets | Scanner tokens, R2 workflow credentials, `SCANNER_UPDATE_TOKEN`, coordinator `WORKER_API_TOKEN` | Trusted workflow consumers only |
| GitHub `production` Environment secrets | `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | Protected Worker deployment only |
| Cloudflare Worker secrets | OAuth/App secrets, `SESSION_KEY`, Worker `WORKER_API_TOKEN` | Worker runtime only |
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
coordinator uses `WORKER_API_TOKEN` only in its claim, publication, and completion jobs.
Reusable source-executing jobs must never receive this token.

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

### R2 and KV credentials

- R2 access keys (`R2_ACCESS_KEY`, `R2_SECRET_KEY`) are scoped to the analysis bucket.
- Rotate via Cloudflare R2 → Manage API tokens → Create new token → revoke old.
- Update the GitHub repository secrets (`R2_ACCESS_KEY`, `R2_SECRET_KEY`, `R2_ACCOUNT_ID`, `R2_BUCKET_NAME`) used by workflows.
- No Worker redeploy is required; workflows read secrets at runtime.

### Scanner and vendor tokens

- `SNYK_TOKEN`, `SONAR_TOKEN`, `SONAR_API_TOKEN`, `SCANNER_UPDATE_TOKEN` — rotate at the provider,
  then update the GitHub repository secret. `SONAR_API_TOKEN` also serves the protected
  manual Sonar project-governance workflow; it requires project administration only for
  the configured dashboard project and is never exposed to a source-executing job.
- `SCANNER_UPDATE_TOKEN` requires Contents, Pull requests, Workflows, Issues, and
  Commit statuses read/write; metadata, checks, Administration, and **Dependabot alerts:
  read** access. Grant it only for this repository.

## Bring-your-own-key AI reviewers

Each enabled AI reviewer gets its own restricted provider inference key and protected
GitHub Environment. Name the key after the reviewer and execution environment so
provider usage can be attributed and the key can be revoked independently. Enter
the key value directly in the named GitHub Environment secret. Keep keys out of
the repository secret store, Actions variables, the Worker, PRs, logs, and chat.

The initial PR-Agent environment is `byok-pr-agent`. It allows only `main` and
uses the optional manifest name `PR_AGENT_OPENAI_API_KEY`. The environment can stay
empty during credentialless validation. Provision this key only after the reviewed
PR-Agent job is ready for live verification and the operator approves a budget.
Launch the native reviewer with an immutable bounded diff through
[PR-Agent plain-diff mode](https://docs.pr-agent.ai/usage-guide/plain_diff_mode/).
Give that job the one reviewer key. Source-executing, publication, and sibling
review jobs receive separate authority.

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

The protected PR-Agent canary is manually dispatched from the default branch.
It sends only the bundled arithmetic fixture, uses the exact approved model
snapshot, and requires explicit approval of one provider call. The reviewer
runs in separate Linux network and PID namespaces. A local socket bridge
forwards its text request to the trusted process that holds the provider key.
The broker caps text input at 12 KiB and forwarded completion output at 1,024
tokens. It sends one request to OpenAI's fixed Chat Completions endpoint, with
storage and reasoning disabled. The broker consumes the attempt before the
network call, including when the provider rejects it or the connection fails.

The artifact records provider token counts and an estimated amount based on the
standard uncached price. Provider billing is the source of truth for charged
cost. When usage is absent, the receipt marks cost unavailable. OpenAI's
published rates for the pinned model are listed on its
[model page](https://developers.openai.com/api/docs/models/gpt-5.4-mini).
The protected canary does not enable paid reviews of project revisions.

The locked PR-Agent runtime supports plain-diff review. It applies a
hash-verified local patch that disables the hosted description renderer, removes
the unused GPL-licensed HTML converter from the installed dependency set, and
updates the installation record. The hosted test verifies the remaining
dependency graph and exercises the pinned native review command.

The standard secret-name audit verifies optional AI Environment separation without
reading secret values. Revoke the provider key first if misuse is suspected, then
remove or rotate that reviewer's Environment secret and reconcile its provider usage.
Other reviewers can keep their own keys and budgets.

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
| GITHUB_CLIENT_SECRET | 180 days or on compromise suspicion | Operator/provider procedure or incident |
| R2_ACCESS_KEY / R2_SECRET_KEY | 90 days | Operator/provider procedure |
| SNYK_TOKEN / SONAR_TOKEN / SONAR_API_TOKEN | Per provider policy | Provider notification |
| SCANNER_UPDATE_TOKEN | 180 days or on personnel change | Operator/provider procedure or offboarding |
| WORKER_API_TOKEN | 180 days | Operator invokes the transition script; unattended scheduling is not implemented |

Document each rotation in the deployment changelog with date, operator, and reason
(without recording the secret value).
