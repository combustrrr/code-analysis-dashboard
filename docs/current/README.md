# Current Implementation

Authoritative current-state material for the deployed service.

| Topic | Document | Lifecycle |
|---|---|---|
| Stable system architecture | [System overview](../architecture/SYSTEM_OVERVIEW.md) | Authoritative |
| Architecture decisions | [ADR catalog](../decisions/README.md) | Accepted records |
| Acceptance limitations | [Production readiness](../operations/PRODUCTION_READINESS.md) | Authoritative |
| Application usage | [Monitoring UI](MONITORING_UI.md) | Current |
| Launch and authentication | [Authenticated launching](AUTHENTICATED_LAUNCHING.md) | Current |
| Project Overview route | [Project overview](PROJECT_OVERVIEW.md) | Current triage summary; Findings remains the default task |
| Analyst workspace, routes, and evidence loading | [Project analyst workspace](PROJECT_ANALYST_WORKSPACE.md) | Current |
| Large, medium, and small screen composition | [Responsive screen system](RESPONSIVE_SCREEN_SYSTEM.md) | Current UI contract |
| Settings and compatibility routes | [Project settings](PROJECT_SETTINGS.md) | Current |
| Reports and coverage surfaces | [Reports and coverage](REPORTS_AND_COVERAGE.md) | Current UI contract |
| External SARIF and vendor connectors | [Architecture contract](../architecture/EXTERNAL_SARIF_AND_VENDOR_CONNECTORS.md) | Current evidence-intake foundation |
| Scanner selection and coverage | [Scanner coverage](SCANNER_COVERAGE.md) | Current |
| Workflow annotation evidence | [Workflow annotations](WORKFLOW_ANNOTATIONS.md) | Current contract |
| Governed AI advisory pilot | [Governed AI reviewer](GOVERNED_AI_REVIEWER.md) | Current; external provider disabled by default |
| Wave B1 AI CLI safety review | [Governed AI candidate review](WAVE_B1_GOVERNED_AI_CANDIDATE_REVIEW.md) | Aider, Continue CLI, Gemini CLI, and Goose fail-closed excluded pending a no-tool broker route |
| Channel completion semantics | [Channel status contract](CHANNEL_STATUS_CONTRACT.md) | Authoritative |
| Threat reports | [Threat reports](THREAT_REPORTS.md) | Current |
| Community health | [Community health configuration](COMMUNITY_HEALTH.md) | Current |
| Scheduled scanner and dependency outcomes | [Scanner maintenance](../operations/SCANNER-MAINTENANCE.md) | Current operations contract |
| Universal scanner catalog and evaluation | [Scanner coverage](SCANNER_COVERAGE.md), [measured evaluation](SCANNER_EVALUATION.md) | Current selection and admission contract |
| Full scanner and agent portfolio gap audit | [Portfolio gap audit](PORTFOLIO_GAP_AUDIT.md) | Generated from Issue 127, the approved chat export, and deployed contracts |
| Route performance audit from 2026-10-30 | [Lighthouse route audit](LIGHTHOUSE_ROUTE_AUDIT.md) | Historical evidence; rerun before use |

The checked-in project registry targets `combustrrr/Agentic-Kibana` and
`combustrrr/code-analysis-dashboard`. Upstream Kavach-AgenticSOC is deferred under issue
#194. Read-only launch and storage boundaries are
documented in [the operations runbook](../operations/READ_ONLY_ANALYSIS.md). Do not
infer support for future roadmap items from implementation documents.

Phase 7 responsive renovation is tracked by issue #274 and its
[re-entry record](../roadmap/DEFERRED_UI_RENOVATION.md). Checked-in behavior becomes
deployed behavior only after exact-head browser, accessibility, performance, and live Pages
verification; local screenshots are not production evidence.

Stable design rules belong in architecture documents or ADRs. Deployment acceptance
and known limitations belong in production readiness; operator procedures belong in runbooks.
