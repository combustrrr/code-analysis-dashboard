# Deferred UI renovation

Status: **Proposed** (deferred)

Last reviewed: 2026-12-02

Owner: service maintainers

## Decision

A broader landing-page and application-shell visual renovation is not required for the
current operational, scanner, release-governance, or evidence-integrity work. It is
deferred so security and service correctness can be completed without mixing a large
snapshot and styling change into unrelated delivery.

The checked-in UI and the contracts indexed in [current implementation](../current/README.md)
remain authoritative. Design experiments, local source edits, and regenerated screenshots
are not deployed behavior and must not be cited as acceptance evidence.

## Deferred scope

- landing-page hierarchy, visual language, and institutional presentation;
- consolidation of landing and theme CSS;
- appearance-control and icon refinements;
- responsive spacing and application-shell polish; and
- browser screenshot-baseline updates that are caused only by the visual renovation.

Authentication, authorization, report provenance, scanner semantics, source-write
boundaries, and release controls are not visual-renovation scope. A future design change
must not weaken or silently redefine those contracts.

## Re-entry gates

Resume only through a dedicated issue and pull request after rebasing the proposal onto
current `main`. The change must:

1. preserve the current route, authentication, focus, error, and reduced-motion contracts;
2. pass unit, clean-checkout browser, authenticated browser, mobile, accessibility,
   production build, and landing-budget checks;
3. review every changed screenshot at supported desktop, laptop, tablet, mobile, light,
   and dark variants;
4. keep evidence text source-backed and avoid decorative product-health claims;
5. merge independently from scanner, credential, deployment, and release changes; and
6. verify the deployed Pages artifact separately from CI before updating current-state docs.

Until all gates pass, the renovation remains a proposal rather than product status.
