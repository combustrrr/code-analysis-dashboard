# Analysis Configuration

Machine-readable contracts for profiles, channels, scanner extensions, report
publication, and generated workflow inputs.

| Contract | File |
|---|---|
| Service profile | `service.json` |
| Current required channels | `required-channels.json` |
| Scanner catalog | `proposal-tool-catalog.json` |
| Repository recognition rules | `repo-profile-rules.json` |
| Scanner and agent attribution catalog | `tool-attributions.json` |
| Reviewed SPDX identifier allowlist | `spdx-license-ids.json` |
| Scheduled maintenance SLO and outcome policy | `maintenance-policy.json` |
| Extension contract | `scanner-extension.example.json` |
| Repository profile example | `repository-profile.example.json` |
| Portable profile example | `portable-profile.example.json` |
| File ownership/layout | `service-layout.json` |

Change configuration together with its consumers and tests. Do not store credentials
or detected secret values in this directory.

Every proposal and deployed channel records `license_spdx`, `upstream_url`, and
`attribution_notice`. Regenerate the portfolio audit after catalog changes with
`python -m scripts.code_analysis.portfolio_audit`; CI uses `--check` to reject stale
attribution or gap-audit artifacts.

Each of the 158 proposal rows also records `engine_type`, `setup_mode`,
`target_domain`, `project_scope`, and the exact `project_scope_targets` for
language- or stack-specific tools. Allowed values are declared once in the catalog's
`proposal-tool-categorization-v1` schema and validated by the audit generator.
