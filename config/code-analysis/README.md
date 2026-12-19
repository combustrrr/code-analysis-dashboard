# Analysis Configuration

Machine-readable contracts for profiles, channels, scanner extensions, report
publication, and generated workflow inputs.

| Contract | File |
|---|---|
| Service profile | `service.json` |
| Current required channels | `required-channels.json` |
| Scanner catalog | `proposal-tool-catalog.json` |
| Repository recognition rules | `repo-profile-rules.json` |
| Strict repository scanner policy | `repo-policy-v1.schema.json` and `repo-policy-v1.example.yml` |
| Scanner and agent attribution catalog | `tool-attributions.json` |
| Strict AI finding output | `ai-finding-v1.schema.json` |
| Canonical finding evidence state | `finding-evidence-state-v1.schema.json` |
| Strict pre-egress agent context | `agent-context-v1.schema.json` |
| Reviewed SPDX identifier allowlist | `spdx-license-ids.json` |
| Scheduled maintenance SLO and outcome policy | `maintenance-policy.json` |
| Extension contract | `scanner-extension.example.json` |
| Repository profile example | `repository-profile.example.json` |
| Portable profile example | `portable-profile.example.json` |
| File ownership/layout | `service-layout.json` |

Change configuration together with its consumers and tests. Do not store credentials
or detected secret values in this directory.

The optional root `.code-analysis.yml` uses `repo-policy-v1`. Scanner disables require
a bounded audit reason and may expire; an expired suppression fails open to the
profile-detected state. Force-enables can restore a catalog scanner for a non-standard
layout but cannot bypass security quarantine, private-repository usage-tier policy,
credential isolation, or organization-locked baselines. `scanner_options` accepts only
reviewed path/exclusion patterns and severity thresholds. It never accepts commands,
shell flags, environment variables, or executable hooks. The resolved policy, source
digest, evaluation date, decisions, and options are retained inside the immutable
`analysis-plan-v1` report metadata.

`ai-finding-v1` is the only accepted contract for future provider-generated findings.
`agent-context-v1` is an exact allowlist, not a generic prompt envelope. Both contracts
fail closed on unknown fields. See [AI evidence and egress](../../docs/architecture/AI_EVIDENCE_AND_EGRESS.md).

`finding-evidence-state-v1` is the strict lifecycle contract for canonical scanner
observations. New rows begin as `observed`, never `confirmed`. The contract preserves
source classification, gate candidacy, immutable auditable state transitions, and a
separate `current_support` projection for reconciled scanner evidence. Historical rows
without this metadata are rendered `incomplete` and cannot satisfy enforcement. Malformed
current metadata fails closed, and authorized review transitions retain a digest-bound
reference to the applicable `triage-registry.json` decision. Projection additionally
requires the exact current `source_sha` and review `scope`; confirmation and accepted
risk require recorded `impact`. Older decisions remain context instead of being
misrepresented as current exact-source evidence.

Every proposal and deployed channel records `license_spdx`, `upstream_url`, and
`attribution_notice`. Regenerate the portfolio audit after catalog changes with
`python -m scripts.code_analysis.portfolio_audit`; CI uses `--check` to reject stale
attribution or gap-audit artifacts.

Each of the 158 proposal rows also records `engine_type`, `setup_mode`,
`target_domain`, `project_scope`, and the exact `project_scope_targets` for
language- or stack-specific tools. Allowed values are declared once in the catalog's
`proposal-tool-categorization-v1` schema and validated by the audit generator.
The same schema requires `usage_tier` to be one of `free_oss`, `copyleft`,
`public_oss_only`, or `commercial_or_byok`. This operational label complements and
never replaces the exact SPDX expression or upstream attribution. Wave A1 release,
module, Rust-channel, wheel, and container identities are centralized in
`wave-a1-pins.json`. Wave A2 PHARs, gem closures, advisory database revision, and
cppcheck source archive are centralized with exact SHA-256 identities in
`wave-a2-pins.json`. Wave A3 wheel, gem, and native-release identities are centralized
in `wave-a3-pins.json`; the Python dependency closure is separately hash locked in
`wave-a3-python-requirements.txt`.
