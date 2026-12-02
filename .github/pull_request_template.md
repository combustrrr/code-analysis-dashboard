## Outcome

Describe the user-visible or operational outcome.

Linked issue or incident:

Risk class: <!-- Low / Normal / High / Emergency -->

## Solution decision

Describe the native platform capability, existing repository component, maintained
third-party solution, and/or custom implementation considered. Explain the choice,
including security, permissions/data, maintenance, license, cost/quota, portability, and
replacement implications that apply.

## Changes

-

## Verification

- [ ] Relevant service tests pass.
- [ ] Workflow audit and launcher tests pass when applicable.
- [ ] Relevant UI tests and production build pass when applicable.
- [ ] Workflows 11 and 12 were regenerated when their source changed.

List exact commands and results:

```text

```

For deployment-affecting work, link the merged-SHA and live frontend/backend/tooling
verification. A build or merge alone is not live evidence.

## Security and provenance

- [ ] Exact source, target, workflow run, attempt, and tooling provenance remain intact.
- [ ] No credential or detected secret value is exposed.
- [ ] Source-executing jobs have no vendor or publication credentials.
- [ ] Incomplete scanner evidence remains explicit and healthy sibling reports are preserved.
- [ ] Changes to analyzed source repositories have separate authorization or are not included.

## Documentation and rollout

- [ ] I used the documentation-impact map in `docs/governance/ENGINEERING-CHANGES.md`.
- [ ] Every affected authoritative document and index is updated, or the explanation below establishes why none changed.
- [ ] Deployment/cutover order, rollback trigger, and previous known-good state are described when applicable.
- [ ] Material findings or dependencies were added to related issues, or there were none.
- [ ] Remaining operator actions, limitations, owners, and handover steps are explicit.

Changed documentation (or reason none is required):

Rollout, rollback, live verification, known limitations, and handover notes:
