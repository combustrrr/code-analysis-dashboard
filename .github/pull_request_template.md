Follow the authoritative
[`docs/governance/ENGINEERING-CHANGES.md`](https://github.com/combustrrr/code-analysis-dashboard/blob/main/docs/governance/ENGINEERING-CHANGES.md).
This template captures evidence for this change; it does not redefine the policy.

## Outcome

Describe the user-visible or operational outcome.

Linked issue or incident:

Risk class: <!-- Low / Normal / High / Emergency -->

## Solution decision

Record the existing/native and custom options considered and why this choice was made.
Include applicable security, data, permission, maintenance, license, cost/quota,
portability, and replacement implications.

## Changes

-

## Verification evidence

List exact commands, results, required checks, and any intentionally inapplicable test.
For deployment-affecting work, add merged-SHA live frontend, backend, and/or tooling
evidence; a build or merge alone is not live verification.

```text

```

## Pluggable AI review gate

Follow the exact-head evidence routes in the authoritative engineering-change policy.
Select and document at least one route; external-provider unavailability is a state, not
an approval.

- [ ] Exact-head external AI review completed
- [ ] `ext-governed-ai-reviewer` completed against this PR diff
- [ ] Structured Local Adversarial Review posted below

Reviewed head SHA:

Selected route and evidence URL/run:

External reviewer availability or limitation:

### Local Adversarial Review (complete only when selected)

- [ ] Fail-closed behavior and partial/unavailable states reviewed
- [ ] Secret, credential, and source-execution boundaries reviewed
- [ ] Untrusted input validation, bounds, and path/identity checks reviewed
- [ ] Edge cases, concurrency, retries, stale state, and rollback reviewed
- [ ] Regression tests cover the changed behavior and failure paths

Findings and dispositions (or `No findings`):

## Security and provenance impact

Describe changed boundaries and the evidence that the repository's security,
credential-isolation, source-authorization, provenance, and incomplete-evidence contracts
remain satisfied. State `No impact` only when none of those contracts changed.

## Documentation, rollout, and handover

Affected authoritative documents (or reason none changed):

Rollout order, rollback trigger, and previous known-good state:

Live verification or reason it is not applicable:

Known limitations, remaining operator actions, and owner:

Related issues updated with material findings (or none):
