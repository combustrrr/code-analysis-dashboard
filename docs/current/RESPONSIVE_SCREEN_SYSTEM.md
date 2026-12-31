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
| Sign in | Present a focused GitHub authorization entry and the deterministic/advisory evidence model without exposing repository identity or report data. |
| Projects | Select a configured repository and inspect its last published evidence state. |
| Findings | Default daily workspace: bounded loading, filters, ledger, and source-first finding detail. |
| Coverage | Explain what ran, what can be unlocked, what is not applicable, and what is roadmap. |
| Exports | Download report artifacts without duplicating the Findings workspace. |
| Run Analysis | Choose target and scanner coverage, then confirm the exact dispatch. |
| Analysis Status | Show one known request, scanner-lane progress, failure, supersession, or publication. |
| Settings | Personal preferences plus permission-aware project connection and provenance diagnostics. |

## Journey-state coverage

These are product surfaces, not temporary implementation placeholders. A new user-visible handoff
must extend one of these contracts instead of introducing a local spinner or generic empty card.

| Journey moment | Current treatment |
|---|---|
| Anonymous entry, GitHub redirect, session verification | Public editorial shell and authorization handoff with an exact access sequence. |
| Authenticated route chunk | Full-route `JourneyState` retaining product identity and the protected destination context; a rejected chunk becomes a neutral, explicit reload state rather than a blank route. |
| Project register loading or no projects | Section `JourneyState`; empty state explains onboarding without claiming permission. |
| Project manifest, target, or report resolution | Section `JourneyState` naming the exact context that remains selected. |
| Findings, Coverage, Exports, progress, and evidence-map chunk handoff | Section `JourneyState` inside the persistent authenticated shell. |
| Bounded first findings page or PR advisory overlay | Compact `JourneyState` within its established parent screen. |
| First analysis before publication | Existing analysis-progress state explicitly says no old or empty report is current evidence. |
| Missing report, export, integration, channel, provenance, or source-preview evidence | Empty or error `JourneyState` with scoped recovery where retry is safe; no prior evidence is silently substituted or described as current. |
| Revoked or denied access | Authorization error state returns to the public boundary and exposes no project identity. |

Every project screen owns a distinct canonical URL: `/overview`, `/issues`, `/coverage`, and
`/report`. The legacy bare project URL remains a read-only alias and canonicalizes to `/issues`.
Programmatic transitions create browser-history entries, filter synchronization updates the
current entry, and finding/run close actions traverse to a valid prior route when one exists so
Back and Forward do not form loops. Opening a finding replaces the queue with one full-width
source-first review surface at every size. A durable Runs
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

Every page inside the authenticated shell takes its layout styles from one ordered bundle,
`analysis-ui/src/shell-styles.css`, imported by the shell. A page must not import those
stylesheets itself: the cascade would then depend on which route was opened first. Layout
changes are tested by opening the route directly, not only by navigating to it.

## Interaction and feedback states

- Primary buttons identify the single recommended action in a region; secondary buttons retain
  the neutral surface treatment, links navigate, and destructive actions use the shared danger
  treatment only when the action is genuinely destructive.
- Loading buttons are disabled and expose `aria-busy`. Settings controls retain explicit labels,
  selected state, keyboard focus, and a minimum touch target at small sizes.
- Inline information, success, warning, and error notices use the shared `Alert` contract. Errors
  are assertive; non-blocking states are polite; a recovery action is placed with the state it
  repairs rather than in an unrelated global banner.
- Short-lived operation feedback uses the shared dismissible notification surface. It is bounded,
  does not cover the primary task at small sizes, and distinguishes loading, success, and failure
  without relying on color alone.
- Route-level loading, empty, denied, and failed states continue to use `JourneyState`; a toast is
  never used as the sole record of a failed operation or unavailable evidence.

## User comfort contract

User comfort is a product requirement, not a decorative mode. The default experience must remain
calm and readable during a long security-review session, while compactness and motion remain
explicit personal choices.

- **Low cognitive load:** each screen has one primary task, one obvious recommended action, and
  progressive disclosure for secondary filters, provenance, and configuration. Repeated identity
  information stays in a stable location instead of moving between cards or banners.
- **Reading comfort:** comfortable density is the default. Body copy keeps a readable measure and
  line height; evidence identifiers use the utility typeface without forcing prose into monospace.
  Light and dark themes preserve hierarchy and contrast rather than merely inverting colors.
- **Physical comfort:** frequent controls remain reachable by keyboard and pointer, mobile targets
  are at least `44px`, focus is always visible, and no essential action depends on precise hover or
  horizontal scrolling.
- **Motion comfort:** animation explains a transition or provenance relationship and never
  continuously competes with evidence. System and in-product reduced-motion preferences remove
  non-essential movement without removing status or meaning.
- **Interruption comfort:** notifications are brief, dismissible, and route-scoped. Errors and
  decisions that need attention remain inline beside the affected task. The interface does not
  stack banners, repeat the same warning, or use success animation as a reward loop.
- **Orientation comfort:** canonical URLs, Back/Forward, Escape, scroll restoration, and focus
  restoration behave predictably. Search, filters, selected revision, and project context survive
  detail inspection instead of making the user reconstruct their working state.
- **Waiting comfort:** local controls acknowledge input immediately, longer work exposes an honest
  loading state, and the UI never implies scanner progress that the backend has not reported.
  Performance budgets cover authenticated boot and first-report opening, not only the public page.
- **Preference safety:** theme, density, motion, and issue-grouping choices stay local to the
  browser and never modify repository policy, evidence, authorization, or another user's view.

Comfort review must include large, medium, and small screens plus keyboard-only and reduced-motion
passes. A screen is not complete when it is technically reachable but tiring, disorienting, or
unnecessarily interruptive in repeated use.

## Evidence-first visual language

- Light mode uses quiet paper and white canvas surfaces. Dark mode uses charcoal tonal steps.
- Mphasis magenta is reserved for authenticated primary actions and current selection, not every
  label. Anonymous GitHub sign-in is deliberately neutral high-contrast ink so the provider action
  remains recognizable while the product mark retains magenta.
- Trust blue identifies source identity and provenance; it does not mean success.
- Trust Lab and Mphasis are presented as separate institutional components, image assets, and
  accessibility nodes with independent optical sizing and a neutral divider. They are an
  attribution group rather than one navigation link, and are never flattened into one white
  sponsor badge; their original proportions and light-theme colors remain intact.
- Instrument Sans carries product and screen headings, Source Sans 3 carries readable interface
  copy, and IBM Plex Mono carries SHAs, paths, rules, run IDs, timestamps, and evidence labels.
- Public entry uses one editorial copy column with intentional open space. The hero contains no
  evidence-chain motif, authorization dossier, sample dashboard, or secondary visual panel. The
  GitHub action remains the sole high-contrast hero action; product detail begins below the fold.
- The lower provenance marquee is the deliberate looping exception: two identical
  `Repository / Target / Revision / Evidence /` groups translate as one seamless linear track,
  pause on hover or an explicit keyboard/touch control, remain clipped within a faded viewport,
  and become one fitted static group without a trailing separator under reduced motion.
- GitHub redirect, verification, and project-opening states keep the same product header,
  typography, institutional footer, and responsive spacing. Their ordered three-step handoff is
  an unboxed evidence rail, not a separate modal or legacy centered-card surface.
- Authenticated route, project, report, findings, Coverage, Exports, integration, and provenance
  handoffs share one responsive journey-state contract. Large and medium screens use an editorial
  copy/rail split; small screens turn the same three steps into a horizontal sequence. Loading,
  empty, and error states preserve the selected context without substituting old evidence. The
  surrounding revision surface carries exact identity; transition copy names the context type
  without repeating private identifiers. These states do not claim backend progress and respect
  both system and in-product reduced motion.
- Local data absence inside an already established screen can remain compact. Any absence that
  replaces a route or primary evidence section must use the journey-state contract with a reason
  and next action where one is actually available.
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

The public visual system also references [Woven by Toyota](https://woven.toyota/en/) for its calm
editorial spacing, pacing, and restrained motion. That reference is inspiration only: this project
does not copy Woven assets or implementation, does not claim affiliation, and adapts all decisions
to the evidence-workbench requirements above. [Google Fonts](https://fonts.google.com/) is recorded
as the upstream typeface catalog for self-hosted Instrument Sans, Source Sans 3, and IBM Plex Mono,
installed through lockfile-pinned `@fontsource` packages under OFL-1.1. These credits are retained in
repository documentation rather than rendered in the public interface, where they could be misread
as product affiliations. Trust Lab and Mphasis are separate institutional contributor attributions,
not design-inspiration claims.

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
