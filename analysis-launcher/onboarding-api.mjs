import {readBody,BodyLimitError,resolveLimit,DEFAULT_LIMITS} from './request-limits.mjs';
import {installationAllowed} from './authorization-policy.mjs';
import {analysisPlan,profileEntries,repoProfile} from './repo-profiler.mjs';
import {SCANNER_PORTFOLIO} from './scanner-portfolio.mjs';
import {BASELINE_SCANNERS,SCANNER_CAPABILITIES,SUPPORTED_SCANNERS,UNAVAILABLE_SCANNERS,VENDOR_SCANNERS,validateTargetRegistry} from './target-registry.mjs';
import {isManagedWorkflow,setupBranch,unifiedWorkflowDiff,workflowDocument,workflowPath} from './onboarding-workflow.mjs';

const SHA=/^[a-f0-9]{40}$/i,DIGEST=/^[a-f0-9]{64}$/i;
// Discovery stays below the Worker's 50-subrequest ceiling: one installation
// request plus at most 10 * (three repository pages + one membership check).
const PROFILE_BLOB_BATCH_SIZE=32,MAX_INSTALLATIONS=10,MAX_REPOSITORY_PAGES=3,MAX_REPOSITORIES=MAX_REPOSITORY_PAGES*100;
const USAGE_TIERS=new Set(['free_oss','copyleft','public_oss_only','commercial_or_byok']);
const POLICY_FIELDS=new Set(['installation_id','default_enabled_channels','mandatory_scanner_channels','private_repo_usage_tiers','ai_default_enabled']);
const PREVIEW_FIELDS=new Set(['installation_id','repository_id','private_repository_consent','pr_diff_ratchet_mode']);
const SETUP_FIELDS=new Set(['installation_id','repository_id','preview_token']);
const lexical=(left,right)=>String(left).localeCompare(String(right),'en');

const stable=value=>Array.isArray(value)?`[${value.map(stable).join(',')}]`:value&&typeof value==='object'?`{${Object.keys(value).sort(lexical).map(key=>`${JSON.stringify(key)}:${stable(value[key])}`).join(',')}}`:JSON.stringify(value);
const digest=async value=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(typeof value==='string'?value:stable(value))))].map(value=>value.toString(16).padStart(2,'0')).join('');
const utf8b64=value=>{const bytes=new TextEncoder().encode(value);let binary='';for(const byte of bytes)binary+=String.fromCharCode(byte);return btoa(binary);};
const decodeContent=value=>{try{const binary=atob(String(value||'').replace(/\s/g,'')),bytes=Uint8Array.from(binary,c=>c.charCodeAt(0));return new TextDecoder().decode(bytes);}catch{return null;}};
const permittedKeys=(value,allowed)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).every(key=>allowed.has(key));
const toolForChannel=channel=>SCANNER_PORTFOLIO.tools.find(tool=>tool.channel===channel||tool.tool_id===channel.replace(/^ext-/,''));

export async function approvedConfiguration(env,github,serviceToken,Failure){
  const token=await serviceToken();if(!token)throw new Failure(503,'The approved onboarding tooling revision is unavailable.','tooling_revision_unavailable');
  const repository=await github(`repos/${env.ANALYSIS_REPOSITORY}`,token);
  if(!repository?.default_branch||repository.id!==Number(env.ANALYSIS_REPOSITORY_ID))throw new Failure(503,'The approved onboarding tooling repository is unavailable.','tooling_revision_unavailable');
  const file=await github(`repos/${repository.full_name}/contents/.github/code-analysis/projects.json?ref=${encodeURIComponent(repository.default_branch)}`,token);
  let configuration;try{configuration=JSON.parse(decodeContent(file?.content));}catch{throw new Failure(503,'The approved onboarding tooling registry is invalid.','tooling_revision_unavailable');}
  if(!validateTargetRegistry(configuration,repository))throw new Failure(503,'The approved onboarding tooling registry is invalid.','tooling_revision_unavailable');
  return configuration;
}
export async function approvedToolingSha(env,github,serviceToken,Failure){return(await approvedConfiguration(env,github,serviceToken,Failure)).tooling_sha.toLowerCase();}

export function defaultOnboardingPolicy(installation){
  const baseline=[...BASELINE_SCANNERS].filter(channel=>SUPPORTED_SCANNERS.includes(channel)&&!UNAVAILABLE_SCANNERS.has(channel)).sort(lexical);
  return{schema_version:'organization-onboarding-policy-v1',installation_id:installation.id,account:{id:installation.account.id,login:installation.account.login,type:installation.account.type},revision:0,default_enabled_channels:baseline,mandatory_scanner_channels:baseline.filter(channel=>!VENDOR_SCANNERS.has(channel)),private_repo_usage_tiers:['free_oss','copyleft'],ai_default_enabled:false,updated_at:null,updated_by:null};
}

export function validatePolicyInput(value,installation){
  const mandatory=value?.mandatory_scanner_channels;
  if(!permittedKeys(value,POLICY_FIELDS)||value.installation_id!==installation.id||!Array.isArray(value.default_enabled_channels)||!value.default_enabled_channels.length||value.default_enabled_channels.length>SUPPORTED_SCANNERS.length||new Set(value.default_enabled_channels).size!==value.default_enabled_channels.length||value.default_enabled_channels.some(channel=>!SUPPORTED_SCANNERS.includes(channel)||UNAVAILABLE_SCANNERS.has(channel))||!Array.isArray(mandatory)||mandatory.length>BASELINE_SCANNERS.size||new Set(mandatory).size!==mandatory.length||mandatory.some(channel=>!BASELINE_SCANNERS.has(channel)||UNAVAILABLE_SCANNERS.has(channel)||!value.default_enabled_channels.includes(channel))||!Array.isArray(value.private_repo_usage_tiers)||!value.private_repo_usage_tiers.length||new Set(value.private_repo_usage_tiers).size!==value.private_repo_usage_tiers.length||value.private_repo_usage_tiers.some(tier=>!USAGE_TIERS.has(tier))||typeof value.ai_default_enabled!=='boolean')return null;
  return{...defaultOnboardingPolicy(installation),default_enabled_channels:[...value.default_enabled_channels].sort(lexical),mandatory_scanner_channels:[...mandatory].sort(lexical),private_repo_usage_tiers:[...value.private_repo_usage_tiers].sort(lexical),ai_default_enabled:value.ai_default_enabled};
}

function storedPolicy(value,installation){
  const fallback=defaultOnboardingPolicy(installation);
  if(!value||value.schema_version!=='organization-onboarding-policy-v1'||value.installation_id!==installation.id)return fallback;
  return{...fallback,...value,mandatory_scanner_channels:Array.isArray(value.mandatory_scanner_channels)?[...value.mandatory_scanner_channels].sort(lexical):[]};
}

export function setupChannels(policy,profile,isPrivate){
  const capabilities=new Set(profile.capabilities||[]),allowedTiers=new Set(policy.private_repo_usage_tiers),selected=[];
  for(const channel of policy.default_enabled_channels){
    if(UNAVAILABLE_SCANNERS.has(channel))continue;
    const required=SCANNER_CAPABILITIES[channel]||[],tool=toolForChannel(channel);
    if(!BASELINE_SCANNERS.has(channel)&&required.some(capability=>!capabilities.has(capability)))continue;
    if(!policy.ai_default_enabled&&(VENDOR_SCANNERS.has(channel)||['agentic_ai','hybrid'].includes(tool?.engine_type)))continue;
    if(isPrivate&&tool&&!allowedTiers.has(tool.usage_tier))continue;
    selected.push(channel);
  }
  return [...new Set(selected)].sort(lexical);
}

async function body(request,limit,Failure){
  if(!(request.headers.get('Content-Type')||'').startsWith('application/json'))throw new Failure(415,'JSON required.','unsupported_media_type');
  try{return JSON.parse(new TextDecoder().decode(await readBody(request,limit)));}
  catch(error){if(error instanceof BodyLimitError)throw new Failure(413,error.message,'request_too_large');throw new Failure(400,'Invalid JSON.','invalid_json');}
}

export async function installations(github,token){
  const rows=[];
  for(let page=1;page<=Math.ceil(MAX_INSTALLATIONS/100)||page===1;page++){
    const value=await github(`user/installations?per_page=100&page=${page}`,token),batch=value?.installations;
    if(!Array.isArray(batch))throw new Error('installation_inventory_incomplete');
    rows.push(...batch);if(batch.length<100||rows.length>=MAX_INSTALLATIONS)break;
  }
  return{installations:rows.slice(0,MAX_INSTALLATIONS).filter(row=>Number.isSafeInteger(row?.id)&&Number.isSafeInteger(row?.account?.id)&&typeof row?.account?.login==='string'&&['Organization','User'].includes(row?.account?.type)),truncated:rows.length>MAX_INSTALLATIONS};
}

export async function installationRepositories(github,token,installationId){
  const rows=[];
  for(let page=1;page<=MAX_REPOSITORY_PAGES;page++){
    const value=await github(`user/installations/${installationId}/repositories?per_page=100&page=${page}`,token),batch=value?.repositories;
    if(!Array.isArray(batch))throw new Error('repository_inventory_incomplete');
    rows.push(...batch);if(batch.length<100)return{repositories:rows,truncated:false};
  }
  return{repositories:rows.slice(0,MAX_REPOSITORIES),truncated:true};
}

export async function installationFor(github,token,id){
  if(!Number.isSafeInteger(id)||id<=0)return null;
  return(await installations(github,token)).installations.find(value=>value.id===id)||null;
}

export async function repositoryFor(github,token,installationId,repositoryId,{admin=false}={}){
  const installation=await installationFor(github,token,installationId);
  if(!installation||!Number.isSafeInteger(repositoryId)||repositoryId<=0)return null;
  const repository=(await installationRepositories(github,token,installation.id)).repositories.find(value=>value.id===repositoryId);
  if(!repository)return null;
  const live=await github(`repositories/${repositoryId}`,token);
  if(live?.id!==repositoryId||live.full_name?.toLowerCase()!==repository.full_name?.toLowerCase()||!live.permissions?.pull||admin&&!live.permissions?.admin)return null;
  return{installation,repository:live};
}

export async function canManageInstallation(github,token,session,installation){
  if(installation.account.type==='User')return installation.account.id===session.user_id&&installation.account.login.toLowerCase()===session.login.toLowerCase();
  try{const membership=await github(`user/memberships/orgs/${encodeURIComponent(installation.account.login)}`,token);return membership?.state==='active'&&membership?.role==='admin';}catch{return false;}
}

async function readGithubJson(githubRequest,path,token,Failure,{missing=false}={}){
  const response=await githubRequest(path,token);
  if(missing&&response.status===404)return null;
  if(!response.ok)throw new Failure(response.status===401?401:response.status===403||response.status===404?403:response.status===409?409:503,'GitHub could not authorize or complete this onboarding request.',response.status===401?'github_unauthorized':response.status===403||response.status===404?'github_forbidden':'github_unavailable');
  return response.status===204?null:response.json();
}

export async function profileRepository(repository,token,github,githubGraphql,Failure,{sha,profile={mode:'portable'}}={}){
  const branch=sha?null:await github(`repos/${repository.full_name}/branches/${encodeURIComponent(repository.default_branch)}`,token),headSha=sha||branch?.commit?.sha;
  if(!SHA.test(headSha||''))throw new Failure(502,'GitHub did not resolve the repository default branch to an immutable SHA.','revision_unavailable');
  const tree=await github(`repos/${repository.full_name}/git/trees/${headSha}?recursive=1`,token);
  if(tree?.truncated||!Array.isArray(tree?.tree)||tree.tree.length>200000)throw new Failure(409,'The immutable repository inventory is incomplete or oversized.','capability_inventory_incomplete');
  const blobs=tree.tree.filter(value=>value?.type==='blob'&&typeof value.path==='string'),manifests=profileEntries(blobs,profile),manifestText={};
  if(manifests.some(entry=>!SHA.test(entry.sha||'')))throw new Failure(502,'A bounded repository manifest has no immutable blob identity.','profile_manifest_unavailable');
  const [owner,name]=repository.full_name.split('/');
  for(let offset=0;offset<manifests.length;offset+=PROFILE_BLOB_BATCH_SIZE){
    const batch=manifests.slice(offset,offset+PROFILE_BLOB_BATCH_SIZE),declarations=['$owner:String!','$name:String!'],variables={owner,name};
    const fields=batch.map((entry,index)=>{const key=`oid${index}`;declarations.push(`$${key}:GitObjectID!`);variables[key]=entry.sha;return`blob${index}:object(oid:$${key}){... on Blob{oid byteSize isBinary isTruncated text}}`;});
    const result=await githubGraphql(`query OnboardingRepositoryProfile(${declarations.join(',')}){repository(owner:$owner,name:$name){${fields.join(' ')}}}`,variables,token),profile=result?.repository;
    if(!profile)throw new Failure(502,'The bounded repository profile batch is unavailable.','profile_manifest_unavailable');
    for(const [index,entry] of batch.entries()){
      const blob=profile[`blob${index}`];
      if(blob?.oid?.toLowerCase()!==entry.sha.toLowerCase()||blob.byteSize!==Number(entry.size||0)||blob.isBinary!==false||blob.isTruncated!==false||typeof blob.text!=='string')throw new Failure(502,'The bounded repository profile returned incomplete immutable content.','profile_manifest_unavailable');
      manifestText[entry.path]=blob.text;
    }
  }
  const document=repoProfile(blobs,{profile,manifest_text:manifestText,source:{repository_id:repository.id,full_name:repository.full_name,sha:headSha.toLowerCase()}});
  return{head_sha:headSha.toLowerCase(),document,manifest_text:manifestText,blob_paths:blobs.map(row=>row.path),identity:{schema_version:'repo-profile-identity-v1',profile_schema_version:document.schema_version,digest:await digest(document),...Object.fromEntries(Object.entries(document).filter(([key])=>key!=='schema_version'))}};
}

export function publicRepository(repository){return{id:repository.id,full_name:repository.full_name,private:repository.private===true,archived:repository.archived===true,disabled:repository.disabled===true,default_branch:repository.default_branch,permissions:{pull:repository.permissions?.pull===true,push:repository.permissions?.push===true,admin:repository.permissions?.admin===true}};}

export async function onboardingApi(request,env,session,helpers){
  const {github,githubGraphql,githubRequest,githubWrite,json,Failure,seal,unseal,installationToken,onboardingStore,serviceToken}=helpers,url=new URL(request.url);
  if(!url.pathname.startsWith('/api/onboarding/'))return null;
  // The Worker is the authoritative tenant-role gate; honor its explicit denial here before any GitHub call.
  if(session.tenant_onboard_allowed===false)throw new Failure(403,'Organization onboarding requires administrator access.','role_forbidden');
  const actor=await github('user',session.token);
  if(actor?.id!==session.user_id||actor.login?.toLowerCase()!==session.login.toLowerCase())throw new Failure(401,'Sign in again; the session identity changed.','session_identity_changed');
  const installationScoped=id=>installationAllowed(session,id);

  if(request.method==='GET'&&url.pathname==='/api/onboarding/repositories'){
    const inventory=await installations(github,session.token),result=[];
    for(const installation of inventory.installations.filter(row=>installationScoped(row.id))){
      const inventory=await installationRepositories(github,session.token,installation.id),can_manage_policy=await canManageInstallation(github,session.token,session,installation);
      result.push({id:installation.id,account:{id:installation.account.id,login:installation.account.login,type:installation.account.type},repository_selection:installation.repository_selection,can_manage_policy,repository_inventory_truncated:inventory.truncated,repositories:inventory.repositories.map(publicRepository)});
    }
    return json({schema_version:'onboarding-repository-catalog-v1',checked_at:new Date().toISOString(),installation_inventory_truncated:inventory.truncated,installations:result});
  }

  if(url.pathname==='/api/onboarding/policy'&&['GET','POST'].includes(request.method)){
    const input=request.method==='POST'?await body(request,resolveLimit(env.MAX_ONBOARDING_BYTES,DEFAULT_LIMITS.onboarding),Failure):{installation_id:Number(url.searchParams.get('installation_id'))};
    if(!installationScoped(input?.installation_id))throw new Failure(403,'This installation is not bound to the active organization.','organization_installation_scope_required');
    const installation=await installationFor(github,session.token,Number(input?.installation_id));
    if(!installation)throw new Failure(403,'This GitHub App installation is not available to the signed-in user.','installation_not_authorized');
    if(request.method==='POST'&&!(await canManageInstallation(github,session.token,session,installation)))throw new Failure(403,'Organization or account administration access is required to change onboarding defaults.','organization_admin_required');
    const stored=await onboardingStore(`installation:${installation.id}`,'/policy/get',{}),current=storedPolicy((await stored.json()).policy,installation);
    if(request.method==='GET')return json({policy:current,available_default_channels:[...BASELINE_SCANNERS].filter(channel=>SUPPORTED_SCANNERS.includes(channel)&&!UNAVAILABLE_SCANNERS.has(channel)).sort(lexical)});
    const next=validatePolicyInput(input,installation);if(!next)throw new Failure(400,'The organization onboarding policy is invalid.','invalid_policy');
    next.revision=Number(current.revision||0)+1;next.updated_at=new Date().toISOString();next.updated_by={id:session.user_id,login:session.login};
    const saved=await onboardingStore(`installation:${installation.id}`,'/policy/set',{policy:next});if(!saved.ok)throw new Failure(503,'Onboarding policy storage is unavailable.','onboarding_store_unavailable');
    return json({policy:(await saved.json()).policy,available_default_channels:[...BASELINE_SCANNERS].filter(channel=>SUPPORTED_SCANNERS.includes(channel)&&!UNAVAILABLE_SCANNERS.has(channel)).sort(lexical)},201);
  }

  if(request.method==='POST'&&url.pathname==='/api/onboarding/preview'){
    const input=await body(request,resolveLimit(env.MAX_ONBOARDING_BYTES,DEFAULT_LIMITS.onboarding),Failure);
    if(!installationScoped(input?.installation_id))throw new Failure(403,'This installation is not bound to the active organization.','organization_installation_scope_required');
    if(!permittedKeys(input,PREVIEW_FIELDS)||!['off','advisory','enforcing'].includes(input.pr_diff_ratchet_mode||'off'))throw new Failure(400,'Preview accepts only bounded repository setup options.','invalid_request');
    const resolved=await repositoryFor(github,session.token,Number(input.installation_id),Number(input.repository_id),{admin:true});
    if(!resolved)throw new Failure(403,'Repository administration through this GitHub App installation is required.','repository_admin_required');
    const {installation,repository}=resolved;if(repository.archived||repository.disabled||!repository.default_branch)throw new Failure(409,'Archived, disabled, or branchless repositories cannot be onboarded.','repository_not_onboardable');
    if(repository.private===true&&input.private_repository_consent!==true)throw new Failure(400,'Explicit private-repository profiling consent is required.','private_repository_consent_required');
    const readToken=await installationToken(env,installation.id,repository.id,{contents:'read',metadata:'read'}),profile=await profileRepository(repository,readToken,github,githubGraphql,Failure);
    const stored=await onboardingStore(`installation:${installation.id}`,'/policy/get',{}),policy=storedPolicy((await stored.json()).policy,installation),channels=setupChannels(policy,profile.identity,repository.private===true);
    if(!channels.length)throw new Failure(409,'Organization defaults leave no applicable scanner channel for this repository.','onboarding_policy_empty');
    const toolingSha=await approvedToolingSha(env,github,serviceToken,Failure);
    const prDiffRatchetMode=input.pr_diff_ratchet_mode||'off',content=workflowDocument({repositoryId:repository.id,toolingSha,profileDigest:profile.identity.digest,channels,defaultBranch:repository.default_branch,prDiffRatchetMode}),path=workflowPath();
    const existing=await readGithubJson(githubRequest,`repos/${repository.full_name}/contents/${path}?ref=${encodeURIComponent(repository.default_branch)}`,readToken,Failure,{missing:true}),before=existing?decodeContent(existing.content):'';
    if(existing&&before===null)throw new Failure(502,'The existing workflow could not be decoded safely.','workflow_unavailable');
    if(existing&&!isManagedWorkflow(before))throw new Failure(409,'An unrelated workflow already uses the managed setup path; no file was changed.','workflow_conflict');
    const contentDigest=await digest(content),preview={type:'onboarding-preview',exp:Date.now()+10*60*1000,actor_id:session.user_id,installation_id:installation.id,repository_id:repository.id,repository:repository.full_name,repository_private:repository.private===true,private_repository_consent:repository.private===true?true:null,default_branch:repository.default_branch,base_sha:profile.head_sha,profile_digest:profile.identity.digest,policy_revision:Number(policy.revision||0),tooling_sha:toolingSha,workflow_path:path,workflow_digest:contentDigest,pr_diff_ratchet_mode:prDiffRatchetMode};
    return json({schema_version:'setup-pr-preview-v1',repository:publicRepository(repository),base_sha:profile.head_sha,repo_profile:profile.identity,policy,selected_channels:channels,pr_diff_ratchet_mode:prDiffRatchetMode,workflow:{path,content,digest:contentDigest,existing:!!existing,conflict:false,diff:unifiedWorkflowDiff(before,content,path)},preview_token:await seal(preview,env.SESSION_KEY)});
  }

  if(request.method==='POST'&&url.pathname==='/api/onboarding/setup-pr'){
    const input=await body(request,resolveLimit(env.MAX_ONBOARDING_BYTES,DEFAULT_LIMITS.onboarding),Failure);
    if(!permittedKeys(input,SETUP_FIELDS)||typeof input.preview_token!=='string'||input.preview_token.length>4096)throw new Failure(400,'A valid setup preview is required.','preview_required');
    let preview;try{preview=await unseal(input.preview_token,env.SESSION_KEY,'onboarding-preview');}catch{throw new Failure(409,'The setup preview expired or is invalid. Refresh it before creating a pull request.','preview_expired');}
    if(!installationScoped(input?.installation_id))throw new Failure(403,'This installation is not bound to the active organization.','organization_installation_scope_required');
    if(preview.actor_id!==session.user_id||preview.installation_id!==Number(input.installation_id)||preview.repository_id!==Number(input.repository_id))throw new Failure(400,'The setup preview does not match this user or repository.','preview_required');
    const resolved=await repositoryFor(github,session.token,preview.installation_id,preview.repository_id,{admin:true});if(!resolved)throw new Failure(403,'Repository administration through this GitHub App installation is required.','repository_admin_required');
    const {installation,repository}=resolved;if(repository.full_name!==preview.repository||repository.default_branch!==preview.default_branch||repository.private===true&&preview.private_repository_consent!==true||repository.private===false&&preview.repository_private===true)throw new Failure(409,'Repository identity, visibility, consent, or default branch changed after preview.','stale_preview');
    const readToken=await installationToken(env,installation.id,repository.id,{contents:'read',metadata:'read'}),profile=await profileRepository(repository,readToken,github,githubGraphql,Failure);
    const storedPolicyResponse=await onboardingStore(`installation:${installation.id}`,'/policy/get',{}),policy=storedPolicy((await storedPolicyResponse.json()).policy,installation),channels=setupChannels(policy,profile.identity,repository.private===true),toolingSha=await approvedToolingSha(env,github,serviceToken,Failure);
    const content=workflowDocument({repositoryId:repository.id,toolingSha,profileDigest:profile.identity.digest,channels,defaultBranch:repository.default_branch,prDiffRatchetMode:preview.pr_diff_ratchet_mode||'off'}),contentDigest=await digest(content),path=workflowPath();
    if(profile.head_sha!==preview.base_sha||profile.identity.digest!==preview.profile_digest||Number(policy.revision||0)!==preview.policy_revision||toolingSha!==preview.tooling_sha||contentDigest!==preview.workflow_digest)throw new Failure(409,'Repository, policy, profile, or tooling changed after preview. Refresh it before creating a pull request.','stale_preview');
    const current=await readGithubJson(githubRequest,`repos/${repository.full_name}/contents/${path}?ref=${encodeURIComponent(repository.default_branch)}`,readToken,Failure,{missing:true}),currentText=current?decodeContent(current.content):'';
    if(current&&currentText===null)throw new Failure(502,'The existing workflow could not be decoded safely.','workflow_unavailable');
    if(current&&!isManagedWorkflow(currentText))throw new Failure(409,'An unrelated workflow already uses the managed setup path; no file was changed.','workflow_conflict');
    if(currentText===content)return json({schema_version:'setup-pr-result-v1',status:'already_configured',repository:repository.full_name,default_branch:repository.default_branch,workflow_path:path,pull_request:null});
    const writeToken=await installationToken(env,installation.id,repository.id,{contents:'write',workflows:'write',pull_requests:'write'}),branch=setupBranch(repository.id),encodedBranch=encodeURIComponent(branch),owner=repository.owner?.login||repository.full_name.split('/')[0];
    const ref=await readGithubJson(githubRequest,`repos/${repository.full_name}/git/ref/heads/${encodedBranch}`,writeToken,Failure,{missing:true});
    const pulls=await readGithubJson(githubRequest,`repos/${repository.full_name}/pulls?state=open&head=${encodeURIComponent(owner+':'+branch)}&base=${encodeURIComponent(repository.default_branch)}&per_page=10`,writeToken,Failure);let open=Array.isArray(pulls)?pulls.find(row=>row?.head?.ref===branch&&row?.base?.ref===repository.default_branch):null;
    if(ref){
      const storedSetup=await onboardingStore(`repository:${repository.id}`,'/setup/get',{}),receipt=(await storedSetup.json()).setup;
      if(!open||receipt?.schema_version!=='setup-pr-receipt-v1'||receipt.repository_id!==repository.id||receipt.installation_id!==installation.id||receipt.branch!==branch||receipt.pull_request_number!==open.number||receipt.head_sha!==ref?.object?.sha)throw new Failure(409,'The dedicated setup branch or pull request is not the last server-recorded setup proposal. No branch was changed.','setup_branch_conflict');
    }
    const reused=Boolean(open);
    if(!ref)await githubWrite(repository.full_name,'create-ref',writeToken,{body:{ref:`refs/heads/${branch}`,sha:profile.head_sha},expected:[201]});
    const branchFile=await readGithubJson(githubRequest,`repos/${repository.full_name}/contents/${path}?ref=${encodedBranch}`,writeToken,Failure,{missing:true}),branchText=branchFile?decodeContent(branchFile.content):'';
    if(branchFile&&branchText===null)throw new Failure(502,'The setup branch workflow could not be decoded safely.','workflow_unavailable');
    if(branchFile&&!isManagedWorkflow(branchText))throw new Failure(409,'The dedicated setup branch contains an unrelated workflow. No file was changed.','workflow_conflict');
    let commitSha=ref?.object?.sha||profile.head_sha;
    if(branchText!==content){const commit=await githubWrite(repository.full_name,'write-workflow',writeToken,{body:{message:'chore: configure Code Analysis Dashboard',content:utf8b64(content),branch,...(branchFile?.sha?{sha:branchFile.sha}:{})},expected:[200,201]});commitSha=commit?.commit?.sha||commitSha;}
    if(!open)open=await githubWrite(repository.full_name,'create-pr',writeToken,{body:{title:'chore: configure Code Analysis Dashboard',head:branch,base:repository.default_branch,body:`## Code Analysis Dashboard setup\n\nAdds the credentialless repository-profile workflow generated from the server-authorized repository and organization defaults. This proposal does not admit the repository to centralized scanner execution.\n\n- Base SHA: \`${profile.head_sha}\`\n- Proposed head SHA: \`${commitSha}\`\n- Tooling SHA: \`${toolingSha}\`\n- Profile digest: \`${profile.identity.digest}\`\n- Selected baseline channels: ${channels.map(value=>`\`${value}\``).join(', ')}\n- PR diff ratchet: \`${preview.pr_diff_ratchet_mode||'off'}\` (feedback authority remains in the server-side GitHub App, never this workflow)\n- Workflow runtime permission: \`contents: read\`\n- Setup API token permissions: one-repository \`contents: write\` and \`pull_requests: write\`; the token is not available to this workflow\n- Data boundary: bounded repository tree and recognized manifests were profiled; no raw token or detected secret value is retained\n- Expected cost: GitHub-hosted runner minutes only; governed AI is ${policy.ai_default_enabled?'policy-enabled where applicable':'disabled by default'}\n\n### Verification\n\nReview the exact workflow diff and action/tooling pins. After merge, confirm the repository-profile job succeeds at the displayed immutable source SHA and retains only the bounded profile artifact.\n\n### Removal / rollback\n\nClose this PR to reject setup. After merge, remove the managed workflow through a reviewed inverse PR and revoke or restrict this GitHub App installation to disable future setup actions. No default-branch write or automatic merge is performed by the service.`},expected:[201]});
    const receipt={schema_version:'setup-pr-receipt-v1',repository_id:repository.id,repository:repository.full_name,installation_id:installation.id,default_branch:repository.default_branch,base_sha:profile.head_sha,branch,head_sha:commitSha,workflow_path:path,workflow_digest:contentDigest,profile_digest:profile.identity.digest,selected_channels:channels,pr_diff_ratchet_mode:preview.pr_diff_ratchet_mode||'off',policy_revision:Number(policy.revision||0),pull_request_number:open.number,pull_request_url:open.html_url,updated_at:new Date().toISOString(),updated_by:{id:session.user_id,login:session.login}};
    await onboardingStore(`repository:${repository.id}`,'/setup/put',{setup:receipt});
    return json({schema_version:'setup-pr-result-v1',status:reused?'updated':'created',repository:repository.full_name,default_branch:repository.default_branch,workflow_path:path,pull_request:{number:open.number,url:open.html_url,branch,head_sha:commitSha}},reused?200:201);
  }
  return null;
}
