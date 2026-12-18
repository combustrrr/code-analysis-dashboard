# Read-only analysis workflow

> Current contract: the local implementation uses strict `analysis-request-v6`, concurrent
> Durable Object channel leases with generation/token fencing and heartbeat renewal, and a
> best-effort coordinator wake after durable admission. This code is not production
> state until the big-bang cutover runbook has been executed and commissioned.

This runbook covers the two public source targets configured on the fixed analysis host.
Upstream Kavach-AgenticSOC is deferred under issue #194 and is not selectable:

| Target | Branch to select | Detected code/dependency surfaces |
|---|---|---|
| [`combustrrr/code-analysis-dashboard`](https://github.com/combustrrr/code-analysis-dashboard) | `main` | Python and TypeScript/JavaScript; `scripts/code_analysis/`, `analysis-ui/`; `.ci/requirements.txt` and `analysis-ui/package-lock.json`; its only Dockerfile is a scanner canary fixture |
| [`combustrrr/Agentic-Kibana`](https://github.com/combustrrr/Agentic-Kibana) | `Testing` | Python and TypeScript/JavaScript; `backend/`, `webui/`; backend and web UI dependency manifests |

Branch names move. Each request resolves and records the actual full source SHA before
execution; the configured branch is not treated as a permanent revision pin.

## Run an analysis

1. Open the deployed dashboard and sign in with an authorized collaborator account.
2. Open **Projects** and choose one of the configured source targets. Selection opens its
   preferred scan report and is read-only; it does not submit a workflow or change configuration.
3. Authorized collaborators on the fixed execution repository may separately choose
   **Fast analysis** or **Configure analysis**. Project selection and report inspection remain read-only;
   repository administration is required to change the trusted project registry.
4. Choose the target's configured branch (`Testing` for Agentic-Kibana,
   `main` for dashboard self-analysis), an open pull request, or a full 40-character
   commit SHA. Choose the scanner channels; the reviewed project baseline is preselected
   and vendor lanes are opt-in. CodeRabbit review is available only for an open PR.
5. Review the resolved full SHA, original selection, PR fork/head/base provenance, exact
   selected channels, cache/reuse state, readiness, and usage caveat. Confirm explicitly
   to create work. A 202 response means accepted/preparing only. If a branch or PR
   changes after preview, refresh the preview; accepted work remains pinned to its SHA.
6. Follow Preparing, Analyzing, Ready, or Needs attention and detailed per-channel progress.
   Different projects and revisions and selected lanes may run concurrently. Active requests
   for the same project/SHA merge missing channels. Scheduled
   reconciliation recovers durable accepted requests only and never starts scans from
   discovered refs. Refreshing the UI is read-only.
7. Inspect the current source-only report and any separate current PR overlay. Source-only
   identity uses configured project/repository, SHA, tooling, workflow-definition digest,
   and profile; overlay identity uses project, PR, head repository/SHA, base SHA, tooling,
   workflow-definition digest, and profile. Matching channel
   evidence is reused unless **Run again** is selected. A same-SHA success replaces only
   its selected channels; a different SHA publishes a separate immutable scan. Check source SHA, channel status, workflow run/attempt,
   tooling, coordinator head/workflow/run/attempt, called-workflow hashes, and explicit
   unavailable/deferred/not-applicable status before interpreting
   finding counts. Only `COMPLETED`, `COMPLETED_OPTIONAL`, `CONFIGURED_COMPLETE`,
   and `POLICY_FINDINGS` are reusable completion evidence. `NOT_APPLICABLE`,
   `DEFERRED`, and `NOT_SELECTED` never satisfy or replace a selected channel; see the
   [channel status contract](../current/CHANNEL_STATUS_CONTRACT.md).

There is no Evaluation Mode SHA or dispatch budget. This local implementation does not
deploy the Worker, report reader, UI, or workflows and does not trigger a live scan.

## Source and write boundaries

- Scanner jobs run in isolated GitHub Actions workers against the selected immutable
  SHA. `actions/checkout` creates a temporary read-only checkout inside the worker;
  there is no operator-machine clone and checkout credentials are not persisted.
- Source-executing jobs have `contents: read` only. They receive no GitHub write token,
  scanner vendor token, or report-publication credentials. A credentialless checkout
  produces a one-day pinned source snapshot for the isolated vendor workflow; its
  credential-bearing jobs cannot check out the repository or run project-controlled
  setup/test commands. Missing credentials/entitlements remain explicit
  incomplete evidence.
- Native feedback is disabled for observer and connected self-analysis targets alike.
  Source-executing jobs receive no publication credentials and do not create checks,
  upload SARIF, push commits, alter branches/tags, edit files, or create/update pull
  requests. Reports are stored only in the service control plane.
- The dashboard repository is also the execution/control-plane repository. Its Actions
  run metadata and bounded analysis-request Release state are service-control writes;
  they do not alter the scanned source tree. The service also writes report data to its
  configured storage. Those service-side writes are necessary for queueing and delivery
  and are distinct from writes to analyzed source code.
- No branch protection is bypassed. The central App is installed only on the fixed
  execution host. Users do not install it on source repositories or add arbitrary
  repositories through the dashboard.

## Scanner coverage

Repository secret-protection posture runs in the isolated vendor workflow with
read-only access. It prefers the governed optional `SECURITY_POSTURE_TOKEN` and
falls back to the job-scoped `GITHUB_TOKEN`; neither credential is given to a
source-executing job. It records only whether secret scanning and push
protection are enabled plus the count of open alerts; alert identifiers,
locations, and detected secret values are never retained. If GitHub does not
expose a control or the alert count, the job records `CONFIGURED_PARTIAL`. The
job does not check out or execute source code, and its evidence is bound to the
accepted source SHA in `repository-security-posture-status.json`.

Every project exposes the same service-wide supported scanner catalog. Project profiles
hold only reviewed source paths, commands, and build recipes; they cannot enable, defer,
or hide a scanner for one project. The full catalog is preselected for a run, while the
configuration flow lets a user select a smaller set. Applicability is evaluated against
the selected immutable revision and retained as explicit `NOT_APPLICABLE` or
`NOT_AVAILABLE` evidence rather than as a project-specific scanner list. Active configured
vendor lanes use the pinned source repository/commit with trusted settings. Sonar remains
active; Snyk is `NOT_AVAILABLE` and receives neither source nor credentials while its
fail-closed security quarantine under issue #291 is active.
CodeRabbit is an optional PR-only advisory lane; its evidence is retained in a distinct
AI-advisory channel. Branch targets record `NOT_APPLICABLE` with an unknown finding
count; only an exact-head completed PR review may record a measured zero. Its evidence
is retained in a PR overlay, not merged into the source-only report.

SonarQube Cloud organization and project keys are trusted per configured project rather
than derived from the source repository owner. Scanner submission and native export use
the same configured key, selected branch, and immutable source SHA; a missing project,
permission failure, or unsuccessful compute/export remains incomplete evidence.
Each active target carries `sonar_analysis_mode=ci_exact_revision`. The workflow
rejects any other value before scanning and uses a dedicated, API-created CI project
that is not configured for Automatic Analysis, so it cannot conflict with an existing
ALM-linked project. CI-owned Sonar projects for these public repositories are verified
as public before the separate read-only API token exports native issues. The scanner
submission remains pinned to the admitted source SHA even when Sonar projects the
result onto the configured main branch.
The dashboard-source profile runs a bounded Schemathesis campaign against the actual
Worker public-configuration handler through a credential-free loopback harness and a
reviewed OpenAPI document. The harness exposes no authenticated routes, external
services, vendor credentials, or publication credentials. The dashboard has no shipping
image and its only Dockerfile is a scanner fixture, so those selected channels retain
revision-level `NOT_APPLICABLE` evidence instead of being removed from its catalog or
reported as unavailable adapters. The
Agentic-Kibana fork profile retains its Python/API/web/image-specific recipes; the
equivalent upstream Kavach profile is preserved as a restoration requirement in issue
#194. Proposal-only integrations without a production adapter are not part of the
supported catalog and cannot be mistaken for scanner evidence.

The coordinator contains two static reusable-workflow call sites because GitHub Actions
cannot choose a reusable workflow dynamically. Exactly one is applicable: the dashboard
self-analysis uses the explicitly named Code Analysis Dashboard profile lane,
while Agentic-Kibana uses the explicitly named Agentic-Kibana profile lane. Actions
displays the non-applicable profile branch as skipped;
this is expected profile routing and is not an incomplete scanner channel. The jobs use
explicit profile names so this routing is not confused with scanner execution failure.

An analysis can publish a valid partial report while some channels are unavailable.
Known limitations include vendor access/plan entitlement and GitHub security-posture
permissions. Scanner counts are evidence from that exact run and revision; absence of
findings from an unavailable, failed, or deferred channel is not a clean result.

Credentialless community lanes are independent from vendor and repository-posture
access. `github-actions-security` runs pinned zizmor against workflow definitions,
`owasp-js` runs pinned njsscan when the selected profile has JavaScript/TypeScript,
and `owasp-iac-secrets` runs a checksum-verified TruffleHog binary. All three use
the immutable read-only checkout and retain no credentials. TruffleHog output is
converted directly to redacted SARIF; detected values are discarded before an
artifact is written. Repository secret-protection posture remains a separate API
lane. It uses the optional dedicated read-only credential when configured and
otherwise tries the job-scoped token. Missing control or alert-count access is
retained as `CONFIGURED_PARTIAL`, never as a clean result.

## Result and state storage

| Data | Storage | Retention/behavior |
|---|---|---|
| Scan index, immutable report manifests, and compressed report shards | Cloudflare R2, under repository-qualified `repositories/<owner>/<repo>/analysis-scans/...` keys | The index selects a preferred scan; every report and asset read requires its scan key; the Pages UI contains no report data |
| PR overlay manifest entry and compressed overlay shard | Same immutable scan namespace; separately referenced by the report manifest | The overlay is never merged into another scan and is fetched only when referenced |
| Temporary producer handoff artifacts, when R2 handoff is enabled | Cloudflare R2 `temp-runs/<workflow_run_id>/<attempt>/...` | One-day lifecycle; artifacts are validated against source SHA, target, run, attempt, and tooling provenance before publication |
| Scanner job output | GitHub Actions artifacts | Workflow artifact retention is bounded (currently 7 days); these are producer evidence, not the current report store |
| Analysis and lease/control state | Cloudflare Durable Object | Project/SHA deduplication, independently fenced channel claims, heartbeat recovery, newest-accepted publication fencing, and explicit cutover pause/reset |
| Dashboard application | GitHub Pages | UI bundle only; rebuilding Pages does not rescan or publish reports |

The selected project's report and optional overlay are read from the Worker/API by the
UI. Preserve workflow run and attempt when investigating producer artifacts. A published
report does not imply that every configured scanner completed; use the requested-channel
inventory, per-channel status, and selected coverage for completeness. `NOT_SELECTED`,
`NOT_APPLICABLE`, and `DEFERRED` are explicit not-run states, not reusable completion;
partial, unavailable, invalid, and execution-failure states remain incomplete. GitHub Actions
artifacts in the public service repository remain accessible outside the dashboard;
authentication does not make those scanner artifacts confidential.
