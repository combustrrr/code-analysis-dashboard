# Repository guidance

Follow the authoritative engineering-change procedure in
[`docs/governance/ENGINEERING-CHANGES.md`](docs/governance/ENGINEERING-CHANGES.md).
This file is only a provider-neutral routing surface for automated contributors and
reviewers; it does not define a second change process.

## Code Review Rules

### Identity and evidence

- Flag changes that can report success without preserving the exact repository, branch,
  pull request, head SHA, workflow run/attempt, tooling/profile identity, and explicit
  incomplete-evidence state required by the authoritative procedure.

### Credential isolation

- Flag source-executing jobs that receive vendor, publication, deployment, or unrelated
  repository credentials, or changes that authorize an upstream/source mutation without
  a separate explicit approval.

### Verification claims

- Flag merge, deployment, or operational-success claims that are not backed by the
  exact-head required checks and the live frontend/backend/tooling evidence applicable to
  the changed surface. Deterministic checks and maintainer approval remain authoritative.
