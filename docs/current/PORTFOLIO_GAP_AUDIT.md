# Portfolio Gap Audit

Catalog version: `2026.12.42`

This audit covers the 158 tools in the extended proposal portfolio. Deployed built-in and extension
aliases remain in `tool-attributions.json`, but are excluded from these proposal counts.

- Tools: 158
- Implemented: 72
- Partially Wired: 11
- Pending: 75

## Categorization Summary

### `engine_type`

| Category | Count |
| --- | ---: |
| `deterministic` | 124 |
| `agentic_ai` | 28 |
| `hybrid` | 6 |

### `setup_mode`

| Category | Count |
| --- | ---: |
| `zero_config_direct` | 80 |
| `repo_config_required` | 32 |
| `auth_or_byok_required` | 33 |
| `external_service_required` | 13 |

### `target_domain`

| Category | Count |
| --- | ---: |
| `security_sast` | 44 |
| `security_secrets` | 8 |
| `security_sca_sbom` | 17 |
| `security_iac` | 20 |
| `code_quality` | 42 |
| `licensing_compliance` | 3 |
| `accessibility` | 2 |
| `performance` | 1 |
| `architecture_review` | 21 |

### `project_scope`

| Category | Count |
| --- | ---: |
| `universal_any_repo` | 41 |
| `language_specific` | 50 |
| `framework_or_iac_specific` | 67 |

### `usage_tier`

| Category | Count |
| --- | ---: |
| `free_oss` | 93 |
| `copyleft` | 15 |
| `public_oss_only` | 1 |
| `commercial_or_byok` | 49 |

## Deterministic Scanners

This table also retains deterministic discovery-source proposals so all 158 catalog tools are represented exactly once.

| Tool | Engine | Project scope | Exact languages / stacks / manifests | Setup mode | Target domain | Usage tier | SPDX | Executable status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Codacy | `deterministic` | `universal_any_repo` | Any repository | `external_service_required` | `code_quality` | `commercial_or_byok` | `LicenseRef-Proprietary-Service` | **Pending** |
| Credential Digger | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `security_secrets` | `free_oss` | `Apache-2.0` | **Implemented** |
| DeepSource | `deterministic` | `universal_any_repo` | Any repository | `external_service_required` | `code_quality` | `commercial_or_byok` | `LicenseRef-Proprietary-Service` | **Pending** |
| ggshield | `deterministic` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_secrets` | `commercial_or_byok` | `MIT` | **Pending** |
| git-secrets | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `security_secrets` | `free_oss` | `Apache-2.0` | **Implemented** |
| gitlint | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| jscpd | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Lizard | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| MegaLinter | `deterministic` | `universal_any_repo` | Any repository | `repo_config_required` | `code_quality` | `copyleft` | `AGPL-3.0-only` | **Pending** |
| Nosey Parker | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `security_secrets` | `free_oss` | `Apache-2.0` | **Implemented** |
| Qlty CLI | `deterministic` | `universal_any_repo` | Any repository | `repo_config_required` | `code_quality` | `commercial_or_byok` | `BSL-1.1` | **Pending** |
| ScanCode Toolkit | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `licensing_compliance` | `free_oss` | `Apache-2.0` | **Implemented** |
| secretlint | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `security_secrets` | `free_oss` | `MIT` | **Implemented** |
| Super-Linter | `deterministic` | `universal_any_repo` | Any repository | `repo_config_required` | `code_quality` | `free_oss` | `MIT` | **Pending** |
| Talisman | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `security_secrets` | `free_oss` | `MIT` | **Implemented** |
| Whispers | `deterministic` | `universal_any_repo` | Any repository | `zero_config_direct` | `security_secrets` | `free_oss` | `Apache-2.0` | **Implemented** |
| auditjs | `deterministic` | `language_specific` | JavaScript, TypeScript | `repo_config_required` | `security_sca_sbom` | `free_oss` | `Apache-2.0` | **Pending** |
| bundler-audit | `deterministic` | `language_specific` | Ruby | `zero_config_direct` | `security_sca_sbom` | `copyleft` | `GPL-3.0-only` | **Implemented** |
| cargo-audit | `deterministic` | `language_specific` | Rust | `zero_config_direct` | `security_sca_sbom` | `free_oss` | `Apache-2.0 OR MIT` | **Implemented** |
| cargo-fuzz | `deterministic` | `language_specific` | Rust | `repo_config_required` | `security_sast` | `free_oss` | `MIT OR Apache-2.0` | **Pending** |
| Clippy | `deterministic` | `language_specific` | Rust | `zero_config_direct` | `code_quality` | `free_oss` | `Apache-2.0 OR MIT` | **Implemented** |
| composer audit | `deterministic` | `language_specific` | PHP | `zero_config_direct` | `security_sca_sbom` | `free_oss` | `MIT` | **Implemented** |
| cppcheck | `deterministic` | `language_specific` | C, C++ | `zero_config_direct` | `security_sast` | `copyleft` | `GPL-3.0-only` | **Implemented** |
| CrossHair | `deterministic` | `language_specific` | Python | `repo_config_required` | `code_quality` | `free_oss` | `MIT` | **Pending** |
| depcheck | `deterministic` | `language_specific` | JavaScript, TypeScript | `repo_config_required` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| dependency-cruiser | `deterministic` | `language_specific` | JavaScript, TypeScript | `zero_config_direct` | `architecture_review` | `free_oss` | `MIT` | **Implemented** |
| detekt | `deterministic` | `language_specific` | Kotlin | `zero_config_direct` | `code_quality` | `free_oss` | `Apache-2.0` | **Implemented** |
| Dlint | `deterministic` | `language_specific` | Python | `zero_config_direct` | `security_sast` | `free_oss` | `BSD-3-Clause` | **Implemented** |
| Dodgy | `deterministic` | `language_specific` | Python | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| eslint-plugin-no-unsanitized | `deterministic` | `language_specific` | JavaScript, TypeScript | `zero_config_direct` | `security_sast` | `copyleft` | `MPL-2.0` | **Implemented** |
| eslint-plugin-security | `deterministic` | `language_specific` | JavaScript, TypeScript | `zero_config_direct` | `security_sast` | `free_oss` | `Apache-2.0` | **Implemented** |
| FawltyDeps | `deterministic` | `language_specific` | Python | `repo_config_required` | `code_quality` | `copyleft` | `MPL-2.0` | **Implemented** |
| Find Security Bugs | `deterministic` | `language_specific` | JVM bytecode, Java | `repo_config_required` | `security_sast` | `copyleft` | `LGPL-3.0-only` | **Pending** |
| flake8-bugbear | `deterministic` | `language_specific` | Python | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Flawfinder | `deterministic` | `language_specific` | C, C++ | `zero_config_direct` | `security_sast` | `copyleft` | `GPL-2.0-or-later` | **Implemented** |
| gosec | `deterministic` | `language_specific` | Go | `zero_config_direct` | `security_sast` | `free_oss` | `Apache-2.0` | **Implemented** |
| govulncheck | `deterministic` | `language_specific` | Go | `zero_config_direct` | `security_sca_sbom` | `free_oss` | `BSD-3-Clause` | **Implemented** |
| html-validate | `deterministic` | `language_specific` | HTML | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| HTMLHint | `deterministic` | `language_specific` | HTML | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Hypothesis | `deterministic` | `language_specific` | Python | `repo_config_required` | `code_quality` | `copyleft` | `MPL-2.0` | **Pending** |
| import-linter | `deterministic` | `language_specific` | Python | `zero_config_direct` | `architecture_review` | `free_oss` | `BSD-2-Clause` | **Implemented** |
| Infer | `deterministic` | `language_specific` | C, C++, JVM bytecode, Java | `repo_config_required` | `security_sast` | `free_oss` | `MIT` | **Pending** |
| Interrogate | `deterministic` | `language_specific` | Python | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Jazzer | `deterministic` | `language_specific` | JVM bytecode, Java | `repo_config_required` | `security_sast` | `free_oss` | `Apache-2.0` | **Pending** |
| ktlint | `deterministic` | `language_specific` | Kotlin | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| libFuzzer | `deterministic` | `language_specific` | C, C++ | `repo_config_required` | `security_sast` | `free_oss` | `Apache-2.0 WITH LLVM-exception` | **Pending** |
| Madge | `deterministic` | `language_specific` | JavaScript, TypeScript | `zero_config_direct` | `architecture_review` | `free_oss` | `MIT` | **Implemented** |
| markdownlint-cli2 | `deterministic` | `language_specific` | Markdown | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| mutmut | `deterministic` | `language_specific` | Python | `repo_config_required` | `code_quality` | `free_oss` | `BSD-3-Clause` | **Pending** |
| PHPStan | `deterministic` | `language_specific` | PHP | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| pip-licenses | `deterministic` | `language_specific` | Python | `repo_config_required` | `licensing_compliance` | `free_oss` | `MIT` | **Pending** |
| PMD | `deterministic` | `language_specific` | JVM bytecode, Java | `zero_config_direct` | `code_quality` | `free_oss` | `BSD-3-Clause` | **Implemented** |
| Psalm | `deterministic` | `language_specific` | PHP | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Pyre | `deterministic` | `language_specific` | Python | `repo_config_required` | `code_quality` | `free_oss` | `MIT` | **Pending** |
| Pysa | `deterministic` | `language_specific` | Python | `repo_config_required` | `security_sast` | `free_oss` | `MIT` | **Pending** |
| pytype | `deterministic` | `language_specific` | Python | `zero_config_direct` | `code_quality` | `free_oss` | `Apache-2.0` | **Implemented** |
| RuboCop | `deterministic` | `language_specific` | Ruby | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Safety CLI | `deterministic` | `language_specific` | Python | `auth_or_byok_required` | `security_sca_sbom` | `commercial_or_byok` | `MIT AND LicenseRef-Provider-Terms` | **Pending** |
| size-limit | `deterministic` | `language_specific` | JavaScript, TypeScript | `repo_config_required` | `performance` | `free_oss` | `MIT` | **Pending** |
| SpotBugs | `deterministic` | `language_specific` | JVM bytecode, Java | `repo_config_required` | `code_quality` | `copyleft` | `LGPL-2.1-only` | **Pending** |
| SQLFluff | `deterministic` | `language_specific` | SQL | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| staticcheck | `deterministic` | `language_specific` | Go | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| stylelint | `deterministic` | `language_specific` | CSS | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Tach | `deterministic` | `language_specific` | Python | `zero_config_direct` | `architecture_review` | `free_oss` | `MIT` | **Implemented** |
| type-coverage | `deterministic` | `language_specific` | TypeScript | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Vale | `deterministic` | `language_specific` | Markdown | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Agentic Radar | `deterministic` | `framework_or_iac_specific` | agentic workflows | `zero_config_direct` | `architecture_review` | `free_oss` | `Apache-2.0` | **Partially Wired** |
| ansible-lint | `deterministic` | `framework_or_iac_specific` | Ansible playbooks | `zero_config_direct` | `security_iac` | `copyleft` | `GPL-3.0-or-later` | **Partially Wired** |
| Brakeman | `deterministic` | `framework_or_iac_specific` | Ruby on Rails | `repo_config_required` | `security_sast` | `public_oss_only` | `LicenseRef-Brakeman-Public-Use` | **Pending** |
| cdxgen | `deterministic` | `framework_or_iac_specific` | package manifests and lockfiles | `repo_config_required` | `security_sca_sbom` | `free_oss` | `Apache-2.0` | **Pending** |
| cfn-lint | `deterministic` | `framework_or_iac_specific` | AWS CloudFormation templates | `zero_config_direct` | `security_iac` | `free_oss` | `MIT-0` | **Implemented** |
| cfn-nag | `deterministic` | `framework_or_iac_specific` | AWS CloudFormation templates | `zero_config_direct` | `security_iac` | `free_oss` | `MIT` | **Partially Wired** |
| checkmake | `deterministic` | `framework_or_iac_specific` | Makefiles | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| ClusterFuzzLite | `deterministic` | `framework_or_iac_specific` | configured fuzz targets | `repo_config_required` | `security_sast` | `free_oss` | `Apache-2.0` | **Pending** |
| Conftest | `deterministic` | `framework_or_iac_specific` | YAML manifests, policy-backed configuration manifests | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Implemented** |
| cosign verify | `deterministic` | `framework_or_iac_specific` | signed container images | `zero_config_direct` | `security_sca_sbom` | `free_oss` | `Apache-2.0` | **Partially Wired** |
| CSP Evaluator | `deterministic` | `framework_or_iac_specific` | HTML documents | `zero_config_direct` | `security_sast` | `free_oss` | `Apache-2.0` | **Implemented** |
| deps.dev API | `deterministic` | `framework_or_iac_specific` | package manifests and lockfiles | `external_service_required` | `security_sca_sbom` | `commercial_or_byok` | `LicenseRef-Google-API-Terms` | **Pending** |
| Dockle | `deterministic` | `framework_or_iac_specific` | container images | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Partially Wired** |
| dotenv-linter | `deterministic` | `framework_or_iac_specific` | dotenv template files | `zero_config_direct` | `security_secrets` | `free_oss` | `MIT` | **Implemented** |
| editorconfig-checker | `deterministic` | `framework_or_iac_specific` | EditorConfig files | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| eslint-plugin-jsx-a11y | `deterministic` | `framework_or_iac_specific` | JSX and TSX sources | `zero_config_direct` | `accessibility` | `free_oss` | `MIT` | **Implemented** |
| Fickling | `deterministic` | `framework_or_iac_specific` | Pickle, Joblib, NumPy, and PyTorch model files | `zero_config_direct` | `security_sast` | `copyleft` | `LGPL-3.0-only` | **Implemented** |
| FOSSA | `deterministic` | `framework_or_iac_specific` | package manifests and lockfiles | `external_service_required` | `licensing_compliance` | `commercial_or_byok` | `LicenseRef-Proprietary-Service` | **Pending** |
| Frizbee | `deterministic` | `framework_or_iac_specific` | GitHub Actions workflows | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Implemented** |
| Grype | `deterministic` | `framework_or_iac_specific` | package manifests and lockfiles | `zero_config_direct` | `security_sca_sbom` | `free_oss` | `Apache-2.0` | **Implemented** |
| GuardDog | `deterministic` | `framework_or_iac_specific` | package manifests and lockfiles | `external_service_required` | `security_sca_sbom` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| is-website-vulnerable | `deterministic` | `framework_or_iac_specific` | locally runnable web applications | `repo_config_required` | `security_sast` | `free_oss` | `Apache-2.0` | **Pending** |
| KICS | `deterministic` | `framework_or_iac_specific` | infrastructure-as-code files | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Implemented** |
| kube-linter | `deterministic` | `framework_or_iac_specific` | Kubernetes manifests, YAML manifests | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Implemented** |
| kube-score | `deterministic` | `framework_or_iac_specific` | Kubernetes manifests, YAML manifests | `zero_config_direct` | `security_iac` | `free_oss` | `MIT` | **Implemented** |
| kubeaudit | `deterministic` | `framework_or_iac_specific` | Kubernetes manifests | `zero_config_direct` | `security_iac` | `free_oss` | `MIT` | **Partially Wired** |
| kubent | `deterministic` | `framework_or_iac_specific` | Kubernetes manifests | `zero_config_direct` | `security_iac` | `free_oss` | `MIT` | **Partially Wired** |
| Kubescape | `deterministic` | `framework_or_iac_specific` | Kubernetes manifests | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Partially Wired** |
| Legitify | `deterministic` | `framework_or_iac_specific` | GitHub repository configuration | `auth_or_byok_required` | `security_iac` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| Lychee | `deterministic` | `framework_or_iac_specific` | Markdown and HTML documents | `zero_config_direct` | `code_quality` | `free_oss` | `Apache-2.0 OR MIT` | **Implemented** |
| MCP-Scan | `deterministic` | `framework_or_iac_specific` | Model Context Protocol configurations | `repo_config_required` | `security_sast` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| ModelAudit | `deterministic` | `framework_or_iac_specific` | machine-learning model files | `repo_config_required` | `security_sast` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| ModelScan | `deterministic` | `framework_or_iac_specific` | machine-learning model files | `zero_config_direct` | `security_sast` | `free_oss` | `Apache-2.0` | **Partially Wired** |
| Mozilla HTTP Observatory | `deterministic` | `framework_or_iac_specific` | locally runnable web applications | `external_service_required` | `code_quality` | `commercial_or_byok` | `MPL-2.0` | **Pending** |
| Nikto | `deterministic` | `framework_or_iac_specific` | locally runnable web applications | `repo_config_required` | `security_sast` | `copyleft` | `GPL-2.0-only` | **Pending** |
| npm audit | `deterministic` | `framework_or_iac_specific` | npm lockfiles | `zero_config_direct` | `security_sca_sbom` | `free_oss` | `Artistic-2.0` | **Implemented** |
| Nu Html Checker | `deterministic` | `framework_or_iac_specific` | HTML documents | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Nuclei | `deterministic` | `framework_or_iac_specific` | locally runnable web applications | `repo_config_required` | `security_sast` | `free_oss` | `MIT` | **Pending** |
| octoscan | `deterministic` | `framework_or_iac_specific` | GitHub Actions workflows | `auth_or_byok_required` | `security_iac` | `commercial_or_byok` | `GPL-3.0-only` | **Pending** |
| OWASP Dependency-Check | `deterministic` | `framework_or_iac_specific` | package manifests and lockfiles | `external_service_required` | `security_sca_sbom` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| OWASP ZAP | `deterministic` | `framework_or_iac_specific` | locally runnable web applications | `repo_config_required` | `security_sast` | `free_oss` | `Apache-2.0` | **Pending** |
| Pa11y | `deterministic` | `framework_or_iac_specific` | configured frontend applications, web user interfaces | `repo_config_required` | `accessibility` | `copyleft` | `LGPL-3.0-only` | **Implemented** |
| Packj | `deterministic` | `framework_or_iac_specific` | package manifests and lockfiles | `external_service_required` | `security_sca_sbom` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| picklescan | `deterministic` | `framework_or_iac_specific` | Pickle, Joblib, NumPy, and PyTorch model files | `zero_config_direct` | `security_sast` | `free_oss` | `Apache-2.0` | **Implemented** |
| Pluto | `deterministic` | `framework_or_iac_specific` | Kubernetes manifests, YAML manifests | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Implemented** |
| Polaris | `deterministic` | `framework_or_iac_specific` | Kubernetes manifests, YAML manifests | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Implemented** |
| poutine | `deterministic` | `framework_or_iac_specific` | GitHub Actions workflows | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Implemented** |
| RESTler | `deterministic` | `framework_or_iac_specific` | OpenAPI documents, locally runnable web applications | `repo_config_required` | `security_sast` | `free_oss` | `MIT` | **Pending** |
| slsa-verifier | `deterministic` | `framework_or_iac_specific` | SLSA provenance documents | `zero_config_direct` | `security_sca_sbom` | `free_oss` | `Apache-2.0` | **Partially Wired** |
| Socket.dev | `deterministic` | `framework_or_iac_specific` | package manifests and lockfiles | `external_service_required` | `security_sca_sbom` | `commercial_or_byok` | `LicenseRef-Proprietary-Service` | **Pending** |
| Spectral | `deterministic` | `framework_or_iac_specific` | OpenAPI documents | `zero_config_direct` | `code_quality` | `free_oss` | `Apache-2.0` | **Implemented** |
| Syft | `deterministic` | `framework_or_iac_specific` | package manifests and lockfiles | `zero_config_direct` | `security_sca_sbom` | `free_oss` | `Apache-2.0` | **Implemented** |
| Taplo | `deterministic` | `framework_or_iac_specific` | TOML documents | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Terrascan | `deterministic` | `framework_or_iac_specific` | infrastructure-as-code files, infrastructure-as-code projects | `zero_config_direct` | `security_iac` | `free_oss` | `Apache-2.0` | **Partially Wired** |
| TFLint | `deterministic` | `framework_or_iac_specific` | Terraform modules | `zero_config_direct` | `security_iac` | `copyleft` | `MPL-2.0` | **Implemented** |
| tfsec | `deterministic` | `framework_or_iac_specific` | Terraform modules | `zero_config_direct` | `security_iac` | `free_oss` | `MIT` | **Implemented** |
| Vacuum | `deterministic` | `framework_or_iac_specific` | OpenAPI documents | `zero_config_direct` | `code_quality` | `free_oss` | `MIT` | **Implemented** |
| Wapiti | `deterministic` | `framework_or_iac_specific` | locally runnable web applications | `repo_config_required` | `security_sast` | `copyleft` | `GPL-2.0-or-later` | **Pending** |

## Agentic AI Scanners

This table includes `agentic_ai` and any future `hybrid` engines so every AI-bearing proposal remains in one review lane.

| Tool | Engine | Project scope | Exact languages / stacks / manifests | Setup mode | Target domain | Usage tier | SPDX | Executable status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Aider | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| CAI | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `MIT` | **Pending** |
| claude-code-action | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| claude-code-security-review | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| Cline headless | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| Continue CLI | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| CrewAI | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `MIT` | **Pending** |
| EnIGMA | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `MIT` | **Pending** |
| Flounder | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| Gemini CLI | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| GitHub Copilot CLI | `agentic_ai` | `universal_any_repo` | Any repository | `external_service_required` | `architecture_review` | `commercial_or_byok` | `LicenseRef-GitHub-Service-Terms` | **Pending** |
| GitHub Copilot code review | `agentic_ai` | `universal_any_repo` | Any repository | `external_service_required` | `architecture_review` | `commercial_or_byok` | `LicenseRef-GitHub-Service-Terms` | **Pending** |
| Kodus | `agentic_ai` | `universal_any_repo` | Any repository | `external_service_required` | `architecture_review` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| LangGraph | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `MIT` | **Pending** |
| Open Code Review | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| OpenAI Codex CLI | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| OpenHands | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `MIT` | **Pending** |
| PydanticAI | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `MIT` | **Pending** |
| Qodo PR-Agent | `agentic_ai` | `universal_any_repo` | Any repository | `external_service_required` | `architecture_review` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| Qwen Code | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| RepoAudit | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| smolagents | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| SWE-agent | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `MIT` | **Pending** |
| VulnAgent | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| xvulnhuntr | `agentic_ai` | `universal_any_repo` | Any repository | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
| garak | `hybrid` | `framework_or_iac_specific` | LLM endpoints | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| Giskard | `hybrid` | `framework_or_iac_specific` | runnable machine-learning models | `repo_config_required` | `security_sast` | `free_oss` | `Apache-2.0` | **Pending** |
| Goose | `agentic_ai` | `framework_or_iac_specific` | Model Context Protocol configurations | `auth_or_byok_required` | `architecture_review` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| promptfoo | `hybrid` | `framework_or_iac_specific` | LLM endpoints | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `MIT` | **Pending** |
| promptmap | `hybrid` | `framework_or_iac_specific` | LLM endpoints | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `GPL-3.0-only` | **Pending** |
| PyRIT | `hybrid` | `framework_or_iac_specific` | LLM endpoints | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `MIT` | **Pending** |
| Shannon | `agentic_ai` | `framework_or_iac_specific` | locally runnable web applications | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `AGPL-3.0-only` | **Pending** |
| Strix | `agentic_ai` | `framework_or_iac_specific` | locally runnable web applications | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `Apache-2.0` | **Pending** |
| Vigil | `hybrid` | `framework_or_iac_specific` | LLM endpoints | `auth_or_byok_required` | `security_sast` | `commercial_or_byok` | `NOASSERTION` | **Pending** |
