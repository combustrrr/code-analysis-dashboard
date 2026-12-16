# GitHub Automation

Workflow ownership is grouped by responsibility:

- `ci.yml`: repository-wide service, launcher, UI, build, and workflow validation on
  every pull request and branch push.
- `01`-`04`: baseline quality, security, dependency, and health checks.
- `05`-`10`: aggregation, canaries, discovery, and reconciliation.
- `11`-`12`: generated source-analysis and diagnostics workflows.
- `13`-`15`: scanner updates, compatibility, and tooling promotion.
- `maintenance-health.yml`: outcome, freshness, and blocked-candidate monitoring for
  scanner, tooling, and Dependabot maintenance.
- `preferred-branch-analysis.yml`: generated administrator batch admission with
  `actions: write` confined to its single dispatching job.
- `dependency-review.yml`: pull-request vulnerability, license, and exception policy.
- `scorecard.yml`: retained OpenSSF Scorecard observations and OSPS-baseline input.
- `sonar-governance.yml`: protected, manual reconciliation of the SonarQube Cloud
  rolling new-code period; it configures policy but does not execute source analysis.
- `release.yml`: protected versioned archives, SBOMs, attestations, clean verification,
  and immutable GitHub Release publication.
- `16`-`24`: optional scanner producers.

The generated source workflow also emits one isolated job per service extension,
including the Wave A1 universal, Go, and Rust scanners and the Wave A2 PHP, Ruby, and
C/C++ scanners. Wave A3 adds capability-gated IaC, Kubernetes, model-artifact,
container-signature, provenance, and agent-workflow scanners. Edit `service.json` and its
trusted adapter, then regenerate; never hand-edit generated scanner jobs.
- `reusable-source.yml`, `reusable-source-full.yml`, and `reusable-vendor.yml`: immutable
  analysis implementations referenced by governed callers.
- `reusable-onboarding.yml`: generated, credentialless repository-profile bootstrap used
  by server-previewed Setup PRs. It receives immutable repository/tooling/profile inputs,
  uses `contents: read`, and publishes only the bounded profile artifact.
- `pages.yml`: static UI build and publication.
- `worker-deploy.yml`: validated Cloudflare Worker deployment.

## Claude Code review

`workflows/claude-review.yml` runs the official Claude Code Action on pull-request
updates and responds to `@claude` comments from repository members. The action and
checkout references are pinned to reviewed commits. Configure the value of the
repository Actions secret `CLAUDE_CODE_OAUTH_TOKEN` through GitHub settings; never commit or
print the value. Claude receives only review-scoped GitHub permissions and this one
model-inference credential. Both review paths explicitly select the `sonnet` alias so
Claude Code uses Anthropic's current mid-tier model rather than inheriting an unspecified
default. Its findings are advisory and do not replace deterministic checks or maintainer
approval. See [ADR-0015](../docs/decisions/0015-claude-code-action-reviewer.md)
and [issue #490](https://github.com/combustrrr/code-analysis-dashboard/issues/490).

Generated workflows must be regenerated from the Python generator. Workflow changes
must preserve source isolation, credential separation, exact provenance, and branch
protection.

Workflow-owned Python installs resolve through the purpose-specific SHA-256 lockfiles in
`.ci/python-locks/` and must use pip hash enforcement. Generate preferred-branch
admission with `python -m scripts.code_analysis.generate_operational_workflows`; generate
Python locks with the reviewed command documented in the scanner-maintenance runbook.
The Snyk runtime is separately generated from
`config/code-analysis/workflow-templates/reusable-vendor.yml` and installs the exact
`.ci/npm-locks/snyk-cli/package-lock.json` graph through integrity-verifying `npm ci`.
Do not restore a global Snyk install or hand-edit the generated vendor workflow.

`reusable-vendor.yml` owns the governed AI reviewer job. It receives the Worker internal
token but no raw provider key and performs no source checkout; source reusable workflows
must remain free of that token. The adapter emits only standard channel evidence for the
publisher to validate as `AI_ADVISORY`.
