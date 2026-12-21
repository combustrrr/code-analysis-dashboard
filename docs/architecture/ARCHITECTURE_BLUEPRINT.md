# Architecture blueprint

Status: **Current visualization companion**

Last reviewed: 2026-12-19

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

Numbered labels show the normal reading order within each diagram. Labels with
the same number and an `A`, `B`, or later suffix are parallel or alternative
branches. `X` identifies a fail-closed path, while `Fallback` and `Boundary`
identify non-primary behavior that is intentionally outside the numbered path.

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

Regenerate the numbered exports and combined overview from the eight Mermaid blocks with
`powershell -File scripts/docs/render-architecture-blueprint.ps1`, then inspect every
changed image for clipped labels, unreadable crossings, and correct numbered flow.

## 1. System context and trust zones

```mermaid
flowchart LR
  user["1A. Developer, reviewer, or auditor"]
  admin["1B. Repository or organization admin"]

  subgraph product["Code Analysis Dashboard"]
    ui["2. GitHub Pages application"]
    worker["3. Cloudflare Worker API"]
    reports["7. Authenticated reports and coverage"]
  end

  subgraph github["GitHub platform"]
    oauth["4A. OAuth and GitHub App APIs"]
    actions["4B. GitHub Actions coordinator"]
    source["5A. Authorized source repositories"]
    setuppr["5B. Dedicated setup pull request"]
  end

  subgraph cloudflare["Cloudflare state and storage"]
    durable["4C. Durable Object control plane"]
    tenancy["4E. Enterprise tenancy and audit DO"]
    r2["6. R2 evidence storage"]
    secrets["4D. Worker secrets and BYOK root key"]
  end

  subgraph external["Optional external providers"]
    vendors["5C. Vendor scanners"]
    llm["5D. Reviewed LLM provider"]
    customerci["5E. Customer-controlled CI"]
  end

  user -->|"HTTPS"| ui
  admin -->|"Authorize onboarding or settings"| ui
  ui -->|"Bounded JSON API"| worker
  worker -->|"Identity, authorization, repository reads"| oauth
  worker -->|"Durable admission and lifecycle"| durable
  worker -->|"Membership, active tenant, Platform Admin"| tenancy
  tenancy -->|"Server-resolved role: Platform Admin, Org Admin, Developer, Viewer"| worker
  tenancy -->|"Append-only lifecycle events"| durable
  worker -->|"Authorized report reads"| r2
  worker -->|"Best-effort wake"| actions
  actions -->|"Exact SHA, credentialless execution"| source
  admin -->|"Confirm exact diff"| setuppr
  setuppr -->|"Managed workflow only"| source
  actions -->|"Sanitized bounded snapshot"| vendors
  actions -->|"DLP-approved context through broker"| llm
  customerci -->|"Bounded identity-bound SARIF 2.1.0"| actions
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
- Customer-controlled CI keeps vendor credentials and execution outside the
  platform. Only strict SARIF plus exact v6 identity and producer provenance
  crosses into the publication boundary.
- The onboarding token is restricted to one server-derived repository, one setup
  branch, one managed workflow path, and one pull request. It cannot write the
  default branch.
- Tenant mutations and scan launches use the explicit four-role policy (Platform Admin,
  Org Admin, Developer, Viewer), which is centralized in the Worker policy module. The
  active Durable Object membership supplies only the server-resolved role. Repository `pull` permission is not launch
  authority; viewers can read evidence and sanitized exports only. Suspended or
  revoked memberships fail closed before application routing.

## 2. Runtime component blueprint

```mermaid
flowchart TB
  shell["1. Pages shell detects workspace or session"]
  chunk["2A. Preload authenticated application chunk"]
  bootstrap["2B. Start authenticated bootstrap in parallel"]
  browser["3. Hydrated browser application"]

  subgraph edge["Cloudflare runtime"]
    router["4. Worker router and security headers"]
    authapi["5A. OAuth, session, and authorization API"]
    repoapi["5B. Batched repository and report API"]
    onboardapi["5C. Onboarding and admission API"]
    aigateway["5D. AI governance broker"]
    authcache["5E. Session-bound 60-second authorization and 15-second register cache"]

    authdo[("6A. Auth exchange and session DO")]
    queuedo[("6B. Analysis queue DO")]
    onboarddo[("6C. Onboarding and admission DO")]
    aido[("6D. AI vault and budget DO")]
    r2store[("10. R2 reports and temporary evidence")]
    kvstore[("6E. KV service state")]
  end

  subgraph platform["GitHub control plane"]
    registry["7A. Trusted projects.json registry"]
    githubapi["7B. OAuth and GitHub App APIs"]
    coordinator["7C. Protected coordinator workflow"]
    sourceflow["7D. Generated reusable source workflow"]
    vendorflow["7E. Generated reusable vendor workflow"]
    publisher["9. Trusted publisher"]
  end

  subgraph execution["Isolated execution lanes"]
    profiler["8A. Deterministic repo profiler"]
    scanners["8B. Independent deterministic scanners"]
    governedai["8C. Governed AI reviewer"]
    vendorjobs["8D. Optional vendor scanners"]
    externalintake["8E. External SARIF intake validator"]
  end

  shell --> chunk
  shell --> bootstrap
  chunk --> browser
  bootstrap --> browser
  browser --> router
  router --> authapi
  router --> repoapi
  router --> onboardapi
  router --> aigateway

  authapi --> authdo
  authapi --> authcache
  repoapi --> authcache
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
  vendorflow --> externalintake
  profiler -->|"repo_profile.json and analysis_plan.json"| scanners

  scanners -->|"Bounded artifacts and status"| publisher
  governedai -->|"AI advisory evidence"| publisher
  vendorjobs -->|"Vendor evidence"| publisher
  externalintake -->|"EXTERNAL_SARIF evidence"| publisher
  publisher -->|"Validated manifest and selector index"| r2store
  publisher -->|"Fenced completion"| queuedo
```

The Pages shell starts the authenticated application import and bootstrap request in
parallel. The Worker is the control plane. GitHub Actions is the execution plane. R2 is
the report and evidence plane. Read-only authorization may reuse only the identity-bound
60-second session verification; the project register is reusable for at most 15 seconds
and is cleared on logout. Expiry or a confirmed revocation returns to a live GitHub check
and fails closed. Durable Objects serialize only the identities and operations that
require consistency; independent repository revisions and scanner lanes remain parallel.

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
  participant External as Customer CI SARIF intake
  participant Publish as Publisher
  participant R2 as R2 storage
  participant Feedback as GitHub feedback

  User->>UI: 1. Select repository and target
  UI->>Worker: 2. Preview branch, PR, or commit
  Worker->>GitHub: 3. Verify access and resolve exact SHA
  GitHub-->>Worker: 4. Return server-derived repository and revision
  Worker->>Worker: 5A. Build deterministic repo profile
  Worker->>Worker: 5B. Apply strict repository overrides
  Worker->>Worker: 5C. Enforce organization guardrails
  Worker->>Worker: 5D. Build canonical scan identity and digests
  Worker->>Queue: 6. Admit strict analysis-request-v6
  Queue-->>Worker: 7. Accept generation and idempotent request ID
  Worker-->>UI: 8. Return HTTP 202 Preparing
  Worker->>Coord: 9. Best-effort wake after durable admission
  Coord->>Queue: 10. Claim fenced channel leases
  Coord->>Profile: 11. Inspect immutable source tree
  Profile-->>Coord: 12. Return repo_profile.json and analysis_plan.json

  par Credentialless source lanes
    Coord->>Scan: 13A. Run applicable deterministic scanners
    Scan-->>Coord: 14A. Return native evidence and explicit status
  and Credential-isolated lanes
    Coord->>Vendor: 13B. Run selected vendor or governed AI scanner
    Vendor-->>Coord: 14B. Return sanitized evidence and explicit status
  and Customer-controlled external lane
    External->>Coord: 13C. Supply bounded SARIF plus exact v6 envelope
    Coord->>External: 14C. Validate digest, paths, driver, and producer identity
  end

  Coord->>Queue: 15. Verify newest request and publication fence
  Coord->>Publish: 16. Assemble selected channel evidence
  Publish->>Publish: 17. Validate identity, schema, bounds, and provenance
  Publish->>R2: 18A. Read preferred main baseline
  Publish->>Publish: 18B. Classify fingerprint diff and build net-new SARIF
  Publish->>R2: 19. Upload immutable assets
  Publish->>R2: 20. Atomically write manifest and scan index
  Publish->>Worker: 21. Send bounded exact PR feedback envelope
  Worker->>Feedback: 22. Revalidate scope, update comment, check, and SARIF
  Publish->>Queue: 23. Complete fenced request

  loop Until terminal
    UI->>Worker: 24. Poll activity and exact scan key
    Worker->>Queue: 25. Read request and channel state
    Worker->>R2: 26. Read exact manifest when published
    Worker-->>UI: 27. Return terminal or in-progress status
  end
```

The HTTP 202 response proves durable admission, not scanner success. A request
becomes Ready only after validated publication. A scanner failure remains
explicit and cannot erase healthy sibling evidence or the previous valid report.

## 4. Repository onboarding, admission, targeting, and offboarding

```mermaid
flowchart TB
  install["1. Owner installs GitHub App"]
  discover["2. Worker discovers installation repositories"]
  authorize["3. Live repository admin authorization"]
  profile["4A. Credentialless repository profile"]
  policy["4B. Organization onboarding defaults"]
  preview["5. Exact managed workflow diff preview"]
  setup["6. Create or reuse dedicated setup PR"]
  merge["7. Owner reviews and merges setup PR"]
  admit["8. Issue repository-admission-v1"]
  target["9. Select default branch, named branch, PR, or commit"]
  verify["10. Verify ref and SHA with one-repository App token"]
  request["11. Create strict analysis-request-v6"]
  scan["12. Credentialless scan and fenced publication"]
  revoke["13. Revoke or uninstall repository"]
  tombstone["14. Cancel requests, revoke BYOK, purge state, retain tombstone"]
  rejected["X. Fail closed with explicit reason"]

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
  tree["1A. Immutable repository tree"]
  catalog["1B. proposal-tool-catalog.json"]
  repopolicy["1C. Optional .code-analysis.yml"]
  orgpolicy["1D. Org policy and platform quarantine"]
  profiler["2. repo_profiler"]
  profile["3. repo_profile.json"]
  autodetect["4A. Layer 1: deterministic applicability"]
  overrides["4B. Layer 2: strict repository overrides"]
  guardrails["4C. Layer 3: non-overridable guardrails"]

  active["5A. Active and Running"]
  unlock["5B. Ready to Unlock"]
  skip["5C. Not Applicable"]
  roadmap["5D. Platform Roadmap"]

  selection["6. User selection or Fast analysis"]
  plan["7. Digested analysis_plan.json"]
  parallel["8. Independent scanner jobs"]
  connectors["8B. Declarative connector contracts"]
  outcome["9. Per-channel terminal status and policy evidence"]

  tree --> profiler
  profiler --> profile
  profile --> autodetect
  catalog --> autodetect
  autodetect --> overrides
  repopolicy -->|"Reason, expiry, safe options"| overrides
  overrides --> guardrails
  orgpolicy -->|"Mandatory baseline, usage tier, quarantine"| guardrails

  guardrails -->|"Applicable and zero config"| active
  guardrails -->|"Applicable but key or repo config required"| unlock
  guardrails -->|"Capability absent, suppressed, or quarantined"| skip
  guardrails -->|"Cataloged but not executable"| roadmap

  active --> selection
  unlock -->|"After guided setup passes"| selection
  selection --> plan
  plan --> parallel
  unlock -->|"Reviewed BYOK and allowlisted egress only"| connectors
  connectors --> parallel
  parallel --> outcome
```

The router has no hardcoded scanner wave list. Repository policy can document a
temporary suppression or non-standard layout, but it cannot bypass an organization
lock, private-repository usage-tier rule, credential boundary, or security quarantine.
Expired suppressions fail open. The raw policy digest, evaluation date, and sanitized
decision set are bound into `analysis_plan.json`; the UI reason is the same reason used
by server-side admission and published report metadata.

## 6. Canonical identity and evidence publication

```mermaid
flowchart TB
  tuple["1A. repo_id, branch_name, pr_number, head_sha"]
  revisions["1B. tooling SHA, workflow identity, profile identity"]
  digests["1C. Request, profile, plan, and admission digests"]
  identity["2. scan-identity-v1 and analysis-request-v6"]
  lease["3A. Generation and lease-token fence"]

  native["3B. Native scanner artifacts"]
  external["3E. Customer-CI SARIF and v6 envelope"]
  statuses["3C. Explicit channel statuses"]
  normalize["4. Sanitize, normalize, and deduplicate"]
  provenance["3D. Run ID, attempt, source, tooling, profile, attribution"]
  classify["5A. Classify production, test, generated, canary, benchmark, or external source"]
  trust["5B. finding-evidence-state-v1 starts as observed"]
  reviews[("5C. Exact-SHA triage scope and authorization evidence")]
  assemble["6. Canonical report assembly"]
  baseline[("7A. Preferred main manifest and observations")]
  ratchet["7B. Stable fingerprint PR diff"]
  gate["7C. Shared fail-closed gate eligibility predicate"]

  assets[("8. Immutable R2 assets")]
  manifest[("9. Exact scan manifest")]
  index[("10. Repository scan selector index")]
  feedback["11. Scoped comment, check, and net-new SARIF"]
  batch["12. One bounded report-bootstrap read"]
  selector["13. Branch and PR selector"]
  report["14. Observations, reviewed findings, and exact revision"]
  previous["Fallback. Previous valid report"]

  tuple --> identity
  revisions --> identity
  digests --> identity
  identity --> lease

  native --> normalize
  external -->|"Strict schema, size, digest, and relative paths"| normalize
  statuses --> normalize
  normalize --> classify
  classify --> trust
  trust --> reviews
  reviews -->|"Exact SHA, scope, impact when required"| assemble
  provenance --> assemble
  lease -->|"Newest accepted revision only"| assemble
  baseline -->|"Exact preferred branch identity"| ratchet
  assemble --> ratchet
  ratchet --> gate

  assemble -->|"Upload"| assets
  gate -->|"Bounded evidence assets"| assets
  assets -->|"Commit exact references"| manifest
  manifest -->|"Update selectable target"| index
  gate -->|"Worker revalidates PR identity"| feedback
  assets --> batch
  manifest --> batch
  index --> batch
  batch --> selector
  selector --> report

  previous -. "Retained when new publication fails" .-> report
```

Publication is complete only when the immutable assets, exact scan manifest, and
selector index agree. Missing or corrupt evidence is unavailable, never silently
converted into zero findings. Branch and pull-request reports remain
independently addressable. The first report open fetches the index, selected manifest,
and one allowlisted, size-bounded initial evidence shard through a single endpoint. Both
the Worker and browser verify the manifest identity, byte count, and SHA-256 digest; a
large shard is omitted from the batch and remains available through the normal exact
asset route.

For an opted-in pull request, publication compares canonical stable fingerprints with
the preferred-branch report. Existing baseline findings do not block. The Worker mints
write authority only after it revalidates the repository scope, same-repository PR, and
exact head/base SHAs; scanner jobs never receive comment, Checks, or SARIF credentials.
Missing baseline evidence remains explicit and blocks only when enforcement is enabled.
The credential-owning feedback service validates the exact source, tooling, profile, and
policy identity together with a bounded per-result evidence-state, source-classification,
threshold, reason, and eligibility vocabulary before publishing checks or SARIF.
Every normalized row begins as an observation. Source classification, the strict
evidence-state history, and a separate current scanner-support projection stay attached
through report shards and exports. Reviewed
repository triage decisions are projected only through an authorized, digest-bound state
transition bound to the current SHA and explicit scope; malformed, expired, legacy, or
other-revision decisions cannot become current evidence. The shared gate
predicate requires exact current source, complete non-truncated evidence, verified
run, tooling, profile, and policy provenance, a gate-eligible deterministic production
rule, a stable
net-new fingerprint, the configured severity threshold, and no valid waiver. Historical,
fixture, canary, generated, AI-only, stale, and incomplete rows remain visible but cannot
silently pass, confirm, or block.

## 7. Governed AI reviewer and BYOK boundary

```mermaid
flowchart LR
  deterministic["1. Canonical deterministic evidence"]
  context["2. Bounded agent-context-v1"]
  dlp["3. Schema allowlist and deterministic DLP"]
  reserve["4. Atomic token and USD reservation"]
  vault[("5A. Per-tenant, per-repo, per-scanner BYOK slot")]
  broker["5B. Worker provider broker"]
  provider["6. Reviewed external LLM provider"]
  response["7. Untrusted model response"]
  validate["8. ai-finding-v1 validation"]
  retry["8R. One bounded retry"]
  quarantine["9B. Value-free quarantine evidence"]
  fingerprint["9A. Stable SHA-256 advisory fingerprint"]
  settle["10A. Settle or release reservation"]
  ledger[("11A. Secret-free cost ledger")]
  advisory["10B. AI_ADVISORY report lane"]
  denied["X. Blocked, redacted, or budget-denied status"]
  sourcejob["Boundary. Source-executing scanner job"]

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
  issue["1. Issue, scope, risk, reuse review, rollback"]
  branch["2. Focused branch from current main"]
  pr["3. Pull request with exact-head evidence"]

  subgraph gates["Mandatory deterministic gates"]
    ci["4A. Service, launcher, UI, and Pyright"]
    security["4B. Workflow, security, catalog, and dependency audits"]
    browser["4C. Playwright, accessibility, and Lighthouse"]
    sonar["4D. Sonar with no new issues or hotspots"]
    compatibility["4E. Scanner compatibility and fixtures"]
  end

  aireview["5. Pluggable AI review gate"]
  merge["6. Merge reviewed exact head"]
  deploy["7A. Scoped Pages or Worker deployment"]
  live["8A. Live frontend and backend verification"]
  adopt["7B. Validate immutable scanner tooling"]
  promotion["8B. Protected tooling promotion PR"]
  tag["9. Approved tooling tag and projects.json pin"]
  operate["10. Production scans use promoted tooling"]
  rollback["X. Disable affected lane or revert to known-good revision"]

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
- scanner applicability, policy precedence, the four-bucket model, or security quarantine behavior;
- AI DLP, validation, BYOK, pricing, budget, or provider-broker boundaries; or
- CI gates, deployment order, rollback, or protected tooling promotion.
- PR baseline comparison, inline feedback, or repository-scoped GitHub write permissions.

For converter stability:

1. Keep node IDs lowercase ASCII and do not reuse an ID inside one diagram.
2. Keep labels short and put detail in prose below the diagram.
3. Prefer one directional flow and avoid crossing arrows where possible.
4. Do not add `click`, `classDef`, themes, raw HTML, icons, or image URLs.
5. Validate each block, inspect the rendered output, and regenerate every maintained
   PNG/SVG export affected by the Mermaid change.
6. Keep principal nodes and flows numbered so prose and review comments can identify
   the same end-to-end step.
7. Update the **Last reviewed** date before merge.
8. Link to contracts rather than copying volatile limits or run IDs.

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
