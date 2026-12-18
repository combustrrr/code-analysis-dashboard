---
title: Scanner and repository integrations
description: Connect another scanner or repository to the static analysis dashboard.
---

> Historical implementation/reference material. For the deployed architecture, read the
> [system overview](SYSTEM_OVERVIEW.md). Superseded hosting and activation instructions
> below are not current rollout instructions.

# Scanner and repository integrations

The service uses this pattern for each repository instance:

```text
Source repository branch / PR / commit
  -> trusted observer Actions workflow
  -> built-in scanners + registered adapters
  -> exact-revision evidence -> canonical observations and findings
  -> current report Release assets -> one static dashboard
```

The historical source for this archived pattern was `ARYDESTROYER/Kavach-AgenticSOC`.
The active external source is now `combustrrr/Agentic-Kibana`; upstream re-onboarding is
deferred under issue #194. Repository identity and application commands are
configuration; source repositories remain read-only.
New scanner channels appear in Issues, Scanners, overview counts and provenance
through the existing report contract. No frontend scanner-specific component is needed.

For customer-run commercial or internal tools, prefer the current
[External SARIF contract](EXTERNAL_SARIF_AND_VENDOR_CONNECTORS.md) instead of adding a
source adapter. It keeps vendor credentials outside platform jobs and accepts only the
strict identity-bound SARIF evidence package. The adapter instructions below remain for
platform-owned, reviewed execution lanes.

The connected dashboard profile also runs two credentialless runtime UI channels at
the selected immutable revision. `ext-axe-accessibility` executes the reviewed
Playwright/axe WCAG 2.1 AA browser gate. `ext-lighthouse-ui` executes the reviewed
production Lighthouse performance, accessibility, LCP, and CLS budgets. These
channels report deterministic policy evidence; they do not treat a configured job
or a successful build as proof that the UI checks passed.

## Add a scanner

1. Implement a Python adapter under `scripts/code_analysis/adapters/` in the trusted
   observer repository. It receives `--request` and `--output`; source adapters also
   receive `--source`, pointing at an exact checked-out commit. The examples
   `example_json.py` and `example_sarif.py` illustrate ingestion of existing exports;
   they are not enabled scanners and do not install or execute a vendor product.
2. Add an entry to `scanner_extensions` in `config/code-analysis/service.json`:

   ```json
   {
     "channel": "ext-my-scanner",
     "name": "My scanner",
     "class": "security",
     "mode": "source",
     "adapter": "scripts/code_analysis/adapters/my_scanner.py",
     "timeout_minutes": 15,
     "evidence_source": "DETERMINISTIC",
     "sensitive": false
   }
   ```

3. Generate the workflow and validate it:

   ```shell
   python -m scripts.code_analysis.generate_source_workflow
   python -m unittest scripts.code_analysis.test_extensions scripts.code_analysis.test_hosted scripts.code_analysis.test_service
   python scripts/code_analysis/audit_workflows.py
   ```

4. Commit the adapter, configuration and generated workflow together to the observer's
   default branch. Deploy the matching service configuration and reporting scripts to
   the dashboard repository. Run one exact revision and inspect retained evidence.

An extension registration enables its producer automatically. Extensions are separate
from the built-in `enabled_scanners` list. An intentional exception uses a nonempty
`deferred_reason` on the registration; it stays visible. Credential failures are
`NOT_AVAILABLE` or `OPERATIONAL_FAILURE`, never silent deferrals.

Supported classes: `code`, `security`, `dependencies`, `infrastructure`, `reliability`.
Use `AI_ADVISORY` for AI review evidence; it remains separate from deterministic findings.
Extension IDs begin with `ext-`; scanner names and IDs cannot collide with built-ins.

## Adapter execution and result contract

The adapter owns installing pinned scanner dependencies, invoking its CLI or reading
its API, pagination, native output conversion and vendor-specific revision checks.
The runner executes the trusted adapter with Python isolated mode. Use explicit paths
and subprocess argument arrays. Do not import adapter code or configuration from the
source checkout. Keep scanner-generated files outside the source scan tree.

The request JSON contains `target` (including repository, source SHA, PR/base context)
and `producer_run_id`. The adapter writes this neutral result to `--output`:

```json
{
  "source_repository": "owner/project",
  "source_sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "status": "COMPLETED",
  "reason": "",
  "findings": [
    {
      "rule_id": "RULE-1",
      "message": "Explain the reported issue",
      "severity": "HIGH",
      "file": "src/example.rs",
      "start_line": 12,
      "native_result_id": "native-123",
      "tool_version": "1.2.3"
    }
  ]
}
```

The runner wraps this in `channel-evidence-v1`, adding channel, target and producer
identity, and uploads `<channel>.channel-evidence` from that workflow run. Aggregation
requires exactly one envelope and verifies its identities before canonicalization.
The exact-attempt artifact collector and immutable tooling checks also apply.
Malformed or mixed-revision envelopes become `INVALID_EVIDENCE`; no findings from
that envelope are accepted. Valid channels can still publish in a partial report.

`COMPLETED` with an empty findings array is a measured zero. `POLICY_FINDINGS` requires
a reason and represents completed policy analysis. `OPERATIONAL_FAILURE`,
`NOT_AVAILABLE` and `NOT_APPLICABLE` require a reason and an empty findings array;
their counts remain unavailable. A scanner finding must have a relative file path,
nonnegative line number, rule, message and supported severity. Repository-wide checks
without code locations should return an execution/status reason rather than invent a file.

Adapter stdout/stderr are not published. Put concise, sanitized operational explanations
in the result. Never include access tokens or secret values in the output envelope,
including rule IDs, native IDs, paths or explanations. `sensitive: true` additionally
withholds finding messages/identifiers and source previews in public reports. Raw
Actions artifacts still require adapter-side redaction before upload.

## Vendor API channels

Use `mode: "vendor"` and a `secrets` mapping such as:

```json
{
  "channel": "ext-vendor-review",
  "name": "Vendor review",
  "class": "security",
  "mode": "vendor",
  "adapter": "scripts/code_analysis/adapters/vendor_review.py",
  "timeout_minutes": 15,
  "evidence_source": "AI_ADVISORY",
  "secrets": { "VENDOR_TOKEN": "VENDOR_ACCESS_TOKEN" }
}
```

Create the named Actions secret in the observer repository. Vendor jobs checkout
trusted tooling only; they receive no source checkout. They must never execute source
scripts or install source dependencies. Source-mode registrations reject secrets.
Neither job type receives publishing permissions.

An API adapter must verify the vendor's actual analyzed SHA and, for PR-specific
evidence, the requested PR/base/head context. Do not copy the requested SHA onto an
unverified "latest" API response. Use `NOT_AVAILABLE` when exact-revision evidence or
vendor entitlement is unavailable. External scanner workflow evidence can be pulled
by an adapter when its native producer run, attempt and SHA are verified and the
origin is retained in the finding's native identifier. Polling/notifications for the
external service belong in its adapter; the browser never handles credentials.

## Configure another source repository

Create a separate observer and public dashboard repository for the new instance.
Copy and edit `config/code-analysis/repository-profile.example.json` for its project
roots, dependency manifests, test commands, API startup and fuzzing targets. The
example reflects the current Python/TypeScript application; review every field.

```shell
python -m scripts.code_analysis.configure_instance --source team/application --analysis-host team/application-analysis --publishing-repository team/application-dashboard --preferred-branch main --profile my-profile.json --output new-service.json
```

The command writes a new file exclusively and does not overwrite the active instance.
In the new observer, install that file as `config/code-analysis/service.json`, configure
vendor project identifiers/secrets, review built-in scanner applicability and explicit
deferrals, add any language-specific adapters, and regenerate workflow 11. Existing
built-in producers primarily cover the current Python/TypeScript profile; other
languages require appropriate scanner commands/adapters and fixture validation.

Copy the UI, strict v6 reporting scripts, and service configuration into the new
dashboard repository. The coordinated bundle writes the current
`.github/workflows/pages.yml`; enable Pages deployment through Actions and configure
its Worker origin and execution repository. Reports remain in scan-qualified R2
objects and are never copied into the Pages artifact.

Validate a branch and a PR end to end before declaring the new instance operational.
Check producer identity, failed/zero-result channels, source links, secret redaction,
partial reports and publication recovery. Registrations do not prove scanners work;
every active applicable scanner still needs usable live evidence.

## Portable onboarding for another GitHub repository

Use `config/code-analysis/portable-profile.example.json` for a source that does not
share this application's Python/TypeScript layout. It requires no `backend`, `webui`,
Python requirements file, or JavaScript package. The portable workflow enables the
repository-wide Semgrep, Gitleaks, Trivy, Checkov, repository-posture, Scorecard, and
PR CodeRabbit producers. CodeRabbit still requires actual matching PR review evidence;
repository permissions and vendor availability remain visible in results.

Other built-in channels remain `NOT_AVAILABLE` with a profile-configuration reason,
not silently deferred or declared successful. Add tested scanner extensions for the
repository's language/build/API/vendor checks. The portable profile is a reusable
baseline, not a claim of complete language coverage. The original profile remains
compatible but contains project-specific commands; copying it is not generic support.

## Isolated vendor jobs

Portable launches invoke `reusable-vendor.yml` before source report assembly. The
vendor jobs receive only the exact target checkout and configured GitHub Environment
secrets; source scanner jobs receive none of these values and vendor jobs receive
no R2/publication credentials. Configure a scoped organization `SONAR_TOKEN` for
project creation/analysis and a Sonar user personal access token as
`SONAR_API_TOKEN` for bounded native issue reads. The user represented by
`SONAR_API_TOKEN` must have Browse permission on the trusted project; an organization
analysis token is not a substitute and Sonar returns HTTP 403. For a missing trusted
project key, the workflow creates that project as public before its first scan. It
never changes the visibility of an existing project; a non-public existing key fails
explicitly.
Missing secrets produce
explicit `NOT_CONFIGURED` evidence. Snyk is currently `NOT_AVAILABLE` under the
fail-closed security quarantine tracked in
[issue #291](https://github.com/combustrrr/code-analysis-dashboard/issues/291), so its job cannot receive the
token or publish fresh SARIF until a patched stable CLI clears the quarantine. When
available after that reviewed clearance, configure `SNYK_TOKEN`; Snyk SARIF and Sonar
native issue exports are uploaded as run-scoped
artifacts and included by normal report assembly.

From the analysis-host template checkout, generate coordinated overlays:

```shell
python -m scripts.code_analysis.configure_instance --source team/project --analysis-host team/project-analysis --publishing-repository team/project-dashboard --preferred-branch main --profile config/code-analysis/portable-profile.example.json --bundle-directory new-instance --launch-endpoint https://project-launcher.example.workers.dev --dashboard-url https://team.github.io/project-dashboard/ --app-client-id YOUR_APP_CLIENT_ID --worker-name project-launcher
```

The destination must not exist. This generates:

- `analysis/`: service configuration and discovery/exact-source workflows for a new
  analysis-host repository created from this template.
- `dashboard/`: the matching service configuration and Pages workflow for a copy of
  the standalone UI/reporting service.
- `launcher/wrangler.jsonc`: matching source/host/website identities and App client ID;
  install this beside the copied `worker.mjs` in `analysis-launcher/`.

Register a dedicated GitHub App with `scripts/deployment/register_github_app.py --app-name` and the new
callback/website URLs. Apply the overlays to the corresponding new repositories,
configure the App permissions and Worker secrets, and configure the publisher's
existing repository-scoped access to its analysis host. Deploy the Worker, enable
Pages, then use **Connections** to verify routing. No credentials are copied by the
onboarding command, and the current instance is not switched or cleared.

This is one configured source per reusable instance, not an unrestricted URL box or
a multi-tenant service. Public GitHub sources are the current default. Private sources
require explicit cross-repository checkout/API access and private report hosting;
do not publish their findings to a public Pages instance. Other Git providers need
an adapter for discovery, identity, source links, and authentication.

Tests cover unrelated Rust, Java, JavaScript-only, and documentation-only trees,
workflow isolation, unchanged original workflow generation, configuration agreement,
and prevention of accidental overwrite. A new instance still needs a live branch/PR
acceptance run before its scanner coverage can be called operational.

## Scanner access constraints

For adding independent channels and maintaining pinned scanner versions, see
[Scanner maintenance](../operations/SCANNER-MAINTENANCE.md).

Provider authentication does not guarantee that every branch, feature, or result is
available. Entitlement, quota, and repository permissions remain explicit channel
statuses and must never be translated to zero findings.

The vendor-only `12-scanner-diagnostics.yml` workflow accepts the same exact-source
inputs and retains diagnostic evidence without publishing a target report. A successful
job conclusion is not scanner-completion evidence; inspect the channel status and native
result contract. Required manifest failures remain explicit.

Upstream security controls require upstream-authorized credentials. Credentials scoped
only to a fork cannot establish upstream posture. PR-only scanners require a real,
selected pull request; branch analysis does not manufacture review evidence.

## Pluggable AI review boundary

The authoritative [engineering-change policy](../governance/ENGINEERING-CHANGES.md)
defines a provider-independent, exact-head Pluggable AI Review Gate. Codex and other
hosted reviewers may satisfy that gate when available. Quota or provider availability is
not a release dependency because the repository-owned governed reviewer and structured
Local Adversarial Review are approved fallback routes. A material head change requires
fresh evidence from the selected route.

Codex receives the pull-request diff, repository context, applicable root `AGENTS.md`
review routing, comments, and check state through the installed connector. No OpenAI API
key is stored in the repository, and no source-executing workflow receives a Codex,
publication, or deployment credential. External-review findings are advisory evidence: they
do not replace deterministic checks, protected merge controls, maintainer approval, or
canonical scanner publication. Disable automatic review in Codex settings and restrict
or uninstall the connector to roll back the integration.

## CodeRabbit evidence boundary

The collector accepts only the selected PR's exact same-repository base and head
identity; fork PRs are rejected. Reviews and comments use a ten-page bound, and
partial or unavailable reads retain an explicit reason rather than being treated as
zero findings. Evidence and status retain the collector revision plus workflow
run/attempt provenance. The public execution repository's refresh workflow uses its
scoped GitHub Actions token; CodeRabbit OSS review itself requires no paid token.
Cross-repository aggregation can use the optional read-only
`CODERABBIT_GITHUB_TOKEN` GitHub API contract. Source-executing jobs receive no
CodeRabbit or publication credential. Missing cross-repository access produces
`UNAVAILABLE` evidence status.
