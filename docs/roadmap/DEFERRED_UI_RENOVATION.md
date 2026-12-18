# Deferred UI renovation

Status: **Re-entered under issue #274**

Last reviewed: 2026-12-02

Owner: service maintainers

## Decision and re-entry

The renovation was deferred while security, evidence integrity, and bounded loading were
stabilized. Issue #274 now provides the dedicated implementation and acceptance record.
The first slice is intentionally limited to authenticated Projects/workspace screen
composition and does not mix scanner, credential, or control-plane behavior into the UI
change.

The checked-in UI and the contracts indexed in [current implementation](../current/README.md)
remain authoritative. Design experiments, local source edits, and regenerated screenshots
are not deployed behavior and must not be cited as acceptance evidence.

## Approved scope

- large, medium, and small authenticated-screen composition;
- a subtle Mphasis-aligned light palette and restrained dark palette;
- route-level Run Analysis and Issue Detail screens;
- progressive mobile evidence and filter disclosure;
- a single privacy-safe public authorization screen; and
- Windows/browser, accessibility, Lighthouse, and responsive regression evidence.

Authentication, authorization, report provenance, scanner semantics, source-write
boundaries, and release controls are not visual-renovation scope. A future design change
must not weaken or silently redefine those contracts.

## Re-entry gates

The implementation may ship only through the dedicated issue and pull request after it:

1. preserve the current route, authentication, focus, error, and reduced-motion contracts;
2. pass unit, clean-checkout browser, authenticated browser, mobile, accessibility,
   production build, and landing-budget checks;
3. review every changed screenshot at supported desktop, laptop, tablet, mobile, light,
   and dark variants;
4. keep evidence text source-backed and avoid decorative product-health claims;
5. merge independently from scanner, credential, deployment, and release changes; and
6. verify the deployed Pages artifact separately from CI before updating current-state docs.

Until all gates and post-merge Pages verification pass, local screenshots and fixture
previews remain implementation evidence rather than production status.
