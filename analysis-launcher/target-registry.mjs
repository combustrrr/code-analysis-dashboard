import proposalCatalog from '../config/code-analysis/proposal-tool-catalog.json' with {type:'json'};

export const EXECUTION_REPOSITORY = 'combustrrr/code-analysis-dashboard';
export const EXECUTION_REPOSITORY_ID = 1360051890;
export const CONFIGURED_TARGETS = [
  { id: '1278177697', repository_id: 1278177697, repository: 'combustrrr/Agentic-Kibana', relationship: 'observer', branch: 'Testing', native_feedback: false },
  { id: '1360051890', repository_id: 1360051890, repository: EXECUTION_REPOSITORY, relationship: 'connected', branch: 'main', native_feedback: false },
];
export const SUPPORTED_SCANNERS = ['atheris','bandit','checkov','codeql','coderabbit-ai-advisory','coverage','eslint','ext-actionlint','ext-agentic-radar','ext-ansible-lint','ext-axe-accessibility','ext-basedpyright','ext-biome','ext-bundler-audit','ext-cargo-audit','ext-cfn-lint','ext-cfn-nag','ext-checkmake','ext-clippy','ext-composer-audit','ext-conftest','ext-cosign-verify','ext-cppcheck','ext-credential-digger','ext-csp-evaluator','ext-depcheck','ext-dependency-cruiser','ext-deptry','ext-detect-secrets','ext-detekt','ext-dlint','ext-dockle','ext-dodgy','ext-dotenv-linter','ext-editorconfig-checker','ext-eslint-jsx-a11y','ext-fawltydeps','ext-fickling','ext-flake8-bugbear','ext-flawfinder','ext-frizbee','ext-frontend-build','ext-frontend-tests','ext-git-secrets','ext-github-security-advisories','ext-gitlint','ext-gosec','ext-governed-ai-reviewer','ext-govulncheck','ext-grype','ext-html-validate','ext-htmlhint','ext-import-linter','ext-interrogate','ext-jscpd','ext-kics','ext-knip','ext-ktlint','ext-kube-linter','ext-kube-score','ext-kubeaudit','ext-kubent','ext-kubescape','ext-lighthouse-ui','ext-lizard','ext-lockfile-lint','ext-lychee','ext-madge','ext-markdownlint','ext-modelscan','ext-mypy','ext-nosey-parker','ext-npm-audit','ext-nu-html-checker','ext-oxlint','ext-pa11y','ext-phpstan','ext-picklescan','ext-pip-audit','ext-pluto','ext-pmd','ext-polaris','ext-poutine','ext-psalm','ext-pylint','ext-pytype','ext-retirejs','ext-rubocop','ext-scancode','ext-secretlint','ext-shellcheck','ext-slsa-verifier','ext-spectral','ext-sqlfluff','ext-staticcheck','ext-stylelint','ext-syft','ext-tach','ext-talisman','ext-taplo','ext-terrascan','ext-tflint','ext-tfsec','ext-type-coverage','ext-vacuum','ext-vale','ext-whispers','ext-yamllint','github-actions-security','github-secret-protection-posture','gitleaks','hadolint','openssf-scorecard','osv','owasp-iac-secrets','owasp-js','pyright','radon','ruff','sbom-license-provenance','schemathesis','semgrep','shipping-image-cves','snyk','sonarqube-cloud','trivy','typescript','vulture','xenon'];
export const VENDOR_SCANNERS = new Set(['coderabbit-ai-advisory','ext-governed-ai-reviewer','github-secret-protection-posture','snyk','sonarqube-cloud']);
export const UNAVAILABLE_SCANNER_REASONS = Object.freeze(Object.fromEntries(
  Object.entries(proposalCatalog.channel_contracts)
    .filter(([,contract])=>contract.security_quarantine?.state==='fail_closed')
    .map(([channel,contract])=>[channel,contract.security_quarantine.reason]),
));
export const UNAVAILABLE_SCANNERS = new Set(Object.keys(UNAVAILABLE_SCANNER_REASONS));
export const SCANNER_GROUPS = [['eslint','typescript'],['radon','xenon'],['shipping-image-cves','sbom-license-provenance']];
export const BASELINE_SCANNERS = new Set(['checkov','ext-detect-secrets','ext-github-security-advisories','ext-yamllint','github-secret-protection-posture','gitleaks','openssf-scorecard','owasp-iac-secrets','semgrep','snyk','sonarqube-cloud','trivy']);
export const SCANNER_CAPABILITIES = {
  atheris:['runtime:python-fuzz-target'],bandit:['language:python'],codeql:['language:any-codeql'],
  'coderabbit-ai-advisory':['target:pull-request'],coverage:['runtime:python-tests'],eslint:['language:javascript-typescript'],
  'ext-pa11y':['surface:ui','configured:frontend-profile'],
  'ext-actionlint':['surface:github-actions'],'ext-axe-accessibility':['surface:ui','configured:frontend-profile'],
  'ext-basedpyright':['language:python'],'ext-biome':['language:javascript-typescript'],'ext-deptry':['build:pip'],
  'ext-dlint':['language:python'],'ext-dodgy':['language:python'],
  'ext-fawltydeps':['build:pip'],'ext-fickling':['artifact:pickle-model'],'ext-jscpd':['repository'],
  'ext-flake8-bugbear':['language:python'],'ext-interrogate':['language:python'],
  'ext-depcheck':['build:npm'],'ext-madge':['language:javascript-typescript'],
  'ext-dependency-cruiser':['language:javascript-typescript'],'ext-type-coverage':['language:typescript'],
  'ext-taplo':['artifact:toml'],
  'ext-gitlint':['repository'],
  'ext-governed-ai-reviewer':['repository'],
  'ext-credential-digger':['repository'],'ext-whispers':['repository'],
  'ext-agentic-radar':['surface:agentic-workflow'],'ext-ansible-lint':['artifact:ansible'],
  'ext-cfn-nag':['artifact:cloudformation'],'ext-dockle':['artifact:shipping-image'],
  'ext-kubeaudit':['surface:kubernetes'],'ext-kubent':['surface:kubernetes'],
  'ext-kubescape':['surface:kubernetes'],'ext-terrascan':['surface:iac'],
  'ext-modelscan':['artifact:ml-model'],'ext-cosign-verify':['artifact:signed-container'],
  'ext-slsa-verifier':['artifact:provenance'],
  'ext-clippy':['language:rust'],'ext-cargo-audit':['language:rust'],
  'ext-staticcheck':['language:go'],'ext-gosec':['language:go'],'ext-govulncheck':['language:go'],
  'ext-phpstan':['language:php'],'ext-psalm':['language:php'],
  'ext-composer-audit':['language:php','artifact:composer-lockfile'],
  'ext-rubocop':['language:ruby'],'ext-bundler-audit':['language:ruby','artifact:gem-lockfile'],
  'ext-cppcheck':['language:c-cpp'],
  'ext-nu-html-checker':['artifact:html-document'],'ext-csp-evaluator':['artifact:html-document'],
  'ext-checkmake':['artifact:makefile'],
  'ext-dotenv-linter':['artifact:dotenv-template'],
  'ext-editorconfig-checker':['artifact:editorconfig'],
  'ext-eslint-jsx-a11y':['artifact:jsx-source'],
  'ext-npm-audit':['artifact:npm-lockfile'],
  'ext-vale':['language:markdown'],
  'ext-lychee':['artifact:link-document'],
  'ext-kube-linter':['surface:yaml'],
  'ext-kube-score':['surface:yaml'],
  'ext-pluto':['surface:yaml'],
  'ext-polaris':['surface:yaml'],
  'ext-conftest':['surface:yaml'],
  'ext-htmlhint':['language:html'],'ext-stylelint':['language:css'],'ext-html-validate':['language:html'],
  'ext-sqlfluff':['language:sql'],'ext-lizard':['repository'],
  'ext-flawfinder':['language:c-cpp'],'ext-cfn-lint':['surface:cloudformation'],
  'ext-knip':['build:npm'],'ext-lockfile-lint':['artifact:lockfile'],'ext-markdownlint':['repository'],'ext-mypy':['language:python'],
  'ext-oxlint':['language:javascript-typescript'],'ext-picklescan':['artifact:pickle-model'],'ext-pylint':['language:python'],
  'ext-frontend-build':['surface:ui','configured:frontend-profile'],'ext-frontend-tests':['surface:ui','configured:frontend-profile'],
  'ext-lighthouse-ui':['surface:ui','configured:frontend-profile'],'ext-pip-audit':['build:pip'],
  'ext-retirejs':['language:javascript-typescript'],'ext-secretlint':['repository'],'ext-shellcheck':['language:shell'],
  'ext-talisman':['repository'],
  'ext-git-secrets':['repository'],
  'ext-nosey-parker':['repository'],
  'ext-tach':['language:python'],
  'ext-import-linter':['language:python'],
  'ext-poutine':['surface:github-actions'],'ext-pmd':['language:jvm'],
  'ext-detekt':['language:kotlin'],'ext-ktlint':['language:kotlin'],
  'ext-spectral':['api:openapi'],
  'ext-vacuum':['api:openapi'],'ext-pytype':['language:python'],'ext-kics':['repository'],'ext-frizbee':['surface:github-actions'],
  'ext-scancode':['repository'],
  'ext-syft':['artifact:dependency-manifest'],'ext-grype':['artifact:dependency-manifest'],'ext-tflint':['artifact:terraform'],'ext-tfsec':['artifact:terraform'],
  'github-actions-security':['surface:github-actions'],hadolint:['artifact:dockerfile'],osv:['artifact:dependency-manifest'],
  'owasp-js':['language:javascript-typescript'],pyright:['language:python'],radon:['language:python'],ruff:['language:python'],
  'sbom-license-provenance':['artifact:shipping-image'],schemathesis:['api:openapi'],
  'shipping-image-cves':['artifact:shipping-image'],typescript:['language:javascript-typescript'],vulture:['language:python'],xenon:['language:python'],
};
const SHA=/^[a-f0-9]{40}$/i,DIGEST=/^[a-f0-9]{64}$/i;
const WORKFLOW_PATHS=['.github/workflows/code-analysis-coordinator.yml','.github/workflows/reusable-source.yml','.github/workflows/reusable-source-full.yml','.github/workflows/reusable-vendor.yml'];

function validWorkflowDefinition(value){
  return value?.schema_version==='workflow-definition-v1'&&SHA.test(value.sha||'')&&DIGEST.test(value.digest||'')&&
    value.workflows&&typeof value.workflows==='object'&&!Array.isArray(value.workflows)&&
    Object.keys(value.workflows).length===WORKFLOW_PATHS.length&&
    WORKFLOW_PATHS.every(path=>DIGEST.test(value.workflows[path]||''));
}

export function validateTargetRegistry(configuration, repository) {
  if (repository.id !== EXECUTION_REPOSITORY_ID || repository.full_name?.toLowerCase() !== EXECUTION_REPOSITORY.toLowerCase() ||
      configuration.execution_repository?.id !== EXECUTION_REPOSITORY_ID || configuration.execution_repository?.full_name?.toLowerCase() !== EXECUTION_REPOSITORY.toLowerCase() ||
      !SHA.test(configuration.tooling_sha||'') || !validWorkflowDefinition(configuration.workflow_definition) ||
      !Array.isArray(configuration.projects) || configuration.projects.length !== CONFIGURED_TARGETS.length) return false;
  const sharedCatalog=[...(configuration.projects[0]?.enabled_scanners||[])].sort((left,right)=>left.localeCompare(right)).join(',');
  const catalogIdentity=configuration.scanner_catalog;
  const membership=[...(catalogIdentity?.baseline_channels||[]),...(catalogIdentity?.extension_channels||[])];
  if(catalogIdentity?.schema_version!=='scanner-catalog-identity-v1'||!/^\d{4}\.\d{1,2}\.\d+$/.test(catalogIdentity.version||'')||
    !DIGEST.test(catalogIdentity.digest||'')||catalogIdentity.channel_count!==membership.length||new Set(membership).size!==membership.length||
    [...membership].sort((left,right)=>left.localeCompare(right)).join(',')!==sharedCatalog)return false;

  return CONFIGURED_TARGETS.every(expected => {
    const project = configuration.projects.find(value => String(value.id) === expected.id);
    return project?.source_repository?.id === expected.repository_id &&
      project.source_repository.full_name?.toLowerCase() === expected.repository.toLowerCase() &&
      project.relationship === expected.relationship &&
      project.preferred_branch === expected.branch &&
      Array.isArray(project.enabled_scanners) &&
      project.enabled_scanners.length > 0 &&
      project.enabled_scanners.every(channel => SUPPORTED_SCANNERS.includes(channel)) &&
      [...project.enabled_scanners].sort((left,right)=>left.localeCompare(right)).join(',') === sharedCatalog &&
      project.deferred_channels && Object.keys(project.deferred_channels).length === 0 &&
      !Object.hasOwn(project, 'fast_scanners') &&
      project.native_feedback_enabled === expected.native_feedback;
  });
}
