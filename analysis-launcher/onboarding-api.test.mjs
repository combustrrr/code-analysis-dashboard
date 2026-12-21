import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {onboardingApi} from './onboarding-api.mjs';
import {workflowDocument} from './onboarding-workflow.mjs';

class Failure extends Error{constructor(status,message,code){super(message);this.status=status;this.code=code;}}
const json=(value,status=200)=>Response.json(value,{status});
const approvedConfiguration=JSON.parse(readFileSync(new URL('../.github/code-analysis/projects.json',import.meta.url),'utf8')),approvedSha=approvedConfiguration.tooling_sha;
const env={ANALYSIS_REPOSITORY:'combustrrr/code-analysis-dashboard',ANALYSIS_REPOSITORY_ID:'1360051890',SESSION_KEY:'test',MAX_ONBOARDING_BYTES:32*1024};
const session={token:'user-token',user_id:73,login:'developer',handle:'h'.repeat(43),organization_id:'org-code-analysis-dashboard',organization_is_seed:true,github_installation_ids:Array.from({length:10},(_,index)=>index+1)};
const installation={id:9,account:{id:73,login:'developer',type:'User'},repository_selection:'selected'};
const repository={id:77,full_name:'developer/example',private:false,archived:false,disabled:false,default_branch:'main',owner:{login:'developer'},permissions:{pull:true,push:true,admin:true}};
const branchSha='b'.repeat(40);
const post=(path,value)=>new Request(`https://worker.example${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
const missing=()=>new Response(JSON.stringify({message:'Not Found'}),{status:404,headers:{'Content-Type':'application/json'}});
const encoded=value=>Buffer.from(value).toString('base64');

function fixture({repositoryOverride=repository,requestResponses={},storedPolicy=null,storedSetup=null,writes=[]}={}){
  const calls=[],tokens=[];
  const github=async(path,token)=>{
    calls.push({path,token});
    if(path==='user')return{id:73,login:'developer'};
    if(path==='user/installations?per_page=100&page=1')return{installations:[installation]};
    if(path==='user/installations/9/repositories?per_page=100&page=1')return{repositories:[repositoryOverride]};
    if(path==='repositories/77')return repositoryOverride;
    if(path==='repos/combustrrr/code-analysis-dashboard')return{id:1360051890,full_name:'combustrrr/code-analysis-dashboard',default_branch:'main'};
    if(path==='repos/combustrrr/code-analysis-dashboard/contents/.github/code-analysis/projects.json?ref=main')return{content:encoded(JSON.stringify(approvedConfiguration))};
    if(path===`repos/${repository.full_name}/branches/main`)return{commit:{sha:branchSha}};
    if(path===`repos/${repository.full_name}/git/trees/${branchSha}?recursive=1`)return{truncated:false,tree:[]};
    throw new Error(`Unexpected GitHub request ${path}`);
  };
  const githubRequest=async(path,token)=>{calls.push({path,token,raw:true});return requestResponses[path]||(path.includes('/pulls?')?json([]):missing());};
  const helpers={Failure,json,github,githubRequest,writes,tokens,
    githubGraphql:async()=>{throw new Error('GraphQL is not expected without manifests');},
    githubWrite:async(repositoryName,operation,token,init)=>{const suffix={'create-ref':'git/refs','write-workflow':'contents/.github/workflows/code-analysis-dashboard.yml','create-pr':'pulls'}[operation],path=`repos/${repositoryName}/${suffix}`;writes.push({path,token,...init,method:{'create-ref':'POST','write-workflow':'PUT','create-pr':'POST'}[operation]});if(operation==='create-ref')return{object:{sha:branchSha}};if(operation==='write-workflow')return{commit:{sha:'c'.repeat(40)}};if(operation==='create-pr')return{number:12,html_url:'https://github.com/developer/example/pull/12',head:{ref:'code-analysis/setup-77'},base:{ref:'main'}};throw new Error(`Unexpected write ${operation}`);},
    installationToken:async(_env,id,repoId,permissions)=>{tokens.push({id,repoId,permissions});return permissions.contents==='write'?'write-token':'read-token';},
    serviceToken:async()=> 'service-token',
    onboardingStore:async(_key,path,body)=>path==='/policy/get'?json({policy:storedPolicy}):path==='/setup/get'?json({setup:storedSetup}):json(body,201),
    seal:async value=>Buffer.from(JSON.stringify(value)).toString('base64url'),
    unseal:async value=>JSON.parse(Buffer.from(value,'base64url').toString()),
  };
  return{helpers,calls,tokens,writes};
}

test('repository discovery is entirely server-derived and preserves installation scope',async()=>{
  const f=fixture(),response=await onboardingApi(new Request('https://worker.example/api/onboarding/repositories'),env,session,f.helpers),payload=await response.json();
  assert.equal(response.status,200);assert.equal(payload.installations[0].id,9);assert.equal(payload.installations[0].repositories[0].full_name,'developer/example');assert.equal(payload.installations[0].can_manage_policy,true);assert.equal(JSON.stringify(payload).includes('user-token'),false);
});

test('repository discovery stays within the explicit Worker subrequest budget',async()=>{
  const calls=[],installations=Array.from({length:11},(_,index)=>({...installation,id:index+1}));
  const github=async path=>{calls.push(path);if(path==='user')return{id:73,login:'developer'};if(path==='user/installations?per_page=100&page=1')return{installations};if(/^user\/installations\/\d+\/repositories\?per_page=100&page=1$/.test(path))return{repositories:[]};throw new Error(`Unexpected ${path}`);};
  const response=await onboardingApi(new Request('https://worker.example/api/onboarding/repositories'),env,session,{...fixture().helpers,github}),payload=await response.json();
  assert.equal(payload.installation_inventory_truncated,true);assert.equal(payload.installations.length,10);assert.equal(calls.length,12);assert.equal(calls.some(path=>path.includes('/11/repositories')),false);
});

test('cross-installation or non-admin repository preview fails before a token is minted',async()=>{
  const f=fixture();
  await assert.rejects(()=>onboardingApi(post('/api/onboarding/preview',{installation_id:10,repository_id:77}),env,session,f.helpers),error=>error.status===403&&error.code==='repository_admin_required');
  const noAdmin=fixture({repositoryOverride:{...repository,permissions:{pull:true,push:true,admin:false}}});
  await assert.rejects(()=>onboardingApi(post('/api/onboarding/preview',{installation_id:9,repository_id:77}),env,session,noAdmin.helpers),error=>error.status===403&&error.code==='repository_admin_required');
  assert.equal(f.tokens.length+noAdmin.tokens.length,0);
});

test('private repository profiling requires explicit consent before token minting',async()=>{
  const privateRepository={...repository,private:true},f=fixture({repositoryOverride:privateRepository});
  await assert.rejects(()=>onboardingApi(post('/api/onboarding/preview',{installation_id:9,repository_id:77,private_repository_consent:false}),env,session,f.helpers),error=>error.status===400&&error.code==='private_repository_consent_required');
  assert.equal(f.tokens.length,0);
});
test('onboarding rejects a GitHub installation outside the active organization allowlist',async()=>{const restricted={...session,github_installation_ids:[9]};const f=fixture();await assert.rejects(()=>onboardingApi(post('/api/onboarding/preview',{installation_id:10,repository_id:77}),env,restricted,f.helpers),error=>error.status===403&&error.code==='organization_installation_scope_required');});

test('an explicit tenant onboarding denial is honored before any GitHub call, for every onboarding route',async()=>{const denied={...session,tenant_onboard_allowed:false};for(const [method,path] of [['GET','/api/onboarding/repositories'],['GET','/api/onboarding/policy?installation_id=10'],['POST','/api/onboarding/policy'],['POST','/api/onboarding/preview'],['POST','/api/onboarding/setup-pr']]){const f=fixture();const request=method==='GET'?new Request(`https://worker.example${path}`):post(path,{installation_id:10,repository_id:77});await assert.rejects(()=>onboardingApi(request,env,denied,f.helpers),error=>error.status===403&&error.code==='role_forbidden',`${method} ${path}`);assert.equal(f.calls.length,0,`${method} ${path} reached GitHub`);assert.equal(f.tokens.length,0,`${method} ${path} minted a token`);}const allowed=fixture();const result=await onboardingApi(new Request('https://worker.example/api/onboarding/repositories'),env,{...session,tenant_onboard_allowed:true},allowed.helpers);assert.equal(result.status,200);});
test('preview returns the exact pinned workflow and excludes security-quarantined defaults',async()=>{
  const f=fixture(),response=await onboardingApi(post('/api/onboarding/preview',{installation_id:9,repository_id:77,pr_diff_ratchet_mode:'advisory'}),env,session,f.helpers),payload=await response.json();
  assert.equal(response.status,200);assert.equal(payload.repository.id,77);assert.equal(payload.base_sha,branchSha);assert.equal(payload.pr_diff_ratchet_mode,'advisory');assert.match(payload.workflow.content,/pr_diff_ratchet_mode: 'advisory'/);assert.ok(payload.workflow.content.includes(`reusable-onboarding.yml@${approvedSha}`));assert.match(payload.workflow.content,/permissions:\n  contents: read/);assert.match(payload.workflow.diff,/^--- \/dev\/null\n\+\+\+ b\/\.github\/workflows\/code-analysis-dashboard\.yml/m);assert.equal(payload.policy.ai_default_enabled,false);assert.ok(payload.selected_channels.length>0);assert.ok(['checkov','semgrep','owasp-js'].every(channel=>!payload.selected_channels.includes(channel)));assert.deepEqual(f.tokens[0].permissions,{contents:'read',metadata:'read'});
});

test('setup creates only a dedicated branch, managed workflow commit, and pull request',async()=>{
  const f=fixture(),preview=await (await onboardingApi(post('/api/onboarding/preview',{installation_id:9,repository_id:77}),env,session,f.helpers)).json();
  const response=await onboardingApi(post('/api/onboarding/setup-pr',{installation_id:9,repository_id:77,preview_token:preview.preview_token}),env,session,f.helpers),payload=await response.json();
  assert.equal(response.status,201);assert.equal(payload.status,'created');assert.equal(payload.pull_request.number,12);
  assert.deepEqual(f.writes.map(value=>[value.method,value.path]),[['POST','repos/developer/example/git/refs'],['PUT','repos/developer/example/contents/.github/workflows/code-analysis-dashboard.yml'],['POST','repos/developer/example/pulls']]);
  assert.deepEqual(f.tokens.at(-1).permissions,{contents:'write',workflows:'write',pull_requests:'write'});
  assert.equal(f.writes[0].body.ref,'refs/heads/code-analysis/setup-77');assert.equal(f.writes[0].body.sha,branchSha);assert.equal(f.writes[1].body.branch,'code-analysis/setup-77');assert.equal(f.writes[2].body.base,'main');assert.ok(f.writes.every(value=>!value.path.endsWith('/git/refs/heads/main')));
  assert.match(f.writes[2].body.body,/Base SHA: `b{40}`/);assert.match(f.writes[2].body.body,/Proposed head SHA: `c{40}`/);assert.match(f.writes[2].body.body,/No default-branch write or automatic merge/);
});

test('idempotent setup reuses the existing open PR without another commit or branch',async()=>{
  const first=fixture(),preview=await (await onboardingApi(post('/api/onboarding/preview',{installation_id:9,repository_id:77}),env,session,first.helpers)).json(),content=workflowDocument({repositoryId:77,toolingSha:approvedSha,profileDigest:preview.repo_profile.digest,channels:preview.selected_channels,defaultBranch:'main'}),branch='code-analysis%2Fsetup-77';
  const responses={
    [`repos/developer/example/git/ref/heads/${branch}`]:json({object:{sha:'c'.repeat(40)}}),
    'repos/developer/example/pulls?state=open&head=developer%3Acode-analysis%2Fsetup-77&base=main&per_page=10':json([{number:12,html_url:'https://github.com/developer/example/pull/12',head:{ref:'code-analysis/setup-77'},base:{ref:'main'}}]),
    [`repos/developer/example/contents/.github/workflows/code-analysis-dashboard.yml?ref=${branch}`]:json({sha:'d'.repeat(40),content:encoded(content)}),
  },storedSetup={schema_version:'setup-pr-receipt-v1',repository_id:77,installation_id:9,branch:'code-analysis/setup-77',pull_request_number:12,head_sha:'c'.repeat(40)},f=fixture({requestResponses:responses,storedSetup});
  const response=await onboardingApi(post('/api/onboarding/setup-pr',{installation_id:9,repository_id:77,preview_token:preview.preview_token}),env,session,f.helpers),payload=await response.json();
  assert.equal(response.status,200);assert.equal(payload.status,'updated');assert.equal(payload.pull_request.number,12);assert.equal(f.writes.length,0);
});

test('a lookalike setup branch and pull request without a server receipt fail closed',async()=>{
  const first=fixture(),preview=await (await onboardingApi(post('/api/onboarding/preview',{installation_id:9,repository_id:77}),env,session,first.helpers)).json(),branch='code-analysis%2Fsetup-77';
  const responses={
    [`repos/developer/example/git/ref/heads/${branch}`]:json({object:{sha:'c'.repeat(40)}}),
    'repos/developer/example/pulls?state=open&head=developer%3Acode-analysis%2Fsetup-77&base=main&per_page=10':json([{number:12,html_url:'https://github.com/developer/example/pull/12',head:{ref:'code-analysis/setup-77'},base:{ref:'main'}}]),
  },f=fixture({requestResponses:responses});
  await assert.rejects(()=>onboardingApi(post('/api/onboarding/setup-pr',{installation_id:9,repository_id:77,preview_token:preview.preview_token}),env,session,f.helpers),error=>error.status===409&&error.code==='setup_branch_conflict');
  assert.equal(f.writes.length,0);
});

test('unrelated workflow conflicts fail closed before any GitHub write',async()=>{
  const path='repos/developer/example/contents/.github/workflows/code-analysis-dashboard.yml?ref=main',f=fixture({requestResponses:{[path]:json({sha:'d'.repeat(40),content:encoded('name: unrelated\n')})}});
  await assert.rejects(()=>onboardingApi(post('/api/onboarding/preview',{installation_id:9,repository_id:77}),env,session,f.helpers),error=>error.status===409&&error.code==='workflow_conflict');assert.equal(f.writes.length,0);
});

test('onboarding bodies remain explicitly bounded',async()=>{
  const f=fixture(),request=new Request('https://worker.example/api/onboarding/preview',{method:'POST',headers:{'Content-Type':'application/json','Content-Length':String(40*1024)},body:'{}'});
  await assert.rejects(()=>onboardingApi(request,env,session,f.helpers),error=>error.status===413&&error.code==='request_too_large');
});
