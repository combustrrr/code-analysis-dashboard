# ADR-0012: Resolve scanner policy in three fail-closed layers

Status: **Accepted**

Date: 2026-12-15

## Context

Repository profiling can miss scanners in non-standard monorepos, while repository
owners also need auditable temporary suppressions. Those choices must not weaken an
organization baseline, enable a quarantined runtime, violate a tool's private-repository
usage tier, or introduce source-controlled shell execution.

## Decision

Resolve scanner routing in this order:

1. deterministic `repo_profile.json` catalog applicability;
2. strict root `.code-analysis.yml` repository overrides; then
3. non-overridable organization and platform guardrails.

The Worker parses YAML with the maintained, lockfile-pinned `yaml` package and validates
an exact `repo-policy-v1` allowlist. Disabled scanners require a reason and may carry a
date-only expiry. Expired suppressions fail open to the detected scanner state. Options
are data-only path patterns and severity thresholds, never argv, commands, environment,
or executable hooks.

The complete resolution, raw policy digest, evaluation date, organization-policy
revision, and per-scanner decisions live inside the SHA-256-bound `analysis-plan-v1`.
Organization policy stores `mandatory_scanner_channels` separately from ordinary
default-enabled channels so a default is not accidentally promoted into a hard lock.
Preview and launch recompute the plan. Source identity validation then compares the
checked-out policy bytes to the admitted digest before any scanner executes. Reports and
the Coverage UI retain the same decisions.

## Consequences

- Repository owners can document exceptions and non-standard layouts without gaining a
  route around platform security controls.
- A policy edit, expiry-date transition, organization-policy change, catalog change, or
  source revision invalidates a stale preview.
- Policy parsing adds one small runtime dependency and therefore requires a lockfile,
  dependency review, and Worker bundling tests.
- Rolling back removes the resolver from preview/launch while leaving older immutable
  reports readable because policy metadata is additive inside their analysis plan.

## Rejected alternatives

- Arbitrary scanner flags or commands: they cross the credentialless source-execution
  boundary and make validation tool-specific and unsafe.
- Repository policy after organization policy: a repository could weaken a mandatory
  baseline.
- Undigested database-only overrides: reports could not prove which policy was applied.
- A custom YAML parser: maintained parsing behavior already exists and is safer to audit.
