# Code Analysis Dashboard roadmap

Status: **Active**

Last reviewed: 2026-12-16

This roadmap distinguishes shipped foundations from planned product slices. Issue
acceptance criteria and the exact reviewed implementation remain authoritative.

## Delivered foundation

- **Phases 0-3C:** deterministic repository profiling, strict
  `analysis-request-v6` identity, isolated branch/PR reports, governed AI controls,
  four-bucket scanner UX, setup pull requests, and arbitrary installed-repository
  admission/lifecycle.
- **Phases 4A-4B:** three-layer `.code-analysis.yml` scanner policy and strict
  identity-bound external SARIF/vendor connector contracts.
- **Wave A:** deterministic scanner expansion remains tracked in #127 and the generated
  portfolio audit. Catalog status is evidence, not a promise that every listed tool is
  executable.

## Phase 4C - CI/CD PR-diff ratchet and inline gating

Status: **In progress**

Compare canonical PR findings with the preferred `main` report by stable fingerprint.
Keep existing baseline findings non-blocking, surface net-new findings through SARIF,
one idempotent PR summary, and an exact dashboard link, and begin in advisory mode. An
explicit repository policy may later enforce High/Critical net-new findings. Missing
baseline evidence stays visible and fails closed in enforcing mode.

## Phase 5A - Governed AI SDK candidates

Status: **Planned**

Continue Wave B with provider SDK/API integrations that can prove bounded, headless,
read-only execution through the governed broker. The CLI candidates assessed in Wave B1
remain `SAFETY_EXCLUDED` until no-shell/no-tool isolation can be proven. Every admitted
candidate must retain DLP, isolated BYOK, budget, schema, quarantine, and advisory
provenance controls.

## Phase 5B - Wave C configured and external scanners

Status: **Planned**

Deliver customer-configured, authenticated, commercial, DAST, and external-service tools
as explicit setup slices. Reuse the four-bucket UX, policy guardrails, external SARIF,
and vendor connector contract. Never convert a paid account, missing runtime, or unsafe
execution mode into an apparently active zero-config scanner.

## Phase 6 - Compliance exports and technical-debt closure

Status: **Planned**

Implement tamper-evident compliance/export work tracked by #156, then close actionable
dependency and scanner-runtime debt under #291. Include framework mappings, attribution,
retention, and audit evidence without overstating certification. Capacity, cost, and
self-hosted/hybrid work must start from measurements.

## Phase 7 - UI renovation, Windows rendering, and screen polish

Status: **In progress under #274**

The re-entry gate is open for a dedicated responsive screen-system change. Reuse only the
quiet density and spacing lessons from `wip/ui-renovation-deferred`; current evidence,
authorization, and route contracts remain authoritative. Cover Windows font/rendering,
large/medium/small composition, keyboard and contrast checks, authenticated performance
budgets, and visual regression evidence. Use the
[renovation re-entry record](DEFERRED_UI_RENOVATION.md) and do not mix this work into
scanner or control-plane changes.
