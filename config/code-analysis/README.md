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
