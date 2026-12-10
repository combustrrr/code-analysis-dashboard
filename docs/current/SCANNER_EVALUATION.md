# Scanner portfolio evaluation

Status: **Wave 1 through Wave 5 promoted; Wave 6 candidate measured locally for catalog 2026.12.5**

On 2026-12-02, the six new credentialless adapters were executed twice against the
seeded corpus and once against the held-out corpus on Windows/Python 3.12. The exact
pins, sanitized native output, and normalized findings were used. All six passed the
promotion thresholds: seeded recall 1.0, zero held-out findings, reproducible finding
identities, and no credentials.

| Channel | Pin | Seeded findings | Held-out findings | Peak RSS | Slowest run |
| --- | --- | ---: | ---: | ---: | ---: |
| `ext-pip-audit` | 2.10.1 | 37 | 0 | 177.3 MiB | 11.34 s |
| `ext-detect-secrets` | 1.5.0 | 1 | 0 | 48.5 MiB | 0.72 s |
| `ext-yamllint` | 1.38.0 | 1 | 0 | 33.9 MiB | 0.26 s |
| `ext-actionlint` | 1.7.12 | 1 | 0 | 43.1 MiB | 0.18 s |
| `ext-shellcheck` | 0.11.0 | 2 | 0 | 35.9 MiB | 0.12 s |
| `ext-retirejs` | 6.1.2 | 7 | 0 | 225.3 MiB | 1.72 s |

These measurements validate adapter behavior on a bounded corpus; they are not a
population-wide precision estimate. Resource values are host-specific regression
evidence. The job contract limits network use to package installation and advisory
databases; this run recorded the policy but did not packet-capture destinations.

## Wave 2 portfolio engines

Catalog `2026.12.1` adds evaluation cases for eight independent engines: mypy 2.4.1,
Pylint 4.1.5, deptry 0.25.1, basedpyright 1.40.2, Oxlint 1.96.0, Biome 2.6.10,
Knip 6.50.0, and lockfile-lint 5.1.1. They cover Python type and quality analysis,
Python and JavaScript dependency hygiene, independent JavaScript/TypeScript parsers,
and lockfile transport/registry policy. Overlap is an intended corroboration signal.

Hosted Linux run `47128334852` proved all eight engines met the same promotion
thresholds: seeded recall 1.0, zero held-out findings, repeatable identities, and no
credentials. The retained artifact is `scanner-evaluation-47128334852-1`.

| Channel | Pin | Seeded findings | Held-out findings | Peak RSS | Slowest run |
| --- | --- | ---: | ---: | ---: | ---: |
| `ext-mypy` | 2.4.1 | 1 | 0 | 111.3 MiB | 0.63 s |
| `ext-pylint` | 4.1.5 | 1 | 0 | 52.5 MiB | 0.27 s |
| `ext-deptry` | 0.25.1 | 1 | 0 | 36.3 MiB | 0.13 s |
| `ext-basedpyright` | 1.40.2 | 1 | 0 | 217.6 MiB | 0.56 s |
| `ext-oxlint` | 1.96.0 | 1 | 0 | 218.9 MiB | 0.60 s |
| `ext-biome` | 2.6.10 | 1 | 0 | 207.1 MiB | 0.59 s |
| `ext-knip` | 6.50.0 | 1 | 0 | 235.9 MiB | 0.77 s |
| `ext-lockfile-lint` | 5.1.1 | 1 | 0 | 197.6 MiB | 0.64 s |

These engines are production-adopted only after the protected tooling promotion
updates project membership. Windows Application Control may block downloaded native
executables, so hosted Linux remains the authoritative native-binary compatibility
environment; that limitation must not be converted into a passing local result.

## Wave 3 portfolio engines

Catalog `2026.12.2` adds seven more independent engines without removing or replacing
the existing portfolio: FawltyDeps 0.20.0, PickleScan 1.0.5, Fickling 0.1.13,
Secretlint 14.1.0, Spectral 6.17.1, markdownlint-cli2 0.24.2, and jscpd 5.4.3.
They extend dependency-declaration, serialized-model, secret, API-description,
documentation, and duplication coverage. Overlap with existing scanners remains
intentional corroboration evidence.

Hosted Linux run `47136361074` proved all seven engines met the promotion thresholds:
seeded recall 1.0, zero held-out findings, repeatable identities, and no credentials.
All 21 engines in the portfolio evaluation passed. The retained artifact is
`scanner-evaluation-47136361074-1`.

| Channel | Pin | Seeded findings | Held-out findings | Peak RSS | Slowest run |
| --- | --- | ---: | ---: | ---: | ---: |
| `ext-fawltydeps` | 0.20.0 | 1 | 0 | 57.9 MiB | 0.64 s |
| `ext-picklescan` | 1.0.5 | 1 | 0 | 24.8 MiB | 0.12 s |
| `ext-fickling` | 0.1.13 | 1 | 0 | 29.2 MiB | 0.12 s |
| `ext-secretlint` | 14.1.0 | 1 | 0 | 174.3 MiB | 0.48 s |
| `ext-spectral` | 6.17.1 | 8 | 0 | 273.6 MiB | 1.47 s |
| `ext-markdownlint` | 0.24.2 | 2 | 0 | 190.7 MiB | 0.61 s |
| `ext-jscpd` | 5.4.3 | 1 | 0 | 196.5 MiB | 0.82 s |

## Wave 4 portfolio engines

Catalog `2026.12.3` adds four independent Python engines without removing any existing
channel: flake8-bugbear 26.11.22, Dlint 0.17.0, Dodgy 0.2.1, and Interrogate 1.7.0.
They add likely-bug diagnostics, an independent security ruleset, hardcoded-value
detection, and documentation-coverage evidence. Hosted Linux run `47142436664` proved
all four met the seeded/held-out and reproducibility thresholds; all 25 evaluated
engines were promotion-eligible. The retained artifact is
`scanner-evaluation-47142436664-1`. Hosted Linux is the promotion authority because
Windows Application Control blocks some unrelated native engines in the complete
harness.

| Channel | Pin | Seeded findings | Held-out findings | Peak RSS | Slowest run |
| --- | --- | ---: | ---: | ---: | ---: |
| `ext-flake8-bugbear` | 7.5.0 + bugbear 26.11.22 | 1 | 0 | 36.9 MiB | 0.37 s |
| `ext-dlint` | 0.17.0 | 1 | 0 | 37.0 MiB | 0.15 s |
| `ext-dodgy` | 0.2.1 | 1 | 0 | 25.7 MiB | 0.07 s |
| `ext-interrogate` | 1.7.0 | 2 | 0 | 36.2 MiB | 0.18 s |

## Wave 5 portfolio engines

Catalog `2026.12.4` adds five credentialless web and JavaScript engines without
removing or replacing any channel: Depcheck 1.4.7, Madge 8.0.0, HTMLHint 1.9.2,
Stylelint 18.2.0, and html-validate 11.25.0. Hosted Linux run `47148714072`
proved seeded detection, zero held-out findings, and reproducible identities for every
engine. All 30 engines in the complete portfolio harness were promotion-eligible. The
retained artifact is `scanner-evaluation-47148714072-1`.

| Channel | Pin | Seeded findings | Held-out findings | Peak RSS | Slowest run |
| --- | --- | ---: | ---: | ---: | ---: |
| `ext-depcheck` | 1.4.7 | 1 | 0 | 238.8 MiB | 0.80 s |
| `ext-madge` | 8.0.0 | 1 | 0 | 269.5 MiB | 0.89 s |
| `ext-htmlhint` | 1.9.2 | 2 | 0 | 201.8 MiB | 0.62 s |
| `ext-stylelint` | 18.2.0 | 1 | 0 | 233.5 MiB | 0.74 s |
| `ext-html-validate` | 11.25.0 | 1 | 0 | 239.1 MiB | 0.83 s |

The existing ESLint producer also pins and executes `eslint-plugin-security` 4.2.1
and `eslint-plugin-no-unsanitized` 4.1.5. A build canary requires their independent
`security/detect-eval-with-expression` and `no-unsanitized/property` rule IDs.
`eslint-plugin-jsx-a11y` 6.10.2 is retained in the portfolio but is not force-installed:
its peer contract currently stops at ESLint 9 while this repository uses ESLint 10.13.0.

## Wave 6 portfolio engines

Catalog `2026.12.5` adds four credentialless engines without removing or replacing
any channel: SQLFluff 4.5.0, Lizard 1.26.1, Flawfinder 2.0.20, and cfn-lint 1.61.0.
Hosted Linux run `47154535506` proved seeded detection, zero held-out findings, and
reproducible identities for every engine. All 34 engines in the complete portfolio
harness were promotion-eligible. The retained artifact is
`scanner-evaluation-47154535506-1`.

| Channel | Pin | Seeded findings | Held-out findings | Peak RSS | Slowest run |
| --- | --- | ---: | ---: | ---: | ---: |
| `ext-sqlfluff` | 4.5.0 | 2 | 0 | 63.2 MiB | 0.43 s |
| `ext-lizard` | 1.26.1 | 1 | 0 | 31.5 MiB | 0.09 s |
| `ext-flawfinder` | 2.0.20 | 1 | 0 | 33.8 MiB | 0.18 s |
| `ext-cfn-lint` | 1.61.0 | 1 | 0 | 135.5 MiB | 0.78 s |

## Wave 7 portfolio engines

Catalog `2026.12.6` registers dependency-cruiser 18.9.0 and type-coverage 2.31.2.
Both use service-owned configuration and TypeScript 6.0.3. Type-coverage uses
an explicit source-file list. Its coverage describes this scan configuration,
which may differ from the project's own TypeScript build. Local corpus execution
recorded one seeded finding, zero held-out findings, and reproducible finding
identities for each engine. The hosted compatibility workflow retains its own
evaluation artifact.

## Taplo TOML validation

Catalog `2026.12.7` registers Taplo via `@taplo/cli@0.7.0`, which reports engine
version 0.9.0. TOML syntax and duplicate-key lint run with schema validation
disabled. Evidence retains rule, repository-relative path, line, and column.

## Gitlint commit metadata

Catalog `2026.12.8` registers Gitlint Core 0.19.1. It checks the message of the
checked-out commit, which is available in a shallow clone. Evidence contains
the commit-message line number and rule ID. The scanner runs outside the source
directory and the report contains no commit-message text. The benchmark uses
isolated Git commits with a seeded title-rule violation and a clean subject.

## Nu Html Checker

Catalog `2026.12.9` registers Nu Html Checker `26.11.28`. The adapter requires
Java 17 or later and sends local `.html` and `.htm` inputs to the official CLI
over standard input. Evidence includes the conformance reason and location.
The source extract and quoted text are excluded.

## Checkmake

Catalog `2026.12.10` registers Checkmake `0.3.2`. The adapter verifies the
release binary's SHA-256 before execution. Benchmark runs include the release
download time. The scanner checks Makefile rules and targets without executing
recipes. Native JSON retains the rule, message, source file, and line.

The same catalog registers dotenv-linter `4.0.0` for `.env.example`,
`.env.sample`, `.env.template`, and `.env.dist`. The adapter downloads a
checksum-verified release and captures only rule names and file locations.

## EditorConfig Checker

Catalog `2026.12.11` registers EditorConfig Checker `4.0.2`. The runner verifies
the upstream release SHA-256, reads repository EditorConfig policies, and
normalizes Code Climate JSON into source locations and formatting descriptions.
It does not fix source files. The seeded and held-out fixtures differ in their
indentation.

## Vale

Catalog `2026.12.12` registers the checksum-verified Vale `3.29.0` release.
The runner uses its built-in repetition rule for Markdown. It uses a trusted
configuration and does not download style packages during analysis.

## Lychee

Catalog `2026.12.12` also registers the checksum-verified Lychee `0.24.2` release.
The runner checks Markdown and HTML links against an isolated copy of the source
directory structure. Evidence records broken local targets and the number of
excluded links. This channel checks file existence. External URLs and fragments
are outside its current coverage.

## KubeLinter

Catalog `2026.12.13` registers the checksum-verified KubeLinter `0.8.3` release.
Analysis runs its default rules on local YAML manifests with no cluster access.
It records file-level findings because upstream SARIF assigns a fixed line.
YAML repositories without Kubernetes manifests produce a not-applicable result.
Helm rendering and JSON manifests are outside this channel's current coverage.

## Pluto

Catalog `2026.12.13` also registers the checksum-verified Pluto `5.24.6` release.
Pluto checks manifest API versions against Kubernetes `v1.35.0` without cluster
access. Evidence includes the target Kubernetes version, the affected API, the
replacement when available, and whether the API has been deprecated or removed.

## JSX accessibility

Catalog `2026.12.14` runs `eslint-plugin-jsx-a11y` `6.10.2` with its supported
ESLint `9.39.5` runtime, isolated from the regular application lint jobs. The lane
uses the plugin's recommended rule set and a pinned TypeScript parser. Evidence
retains each rule ID and source location alongside independent browser checks.

## npm audit

Catalog `2026.12.15` runs npm audit `11.17.0` for npm package lockfiles and
shrinkwrap files. The adapter stages the lockfile and matching package manifest,
disables lifecycle scripts, and uses the public npm registry without npm
credentials. The registry receives dependency metadata. Evidence retains the
package, advisory ID or transitive dependency, severity, and source lockfile.
The benchmark uses live advisories and measures the seeded and clean results
against the registry available to the runner.
The benchmark materializes its manifest fixtures inside its temporary source workspace.

## kube-score

Catalog `2026.12.16` registers the checksum-verified kube-score `1.20.0` release.
It applies the default warning and critical resource checks for Kubernetes `v1.35`
to local YAML manifests. Evidence retains the rule, resource location, and target
version. The fixture pair exercises a NodePort service and a clean ExternalName service.

## Polaris

Catalog `2026.12.17` registers the checksum-verified Polaris `10.2.7` release.
The audit runs the default checks over a complete staged set of local Kubernetes
YAML manifests. Related resources stay together for checks such as network policy
matching. Evidence identifies the resource and policy check. Upstream output
supplies resource identities without per-object source file locations.
The clean fixture keeps a Pod and its matching NetworkPolicy in separate files.
The benchmark materializes the intentionally deficient Pod in its temporary workspace.

## Talisman

Catalog `2026.12.18` pins the Talisman `1.37.0` release by checksum. The
adapter scans the selected Git revision from a temporary working directory
without installing hooks or loading repository ignore rules. The benchmark
commits a harmless file with a sensitive filename and checks a separate clean
Git repository. The adapter retains file, rule, and severity and discards native
messages and raw output.

## git-secrets

Catalog `2026.12.19` pins the git-secrets script by upstream commit and SHA-256.
The adapter populates a temporary Git index from the selected revision and uses
the built-in AWS patterns. It removes the AWS credentials provider before scanning.
It writes file, line, and rule evidence. The seeded fixture pairs a harmless
account-shaped value with a repository `.gitallowed` that would suppress it in a
regular checkout. The clean fixture checks the zero-finding path.

## Conftest

Catalog `2026.12.20` pins Conftest `0.71.1` by release checksum. It evaluates
staged Kubernetes manifests against the committed Rego policy and records its
SHA-256 digest in native evidence. The adapter checks that every staged manifest
appears in the report before publishing file and resource evidence. The benchmark
exercises a Pod with privileged mode and a control Pod without it.

## Nosey Parker

Catalog `2026.12.21` pins the Nosey Parker `0.24.0` Linux x64 release and its
bundled rules by archive SHA-256. The adapter stages the tracked regular files
using neutral names and runs file scanning only. It restores original paths and
retains rule ID, line, and column. Native matches, snippets, fingerprints, and
the datastore stay in the temporary scanner directory.

## Tach

Catalog `2026.12.22` pins Tach `0.35.3`. The adapter stages Python files and
the selected revision's Tach policy, calls the local analyzer, and returns
`NOT_APPLICABLE` when the revision has no policy. The dashboard's policy
allows scanner code to depend on its network-access module and checks for a
reverse dependency. The benchmark covers a prohibited import and a clean project.

## Import Linter

Catalog `2026.12.23` pins Import Linter `2.17` and its Grimp `3.20` parser.
The adapter reads a declared policy and evaluates built-in contract types
against a graph of staged Python files. It resolves package roots in the staged
tree without importing the application or loading custom contract plugins.
The dashboard's policy checks imports from deployment helpers into scanner
internals. The benchmark checks the same contract against failing and clean
projects. Revisions without an Import Linter policy receive `NOT_APPLICABLE`.
Hosted compatibility also evaluates the dashboard's checked-in Tach and Import
Linter policies on the repository itself and records both results.

## Poutine

Catalog `2026.12.24` pins Poutine `1.1.6` for hosted Linux x64. It scans a
temporary repository containing only GitHub Actions workflows and action
metadata. The local analyzer uses its bundled policies with the update check
disabled. It records the rule, file, line, and level from native SARIF.
The fixture detects an explicitly enabled debug variable and tests a clean workflow.

## Pytype

The catalog pins Pytype `2024.10.11` for Linux with Python 3.10–3.12.
The adapter checks up to 1,000 staged Python files individually and gives Pytype
the staged roots for resolving local stubs. Each file gets up to 180 seconds, with
one retry of up to 300 seconds on timeout and a 20-minute shared scan budget.
The adapter projects native CSV diagnostics to JSON
with the rule, message, original path, and line. Incomplete runs retain completed
diagnostics and identify files that could not be checked in the native artifact.
The benchmark checks
that an incompatible return type is reported and that the corrected version is clean.

## Vacuum

Catalog `2026.12.25` pins Vacuum `0.43.0` by release checksum and the
OpenAPI reference bundler separately. References must resolve to JSON or YAML
files in the selected checkout. The scanner disables native file and network
reference lookup. It retains original line numbers for self-contained specs.
Findings on bundled specs use the entry file and JSON path. A reference that
cannot be safely resolved produces an operational failure.

## Frizbee

The catalog pins the Frizbee `0.1.12` release by archive checksum. The adapter
runs Frizbee's read-only JSON inventory on staged workflows and action metadata.
It reports references that use an action tag or branch or a Docker action image
without a digest. The inventory runs without resolving any references over the network.
Seeded fixtures use mutable references, and held-out fixtures use immutable forms.

## KICS

KICS `2.2.2` runs from a digest-pinned Linux x64 image. The container uses a
read-only source snapshot and filesystem, bounded CPU and memory, and no network.
The adapter stages Terraform, Docker, Kubernetes, Compose, Serverless, and
CloudFormation files it can identify locally. It retains the query name and ID,
severity, and original path and line from native JSON. The benchmark exercises
an S3 bucket without its accompanying controls and a clean Terraform resource.

## Syft

Syft `1.57.2` inventories packages declared in staged manifests and lockfiles.
The adapter retains component names, versions, ecosystems, catalogers, and
manifest locations. Its benchmark compares components against a known inventory
without creating risk findings from package presence. This producer covers source
manifests. The shipping-image SBOM uses its existing producer.

## TFLint

TFLint `0.66.0` applies its bundled recommended Terraform rules to staged
module directories using a trusted configuration. The benchmark exercises an
unused variable in a nested module and a clean nested module. The producer retains
rule, severity, and source location. Separate cloud-provider plugins require pinned
rulesets and their own fixtures.

## tfsec

Standalone tfsec `1.28.14` runs bundled policies on staged Terraform without
remote module downloads. Its benchmark exercises a bucket missing security
controls and a clean module. Evidence retains the rule, severity, and original
source location independently of Trivy findings.

## Grype

Grype `0.122.1` matches components from the staged Syft source SBOM against
Anchore's public advisory database. The adapter retains the database schema and
build time, along with advisory IDs, manifest locations, and severity. The
seeded and held-out evaluations share one temporary database cache so repeat
runs use the same advisory data. This producer covers source manifests.

## PMD

PMD `7.30.0` applies bundled Java error-prone and security rules and Kotlin
best-practice rules to staged source. The benchmark checks an erroneous Java
string comparison and clean Java and Kotlin files. The adapter retains
rule priorities and source locations without executing the project's build.

## Pa11y

Pa11y `10.0.0` runs HTML_CodeSniffer against the reviewed loopback preview.
Its browser denies requests outside that origin. The benchmark serves seeded
and clean HTML documents on loopback. Evidence preserves rule IDs and issue
types without retaining captured DOM or page content. The adapter checks npm package integrity and applies a reviewed one-import patch to use the MIT-licensed merge dependency.

## ScanCode Toolkit

ScanCode Toolkit `33.0.0` inventories licenses and package metadata in a bounded
source snapshot. It uses an isolated tool installation and does not install or
build the scanned project. The benchmark checks an MIT license, a package manifest,
and a clean control. Inventories retain SPDX expressions and package locations.

## ktlint and Detekt

ktlint 1.8.0 checks standard Kotlin formatting in lint-only mode. Detekt 1.23.8
runs built-in Kotlin source rules without loading a project build or classpath.
Each producer has its own API channel and a checksum-pinned upstream JVM archive.
The adapter stages only Kotlin files, reports immutable source locations and
native rule identifiers, and omits source snippets. Detekt uses the SARIF
reporter and ktlint uses its JSON reporter. The limits are 3,500 files, 55 MB of
staged code, and a four-minute scanner execution per tool.

The benchmarks exercise an operator-spacing violation for ktlint and an empty
function block for Detekt. Both clean controls use a minimal Kotlin function.
Projects without committed Kotlin source report both channels as inapplicable.

The harness is the reproducible evidence source. A candidate is rolled back or withheld
when any threshold fails, a parser loses determinism, credentials become necessary,
the exact pin cannot be installed, native evidence exceeds its bound, or license review
changes. New corpora must add cases without weakening existing expectations.

## CSP Evaluator

CSP Evaluator 1.1.8 passively reviews content security policies declared in HTML
meta elements. The package archive is SHA-512 verified against its npm release
identity. The adapter discovers HTML from the selected source, runs the library
offline without loading the page, and records rule IDs, recognized directives,
severity, and source location. It omits full policy text, source values, nonces,
and diagnostic excerpts. An HTML revision without a policy reports
NOT_APPLICABLE. This producer covers static meta policies. HTTP response headers
and policies generated at build or runtime need a separate input path.

The fixture repeats a policy with rule 301 and compares it with a restrictive
held-out policy. Input limits are 256 documents, 1 MB per document, 128 policies,
and 16 KiB per policy. Each engine run has a 30-second timeout.

## Pytype per-file timeout recovery

Pytype first runs the full checker on each staged Python file. A file with two
full-check timeouts or missing native reports is retried in upstream quick mode. Quick
mode approximates type inference. The native report names every file checked this
way, preserves its diagnostics, and identifies any files that remain unchecked.
An unchecked file produces an operational failure with retained partial evidence.
