import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync,spawnSync} from 'node:child_process';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {repositoryApi,channelProgress,cachedChannelsForSnapshot,registryReportState} from './repository-api.mjs';
import {AuthExchangeStore} from './auth-exchange.mjs';
import {CONFIGURED_TARGETS, EXECUTION_REPOSITORY, EXECUTION_REPOSITORY_ID, SUPPORTED_SCANNERS, UNAVAILABLE_SCANNERS} from './target-registry.mjs';
import {CHANNEL_STATUS_CONTRACT,isCompleteChannelStatus,isNotRunChannelStatus,isReportIncompleteChannelStatus,isReusableChannelStatus} from './status-contract.mjs';

class Failure extends Error { constructor(status,message,code){super(message);this.status=status;this.code=code;} }
const json=(value,status=200,headers={})=>new Response(JSON.stringify(value),{status,headers});
const env={APPLICATION_MODE:'repositories',ANALYSIS_REPOSITORY:EXECUTION_REPOSITORY,ANALYSIS_REPOSITORY_ID:String(EXECUTION_REPOSITORY_ID),MAX_LAUNCH_BYTES:2048,MAX_PROJECT_LAUNCH_BYTES:32*1024};
const workflowDefinition={schema_version:'workflow-definition-v1',sha:'d'.repeat(40),digest:'e'.repeat(64),workflows:{'.github/workflows/code-analysis-coordinator.yml':'f'.repeat(64),'.github/workflows/reusable-source.yml':'1'.repeat(64),'.github/workflows/reusable-source-full.yml':'2'.repeat(64),'.github/workflows/reusable-vendor.yml':'3'.repeat(64)}};
const testCatalog={schema_version:'scanner-catalog-identity-v1',version:'2026.12.0',digest:'9'.repeat(64),channel_count:2,baseline_channels:['gitleaks','snyk'],extension_channels:[]};
const catalogFor=channels=>({...testCatalog,channel_count:channels.length,baseline_channels:channels.filter(channel=>['gitleaks','snyk'].includes(channel)),extension_channels:channels.filter(channel=>!['gitleaks','snyk'].includes(channel))});
const config={schema_version:'analysis-projects-v1',execution_repository:{id:EXECUTION_REPOSITORY_ID,full_name:EXECUTION_REPOSITORY},tooling_sha:'a'.repeat(40),workflow_definition:workflowDefinition,scanner_catalog:testCatalog,projects:CONFIGURED_TARGETS.map(target=>({id:target.id,source_repository:{id:target.repository_id,full_name:target.repository,private:false},relationship:target.relationship,preferred_branch:target.branch,native_feedback_enabled:target.native_feedback,profile:{mode:'portable'},enabled_scanners:['gitleaks','snyk'],deferred_channels:{},report_budget_bytes:900000000}))};
const configBlob={content:Buffer.from(JSON.stringify(config)).toString('base64')};
const host=(permissions={pull:true,push:true,admin:false})=>({id:EXECUTION_REPOSITORY_ID,full_name:EXECUTION_REPOSITORY,private:false,default_branch:'main',permissions});

test('browser and frontend evidence lanes are registered launch channels',()=>{
  for(const channel of ['ext-axe-accessibility','ext-frontend-build','ext-frontend-tests','ext-lighthouse-ui']){
    assert.ok(SUPPORTED_SCANNERS.includes(channel),channel);
  }
});

function helpers({permissions,overrides={},wakeCoordinator,queueRecent=[],graphql,aiGovernance}={}) {
  const calls=[],graphqlCalls=[],queueCalls=[],wakeCalls=[];
  const serviceToken=async()=> 'central-app-read-token';
  const github=async(path,token,options={})=>{
    calls.push({path,token,options});
    if(Object.hasOwn(overrides,path)){if(overrides[path] instanceof Error)throw overrides[path];return overrides[path];}
    if(path===`repos/${EXECUTION_REPOSITORY}`)return host(permissions);
    if(path===`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`)return configBlob;
    if(path==='user')return {id:73,login:'scanner-writer'};
    if(/\/git\/trees\/[a-f0-9]{40}\?recursive=1$/i.test(path))return {truncated:false,tree:[]};
    const source=CONFIGURED_TARGETS.find(target=>path===`repos/${target.repository}`);
    if(source)return {id:source.repository_id,full_name:source.repository,private:false,default_branch:source.branch,permissions:{pull:true}};
    throw new Error(`Unexpected GitHub request: ${path}`);
  };
  const githubGraphql=async(query,variables,token)=>{graphqlCalls.push({query,variables,token});if(!graphql)throw new Error('Unexpected GitHub GraphQL request');return graphql(query,variables,token,graphqlCalls.length);};
  return {calls,graphqlCalls,queueCalls,wakeCalls,Failure,json,github,githubGraphql,serviceToken,pages:async()=>[],wakeCoordinator:async(...args)=>{wakeCalls.push(args);if(wakeCoordinator)return wakeCoordinator(...args);},queue:async(path,body)=>{queueCalls.push({path,body});if(path==='/queue/status')return json({error:'not_found'},404);if(path==='/queue/recent')return json({requests:queueRecent});return json({...body.request,intent:body.request,status:'preparing'},201);},aiGovernance:aiGovernance||(()=>json({error:'key_not_found'},404)),seal:async value=>Buffer.from(JSON.stringify(value)).toString('base64url'),unseal:async value=>{const result=JSON.parse(Buffer.from(value,'base64url').toString());if(result.exp<=Date.now())throw new Error('expired');return result;}};
}

const session={token:'user-token',handle:'a'.repeat(43),capabilities:{read:true,write:true,admin:false}};
const get=(path)=>new Request(`https://worker.example${path}`);
const post=(path,value)=>new Request(`https://worker.example${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
const postWithKey=(path,value,key)=>new Request(`https://worker.example${path}`,{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':key},body:JSON.stringify(value)});

test('channel progress follows selected lanes and shared producers',()=>{
  const progress=channelProgress(['semgrep','eslint','typescript','snyk'],[
    {name:'Semgrep scanner',status:'in_progress'},
    {name:'Portable typescript-quality',status:'completed',conclusion:'success'},
    {name:'Isolated Snyk evidence',status:'queued'},
  ],'in_progress');
  assert.deepEqual(progress.map(value=>value.status),['in_progress','success','success','queued']);
});

test('active queue activity includes live GitHub channel progress',async()=>{
  const source=CONFIGURED_TARGETS[0],requestId='99999999-9999-4999-8999-999999999999',runId=42;
  const h=helpers({overrides:{[`repos/${EXECUTION_REPOSITORY}/actions/runs/${runId}/attempts/1`]:{id:runId,status:'in_progress',conclusion:null}}});
  h.queue=async path=>path==='/queue/status'?json({request_id:requestId,status:'analyzing',attempts:1,workflow_run_id:runId,workflow_run_attempt:1,intent:{project_id:source.id,source_sha:'b'.repeat(40),requested_channels:['semgrep','snyk']}},200):json({error:'not_found'},404);
  h.pages=async path=>path.includes(`/actions/runs/${runId}/jobs`)?[
    {name:'Source scanners / Semgrep scanner',status:'completed',conclusion:'success'},
    {name:'vendor / Isolated Snyk evidence',status:'in_progress',conclusion:null},
  ]:[];
  const response=await repositoryApi(get(`/api/project-activity?project_id=${source.id}&request_id=${requestId}`),env,session,h);
  const result=await response.json();
  assert.equal(response.status,200);
  assert.equal(result.phase,'analyzing');
  assert.equal(result.producer.run_id,runId);
  assert.deepEqual(result.channel_progress.map(value=>[value.channel,value.status]),[['semgrep','success'],['snyk','in_progress']]);
});

test('project register never treats empty or revisionless scanner evidence as ready',()=>{
  const empty=registryReportState({status:'complete',checked_at:'2026-10-10T00:00:00Z',channel_statuses:[]});
  assert.equal(empty.report.scanner_summary.total,0);
  assert.match(empty.attention,/immutable source revision/);
  const revisionless=registryReportState({status:'complete',channel_statuses:[{channel:'semgrep',status:'COMPLETED'}]});
  assert.match(revisionless.attention,/immutable source revision/);
  const complete=registryReportState({status:'complete',analyzed_sha:'a'.repeat(40),channel_statuses:[{channel:'semgrep',status:'COMPLETED'}]});
  assert.equal(complete.attention,null);
  assert.deepEqual(complete.report.scanner_summary,{completed:1,total:1,incomplete:0,not_run:0});
  const deferred=registryReportState({status:'complete',analyzed_sha:'a'.repeat(40),channel_statuses:[{channel:'semgrep',status:'COMPLETED'},{channel:'snyk',status:'DEFERRED',reason:'Not enabled by the reviewed profile.'}]});
  assert.equal(deferred.attention,null);
  assert.deepEqual(deferred.report.scanner_summary,{completed:1,total:2,incomplete:0,not_run:1});
  const notApplicable=registryReportState({status:'complete',analyzed_sha:'a'.repeat(40),channel_statuses:[{channel:'semgrep',status:'COMPLETED'},{channel:'codeql',status:'NOT_APPLICABLE',reason:'No supported source language.'}]});
  assert.equal(notApplicable.attention,null);
  assert.deepEqual(notApplicable.report.scanner_summary,{completed:1,total:2,incomplete:0,not_run:1});
  const reasonless=registryReportState({status:'complete',analyzed_sha:'a'.repeat(40),channel_statuses:[{channel:'semgrep',status:'COMPLETED'},{channel:'codeql',status:'NOT_APPLICABLE'}]});
  assert.match(reasonless.attention,/incomplete scanner evidence/);
  assert.deepEqual(reasonless.report.scanner_summary,{completed:1,total:2,incomplete:1,not_run:0});
  const partial=registryReportState({status:'complete',analyzed_sha:'a'.repeat(40),channel_statuses:[{channel:'semgrep',status:'COMPLETED'},{channel:'snyk',status:'CONFIGURED_PARTIAL'}]});
  assert.match(partial.attention,/incomplete scanner evidence/);
  assert.deepEqual(partial.report.scanner_summary,{completed:1,total:2,incomplete:1,not_run:0});
  const timestamps=registryReportState({status:'complete',analyzed_sha:'a'.repeat(40),generated_at:'2026-10-24T00:00:00Z',report_generation_timestamp:'2026-10-26T07:00:00Z',checked_at:'2026-10-26T07:01:00Z',channel_statuses:[{channel:'semgrep',status:'COMPLETED'}]});
  assert.equal(timestamps.report.generated_at,'2026-10-26T07:00:00Z');
});

test('versioned status contract fails closed for every terminal and incomplete state',()=>{
  for(const [status,row] of Object.entries(CHANNEL_STATUS_CONTRACT.statuses)){
    assert.equal(isCompleteChannelStatus(status),row.complete,status);
    assert.equal(isReusableChannelStatus(status),row.reusable,status);
    assert.equal(isReportIncompleteChannelStatus(status),row.report_incomplete,status);
    assert.equal(isNotRunChannelStatus(status),row.not_run,status);
  }
  assert.equal(isCompleteChannelStatus('NEW_PROVIDER_STATE'),false);
  assert.equal(isReusableChannelStatus('NEW_PROVIDER_STATE'),false);
  assert.equal(isReportIncompleteChannelStatus('NEW_PROVIDER_STATE'),true);
});

test('browser BYOK facade derives scope, requires admin writes, and never returns raw keys',async()=>{
  const source=CONFIGURED_TARGETS[0],raw='provider-fixture-secret-1234',calls=[];
  const aiGovernance=async(tenantId,path,body)=>{calls.push({tenantId,path,body});return json({schema_version:'byok-key-metadata-v1',tenant_id:tenantId,repo_id:source.repository_id,scanner_id:'governed-ai-reviewer',key_version:1,status:'active',masked:'****1234',last4:'1234',fingerprint:'fingerprint',created_at:'2026-12-09T00:00:00Z',rotated_at:null,revoked_at:null},201);};
  const admin=helpers({permissions:{pull:true,push:true,admin:true},aiGovernance});
  const response=await repositoryApi(post('/api/project-ai-governance',{project_id:source.id,scanner_id:'governed-ai-reviewer',operation:'set',credential:raw}),env,{...session,capabilities:{read:true,write:true,admin:true}},admin),payload=await response.json();
  assert.equal(response.status,201);assert.equal(calls[0].tenantId,String(source.repository_id));assert.equal(calls[0].body.repo_id,source.repository_id);assert.equal(calls[0].body.scanner_id,'governed-ai-reviewer');assert.equal(calls[0].body.credential,raw);assert.equal(payload.vault.masked,'****1234');assert.ok(!JSON.stringify(payload).includes(raw));
  let invoked=false;const nonAdmin=helpers({permissions:{pull:true,push:true,admin:false},aiGovernance:async()=>{invoked=true;return json({});}});
  await assert.rejects(()=>repositoryApi(post('/api/project-ai-governance',{project_id:source.id,scanner_id:'governed-ai-reviewer',operation:'revoke'}),env,session,nonAdmin),error=>error.status===403&&error.code==='repository_admin_required');assert.equal(invoked,false);
});

test('browser BYOK status reports fail-closed readiness without inventing key material',async()=>{
  const source=CONFIGURED_TARGETS[0],h=helpers({aiGovernance:async()=>json({error:'key_not_found'},404)});
  const response=await repositoryApi(get(`/api/project-ai-governance?project_id=${source.id}&scanner_id=governed-ai-reviewer`),env,session,h),payload=await response.json();
  assert.equal(response.status,200);assert.equal(payload.vault.status,'not_configured');assert.equal(payload.vault.masked,null);assert.equal(payload.budget.enforcement_status,'blocked');assert.equal(payload.budget.provider_status,'disabled');assert.equal(JSON.stringify(payload).includes('credential'),false);
});

test('browser BYOK readiness validates the reviewed provider endpoint',async()=>{
  const source=CONFIGURED_TARGETS[0],h=helpers({aiGovernance:async()=>json({error:'key_not_found'},404)}),path=`/api/project-ai-governance?project_id=${source.id}&scanner_id=governed-ai-reviewer`;
  const invalid=await (await repositoryApi(get(path),{...env,AI_REVIEWER_PROVIDER_MODE:'byok',AI_REVIEWER_PROVIDER_URL:'https://unreviewed.example/v1',AI_REVIEWER_PROVIDER_HOSTS:'provider.example'},session,h)).json();
  assert.equal(invalid.budget.provider_status,'misconfigured');
  const limits={MAX_SCAN_COST_USD:'5.000000000',MAX_SCAN_TOKENS:'200000',MAX_SCANNER_SCAN_COST_USD:'2.000000000',MAX_SCANNER_SCAN_TOKENS:'100000',MAX_SCANNER_DAILY_COST_USD:'25.000000000',MAX_SCANNER_DAILY_TOKENS:'1000000',MAX_SCANNER_MONTHLY_COST_USD:'250.000000000',MAX_SCANNER_MONTHLY_TOKENS:'10000000'};
  const configured={...env,...limits,AI_REVIEWER_PROVIDER_MODE:'byok',AI_REVIEWER_PROVIDER_URL:'https://provider.example/v1',AI_REVIEWER_PROVIDER_HOSTS:'provider.example',AI_REVIEWER_MODEL_ID:'gpt-6-luna'};
  const valid=await (await repositoryApi(get(path),configured,session,h)).json();
  assert.equal(valid.budget.provider_status,'configured');assert.equal(valid.budget.enforcement_status,'ready');assert.equal(valid.budget.model,'gpt-6-luna');
  const fixture=await (await repositoryApi(get(path),{...configured,AI_REVIEWER_MODEL_ID:'',AI_REVIEWER_MODEL:'gpt-6-luna'},session,h)).json();
  assert.equal(fixture.budget.provider_status,'misconfigured');assert.equal(fixture.budget.model,'fixture/read-only-reviewer-v1');
  const fractional=await (await repositoryApi(get(path),{...configured,MAX_SCAN_TOKENS:'1.5'},session,h)).json();
  assert.equal(fractional.budget.enforcement_status,'blocked');
});

test('browser BYOK facade rejects oversized or ambiguous scanner mutations before vault access',async()=>{
  const source=CONFIGURED_TARGETS[0];let invoked=false;
  const admin=helpers({permissions:{pull:true,push:true,admin:true},aiGovernance:async()=>{invoked=true;return json({});}}),actor={...session,capabilities:{read:true,write:true,admin:true}};
  await assert.rejects(()=>repositoryApi(post('/api/project-ai-governance',{project_id:source.id,scanner_id:'governed-ai-reviewer',operation:'set',credential:'x'.repeat(13*1024)}),env,actor,admin),error=>error.status===413);
  await assert.rejects(()=>repositoryApi(post('/api/project-ai-governance',{project_id:source.id,scanner_id:'governed-ai-reviewer',operation:'revoke',tenant_id:'attacker'}),env,actor,admin),error=>error.status===400&&error.code==='invalid_request');
  await assert.rejects(()=>repositoryApi(post('/api/project-ai-governance',{project_id:source.id,scanner_id:'../../shared',operation:'revoke'}),env,actor,admin),error=>error.status===400&&error.code==='invalid_request');
  assert.equal(invoked,false);
});

// repositoryApi is a lower-level facade: it enforces only GitHub collaborator access to the execution repository.
// Tenant role authorization (viewer/pull-only denial) is applied by the Worker before this facade and is covered in worker.test.mjs.
test('repository facade: a pull collaborator lists the exact fixed target registry when no tenant denial is supplied',async()=>{
  const h=helpers({permissions:{pull:true,push:false,admin:false}});
  const response=await repositoryApi(get('/api/projects'),env,session,h);
  const result=await response.json();
  assert.equal(response.status,200);
  assert.equal(result.schema_version,'project-register-v1');
  assert.equal(result.refresh_after_seconds,90);
  assert.equal(result.execution_repository.full_name,EXECUTION_REPOSITORY);
  assert.equal(result.can_launch,true);
  assert.equal(result.can_configure,false);
  assert.deepEqual(result.capabilities,{launch:true,configure:false});
  assert.deepEqual(result.projects.map(project=>project.id),CONFIGURED_TARGETS.map(project=>project.id));
  assert.deepEqual(result.projects.map(({id,relationship})=>[id,relationship]),CONFIGURED_TARGETS.map(({id,relationship})=>[id,relationship]));
  assert.ok(result.projects.every(project=>['MATCHED','BEHIND_HEAD','UNKNOWN_REVISION','UNVERIFIABLE'].includes(project.revision_comparison)));
  assert.ok(result.projects.every(project=>project.primary_action&&project.primary_action.project_id===project.id));
  assert.ok(result.projects.every(project=>project.source_verification.branch.checked_at&&project.source_verification.evidence.checked_at&&project.source_verification.activity.checked_at));
  assert.equal(h.queueCalls.filter(call=>call.path==='/queue/recent').length,1);
  assert.ok(h.calls.some(call=>call.path.includes('/contents/.github/code-analysis/projects.json')&&call.token==='central-app-read-token'));
  assert.ok(CONFIGURED_TARGETS.filter(target=>target.repository!==EXECUTION_REPOSITORY).every(target=>!h.calls.some(call=>call.path===`repos/${target.repository}`)), 'read-only registry must not re-fetch source repositories');
  assert.ok(!JSON.stringify(result).includes('user-token'));
});

test('project register preserves healthy siblings when one branch provider fails',async()=>{
 const failed=CONFIGURED_TARGETS[0],overrides={};for(const [index,target] of CONFIGURED_TARGETS.entries())overrides[`repos/${target.repository}/branches/${encodeURIComponent(target.branch)}`]=index===0?new Error('provider down'):{commit:{sha:String(index+1).repeat(40)}};
 const h=helpers({overrides}),result=await (await repositoryApi(get('/api/projects'),env,session,h)).json();
 assert.equal(result.projects.length,CONFIGURED_TARGETS.length);
 assert.equal(result.projects.find(project=>project.id===failed.id).source_verification.branch.status,'temporarily_unavailable');
 assert.ok(result.projects.filter(project=>project.id!==failed.id).every(project=>project.source_verification.branch.status==='verified'));
});

test('reviewed agentic scanner profiles remain listable while portable profiles are validated',async()=>{
  const agenticConfig={...config,projects:config.projects.map((project,index)=>index===0?{...project,profile:{mode:'agentic-soc',python_root:'backend',python_test_command:['python','-m','pytest'],snyk_python_manifests:['backend/requirements.txt']}}:project)};
  const agenticHelpers=helpers({overrides:{[`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`]:{content:Buffer.from(JSON.stringify(agenticConfig)).toString('base64')}}});
  const response=await repositoryApi(get('/api/projects'),env,session,agenticHelpers);
  assert.equal(response.status,200);
  assert.equal((await response.json()).projects.length,CONFIGURED_TARGETS.length);
  const readiness=await (await repositoryApi(get(`/api/project-readiness?project_id=${CONFIGURED_TARGETS[0].id}`),env,session,agenticHelpers)).json();
  assert.equal(readiness.profile_mode,'agentic-soc');
  assert.equal(readiness.channels.find(channel=>channel.channel==='gitleaks').mode,'configured');
  assert.equal(readiness.channels.find(channel=>channel.channel==='gitleaks').default_selected,true);
  assert.equal(readiness.summary.selectable,1);

  const invalidConfig={...config,projects:config.projects.map((project,index)=>index===0?{...project,profile:{mode:'portable',commands:{eslint:{cwd:'../outside',argv:['eslint','.']}}}}:project)};
  const invalidHelpers=helpers({overrides:{[`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`]:{content:Buffer.from(JSON.stringify(invalidConfig)).toString('base64')}}});
  await assert.rejects(()=>repositoryApi(get('/api/projects'),env,session,invalidHelpers),error=>error.status===503&&error.code==='project_profile_invalid');
});

test('read-only collaborators can inspect configured project readiness',async()=>{
  const response=await repositoryApi(get('/api/project-readiness?project_id=1278177697'),env,session,helpers({permissions:{pull:true,push:false,admin:false}}));
  const result=await response.json();
  assert.equal(response.status,200);
  assert.equal(result.project_id,'1278177697');
  assert.equal(result.preferred_branch,'Testing');
  assert.equal(result.profile_mode,'portable');
  assert.equal(result.summary.selectable,1);
  assert.ok(result.channels.some(channel=>channel.channel==='gitleaks'&&channel.status==='profile_declared'&&channel.last_observed===null));
  assert.ok(result.channels.every(channel=>channel.status!=='completed'));
});

test('project settings returns one sanitized aggregate and compatibility projections',async()=>{
  const source=CONFIGURED_TARGETS[0],h=helpers({permissions:{pull:true,push:false,admin:false},overrides:{[`repos/${EXECUTION_REPOSITORY}/actions/workflows/code-analysis-coordinator.yml`]:{name:'Code analysis coordinator',state:'active'}}});
  const response=await repositoryApi(get(`/api/project-settings?project_id=${source.id}`),env,session,h);
  const result=await response.json();
  assert.equal(response.status,200);assert.equal(result.schema_version,'project-settings-v1');assert.equal(result.project.id,source.id);assert.equal(result.execution.repository,EXECUTION_REPOSITORY);assert.equal(result.storage.storage_managed,true);assert.equal(result.provenance.status,'degraded');assert.equal(result.diagnostics.storage.code,'STORAGE_UNAVAILABLE');assert.ok(result.readiness.channels.every(channel=>['essential','extended','vendor'].includes(channel.tier)));assert.ok(!JSON.stringify(result).includes('user-token'));
  assert.equal(h.queueCalls.filter(call=>call.path==='/rate/settings').length,1);
  const legacy=await repositoryApi(get(`/api/project-integration?project_id=${source.id}`),env,session,h);
  assert.equal(legacy.headers.get('Sunset'),'Sun, 31 Jan 2027 00:00:00 GMT');assert.equal((await legacy.json()).analysis_repository,EXECUTION_REPOSITORY);
});

test('project settings rejects unknown query fields and missing read capability',async()=>{
  const source=CONFIGURED_TARGETS[0],h=helpers();
  await assert.rejects(()=>repositoryApi(get(`/api/project-settings?project_id=${source.id}&cache_bust=true`),env,session,h),error=>error.status===400&&error.code==='invalid_request');
  await assert.rejects(()=>repositoryApi(get(`/api/project-settings?project_id=${source.id}`),env,{...session,capabilities:{read:false,write:false,admin:false}},h),error=>error.status===403&&error.code==='settings_read_required');
});

test('read-only collaborators can preview an exact branch revision and trusted channel choices',async()=>{
  const source=CONFIGURED_TARGETS[0];
  const h=helpers({permissions:{pull:true,push:false,admin:false},overrides:{[`repos/${source.repository}/branches/Testing`]:{commit:{sha:'b'.repeat(40)}}}});
  const response=await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'branch',ref:'Testing'}}),env,session,h);
  const result=await response.json();
  assert.equal(response.status,200);
  assert.equal(result.target_sha,'b'.repeat(40));
  assert.equal(result.selection.ref,'Testing');
  assert.equal(result.channels.find(channel=>channel.id==='gitleaks').default_selected,true);
  assert.equal(result.channels.find(channel=>channel.id==='snyk').mode,'vendor');
  assert.equal(result.channels.find(channel=>channel.id==='snyk').default_selected,false);
  assert.equal(result.channels.find(channel=>channel.id==='snyk').selectable,false);
  assert.equal(result.channels.find(channel=>channel.id==='snyk').blocker,'quarantine');
  assert.equal(result.scanner_portfolio.proposal_count,158);
  assert.equal(result.scanner_portfolio.platform_count,1);
  assert.ok(result.scanner_portfolio.tools.some(tool=>tool.tool_id==='governed-ai-reviewer'));
  assert.ok(result.preview_token);
  assert.ok(result.preview_token.length<4096);
  assert.ok(h.calls.every(call=>!call.options.method));
});

test('repository profiling reads 64 manifests in two bounded GraphQL subrequests',async()=>{
  const source=CONFIGURED_TARGETS[0],sha='b'.repeat(40);
  const entries=Array.from({length:70},(_,index)=>({type:'blob',path:`packages/${String(index).padStart(2,'0')}/package.json`,sha:index.toString(16).padStart(40,'0'),size:2}));
  const h=helpers({permissions:{pull:true,push:false,admin:false},overrides:{
    [`repos/${source.repository}/branches/Testing`]:{commit:{sha}},
    [`repos/${source.repository}/git/trees/${sha}?recursive=1`]:{truncated:false,tree:entries},
  },graphql:(_query,variables,_token,count)=>{
    assert.ok(count<=2,'profile exceeded its strict GraphQL subrequest budget');
    const repository={};
    Object.entries(variables).filter(([key])=>key.startsWith('oid')).forEach(([key,oid],index)=>{
      assert.equal(key,`oid${index}`);
      repository[`blob${index}`]={oid,byteSize:2,isBinary:false,isTruncated:false,text:'{}'};
    });
    return {repository};
  }});
  const response=await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'branch',ref:'Testing'}}),env,session,h);
  const result=await response.json();
  assert.equal(response.status,200);
  assert.equal(result.repo_profile.inventory.file_count,70);
  assert.equal(h.graphqlCalls.length,2);
  assert.deepEqual(h.graphqlCalls.map(call=>Object.keys(call.variables).filter(key=>key.startsWith('oid')).length),[32,32]);
  assert.equal(h.calls.some(call=>call.path.includes('/git/blobs/')),false);
});

test('repository policy is digest-bound and changes channel routing before preview',async()=>{
  const source=CONFIGURED_TARGETS[0],sha='b'.repeat(40);
  const text='schema_version: repo-policy-v1\ndisabled_scanners:\n  - scanner_id: gitleaks\n    reason: Temporary duplicate migration evidence\n    expires_at: 2027-01-31\n';
  const bytes=new TextEncoder().encode(text),blobSha='c'.repeat(40);
  const h=helpers({permissions:{pull:true,push:false,admin:false},overrides:{
    [`repos/${source.repository}/branches/Testing`]:{commit:{sha}},
    [`repos/${source.repository}/git/trees/${sha}?recursive=1`]:{truncated:false,tree:[{type:'blob',path:'.code-analysis.yml',sha:blobSha,size:bytes.byteLength}]},
  },graphql:()=>({repository:{blob0:{oid:blobSha,byteSize:bytes.byteLength,isBinary:false,isTruncated:false,text}}})});
  const response=await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'branch',ref:'Testing'}}),env,session,h),result=await response.json();
  assert.equal(response.status,200);
  assert.equal(result.channels.find(channel=>channel.id==='gitleaks').status,'POLICY_DISABLED');
  assert.equal(result.channels.find(channel=>channel.id==='gitleaks').selectable,false);
  assert.equal(result.analysis_plan.policy.source.state,'valid');
  assert.equal(result.analysis_plan.policy.source.digest,await crypto.subtle.digest('SHA-256',bytes).then(value=>Buffer.from(value).toString('hex')));
  assert.equal(result.analysis_plan.policy.decisions.find(row=>row.channel==='gitleaks').expires_at,'2027-01-31');
});

test('unsafe repository policy fails closed before a preview is issued',async()=>{
  const source=CONFIGURED_TARGETS[0],sha='b'.repeat(40),text='schema_version: repo-policy-v1\nscanner_options:\n  gitleaks:\n    paths: ["src; curl evil"]\n',blobSha='c'.repeat(40),size=new TextEncoder().encode(text).byteLength;
  const h=helpers({overrides:{
    [`repos/${source.repository}/branches/Testing`]:{commit:{sha}},
    [`repos/${source.repository}/git/trees/${sha}?recursive=1`]:{truncated:false,tree:[{type:'blob',path:'.code-analysis.yml',sha:blobSha,size}]},
  },graphql:()=>({repository:{blob0:{oid:blobSha,byteSize:size,isBinary:false,isTruncated:false,text}}})});
  await assert.rejects(()=>repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'branch',ref:'Testing'}}),env,session,h),error=>error.status===409&&error.code==='invalid_repository_policy');
});

test('optional secret-protection posture is selectable but not in automatic baseline',async()=>{
  const source=CONFIGURED_TARGETS[0];
  const enabled=[...config.projects[0].enabled_scanners,'github-secret-protection-posture'];
  const configured={...config,scanner_catalog:catalogFor(enabled),projects:config.projects.map(project=>({
    ...project,enabled_scanners:[...project.enabled_scanners,'github-secret-protection-posture'],
  }))};
  const registryPath=`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`;
  const h=helpers({overrides:{[registryPath]:{content:Buffer.from(JSON.stringify(configured)).toString('base64')},
    [`repos/${source.repository}/branches/Testing`]:{commit:{sha:'b'.repeat(40)}}}});
  const result=await (await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'branch',ref:'Testing'}}),env,session,h)).json();
  const posture=result.channels.find(channel=>channel.id==='github-secret-protection-posture');
  assert.equal(posture.mode,'vendor');
  assert.equal(posture.status,'READY');
  assert.equal(posture.default_selected,false);
  assert.equal(posture.selectable,true);
});

test('Configure analysis resolves branch pull request and commit selections for all configured projects',async()=>{
  for(const [index,source] of CONFIGURED_TARGETS.entries()){
    const branchSha=String(index+1).repeat(40),prSha=String(index+4).repeat(40),baseSha=String(index+7).repeat(40),commitSha=String.fromCharCode(97+index).repeat(40);
    const h=helpers({overrides:{
      [`repos/${source.repository}/branches/${encodeURIComponent(source.branch)}`]:{commit:{sha:branchSha}},
      [`repos/${source.repository}/pulls/7`]:{number:7,title:'Configured PR',draft:false,head:{sha:prSha,ref:'feature',repo:{id:source.repository_id,full_name:source.repository}},base:{sha:baseSha,ref:source.branch,repo:{full_name:source.repository}}},
      [`repos/${source.repository}/commits/${commitSha}`]:{sha:commitSha},
    }});
    for(const selection of [{kind:'branch',ref:source.branch},{kind:'pr',ref:'7'},{kind:'commit',ref:commitSha}]){
      const response=await repositoryApi(post('/api/project-preview',{project_id:source.id,selection}),env,session,h),result=await response.json();
      assert.equal(response.status,200,`${source.repository} ${selection.kind}`);
      assert.deepEqual(result.selection,selection);
      assert.match(result.target_sha,/^[a-f0-9]{40}$/);
      if(selection.kind==='pr')assert.equal(result.pr_context.number,7);else assert.equal(result.pr_context,null);
    }
  }
});

test('analysis choices expose the same selectable scanner catalog across profiles',async()=>{
  const source=CONFIGURED_TARGETS[0];
  const uniform=['gitleaks','snyk','hadolint','shipping-image-cves','sbom-license-provenance'];
  const configured={...config,scanner_catalog:catalogFor(uniform),projects:config.projects.map(project=>({...project,
    enabled_scanners:uniform,deferred_channels:{}}))};
  const registryPath=`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`;
  const h=helpers({overrides:{[registryPath]:{content:Buffer.from(JSON.stringify(configured)).toString('base64')},
    [`repos/${source.repository}/branches/Testing`]:{commit:{sha:'b'.repeat(40)}}}});
  const result=await (await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'branch',ref:'Testing'}}),env,session,h)).json();
  assert.deepEqual(result.channels.map(channel=>channel.id).sort(),[...uniform].sort());
  for(const id of ['gitleaks']){
    const choice=result.channels.find(channel=>channel.id===id);
    assert.equal(choice.selectable,true);
    assert.equal(choice.status,'READY');
  }
  const quarantined=result.channels.find(channel=>channel.id==='snyk');
  assert.equal(quarantined.selectable,false);
  assert.equal(quarantined.status,'NOT_AVAILABLE');
  assert.equal(quarantined.blocker,'quarantine');
  for(const id of ['hadolint','shipping-image-cves','sbom-license-provenance']){
    const choice=result.channels.find(channel=>channel.id===id);
    assert.equal(choice.selectable,false);
    assert.equal(choice.status,'NOT_APPLICABLE');
  }
});

test('CodeRabbit selection is unavailable outside an open PR and launch validation enforces the restriction',async()=>{
  const source=CONFIGURED_TARGETS[0];
  const enabled=[...config.projects[0].enabled_scanners,'coderabbit-ai-advisory'];
  const configured={...config,scanner_catalog:catalogFor(enabled),projects:config.projects.map(project=>({...project,enabled_scanners:enabled}))};
  const registryPath=`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`;
  const h=helpers({overrides:{[registryPath]:{content:Buffer.from(JSON.stringify(configured)).toString('base64')},
    [`repos/${source.repository}/branches/Testing`]:{commit:{sha:'a'.repeat(40)}},
    [`repos/${source.repository}/pulls/7`]:{number:7,title:'Review',draft:false,head:{ref:'topic',sha:'b'.repeat(40),repo:{id:999,full_name:'fork/repo'}},base:{ref:'Testing',sha:'c'.repeat(40),repo:{full_name:source.repository}}}}});
  const branch=await (await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'branch',ref:'Testing'}}),env,session,h)).json();
  const branchChoice=branch.channels.find(channel=>channel.id==='coderabbit-ai-advisory');
  assert.equal(branchChoice.selectable,false);
  assert.equal(branchChoice.status,'NOT_APPLICABLE');
  assert.match(branchChoice.reason,/open pull request/);
  const pr=await (await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'pr',ref:'7'}}),env,session,h)).json();
  assert.equal(pr.channels.find(channel=>channel.id==='coderabbit-ai-advisory').selectable,true);
  await assert.rejects(()=>repositoryApi(post('/api/project-launch',{project_id:source.id,preview_token:branch.preview_token,
    requested_channels:['coderabbit-ai-advisory'],idempotency_key:'33333333-3333-4333-8333-333333333333'}),env,session,h),
    error=>error.status===400&&error.code==='invalid_channels');
});

test('matching preview cache includes CodeRabbit only for the same PR head and base context',()=>{
  const snapshot={target_sha:'b'.repeat(40),tooling_sha:'a'.repeat(40),workflow_definition:workflowDefinition,profile_digest:'c'.repeat(64),
    pr_context:{number:7,head_repository:'fork/repo',head_repository_id:999,base_sha:'d'.repeat(40)}};
  const manifest={current_target_id:'current:1',targets:[{id:'current:1',analyzed_sha:snapshot.target_sha,tooling_sha:snapshot.tooling_sha,workflow_provenance:{workflow_definition_digest:workflowDefinition.digest},
      profile_digest:snapshot.profile_digest,channel_statuses:[{channel:'semgrep',status:'COMPLETED'}]}],
    current_overlay:{status:'complete',project_id:'1',head_sha:snapshot.target_sha,tooling_sha:snapshot.tooling_sha,workflow_provenance:{workflow_definition_digest:workflowDefinition.digest},
      profile_digest:snapshot.profile_digest,pr_context:{...snapshot.pr_context}}};
  assert.deepEqual(cachedChannelsForSnapshot(snapshot,manifest),['semgrep','coderabbit-ai-advisory']);
  assert.deepEqual(cachedChannelsForSnapshot(snapshot,{...manifest,current_overlay:{...manifest.current_overlay,
    pr_context:{...manifest.current_overlay.pr_context,base_sha:'e'.repeat(40)}}}),['semgrep']);
  assert.deepEqual(cachedChannelsForSnapshot({...snapshot,pr_context:null},manifest),['semgrep']);
  assert.deepEqual(cachedChannelsForSnapshot({...snapshot,pr_context:{...snapshot.pr_context,head_repository_id:1000}},manifest),['semgrep']);
});

test('matching preview cache never reuses not-applicable or incomplete evidence',()=>{
  const snapshot={target_sha:'b'.repeat(40),tooling_sha:'a'.repeat(40),workflow_definition:workflowDefinition,profile_digest:'c'.repeat(64),pr_context:null};
  const manifest={current_target_id:'current:1',targets:[{id:'current:1',analyzed_sha:snapshot.target_sha,tooling_sha:snapshot.tooling_sha,workflow_provenance:{workflow_definition_digest:workflowDefinition.digest},
    profile_digest:snapshot.profile_digest,channel_statuses:[
      {channel:'semgrep',status:'COMPLETED'},
      {channel:'codeql',status:'NOT_APPLICABLE'},
      {channel:'snyk',status:'CONFIGURED_PARTIAL'},
      {channel:'osv',status:'NOT_AVAILABLE'},
    ]}]};
  assert.deepEqual(cachedChannelsForSnapshot(snapshot,manifest),['semgrep']);
});

test('incomplete individual PR heads are disclosed without blocking usable inventory',async()=>{
  const source=CONFIGURED_TARGETS[0];
  const h=helpers();
  h.pages=async path=>path.endsWith('/branches')?[{name:'Testing',commit:{sha:'a'.repeat(40)}}]:[{number:8,title:'Unavailable fork',head:{ref:'fork',sha:'c'.repeat(40),repo:null},base:{ref:'Testing',sha:'a'.repeat(40)}}];
  const result=await (await repositoryApi(get(`/api/project-targets?project_id=${source.id}`),env,session,h)).json();
  assert.equal(result.inventory_complete,false);
  assert.match(result.inventory_warning,/PR head repository unavailable/);
  assert.equal(result.branches.length,1);
  assert.equal(result.prs[0].available,false);
  assert.equal(result.prs[0].draft,false);
});

test('confirmation rejects refs that move after the signed preview',async()=>{
  const source=CONFIGURED_TARGETS[0];
  const overrides={[`repos/${source.repository}/branches/Testing`]:{commit:{sha:'b'.repeat(40)}}};
  const h=helpers({overrides});
  const preview=await (await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'branch',ref:'Testing'}}),env,session,h)).json();
  overrides[`repos/${source.repository}/branches/Testing`]={commit:{sha:'c'.repeat(40)}};
  await assert.rejects(()=>repositoryApi(post('/api/project-launch',{project_id:source.id,preview_token:preview.preview_token,requested_channels:['gitleaks'],idempotency_key:'11111111-1111-4111-8111-111111111111'}),env,session,h),error=>error.status===409&&error.code==='stale_preview');
});

test('repository facade: launch after Worker tenant authorization persists a pinned v6 profile and idempotent request identity',async()=>{
  const source=CONFIGURED_TARGETS[0];
  const h=helpers({permissions:{pull:true,push:false,admin:false},overrides:{[`repos/${source.repository}/pulls/7`]:{number:7,title:'Fix',draft:true,head:{ref:'topic',sha:'d'.repeat(40),repo:{id:999,full_name:'fork/repo'}},base:{ref:'Testing',sha:'e'.repeat(40),repo:{full_name:source.repository}}}}});
  const preview=await (await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'pr',ref:'7'}}),env,session,h)).json();
  const input={project_id:source.id,preview_token:preview.preview_token,requested_channels:['gitleaks'],idempotency_key:'22222222-2222-4222-8222-222222222222'};
  const response=await repositoryApi(post('/api/project-launch',input),env,session,h);
  const admitCall=h.queueCalls.find(call=>call.path==='/queue/admit');
  const envelope=admitCall.body.request;
    assert.equal(response.status,202);
    assert.equal((await response.clone().json()).status,'preparing');
    assert.equal((await response.clone().json()).lifecycle,'Preparing');
    assert.equal(envelope.schema_version,'analysis-request-v6');
    assert.equal(envelope.repo_profile.schema_version,'repo-profile-identity-v1');
    assert.match(envelope.repo_profile.digest,/^[a-f0-9]{64}$/);
    assert.equal(envelope.analysis_plan.schema_version,'analysis-plan-v1');
    assert.equal(envelope.analysis_plan.repo_profile_digest,envelope.repo_profile.digest);
    assert.match(envelope.analysis_plan.digest,/^[a-f0-9]{64}$/);
    assert.equal(envelope.source_sha,'d'.repeat(40));
    assert.equal(envelope.selection.kind,'pr');
    assert.equal(envelope.resolved_selection.kind,'commit');
    assert.equal(envelope.resolved_selection.ref,'d'.repeat(40));
    assert.equal(envelope.pr_context.head_repository,'fork/repo');
    assert.equal(envelope.resolved_selection.repository,'fork/repo');
    assert.equal(envelope.resolved_selection.repository_id,999);
    assert.deepEqual(envelope.requested_channels,['gitleaks']);
    assert.deepEqual(envelope.selection,preview.selection);
    assert.deepEqual(envelope.pr_context,preview.pr_context);
    assert.equal(envelope.project_id,source.id);
    assert.equal(envelope.actor_id,73);
  assert.ok(admitCall);
  assert.equal(h.calls.some(call=>call.options.method&&call.options.method!=='GET'),false);
});

test('confirmed project launch admits the full applicable catalog and still rejects oversized bodies',async()=>{
  const source=CONFIGURED_TARGETS[0],headSha='7'.repeat(40),baseSha='8'.repeat(40);
  const policyText=await readFile(new URL('../.code-analysis.yml',import.meta.url),'utf8');
  const paths=['src/app.py','src/app.php','src/app.rb','src/app.ts','src/component.tsx','src/Main.java','src/KotlinSource.KT','src/main.go','src/main.rs','src/tool.sh','src/native.c','src/style.css','src/index.html','src/query.sql','package.json','package-lock.json','composer.lock','Gemfile.lock','pyproject.toml','requirements.txt','Dockerfile','docker/Dockerfile.worker','.github/workflows/ci.yml','infra/main.tf','openapi.json','model.pkl','Makefile','.env.example','.editorconfig','README.md','mcp.json','roles/api/tasks/main.yml','k8s/deployment.yml','.code-analysis/signed-containers.json','.code-analysis/slsa-targets.json','.code-analysis.yml'];
  const tree=paths.map((path,index)=>({path,type:'blob',sha:(index+1).toString(16).padStart(40,'0'),size:path==='.code-analysis.yml'?Buffer.byteLength(policyText):2}));
  const entryByOid=new Map(tree.map(row=>[row.sha,row]));
  const allScannerConfig={...config,scanner_catalog:catalogFor(SUPPORTED_SCANNERS),projects:config.projects.map(project=>({...project,
    profile:{mode:'agentic-soc',python_test_command:['python','-m','pytest'],commands:{atheris:{argv:['python','fuzz.py'],cwd:'.'}},frontend_build_command:['npm','run','build'],frontend_preview_command:['npm','run','preview'],frontend_preview_url:'http://127.0.0.1:4173/',frontend_lighthouse_budgets:{performance:90,accessibility:90,lcp_ms:2500,cls:0.1}},
    enabled_scanners:[...SUPPORTED_SCANNERS],
  }))};
  const registryPath=`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`;
  const h=helpers({permissions:{pull:true,push:false,admin:false},overrides:{
    [registryPath]:{content:Buffer.from(JSON.stringify(allScannerConfig)).toString('base64')},
    [`repos/${source.repository}/pulls/410`]:{number:410,title:'Full catalog',draft:false,head:{ref:'full-catalog',sha:headSha,repo:{id:source.repository_id,full_name:source.repository}},base:{ref:source.branch,sha:baseSha,repo:{full_name:source.repository}}},
    [`repos/${source.repository}/git/trees/${headSha}?recursive=1`]:{truncated:false,tree},
  },graphql:async(_query,variables)=>{
    const repository={};
    Object.entries(variables).filter(([key])=>key.startsWith('oid')).forEach(([key,oid],index)=>{const entry=entryByOid.get(oid),text=entry?.path==='.code-analysis.yml'?policyText:'AWSTemplateFormatVersion: 2010-09-09\n';repository[`blob${index}`]={oid,byteSize:entry?.size,isBinary:false,isTruncated:false,text};});
    return {repository};
  }});
  const preview=await (await repositoryApi(post('/api/project-preview',{project_id:source.id,selection:{kind:'pr',ref:'410'}}),env,session,h)).json();
  const requested=preview.channels.filter(channel=>channel.selectable).map(channel=>channel.id);
  for(const channel of ['checkov','semgrep','owasp-js']){
    const choice=preview.channels.find(row=>row.id===channel);
    assert.equal(choice.status,'NOT_AVAILABLE');
    assert.equal(choice.selectable,false);
    assert.match(choice.reason,/Security quarantine \(fail closed\):/);
  }
  assert.equal(requested.length,SUPPORTED_SCANNERS.length-UNAVAILABLE_SCANNERS.size-3);
  assert.ok(requested.length>=95);
  const input={project_id:source.id,preview_token:preview.preview_token,requested_channels:requested,idempotency_key:'99999999-9999-4999-8999-999999999999'};
  assert.ok(new TextEncoder().encode(JSON.stringify(input)).byteLength>env.MAX_LAUNCH_BYTES);
  const response=await repositoryApi(post('/api/project-launch',input),env,session,h);
  assert.equal(response.status,202);
  const admitted=h.queueCalls.find(call=>call.path==='/queue/admit').body.request;
  const policyDisabled=new Set(['ext-basedpyright','ext-pytype','ext-type-coverage']);
  assert.deepEqual(admitted.requested_channels,SUPPORTED_SCANNERS.filter(channel=>!UNAVAILABLE_SCANNERS.has(channel)&&!policyDisabled.has(channel)).sort((left,right)=>left.localeCompare(right)));
  assert.equal(Object.hasOwn(admitted.repo_profile.capability_evidence,'target:pull-request'),false);
  assert.deepEqual(admitted.source_capabilities.evidence['target:pull-request'],['pull-request:410']);
  const validation=spawnSync('python',['-c',[
    'import json, sys',
    'from scripts.code_analysis.queue_contract import scanner_target',
    'intent = json.load(sys.stdin)',
    'try:',
    '    scanner_target({"intent": intent})',
    'except Exception as error:',
    '    print(f"{type(error).__name__}: {error}", file=sys.stderr)',
    '    raise',
  ].join('\n')],{cwd:fileURLToPath(new URL('../',import.meta.url)),input:JSON.stringify(admitted),encoding:'utf8'});
  assert.equal(validation.status,0,validation.stderr);

  await assert.rejects(
    ()=>repositoryApi(post('/api/project-launch',{...input,padding:'x'.repeat(env.MAX_PROJECT_LAUNCH_BYTES)}),env,session,h),
    error=>error.status===413&&error.code==='request_too_large'&&error.message.includes(String(env.MAX_PROJECT_LAUNCH_BYTES)),
  );
});

test('dashboard live request builder remains accepted by the Python queue contract',async()=>{
  const root=fileURLToPath(new URL('../',import.meta.url));
  const headSha=execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim();
  const records=execFileSync('git',['ls-tree','-r','-l','-z',headSha],{cwd:root,encoding:'utf8'}).split('\0').filter(Boolean);
  const tree=records.map(record=>{const [metadata,path]=record.split('\t',2),[mode,type,sha,size]=metadata.split(/\s+/);return{mode,type,sha,size:Number(size),path};});
  const entryByOid=new Map(tree.filter(row=>row.type==='blob').map(row=>[row.sha,row]));
  const liveConfig=JSON.parse(await readFile(new URL('../.github/code-analysis/projects.json',import.meta.url),'utf8'));
  const project=liveConfig.projects.find(row=>String(row.id)===String(EXECUTION_REPOSITORY_ID));
  const registryPath=`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`;
  const h=helpers({permissions:{pull:true,push:false,admin:false},overrides:{
    [registryPath]:{content:Buffer.from(JSON.stringify(liveConfig)).toString('base64')},
    [`repos/${project.source_repository.full_name}/branches/${project.preferred_branch}`]:{commit:{sha:headSha}},
    [`repos/${project.source_repository.full_name}/git/trees/${headSha}?recursive=1`]:{truncated:false,tree},
  },graphql:async(_query,variables)=>{
    const repository={};
    Object.entries(variables).filter(([key])=>key.startsWith('oid')).forEach(([key,oid],index)=>{
      const entry=entryByOid.get(oid),text=execFileSync('git',['cat-file','blob',oid],{cwd:root,encoding:'utf8'});
      repository[`blob${index}`]={oid,byteSize:entry.size,isBinary:false,isTruncated:false,text};
    });
    return{repository};
  }});
  const preview=await (await repositoryApi(post('/api/project-preview',{project_id:project.id,selection:{kind:'branch',ref:project.preferred_branch}}),env,session,h)).json();
  const requested=preview.channels.filter(channel=>channel.selectable).map(channel=>channel.id);
  assert.equal(requested.length,83);
  for(const channel of ['ext-basedpyright','ext-pytype','ext-type-coverage','ext-cppcheck','ext-cfn-nag','ext-modelscan']){
    assert.equal(requested.includes(channel),false,channel);
  }
  for(const channel of ['ext-governed-ai-reviewer','github-secret-protection-posture']){
    const optional=preview.channels.find(row=>row.id===channel);
    assert.equal(optional.selectable,true,channel);
    assert.equal(optional.default_selected,false,channel);
  }
  const input={project_id:project.id,preview_token:preview.preview_token,requested_channels:requested,idempotency_key:'98888888-8888-4888-8888-888888888888'};
  assert.equal((await repositoryApi(post('/api/project-launch',input),env,session,h)).status,202);
  const admitted=h.queueCalls.find(call=>call.path==='/queue/admit').body.request;
  const values=new Map(),storage={get:key=>values.get(key),put:(key,value)=>values.set(key,value),delete:key=>values.delete(key),list:async({prefix}={})=>new Map([...values].filter(([key])=>!prefix||key.startsWith(prefix))),transaction:async fn=>fn(storage)};
  const store=new AuthExchangeStore({storage});
  const postQueue=(path,body)=>store.fetch(new Request(`https://control${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}));
  assert.equal((await postQueue('/queue/admit',{request:admitted})).status,201);
  const queued=values.get(`queue:id:${admitted.request_id}`),alreadyCompleted=requested[0];
  queued.channels[alreadyCompleted]={...queued.channels[alreadyCompleted],status:'completed',completed_at:'2026-12-16T00:00:00.000Z',result:{recovered:true}};
  values.set(`queue:id:${admitted.request_id}`,queued);
  const claimResponse=await postQueue('/queue/claim',{request_id:admitted.request_id,source_sha:admitted.source_sha,coordinator_head_sha:headSha,workflow_path:'.github/workflows/code-analysis-coordinator.yml',workflow_run_id:123,workflow_run_attempt:1});
  assert.equal(claimResponse.status,200);
  const claim=await claimResponse.json();
  assert.deepEqual(claim.intent.requested_channels,requested);
  assert.deepEqual(claim.claimed_channels,requested.filter(channel=>channel!==alreadyCompleted));
  const validation=spawnSync('python',['-c',[
    'import json, sys',
    'from scripts.code_analysis.queue_contract import scanner_target',
    'claim = json.load(sys.stdin)',
    'scanner_target(claim)',
  ].join('\n')],{cwd:root,input:JSON.stringify(claim),encoding:'utf8'});
  assert.equal(validation.status,0,validation.stderr);
});

test('repository facade: Fast Path after Worker tenant authorization admits every available channel',async()=>{
  const source=CONFIGURED_TARGETS[0],key='44444444-4444-4444-8444-444444444444';
  const h=helpers({permissions:{pull:true,push:false,admin:false},overrides:{[`repos/${source.repository}/branches/${source.branch}`]:{commit:{sha:'f'.repeat(40)}}}});
  const response=await repositoryApi(postWithKey('/api/project-launch-fast',{projectId:source.id,strategy:'LAST_USED_OR_PREFERRED'},key),env,session,h);
  const result=await response.json(),intent=h.queueCalls.find(call=>call.path==='/queue/admit').body.request;
  assert.equal(response.status,202);
  assert.equal(result.request_id,key);
  assert.equal(result.lifecycle,'Preparing');
  assert.equal(intent.target_sha,'f'.repeat(40));
  assert.equal(intent.selection.ref,source.branch);
  assert.deepEqual(intent.requested_channels,['gitleaks']);
  assert.ok(h.queueCalls.some(call=>call.path==='/queue/status'));
  assert.deepEqual(h.wakeCalls,[[key,'f'.repeat(40),intent.scan_identity.slot_key,intent.tooling_sha]]);
});

test('Fast Path repeats the current users last revision and restores every default scanner',async()=>{
  const source=CONFIGURED_TARGETS[1],key='44444444-4444-4444-8444-444444444445',sha='c'.repeat(40),base='d'.repeat(40);
  const remembered={request_id:'33333333-3333-4333-8333-333333333333',status:'published',intent:{project_id:source.id,actor_id:73,selection:{kind:'pr',ref:'12'},requested_channels:['gitleaks']}};
  const allChannels=['gitleaks','snyk','coderabbit-ai-advisory','ext-governed-ai-reviewer','github-secret-protection-posture'];
  const allScannerConfig={...config,scanner_catalog:catalogFor(allChannels),projects:config.projects.map(project=>({...project,enabled_scanners:allChannels}))};
  const h=helpers({queueRecent:[remembered],overrides:{
    [`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`]:{content:Buffer.from(JSON.stringify(allScannerConfig)).toString('base64')},
    [`repos/${source.repository}/pulls/12`]:{number:12,title:'Remembered PR',draft:false,head:{sha,ref:'feature',repo:{id:source.repository_id,full_name:source.repository}},base:{sha:base,ref:source.branch,repo:{full_name:source.repository}}}
  }});
  const response=await repositoryApi(postWithKey('/api/project-launch-fast',{projectId:source.id,strategy:'LAST_USED_OR_PREFERRED'},key),env,session,h);
  const result=await response.json(),intent=h.queueCalls.find(call=>call.path==='/queue/admit').body.request;
  assert.equal(response.status,202);
  assert.deepEqual(result.selection,{kind:'pr',ref:'12'});
  assert.equal(result.selection_source,'remembered');
  assert.deepEqual(result.requested_channels,['gitleaks']);
  assert.deepEqual(intent.requested_channels,['gitleaks']);
  assert.equal(result.pr_context.number,12);
  assert.equal(intent.target_sha,sha);
  assert.equal(intent.actor_id,73);
});

test('Fast Path falls back safely and launches every configured project',async()=>{
  for(const [index,source] of CONFIGURED_TARGETS.entries()){
    const key=`77777777-7777-4777-8777-${String(index+1).padStart(12,'0')}`,sha=String(index+4).repeat(40);
    const stale={request_id:`88888888-8888-4888-8888-${String(index+1).padStart(12,'0')}`,status:'published',intent:{project_id:source.id,actor_id:73,selection:{kind:'branch',ref:'deleted-branch'},requested_channels:['semgrep']}};
    const h=helpers({queueRecent:[stale],overrides:{[`repos/${source.repository}/branches/deleted-branch`]:new Failure(404,'missing','not_found'),[`repos/${source.repository}/branches/${source.branch}`]:{commit:{sha}}}});
    const response=await repositoryApi(postWithKey('/api/project-launch-fast',{projectId:source.id,strategy:'LAST_USED_OR_PREFERRED'},key),env,session,h);
    const result=await response.json();
    assert.equal(response.status,202);
    assert.equal(result.source_repository,source.repository);
    assert.deepEqual(result.selection,{kind:'branch',ref:source.branch});
    assert.equal(result.selection_source,'preferred_branch');
    assert.equal(result.target_sha,sha);
  }
});

test('a failed wake does not undo durable queue acceptance',async()=>{const source=CONFIGURED_TARGETS[0],key='45555555-5555-4555-8555-555555555555';const h=helpers({wakeCoordinator:async()=>{throw new Error('dispatch unavailable');},overrides:{[`repos/${source.repository}/branches/${source.branch}`]:{commit:{sha:'f'.repeat(40)}}}});const response=await repositoryApi(postWithKey('/api/project-launch-fast',{projectId:source.id,strategy:'LAST_USED_OR_PREFERRED'},key),env,session,h);assert.equal(response.status,202);assert.equal((await response.json()).wake_status,'scheduled_recovery');assert.ok(h.queueCalls.some(call=>call.path==='/queue/admit'));});

test('Fast Path requires a key, exact intent, and current collaborator access',async()=>{
  const source=CONFIGURED_TARGETS[0],intent={projectId:source.id,strategy:'LAST_USED_OR_PREFERRED'};
  await assert.rejects(()=>repositoryApi(post('/api/project-launch-fast',intent),env,session,helpers()),error=>error.status===400&&error.code==='invalid_idempotency_key');
  await assert.rejects(()=>repositoryApi(postWithKey('/api/project-launch-fast',{...intent,channels:['semgrep']},'55555555-5555-4555-8555-555555555555'),env,session,helpers()),error=>error.status===400&&error.code==='invalid_fast_path_intent');
  await assert.rejects(()=>repositoryApi(postWithKey('/api/project-launch-fast',intent,'55555555-5555-4555-8555-555555555555'),env,session,helpers({permissions:{pull:false,push:false,admin:false}})),error=>error.status===403&&error.code==='repository_read_required');
});

test('Fast Path retries return the original accepted request',async()=>{
  const source=CONFIGURED_TARGETS[0],key='66666666-6666-4666-8666-666666666666';
  const h=helpers();h.queue=async(path,body)=>{h.queueCalls.push({path,body});if(path==='/queue/status')return json({request_id:key,status:'queued',queue_position:3,intent:{project_id:source.id,selection:{kind:'branch',ref:source.branch},target_sha:'d'.repeat(40),requested_channels:['semgrep']}},200);throw new Error('must not admit duplicate');};
  const response=await repositoryApi(postWithKey('/api/project-launch-fast',{projectId:source.id,strategy:'LAST_USED_OR_PREFERRED'},key),env,session,h);
  assert.equal(response.status,202);assert.deepEqual(await response.json(),{status:'queued',lifecycle:'Preparing',request_id:key,run_id:null,repository:EXECUTION_REPOSITORY,source_repository:source.repository,target_sha:'d'.repeat(40),selection:{kind:'branch',ref:source.branch},selection_source:'remembered',preferred_branch:source.branch,requested_channels:['semgrep'],pr_context:null,duplicate:true});
});

test('projects is the workspace home contract and dashboard is retired',async()=>{
  const h=helpers();h.queue=async path=>path==='/queue/recent'?json({requests:[{request_id:'77777777-7777-4777-8777-777777777777',status:'preparing',created_at:'2026-10-19T00:00:00Z',intent:{project_id:CONFIGURED_TARGETS[0].id,selection:{kind:'branch',ref:CONFIGURED_TARGETS[0].branch},target_sha:'e'.repeat(40)}}]}):json({error:'not_found'},404);
  const response=await repositoryApi(get('/api/projects'),env,session,h),result=await response.json();
  assert.equal(response.status,200);assert.equal(result.projects.length,CONFIGURED_TARGETS.length);
  assert.equal(result.summary.projects,CONFIGURED_TARGETS.length);assert.equal(result.summary.preparing,1);
  assert.equal(result.projects[0].lifecycle,'Preparing');assert.equal(result.projects[0].active_analysis.request_id,'77777777-7777-4777-8777-777777777777');
  assert.ok(['Preparing','Analyzing','Ready','Needs attention'].includes(result.projects[1].lifecycle));
  assert.ok(!JSON.stringify(result).includes('user-token'));
  assert.equal(await repositoryApi(get('/api/dashboard'),env,session,h),null);
});

test('non-collaborators cannot launch and no user source repository can override the registry',async()=>{
  const h=helpers({permissions:{pull:false,push:false,admin:false}});
  await assert.rejects(()=>repositoryApi(post('/api/project-launch',{project_id:'1267340546',kind:'branch',ref:'Testing'}),env,session,h),error=>error.status===403&&error.code==='repository_read_required');
  assert.ok(h.calls.every(call=>!call.options.method));
  await assert.rejects(()=>repositoryApi(get('/api/projects?repository=attacker/private-repo'),env,session,helpers()),error=>error.status===400&&error.code==='repository_not_configurable');
});

test('retired configuration endpoints are absent',async()=>{
  assert.equal(await repositoryApi(post('/api/projects/preview',{project_id:'1278177697',changes:{}}),env,session,helpers({permissions:{pull:true,push:true,admin:true}})),null);
});

test('identity drift or an incomplete target registry fails closed',async()=>{
  const changed={...config,projects:config.projects.slice(0,1)};
  const h=helpers({overrides:{[`repos/${EXECUTION_REPOSITORY}/contents/.github/code-analysis/projects.json?ref=main`]:{content:Buffer.from(JSON.stringify(changed)).toString('base64')}}});
  await assert.rejects(()=>repositoryApi(get('/api/projects'),env,session,h),error=>error.status===503&&error.code==='target_registry_invalid');
  const sourceMismatch=helpers({overrides:{[`repos/${CONFIGURED_TARGETS[0].repository}`]:{id:99,full_name:CONFIGURED_TARGETS[0].repository,private:false}}});
  await assert.rejects(()=>repositoryApi(get(`/api/project-readiness?project_id=${CONFIGURED_TARGETS[0].id}`),env,session,sourceMismatch),error=>error.status===409&&error.code==='project_identity');
  const listMismatch=helpers({overrides:{[`repos/${CONFIGURED_TARGETS[0].repository}`]:{id:99,full_name:CONFIGURED_TARGETS[0].repository,private:false}}});
  assert.equal((await repositoryApi(get('/api/projects'),env,session,listMismatch)).status,200);
  await assert.rejects(()=>repositoryApi(get(`/api/project-identity?project_id=${CONFIGURED_TARGETS[0].id}`),env,session,listMismatch),error=>error.status===409&&error.code==='project_identity');
});

test('repository facade honors an explicit tenant launch denial even for a pull collaborator',async()=>{
  const source=CONFIGURED_TARGETS[0],denied={...session,tenant_launch_allowed:false};
  const h=helpers({permissions:{pull:true,push:true,admin:true}});
  const registry=await (await repositoryApi(get('/api/projects'),env,denied,h)).json();
  assert.equal(registry.can_launch,false);assert.equal(registry.capabilities.launch,false);
  for(const [path,value] of [['/api/project-launch',{project_id:source.id}],['/api/project-launch-fast',{projectId:source.id,strategy:'LAST_USED_OR_PREFERRED'}]]){
    await assert.rejects(()=>repositoryApi(post(path,value),env,denied,h),error=>error.status===403&&error.code==='role_forbidden');
  }
  assert.equal(h.queueCalls.some(call=>call.path==='/queue/admit'),false);
  const allowed=await (await repositoryApi(get('/api/projects'),env,{...session,tenant_launch_allowed:true},helpers({permissions:{pull:true,push:false,admin:false}}))).json();
  assert.equal(allowed.can_launch,true);
});
