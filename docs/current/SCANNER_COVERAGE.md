# Scanner coverage contract

Fast analysis selects every approved-default scanner that is enabled, supported by
the trusted project profile, allowed by the resolved scanner policy, and applicable
to the selected target. CodeRabbit, the governed AI reviewer, and repository
secret-protection posture are explicit opt-in lanes. CodeRabbit additionally requires
an open pull request; secret-protection posture uses a separately provisioned read-only
security credential that is never granted to a source-executing job.

Repository branch pushes run ordinary CI and, when scanner-owned surfaces change,
credentialless scanner compatibility. Those checks provide fast commit feedback; they
are not a replacement for an admitted immutable-SHA dashboard analysis and must not be
reported as execution of the full scanner catalog. SonarQube Cloud automatic analysis
covers pull requests and `main`, while CodeRabbit remains limited to open pull requests.

Fast analysis remembers only the user's last revision selection. It recomputes
the complete approved-default channel set at launch time, so an older request that
used fewer scanners cannot suppress a scanner that is now ready by default. Configure
analysis displays every available scanner and starts with approved defaults selected;
users may explicitly add opt-in lanes or narrow the selection after reviewing the list.

## Three-layer scanner policy

Every launcher preview resolves scanner state in a fixed order: immutable
`repo_profile.json` applicability, optional root `.code-analysis.yml` overrides, then
non-overridable organization/platform guardrails. Repository disables require an audit
reason and can carry an ISO date. Once that date is past, the suppression fails open and
the scanner returns to its profile-detected state. Repository force-enables are for
non-standard layouts; they cannot activate a scanner held by security quarantine,
private-repository `usage_tier`, AI policy, or credential-boundary controls.

Organization-mandatory channels appear with an **Org locked** badge and cannot be
deselected in the launcher or omitted from the server request. Coverage reports retain
the policy source digest, evaluation date, decision, reason, expiry, and reviewed options
inside `analysis-plan-v1`. Supported options are data-only `paths`, `exclude_paths`, and
`severity_threshold`; commands and arbitrary flags are rejected.

The Configure analysis catalog is the union of enabled and explicitly deferred project
channels. Deferred, unavailable, setup-required, and contextually not-applicable entries
remain visible with their reason but cannot be selected. The four browser/frontend lanes
(`ext-axe-accessibility`, `ext-frontend-build`, `ext-frontend-tests`, and
`ext-lighthouse-ui`) are registered launch channels, not hidden implementation details.

The catalog provides two layers. The common baseline runs for every
immutable revision. Every extension whose required capabilities are proved by the
immutable source tree is also selected when it is an approved default; capability detection covers language, package
manager, workflows, containers, IaC, API descriptions, UI, and agent/MCP surfaces.
Repository names never affect selection. A user may narrow one configured run, but a
previously narrowed run never changes the defaults of a later run.

Trusted project profiles may declare bounded, repository-relative
`capability_excluded_path_prefixes`. These prefixes are applied before manifest batching
and capability detection by admission, operator, and immutable-checkout profilers. They
are intended for repository-owned scanner fixtures that deliberately imitate unrelated
languages or artifacts; they are not inferred from familiar directory names and never
apply globally to customer repositories. `repo_profile.json` records the excluded-file
count as a limitation. Removing a prefix restores those paths to applicability on the
next immutable revision.

The dashboard repository's root `.code-analysis.yml` disables its duplicate
`ext-basedpyright`, `pytype`, and `type-coverage` lanes with audit reasons. Core Pyright,
mypy, TypeScript, ESLint, and every security scanner remain active. Optional CodeRabbit,
governed-AI, and secret-protection posture lanes remain selectable but are not automatic
baseline defaults; an explicitly selected lane that cannot execute or observe its controls stays
unavailable or partial rather than being reported as complete.

The optional External SARIF channel is evidence-driven rather than auto-selected. It is
absent when customer CI supplied no identity-bound envelope, so it cannot make ordinary
reports incomplete. When present, Coverage lists the exact driver versions and separates
customer execution from platform scanners. Declarative managed connectors must use the
strict `vendor-connector-v1` contract: exact repo-profile capabilities, immutable runtime
pin, reviewed HTTPS egress host, SARIF output, `commercial_or_byok`, and one connector-
specific non-exportable vault slot. Connector documents contain no shell or command field.

The candidate tooling catalog contains 129 governed channels. Credential Digger and Whispers add
universal, redacted secret-pattern coverage. Staticcheck, gosec, and govulncheck are
selected only when `repo_profile.json` proves `language:go`; Clippy and cargo-audit are
selected only for `language:rust`. The five language-specific scanners remain visibly
not applicable, with an exact missing-capability reason, for other repositories.
PHPStan and Psalm are selected for `language:php`; composer-audit additionally requires
an exact `composer.lock` capability. RuboCop is selected for `language:ruby`, while
bundler-audit additionally requires `Gemfile.lock`. cppcheck is selected for
`language:c-cpp`.

Four catalogued channels currently fail closed for upstream dependency security:
Checkov 3.4.15 (`ecdsa` has no patched release and its resolved Soup Sieve line remains
below high-severity fixes), Semgrep 1.189.0 (`mcp==1.29.0`, below 1.30.0), and njsscan
1.0.2 (`semgrep==1.172.0`, retaining critical PyJWT and high MCP constraints), plus Snyk
CLI 1.1309.1 (bundled `semver==7.5.2`, below 7.8.6). They stay
visible as `NOT_AVAILABLE` with the catalogued reason, are excluded from onboarding and
launch defaults, and cannot execute through canonical requests. Schemathesis 4.36.3 is
not quarantined: its patched lock and version-4 CLI contract are active for applicable
OpenAPI targets. Issue #291 tracks removal of each quarantine after a compatible upstream
release; no forced transitive override is treated as a remediation.

Wave A3 selects Agentic Radar for a proved agent-workflow surface; ansible-lint and
cfn-nag for Ansible and CloudFormation artifacts; kubeaudit, kubent, and Kubescape for
Kubernetes manifests; Terrascan for IaC; and ModelScan for recognized model files.
Dockle, cosign verify, and slsa-verifier require bounded `.code-analysis` descriptors
whose image targets are immutable digests and whose provenance targets remain inside
the checkout. Repositories without the exact capability receive a deterministic
not-applicable reason. Until protected promotion advances the deployed catalog identity,
these eleven candidate channels are reported as Partially Wired rather than operational.
CSP Evaluator reviews policies
in HTML meta elements. ktlint and Detekt review Kotlin sources with independent
rules alongside PMD. ScanCode Toolkit inventories
file-level licenses and package manifests alongside Syft. Pa11y runs HTML_CodeSniffer
alongside axe on the reviewed frontend preview. PMD checks Java and Kotlin. Grype matches source SBOM
components against its public advisory database. Standalone tfsec checks
Terraform security policies alongside Trivy, Checkov, and KICS. TFLint runs its bundled
language rules for detected Terraform modules. Syft inventories declared
source dependencies. Frizbee inventories mutable
GitHub Actions and Docker action references alongside the workflow security checks.
KICS runs its bundled policies
against staged infrastructure files alongside Checkov and Trivy. Pytype checks Python types
alongside Pyright, basedpyright, and mypy on hosted Linux with Python 3.10–3.12.
The mypy source producer checks repository Python and tests. The scanner benchmark
executes its own standalone fixture projects separately so their duplicate module
names do not prevent mypy from checking application code.
Vacuum checks OpenAPI and Swagger
documents alongside Spectral. Poutine checks GitHub Actions
workflow configuration alongside actionlint and the existing workflow security checks.
Tach and Import Linter check
declared Python import boundaries. Each uses the revision's own policy.
Talisman, git-secrets, and Nosey Parker check
the selected Git revision alongside Gitleaks, detect-secrets, and Secretlint.
git-secrets runs the built-in AWS patterns. Nosey Parker applies its own bundled
rules in the hosted Linux workflow. Both retain locations without matched values.
npm audit checks npm lockfiles
against the public registry alongside OSV and Trivy. Snyk remains visible as
`NOT_AVAILABLE` while its issue #291 security quarantine is active. KubeLinter,
kube-score, Polaris, and Conftest check local Kubernetes YAML alongside Checkov and Trivy.
Conftest checks privileged containers and host IPC or PID access with reviewed Rego rules.
Pluto adds Kubernetes API
deprecation and removal checks. Vale checks repeated words in
Markdown with the built-in repetition rule. Lychee finds broken local links
in Markdown and HTML. EditorConfig Checker
validates formatting when an EditorConfig policy is present. Checkmake statically lints
Makefiles. dotenv-linter checks dotenv templates. Nu Html Checker validates
local HTML documents alongside HTMLHint and html-validate. Gitlint checks the commit
message of the selected revision. Taplo lints TOML syntax and
duplicate keys without schema downloads. Dependency-cruiser provides an
independent check for JavaScript and TypeScript dependency cycles, alongside Madge.
Type-coverage reports TypeScript identifiers without concrete types. The catalog also
includes the independently
pinned `eslint-plugin-security` and `eslint-plugin-no-unsanitized` rule packs inside
the existing ESLint producer; their native rule IDs remain distinct. The
`eslint-plugin-jsx-a11y` channel runs the plugin's recommended rules in an isolated
ESLint 9 installation for JSX and TSX. Redundant engines are
intentional: independent agreement and disagreement are useful corroboration evidence,
so an adapter does not need a unique canonical finding to remain valuable. Promotion
updates the catalog digest and every project's membership atomically through the
protected tooling-rollout PR. Until that protected promotion lands, the production
project registry truthfully remains on its previously adopted catalog identity.
The full supplied portfolio is a single 158-entry ledger in
`proposal-tool-catalog.json`; no second roadmap or agent-only list is authoritative.
There is no ambiguous queued state. Each entry is active, activation-planned,
capability-gated, setup-required, or an aggregator/discovery source whose bundled
engines are reconciled individually. These states describe current operational truth;
they do not permit silently selecting a smaller portfolio. Every compatible entry must
progress to a producer/applicability path. License, pin, sandbox, evidence, and measured
evaluation requirements control how it runs, not whether it belongs to the portfolio.

Every request and report retains the catalog version/digest, admitted source-capability
identity, execution-time capability evidence, requested channels, native sanitized
artifacts, and explicit not-applicable reasons. Cached evidence is reusable only when
source, tooling, workflow, profile, catalog, and capability identities all match.

The portfolio adapters are evaluated by
`python -m scripts.code_analysis.scanner_benchmark --install --output <path>` against
versioned seeded and held-out corpora under `tests/scanner_benchmark/`. Promotion
requires complete seeded recall, zero held-out findings, identical repeat findings,
and no credentials. The harness also records duration, child CPU, peak RSS, native and
normalized artifact sizes, license, network policy, and cost. See
[the measured evaluation](SCANNER_EVALUATION.md).

The benchmark records a fixture execution failure against its scanner and continues
with the remaining scanners. It retains the evaluation artifact and fails promotion
when any required evaluation is incomplete.

The `ext-github-security-advisories` lane inventories published repository
security advisories through GitHub's public, read-only REST endpoint. It uses no
credential, checks out only trusted dashboard tooling, and is enabled for all
registered public projects. API or rate-limit failures remain visible as
operational failure evidence rather than being converted to a successful scan.
Extension provenance is bound to the checked-out trusted tooling revision, not
to the caller workflow commit that may contain a later promotion-only change.

The `ext-governed-ai-reviewer` lane is a distinct `AI_ADVISORY` channel. It runs in an
isolated vendor-mode job, sends only DLP-inspected `agent-context-v1` through the Worker
broker, reserves and settles a hard budget, and publishes strict `ai-finding-v1` rows.
Its findings never count as deterministic corroboration. Production external provider
mode is disabled by default; unavailable credentials, pricing, provider access, or budget
remain explicit channel states. See the [governed AI reviewer contract](GOVERNED_AI_REVIEWER.md).

Scanner findings are reconciled against the current revision before remediation.
Generated canaries and deliberate negative fixtures remain detectable rather than
being "fixed" out of the test suite. Vendor workflow values derived from a target
envelope are passed through environment variables instead of interpolated into
shell source, scanner-produced XML is parsed with pinned `defusedxml`, and the UI
lint toolchain is declared and pinned so TypeScript findings are reproducible.
