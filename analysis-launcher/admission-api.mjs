import {readBody,BodyLimitError,resolveLimit,DEFAULT_LIMITS} from './request-limits.mjs';
import {ADMISSION_SCOPED_ROUTES,installationAllowed,INSTALLATION_SCOPE_ERROR} from './authorization-policy.mjs';
import {analysisPlan} from './repo-profiler.mjs';
import {REPO_POLICY_PATH,resolveScannerPolicy,validateRequestedPolicyChannels} from './scanner-policy.mjs';
import {SCANNER_PORTFOLIO} from './scanner-portfolio.mjs';
import {BASELINE_SCANNERS,SCANNER_CAPABILITIES,SCANNER_GROUPS,SUPPORTED_SCANNERS,UNAVAILABLE_SCANNERS,UNAVAILABLE_SCANNER_REASONS,VENDOR_SCANNERS} from './target-registry.mjs';
import {approvedConfiguration,canManageInstallation,defaultOnboardingPolicy,installationFor,profileRepository,publicRepository,repositoryFor} from './onboarding-api.mjs';
import {isManagedWorkflow,workflowPath} from './onboarding-workflow.mjs';
import {admissionStoreKey,createAdmission,createTombstone,publicAdmission,revokeAdmission,sha256,validateTargetSelection,verifyAdmission} from './repository-admission.mjs';

const SHA=/^[a-f0-9]{40}$/i,UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const ADMISSION_FIELDS=new Set(['installation_id','repository_id','operation','reason']);
const PREVIEW_FIELDS=new Set(['installation_id','repository_id','selection']);
const LAUNCH_FIELDS=new Set(['installation_id','repository_id','preview_token','requested_channels','idempotency_key','run_again']);
const exact=(value,fields)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).every(key=>fields.has(key));
const lexical=(left,right)=>String(left).localeCompare(String(right),'en');
const decodeContent=value=>{try{const binary=atob(String(value||'').replace(/\s/g,''));return new TextDecoder().decode(Uint8Array.from(binary,c=>c.charCodeAt(0)));}catch{return null;}};
const toolFor=channel=>SCANNER_PORTFOLIO.tools.find(tool=>tool.channel===channel||`ext-${tool.tool_id}`===channel);

async function purgeRepositoryEvidence(env,repositoryId){
 const root=`repositories/${String(env.ANALYSIS_REPOSITORY||'').toLowerCase()}/analysis-scans`,indexKey=`${root}/${repositoryId}/index.json`,indexObject=env.ANALYSIS_REPORTS?await env.ANALYSIS_REPORTS.get(indexKey):null;
 const stateKey=`repositories/${String(env.ANALYSIS_REPOSITORY||'').toLowerCase()}/analysis-state-${repositoryId}.json`,stateObject=env.ANALYSIS_STATE?await env.ANALYSIS_STATE.get(stateKey):null;
 if(stateObject&&!indexObject)throw new Error('admission_report_index_unavailable');
 let scanKeys=[];if(indexObject){try{const index=await indexObject.json();scanKeys=(index.available_scans||[]).map(row=>row.scan_key).filter(value=>/^[a-f0-9]{64}$/.test(value));}catch{throw new Error('admission_report_index_invalid');}}
 if(env.ANALYSIS_REPORTS){for(const scanKey of new Set(scanKeys)){let cursor;do{const page=await env.ANALYSIS_REPORTS.list({prefix:`${root}/${scanKey}/`,cursor});if(page.objects.length)await env.ANALYSIS_REPORTS.delete(page.objects.map(row=>row.key));cursor=page.truncated?page.cursor:undefined;}while(cursor);}await env.ANALYSIS_REPORTS.delete(indexKey);}
 if(env.ANALYSIS_STATE)await env.ANALYSIS_STATE.delete(stateKey);
 return{scan_count:new Set(scanKeys).size};
}

async function requestBody(request,env,Failure){
 if(!(request.headers.get('Content-Type')||'').startsWith('application/json'))throw new Failure(415,'JSON required.','unsupported_media_type');
 try{return JSON.parse(new TextDecoder().decode(await readBody(request,resolveLimit(env.MAX_ONBOARDING_BYTES,DEFAULT_LIMITS.onboarding))));}
 catch(error){if(error instanceof BodyLimitError)throw new Failure(413,error.message,'request_too_large');throw new Failure(400,'Invalid JSON.','invalid_json');}
}

async function policyFor(onboardingStore,installation){
 const response=await onboardingStore(`installation:${installation.id}`,'/policy/get',{}),payload=await response.json();
 return payload.policy||defaultOnboardingPolicy(installation);
}

function dynamicProject(configuration,repository){
 const template=configuration.projects[0];
 return{id:String(repository.id),source_repository:{id:repository.id,full_name:repository.full_name,private:repository.private===true},relationship:'observer',preferred_branch:repository.default_branch,native_feedback_enabled:false,profile:{mode:'code-analysis-dashboard'},enabled_scanners:[...template.enabled_scanners],deferred_channels:{},report_budget_bytes:Number(template.report_budget_bytes||900000000)};
}

export function channelChoices(project,profile,policy,repository){
 const capabilities=new Set(profile.capabilities||[]),allowedPrivate=new Set(policy.private_repo_usage_tiers||[]);
 const rows=[...new Set(project.enabled_scanners)].map(channel=>{
  const tool=toolFor(channel),required=SCANNER_CAPABILITIES[channel]||[],supported=SUPPORTED_SCANNERS.includes(channel),available=!UNAVAILABLE_SCANNERS.has(channel),applicable=BASELINE_SCANNERS.has(channel)||required.every(value=>capabilities.has(value));
  const privateAllowed=!repository.private||!tool||allowedPrivate.has(tool.usage_tier),aiAllowed=policy.ai_default_enabled||!['agentic_ai','hybrid'].includes(tool?.engine_type),credentialless= !VENDOR_SCANNERS.has(channel);
  const selectable=supported&&available&&applicable&&privateAllowed&&aiAllowed&&credentialless,blocker=!available?'quarantine':!supported?'unsupported':!applicable?'capability':!privateAllowed?'usage_tier':!aiAllowed?'ai_policy':!credentialless?'credential_boundary':null;
  const reason=!supported?'No registered adapter in this tooling revision.':!available?`Security quarantine (fail closed): ${UNAVAILABLE_SCANNER_REASONS[channel]}`:!applicable?`Immutable source does not provide required capabilities: ${required.join(', ')}`:!privateAllowed?`Organization policy does not allow ${tool?.usage_tier||'this usage tier'} on private repositories.`:!aiAllowed?'Organization policy keeps AI scanners disabled by default.':!credentialless?'External-service channels are withheld from arbitrary-repository jobs so the admitted source handoff remains credentialless.':'';
  return{id:channel,layer:BASELINE_SCANNERS.has(channel)?'baseline':'extension',required_capabilities:required,mode:VENDOR_SCANNERS.has(channel)?'vendor':'portable',group:(SCANNER_GROUPS.find(group=>group.includes(channel))||[channel]).join('+'),status:!supported||!available?'NOT_AVAILABLE':selectable?'READY':'NOT_APPLICABLE',reason,blocker,default_selected:selectable,selectable};
 });
 for(const group of SCANNER_GROUPS){const members=rows.filter(row=>group.includes(row.id));if(members.some(row=>row.selectable)&&!members.every(row=>row.selectable))for(const row of members){row.selectable=false;row.default_selected=false;row.status='SETUP_REQUIRED';row.reason='Every channel in this shared producer lane must be selectable.';}}
 return rows;
}

async function activeScope(onboardingStore,installationId,repositoryId,Failure){
 const response=await onboardingStore(admissionStoreKey(installationId,repositoryId),'/admission/get',{}),payload=await response.json(),admission=payload.admission;
 if(!(await verifyAdmission(admission,{active:true})))throw new Failure(409,'This repository is not actively admitted for analysis.','repository_not_admitted');
 return admission;
}

export async function resolveTarget(repository,selection,token,github,Failure){
 const selected=validateTargetSelection(selection);if(!selected)throw new Failure(400,'Choose a default branch, named branch, pull request, or full commit SHA.','invalid_selection');
 const effective=selected.kind==='default'?{kind:'branch',ref:repository.default_branch}:selected;
 const path=effective.kind==='branch'?`branches/${encodeURIComponent(effective.ref)}`:effective.kind==='pr'?`pulls/${effective.ref}`:`commits/${effective.ref}`;
 const resolved=await github(`repos/${repository.full_name}/${path}`,token),targetSha=effective.kind==='branch'?resolved?.commit?.sha:effective.kind==='pr'?resolved?.head?.sha:resolved?.sha;
 if(!SHA.test(targetSha||'')||effective.kind==='commit'&&targetSha.toLowerCase()!==effective.ref)throw new Failure(409,'GitHub did not verify the exact requested revision.','revision_unavailable');
 let prContext=null;
 if(effective.kind==='pr'){
  if(resolved?.state!=='open'||resolved?.base?.repo?.id!==repository.id||resolved?.head?.repo?.id!==repository.id||!SHA.test(resolved.base?.sha||'')||!resolved.head?.ref||!resolved.base?.ref)throw new Failure(409,'Cross-repository, closed, deleted-head, or unverifiable pull requests are not admitted.','pull_request_not_admitted');
  prContext={number:resolved.number,title:String(resolved.title||''),draft:resolved.draft===true,head_repository:repository.full_name,head_repository_id:repository.id,head_branch:resolved.head.ref,head_sha:targetSha.toLowerCase(),base_repository:repository.full_name,base_branch:resolved.base.ref,base_sha:resolved.base.sha.toLowerCase()};
 }
 return{selection:selected,resolved_selection:effective,target_sha:targetSha.toLowerCase(),pr_context:prContext};
}

async function snapshot({configuration,repository,policy,admission,selection,token,github,githubGraphql,Failure}){
 const target=await resolveTarget(repository,selection,token,github,Failure),profile=await profileRepository(repository,token,github,githubGraphql,Failure,{sha:target.target_sha,profile:{mode:'code-analysis-dashboard'}}),project=dynamicProject(configuration,repository),capabilities=[...profile.identity.capabilities],evidence={...profile.identity.capability_evidence};
 if(target.pr_context){capabilities.push('target:pull-request');evidence['target:pull-request']=[`pull-request:${target.pr_context.number}`];}
 const sourceCapabilityBase={schema_version:'source-capabilities-v1',capabilities:[...new Set(capabilities)].sort(lexical),evidence,file_count:profile.identity.inventory.file_count},sourceCapabilities={schema_version:'source-capability-identity-v1',inventory_schema_version:sourceCapabilityBase.schema_version,digest:await sha256(sourceCapabilityBase),...Object.fromEntries(Object.entries(sourceCapabilityBase).filter(([key])=>key!=='schema_version'))},routingProfile={...profile.identity,capabilities:sourceCapabilityBase.capabilities,capability_evidence:evidence},detectedChannels=channelChoices(project,routingProfile,policy,repository);
  let policyResolution;try{policyResolution=await resolveScannerPolicy({text:profile.manifest_text[REPO_POLICY_PATH],present:profile.blob_paths.includes(REPO_POLICY_PATH),channels:detectedChannels,portfolio:SCANNER_PORTFOLIO,mandatory_channels:policy.mandatory_scanner_channels||[],groups:SCANNER_GROUPS,organization:policy,repository_private:repository.private===true,sha256});}catch(error){throw new Failure(409,String(error.message||error),'invalid_repository_policy');}
  if(!profile.blob_paths.includes(REPO_POLICY_PATH)&&['advisory','enforcing'].includes(admission.pr_diff_ratchet_mode))policyResolution.policy.overrides.pr_diff_ratchet={enabled:true,mode:admission.pr_diff_ratchet_mode,severity_threshold:'high',exclude_paths:[],reason:'Enabled through the reviewed Phase 3B setup pull request.'};
 const channels=policyResolution.channels,planBase={...analysisPlan(channels,profile.identity),policy:policyResolution.policy,repo_profile_digest:profile.identity.digest,scanner_catalog_digest:configuration.scanner_catalog.digest},plan={...planBase,digest:await sha256(planBase)};
 const branchName=target.pr_context?.head_branch||(target.resolved_selection.kind==='branch'?target.resolved_selection.ref:'@detached'),components=[repository.id,branchName,target.pr_context?.number||0,target.target_sha],scanIdentity={schema_version:'scan-identity-v1',repo_id:repository.id,branch_name:branchName,pr_number:target.pr_context?.number||0,head_sha:target.target_sha,key:await sha256(components),slot_key:await sha256(components.slice(0,3))};
 const profileBase={enabled_scanners:[...project.enabled_scanners].sort(lexical),deferred_channels:{},native_feedback_enabled:false,profile:project.profile,admission_scope_key:admission.scope_key};
 return{preview_id:crypto.randomUUID(),previewed_at:new Date().toISOString(),project_id:String(repository.id),source_repository:repository.full_name,source_repository_id:repository.id,requested_target:target.selection,selection:target.resolved_selection,resolved_selection:target.resolved_selection,target_sha:target.target_sha,pr_context:target.pr_context,scan_identity:scanIdentity,tooling_sha:configuration.tooling_sha,workflow_definition:configuration.workflow_definition,scanner_catalog:configuration.scanner_catalog,scanner_portfolio:SCANNER_PORTFOLIO,repo_profile:profile.identity,analysis_plan:plan,source_capabilities:sourceCapabilities,profile_digest:await sha256(profileBase),profile_mode:'code-analysis-dashboard',channels,admission};
}

const snapshotIdentity=value=>({project_id:value.project_id,source_repository:value.source_repository,source_repository_id:value.source_repository_id,requested_target:value.requested_target,selection:value.selection,resolved_selection:value.resolved_selection,target_sha:value.target_sha,pr_context:value.pr_context,scan_identity:value.scan_identity,tooling_sha:value.tooling_sha,workflow_definition:value.workflow_definition,scanner_catalog_digest:value.scanner_catalog.digest,repo_profile_digest:value.repo_profile.digest,analysis_plan_digest:value.analysis_plan.digest,source_capability_digest:value.source_capabilities.digest,profile_digest:value.profile_digest,admission_digest:value.admission.digest});

export async function admissionApi(request,env,session,helpers){
 const {github,githubGraphql,githubRequest,json,Failure,seal,unseal,installationToken,onboardingStore,serviceToken,queue,aiGovernance}=helpers,url=new URL(request.url);
 if(!url.pathname.startsWith('/api/admission/'))return null;
 // Defense in depth: the Worker resolves the tenant role first; an explicit false is never overridden by repository permissions.
 if(url.pathname==='/api/admission/lifecycle'&&request.method==='POST'&&session.tenant_onboard_allowed===false)throw new Failure(403,'Organization administrator access is required for admission changes.','role_forbidden');
 if(['/api/admission/preview','/api/admission/launch'].includes(url.pathname)&&request.method==='POST'&&session.tenant_launch_allowed===false)throw new Failure(403,'Explicit tenant launch authority is required.','role_forbidden');
 // Tenant installation scope is enforced from the Worker-resolved active-organization allowlist BEFORE the identity read, any installation token mint,
 // any GitHub read or write, any Durable Object admission read, and any R2 access. Browser-supplied installation IDs are never trusted on their own.
 const routeKey=`${request.method} ${url.pathname}`;
 if(!ADMISSION_SCOPED_ROUTES.has(routeKey))return null;
 const scopedBody=request.method==='POST'?await requestBody(request,env,Failure):undefined;
 if(!installationAllowed(session,request.method==='POST'?scopedBody?.installation_id:url.searchParams.get('installation_id')))throw new Failure(INSTALLATION_SCOPE_ERROR.status,INSTALLATION_SCOPE_ERROR.message,INSTALLATION_SCOPE_ERROR.code);
 const actor=await github('user',session.token);if(actor?.id!==session.user_id||actor.login?.toLowerCase()!==session.login.toLowerCase())throw new Failure(401,'Sign in again; the session identity changed.','session_identity_changed');

 if(request.method==='POST'&&url.pathname==='/api/admission/lifecycle'){
  const input=scopedBody;if(!exact(input,ADMISSION_FIELDS)||!['admit','revoke','delete'].includes(input.operation))throw new Failure(400,'A valid repository lifecycle operation is required.','invalid_request');
  const resolved=await repositoryFor(github,session.token,Number(input.installation_id),Number(input.repository_id),{admin:true});if(!resolved)throw new Failure(403,'Live repository administration through this installation is required.','repository_admin_required');
  const {installation,repository}=resolved;if(!(await canManageInstallation(github,session.token,session,installation)))throw new Failure(403,'Installation administration is required.','organization_admin_required');
  const key=admissionStoreKey(installation.id,repository.id),stored=await onboardingStore(key,'/admission/get',{}),state=await stored.json(),current=state.admission;
  if(input.operation==='admit'){
   if(repository.archived||repository.disabled||!repository.default_branch)throw new Failure(409,'Archived, disabled, or branchless repositories cannot be admitted.','repository_not_admittable');
   const setupResponse=await onboardingStore(`repository:${repository.id}`,'/setup/get',{}),setup=(await setupResponse.json()).setup;
   if(setup?.schema_version!=='setup-pr-receipt-v1'||setup.installation_id!==installation.id||setup.repository_id!==repository.id||setup.repository!==repository.full_name)throw new Failure(409,'A matching Phase 3B setup receipt is required before admission.','setup_receipt_required');
   const token=await installationToken(env,installation.id,repository.id,{contents:'read',metadata:'read'}),workflow=await githubRequest(`repos/${repository.full_name}/contents/${workflowPath()}?ref=${encodeURIComponent(repository.default_branch)}`,token);
   if(!workflow.ok||!isManagedWorkflow(decodeContent((await workflow.json()).content)))throw new Failure(409,'Merge the server-generated setup workflow before admitting this repository.','setup_not_merged');
   const profile=await profileRepository(repository,token,github,githubGraphql,Failure),policy=await policyFor(onboardingStore,installation),generation=Math.max(Number(current?.generation||0),Number(state.tombstone?.generation||0))+1,admission=await createAdmission({installation,repository,actor,policy,profile:profile.identity,setup,generation});
   const activated=await queue('/queue/activate-scope',{admission});if(!activated.ok)throw new Failure(503,'The analysis queue could not activate this repository scope.','admission_activation_failed');
   const persisted=await onboardingStore(key,'/admission/put',{admission});
   if(!persisted.ok){const compensation=await revokeAdmission(admission,actor,'Admission storage failed during activation.');await queue('/queue/revoke-scope',{admission:compensation});throw new Failure(503,'The repository admission could not be stored.','admission_storage_failed');}
   return json({schema_version:'repository-admission-result-v1',admission:publicAdmission(admission)},201);
  }
  if(!(await verifyAdmission(current)))throw new Failure(404,'No repository admission exists for this installation.','repository_not_admitted');
  const revoked=current.status==='revoked'?current:await revokeAdmission(current,actor,input.reason),queueResult=await queue('/queue/revoke-scope',{admission:revoked});if(!queueResult.ok)throw new Failure(503,'The analysis queue could not revoke this repository scope.','admission_revocation_failed');
  for(const tool of SCANNER_PORTFOLIO.tools.filter(tool=>tool.state==='active'&&tool.setup_mode==='auth_or_byok_required'&&['agentic_ai','hybrid'].includes(tool.engine_type))){const response=await aiGovernance(revoked.tenant_id,'/vault/revoke',{schema_version:'byok-key-operation-v1',tenant_id:revoked.tenant_id,repo_id:repository.id,scanner_id:tool.tool_id});if(!response.ok&&response.status!==404&&(await response.json().catch(()=>({}))).error!=='key_not_active')throw new Failure(503,'One or more BYOK slots could not be revoked.','byok_revocation_failed');}
  if(input.operation==='revoke'){await onboardingStore(key,'/admission/revoke',{admission:revoked});return json({schema_version:'repository-admission-result-v1',admission:publicAdmission(revoked)});}
  const tombstone=await createTombstone(revoked,actor),purged=await purgeRepositoryEvidence(env,repository.id);await onboardingStore(`repository:${repository.id}`,'/setup/delete',{});await onboardingStore(key,'/admission/delete',{tombstone});return json({schema_version:'repository-deletion-result-v1',tombstone,purged});
 }

 const installationId=Number(request.method==='GET'?url.searchParams.get('installation_id'):undefined),repositoryId=Number(request.method==='GET'?url.searchParams.get('repository_id'):undefined);
 if(request.method==='GET'&&url.pathname==='/api/admission/status'){
  const resolved=await repositoryFor(github,session.token,installationId,repositoryId);if(!resolved)throw new Failure(403,'This repository is not available through the selected installation.','repository_not_authorized');
  const response=await onboardingStore(admissionStoreKey(installationId,repositoryId),'/admission/get',{}),state=await response.json(),admission=state.admission;
  if(admission&&(!(await verifyAdmission(admission))||admission.repository_id!==resolved.repository.id||admission.repository!==resolved.repository.full_name))throw new Failure(409,'Stored admission identity no longer matches GitHub.','admission_identity_changed');
  return json({schema_version:'repository-admission-status-v1',repository:publicRepository(resolved.repository),admission:publicAdmission(admission),tombstone:state.tombstone||null});
 }

 if(request.method==='GET'&&url.pathname==='/api/admission/targets'){
  const admission=await activeScope(onboardingStore,installationId,repositoryId,Failure),resolved=await repositoryFor(github,session.token,installationId,repositoryId);if(!resolved||resolved.repository.full_name!==admission.repository)throw new Failure(403,'Repository installation access was removed.','repository_revoked');
  const token=await installationToken(env,installationId,repositoryId,{contents:'read',metadata:'read',pull_requests:'read'}),[branches,prs]=await Promise.all([helpers.pages(`repos/${resolved.repository.full_name}/branches`,token),helpers.pages(`repos/${resolved.repository.full_name}/pulls?state=open`,token)]);
  return json({schema_version:'repository-target-catalog-v1',repository:resolved.repository.full_name,default_branch:resolved.repository.default_branch,branches:branches.map(row=>({name:row.name,sha:row.commit?.sha})),pull_requests:prs.map(row=>({number:row.number,title:String(row.title||''),draft:row.draft===true,head_branch:row.head?.ref||'',head_sha:row.head?.sha||'',same_repository:row.head?.repo?.id===repositoryId,base_branch:row.base?.ref||'',base_sha:row.base?.sha||''}))});
 }

 if(request.method==='GET'&&url.pathname==='/api/admission/activity'){
  const requestId=url.searchParams.get('request_id');if(!UUID.test(requestId||''))throw new Failure(400,'A valid analysis request is required.','invalid_request');
  const resolved=await repositoryFor(github,session.token,installationId,repositoryId);if(!resolved)throw new Failure(403,'This repository is not available through the selected installation.','repository_not_authorized');
  const stored=await onboardingStore(admissionStoreKey(installationId,repositoryId),'/admission/get',{}),state=await stored.json(),scope=state.admission||state.tombstone;
  if(!scope||scope.repository_id!==repositoryId||scope.installation_id!==installationId)throw new Failure(404,'Repository lifecycle state is unavailable.','repository_not_admitted');
  const response=await queue('/queue/status',{request_id:requestId});if(!response.ok)return response;
  const row=await response.json();if(row.intent?.admission?.scope_key!==scope.scope_key)throw new Failure(403,'The request belongs to another repository scope.','repository_not_authorized');
  return json({schema_version:'repository-analysis-activity-v1',request_id:row.request_id,status:row.status,source_sha:row.intent?.source_sha,scan_identity:row.intent?.scan_identity,requested_channels:row.intent?.requested_channels||[],result:row.result||null,created_at:row.created_at,updated_at:row.updated_at,completed_at:row.completed_at||null});
 }

 if(request.method==='POST'&&url.pathname==='/api/admission/preview'){
  const input=scopedBody;if(!exact(input,PREVIEW_FIELDS))throw new Failure(400,'Preview accepts only the verified repository scope and target selection.','invalid_request');
  const admission=await activeScope(onboardingStore,Number(input.installation_id),Number(input.repository_id),Failure),resolved=await repositoryFor(github,session.token,Number(input.installation_id),Number(input.repository_id));if(!resolved||resolved.repository.full_name!==admission.repository)throw new Failure(403,'Repository installation access was removed.','repository_revoked');
  const token=await installationToken(env,admission.installation_id,admission.repository_id,{contents:'read',metadata:'read',pull_requests:'read'}),configuration=await approvedConfiguration(env,github,serviceToken,Failure),policy=await policyFor(onboardingStore,resolved.installation),value=await snapshot({configuration,repository:resolved.repository,policy,admission,selection:input.selection,token,github,githubGraphql,Failure}),actorId=actor.id;
  const sealed={type:'admission-preview',exp:Date.now()+10*60*1000,actor_id:actorId,installation_id:admission.installation_id,repository_id:admission.repository_id,admission_digest:admission.digest,snapshot_digest:await sha256(snapshotIdentity(value)),snapshot:{requested_target:value.requested_target}};
  return json({...value,preview_token:await seal(sealed,env.SESSION_KEY)});
 }

 if(request.method==='POST'&&url.pathname==='/api/admission/launch'){
  const input=scopedBody;if(!exact(input,LAUNCH_FIELDS)||typeof input.preview_token!=='string'||input.preview_token.length>8192||!UUID.test(input.idempotency_key||'')||!Array.isArray(input.requested_channels)||!input.requested_channels.length||input.requested_channels.length>SUPPORTED_SCANNERS.length||new Set(input.requested_channels).size!==input.requested_channels.length)throw new Failure(400,'A valid preview, channel selection, and idempotency key are required.','invalid_request');
  let sealed;try{sealed=await unseal(input.preview_token,env.SESSION_KEY,'admission-preview');}catch{throw new Failure(409,'The repository preview expired or is invalid.','preview_expired');}
  if(sealed.actor_id!==actor.id||sealed.installation_id!==Number(input.installation_id)||sealed.repository_id!==Number(input.repository_id))throw new Failure(400,'The preview does not match this repository or actor.','preview_required');
  const admission=await activeScope(onboardingStore,sealed.installation_id,sealed.repository_id,Failure);if(admission.digest!==sealed.admission_digest)throw new Failure(409,'Repository admission changed after preview.','stale_preview');
  const resolved=await repositoryFor(github,session.token,sealed.installation_id,sealed.repository_id);if(!resolved||resolved.repository.full_name!==admission.repository)throw new Failure(403,'Repository installation access was removed.','repository_revoked');
  const token=await installationToken(env,admission.installation_id,admission.repository_id,{contents:'read',metadata:'read',pull_requests:'read'}),configuration=await approvedConfiguration(env,github,serviceToken,Failure),policy=await policyFor(onboardingStore,resolved.installation),current=await snapshot({configuration,repository:resolved.repository,policy,admission,selection:sealed.snapshot.requested_target,token,github,githubGraphql,Failure});
  if(await sha256(snapshotIdentity(current))!==sealed.snapshot_digest)throw new Failure(409,'Repository target, profile, policy, or tooling changed after preview.','stale_preview');
  if(input.requested_channels.some(channel=>!current.channels.some(row=>row.id===channel&&row.selectable))||SCANNER_GROUPS.some(group=>group.some(channel=>input.requested_channels.includes(channel))&&!group.every(channel=>input.requested_channels.includes(channel))))throw new Failure(400,'One or more scanner channels are not applicable to this immutable target.','invalid_channels');
  try{validateRequestedPolicyChannels(current.channels,input.requested_channels);}catch(error){throw new Failure(400,error.message,'org_guardrail_required');}
  const planBase={...analysisPlan(current.channels,current.repo_profile,input.requested_channels),policy:current.analysis_plan.policy,repo_profile_digest:current.repo_profile.digest,scanner_catalog_digest:current.scanner_catalog.digest},plan={...planBase,digest:await sha256(planBase)},requestId=input.idempotency_key.toLowerCase(),checkoutRepository=current.pr_context?.head_repository||current.source_repository,checkoutRepositoryId=current.pr_context?.head_repository_id||current.source_repository_id;
  const intent={schema_version:'analysis-request-v6',request_id:requestId,execution_repository_id:Number(env.ANALYSIS_REPOSITORY_ID),project_id:String(current.project_id),source_repository:current.source_repository,source_repository_id:current.source_repository_id,selection:current.selection,resolved_selection:{repository:checkoutRepository,repository_id:checkoutRepositoryId,kind:'commit',ref:current.target_sha},source_sha:current.target_sha,target_sha:current.target_sha,pr_context:current.pr_context,scan_identity:current.scan_identity,requested_channels:[...input.requested_channels].sort(lexical),tooling_sha:current.tooling_sha,workflow_definition:current.workflow_definition,scanner_catalog:current.scanner_catalog,repo_profile:current.repo_profile,analysis_plan:plan,source_capabilities:current.source_capabilities,profile_digest:current.profile_digest,profile_mode:'code-analysis-dashboard',admission,analysis_key:{project_id:String(current.project_id),source_repository_id:current.source_repository_id,target_sha:current.target_sha,scan_identity_key:current.scan_identity.key,tooling_sha:current.tooling_sha,workflow_definition_digest:current.workflow_definition.digest,scanner_catalog_digest:current.scanner_catalog.digest,repo_profile_digest:current.repo_profile.digest,analysis_plan_digest:plan.digest,source_capability_digest:current.source_capabilities.digest,profile_digest:current.profile_digest,admission_digest:admission.digest},actor_id:actor.id,idempotency_key:requestId,run_again:input.run_again===true,preview_id:current.preview_id,created_at:new Date().toISOString()};
  const admitted=await queue('/queue/admit',{request:intent}),payload=await admitted.json();if(!admitted.ok)throw new Failure(admitted.status===409?409:admitted.status===429?429:503,'The repository analysis request was not accepted.',payload.error||'analysis_unavailable');
  try{await helpers.wakeCoordinator(payload.request_id||requestId,current.target_sha,current.scan_identity.slot_key,current.tooling_sha);}catch{}
  return json({schema_version:'repository-analysis-admission-v1',status:'preparing',request_id:payload.request_id||requestId,project_id:String(current.project_id),repository:current.source_repository,target_sha:current.target_sha,scan_identity:current.scan_identity,admission:publicAdmission(admission)},202);
 }
 return null;
}
