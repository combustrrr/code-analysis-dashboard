# Analysis Dashboard UI

Static React application deployed to GitHub Pages. Workspace controls use the
repository-owned native component layer in `src/ui.tsx`; no general-purpose UI
framework is shipped to browsers.

| Area | Location |
|---|---|
| Application entrypoint | `src/main.tsx` |
| Application shell | `src/AppShell.tsx` |
| Modern route contract | `src/appRoutes.ts` |
| Theme tokens | `src/ui.css` |
| Responsive screen composition | `src/responsive-workspace.css` |
| Native controls and icons | `src/ui.tsx`, `src/icons.tsx` |
| Fixed target selection | `src/Repositories.tsx` |
| Organization onboarding and setup preview | `src/RepositoryOnboarding.tsx` |
| Explicit launch flow | `src/ProjectLauncher.tsx` |
| Integration checks | `src/Integration.tsx` |
| Shared styling | `src/style.css` |
| Build | `npm run build` |
| Browser tests | `npm test` |

The UI contains no report data. It retrieves current manifests/assets through the
Worker and must preserve exact source, target, request, and publication provenance.
The authenticated project list comes from the fixed execution-host registry. Selecting
a configured target only opens its report; the separate launch action is shown only
when the signed-in user is an authorized execution-host collaborator. Organization
onboarding is a separate server-derived inventory: admins can edit default policies,
preview the exact pinned workflow diff, and request a dedicated setup PR. The browser
never receives an installation token and cannot directly admit a repository for scans.

Signed-in users land on Projects and open Findings by default. Overview supports triage,
Run Analysis is available when authorized, Progress preserves the in-flight identity, and
Exports provides downloads. Activity has no route or navigation entry. Each project has canonical
Overview, Findings, Coverage, and Exports URLs; the old bare project URL canonicalizes to
Findings. Browser Back and Forward restore these screens and finding detail without creating
synthetic back-button loops. The persistent evidence rail keeps repository,
immutable revision, scanner coverage, publication time, and run state visible.
Operational detail is consolidated in global Settings. The shell is branded **Code Analysis** with the endorsement
**IIT Bombay Trust Lab × Mphasis**, rendered as two independent image assets and accessibility
nodes with a neutral divider rather than one combined logo, link, or sponsor badge; dark mode is the default and light mode is fully
supported from the shared token source. The product self-hosts Google Fonts' Instrument Sans
for product and screen headings and Source Sans 3 for interface copy. IBM Plex Mono remains reserved
for SHAs, branches, rules, and run identifiers. The public entry is an uncluttered, single-column
authorization hero. It deliberately contains no sample dashboard, evidence diagram, dossier, or
secondary visual panel; open space supports one product statement and one GitHub action.
The lower evidence statement uses two identical provenance groups for a seamless bounded
marquee, with soft edge fades plus hover and keyboard/touch pause controls; reduced-motion users
receive one fitted static group without a trailing separator instead.
Its bounded marquee, viewport-triggered section reveals, and short control feedback do not
delay GitHub authorization and all motion is removed by `prefers-reduced-motion`.
Repository documentation records [Woven by Toyota](https://woven.toyota/en/) as a visual reference
for calm editorial pacing and restrained motion. No Woven assets or implementation are copied and
no affiliation is implied. [Google Fonts](https://fonts.google.com/) is also recorded here as the
upstream typeface catalog for self-hosted Instrument Sans, Source Sans 3, and IBM Plex Mono; their
lockfile-pinned `@fontsource` packages retain OFL-1.1 licence files. These design and type references
intentionally stay out of the public product chrome so users cannot mistake inspiration credit for
product affiliation. Trust Lab and Mphasis remain separately labelled institutional contributors in
the footer.
The transient GitHub authorization handoff follows the same shell: product identity remains in
the header, the exact three-step access sequence is shown as an unboxed provenance rail, and the
separate, non-navigational Trust Lab and Mphasis marks remain in the footer rather than returning to a legacy card.
Authenticated handoffs use `src/JourneyState.tsx` rather than one-off spinners or generic empty
widgets. The shared contract covers full-route lazy loading, project and immutable-report
resolution, tab transitions, findings-page loading, report absence, and Settings diagnostics.
Its three labels describe only the UI/context handoff, while `loading`, `empty`, and `error` remain
semantically distinct. The rail becomes horizontal below 768px and all pulse motion is disabled
for `prefers-reduced-motion` or the workspace reduced-motion preference.
Rejected lazy chunks and retrievable evidence failures terminate in explicit, keyboard-accessible
recovery screens instead of blank routes or permanent spinners.
Buttons, Settings controls, inline alerts, and short-lived notifications share one state language:
loading controls expose `aria-busy`, destructive actions are visually distinct, errors are
assertive, and non-blocking status updates are polite and dismissible. Route-level failures remain
durable `JourneyState` surfaces rather than disappearing notifications.
Large (`>=1280px`), medium (`768-1279px`), and small (`<768px`) profiles use
deliberate compositions from the same evidence payload. Run Analysis is a route screen rather
than a desktop dialog. Finding detail replaces the queue with one full-width source-first
review surface at every profile, without a device-specific API.
The dashboard includes a **Threat Report** view for newly published analyses. It
summarizes severity/category coverage and deterministic catalog guidance, then links
back to Issues for scanner evidence. Reports can be copied as authenticated private
links, downloaded as JSON or Markdown, or exported as a generated PDF. Complete PDF
export ignores review filters; filtered PDF export freezes the active filters. Large PDF
exports are packaged as deterministic volumes in one ZIP. Reports are loaded only from
the current immutable publication contract.

## Local browser fixtures

`npm run build:fixtures` generates a bounded deterministic dataset in ignored
`.test-public/` from the tracked `scripts/generate-test-fixtures.mjs` contract.
Playwright therefore runs reproducibly from a clean checkout without depending on
ignored `public/data/` evidence. The explicit `fixtures` mode copies only that
generated test dataset; `npm run build` and the Pages workflow use
`public-static/`, so no report fixtures enter production `dist/` output. CI runs
both the fixture workspace suite and the authenticated access suite in Chromium.
The functional suites run in CI. The pixel-baseline case is skipped there because
hosted runners do not provide stable font rasterization; run it on a fixed Windows or
Linux host, and track the reproducible CI visual-regression gate in issue #159.
