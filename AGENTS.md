# Code Analysis Dashboard contributor instructions

This repository owns the external code-analysis service. Read
docs/architecture/SYSTEM_OVERVIEW.md, README.md, and docs/MIGRATION.md before changing
deployment wiring.

Follow `docs/governance/ENGINEERING-CHANGES.md` for every repository change. Classify
risk, reuse a suitable existing solution before building custom code, update the mapped
authoritative documentation, retain verification and rollback evidence, and comment
material findings on related issues.

- Record material operational changes in the relevant `docs/current/` or `docs/operations/` guide.
- Do not copy product backend/webui runtime files here. Check out the configured
  source at its immutable SHA in isolated scanner jobs.
- Preserve exact source, target, workflow run, attempt, and tooling provenance.
- Never expose credentials or detected secret values in public reports or logs.
- Source-executing jobs must not have vendor or publication credentials.
- Keep incomplete scanner evidence explicit; preserve healthy sibling reports.
- Generate workflows 11 and 12 using generate_source_workflow.py.
- Run service tests, workflow audit, launcher tests, and relevant UI checks.
- Verify cutover prerequisites before retiring the active analysis host.
- Changes to the upstream/source repository require separate authorization.
