# Architecture blueprint

Status: **Current visualization companion**

Last reviewed: 2026-12-14

Owner: repository maintainers

This page is the maintained visual blueprint for the deployed Code Analysis
Dashboard. It translates the authoritative
[system overview](SYSTEM_OVERVIEW.md) and focused architecture documents into
converter-friendly Mermaid diagrams. When a diagram and a contract disagree, the
linked contract and implementation are authoritative.

The diagrams intentionally use basic Mermaid `flowchart` and `sequenceDiagram`
syntax: stable node IDs, short quoted labels, explicit edge labels, no custom
icons, no HTML, no theme directives, and no JavaScript callbacks. This keeps
each block usable in Mermaid Live, Mermaid CLI, Mermaid-to-Excalidraw, and
similar tools. Convert one block at a time to preserve readable layout.

## Diagram map

| Diagram | Use it to understand |
| --- | --- |
| 1. System context | Users, platforms, external systems, and trust boundaries |
| 2. Runtime | Pages, Worker, state, Actions, storage, and credentials |
| 3. Analysis | One strict-v6 request through publication |
| 4. Onboarding | Setup PR, admission, targeting, and revocation |
| 5. Scanner routing | Profiling, four UI buckets, and parallel lanes |
| 6. Publication | Identity, fencing, normalization, R2, and selection |
| 7. Governed AI | DLP, BYOK, budgets, validation, and advisories |
| 8. Delivery | Merge gates, deployment, promotion, and rollback |

## Rendered PNG exports

The [combined architecture overview](diagrams/architecture-blueprint-overview.png)
contains all eight diagrams in a two-column canvas. Individual high-resolution
exports are also available:

- [System context](diagrams/01-system-context.png)
- [Runtime components](diagrams/02-runtime-components.png)
- [End-to-end analysis](diagrams/03-end-to-end-analysis.png)
- [Onboarding lifecycle](diagrams/04-onboarding-lifecycle.png)
- [Scanner routing](diagrams/05-scanner-routing.png)
- [Identity and publication](diagrams/06-identity-publication.png)
- [Governed AI](diagrams/07-governed-ai.png)
- [Delivery and promotion](diagrams/08-delivery-promotion.png)

## 1. System context and trust zones

```mermaid
flowchart LR
  user["Developer, reviewer, or auditor"]
  admin["Repository or organization admin"]

  subgraph product["Code Analysis Dashboard"]
    ui["GitHub Pages application"]
    worker["Cloudflare Worker API"]
    reports["Authenticated reports and coverage"]
  end

  subgraph github["GitHub platform"]
    oauth["OAuth and GitHub App APIs"]
    actions["GitHub Actions coordinator"]
    source["Authorized source repositories"]
    setuppr["Dedicated setup pull request"]
  end

  subgraph cloudflare["Cloudflare state and storage"]
    durable["Durable Object control plane"]
    r2["R2 evidence storage"]
    secrets["Worker secrets and BYOK root key"]
  end

  subgraph external["Optional external providers"]
    vendors["Vendor scanners"]
    llm["Reviewed LLM provider"]
  end

  user -->|"HTTPS"| ui
  admin -->|"Authorize onboarding or settings"| ui
  ui -->|"Bounded JSON API"| worker
  worker -->|"Identity, authorization, repository reads"| oauth
  worker -->|"Durable admission and lifecycle"| durable
  worker -->|"Authorized report reads"| r2
  worker -->|"Best-effort wake"| actions
  actions -->|"Exact SHA, credentialless execution"| source
  admin -->|"Confirm exact diff"| setuppr
  setuppr -->|"Managed workflow only"| source
  actions -->|"Sanitized bounded snapshot"| vendors
  actions -->|"DLP-approved context through broker"| llm
  secrets -->|"Server-side custody only"| worker
  r2 --> reports
  reports --> ui
```

Boundary summary:

- The browser receives opaque session handles and sanitized metadata, never
  GitHub, vendor, publication, deployment, or raw BYOK credentials.
- Source-executing jobs receive exact source and tooling revisions but no vendor
  or publication credentials.
- Vendor jobs receive a bounded credentialless snapshot and only their own
  credential.
- The onboarding token is restricted to one server-derived repository, one setup
  branch, one managed workflow path, and one pull request. It cannot write the
  default branch.

## 2. Runtime component blueprint

```mermaid
flowchart TB
  browser["Browser application"]

  subgraph edge["Cloudflare runtime"]
    router["Worker router and security headers"]
    authapi["OAuth, session, and authorization API"]
    repoapi["Repository and report API"]
    onboardapi["Onboarding and admission API"]
    aigateway["AI governance broker"]

    authdo[("Auth exchange and session DO")]
    queuedo[("Analysis queue DO")]
    onboarddo[("Onboarding and admission DO")]
    aido[("AI vault and budget DO")]
    r2store[("R2 reports and temporary evidence")]
    kvstore[("KV service state")]
  end

  subgraph platform["GitHub control plane"]
    registry["Trusted projects.json registry"]
    githubapi["OAuth and GitHub App APIs"]
    coordinator["Protected coordinator workflow"]
    sourceflow["Generated reusable source workflow"]
    vendorflow["Generated reusable vendor workflow"]
    publisher["Trusted publisher"]
  end

  subgraph execution["Isolated execution lanes"]
    profiler["Deterministic repo profiler"]
    scanners["Independent deterministic scanners"]
    governedai["Governed AI reviewer"]
    vendorjobs["Optional vendor scanners"]
  end

  browser --> router
  router --> authapi
  router --> repoapi
  router --> onboardapi
  router --> aigateway

  authapi --> authdo
  repoapi --> queuedo
  repoapi --> r2store
  onboardapi --> onboarddo
  aigateway --> aido
  router --> kvstore

  repoapi --> registry
  authapi --> githubapi
  onboardapi --> githubapi
  repoapi -->|"Wake after durable admission"| coordinator

  coordinator --> sourceflow
  coordinator --> vendorflow
  sourceflow --> profiler
  sourceflow --> scanners
  vendorflow --> governedai
  vendorflow --> vendorjobs
  profiler -->|"repo_profile.json and analysis_plan.json"| scanners

  scanners -->|"Bounded artifacts and status"| publisher
  governedai -->|"AI advisory evidence"| publisher
  vendorjobs -->|"Vendor evidence"| publisher
  publisher -->|"Validated manifest and selector index"| r2store
  publisher -->|"Fenced completion"| queuedo
```

The Worker is the control plane. GitHub Actions is the execution plane. R2 is
the report and evidence plane. Durable Objects serialize only the identities and
operations that require consistency; independent repository revisions and
scanner lanes remain parallel.

## 3. End-to-end analysis request

```mermaid
sequenceDiagram
  actor User as Authorized user
  participant UI as Pages UI
  participant Worker as Worker API
  participant GitHub as GitHub API
  participant Queue as Analysis queue DO
  participant Coord as Actions coordinator
  participant Profile as Repo profiler
  participant Scan as Scanner lanes
  participant Vendor as Isolated vendor lanes
  participant Publish as Publisher
  participant R2 as R2 storage

  User->>UI: Select repository and target
  UI->>Worker: Preview branch, PR, or commit
  Worker->>GitHub: Verify access and resolve exact SHA
  GitHub-->>Worker: Server-derived repository and revision
  Worker->>Worker: Build canonical scan identity and digests
  Worker->>Queue: Admit strict analysis-request-v6
  Queue-->>Worker: Accepted generation and idempotent request ID
  Worker-->>UI: HTTP 202 Preparing
  Worker->>Coord: Best-effort wake after durable admission
  Coord->>Queue: Claim fenced channel leases
  Coord->>Profile: Inspect immutable source tree
  Profile-->>Coord: repo_profile.json and analysis_plan.json

  par Credentialless source lanes
    Coord->>Scan: Run applicable deterministic scanners
    Scan-->>Coord: Native evidence and explicit status
  and Credential-isolated lanes
    Coord->>Vendor: Run selected vendor or governed AI scanner
    Vendor-->>Coord: Sanitized evidence and explicit status
  end

  Coord->>Queue: Verify newest request and publication fence
  Coord->>Publish: Assemble selected channel evidence
  Publish->>Publish: Validate identity, schema, bounds, and provenance
  Publish->>R2: Upload immutable assets
  Publish->>R2: Atomically write manifest and scan index
  Publish->>Queue: Complete fenced request

  loop Until terminal
    UI->>Worker: Poll activity and exact scan key
    Worker->>Queue: Read request and channel state
    Worker->>R2: Read exact manifest when published
    Worker-->>UI: Preparing, Analyzing, Ready, or Needs attention
  end
```

The HTTP 202 response proves durable admission, not scanner success. A request
becomes Ready only after validated publication. A scanner failure remains
explicit and cannot erase healthy sibling evidence or the previous valid report.

## 4. Repository onboarding, admission, targeting, and offboarding

```mermaid
flowchart TB
  install["Owner installs GitHub App"]
  discover["Worker discovers installation repositories"]
  authorize["Live repository admin authorization"]
  profile["Credentialless repository profile"]
  policy["Organization onboarding defaults"]
  preview["Exact managed workflow diff preview"]
  setup["Create or reuse dedicated setup PR"]
  merge["Owner reviews and merges setup PR"]
  admit["Issue repository-admission-v1"]
  target["Select default branch, named branch, PR, or commit"]
  verify["Verify ref and SHA with one-repository App token"]
  request["Create strict analysis-request-v6"]
  scan["Credentialless scan and fenced publication"]
  revoke["Revoke or uninstall repository"]
  tombstone["Cancel requests, revoke BYOK, purge state, retain tombstone"]
  rejected["Fail closed with explicit reason"]

  install --> discover
  discover --> authorize
  authorize --> profile
  policy --> preview
  profile --> preview
  preview --> setup
  setup --> merge
  merge --> admit
  admit --> target
  target --> verify
  verify --> request
  request --> scan

  authorize -->|"Scope mismatch"| rejected
  preview -->|"Unrelated workflow conflict"| rejected
  verify -->|"Lookalike ref, unknown SHA, closed PR, or disallowed fork"| rejected
  admit -->|"Missing receipt or managed workflow"| rejected

  admit --> revoke
  scan --> revoke
  revoke --> tombstone
  tombstone -->|"Later launch or in-flight claim"| rejected
```

An App installation and a setup PR are prerequisites, not scan authority.
Admission is a separate signed, generation-fenced decision bound to
`(installation_id, repository_id)`. Every target becomes an exact commit SHA
before durable admission.

## 5. Repository profiling and four-bucket scanner routing

```mermaid
flowchart LR
  tree["Immutable repository tree"]
  profiler["repo_profiler"]
  profile["repo_profile.json"]
  catalog["proposal-tool-catalog.json"]
  policy["Org policy, BYOK state, and security quarantine"]
  router["Deterministic applicability router"]

  active["Active and Running"]
  unlock["Ready to Unlock"]
  skip["Not Applicable"]
  roadmap["Platform Roadmap"]

  selection["User selection or Fast analysis"]
  plan["analysis_plan.json"]
  parallel["Independent scanner jobs"]
  outcome["Per-channel terminal status"]

  tree --> profiler
  profiler --> profile
  profile --> router
  catalog --> router
  policy --> router

  router -->|"Applicable and zero config"| active
  router -->|"Applicable but key or repo config required"| unlock
  router -->|"Capability absent or fail-closed quarantine"| skip
  router -->|"Cataloged but not executable"| roadmap

  active --> selection
  unlock -->|"After guided setup passes"| selection
  selection --> plan
  plan --> parallel
  parallel --> outcome
```

The router has no hardcoded scanner wave list. It combines catalog metadata,
deterministic profile capabilities, setup mode, organization policy, key
readiness, and security quarantine. The UI reason must be the same reason used
by server-side admission and workflow applicability.

## 6. Canonical identity and evidence publication

```mermaid
flowchart TB
  tuple["repo_id, branch_name, pr_number, head_sha"]
  revisions["tooling SHA, workflow identity, profile identity"]
  digests["Request, profile, plan, and admission digests"]
  identity["scan-identity-v1 and analysis-request-v6"]
  lease["Generation and lease-token fence"]

  native["Native scanner artifacts"]
  statuses["Explicit channel statuses"]
  normalize["Sanitize, normalize, and deduplicate"]
  provenance["Run ID, attempt, source, tooling, profile, attribution"]
  assemble["Canonical report assembly"]

  assets[("Immutable R2 assets")]
  manifest[("Exact scan manifest")]
  index[("Repository scan selector index")]
  selector["Branch and PR selector"]
  report["Distinct exact-revision report"]
  previous["Previous valid report"]

  tuple --> identity
  revisions --> identity
  digests --> identity
  identity --> lease

  native --> normalize
  statuses --> normalize
  normalize --> assemble
  provenance --> assemble
  lease -->|"Newest accepted revision only"| assemble

  assemble -->|"1. Upload"| assets
  assets -->|"2. Commit exact references"| manifest
  manifest -->|"3. Update selectable target"| index
  index --> selector
  selector --> report

  previous -. "Retained when new publication fails" .-> report
```

Publication is complete only when the immutable assets, exact scan manifest, and
selector index agree. Missing or corrupt evidence is unavailable, never silently
converted into zero findings. Branch and pull-request reports remain
independently addressable.

## 7. Governed AI reviewer and BYOK boundary

```mermaid
flowchart LR
  deterministic["Canonical deterministic evidence"]
  context["Bounded agent-context-v1"]
  dlp["Schema allowlist and deterministic DLP"]
  reserve["Atomic token and USD reservation"]
  vault[("Per-tenant, per-repo, per-scanner BYOK slot")]
  broker["Worker provider broker"]
  provider["Reviewed external LLM provider"]
  response["Untrusted model response"]
  validate["ai-finding-v1 validation"]
  retry["One bounded retry"]
  quarantine["Value-free quarantine evidence"]
  fingerprint["Stable SHA-256 advisory fingerprint"]
  settle["Settle or release reservation"]
  ledger[("Secret-free cost ledger")]
  advisory["AI_ADVISORY report lane"]
  denied["Blocked, redacted, or budget-denied status"]
  sourcejob["Source-executing scanner job"]

  deterministic --> context
  context --> dlp
  dlp -->|"Allowed or safely redacted"| reserve
  dlp -->|"Sensitive identity or invalid context"| denied
  reserve -->|"Budget approved"| broker
  reserve -->|"Cap, stale pricing, or storage ambiguity"| denied
  vault -->|"Decrypt only inside broker"| broker
  broker --> provider
  provider --> response
  response --> validate
  validate -->|"Invalid once"| retry
  retry --> validate
  validate -->|"Invalid twice"| quarantine
  validate -->|"Valid"| fingerprint
  fingerprint --> advisory
  broker --> settle
  denied --> settle
  settle --> ledger
  sourcejob -. "No provider key, vault API, or raw response" .-> broker
```

AI output is advisory provenance and cannot masquerade as deterministic SARIF.
Raw keys stay inside the tenant Durable Object and broker path. Prompt text,
source snippets, provider responses, and credential values are excluded from the
cost ledger and retained status evidence.

## 8. Engineering delivery and immutable tooling promotion

```mermaid
flowchart TB
  issue["Issue, scope, risk, reuse review, rollback"]
  branch["Focused branch from current main"]
  pr["Pull request with exact-head evidence"]

  subgraph gates["Mandatory deterministic gates"]
    ci["Service, launcher, UI, and Pyright"]
    security["Workflow, security, catalog, and dependency audits"]
    browser["Playwright, accessibility, and Lighthouse"]
    sonar["Sonar with no new issues or hotspots"]
    compatibility["Scanner compatibility and fixtures"]
  end

  aireview["Pluggable AI review gate"]
  merge["Merge reviewed exact head"]
  deploy["Scoped Pages or Worker deployment"]
  live["Live frontend and backend verification"]
  adopt["Validate immutable scanner tooling"]
  promotion["Protected tooling promotion PR"]
  tag["Approved tooling tag and projects.json pin"]
  operate["Production scans use promoted tooling"]
  rollback["Disable affected lane or revert to known-good revision"]

  issue --> branch
  branch --> pr
  pr --> ci
  pr --> security
  pr --> browser
  pr --> sonar
  pr --> compatibility
  ci --> aireview
  security --> aireview
  browser --> aireview
  sonar --> aireview
  compatibility --> aireview
  aireview --> merge
  merge --> deploy
  deploy --> live
  merge --> adopt
  adopt --> promotion
  promotion --> tag
  tag --> operate

  live -->|"Verification failure"| rollback
  adopt -->|"Compatibility failure"| rollback
  promotion -->|"Exact-head gate failure"| rollback
```

External review bots are optional providers, not single points of failure.
Deterministic gates remain mandatory, and the exact head must also have one
recorded external review, repository-owned governed review, or structured local
adversarial review. Executable scanner changes are not active until the
protected promotion updates the immutable tooling pin.

## Maintenance rules

Update this page in the same pull request when any of these change:

- a runtime component, deployment unit, trust boundary, or credential scope;
- `analysis-request-v6`, identity, admission, queue, or publication semantics;
- repository onboarding, target selection, revocation, or deletion behavior;
- scanner applicability, the four-bucket model, or security quarantine behavior;
- AI DLP, validation, BYOK, pricing, budget, or provider-broker boundaries; or
- CI gates, deployment order, rollback, or protected tooling promotion.

For converter stability:

1. Keep node IDs lowercase ASCII and do not reuse an ID inside one diagram.
2. Keep labels short and put detail in prose below the diagram.
3. Prefer one directional flow and avoid crossing arrows where possible.
4. Do not add `click`, `classDef`, themes, raw HTML, icons, or image URLs.
5. Validate each block and update the **Last reviewed** date before merge.
6. Link to contracts rather than copying volatile limits or run IDs.

## Authoritative sources

- [System overview](SYSTEM_OVERVIEW.md)
- [Workflow architecture](WORKFLOWS.md)
- [Data handling inventory](DATA_HANDLING_INVENTORY.md)
- [AI evidence and egress](AI_EVIDENCE_AND_EGRESS.md)
- [AI governance control plane](AI_GOVERNANCE_CONTROL_PLANE.md)
- [Authenticated launching](../current/AUTHENTICATED_LAUNCHING.md)
- [Reports and coverage](../current/REPORTS_AND_COVERAGE.md)
- [Scanner coverage](../current/SCANNER_COVERAGE.md)
- [Engineering change governance](../governance/ENGINEERING-CHANGES.md)
- [Production readiness](../operations/PRODUCTION_READINESS.md)
