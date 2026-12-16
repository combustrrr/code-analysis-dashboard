import {capabilityPathExcluded,compareCodePoints,detectedCapabilities} from './profile-policy.mjs';

export const REPO_PROFILE_RULES={
  schema_version:'repo-profile-rules-v1',version:'2026.12.3',digest:'d3d323f79ea67fc67a3c12cf2df5a50ee3d2a5fac712260542ea89ce586b91db',
  excluded_directories:['.git','.next','.pytest_cache','.mypy_cache','.ruff_cache','.tox','.venv','build','coverage','dist','node_modules','vendor','venv'],
  languages:{'c-cpp':['.c','.cc','.cpp','.cxx','.h','.hpp'],css:['.css','.scss','.sass','.less'],dotnet:['.cs','.fs','.vb'],go:['.go'],html:['.html','.htm','.xhtml'],javascript:['.js','.jsx','.mjs','.cjs'],jvm:['.java','.kt','.kts','.scala'],php:['.php'],python:['.py','.pyi'],ruby:['.rb'],rust:['.rs'],shell:['.sh','.bash','.zsh','.ksh'],sql:['.sql'],typescript:['.ts','.tsx']},
  package_managers:{cargo:['Cargo.toml','Cargo.lock'],composer:['composer.json','composer.lock'],dotnet:['packages.lock.json','Directory.Packages.props'],go:['go.mod','go.sum'],gradle:['build.gradle','build.gradle.kts','gradle.lockfile'],maven:['pom.xml'],npm:['package.json','package-lock.json','npm-shrinkwrap.json'],pip:['pyproject.toml','setup.py','setup.cfg','requirements.txt','requirements-dev.txt','requirements-test.txt','Pipfile','Pipfile.lock','poetry.lock','uv.lock'],pnpm:['pnpm-lock.yaml','pnpm-workspace.yaml'],rubygems:['Gemfile','Gemfile.lock'],yarn:['yarn.lock']},
  frameworks:{Angular:['@angular/core'],AutoGen:['autogen','pyautogen'],'ASP.NET':['microsoft.aspnetcore'],CrewAI:['crewai'],Django:['django'],FastAPI:['fastapi'],Flask:['flask'],LangChain:['langchain'],LangGraph:['langgraph'],Laravel:['laravel/framework'],'Next.js':['next'],n8n:['n8n'],'OpenAI Agents':['openai-agents','openai_agents'],React:['react','react-dom'],'Ruby on Rails':['rails'],Spring:['spring-boot','org.springframework'],Svelte:['svelte'],Vue:['vue'],Vite:['vite']},
  capability_dependencies:{'surface:agentic-workflow':['@modelcontextprotocol/sdk','autogen','crewai','langchain','langgraph','mcp','n8n','openai-agents','pyautogen'],'surface:mcp':['@modelcontextprotocol/sdk','mcp'],'surface:ui':['@angular/core','next','react','react-dom','svelte','vite','vue']},
  tool_configs:{CodeQL:['codeql-config.yml','codeql-config.yaml'],EditorConfig:['.editorconfig'],ESLint:['.eslintrc','.eslintrc.json','.eslintrc.js','.eslintrc.cjs','eslint.config.js','eslint.config.mjs','eslint.config.cjs'],'GitHub Dependabot':['dependabot.yml','dependabot.yaml'],Hadolint:['.hadolint.yaml','.hadolint.yml'],Prettier:['.prettierrc','.prettierrc.json','prettier.config.js','prettier.config.mjs'],Pyright:['pyrightconfig.json'],'Ruff/Python tooling':['pyproject.toml','ruff.toml','.ruff.toml'],Semgrep:['.semgrep.yml','.semgrep.yaml'],Sonar:['sonar-project.properties'],Stylelint:['.stylelintrc','.stylelintrc.json','stylelint.config.js','stylelint.config.mjs'],TypeScript:['tsconfig.json']},
};

const MAX_FILES=200000,MAX_EVIDENCE=100,MAX_MANIFESTS=64,MAX_MANIFEST_BYTES=1000000,MAX_AGENT_SOURCE_PATHS=50;
const compare=compareCodePoints;
const safePath=value=>typeof value==='string'&&value.length>0&&value.length<=4096&&!value.includes('\\')&&!value.includes('\0')&&!value.startsWith('/')&&!value.split('/').includes('..');
const basename=path=>path.split('/').at(-1)||path;
const excluded=path=>path.split('/').some(part=>REPO_PROFILE_RULES.excluded_directories.includes(part));
const evidence=(paths)=>[...new Set(paths)].sort(compare).slice(0,MAX_EVIDENCE);
const dependencyManifest=path=>{
  const names=new Set(Object.values(REPO_PROFILE_RULES.package_managers).flat()),name=basename(path);
  return names.has(name)||/^requirements[^/]*\.txt$/.test(name);
};
const mcpConfig=path=>/^(?:mcp\.json|mcp\.ya?ml)$/i.test(basename(path))||path.split('/').includes('.mcp');
const contentPriority=path=>{
  const name=basename(path).toLowerCase(),parts=new Set(path.toLowerCase().split('/'));
  if(path==='.code-analysis.yml')return 0;
  if(dependencyManifest(path)||mcpConfig(path))return 1;
  if(['docker-compose.yml','docker-compose.yaml','compose.yml','compose.yaml','chart.yml','chart.yaml','template.yml','template.yaml','template.json'].includes(name))return 2;
  if(/\.(?:json|ya?ml)$/i.test(path)&&['k8s','kubernetes','manifests','cloudformation','cfn','roles','playbooks'].some(part=>parts.has(part)))return 2;
  if(/\.ya?ml$/i.test(path))return 3;
  return null;
};
const dependencyName=value=>{
  const name=String(value||'').trim().split(/[<>=!~\[ ;]/,1)[0].toLowerCase().replaceAll('_','-');
  return /^(?:@[a-z0-9._-]+\/)?[a-z0-9][a-z0-9._/-]*$/.test(name)?name:'';
};
const objectKeys=(value,field)=>value&&typeof value[field]==='object'&&!Array.isArray(value[field])?Object.keys(value[field]):[];

export function dependencyNames(path,text){
  const name=basename(path),result=new Set(),add=value=>{const normalized=dependencyName(value);if(normalized)result.add(normalized);};
  try{
    if(['package.json','package-lock.json','npm-shrinkwrap.json'].includes(name)){
      const value=JSON.parse(String(text));
      for(const field of ['dependencies','devDependencies','peerDependencies','optionalDependencies'])for(const dependency of objectKeys(value,field))add(dependency);
      if(value.packages&&typeof value.packages==='object'&&!Array.isArray(value.packages))for(const [packagePath,entry] of Object.entries(value.packages)){
        if(packagePath.startsWith('node_modules/'))add(packagePath.slice('node_modules/'.length));
        for(const field of ['dependencies','devDependencies','peerDependencies','optionalDependencies'])for(const dependency of objectKeys(entry,field))add(dependency);
      }
      return result;
    }
    if(name==='Pipfile.lock'){
      const value=JSON.parse(String(text));for(const field of ['default','develop'])for(const dependency of objectKeys(value,field))add(dependency);return result;
    }
    if(/^requirements[^/]*\.txt$/.test(name)){
      for(const line of String(text).split(/\r?\n/)){const trimmed=line.trim();if(trimmed&&!trimmed.startsWith('#')&&!trimmed.startsWith('-'))add(trimmed);}return result;
    }
    if(['pyproject.toml','Pipfile','poetry.lock'].includes(name)){
      let section='',dependencyArray=false;
      for(const raw of String(text).split(/\r?\n/)){
        const line=raw.replace(/\s+#.*$/,'').trim();if(!line)continue;
        if(dependencyArray){for(const match of line.matchAll(/["']([^"']+)["']/g))add(match[1]);if(line.includes(']'))dependencyArray=false;continue;}
        const heading=/^\[\[?([^\]]+)\]\]?$/.exec(line);if(heading){section=heading[1];continue;}
        const assignment=/^([A-Za-z0-9_.@/-]+)\s*=\s*(.*)$/.exec(line);if(!assignment)continue;
        if(name==='poetry.lock'&&section==='package'&&assignment[1]==='name'){for(const match of assignment[2].matchAll(/["']([^"']+)["']/g))add(match[1]);continue;}
        if(name==='Pipfile'&&['packages','dev-packages'].includes(section)){add(assignment[1]);continue;}
        if(name==='pyproject.toml'&&(section==='tool.poetry.dependencies'||/^tool\.poetry\.group\..+\.dependencies$/.test(section))){add(assignment[1]);continue;}
        if(name==='pyproject.toml'&&(section==='project'&&assignment[1]==='dependencies'||section.startsWith('project.optional-dependencies'))){for(const match of assignment[2].matchAll(/["']([^"']+)["']/g))add(match[1]);dependencyArray=assignment[2].includes('[')&&!assignment[2].includes(']');}
      }
    }
  }catch{return new Set();}
  return result;
}

export function manifestEntries(entries,profile={}){
  return entries.filter(row=>row.type==='blob'&&safePath(row.path)&&!excluded(row.path)&&!capabilityPathExcluded(row.path,profile)&&(dependencyManifest(row.path)||mcpConfig(row.path))&&Number(row.size||0)<=MAX_MANIFEST_BYTES).sort((a,b)=>compare(a.path,b.path)).slice(0,MAX_MANIFESTS);
}

export function profileEntries(entries,profile={}){
  return entries.filter(row=>row.type==='blob'&&safePath(row.path)&&!excluded(row.path)&&!capabilityPathExcluded(row.path,profile)&&contentPriority(row.path)!==null&&Number(row.size||0)<=MAX_MANIFEST_BYTES).sort((a,b)=>contentPriority(a.path)-contentPriority(b.path)||compare(a.path,b.path)).slice(0,MAX_MANIFESTS);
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
  const profileIncluded=files.filter(row=>!capabilityPathExcluded(row.path,profile)),paths=profileIncluded.map(row=>row.path),languageBytes=new Map(),languageEvidence=new Map();
  let totalBytes=0,excludedBytes=0,classifiedBytes=0;
  for(const row of files){totalBytes+=row.size;if(excluded(row.path)||capabilityPathExcluded(row.path,profile)){excludedBytes+=row.size;continue;}const suffix=/\.[^./]+$/.exec(basename(row.path).toLowerCase())?.[0];const language=Object.entries(REPO_PROFILE_RULES.languages).find(([,extensions])=>extensions.includes(suffix))?.[0];if(language){languageBytes.set(language,(languageBytes.get(language)||0)+row.size);if(!languageEvidence.has(language))languageEvidence.set(language,[]);languageEvidence.get(language).push(row.path);classifiedBytes+=row.size;}}
  const languages=[...languageBytes].sort((a,b)=>b[1]-a[1]||compare(a[0],b[0])).map(([name,bytes])=>({name,bytes,byte_ratio_ppm:classifiedBytes?Math.floor(bytes*1000000/classifiedBytes):0,evidence:evidence(languageEvidence.get(name)||[])}));
  if(languages.length&&classifiedBytes)languages[languages.length-1].byte_ratio_ppm+=1000000-languages.reduce((sum,row)=>sum+row.byte_ratio_ppm,0);
  const managers=[];
  for(const [name,names] of Object.entries(REPO_PROFILE_RULES.package_managers)){const manifests=evidence(paths.filter(path=>names.includes(basename(path))));if(manifests.length)managers.push({name,manifests,lockfiles:manifests.filter(path=>/lock|shrinkwrap/i.test(basename(path)))});}
  const manifestDependencies=Object.fromEntries(Object.entries(manifest_text).filter(([path])=>!capabilityPathExcluded(path,profile)&&dependencyManifest(path)).map(([path,text])=>[path,dependencyNames(path,text)]));
  const frameworks=[];
  for(const [name,tokens] of Object.entries(REPO_PROFILE_RULES.frameworks)){const normalized=new Set(tokens.map(token=>token.toLowerCase().replaceAll('_','-'))),hits=evidence(Object.entries(manifestDependencies).filter(([,dependencies])=>[...dependencies].some(token=>normalized.has(token))).map(([path])=>path));if(hits.length)frameworks.push({name,evidence:hits});}
  const tooling=[];
  for(const [tool,names] of Object.entries(REPO_PROFILE_RULES.tool_configs)){const configs=evidence(paths.filter(path=>names.includes(basename(path))));if(configs.length)tooling.push({tool,configs});}
  const capabilityInventory=detectedCapabilities(paths,profile);
  const infra=infrastructure(paths,manifest_text);
  if(infra.kubernetes.length&&!capabilityInventory.capabilities.includes('surface:kubernetes')){capabilityInventory.capabilities.push('surface:kubernetes');capabilityInventory.evidence['surface:kubernetes']=infra.kubernetes;}
  if(infra.cloudformation.length&&!capabilityInventory.capabilities.includes('surface:cloudformation')){capabilityInventory.capabilities.push('surface:cloudformation');capabilityInventory.evidence['surface:cloudformation']=infra.cloudformation;}
  if(infra.cloudformation.length&&!capabilityInventory.capabilities.includes('artifact:cloudformation')){capabilityInventory.capabilities.push('artifact:cloudformation');capabilityInventory.evidence['artifact:cloudformation']=infra.cloudformation;}
  for(const [capability,tokens] of Object.entries(REPO_PROFILE_RULES.capability_dependencies)){
    const expected=new Set(tokens),hits=evidence(Object.entries(manifestDependencies).filter(([,dependencies])=>[...dependencies].some(token=>expected.has(token))).map(([path])=>path));
    if(hits.length){if(!capabilityInventory.capabilities.includes(capability))capabilityInventory.capabilities.push(capability);capabilityInventory.evidence[capability]=evidence([...(capabilityInventory.evidence[capability]||[]),...hits]);}
  }
  capabilityInventory.capabilities.sort(compare);
  const limitations=[];if(files.some(row=>row.size===0))limitations.push('One or more Git tree entries did not expose a byte size; their language byte contribution is zero.');if(profileIncluded.length!==files.length)limitations.push(`${files.length-profileIncluded.length} file(s) were excluded by the reviewed project capability profile.`);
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
