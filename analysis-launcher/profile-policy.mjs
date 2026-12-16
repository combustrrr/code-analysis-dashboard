// Pure repository-profile policy. Keep discovery and validation independent from routing.

export function capabilityExcludedPathPrefixes(profile={}) {
  const values=profile.capability_excluded_path_prefixes||[];
  const path=value=>typeof value==='string'&&value.length>1&&value.length<=512&&value.endsWith('/')&&!value.includes('\\')&&!value.includes(':')&&!value.startsWith('/')&&!value.split('/').includes('..');
  if(!Array.isArray(values)||values.length>32||values.some(value=>!path(value))||new Set(values).size!==values.length)throw new Error('Capability exclusions must be unique bounded repository-relative directory prefixes.');
  return values;
}

export const capabilityPathExcluded=(path,profile={})=>capabilityExcludedPathPrefixes(profile).some(prefix=>path.startsWith(prefix));

export function validatePortableProfile(profile) {
  const path = p => typeof p === 'string' && p.length > 0 && !p.includes('\\') && !p.includes(':') && !p.startsWith('/') && !p.split('/').includes('..');
  const frontendFields=['javascript_install_command','javascript_test_command','frontend_build_command','frontend_preview_command','frontend_preview_url','frontend_lighthouse_budgets'];
  if (!profile || !['portable','code-analysis-dashboard'].includes(profile.mode) || Object.keys(profile).some(k => !['mode', 'python_root', 'javascript_root', 'commands', 'capability_excluded_path_prefixes', ...frontendFields].includes(k))) throw new Error('Use the reviewed Code Analysis Dashboard profile with explicit paths and command adapters.');
  capabilityExcludedPathPrefixes(profile);
  for (const key of ['python_root', 'javascript_root']) if (key in profile && !path(profile[key])) throw new Error('Profile paths must stay inside the repository.');
  const commands = profile.commands || {};
  if (typeof commands !== 'object' || Array.isArray(commands)) throw new Error('Commands must be an object.');
  for (const [channel, command] of Object.entries(commands)) {
    if (!['eslint', 'typescript', 'coverage', 'atheris', 'schemathesis', 'pyright'].includes(channel) || !command || Object.keys(command).some(k => !['argv', 'cwd', 'install', 'output'].includes(k)) || !path(command.cwd || '.') || ('output' in command && !path(command.output))) throw new Error('Invalid command adapter or source path.');
    if (command.install && !Array.isArray(command.install)) throw new Error('Installation commands must be argument arrays.');
    for (const argv of [command.argv, ...(command.install || [])]) if (!Array.isArray(argv) || !argv.length || argv.length > 100 || argv.some(x => typeof x !== 'string' || !x || x.length > 4096 || x.includes('\0'))) throw new Error('Commands must be bounded argument arrays.');
  }
  const present=frontendFields.filter(key=>key in profile);
  if(present.length&&present.length!==frontendFields.length)throw new Error('Portable frontend scanning requires the complete reviewed profile.');
  for(const key of ['javascript_install_command','javascript_test_command','frontend_build_command','frontend_preview_command'])if(key in profile&&(!Array.isArray(profile[key])||!profile[key].length||profile[key].length>16||profile[key].some(value=>typeof value!=='string'||!value||value.includes('\0'))))throw new Error('Invalid frontend command.');
  if('frontend_preview_url' in profile&&!/^http:\/\/127\.0\.0\.1:\d{2,5}\/$/.test(profile.frontend_preview_url))throw new Error('Invalid frontend preview URL.');
  if('frontend_lighthouse_budgets' in profile){const budgets=profile.frontend_lighthouse_budgets,keys=['performance','accessibility','lcp_ms','cls'];if(!budgets||Object.keys(budgets).sort().join(',')!==[...keys].sort().join(',')||keys.some(key=>typeof budgets[key]!=='number'||budgets[key]<0))throw new Error('Invalid frontend Lighthouse budgets.');}
}

export function detectedProfile(paths) {
  const manifests = paths.filter(p => /(^|\/)(package.json|pyproject.toml|requirements[^/]*\.txt|Cargo.toml|go.mod|pom.xml|build.gradle)$/.test(p));
  const languageRoots = extension => {
    const roots = new Set(['.']);
    for (const path of paths) {
      if (!extension.test(path)) continue;
      const parts = path.split('/');
      parts.pop();
      for (let index = 1; index <= parts.length && roots.size < 100; index++) {
        roots.add(parts.slice(0, index).join('/'));
      }
      if (roots.size === 100) break;
    }
    return [...roots].sort((a, b) => a === '.' ? -1 : b === '.' ? 1 : a.localeCompare(b));
  };
  const profile = {mode: 'portable'};
  if (paths.some(p => p.endsWith('.py'))) profile.python_root = '.';
  if (paths.some(p => /\.[cm]?[jt]sx?$/.test(p))) profile.javascript_root = '.';
  const capabilities=detectedCapabilities(paths,profile);
  return {
    profile,
    capabilities,
    detected_manifests: manifests,
    dockerfiles: paths.filter(p => /(^|\/)Dockerfile(?:\.[^/]*)?$/.test(p)),
    language_roots: {
      python: languageRoots(/\.py$/),
      javascript: languageRoots(/\.[cm]?[jt]sx?$/),
    },
    notice: 'Portable scanners can run immediately. Language build, test, fuzzing and vendor adapters require reviewed repository configuration.',
  };
}

export function compareCodePoints(left, right) {
  let index = 0;
  while (index < left.length && index < right.length) {
    const first = left.codePointAt(index);
    const second = right.codePointAt(index);
    if (first !== second) return first - second;
    index += first > 0xFFFF ? 2 : 1;
  }
  return left.length - right.length;
}

export function detectedCapabilities(paths,profile={}){
  if(!Array.isArray(paths)||paths.length>200000||paths.some(path=>typeof path!=='string'||path.length>4096||path.includes('\0')))throw new Error('Immutable source capability inventory is invalid.');
  paths=paths.filter(path=>!capabilityPathExcluded(path,profile));
  const evidence=new Map([['repository',new Set(['.'])]]),add=(name,path)=>{if(!evidence.has(name))evidence.set(name,new Set());if(evidence.get(name).size<100)evidence.get(name).add(path);};
  // Match the checkout detector's first 100 paths in Unicode code-point order.
  for(const path of [...paths].sort(compareCodePoints)){
    const name=path.split('/').at(-1)||path;
    if(/\.py$/i.test(path)){add('language:python',path);add('language:any-codeql',path);}
    if(/\.(?:[cm]?[jt]sx?)$/i.test(path)){add('language:javascript-typescript',path);add('language:any-codeql',path);}
    if(/\.tsx?$/i.test(path))add('language:typescript',path);
    if(/\.(?:jsx|tsx)$/.test(path))add('artifact:jsx-source',path);
    if(name==='package-lock.json'||name==='npm-shrinkwrap.json')add('artifact:npm-lockfile',path);
    if(name==='composer.lock')add('artifact:composer-lockfile',path);
    if(name==='Gemfile.lock')add('artifact:gem-lockfile',path);
    if(/\.toml$/i.test(path))add('artifact:toml',path);
    if(/\.html?$/i.test(path))add('artifact:html-document',path);
    if(/(?:^|\/)(?:gnu)?makefile$/i.test(path)||/\.(?:mk|make)$/i.test(path))add('artifact:makefile',path);
    if(/(?:^|\/)\.env\.(?:example|sample|template|dist)$/.test(path))add('artifact:dotenv-template',path);
    if(/(?:^|\/)\.editorconfig$/.test(path))add('artifact:editorconfig',path);
    if(/\.(?:md|markdown)$/i.test(path))add('language:markdown',path);
    if(/\.(?:md|markdown|html?)$/i.test(path))add('artifact:link-document',path);
    if(/\.go$/i.test(path)){add('language:go',path);add('language:any-codeql',path);}
    if(/\.rs$/i.test(path)){add('language:rust',path);add('language:any-codeql',path);}
    if(/\.(?:java|kt|kts)$/i.test(path)){add('language:jvm',path);add('language:any-codeql',path);}
    if(/\.kts?$/i.test(path))add('language:kotlin',path);
    if(/\.rb$/i.test(path)){add('language:ruby',path);add('language:any-codeql',path);}
    if(/\.php$/i.test(path)){add('language:php',path);add('language:any-codeql',path);}
    if(/\.(?:cs|fs)$/i.test(path)){add('language:dotnet',path);add('language:any-codeql',path);}
    if(/\.(?:sh|bash|zsh|ksh)$/i.test(path))add('language:shell',path);
    if(/\.(?:c|h|cc|cpp|cxx|hpp)$/i.test(path)){add('language:c-cpp',path);add('language:any-codeql',path);}
    if(/\.css$/i.test(path)){add('language:css',path);add('language:any-codeql',path);}
    if(/\.x?html?$/i.test(path)){add('language:html',path);add('language:any-codeql',path);}
    if(/\.sql$/i.test(path)){add('language:sql',path);add('language:any-codeql',path);}
    if(/(^|\/)(?:Cargo\.(?:toml|lock)|Gemfile(?:\.lock)?|Pipfile(?:\.lock)?|composer\.(?:json|lock)|go\.(?:mod|sum)|gradle\.lockfile|package(?:-lock)?\.json|pnpm-lock\.yaml|poetry\.lock|pyproject\.toml|requirements[^/]*\.txt|setup\.(?:cfg|py)|uv\.lock|yarn\.lock)$/.test(path))add('artifact:dependency-manifest',path);
    if(/(^|\/)(?:requirements[^/]*\.txt|pyproject\.toml|setup\.py|Pipfile|poetry\.lock|uv\.lock)$/.test(path))add('build:pip',path);
    if(/(^|\/)(?:package\.json|package-lock\.json|pnpm-lock\.yaml|yarn\.lock)$/.test(path))add('build:npm',path);
    if(/(^|\/)(?:package-lock\.json|pnpm-lock\.yaml|yarn\.lock)$/.test(path))add('artifact:lockfile',path);
    if(/(^|\/)Cargo\.(?:toml|lock)$/.test(path))add('build:cargo',path);
    if(/(^|\/)go\.(?:mod|sum)$/.test(path))add('build:go',path);
    if(/(^|\/)(?:pom\.xml|build\.gradle(?:\.kts)?|gradle\.lockfile)$/.test(path))add('build:jvm',path);
    if(/(^|\/)Dockerfile(?:\.[^/]*)?$/.test(path)){add('artifact:dockerfile',path);add('surface:container',path);}
    if(/(^|\/)(?:docker-compose|compose)\.ya?ml$/.test(path))add('surface:container',path);
    if(/^\.github\/workflows\/.*\.ya?ml$/.test(path))add('surface:github-actions',path);
    if(/\.tf(?:\.json)?$/i.test(path)){
      add('artifact:terraform',path);
      add('surface:iac',path);
    }
    if(/(^|\/)serverless\.ya?ml$/.test(path))add('surface:iac',path);
    if(/\.ya?ml$/.test(path))add('surface:yaml',path);
    const lowerPath=path.toLowerCase();
    if(name==='ansible.cfg'||`/${lowerPath}`.includes('/roles/')||`/${lowerPath}`.includes('/playbooks/'))add('artifact:ansible',path);
    if(/\.(?:bin|ckpt|h5|joblib|keras|npy|npz|onnx|pkl|pickle|pt|pth|safetensors)$/i.test(path))add('artifact:ml-model',path);
    if(lowerPath==='.code-analysis/shipping-images.json')add('artifact:shipping-image',path);
    if(lowerPath==='.code-analysis/signed-containers.json')add('artifact:signed-container',path);
    if(lowerPath==='.code-analysis/slsa-targets.json'||/\.intoto\.jsonl?$/.test(lowerPath))add('artifact:provenance',path);
    if(/(^|\/)(?:openapi|swagger)\.(?:json|ya?ml)$/i.test(path))add('api:openapi',path);
    if(/\.(?:graphql|gql)$/.test(path))add('api:graphql',path);
    if(/\.(?:pkl|pickle|joblib|pt|pth|bin|npy|npz)$/i.test(path))add('artifact:pickle-model',path);
    if(/(^|\/)(?:mcp\.json|mcp\.ya?ml)$/.test(path)||path.split('/').includes('.mcp')){add('surface:mcp',path);add('surface:agentic-workflow',path);}
  }
  const commands=profile?.commands&&typeof profile.commands==='object'?profile.commands:{};
  const frontend=['frontend_build_command','frontend_preview_command','frontend_preview_url','frontend_lighthouse_budgets'].every(key=>key in profile);
  if(frontend){add('configured:frontend-profile','trusted-project-profile');if(evidence.has('language:javascript-typescript'))add('surface:ui','trusted-project-profile');}
  if('coverage' in commands||profile.python_test_command)add('runtime:python-tests','trusted-project-profile');
  if('atheris' in commands)add('runtime:python-fuzz-target','trusted-project-profile');
  if('schemathesis' in commands||profile.openapi_url)add('api:openapi','trusted-project-profile');
  const dockerCount=[...(evidence.get('artifact:dockerfile')||[])].length;if(profile.mode==='agentic-soc'&&dockerCount>=2)add('artifact:shipping-image','trusted-project-profile');
  const names=[...evidence.keys()].sort(compareCodePoints);
  return{schema_version:'source-capabilities-v1',capabilities:names,evidence:Object.fromEntries(names.map(name=>[name,[...evidence.get(name)].sort(compareCodePoints)])),file_count:paths.length};
}
