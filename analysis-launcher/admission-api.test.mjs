import test from 'node:test';
import assert from 'node:assert/strict';
import {admissionApi,channelChoices,resolveTarget} from './admission-api.mjs';
import {installationAllowed} from './authorization-policy.mjs';
import {AiGovernanceStore} from './ai-governance.mjs';
import {createAdmission} from './repository-admission.mjs';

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

test('admission facade binds every route to the active organization installation allowlist before any dependency is touched',async()=>{
 const touched=[],spy=name=>async()=>{touched.push(name);throw new Error(`${name} must not be reached`);};
 const helpers={Failure,json:Response.json,github:spy('github'),githubGraphql:spy('githubGraphql'),githubRequest:spy('githubRequest'),installationToken:spy('installationToken'),onboardingStore:spy('onboardingStore'),serviceToken:spy('serviceToken'),queue:spy('queue'),aiGovernance:spy('aiGovernance'),pages:spy('pages'),wakeCoordinator:spy('wakeCoordinator'),seal:spy('seal'),unseal:spy('unseal')};
 const base={token:'t',user_id:1,login:'u',organization_id:'org-code-analysis-dashboard',github_installation_ids:[9]},post=(path,value)=>new Request(`https://worker.example${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)}),get=path=>new Request(`https://worker.example${path}`);
 const denied=installation=>[post('/api/admission/lifecycle',{installation_id:installation,repository_id:7,operation:'delete'}),post('/api/admission/preview',{installation_id:installation,repository_id:7,selection:{kind:'default'}}),post('/api/admission/launch',{installation_id:installation,repository_id:7}),get(`/api/admission/status?installation_id=${installation}&repository_id=7`),get(`/api/admission/targets?installation_id=${installation}&repository_id=7`),get(`/api/admission/activity?installation_id=${installation}&repository_id=7&request_id=11111111-1111-4111-8111-111111111111`)];
 for(const installation of [10,'10',0,-9,9.5,true,null,'9abc','09',' 9','9 ','1e1',Number.MAX_SAFE_INTEGER+1,undefined])for(const request of denied(installation))await assert.rejects(()=>admissionApi(request,{},base,helpers),error=>error.status===403&&error.code==='organization_installation_scope_required',`installation ${String(installation)} ${request.method} ${new URL(request.url).pathname}`);
 for(const session of [{...base,github_installation_ids:undefined},{...base,github_installation_ids:[]},{...base,organization_id:undefined},{...base,organization_id:null},{...base,github_installation_ids:'9'}])for(const request of denied(9))await assert.rejects(()=>admissionApi(request,{},session,helpers),error=>error.status===403&&error.code==='organization_installation_scope_required');
 assert.deepEqual(touched,[]);
 const reached=[];await assert.rejects(()=>admissionApi(get('/api/admission/status?installation_id=9&repository_id=7'),{},base,{...helpers,github:async path=>{reached.push(path);return {id:2,login:'other'};}}),error=>error.status===401&&error.code==='session_identity_changed');
 assert.deepEqual(reached,['user']);
 assert.equal(await admissionApi(get('/api/admission/unknown?installation_id=10'),{},base,helpers),null);
});
test('installationAllowed accepts only a safe positive integer present in the active organization allowlist',()=>{
 const session={organization_id:'org-a',github_installation_ids:[9,12]};
 assert.equal(installationAllowed(session,9),true);assert.equal(installationAllowed(session,'12'),true);
 for(const value of [10,'10',0,'0','09',true,null,undefined,{},[9],'9.0',-9,NaN])assert.equal(installationAllowed(session,value),false,String(value));
 assert.equal(installationAllowed({github_installation_ids:[9]},9),false);assert.equal(installationAllowed(undefined,9),false);
});

test('revoke and delete succeed for a repository that never stored a BYOK key',async()=>{
 const values=new Map(),storage={get:key=>values.get(key),put:(key,value)=>values.set(key,value),transaction:fn=>fn(storage)},vault=new AiGovernanceStore({storage},{});
 const installation={id:9,account:{id:1,login:'u',type:'User'}},live={...repository,permissions:{pull:true,admin:true}},actor={id:1,login:'u'};
 const admission=await createAdmission({installation,repository:live,actor,policy:{revision:1},profile:{digest:'a'.repeat(64)},setup:{schema_version:'setup-pr-receipt-v1'}});
 const github=async path=>path==='user'?actor:path.startsWith('user/installations?')?{installations:[installation]}:path.startsWith('user/installations/')?{repositories:[live]}:live;
 const helpers={Failure,json:Response.json,github,queue:async()=>Response.json({}),onboardingStore:async(_,path)=>Response.json(path==='/admission/get'?{admission}:{}),
  aiGovernance:(tenant_id,path,body)=>vault.fetch(new Request(`https://ai-governance${path}`,{method:'POST',body:JSON.stringify(body)}))};
 for(const operation of ['revoke','delete']){
  const response=await admissionApi(new Request('https://worker.example/api/admission/lifecycle',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({installation_id:9,repository_id:42,operation})}),{},{token:'t',user_id:1,login:'u',organization_id:'org-acme',github_installation_ids:[9]},helpers);
  assert.equal(response.status,200,operation);
 }
});
