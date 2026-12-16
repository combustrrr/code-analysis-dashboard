# Production workflow architecture

The dashboard has one analysis entry point. The signed-in application builds an
immutable `analysis-request-v6` record, including canonical scan identity,
repository-profile, method-plan, and bound digests, writes it to the Durable Object,
and sends a best-effort wake to `code-analysis-coordinator.yml` on the protected default
branch. The coordinator's `GITHUB_SHA` is the exact configuration revision; before any
scanner starts, its governed executable surface must hash to the request's promoted
workflow-definition identity. Scanner, source-snapshot, and publisher code is checked out
separately at the request's immutable `tooling_sha`. Every request carries a deterministic
`scan-identity-v1` tuple and full/slot digests. The coordinator claims that request, starts
the applicable scanner lanes in parallel, publishes once behind a per-scan fence,
and records the terminal state. A 15-minute schedule is recovery only; it never creates
analysis work.

The Durable Object retains the complete v6 JSON document. The coordinator's internal
job handoff carries that same document once inside a deterministic, digest-checked,
size-bounded `analysis-request-envelope-v1` gzip/base64 wrapper. Routing fields required
by Actions expressions remain outside the wrapper. Producers reject corrupt, oversized,
non-v6, or non-canonical wrappers before source execution; the wrapper is transport, not
a legacy request format or an identity reconstruction path.
On recovery, the original requested-channel identity remains immutable while the Durable
Object provides a separate canonical `claimed_channels` subset for that attempt. A rejected
contract or skipped canonical publication is recorded as failed before the coordinator exits
non-zero, so the workflow cannot report a false-green terminal state.
Repository branch and PR discovery remains non-executable inventory: only a durable v6
request may bind canonical scan identity and an analysis key to one selected row.
Publication rejects a requested row without that identity while retaining unrelated
unrequested inventory without inventing identity for it.
For a pull request, the coordinator handoff retains the validated nested PR context and
restores `target:pull-request` only when its positive PR number, branch, and head SHA match
the canonical `scan-identity-v1`; branch and detached-commit targets cannot gain it.

```text
Run analysis button
  -> Worker authorization, SHA resolution, durable admission
  -> Run analysis coordinator
       -> vendor lane         (only selected vendor scanners)
       -> dashboard-profile lane    (source scanners plus isolated governed AI vendor job)
       -> agentic-soc-profile lane  (agentic-soc project profile)
       -> per-scan publication fence
  -> Ready / Needs attention in the application
```

Only one source-profile producer runs for a request, but both producers implement the same
service-wide scanner channel catalog; profiles differ only in reviewed execution recipes.
GitHub renders the other static
workflow branch as skipped because reusable-workflow selection cannot be dynamic. That
skip is routing evidence, not a project-specific scanner omission or scanner failure.
Scanner jobs inside the selected producer are independent jobs
and therefore run concurrently. Source-executing jobs receive neither vendor nor
publication credentials.

## Active workflows

| File | Trigger | Role |
|---|---|---|
| `code-analysis-coordinator.yml` | Worker wake; 15-minute recovery schedule | Sole production analysis coordinator |
| `reusable-source.yml` | `workflow_call` | Portable-profile source scanners |
| `reusable-source-full.yml` | `workflow_call` | Configured agentic-soc source scanners |
| `reusable-vendor.yml` | `workflow_call` | Credential-isolated vendor evidence |
| `11-source-analysis.yml` | `workflow_call` | Generated compatibility surface; not an admission path |
| `12-scanner-diagnostics.yml` | Manual | Operator-only scanner access diagnostics |
| `preferred-branch-analysis.yml` | Manual | Optional administrator batch admission for configured preferred branches |
| `09-coderabbit-advisory-refresh.yml` | Completed CodeRabbit GitHub App check, verified by stable App ID and exact same-repository PR head | Retains separate PR advisory evidence |
| `06-canary-validation.yml` | Canary-source changes | Validates scanner rule coverage |
| `13-scanner-updates.yml` | Daily; manual | Reconciles scanner dependency pins |
| `14-scanner-compatibility.yml` | Applicable branch push; pull request; manual | Validates scanner and workflow compatibility without vendor credentials |
| `15-tooling-rollout.yml` | Main tooling change; daily; manual | Proposes an immutable tooling-pin promotion and waits boundedly for its exact-head check |
| `ci.yml` | Every branch push; pull request | Runs credentialless repository validation for each pushed commit and proposed merge |
| `sonar-governance.yml` | Protected manual dispatch | Sets and verifies the bounded SonarQube Cloud rolling new-code period; it is not a scanner execution path |
| `pages.yml` | Main UI change; manual | Builds and deploys GitHub Pages |
| `worker-deploy.yml` | Main Worker change; pull request | Validates and deploys the Worker |
| `execution-cutover.yml` | Manual | Protected queue/reset cutover procedure |

The former manual `01`-`08` analysis chain and standalone `16`-`24` scanner entry
points were retired. They were not used by the application and presented competing,
partially overlapping ways to start analysis. Core scanner recipes now live under
`config/code-analysis/workflow-templates/`; they are generator inputs, not runnable
Actions workflows. Community scanner jobs are maintained in
`scripts/code_analysis/community_workflow.py`.

`11-source-analysis.yml` and `12-scanner-diagnostics.yml` are generated with
`python -m scripts.code_analysis.generate_source_workflow`. The reusable source
workflows are generated with `python -m scripts.code_analysis.generate_reusable_workflows`.
`preferred-branch-analysis.yml` is generated with
`python -m scripts.code_analysis.generate_operational_workflows`; its top-level token is
read-only and only the `enqueue` job receives `actions: write` to dispatch the already
authorized coordinator. All workflow-owned Python installs select a purpose-specific
SHA-256 lock under `.ci/python-locks/` and fail closed in pip hash mode.

Wave A1 adds independent capability-gated jobs for Clippy and cargo-audit
(`language:rust`) and staticcheck, gosec, and govulncheck (`language:go`). Credential
Digger and Whispers are universal repository jobs. Every job retains only sanitized
native JSON, runs without source credentials, and has its own timeout and artifact so one
scanner failure cannot cancel sibling evidence.

Wave A2 adds independent jobs for PHPStan and Psalm (`language:php`), composer-audit
(`language:php` plus `artifact:composer-lockfile`), RuboCop (`language:ruby`),
bundler-audit (`language:ruby` plus `artifact:gem-lockfile`), and cppcheck
(`language:c-cpp`). The jobs use immutable checksums, ignore repository scanner plugins
or rules, execute without source or vendor credentials, and publish only bounded,
sanitized native evidence.

Wave A3 adds independent jobs for Agentic Radar (`surface:agentic-workflow`), ansible-lint,
cfn-nag, Dockle, kubeaudit, kubent, Kubescape, Terrascan, ModelScan, cosign verify, and
slsa-verifier. Each job is selected only from deterministic profile evidence. Container
and provenance verification consume bounded descriptors under `.code-analysis`; mutable
image tags, paths outside the checkout, missing certificate identity constraints, cluster
credentials, and repository-provided scanner plugins are rejected.

## Concurrency and recovery

- Durable admission happens before the Worker attempts a GitHub dispatch.
- Each `(repo_id, branch_name, pr_number, head_sha)` receives independent channel leases,
  cache identity, artifacts, report storage, and report selection with generation and token fencing.
- Scanner lanes run concurrently; there is no global analysis FIFO.
- Publication is serialized only for the exact immutable scan key; unrelated branches and PRs publish independently.
- An older accepted revision cannot replace a newer accepted revision.
- The recovery schedule claims only already accepted work if the immediate wake failed.
- The optional preferred-branch batch is manual and does not silently create periodic scans.

## Safety contract

- Every source checkout is pinned to the resolved immutable SHA and uses
  `persist-credentials: false`.
- Source-checkout jobs have read-only repository permissions and no vendor or publication
  secrets. The governed AI extension is a separate vendor-mode job with no source
  checkout; only that job receives the Worker internal token, never a provider key.
- Vendor credentials are confined to `reusable-vendor.yml`.
- Publication credentials are confined to the coordinator's trusted publication job.
- No workflow writes findings, commits, comments, checks, or SARIF to analyzed sources.
- Customer-controlled vendor CI may supply only a bounded SARIF 2.1.0 artifact and
  `external-sarif-envelope-v1` bound to the exact admitted request, scan identity,
  canonical run, artifact digest, and producer run. Vendor credentials remain outside
  platform source jobs and publication jobs.
- Ordinary branch-push CI and scanner compatibility remain credentialless. SonarQube
  Cloud automatic analysis is the sole repository Sonar analysis method; the manual
  governance workflow changes only project policy and runs behind the protected
  production environment. CodeRabbit remains available only for open pull requests.
- Generated reports retain source, SHA, request, workflow run/attempt, tooling, and profile
  provenance. Incomplete scanner evidence remains explicit.
