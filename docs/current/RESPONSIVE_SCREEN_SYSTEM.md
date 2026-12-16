# Responsive screen system

Status: **Current UI contract**

Owner: analysis UI maintainers

The authenticated application uses one evidence contract and three deliberate screen
compositions. Responsive behavior changes presentation density, not repository identity,
authorization, scan selection, report semantics, or the assets requested from the Worker.

## Screen profiles

| Profile | Width | Composition |
|---|---:|---|
| Large canvas | `1280px` and wider | Persistent evidence rail, wide command strip, 12-column evidence map, and simultaneous primary/supporting analysis. |
| Medium workspace | `768px` to `1279px` | Compact shell, three-column evidence rail, two-column evidence map, and full route context without desktop-only identity chrome. |
| Small task screen | Below `768px` | One task per route, a four-destination horizontal tab bar, compact two-column identity facts, progressive evidence disclosure, and full-width actions. |

The small Overview initially mounts the review objective, severity distribution, highest
priority findings, and investigation plan. Scanner, category, overlap, rule, and directory
distributions mount only after **Explore full evidence map** is selected. This disclosure
does not fetch findings pages or a device-specific payload; it reveals data already present
in the bounded `project-overview-v1` response.

Run Analysis and mobile/medium Issue Detail are dedicated route screens. They are not
desktop modal windows stretched to fit a smaller viewport. Remaining security-sensitive
dialogs, such as per-scanner credential setup, retain modal focus containment because they
are short, interruptive operations rather than navigable workspaces.

## Evidence-first visual language

- The revision rail is the persistent signature element: repository, published revision,
  repository head, coverage, publication date, report state, and freshness remain explicit.
- Dark mode uses a restrained charcoal/navy canvas with Mphasis magenta for product actions,
  cyan for trusted evidence links, and amber only for attention states.
- Light mode uses quiet white and pale-gray surfaces with the same semantic magenta, cyan,
  and amber roles. It does not invert into a saturated marketing palette.
- Sora is reserved for headings, Manrope for interface copy, and IBM Plex Mono for immutable
  identifiers and source evidence.
- Flat borders and spacing communicate grouping; shadows and decorative cards are not used
  as substitutes for information hierarchy.

## Backend boundary

All profiles use the same device-independent API and immutable report assets. Overview
loads the manifest and compact `project-overview-v1`; Issues, Coverage, and Reports retain
their existing bounded route-specific loading. The browser never asks the Worker for a
"mobile report" or a "desktop report," which prevents cache fragmentation and evidence
drift between devices.

## Accessibility and verification

- Navigation remains semantic tabs and fits one row at the supported `390px` viewport.
- Route screens preserve URL-backed state, browser navigation, Escape/back behavior, visible
  focus, 44px small-screen actions, and reduced-motion preferences.
- Source code remains inert React text with contained horizontal overflow.
- Playwright verifies `1440px`, `1024px`, and `390px` composition, no document overflow,
  progressive disclosure without extra evidence requests, dedicated Run/Issue routes, and
  axe coverage.
- Lighthouse route budgets remain the performance gate. Historical measurements are kept in
  [the route audit](LIGHTHOUSE_ROUTE_AUDIT.md); deployment performance must be measured again
  after the reviewed change is live.

This change does not alter a service boundary, trust boundary, numbered architecture flow,
or data path. The architecture Mermaid and generated figures therefore require no update.
