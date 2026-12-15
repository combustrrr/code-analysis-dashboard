import {compareCodePoints,detectedCapabilities} from './profile-policy.mjs';

export const REPO_PROFILE_RULES={
  schema_version:'repo-profile-rules-v1',version:'2026.12.2',digest:'7058ba22f4eeb0bf15756d1943917e9d9890b74e3a18dd4f12ee492563eab4d7',
  excluded_directories:['.git','.next','.pytest_cache','.mypy_cache','.ruff_cache','.tox','.venv','build','coverage','dist','node_modules','vendor','venv'],
  languages:{'c-cpp':['.c','.cc','.cpp','.cxx','.h','.hpp'],css:['.css','.scss','.sass','.less'],dotnet:['.cs','.fs','.vb'],go:['.go'],html:['.html','.htm','.xhtml'],javascript:['.js','.jsx','.mjs','.cjs'],jvm:['.java','.kt','.kts','.scala'],php:['.php'],python:['.py','.pyi'],ruby:['.rb'],rust:['.rs'],shell:['.sh','.bash','.zsh','.ksh'],sql:['.sql'],typescript:['.ts','.tsx']},
  package_managers:{cargo:['Cargo.toml','Cargo.lock'],composer:['composer.json','composer.lock'],dotnet:['packages.lock.json','Directory.Packages.props'],go:['go.mod','go.sum'],gradle:['build.gradle','build.gradle.kts','gradle.lockfile'],maven:['pom.xml'],npm:['package.json','package-lock.json','npm-shrinkwrap.json'],pip:['pyproject.toml','setup.py','setup.cfg','requirements.txt','requirements-dev.txt','requirements-test.txt','Pipfile','Pipfile.lock','poetry.lock','uv.lock'],pnpm:['pnpm-lock.yaml','pnpm-workspace.yaml'],rubygems:['Gemfile','Gemfile.lock'],yarn:['yarn.lock']},
  frameworks:{Angular:['@angular/core'],AutoGen:['autogen','pyautogen'],'ASP.NET':['microsoft.aspnetcore'],CrewAI:['crewai'],Django:['django'],FastAPI:['fastapi'],Flask:['flask'],LangChain:['langchain'],LangGraph:['langgraph'],Laravel:['laravel/framework'],'Next.js':['next'],n8n:['n8n'],'OpenAI Agents':['openai-agents','openai_agents'],React:['react','react-dom'],'Ruby on Rails':['rails'],Spring:['spring-boot','org.springframework'],Svelte:['svelte'],Vue:['vue'],Vite:['vite']},
  tool_configs:{CodeQL:['codeql-config.yml','codeql-config.yaml'],EditorConfig:['.editorconfig'],ESLint:['.eslintrc','.eslintrc.json','.eslintrc.js','.eslintrc.cjs','eslint.config.js','eslint.config.mjs','eslint.config.cjs'],'GitHub Dependabot':['dependabot.yml','dependabot.yaml'],Hadolint:['.hadolint.yaml','.hadolint.yml'],Prettier:['.prettierrc','.prettierrc.json','prettier.config.js','prettier.config.mjs'],Pyright:['pyrightconfig.json'],'Ruff/Python tooling':['pyproject.toml','ruff.toml','.ruff.toml'],Semgrep:['.semgrep.yml','.semgrep.yaml'],Sonar:['sonar-project.properties'],Stylelint:['.stylelintrc','.stylelintrc.json','stylelint.config.js','stylelint.config.mjs'],TypeScript:['tsconfig.json']},
};

const MAX_FILES=200000,MAX_EVIDENCE=100,MAX_MANIFESTS=64,MAX_MANIFEST_BYTES=1000000,MAX_AGENT_SOURCE_PATHS=50;
const compare=compareCodePoints;
const safePath=value=>typeof value==='string'&&value.length>0&&value.length<=4096&&!value.includes('\\')&&!value.includes('\0')&&!value.startsWith('/')&&!value.split('/').includes('..');
const basename=path=>path.split('/').at(-1)||path;
const excluded=path=>path.split('/').some(part=>REPO_PROFILE_RULES.excluded_directories.includes(part));
const evidence=(paths)=>[...new Set(paths)].sort(compare).slice(0,MAX_EVIDENCE);

export function manifestEntries(entries){
  const names=new Set(Object.values(REPO_PROFILE_RULES.package_managers).flat());
  return entries.filter(row=>row.type==='blob'&&safePath(row.path)&&!excluded(row.path)&&(names.has(basename(row.path))||/\.(?:json|ya?ml)$/i.test(row.path))&&Number(row.size||0)<=MAX_MANIFEST_BYTES).sort((a,b)=>(a.path==='.code-analysis.yml'?-1:0)-(b.path==='.code-analysis.yml'?-1:0)||compare(a.path,b.path)).slice(0,MAX_MANIFESTS);
}

function infrastructure(paths,texts){
  const result={dockerfiles:[],compose:[],kubernetes:[],terraform:[],cloudformation:[],helm:[]};
  const hasYamlValue=(text,key,prefix='')=>String(text).split('\n').some(line=>{
    const normalized=line.endsWith('\r')?line.slice(0,-1):line,trimmed=normalized.trimStart(),marker=`${key}:`;
    return trimmed.startsWith(marker)&&(!prefix||trimmed.slice(marker.length).trimStart().startsWith(prefix));
  });
  for(const path of paths){
    const name=basename(path),lower=path.toLowerCase(),text=String(texts[path]||'');
    if(name==='Dockerfile'||name.startsWith('Dockerfile.'))result.dockerfiles.push(path);
    if(/(^|\/)(docker-compose|compose)\.ya?ml$/i.test(path))result.compose.push(path);
    if(/\.tf(?:\.json)?$/i.test(path))result.terraform.push(path);
    if(/(^|\/)Chart\.ya?ml$/i.test(path)||lower.includes('/charts/'))result.helm.push(path);
    if(/\.ya?ml$/i.test(path)&&((hasYamlValue(text,'apiVersion')||hasYamlValue(text,'kind'))||/(^|\/)(k8s|kubernetes|manifests)\//i.test(path)))result.kubernetes.push(path);
    if((/\.ya?ml$|\.json$/i.test(path))&&(text.includes('AWSTemplateFormatVersion')||hasYamlValue(text,'Type','AWS::')))result.cloudformation.push(path);
  }
  return Object.fromEntries(Object.entries(result).map(([key,value])=>[key,evidence(value)]));
}

function ci(paths){
  const rows=[];
  const add=(provider,values)=>{const configs=evidence(values);if(configs.length)rows.push({provider,configs});};
  add('GitHub Actions',paths.filter(path=>/^\.github\/workflows\/.*\.ya?ml$/i.test(path)));
  add('GitLab CI',paths.filter(path=>basename(path)==='.gitlab-ci.yml'));
  add('Azure Pipelines',paths.filter(path=>/^azure-pipelines.*\.ya?ml$/i.test(basename(path))));
  add('CircleCI',paths.filter(path=>/^\.circleci\/config\.ya?ml$/i.test(path)));
  add('Jenkins',paths.filter(path=>basename(path)==='Jenkinsfile'));
  return rows;
}

export function repoProfile(entries,{profile={},manifest_text={},source={}}={}){
  if(!Array.isArray(entries)||entries.length>MAX_FILES)throw new Error('Immutable repository profile inventory is invalid.');
  const files=entries.filter(row=>row?.type==='blob'&&safePath(row.path)).map(row=>({path:row.path,size:Number.isSafeInteger(row.size)&&row.size>=0?row.size:0})).sort((a,b)=>compare(a.path,b.path));
  if(files.length!==entries.filter(row=>row?.type==='blob').length)throw new Error('Immutable repository profile contains an unsafe path.');
  const paths=files.map(row=>row.path),included=files.filter(row=>!excluded(row.path)),languageBytes=new Map(),languageEvidence=new Map();
  let totalBytes=0,excludedBytes=0,classifiedBytes=0;
  for(const row of files){totalBytes+=row.size;if(excluded(row.path)){excludedBytes+=row.size;continue;}const suffix=/\.[^./]+$/.exec(basename(row.path).toLowerCase())?.[0];const language=Object.entries(REPO_PROFILE_RULES.languages).find(([,extensions])=>extensions.includes(suffix))?.[0];if(language){languageBytes.set(language,(languageBytes.get(language)||0)+row.size);if(!languageEvidence.has(language))languageEvidence.set(language,[]);languageEvidence.get(language).push(row.path);classifiedBytes+=row.size;}}
  const languages=[...languageBytes].sort((a,b)=>b[1]-a[1]||compare(a[0],b[0])).map(([name,bytes])=>({name,bytes,byte_ratio_ppm:classifiedBytes?Math.floor(bytes*1000000/classifiedBytes):0,evidence:evidence(languageEvidence.get(name)||[])}));
  if(languages.length&&classifiedBytes)languages[languages.length-1].byte_ratio_ppm+=1000000-languages.reduce((sum,row)=>sum+row.byte_ratio_ppm,0);
  const managers=[];
  for(const [name,names] of Object.entries(REPO_PROFILE_RULES.package_managers)){const manifests=evidence(paths.filter(path=>names.includes(basename(path))));if(manifests.length)managers.push({name,manifests,lockfiles:manifests.filter(path=>/lock|shrinkwrap/i.test(basename(path)))});}
  const frameworks=[];
  for(const [name,tokens] of Object.entries(REPO_PROFILE_RULES.frameworks)){const hits=evidence(Object.entries(manifest_text).filter(([,text])=>tokens.some(token=>String(text).toLowerCase().includes(token.toLowerCase()))).map(([path])=>path));if(hits.length)frameworks.push({name,evidence:hits});}
  const tooling=[];
  for(const [tool,names] of Object.entries(REPO_PROFILE_RULES.tool_configs)){const configs=evidence(paths.filter(path=>names.includes(basename(path))));if(configs.length)tooling.push({tool,configs});}
  const capabilityInventory=detectedCapabilities(paths,profile);
  const infra=infrastructure(paths,manifest_text);
  if(infra.kubernetes.length&&!capabilityInventory.capabilities.includes('surface:kubernetes')){capabilityInventory.capabilities.push('surface:kubernetes');capabilityInventory.evidence['surface:kubernetes']=infra.kubernetes;}
  if(infra.cloudformation.length&&!capabilityInventory.capabilities.includes('surface:cloudformation')){capabilityInventory.capabilities.push('surface:cloudformation');capabilityInventory.evidence['surface:cloudformation']=infra.cloudformation;}
  if(infra.cloudformation.length&&!capabilityInventory.capabilities.includes('artifact:cloudformation')){capabilityInventory.capabilities.push('artifact:cloudformation');capabilityInventory.evidence['artifact:cloudformation']=infra.cloudformation;}
  const agentFrameworks=new Set(['AutoGen','CrewAI','LangChain','LangGraph','n8n','OpenAI Agents']),agentEvidence=evidence(frameworks.filter(row=>agentFrameworks.has(row.name)).flatMap(row=>row.evidence));
  if(agentEvidence.length&&!capabilityInventory.capabilities.includes('surface:agentic-workflow')){capabilityInventory.capabilities.push('surface:agentic-workflow');capabilityInventory.evidence['surface:agentic-workflow']=agentEvidence;}
  if(frameworks.some(row=>['React','Vue','Angular','Svelte','Next.js','Vite'].includes(row.name))&&!capabilityInventory.capabilities.includes('surface:ui')){capabilityInventory.capabilities.push('surface:ui');capabilityInventory.evidence['surface:ui']=['dependency-manifest'];}
  capabilityInventory.capabilities.sort(compare);
  const limitations=[];if(files.some(row=>row.size===0))limitations.push('One or more Git tree entries did not expose a byte size; their language byte contribution is zero.');
  return {schema_version:'repo-profile-v1',rules:{schema_version:REPO_PROFILE_RULES.schema_version,version:REPO_PROFILE_RULES.version,digest:REPO_PROFILE_RULES.digest},source,inventory:{file_count:files.length,total_bytes:totalBytes,classified_language_bytes:classifiedBytes,unclassified_bytes:Math.max(0,totalBytes-excludedBytes-classifiedBytes),excluded_bytes:excludedBytes,truncated:false},languages,package_managers:managers,frameworks,infrastructure:infra,ci:ci(paths),tooling,capabilities:capabilityInventory.capabilities,capability_evidence:capabilityInventory.evidence,limitations};
}

export function agentContext(profile){
  const evidence=profile.languages.map(row=>row.evidence||[]),source_paths=[];
  for(let index=0;source_paths.length<MAX_AGENT_SOURCE_PATHS&&evidence.some(paths=>index<paths.length);index++)for(const paths of evidence){if(index<paths.length)source_paths.push(paths[index]);if(source_paths.length===MAX_AGENT_SOURCE_PATHS)break;}
  return {schema_version:'agent-context-v1',source:profile.source,rules:profile.rules,languages:profile.languages.map(({name,bytes,byte_ratio_ppm})=>({name,bytes,byte_ratio_ppm})),source_paths,package_managers:profile.package_managers,frameworks:profile.frameworks,infrastructure:profile.infrastructure,ci:profile.ci,tooling:profile.tooling,capabilities:profile.capabilities,limitations:profile.limitations};
}

export function analysisPlan(channels,profile,requested=null){
  const selected=new Set(requested||channels.filter(channel=>channel.default_selected&&channel.selectable).map(channel=>channel.id));
  const lane=channel=>({id:channel.id,layer:channel.layer,status:channel.status,selected:selected.has(channel.id),required_capabilities:channel.required_capabilities||[],reason:channel.reason||null,producer_lane:channel.group});
  const advisory=channel=>channel.id==='coderabbit-ai-advisory'||channel.evidence_source==='AI_ADVISORY';
  return {schema_version:'analysis-plan-v1',phase_2a:{method:'deterministic-scanners',lanes:channels.filter(channel=>!advisory(channel)).map(lane)},phase_2b:{method:'governed-agent-context',agent_context:agentContext(profile),lanes:channels.filter(advisory).map(lane)}};
}
