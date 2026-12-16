import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {agentContext,manifestEntries,profileEntries,repoProfile,REPO_PROFILE_RULES} from './repo-profiler.mjs';
import {validatePortableProfile} from './profile-policy.mjs';

test('embedded repository profile rules match the reviewed rules document',async()=>{
  const bytes=await readFile(new URL('../config/code-analysis/repo-profile-rules.json',import.meta.url));
  const canonical=bytes.toString('utf8').replace(/\r\n/g,'\n');
  assert.equal(createHash('sha256').update(canonical).digest('hex'),REPO_PROFILE_RULES.digest);
});

test('repository profile reports deterministic byte ratios and architecture evidence',()=>{
  const entries=[
    {type:'blob',path:'backend/main.py',size:75,sha:'1'},
    {type:'blob',path:'web/app.tsx',size:25,sha:'2'},
    {type:'blob',path:'web/package.json',size:40,sha:'3'},
    {type:'blob',path:'.github/workflows/ci.yml',size:10,sha:'4'},
    {type:'blob',path:'deploy/pod.yaml',size:20,sha:'5'},
    {type:'blob',path:'deploy/template.yaml',size:30,sha:'6'},
    {type:'blob',path:'vendor/ignored.py',size:100,sha:'7'},
  ];
  const profile=repoProfile(entries,{profile:{mode:'portable'},manifest_text:{'web/package.json':'{"dependencies":{"react":"19"}}','deploy/pod.yaml':'apiVersion: v1\r\nkind: Pod\r\n','deploy/template.yaml':'Resources:\n  Bucket:\n    Type: AWS::S3::Bucket\n'},source:{repository_id:7,full_name:'owner/repo',sha:'a'.repeat(40)}});
  assert.deepEqual(profile.languages.map(row=>[row.name,row.bytes,row.byte_ratio_ppm]),[['python',75,750000],['typescript',25,250000]]);
  assert.equal(profile.inventory.excluded_bytes,100);
  assert.deepEqual(profile.frameworks,[{name:'React',evidence:['web/package.json']}]);
  assert.deepEqual(profile.ci,[{provider:'GitHub Actions',configs:['.github/workflows/ci.yml']}]);
  assert.deepEqual(profile.infrastructure.kubernetes,['deploy/pod.yaml']);
  assert.deepEqual(profile.infrastructure.cloudformation,['deploy/template.yaml']);
  assert.ok(profile.capabilities.includes('surface:ui'));
  assert.equal(profile.rules.digest,REPO_PROFILE_RULES.digest);
  assert.equal(agentContext(profile).languages[0].evidence,undefined);
});

test('manifest fetch selection is bounded and excludes generated dependency trees',()=>{
  const entries=[{type:'blob',path:'package.json',size:12},{type:'blob',path:'k8s/app.yaml',size:20},{type:'blob',path:'config/catalog.json',size:20},{type:'blob',path:'node_modules/x/package.json',size:4}];
  assert.deepEqual(manifestEntries(entries).map(row=>row.path),['package.json']);
  assert.deepEqual(profileEntries(entries).map(row=>row.path),['package.json','k8s/app.yaml']);
});

test('repository policy remains inside the bounded manifest batch',()=>{
  const entries=Array.from({length:80},(_,index)=>({type:'blob',path:`manifests/${String(index).padStart(3,'0')}.yaml`,size:20}));
  entries.push({type:'blob',path:'.code-analysis.yml',size:100});
  const selected=profileEntries(entries).map(row=>row.path);
  assert.equal(selected.length,64);
  assert.equal(selected[0],'.code-analysis.yml');
});

test('incidental agent names in catalogs rules docs and arbitrary metadata are ignored',()=>{
  const entries=[
    {type:'blob',path:'config/code-analysis/proposal-tool-catalog.json',size:200},
    {type:'blob',path:'config/code-analysis/repo-profile-rules.json',size:200},
    {type:'blob',path:'.github/semgrep-rules/frameworks.yaml',size:200},
    {type:'blob',path:'docs/agent-frameworks.md',size:200},
    {type:'blob',path:'generated/metadata.json',size:200},
  ];
  const manifest_text=Object.fromEntries(entries.map(row=>[row.path,'{"examples":["autogen","crewai","langchain","n8n"]}']));
  const profile=repoProfile(entries,{manifest_text});
  assert.deepEqual(manifestEntries(entries),[]);
  assert.equal(profile.frameworks.some(row=>['AutoGen','CrewAI','LangChain','n8n'].includes(row.name)),false);
  assert.equal(profile.capabilities.includes('surface:agentic-workflow'),false);
});

test('structured dependencies and MCP configuration prove agent capability consistently',()=>{
  const entries=[
    {type:'blob',path:'web/package.json',size:80},
    {type:'blob',path:'services/requirements-agent.txt',size:40},
    {type:'blob',path:'.mcp/config.json',size:20},
  ];
  const profile=repoProfile(entries,{manifest_text:{
    'web/package.json':'{"description":"n8n is only documentation","dependencies":{"crewai":"1"}}',
    'services/requirements-agent.txt':'langchain==1.0\n',
    '.mcp/config.json':'{"mcpServers":{}}',
  }});
  assert.ok(profile.frameworks.some(row=>row.name==='CrewAI'));
  assert.ok(profile.frameworks.some(row=>row.name==='LangChain'));
  assert.ok(profile.capabilities.includes('surface:agentic-workflow'));
  assert.ok(profile.capabilities.includes('surface:mcp'));
  assert.deepEqual(profile.capability_evidence['surface:agentic-workflow'],['.mcp/config.json','services/requirements-agent.txt','web/package.json']);
});

test('scanner benchmark fixtures do not admit repository capabilities',()=>{
  const entries=[
    {type:'blob',path:'app.py',size:20},
    {type:'blob',path:'tests/scanner_benchmark/held-out/cpp/safe.c',size:20},
    {type:'blob',path:'tests/scanner_benchmark/held-out/cloudformation/template.yaml',size:50},
    {type:'blob',path:'tests/scanner_benchmark/held-out/models/clean.pkl',size:20},
    {type:'blob',path:'tests/scanner_benchmark/held-out/openapi/openapi.yaml',size:20},
  ];
  const reviewedProfile={mode:'code-analysis-dashboard',capability_excluded_path_prefixes:['tests/scanner_benchmark/','tests/scanner_fixtures/']};
  const profile=repoProfile(entries,{profile:reviewedProfile,manifest_text:{
    'tests/scanner_benchmark/held-out/cloudformation/template.yaml':'Resources:\n  Bucket:\n    Type: AWS::S3::Bucket\n',
    'tests/scanner_benchmark/held-out/openapi/openapi.yaml':'openapi: 3.1.0\n',
  }});
  for(const capability of ['language:c-cpp','artifact:cloudformation','artifact:ml-model','api:openapi']){
    assert.equal(profile.capabilities.includes(capability),false);
  }
  assert.deepEqual(profile.languages.map(row=>row.name),['python']);
  assert.match(profile.limitations[0],/4 file\(s\) were excluded/);
});

test('fixture-shaped paths remain visible without a reviewed project exclusion',()=>{
  const entries=[
    {type:'blob',path:'tests/scanner_fixtures/model.pkl',size:20},
    {type:'blob',path:'tests/scanner_fixtures/Dockerfile',size:20},
    {type:'blob',path:'vendor/native.c',size:20},
  ];
  const profile=repoProfile(entries,{profile:{mode:'portable'}});
  for(const capability of ['artifact:ml-model','artifact:dockerfile','language:c-cpp'])assert.ok(profile.capabilities.includes(capability));
});

test('reviewed exclusions are applied before the bounded manifest selection',()=>{
  const entries=Array.from({length:64},(_,index)=>({type:'blob',path:`tests/scanner_benchmark/${String(index).padStart(3,'0')}.yaml`,size:20}));
  entries.push({type:'blob',path:'package.json',size:20});
  const profile={mode:'code-analysis-dashboard',capability_excluded_path_prefixes:['tests/scanner_benchmark/']};
  assert.deepEqual(profileEntries(entries,profile).map(row=>row.path),['package.json']);
});

test('reviewed capability exclusions reject traversal and ambiguous prefixes',()=>{
  for(const prefixes of [['../source/'],['tests/','tests/'],['tests']]){
    assert.throws(()=>validatePortableProfile({mode:'portable',capability_excluded_path_prefixes:prefixes}),/Capability exclusions/);
  }
});

test('repository profile rejects unsafe paths',()=>{
  assert.throws(()=>repoProfile([{type:'blob',path:'../secret.py',size:1}]),/unsafe path/);
});
