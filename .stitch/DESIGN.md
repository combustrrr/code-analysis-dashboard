---
name: Code Analysis Evidence Workbench
colors:
  paper: '#F5F6F8'
  canvas: '#FFFFFF'
  canvas-subtle: '#ECEEF2'
  ink: '#17151C'
  ink-muted: '#625E6B'
  rule: '#D8DAE1'
  rule-strong: '#B8BBC5'
  mphasis: '#B13892'
  mphasis-soft: '#F7EAF4'
  trust: '#176783'
  trust-soft: '#E7F2F6'
  critical: '#B4234D'
  high: '#C14F38'
  medium: '#916412'
  low: '#3F66A8'
  success: '#28724D'
  dark-paper: '#0E0F14'
  dark-canvas: '#161820'
  dark-canvas-subtle: '#1E212B'
  dark-ink: '#F5F4F7'
  dark-ink-muted: '#B5B1BD'
  dark-rule: '#303441'
  dark-mphasis: '#E16BC3'
  dark-trust: '#66BEDB'
typography:
  page-title:
    fontFamily: Instrument Sans
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
    letterSpacing: -0.025em
  page-title-mobile:
    fontFamily: Instrument Sans
    fontSize: 26px
    fontWeight: '600'
    lineHeight: 32px
    letterSpacing: -0.02em
  section-title:
    fontFamily: Instrument Sans
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
  body:
    fontFamily: Source Sans 3
    fontSize: 15px
    fontWeight: '400'
    lineHeight: 24px
  body-strong:
    fontFamily: Source Sans 3
    fontSize: 14px
    fontWeight: '650'
    lineHeight: 20px
  utility:
    fontFamily: IBM Plex Mono
    fontSize: 11px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: 0.035em
  evidence:
    fontFamily: IBM Plex Mono
    fontSize: 13px
    fontWeight: '500'
    lineHeight: 20px
rounded:
  control: 0.375rem
  panel: 0.5rem
  status: 0.25rem
spacing:
  unit: 0.25rem
  compact: 0.5rem
  control: 0.75rem
  section: 1.5rem
  page: 2rem
  page-wide: 3rem
---

# 1. Product thesis

This is an enterprise AppSec evidence workbench, not a generic analytics dashboard. Its
primary users are security leads, developers, and auditors deciding whether scanner
evidence is trustworthy, what needs investigation, and which immutable revision the
decision applies to. Every screen has one dominant job and must preserve repository,
branch or pull request, head SHA, publication state, scanner coverage, and incomplete
evidence without turning those facts into decorative KPI cards.

# 2. Visual character

The physical metaphor is an evidence case file on a precision workbench. Use flat paper
and ink, ruled dividers, ledger rows, source-code wells, and restrained status marks.
Avoid card piles, dashboard mosaics, gratuitous gradients, glassmorphism, large ambient
shadows, floating pills, neon cyber decoration, and repeated headings. Containers exist
only when they express grouping, ownership, or an interaction boundary.

The single signature element is the **Evidence Spine**: persistent, narrow project
navigation paired with one canonical Revision Identity surface at the top of the content
canvas. Identity and freshness never appear as invented values in the navigation rail.
Together they replace the stacked global header + project ribbon + tabs pattern. On
desktop the spine is a 248px left rail; on tablet it becomes a 72px icon rail plus the
compact identity surface; on mobile it becomes a 64px bottom navigation with a concise
target header.

The anonymous entry uses one related **Provenance Convergence** illustration: three quiet
revision traces merge into a pinned identity line and a compact `repository / target / SHA`
artifact. It is contained between the Evidence Chain heading and its first ruled row, uses
neutral ink and trust blue rather than action magenta, and disappears as motion when reduced
motion is requested. It is a product-specific diagram, not ambient cyber decoration.

# 3. Color roles

- Light mode is the default: Paper behind a white Canvas, near-black Ink, and crisp Rule
  lines. It should feel calm and subtle, never washed out.
- Mphasis Magenta is reserved for the primary decision or action on an authenticated screen,
  selected navigation, and the Evidence Spine marker. The anonymous GitHub sign-in is the sole
  deliberate exception: it uses neutral high-contrast ink so the GitHub identity action remains
  recognizable while magenta marks the product. Do not use magenta for every chart or heading.
- Trust Blue identifies verified source identity, immutable evidence, links, and
  provenance. It must not be confused with success.
- Severity colors appear only beside actual severity evidence and always include text.
- Dark mode preserves the exact hierarchy with charcoal tonal steps rather than turning
  every region into a separate navy card.

# 4. Typography and density

- Instrument Sans names pages and sections. Use one page title per route and no billboard-scale text.
- Source Sans 3 carries instructions, descriptions, and controls.
- IBM Plex Mono carries SHAs, rules, paths, run IDs, timestamps, scanner names, and compact
  labels. It is semantic evidence material, not decorative techno styling.
- Desktop body density is deliberate and review-oriented. Mobile copy is shortened rather
  than squeezed. Minimum interactive target is 44x44px; primary actions are 48px tall.

# 5. Grid architecture

- Large desktop (>=1280): fixed 248px Evidence Spine; content canvas uses a 12-column grid,
  32px outer padding, 24px gutters, and a maximum readable width of 1440px.
- Middle (768-1279): 72px icon rail, 24px page padding, 8-column grid. Issue detail and run
  analysis are full route screens, never drawers.
- Small (<768): no side rail; one-line target header at the top and four-item bottom nav.
  Use a single content column with 16px margins. Secondary evidence is disclosed inline.
- Never horizontally scroll primary navigation, evidence tables, or action bars. Convert
  tables to labeled rows on small screens.

# 6. Shared component grammar

- **Institutional endorsement:** Trust Lab and Mphasis remain two optically independent marks,
  separated by one quiet rule rather than enclosed in a combined badge. Preserve each source
  asset's aspect ratio; Trust Lab is the compact research mark and Mphasis the wider wordmark.
  Dark mode uses the reviewed screen blend from the deferred UI study, while light mode retains
  the original brand colors.
- **Evidence marquee:** repository, target, revision, and evidence form one continuously moving
  provenance line using two identical groups and soft edge fades. The loop moves linearly, pauses
  on hover or through a visible keyboard/touch control, never changes evidence state, and
  collapses to one fully readable static group without a trailing separator when reduced motion
  is requested.
- **Authorization handoff:** the transient GitHub redirect, verification, and project-opening
  states reuse the public product header and institutional footer. They remain unboxed and show
  one ordered provenance rail rather than falling back to a centered modal-style card.
- **Journey states:** every full-route or section handoff uses the same unboxed three-step rail,
  plain-language title, and evidence-safe explanation. Loading, empty, unavailable, and failed
  are visually and semantically distinct; labels describe UI handoff only and never manufacture
  scanner or publication progress. Compact in-component absence may remain local, but a route or
  primary section must never collapse to a spinner, generic diamond, or unexplained blank canvas.
- **Evidence Spine:** brand lockup, Projects, Findings, Coverage, Exports, then Run
  analysis and Settings separated below. The selected item uses a 3px magenta edge and a
  quiet tinted surface. The adjacent Revision Identity surface is the only canonical
  repository, target, publication, and freshness summary.
- **Screen Header:** one eyebrow naming the task, one page title, one sentence of context,
  and at most one primary plus one secondary action. No duplicate project title.
- **Evidence Ledger:** full-width rows separated by 1px rules. Columns align across rows.
  Selected rows use a trust-blue source edge, not a floating card shadow.
- **Status Marks:** rectangular 4px-radius tags with icon and explicit text. No dot-only
  status. Unknown, unavailable, partial, failed, and complete remain distinct.
- **Code Well:** dark read-only source surface in both themes with line numbers, an exact
  highlighted line, file path, immutable link, and scanner/rule provenance.
- **Decision Bar:** sticky only when needed. It presents the next decision and its exact
  effect. It never covers evidence or duplicates actions elsewhere.
- **Charts:** used only when comparison is faster than reading a ledger. Flat bars and
  direct labels; no donuts when one number and a sentence are clearer.

# 7. Individual screen contracts

1. **Projects:** repository register with owner, default target, latest verified scan,
   coverage state, and one clear Open workspace action. Onboarding is a distinct action.
2. **Findings:** the default project screen and daily decision brief. Lead with high and
   critical observations, incomplete scanner evidence, then the filterable evidence ledger.
   Large screens use list + inspector; middle and
   small screens navigate to the dedicated Issue Detail route.
3. **Issue Detail:** source location and code first, followed by why it was reported,
   observations, related evidence, and remediation context. Keep provenance visible.
4. **Coverage:** four exclusive scanner buckets as structured sections with counts and
   reasons. The screen answers what ran, what can be unlocked, what is inapplicable, and
   what is roadmap.
5. **Exports:** export center grouped by review purpose, format, immutable identity, and
   completeness. Avoid duplicating finding content.
6. **Runs:** a deferred active, failed, and recent run ledger. Do not ship this route until
   a server-side list contract exists; browser session state is not durable run history.
7. **Run Detail:** replaces the generic Progress label for a known request. Show request and run
   identity, phase, isolated scanner lanes, and the previously published report.
8. **Run Analysis:** one route-level three-step flow: target, scanner coverage, confirm.
   Show the immutable identity before dispatch. Fast analysis is a concise alternative.
9. **Add Repository:** a resumable route for installation, repository selection, consent,
   exact workflow diff, setup pull request, and admission. It replaces the oversized modal.
10. **Admitted Repository:** installation/repository-scoped status, exact target selection,
   launch entry, activity for known requests, report availability, and a separate danger zone.
11. **Project Settings:** admission, repository scope, scanner credentials, integrations,
   provenance, retention, revocation, and deletion. Destructive actions are isolated.
12. **Installation Policy:** mandatory scanner policy and organization onboarding defaults.
   Non-admins receive an explicit read-only view.
13. **Connections:** project pipeline health and provenance diagnostics. Personal appearance
   preferences belong in the account menu, not a project-administration page.

The previous Overview route may remain as a compatibility redirect during migration, but
must not duplicate Findings. Reports may remain as a compatibility label until Exports is
available in routing and documentation.

# 8. Responsive and accessibility rules

- Every screen must be designed at 1440x1024 and 390x844; the 1024px middle behavior must
  be described in the generated source even when only two artboards are shown.
- Preserve keyboard order, visible focus, semantic labels, error recovery, reduced motion,
  and WCAG AA contrast in both themes.
- Authenticated-product motion is limited to one 150-200ms route/content crossfade and local
  disclosure motion. The public entry may use a non-looping path draw and once-per-section reveal
  to explain the evidence model, provided authorization remains immediately actionable and the
  entire sequence is removed for reduced-motion users. Evidence values, status changes, and charts
  never animate in a way that delays reading.

# 9. Content rules

Use real product language and representative evidence from the current fixtures:
`combustrrr/Agentic-Kibana`, revision `2c38720d0b68`, 25 findings, 7 high-severity,
coverage `2 of 4`, report `Partial`, and scanner names such as OSV-Scanner, Semgrep,
CodeQL, Bandit, and Ruff. Findings are observations, not confirmed defects. Never invent
risk scores, confidence claims, exploitability, or completed evidence.

# 10. Contract truthfulness

Stitch screens are layout studies, not product specifications. Production UI must not claim
that evidence is verified, signed, cancellable, complete, or published unless an inspected
backend contract provides that exact state and action. Do not invent per-file scan progress,
spend audit identifiers, merged SARIF, or export digests. Keep findings and retained scanner
observations as separate counts. Pre-authentication screens expose no repository names, SHAs,
finding totals, or organization data. Credentials are displayed only as configured/revoked
state and verification time; never show key prefixes, suffixes, or last-four characters.

Until a durable run-list contract exists, mobile navigation prioritizes Findings, Coverage,
Exports, and More. Projects, repository switching, new-run dispatch, preferences, and settings
live in More. A future Runs destination may replace More only after the server contract ships.

# 11. Design principles

- **KISS:** every route has one decision or job; screen states remain states, not new pages.
- **YAGNI:** do not implement Runs history, cancellation, role management, compliance controls,
  or connector setup before a truthful backend contract exists.
- **DRY:** repository and immutable evidence identity have one canonical component; no duplicate
  target picker, revision ribbon, heading, or status summary.
- **Single responsibility:** authentication, daily evidence triage, scanner coverage, exports,
  run dispatch, known-run monitoring, onboarding, admission lifecycle, and policy are separate
  responsibilities only where their ownership or risk boundary differs.
- **Interface segregation:** viewers never see mutation controls; launcher, admin, and installer
  actions appear only when server-derived capabilities allow them.
- **High cohesion and loose coupling:** reusable identity, status, target, confirmation, and
  permission-aware controls consume typed contracts instead of reconstructing state in screens.
