# Responsive screen system

Status: **Current UI contract**

Owner: analysis UI maintainers

The authenticated product is an AppSec evidence workbench, not a collection of dashboard
widgets. Each route owns one user task while repository, selected target, immutable revision,
coverage, publication state, and incomplete evidence keep the same meaning at every width.

## Task and frequency model

The frequencies below guide information hierarchy; they are not authorization roles. Actual
controls remain governed by server-derived session and project capabilities.

| Task | Typical users | Frequency | UI treatment |
|---|---|---|---|
| Triage findings and inspect source evidence | Security lead, developer | Daily | Findings is the project default and first project navigation item. |
| Confirm target identity and evidence limits | All reviewers | Every visit | One revision identity surface precedes project evidence. |
| Inspect scanner coverage | Security lead, auditor | Daily or weekly | Separate Coverage route. |
| Export immutable evidence | Auditor, security lead | Weekly | Separate Exports route. |
| Dispatch analysis | Authorized developer or lead | Weekly or exception | Separate Run Analysis route, visible only when the server allows launch. |
| Monitor a known request | Requesting user | While active or failed | Request-addressed progress route; it is not a fabricated run-history screen. |
| Onboard, configure, revoke, or delete | Authorized admin | Setup or exception | Capability-gated project/settings workflows, outside daily navigation. |

## Current screen set

| Screen | Responsibility |
|---|---|
| Sign in | Present GitHub authorization, the evidence chain, and the deterministic/advisory evidence model without exposing repository identity or report data. |
| Projects | Select a configured repository and inspect its last published evidence state. |
| Findings | Default daily workspace: bounded loading, filters, ledger, and source-first finding detail. |
| Coverage | Explain what ran, what can be unlocked, what is not applicable, and what is roadmap. |
| Exports | Download report artifacts without duplicating the Findings workspace. |
| Run Analysis | Choose target and scanner coverage, then confirm the exact dispatch. |
| Analysis Status | Show one known request, scanner-lane progress, failure, supersession, or publication. |
| Settings | Personal preferences plus permission-aware project connection and provenance diagnostics. |

The legacy project Overview URL canonicalizes to Findings. Opening a finding replaces the queue
with one full-width source-first review surface at every size. A durable Runs
screen is deliberately deferred because the service does not expose a server-side run-list
contract. Installation Policy, Admitted Repository, and Connections remain design studies until
their existing operations justify separate routes; production must not manufacture navigation
from sample artboards.

## Screen profiles

| Profile | Width | Composition |
|---|---:|---|
| Large canvas | `1280px` and wider | `248px` evidence navigation spine, one revision identity surface, wide evidence ledger, and full-width finding review. |
| Medium workspace | `768px` to `1279px` | `72px` icon rail with accessible names, compact target header, full route screens, and no desktop drawer assumptions. |
| Small task screen | Below `768px` | Compact target header, Findings/Coverage/Exports/More bottom navigation, one content column, labeled finding cards, and progressively disclosed filters. |

Projects and Settings remain reachable on small screens even when no project is selected. Sign
out remains reachable on medium and small screens. Mutation actions are omitted when the
session or project capability does not authorize them; a disabled decorative action is not used
as a substitute for authorization.

## Evidence-first visual language

- Light mode uses quiet paper and white canvas surfaces. Dark mode uses charcoal tonal steps.
- Mphasis magenta is reserved for primary actions and current selection, not every label.
- Trust blue identifies source identity and provenance; it does not mean success.
- Instrument Sans carries product and screen headings, Source Sans 3 carries readable interface
  copy, and IBM Plex Mono carries SHAs, paths, rules, run IDs, timestamps, and evidence labels.
- Public-entry motion uses one non-looping evidence-weave draw, bounded viewport-triggered section
  reveals, and short control feedback. It never animates evidence values, blocks authorization, or
  loops continuously, and is removed completely when the browser requests reduced motion.
- Flat rules and spacing communicate ownership. Shadows, gradients, glass panels, and card piles
  do not replace information hierarchy.
- Unknown, partial, failed, superseded, and complete are distinct states. Freshness is `current`
  only when the report can be compared with a server-verified head for that exact target; other
  targets say freshness is unavailable rather than inventing a newer revision.

## Design-study boundary

The private Google Stitch canvas contains paired desktop/mobile studies for Sign in, Projects,
Findings, Issue Detail, Coverage, Exports, Run Analysis, known-run Progress, Settings, Add
Repository, Admitted Repository, Installation Policy, and Connections, plus exploratory Overview
and Runs boards. These are inspiration and review artifacts, not implementation contracts.

Production decisions follow inspected APIs, repository governance, accessibility tests, and task
frequency. A Stitch control is omitted or changed when the backend cannot truthfully provide its
state or action. Runs history, cancellation, role administration, signed-report claims, and other
unimplemented concepts remain absent even if a sample board depicts them.

## Backend, privacy, and accessibility boundaries

- All layouts consume the same device-independent APIs and immutable report assets.
- Anonymous HTML contains no configured repository names, SHAs, report totals, or organization
  data. Protected deep links preserve only a generic destination description until authorization.
- Browser navigation, URL-backed filters, visible focus, Escape/back behavior, reduced motion,
  and semantic control names remain testable at `1440px`, `1024px`, and `390px`.
- Source code remains inert text with contained overflow. Mobile primary navigation and actions
  meet the minimum target size without horizontal scrolling.
- Lighthouse route budgets remain the performance gate. Historical measurements are retained in
  [the route audit](LIGHTHOUSE_ROUTE_AUDIT.md); production performance requires live measurement.

This change does not alter a service boundary, trust boundary, numbered architecture flow, or
data path. The architecture Mermaid and generated PNG/SVG figures therefore require no update.
