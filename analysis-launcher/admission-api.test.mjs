import test from 'node:test';
import assert from 'node:assert/strict';
import {admissionApi,channelChoices,resolveTarget} from './admission-api.mjs';

class Failure extends Error{constructor(status,message,code){super(message);this.status=status;this.code=code;}}
const repository={id:42,full_name:'Acme/outside-registry',default_branch:'main'};
const sha=value=>value.repeat(40);

test('outside-registry target canary resolves default, branch, PR, and exact commit server-side',async()=>{
 const github=async path=>{
  if(path.endsWith('/branches/main'))return{commit:{sha:sha('a')}};
  if(path.endsWith('/branches/feature%2Fsafe'))return{commit:{sha:sha('b')}};
  if(path.endsWith('/commits/'+sha('c')))return{sha:sha('c')};
  if(path.endsWith('/pulls/7'))return{number:7,state:'open',title:'safe',draft:false,head:{sha:sha('d'),ref:'feature/pr',repo:{id:42}},base:{sha:sha('e'),ref:'main',repo:{id:42}}};
  throw new Error(`unexpected path ${path}`);
 };
 const defaults=await resolveTarget(repository,{kind:'default'},'token',github,Failure);
 assert.deepEqual(defaults.resolved_selection,{kind:'branch',ref:'main'});
 assert.equal(defaults.target_sha,sha('a'));
 assert.equal((await resolveTarget(repository,{kind:'branch',ref:'feature/safe'},'token',github,Failure)).target_sha,sha('b'));
 assert.equal((await resolveTarget(repository,{kind:'commit',ref:sha('c')},'token',github,Failure)).target_sha,sha('c'));
 const pr=await resolveTarget(repository,{kind:'pr',ref:'7'},'token',github,Failure);
 assert.equal(pr.pr_context.number,7);
 assert.equal(pr.pr_context.head_repository_id,42);
 assert.equal(pr.pr_context.head_branch,'feature/pr');
});

test('outside-registry target canary rejects fork PRs and commit lookalikes',async()=>{
 const fork=async()=>({number:8,state:'open',head:{sha:sha('a'),ref:'feature',repo:{id:99}},base:{sha:sha('b'),ref:'main',repo:{id:42}}});
 await assert.rejects(resolveTarget(repository,{kind:'pr',ref:'8'},'token',fork,Failure),error=>error.code==='pull_request_not_admitted');
 const moved=async()=>({sha:sha('f')});
 await assert.rejects(resolveTarget(repository,{kind:'commit',ref:sha('c')},'token',moved,Failure),error=>error.code==='revision_unavailable');
});

test('private repository usage tiers remain an organization guardrail',()=>{
 const project={enabled_scanners:['ext-governed-ai-reviewer'],profile:{mode:'code-analysis-dashboard'}};
 const profile={capabilities:['repository']};
 const policy={private_repo_usage_tiers:['free_oss','copyleft'],ai_default_enabled:true,default_enabled_channels:[],mandatory_scanner_channels:[]};
 const [choice]=channelChoices(project,profile,policy,{private:true});
 assert.equal(choice.selectable,false);
 assert.equal(choice.blocker,'usage_tier');
 assert.match(choice.reason,/does not allow commercial_or_byok/i);
});

test('admission facade honors explicit tenant denials before any GitHub call',async()=>{
  const calls=[],helpers={Failure,github:async()=>{calls.push('github');throw new Error('must not be reached');}};
  const request=path=>new Request(`https://worker.example${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  for(const path of ['/api/admission/preview','/api/admission/launch'])await assert.rejects(()=>admissionApi(request(path),{},{token:'t',user_id:1,login:'u',tenant_launch_allowed:false},helpers),error=>error.status===403&&error.code==='role_forbidden');
  await assert.rejects(()=>admissionApi(request('/api/admission/lifecycle'),{},{token:'t',user_id:1,login:'u',tenant_launch_allowed:true,tenant_onboard_allowed:false},helpers),error=>error.status===403&&error.code==='role_forbidden');
  assert.deepEqual(calls,[]);
});
