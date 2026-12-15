# Architecture

Start with [System architecture](SYSTEM_OVERVIEW.md). It is the authoritative map of
runtime components, trust boundaries, request flow, concurrency, storage, and failure
behavior.

## Architecture documents

| Scope | Document | Lifecycle | Role |
|---|---|---|---|
| Whole system | [System overview](SYSTEM_OVERVIEW.md) | Authoritative | Deployed architecture entry point |
| Visual blueprint | [Architecture blueprint](ARCHITECTURE_BLUEPRINT.md) | Current | Converter-friendly architecture and end-to-end diagrams |
| Workflow topology | [Workflow architecture](WORKFLOWS.md) | Current | Active workflows, authority, concurrency, and generation |
| Repository structure | [Repository layout](repository-layout.md) | Current | Code ownership and dependency direction |
| Data classification | [Data handling inventory](DATA_HANDLING_INVENTORY.md) | Current | Data, credentials, artifacts, and retention boundaries |
| AI trust boundary | [AI evidence and egress](AI_EVIDENCE_AND_EGRESS.md) | Current foundation | Strict findings, fingerprinting, retry/quarantine, and pre-egress DLP |
| External SARIF and vendor connectors | [External SARIF and vendor connectors](EXTERNAL_SARIF_AND_VENDOR_CONNECTORS.md) | Current foundation | Customer-CI evidence intake, provenance, connector schema, egress and BYOK boundaries |
| External systems | [Integrations](INTEGRATIONS.md) | Current with explicitly labelled proposals | Scanner, GitHub, and repository integration catalog |
| Source ownership | [Upstream boundary](UPSTREAM_SYNC_BOUNDARY.md) | Current boundary | Inspection versus authorized upstream changes |
| Current report storage | [ADR-0005](../decisions/0005-r2-current-report-storage.md) | Accepted | Authoritative R2 storage decision |
| Original storage proposal | [R2 migration RFC](R2_ARTIFACT_MIGRATION_RFC.md) | Deprecated | Historical proposal; do not operate from it |
| Scanner model | [OWASP SAST architecture](OWASP_SAST_ARCHITECTURE.md) | Proposed blueprint | Separates the current auditing subset from future policy features |

For architectural reasoning, see the [ADR catalog](../decisions/README.md). For deployment
acceptance and known limitations, see [Production readiness](../operations/PRODUCTION_READINESS.md).
