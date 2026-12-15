import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {agentContext,manifestEntries,repoProfile,REPO_PROFILE_RULES} from './repo-profiler.mjs';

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
  const entries=[{type:'blob',path:'package.json',size:12},{type:'blob',path:'deploy/app.yaml',size:20},{type:'blob',path:'node_modules/x/package.json',size:4}];
  assert.deepEqual(manifestEntries(entries).map(row=>row.path),['deploy/app.yaml','package.json']);
});

test('repository policy remains inside the bounded manifest batch',()=>{
  const entries=Array.from({length:80},(_,index)=>({type:'blob',path:`manifests/${String(index).padStart(3,'0')}.yaml`,size:20}));
  entries.push({type:'blob',path:'.code-analysis.yml',size:100});
  const selected=manifestEntries(entries).map(row=>row.path);
  assert.equal(selected.length,64);
  assert.equal(selected[0],'.code-analysis.yml');
});

test('repository profile rejects unsafe paths',()=>{
  assert.throws(()=>repoProfile([{type:'blob',path:'../secret.py',size:1}]),/unsafe path/);
});
