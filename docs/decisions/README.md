# Architecture decision records

Architecture decision records explain why the system is built this way. They complement
the [system architecture](../architecture/SYSTEM_OVERVIEW.md), which describes the
current structure.

| ADR | Status | Decision |
|---|---|---|
| [ADR-0001](0001-external-analysis-service.md) | Accepted | Operate analysis as an external service |
| [ADR-0002](0002-immutable-source-and-tooling.md) | Accepted | Bind analysis to immutable source and tooling identities |
| [ADR-0003](0003-isolated-scanner-credentials.md) | Accepted | Separate source execution, vendor access, and publication authority |
| [ADR-0004](0004-durable-concurrent-analysis.md) | Accepted | Use durable admission, parallel scanner lanes, and fenced publication |
| [ADR-0005](0005-r2-current-report-storage.md) | Accepted | Store current report assets in Cloudflare R2 |
| [ADR-0006](0006-github-oauth-and-server-sessions.md) | Accepted | Use GitHub OAuth with opaque server-side sessions |
| [ADR-0007](0007-deterministic-ai-evidence-and-egress.md) | Accepted | Validate AI evidence and sanitize context at provider-neutral boundaries |
| [ADR-0008](0008-isolated-byok-vault-and-budget-control.md) | Accepted | Isolate BYOK custody and reserve billable AI capacity before dispatch |
| [ADR-0009](0009-governed-ai-provider-broker.md) | Accepted | Broker governed provider calls inside the Worker and publish advisory-only evidence |
| [ADR-0010](0010-server-scoped-setup-pr-onboarding.md) | Accepted | Derive GitHub App scope server-side and create setup pull requests only on dedicated branches |
| [ADR-0011](0011-arbitrary-repository-admission-and-lifecycle.md) | Accepted | Admit arbitrary installed repositories with server-derived targeting and revocable lifecycle state |
| [ADR-0012](0012-three-layer-scanner-policy.md) | Accepted | Resolve profile detection, repository overrides, and non-overridable organization guardrails into one immutable plan |
| [ADR-0013](0013-parallel-auth-bootstrap-and-batched-report-read.md) | Accepted | Parallelize authenticated boot and batch the first integrity-checked report read |
| [ADR-0014](0014-external-sarif-and-declarative-connectors.md) | Accepted | Accept strict identity-bound external SARIF and data-only vendor connector contracts |
| [ADR-0015](0015-claude-code-action-reviewer.md) | Accepted | Use the official Claude Code Action for advisory pull-request review |
| [ADR-0016](0016-pr-diff-ratchet-and-scoped-feedback.md) | Accepted | Ratchet exact PR findings against the preferred-branch baseline and publish scoped feedback |
| [ADR-0017](0017-immutable-request-and-attempt-channel-claims.md) | Accepted | Preserve immutable requested channels and carry retry subsets as fenced attempt claims |
| [ADR-0018](0018-finding-evidence-state-and-gate-eligibility.md) | Accepted | Separate scanner observations from reviewed findings and use one fail-closed gate predicate |
| [ADR-0019](0019-enterprise-tenancy-and-platform-admin-control-plane.md) | Accepted | Bind sessions to durable tenant membership and bootstrap Platform Admin only from numeric GitHub IDs |
| [ADR-0020](0020-four-role-rbac-and-viewer-isolation.md) | Accepted | Centralize four-role authorization, revoke pull-based launch authority, and isolate viewers |
| [ADR-0021](0021-organization-scoped-projects-reports-and-admission.md) | Accepted | Scope repository admission, dynamic reports, and project listing to the active organization's installations |

Use [ADR-0000](0000-template.md) as the template for new decisions. Follow the process
in [documentation governance](../governance/DOCUMENTATION.md).
