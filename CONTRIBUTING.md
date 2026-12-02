# Contributing

Thank you for helping improve the Code Analysis Dashboard.

All changes follow the authoritative
[engineering change governance](docs/governance/ENGINEERING-CHANGES.md). It defines the
risk classes, reuse-before-build assessment, documentation map, verification, rollout,
rollback, cross-issue findings, and handover requirements. This file is the concise entry
point; the governance guide controls when the two differ.

## Before opening a change

1. Search existing issues and pull requests.
2. Use an issue form for bugs or feature proposals.
3. For vulnerabilities, follow [SECURITY.md](SECURITY.md) and do not open a
   public issue.
4. Keep changes within this service repository. Changes to an analyzed source
   repository require separate authorization.
5. Search for a native platform capability, existing governed component, or maintained
   third-party solution before proposing custom code. Record the decision and its
   security, license, cost, support, and exit implications in the issue or pull request.
6. Classify the change as low, normal, high, or emergency and use the corresponding
   evidence and approval requirements.

## Development setup

Read [README.md](README.md),
[docs/architecture/SYSTEM_OVERVIEW.md](docs/architecture/SYSTEM_OVERVIEW.md), and
[docs/MIGRATION.md](docs/MIGRATION.md) before changing deployment wiring.

Install the Python and UI dependencies as described in the root README. Do not
commit credentials, scanner output containing detected secret values, generated
build directories, or local environment files.

## Required verification

Run checks relevant to the change. For changes that affect shared scanner or
deployment behavior, run the complete baseline:

```shell
python -m pip install -r .ci/requirements.txt
python -m unittest discover -s scripts/code_analysis -p "test_*.py"
python -m pytest scripts/deployment -v
python -m scripts.code_analysis.audit_workflows
node --test analysis-launcher/worker.test.mjs
cd analysis-ui
npm ci --ignore-scripts
npm run test:unit
npm run build
```

Generate workflows 11 and 12 with
`python -m scripts.code_analysis.generate_source_workflow` whenever their
templates or generation logic changes. Commit generated output with its source.

## Pull requests

- Keep the scope focused and explain the user-visible outcome.
- Link material changes to an issue and identify their risk class.
- Record alternatives considered and why an existing solution was adopted or rejected.
- Include tests and documentation for changed behavior.
- Use the documentation-impact map in the engineering governance guide; name each
  affected authoritative page or explain why no documentation changes are required.
- Preserve exact source, target, run, attempt, and tooling provenance.
- Keep incomplete scanner evidence explicit and retain healthy sibling reports.
- Never give source-executing jobs vendor or publication credentials.
- Complete the pull-request template and disclose known limitations.
- Describe rollout, rollback, live verification, remaining operator work, and material
  findings added to related issues.

By contributing, you confirm that you have the right to submit the contribution
under the repository's applicable terms. The project is proprietary and is not
offered under an open-source license. By submitting a contribution, you grant
the repository owner a perpetual, worldwide, irrevocable, royalty-free,
non-exclusive license to use, reproduce, modify, distribute, sublicense, and
relicense that contribution as part of this project. Copyright in a contribution
is not assigned unless a separate written agreement says otherwise. Submission
does not grant third parties additional rights to reuse the project. See
[LICENSE](LICENSE).
