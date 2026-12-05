# Portfolio Gap Audit

Catalog version: `2026.12.37`

- Tools: 205
- Implemented: 104
- Partially Wired: 0
- Pending: 101

| Tool | Kind | Channel | Implementation | Operational state | Gap |
| --- | --- | --- | --- | --- | --- |
| Aider | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Use read-only diff/review mode, BYOK isolation, and exact prompt/model evidence. |
| CAI | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Require explicit authorization, sandboxing, BYOK isolation, and sanitized proof evidence. |
| claude-code-action | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Pin action and isolate provider credentials from all source-executing steps. |
| claude-code-security-review | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Pin a reviewed action revision and isolate the provider key from any source-executing step. |
| Cline headless | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Verify headless support and prohibit source execution outside a disposable sandbox. |
| CodeRabbit | `ai_agent` | `coderabbit-ai-advisory` | **Implemented** | `ACTIVE` | None |
| Continue CLI | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Verify supported headless mode and isolate provider credentials. |
| EnIGMA | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Verify security-task fit and enforce the same sandbox boundary as SWE-agent. |
| Flounder | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Requires a no-credential sandbox and explicit authorization boundary. |
| garak | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Requires a bounded authorized endpoint, model-cost budget, and probabilistic evidence contract. |
| Gemini CLI | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Define headless read-only review mode, BYOK controls, model identity, and bounded token cost. |
| GitHub Copilot CLI | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Verify non-interactive read-only mode and repository entitlement. |
| GitHub Copilot code review | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Enable repository review and retain exact-head advisory evidence. |
| Kodus | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Verify license, deployment mode, BYOK isolation, and exact-head review export. |
| Open Code Review | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Requires model governance, repeatability, cost, and private-source controls. |
| OpenAI Codex CLI | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Define read-only headless review, model identity, prompt hash, and cost bounds. |
| OpenHands | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Run only in a no-credential disposable sandbox with bounded model and execution budgets. |
| promptfoo | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Pin prompts/providers and run bounded red-team cases against an authorized endpoint. |
| promptmap | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Require explicit endpoint authorization, bounded prompts, and cost limits. |
| PyRIT | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Require an authorized endpoint, model-cost budget, and probabilistic evidence contract. |
| Qodo PR-Agent | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Define BYOK isolation, exact model and prompt identity, cost bounds, and prompt-injection controls. |
| Qwen Code | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Define read-only headless review, provider isolation, and bounded cost. |
| RepoAudit | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Verify upstream identity, license, model controls, and evidence schema. |
| Shannon | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Requires license review, explicit authorization, BYOK isolation, and offensive-execution containment. |
| Strix | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Requires explicit authorization, a no-credential sandbox, loopback-only egress, and proof-of-concept sanitization. |
| SWE-agent | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Use a no-write/no-network review harness or an isolated disposable sandbox. |
| Vigil | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Verify maintenance/license and isolate model/provider credentials. |
| VulnAgent | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Requires offline corpus validation and probabilistic-evidence separation. |
| xvulnhuntr | `ai_agent` | `none` | **Pending** | `SETUP_REQUIRED` | Verify upstream, model controls, and non-executing review boundary. |
| CrewAI | `ai_orchestrator` | `none` | **Pending** | `SETUP_REQUIRED` | Benchmark a telemetry-disabled Flow against Goose with fixed prompts, schemas, budgets, and no source-execution tools. |
| Goose | `ai_orchestrator` | `none` | **Pending** | `SETUP_REQUIRED` | Benchmark a headless recipe with BYOK isolation, fixed model identity, and read-only finding access. |
| LangGraph | `ai_orchestrator` | `none` | **Pending** | `SETUP_REQUIRED` | Build deterministic state transitions around probabilistic reviewers with no source-execution tools. |
| PydanticAI | `ai_orchestrator` | `none` | **Pending** | `SETUP_REQUIRED` | Build a schema-validated read-only review harness with fixed prompts/models and budgets. |
| smolagents | `ai_orchestrator` | `none` | **Pending** | `SETUP_REQUIRED` | Disable code-execution tools and benchmark read-only orchestration. |
| actionlint | `deterministic_scanner` | `ext-actionlint` | **Implemented** | `ACTIVE` | None |
| Agentic Radar | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Add deterministic agent-workflow capability evidence and benchmark CrewAI, LangGraph, and MCP fixtures. |
| ansible-lint | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run offline against discovered playbooks with pinned rules. |
| Atheris | `deterministic_scanner` | `atheris` | **Implemented** | `ACTIVE` | None |
| auditjs | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Verify maintenance status, pinning, and advisory-source behavior. |
| axe WCAG browser audit | `deterministic_scanner` | `ext-axe-accessibility` | **Implemented** | `ACTIVE` | None |
| Bandit | `deterministic_scanner` | `bandit` | **Implemented** | `ACTIVE` | None |
| basedpyright | `deterministic_scanner` | `ext-basedpyright` | **Implemented** | `ACTIVE` | None |
| Biome | `deterministic_scanner` | `ext-biome` | **Implemented** | `ACTIVE` | None |
| Brakeman | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for Rails applications after license and JSON contract review. |
| bundler-audit | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for Gemfile.lock with ruby-advisory-db provenance. |
| cargo-audit | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for Cargo.lock with RustSec database provenance. |
| cargo-fuzz | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run only for reviewed Rust fuzz targets with bounded corpus and crash retention. |
| cdxgen | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Pin plugins and retain an independent CycloneDX inventory. |
| cfn-lint | `deterministic_scanner` | `ext-cfn-lint` | **Implemented** | `ACTIVE` | None |
| cfn-nag | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run independently of cfn-lint for CloudFormation security rules. |
| checkmake | `deterministic_scanner` | `ext-checkmake` | **Implemented** | `ACTIVE` | None |
| Checkov | `deterministic_scanner` | `checkov` | **Implemented** | `ACTIVE` | None |
| Clippy | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for Rust sources with pinned toolchain. |
| ClusterFuzzLite | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run when a reviewed native or JVM fuzz target exists and retain corpus/crash provenance. |
| Codacy | `deterministic_scanner` | `none` | **Pending** | `SETUP_REQUIRED` | Install/configure provider and retain exact-head export separately from local engines. |
| CodeQL | `deterministic_scanner` | `codeql` | **Implemented** | `ACTIVE` | None |
| composer audit | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for composer.lock with advisory-source status. |
| Conftest | `deterministic_scanner` | `ext-conftest` | **Implemented** | `ACTIVE` | None |
| cosign verify | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run keyless verification whenever a shipping image or signed blob is present. |
| Coverage.py | `deterministic_scanner` | `coverage` | **Implemented** | `ACTIVE` | None |
| cppcheck | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for C/C++ sources with compile database when available. |
| Credential Digger | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Use local deterministic rules without remote model credentials and retain redacted findings. |
| CrossHair | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Run bounded symbolic analysis against reviewed targets with time and path limits. |
| CSP Evaluator | `deterministic_scanner` | `ext-csp-evaluator` | **Implemented** | `ACTIVE` | None |
| DeepSource | `deterministic_scanner` | `none` | **Pending** | `SETUP_REQUIRED` | Install/configure provider and retain exact-head export, plan, and quota status. |
| depcheck | `deterministic_scanner` | `ext-depcheck` | **Implemented** | `ACTIVE` | None |
| dependency-cruiser | `deterministic_scanner` | `ext-dependency-cruiser` | **Implemented** | `ACTIVE` | None |
| deps.dev API | `deterministic_scanner` | `none` | **Pending** | `SETUP_REQUIRED` | Add bounded read-only API enrichment with cache, quota, and explicit unavailability evidence. |
| deptry | `deterministic_scanner` | `ext-deptry` | **Implemented** | `ACTIVE` | None |
| detect-secrets | `deterministic_scanner` | `ext-detect-secrets` | **Implemented** | `ACTIVE` | None |
| detekt | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for Kotlin sources with SARIF and exact ruleset evidence. |
| Dlint | `deterministic_scanner` | `ext-dlint` | **Implemented** | `ACTIVE` | None |
| Dockle | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run against exact shipping-image digest beside Trivy. |
| Dodgy | `deterministic_scanner` | `ext-dodgy` | **Implemented** | `ACTIVE` | None |
| dotenv-linter | `deterministic_scanner` | `ext-dotenv-linter` | **Implemented** | `ACTIVE` | None |
| editorconfig-checker | `deterministic_scanner` | `ext-editorconfig-checker` | **Implemented** | `ACTIVE` | None |
| ESLint | `deterministic_scanner` | `eslint` | **Implemented** | `ACTIVE` | None |
| eslint-plugin-jsx-a11y | `deterministic_scanner` | `ext-eslint-jsx-a11y` | **Implemented** | `ACTIVE` | None |
| eslint-plugin-no-unsanitized | `deterministic_scanner` | `eslint` | **Implemented** | `ACTIVE` | None |
| eslint-plugin-security | `deterministic_scanner` | `eslint` | **Implemented** | `ACTIVE` | None |
| FawltyDeps | `deterministic_scanner` | `ext-fawltydeps` | **Implemented** | `ACTIVE` | None |
| Fickling | `deterministic_scanner` | `ext-fickling` | **Implemented** | `ACTIVE` | None |
| Find Security Bugs | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run as a distinct SpotBugs plugin channel for JVM security findings. |
| flake8-bugbear | `deterministic_scanner` | `ext-flake8-bugbear` | **Implemented** | `ACTIVE` | None |
| Flawfinder | `deterministic_scanner` | `ext-flawfinder` | **Implemented** | `ACTIVE` | None |
| FOSSA | `deterministic_scanner` | `none` | **Pending** | `SETUP_REQUIRED` | Configure provider token and retain license/SCA export with plan limits. |
| Frizbee | `deterministic_scanner` | `ext-frizbee` | **Implemented** | `ACTIVE` | None |
| Frontend production build | `deterministic_scanner` | `ext-frontend-build` | **Implemented** | `ACTIVE` | None |
| Frontend test suite | `deterministic_scanner` | `ext-frontend-tests` | **Implemented** | `ACTIVE` | None |
| ggshield | `deterministic_scanner` | `none` | **Pending** | `SETUP_REQUIRED` | Separate credentialless local coverage from optional provider-backed verification and quota status. |
| Giskard | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run when a supported model artifact or authorized endpoint exists. |
| git-secrets | `deterministic_scanner` | `ext-git-secrets` | **Implemented** | `ACTIVE` | None |
| GitHub Security Advisories | `deterministic_scanner` | `ext-github-security-advisories` | **Implemented** | `ACTIVE` | None |
| Gitleaks | `deterministic_scanner` | `gitleaks` | **Implemented** | `ACTIVE` | None |
| gitlint | `deterministic_scanner` | `ext-gitlint` | **Implemented** | `ACTIVE` | None |
| gosec | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for Go sources with pinned SARIF output. |
| govulncheck | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for Go modules with vulnerability database status retained. |
| Grype | `deterministic_scanner` | `ext-grype` | **Implemented** | `ACTIVE` | None |
| GuardDog | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Build benign and malicious package corpora and retain its fail-closed package sandbox. |
| Hadolint | `deterministic_scanner` | `hadolint` | **Implemented** | `ACTIVE` | None |
| html-validate | `deterministic_scanner` | `ext-html-validate` | **Implemented** | `ACTIVE` | None |
| HTMLHint | `deterministic_scanner` | `ext-htmlhint` | **Implemented** | `ACTIVE` | None |
| Hypothesis | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Expose a governed property-test producer rather than treating the library alone as a finding channel. |
| import-linter | `deterministic_scanner` | `ext-import-linter` | **Implemented** | `ACTIVE` | None |
| Infer | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Require isolated build capture and supported toolchain evidence. |
| Interrogate | `deterministic_scanner` | `ext-interrogate` | **Implemented** | `ACTIVE` | None |
| is-website-vulnerable | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Restrict to the authorized loopback preview and retain Lighthouse-independent client vulnerability evidence. |
| Jazzer | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run only for reviewed JVM fuzz targets. |
| jscpd | `deterministic_scanner` | `ext-jscpd` | **Implemented** | `ACTIVE` | None |
| KICS | `deterministic_scanner` | `ext-kics` | **Implemented** | `ACTIVE` | None |
| Knip | `deterministic_scanner` | `ext-knip` | **Implemented** | `ACTIVE` | None |
| ktlint | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run lint-only for Kotlin sources without formatting mutations. |
| kube-linter | `deterministic_scanner` | `ext-kube-linter` | **Implemented** | `ACTIVE` | None |
| kube-score | `deterministic_scanner` | `ext-kube-score` | **Implemented** | `ACTIVE` | None |
| kubeaudit | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run manifest mode only and normalize audit results. |
| kubent | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Use file mode only and record target Kubernetes version. |
| Kubescape | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Use framework scans against local manifests and pin controls. |
| Legitify | `deterministic_scanner` | `none` | **Pending** | `SETUP_REQUIRED` | Add read-only GitHub App or fine-grained token isolation and organization/repository posture fixtures. |
| libFuzzer | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run only for reviewed native fuzz targets. |
| Lighthouse UI budgets | `deterministic_scanner` | `ext-lighthouse-ui` | **Implemented** | `ACTIVE` | None |
| Lizard | `deterministic_scanner` | `ext-lizard` | **Implemented** | `ACTIVE` | None |
| lockfile-lint | `deterministic_scanner` | `ext-lockfile-lint` | **Implemented** | `ACTIVE` | None |
| Lychee | `deterministic_scanner` | `ext-lychee` | **Implemented** | `ACTIVE` | None |
| Madge | `deterministic_scanner` | `ext-madge` | **Implemented** | `ACTIVE` | None |
| markdownlint-cli2 | `deterministic_scanner` | `ext-markdownlint` | **Implemented** | `ACTIVE` | None |
| MCP-Scan | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Complete license, execution, and prompt-injection evidence review. |
| ModelAudit | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Verify current upstream identity and add hostile-model fixtures without deserialization. |
| ModelScan | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Add a non-executing hostile-model corpus and artifact-size bounds. |
| Mozilla HTTP Observatory | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Use local scanner mode against the authorized preview without public submission. |
| mutmut | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Add bounded mutation selection and retain surviving-mutant evidence. |
| mypy | `deterministic_scanner` | `ext-mypy` | **Implemented** | `ACTIVE` | None |
| Nikto | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Restrict target, plugins, requests, and duration to the authorized loopback preview. |
| njsscan | `deterministic_scanner` | `owasp-js` | **Implemented** | `ACTIVE` | None |
| Nosey Parker | `deterministic_scanner` | `ext-nosey-parker` | **Implemented** | `ACTIVE` | None |
| npm audit | `deterministic_scanner` | `ext-npm-audit` | **Implemented** | `ACTIVE` | None |
| Nu Html Checker | `deterministic_scanner` | `ext-nu-html-checker` | **Implemented** | `ACTIVE` | None |
| Nuclei | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Pin both engine and reviewed template digest and prohibit public-target scanning. |
| octoscan | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Review maintained release pins and benchmark workflow-injection data-flow findings. |
| OpenSSF Scorecard | `deterministic_scanner` | `openssf-scorecard` | **Implemented** | `ACTIVE` | None |
| OSV-Scanner | `deterministic_scanner` | `osv` | **Implemented** | `ACTIVE` | None |
| OWASP Dependency-Check | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Review NVD data cost, cache size, and JVM runtime. |
| OWASP ZAP | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Add a bounded loopback-only preview harness and passive-scan corpus. |
| Oxlint | `deterministic_scanner` | `ext-oxlint` | **Implemented** | `ACTIVE` | None |
| Pa11y | `deterministic_scanner` | `ext-pa11y` | **Implemented** | `ACTIVE` | None |
| Packj | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Pin package-analysis data sources and add benign/malicious package fixtures. |
| PHPStan | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for PHP sources with reviewed analysis level. |
| picklescan | `deterministic_scanner` | `ext-picklescan` | **Implemented** | `ACTIVE` | None |
| pip-audit | `deterministic_scanner` | `ext-pip-audit` | **Implemented** | `ACTIVE` | None |
| pip-licenses | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Resolve project dependencies in an isolated environment so results cannot describe the scanner runner itself. |
| Pluto | `deterministic_scanner` | `ext-pluto` | **Implemented** | `ACTIVE` | None |
| PMD | `deterministic_scanner` | `ext-pmd` | **Implemented** | `ACTIVE` | None |
| Polaris | `deterministic_scanner` | `ext-polaris` | **Implemented** | `ACTIVE` | None |
| poutine | `deterministic_scanner` | `ext-poutine` | **Implemented** | `ACTIVE` | None |
| Psalm | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for PHP sources independently of PHPStan. |
| Pylint | `deterministic_scanner` | `ext-pylint` | **Implemented** | `ACTIVE` | None |
| Pyre | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Pin binary and add hermetic type-check configuration. |
| Pyright | `deterministic_scanner` | `pyright` | **Implemented** | `ACTIVE` | None |
| Pysa | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Add reviewed taint models and keep Pysa evidence distinct from Pyre type diagnostics. |
| pytype | `deterministic_scanner` | `ext-pytype` | **Implemented** | `ACTIVE` | None |
| Radon | `deterministic_scanner` | `radon` | **Implemented** | `ACTIVE` | None |
| Repository Security Posture | `deterministic_scanner` | `github-secret-protection-posture` | **Implemented** | `ACTIVE` | None |
| RESTler | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Compile and fuzz only the authorized loopback API under strict request/time bounds. |
| Retire.js | `deterministic_scanner` | `ext-retirejs` | **Implemented** | `ACTIVE` | None |
| RuboCop | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for Ruby sources with reviewed configuration. |
| Ruff | `deterministic_scanner` | `ruff` | **Implemented** | `ACTIVE` | None |
| Safety CLI | `deterministic_scanner` | `none` | **Pending** | `SETUP_REQUIRED` | Separate credentialless client behavior from provider-backed database access and quota. |
| SBOM Policy | `deterministic_scanner` | `sbom-license-provenance` | **Implemented** | `ACTIVE` | None |
| ScanCode Toolkit | `deterministic_scanner` | `ext-scancode` | **Implemented** | `ACTIVE` | None |
| Schemathesis | `deterministic_scanner` | `schemathesis` | **Implemented** | `ACTIVE` | None |
| secretlint | `deterministic_scanner` | `ext-secretlint` | **Implemented** | `ACTIVE` | None |
| Semgrep | `deterministic_scanner` | `semgrep` | **Implemented** | `ACTIVE` | None |
| ShellCheck | `deterministic_scanner` | `ext-shellcheck` | **Implemented** | `ACTIVE` | None |
| Shipping Image Trivy | `deterministic_scanner` | `shipping-image-cves` | **Implemented** | `ACTIVE` | None |
| size-limit | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Require reviewed bundle targets and retain measured size/budget evidence. |
| slsa-verifier | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run whenever a source or binary artifact includes SLSA provenance. |
| Snyk | `deterministic_scanner` | `snyk` | **Implemented** | `ACTIVE` | None |
| Socket.dev | `deterministic_scanner` | `none` | **Pending** | `SETUP_REQUIRED` | Configure read-only repository access and retain quota/availability evidence. |
| SonarQube Cloud | `deterministic_scanner` | `sonarqube-cloud` | **Implemented** | `ACTIVE` | None |
| Spectral | `deterministic_scanner` | `ext-spectral` | **Implemented** | `ACTIVE` | None |
| SpotBugs | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for compiled JVM bytecode with build isolation. |
| SQLFluff | `deterministic_scanner` | `ext-sqlfluff` | **Implemented** | `ACTIVE` | None |
| staticcheck | `deterministic_scanner` | `none` | **Pending** | `CAPABILITY_GATED` | Run for Go sources with exact toolchain evidence. |
| stylelint | `deterministic_scanner` | `ext-stylelint` | **Implemented** | `ACTIVE` | None |
| Syft | `deterministic_scanner` | `ext-syft` | **Implemented** | `ACTIVE` | None |
| Tach | `deterministic_scanner` | `ext-tach` | **Implemented** | `ACTIVE` | None |
| Talisman | `deterministic_scanner` | `ext-talisman` | **Implemented** | `ACTIVE` | None |
| Taplo | `deterministic_scanner` | `ext-taplo` | **Implemented** | `ACTIVE` | None |
| Terrascan | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Pin policies and benchmark independently of Checkov, Trivy, and KICS. |
| TFLint | `deterministic_scanner` | `ext-tflint` | **Implemented** | `ACTIVE` | None |
| tfsec | `deterministic_scanner` | `ext-tfsec` | **Implemented** | `ACTIVE` | None |
| Trivy | `deterministic_scanner` | `trivy` | **Implemented** | `ACTIVE` | None |
| TruffleHog | `deterministic_scanner` | `owasp-iac-secrets` | **Implemented** | `ACTIVE` | None |
| type-coverage | `deterministic_scanner` | `ext-type-coverage` | **Implemented** | `ACTIVE` | None |
| TypeScript | `deterministic_scanner` | `typescript` | **Implemented** | `ACTIVE` | None |
| Vacuum | `deterministic_scanner` | `ext-vacuum` | **Implemented** | `ACTIVE` | None |
| Vale | `deterministic_scanner` | `ext-vale` | **Implemented** | `ACTIVE` | None |
| Vulture | `deterministic_scanner` | `vulture` | **Implemented** | `ACTIVE` | None |
| Wapiti | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Restrict crawler and attacks to the ephemeral loopback preview. |
| Whispers | `deterministic_scanner` | `none` | **Pending** | `ACTIVATION_PLANNED` | Add structured-configuration secret fixtures and redacted evidence. |
| Xenon | `deterministic_scanner` | `xenon` | **Implemented** | `ACTIVE` | None |
| yamllint | `deterministic_scanner` | `ext-yamllint` | **Implemented** | `ACTIVE` | None |
| zizmor | `deterministic_scanner` | `github-actions-security` | **Implemented** | `ACTIVE` | None |
| MegaLinter | `discovery_source` | `none` | **Pending** | `DISCOVERY_SOURCE` | Reconcile every bundled engine individually; do not count the orchestrator as replacement evidence. |
| Qlty CLI | `discovery_source` | `none` | **Pending** | `DISCOVERY_SOURCE` | Reconcile plugins individually and review license terms before any orchestrator channel. |
| Super-Linter | `discovery_source` | `none` | **Pending** | `DISCOVERY_SOURCE` | Reconcile every bundled engine individually; optionally benchmark the orchestrator as a separate execution path. |
