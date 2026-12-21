import {emitDiagnostic} from './diagnostics.mjs';
import {verifyCollaborator,ViewerAccessError} from './viewer-access.mjs';
import { installationToken, reportToken } from './github-app.mjs';
import { publicReports, auditReportExport } from './reports.mjs';
import { applicationApi } from './application.mjs';
import {readBody, BodyLimitError, resolveLimit, DEFAULT_LIMITS} from './request-limits.mjs';
import {MAX_GITHUB_READ_RETRIES, sleep, retryAfterMs, secondaryRateLimit, transientReadStatus} from './github-retry.mjs';
import {AuthExchangeStore} from './auth-exchange.mjs';
import {AiGovernanceStore} from './ai-governance.mjs';
import {OnboardingStore} from './onboarding-store.mjs';
import {EXECUTION_REPOSITORY, EXECUTION_REPOSITORY_ID} from './target-registry.mjs';
import {authErrorDocument,authRoutePaths,authorizationFresh,bootstrapDocument} from './auth-routes.mjs';
import {admissionStoreKey,verifyAdmission} from './repository-admission.mjs';
import {installationRepositories,installations,repositoryFor} from './onboarding-api.mjs';
import {publishPrRatchetFeedback} from './pr-ratchet-feedback.mjs';
import {EnterpriseTenancyStore,isPlatformAdmin} from './enterprise-tenancy.mjs';
import {ADMISSION_SCOPED_ROUTES,allowsRole,installationAllowed} from './authorization-policy.mjs';
// Credential boundary: this Worker calls GitHub APIs only; it never runs source code.
const encoder = new TextEncoder();
const b64 = bytes => btoa(String.fromCharCode(...bytes)).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');
const bytes = value => Uint8Array.from(atob(value.replaceAll('-', '+').replaceAll('_', '/')), c => c.charCodeAt(0));
const random = () => b64(crypto.getRandomValues(new Uint8Array(32)));
const digest = async value => b64(new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(value))));
const authorizationChecks=new Map();
const projectRegisters=new Map();
export const PROJECT_REGISTER_CACHE_MS=15_000;
const projectRegisterKey=(session,row,organizationId='')=>`${session.handle}:${organizationId}:${row.authorization?.repository_id||0}:${row.authorization?.verified_at||0}`;
function clearProjectRegisters(handle){for(const key of projectRegisters.keys())if(key.startsWith(handle+':'))projectRegisters.delete(key);}
export async function seal(value, secret) {
  const key = await crypto.subtle.importKey('raw', bytes(secret), 'AES-GCM', false, ['encrypt']);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  return `${b64(iv)}.${b64(new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, encoder.encode(JSON.stringify(value)))))}`;
}
export async function unseal(value, secret, type) {
  try {
    const [iv, data] = value.split('.');
    const key = await crypto.subtle.importKey('raw', bytes(secret), 'AES-GCM', false, ['decrypt']);
    const decoded = JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: bytes(iv) }, key, bytes(data))));
    if (decoded.type !== type || decoded.exp <= Date.now()) throw new Error();
    return decoded;
  } catch { throw new Failure(401, 'Sign in again; the session is invalid or expired.', 'session_invalid'); }
}
class Failure extends Error { constructor(status, message, code, retryAfter) { super(message); this.status = status; if (code) this.code = code; if(retryAfter)this.retryAfter=retryAfter; } }
const cookie = (value, age) => `__Host-analysis-oauth=${value}; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=${age}`;
function settings(env) {
  if (env.APPLICATION_MODE !== 'repositories' || !/^[\w.-]+\/[\w.-]+$/.test(env.ANALYSIS_REPOSITORY || '')) throw new Failure(503, 'Configured repository service is unavailable.', 'launcher_misconfigured');
  const dashboardBase = new URL(env.DASHBOARD_BASE_PATH || '/', `${env.DASHBOARD_ORIGIN}/`);
  if (new URL(env.DASHBOARD_ORIGIN).origin !== env.DASHBOARD_ORIGIN || !env.DASHBOARD_ORIGIN.startsWith('https://') || dashboardBase.origin !== env.DASHBOARD_ORIGIN || !dashboardBase.pathname.endsWith('/') || dashboardBase.search || dashboardBase.hash || !env.GITHUB_CLIENT_ID || !env.GITHUB_CLIENT_SECRET || !env.SESSION_KEY) throw new Failure(503, 'Launcher authentication is not configured.', 'launcher_misconfigured');
}
async function githubRequest(path, token, init = {}) {
  const read = !init.method || init.method.toUpperCase() === 'GET';
  if (!read) throw new Failure(405, 'GitHub repository writes are disabled for this service.', 'github_write_disabled');
  let response, secondary=false;
  for (let attempt = 0; ; attempt++) {
    try { response = await fetch(`https://api.github.com/${path}`, { ...init, signal:init.signal||AbortSignal.timeout(4000), headers: {
      Accept: 'application/vnd.github+json', 'Content-Type': 'application/json', 'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'code-analysis-launcher', Authorization: `Bearer ${token}`, ...init.headers,
    } }); } catch { throw new Failure(503,'GitHub did not respond before the authorization timeout.','github_unavailable'); }
    secondary = await secondaryRateLimit(response);
    if (!read || attempt >= MAX_GITHUB_READ_RETRIES || (!transientReadStatus(response.status) && !secondary)) break;
    await sleep(retryAfterMs(response));
  }
  return response;
}
async function github(path, token, init = {}) {
  const response=await githubRequest(path,token,init),secondary=await secondaryRateLimit(response);
  if (!response.ok) throw new Failure(response.status === 401 ? 401 : response.status === 404 ? 403 : response.status === 429 || secondary ? 429 : 503,
    'GitHub could not authorize or complete this request. Check App installation, repository access, and API limits.',
    response.status === 401 ? 'github_unauthorized' : response.status === 404 ? 'github_forbidden' : response.status === 429 || secondary ? 'github_rate_limited' : 'github_unavailable');
  return response.status === 204 ? null : response.json();
}
export const GITHUB_SETUP_WRITE_TIMEOUT_MS=20_000;
export async function githubWrite(repository,operation,token,{body,expected=[]}={}){
  const match=/^([A-Za-z0-9_.-]+)\/([A-Za-z0-9_.-]+)$/.exec(repository||''),routes={
    'create-ref':{method:'POST',suffix:'git/refs'},
    'write-workflow':{method:'PUT',suffix:'contents/.github/workflows/code-analysis-dashboard.yml'},
    'create-pr':{method:'POST',suffix:'pulls'},
  },route=Object.hasOwn(routes,operation)?routes[operation]:null;
  if(!match||!route||!expected.every(status=>Number.isSafeInteger(status)))throw new Failure(405,'This GitHub write is outside the setup pull-request boundary.','github_write_disabled');
  const target=new URL('https://api.github.com/');
  target.pathname=`repos/${encodeURIComponent(match[1])}/${encodeURIComponent(match[2])}/${route.suffix}`;
  let response;try{response=await fetch(target,{method:route.method,signal:AbortSignal.timeout(GITHUB_SETUP_WRITE_TIMEOUT_MS),headers:{Accept:'application/vnd.github+json','Content-Type':'application/json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'code-analysis-onboarding',Authorization:`Bearer ${token}`},body:JSON.stringify(body)});}catch{throw new Failure(503,'GitHub did not complete the bounded setup pull-request operation before the write timeout. No successful write was confirmed.','github_write_unavailable');}
  if(!expected.includes(response.status))throw new Failure(response.status===401?401:response.status===403||response.status===404?403:response.status===409||response.status===422?409:503,'GitHub rejected the bounded setup pull-request operation.',response.status===401?'github_unauthorized':response.status===403||response.status===404?'github_forbidden':response.status===409||response.status===422?'setup_conflict':'github_write_unavailable');
  if(response.status===204)return null;
  try{return await response.json();}catch{throw new Failure(502,'GitHub returned an invalid response for the bounded setup pull-request operation. No successful write was confirmed.','github_write_unavailable');}
}

async function gzipBase64(value){
 const input=new Blob([JSON.stringify(value)]).stream().pipeThrough(new CompressionStream('gzip')),chunks=[];for await(const chunk of input)chunks.push(chunk);
 const size=chunks.reduce((sum,chunk)=>sum+chunk.byteLength,0),joined=new Uint8Array(size);let offset=0;for(const chunk of chunks){joined.set(chunk,offset);offset+=chunk.byteLength;}let binary='';for(let index=0;index<joined.length;index+=32768)binary+=String.fromCharCode(...joined.subarray(index,index+32768));return btoa(binary);
}

async function githubFeedbackApi(path,token,{method='GET',body,accept='application/vnd.github+json'}={}){
 const routes=[
  ['GET',/^repos\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/pulls\/[1-9][0-9]*$/],
  ['GET',/^repos\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/issues\/[1-9][0-9]*\/comments\?per_page=100$/],
  ['GET',/^repos\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/commits\/[a-f0-9]{40}\/check-runs\?check_name=[^&]{1,200}&per_page=100$/],
  ['POST',/^repos\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/issues\/[1-9][0-9]*\/comments$/],
  ['PATCH',/^repos\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/issues\/comments\/[1-9][0-9]*$/],
  ['POST',/^repos\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/check-runs$/],
  ['PATCH',/^repos\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/check-runs\/[1-9][0-9]*$/],
  ['POST',/^repos\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/code-scanning\/sarifs$/],
 ];
 if(!routes.some(([allowed,pattern])=>allowed===method&&pattern.test(path)))throw new Failure(405,'This GitHub write is outside the PR ratchet feedback boundary.','github_write_disabled');
 const [rawPath,rawQuery='']=path.split('?'),segments=rawPath.split('/');
 if(segments.some(segment=>!segment||segment==='.'||segment==='..'))throw new Failure(405,'This GitHub write is outside the PR ratchet feedback boundary.','github_write_disabled');
 const endpoint=new URL(`https://api.github.com/${segments.map(segment=>encodeURIComponent(segment)).join('/')}`),query=new URLSearchParams(rawQuery),safeQuery=new URLSearchParams();
 for(const [name,value] of query){if(name==='per_page'&&value==='100')safeQuery.set(name,value);else if(name==='check_name'&&value.length>0&&value.length<=200)safeQuery.set(name,value);else throw new Failure(405,'This GitHub write is outside the PR ratchet feedback boundary.','github_write_disabled');}
 endpoint.search=safeQuery.toString();
 if(endpoint.origin!=='https://api.github.com')throw new Failure(405,'This GitHub write is outside the PR ratchet feedback boundary.','github_write_disabled');
 const payload=path.endsWith('/code-scanning/sarifs')?{...body,sarif:await gzipBase64(body.sarif)}:body;
 let response;try{response=await fetch(endpoint,{method,signal:AbortSignal.timeout(20_000),headers:{Accept:accept,'Content-Type':'application/json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'code-analysis-pr-ratchet',Authorization:`Bearer ${token}`},...(method==='GET'?{}:{body:JSON.stringify(payload)})});}catch{throw new Failure(503,'GitHub did not complete the bounded PR feedback operation.','github_write_unavailable');}
 if(!response.ok)throw new Failure([401,403,404].includes(response.status)?403:response.status===409||response.status===422?409:503,'GitHub rejected the bounded PR feedback operation.',[401,403,404].includes(response.status)?'github_forbidden':response.status===409||response.status===422?'feedback_conflict':'github_write_unavailable');
 return response.status===204?null:response.json();
}
export async function githubGraphql(query, variables, token) {
  if (typeof query !== 'string' || query.length > 20000 || !/^\s*query\b/.test(query)
      || !variables || typeof variables !== 'object' || Array.isArray(variables)
      || JSON.stringify(variables).length > 20000) {
    throw new Failure(400, 'Invalid bounded GitHub GraphQL query.', 'invalid_request');
  }
  let response;
  try {
    response = await fetch('https://api.github.com/graphql', {
      method: 'POST', signal: AbortSignal.timeout(8000),
      headers: {Accept:'application/vnd.github+json','Content-Type':'application/json','User-Agent':'code-analysis-launcher',Authorization:`Bearer ${token}`},
      body: JSON.stringify({query,variables}),
    });
  } catch { throw new Failure(503,'GitHub did not respond before the profiling timeout.','github_unavailable'); }
  const secondary = await secondaryRateLimit(response);
  if (!response.ok) throw new Failure(response.status===401?401:response.status===429||secondary?429:503,
    'GitHub could not authorize or complete the repository profile query.',
    response.status===401?'github_unauthorized':response.status===429||secondary?'github_rate_limited':'github_unavailable');
  const payload=await response.json();
  if (!payload || !payload.data || (Array.isArray(payload.errors) && payload.errors.length)) {
    throw new Failure(503,'GitHub returned an incomplete repository profile query.','github_unavailable');
  }
  return payload.data;
}
async function access(env, token, permission = 'pull') {
  const repo = await github(`repos/${env.ANALYSIS_REPOSITORY}`, token);
  if (env.APPLICATION_MODE === 'repositories' && (repo.id !== Number(env.ANALYSIS_REPOSITORY_ID || EXECUTION_REPOSITORY_ID) || repo.full_name?.toLowerCase() !== EXECUTION_REPOSITORY.toLowerCase())) throw new Failure(409, 'Configured execution repository identity mismatch.', 'repository_identity');
  if (!repo.permissions?.[permission]) throw new Failure(403, permission === 'push' ? 'Write access to the configured analysis repository is required.' : 'Read access to the configured analysis repository is required.', permission === 'push' ? 'repository_write_required' : 'repository_read_required');
  return repo;
}
async function pages(path, token) {
  const all = [];
  for (let page = 1; page <= 20; page++) {
    const rows = await github(`${path}${path.includes('?') ? '&' : '?'}per_page=100&page=${page}`, token);
    if (!Array.isArray(rows)) throw new Failure(502, 'GitHub returned an incomplete target inventory.', 'inventory_incomplete');
    all.push(...rows);
    if (rows.length < 100) return all;
  }
  throw new Failure(422, 'Target inventory exceeds the launcher pagination limit. Use GitHub Actions to launch this repository.', 'pagination_limit');
}
const restricted = env => env.APPLICATION_MODE === 'repositories' || env.DASHBOARD_ACCESS === 'collaborators';
const privateReports = env => env.REPORT_ACCESS !== 'public';
const workerApiAuthorized=(request,env)=>{const authorization=request.headers.get('Authorization');return Boolean(env.WORKER_API_TOKEN)&&authorization===`Bearer ${env.WORKER_API_TOKEN}`||Boolean(env.WORKER_API_TOKEN_NEXT)&&authorization===`Bearer ${env.WORKER_API_TOKEN_NEXT}`;};
const reportPath = path => path.startsWith('/api/public/') && path !== '/api/public/config';
const protectedReportResponse = async (request, env, options) => {
  const response = await publicReports(request, env, options);
  if (!response || !privateReports(env)) return response;
  const headers = new Headers(response.headers);
  headers.set('Cache-Control', 'private, no-store');
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
};
async function viewer(env, token, {dashboard = restricted(env), reports = false, expectedLogin,etag} = {}) {
  const needsAccess = dashboard || reports;
  // Established sessions already carry the GitHub login captured during OAuth.
  // Recheck both the token identity and current collaborator membership, but do
  // those independent network calls together instead of serially.
  let user,collaborator;
  try{[user, collaborator] = await Promise.all([github('user', token),needsAccess && expectedLogin ? verifyCollaborator(env, expectedLogin,undefined,etag) : Promise.resolve(undefined)]);}
  catch(error){if(error instanceof ViewerAccessError)throw new Failure(error.status,error.message,error.code);throw error;}
  if (expectedLogin && user.login?.toLowerCase() !== expectedLogin.toLowerCase()) throw new Failure(401, 'Sign in again; the session identity changed.', 'session_invalid');
  if(!expectedLogin&&needsAccess)collaborator=await verifyCollaborator(env,user.login);
  if (needsAccess && !collaborator?.authorized) throw new Failure(403, 'This GitHub account is not authorized to view these reports.', 'viewer_not_authorized');
  return{...user,collaborator_etag:collaborator?.etag};
}
const json = (value, status = 200, extra = {}) => new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json', ...extra } });
const dashboardLocation = (env, fragment) => {
  const url = new URL(env.DASHBOARD_BASE_PATH || '/', `${env.DASHBOARD_ORIGIN}/`);
  url.hash = fragment;
  return url.toString();
};
const authRedirect = (env, status) => new Response(null, { status: 302, headers: { Location: dashboardLocation(env, `analysis_auth_error=${encodeURIComponent(status)}`), 'Cache-Control': 'no-store', 'Set-Cookie': cookie('', 0) } });
async function controlRequest(env, key, path, body) {
  if (!env.AUTH_EXCHANGES) throw new Failure(503, 'Sign-in exchange storage is unavailable.', 'exchange_store_unavailable');
  const stub = env.AUTH_EXCHANGES.get(env.AUTH_EXCHANGES.idFromName(key));
  return stub.fetch(new Request(`https://control${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }));
}
async function aiGovernanceRequest(env, tenantId, path, body) {
  if (!env.AI_GOVERNANCE) throw new Failure(503, 'AI governance storage is unavailable.', 'ai_governance_unavailable');
  const stub = env.AI_GOVERNANCE.get(env.AI_GOVERNANCE.idFromName(`tenant:${tenantId}`));
  return stub.fetch(new Request(`https://ai-governance${path}`, {method:'POST',
    headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)}));
}
async function onboardingStoreRequest(env,key,path,body){
 if(!env.ONBOARDING_STORE)throw new Failure(503,'Onboarding policy storage is unavailable.','onboarding_store_unavailable');
 const stub=env.ONBOARDING_STORE.get(env.ONBOARDING_STORE.idFromName(key));
 return stub.fetch(new Request(`https://onboarding${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}));
}
// A Worker request may make at most 50 subrequests. A stale session spends up to about nine before this function runs (session,
// tenant context, index list, and re-authorization), and a GitHub retry costs one more, so the listing budget leaves that headroom. One request lists the caller's installations, each distinct installation
// costs one to three inventory pages, and each repository costs one live read plus one admission read, so the list is bounded
// by a subrequest budget and says when it was truncated instead of silently dropping entries.
const MAX_ORGANIZATION_PROJECTS=100,ORGANIZATION_PROJECT_SUBREQUESTS=36;
async function organizationProjects(env,session,organizationId){
  const listed=await enterpriseRequest(env,'/admission-index/list',{organization_id:organizationId});
  if(!listed.ok)throw new Failure(503,'Organization projects are unavailable.','organization_projects_unavailable');
  const candidates=((await listed.json().catch(()=>({}))).entries||[]).filter(entry=>installationAllowed(session,entry.installation_id)).slice(0,MAX_ORGANIZATION_PROJECTS);
  let budget=ORGANIZATION_PROJECT_SUBREQUESTS,truncated=false;const inventories=new Map(),selected=[];
  if(candidates.length){
    let accessible;budget-=1;try{accessible=(await installations(github,session.token)).installations;}catch{throw new Failure(503,'Organization projects are unavailable.','organization_projects_unavailable');}
    for(const entry of candidates){
      if(!inventories.has(entry.installation_id)){
        if(!accessible.some(value=>value.id===entry.installation_id)){inventories.set(entry.installation_id,null);}
        else if(budget<5){truncated=true;continue;}
        else{try{const value=await installationRepositories(github,session.token,entry.installation_id);budget-=3;inventories.set(entry.installation_id,new Map(value.repositories.map(repository=>[repository.id,repository])));}catch{budget-=3;inventories.set(entry.installation_id,null);}}
      }
      if(!inventories.get(entry.installation_id)?.has(entry.repository_id))continue;
      if(budget<2){truncated=true;continue;}
      budget-=2;selected.push(entry);
    }
  }
  const projects=[];let failed=false;
  for(let index=0;index<selected.length;index+=8)projects.push(...await Promise.all(selected.slice(index,index+8).map(async entry=>{
    try{
      const known=inventories.get(entry.installation_id).get(entry.repository_id),live=await github(`repositories/${entry.repository_id}`,session.token);
      if(live?.id!==entry.repository_id||live.full_name?.toLowerCase()!==known.full_name?.toLowerCase()||!live.permissions?.pull)return null;
      const stored=await onboardingStoreRequest(env,admissionStoreKey(entry.installation_id,entry.repository_id),'/admission/get',{}),admission=(await stored.json()).admission;
      if(!admission||!(await verifyAdmission(admission))||admission.repository_id!==live.id||admission.repository!==live.full_name)return null;
      return{id:String(live.id),repository:live.full_name,installation_id:entry.installation_id,admission_status:admission.status,updated_at:entry.updated_at};
    }catch{failed=true;return null;}
  })));
  if(failed)truncated=true;
  return{schema_version:'organization-projects-v1',organization_id:organizationId,truncated,projects:projects.filter(Boolean)};
}
async function enterpriseRequest(env,path,body){
 if(!env.ENTERPRISE_TENANCY)throw new Failure(503,'Tenant control-plane storage is unavailable.','enterprise_store_unavailable');
 const stub=env.ENTERPRISE_TENANCY.get(env.ENTERPRISE_TENANCY.idFromName('enterprise-control'));
 return stub.fetch(new Request(`https://enterprise${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}));
}
const helpersFor=env=>({github,githubGraphql,githubRequest,githubWrite,json,Failure,seal,unseal,pages,installationToken:(...args)=>installationToken(...args),onboardingStore:(key,path,body)=>onboardingStoreRequest(env,key,path,body),serviceToken:()=>reportToken(env,env.ANALYSIS_REPOSITORY,{contents:'read',actions:'read'}),wakeCoordinator:(requestId,sourceSha,scanSlot,toolingSha)=>wakeCoordinator(env,requestId,sourceSha,scanSlot,toolingSha),queue:async(path,body)=>controlRequest(env,'control-plane',path,body),aiGovernance:(tenantId,path,body)=>aiGovernanceRequest(env,tenantId,path,body)});
export const legacyInstallationIds=env=>env.LEGACY_GITHUB_INSTALLATION_IDS?[...new Set(String(env.LEGACY_GITHUB_INSTALLATION_IDS).split(',').map(value=>value.trim()).filter(value=>/^[1-9][0-9]{0,15}$/.test(value)).map(Number).filter(Number.isSafeInteger))]:[];
const enterpriseContext=async(env,session,legacyAuthorized=false,legacyLaunchAuthorized=false,legacyAdminAuthorized=false)=>{
 const response=await enterpriseRequest(env,'/context',{user_id:session.user_id,login:session.login,session_handle:session.handle,is_platform_admin:isPlatformAdmin(env,session.user_id),legacy_authorized:legacyAuthorized,legacy_launch_authorized:legacyLaunchAuthorized,legacy_admin_authorized:legacyAdminAuthorized,legacy_installation_ids:legacyInstallationIds(env)});
 if(!response.ok)throw new Failure(503,'Tenant authorization could not be verified.','enterprise_store_unavailable');
 return response.json();
};
async function authorizeSessionUncached(env,session,row){
 let user,repository;try{if(!isPlatformAdmin(env,session.user_id)){user=await viewer(env,session.token,{dashboard:restricted(env),reports:privateReports(env),expectedLogin:session.login,etag:row.authorization?.etag});if(user.id!==session.user_id||user.login?.toLowerCase()!==session.login.toLowerCase())throw new Failure(401,'Sign in again; the session identity changed.','session_identity_changed');repository=await access(env,session.token,'pull');}else{user=await github('user',session.token);if(user.id!==session.user_id||user.login?.toLowerCase()!==session.login.toLowerCase())throw new Failure(401,'Sign in again; the session identity changed.','session_identity_changed');repository={id:0,permissions:{pull:false,push:false,admin:false}};}}catch(error){
   if(error instanceof Failure&&error.code==='viewer_not_authorized'){
     user=await github('user',session.token);const installed=await github('user/installations?per_page=1&page=1',session.token);
     if(!Array.isArray(installed?.installations)||!installed.installations.length){await controlRequest(env,'control-plane','/session/delete',{handle:session.handle});throw error;}
     if(user.id!==session.user_id||user.login?.toLowerCase()!==session.login.toLowerCase()){await controlRequest(env,'control-plane','/session/delete',{handle:session.handle});throw new Failure(401,'Sign in again; the session identity changed.','session_identity_changed');}
     const role='onboarding',capabilities={read:false,write:false,admin:false,onboard:true},verified_at=Date.now();
     const cached=await controlRequest(env,'control-plane','/session/authorize',{handle:session.handle,user_id:user.id,login:user.login,repository_id:0,role,capabilities,verified_at,etag:null});
     if(!cached.ok)throw new Failure(503,'Workspace authorization could not be retained.','exchange_store_unavailable');
     return{...row,authorization:{user_id:user.id,login:user.login,repository_id:0,role,capabilities,verified_at,etag:null}};
   }
   if(error instanceof Failure&&error.code==='session_identity_changed')await controlRequest(env,'control-plane','/session/delete',{handle:session.handle});throw error;
 }
 if(user.id!==session.user_id)throw new Failure(401,'Sign in again; the session identity changed.','session_identity_changed');
 const platformAdmin=isPlatformAdmin(env,user.id),role=platformAdmin?'onboarding':repository.permissions?.admin?'admin':repository.permissions?.push?'write':'read',capabilities=platformAdmin?{read:false,write:false,admin:false,onboard:true}:{read:true,write:!!repository.permissions?.push,admin:!!repository.permissions?.admin},verified_at=Date.now();
 const cached=await controlRequest(env,'control-plane','/session/authorize',{handle:session.handle,user_id:user.id,login:user.login,repository_id:repository.id,role,capabilities,verified_at,etag:user.collaborator_etag||row.authorization?.etag});
 if(!cached.ok)throw new Failure(503,'Workspace authorization could not be retained.','exchange_store_unavailable');
 return{...row,authorization:{user_id:user.id,login:user.login,repository_id:repository.id,role,capabilities,verified_at,etag:user.collaborator_etag||row.authorization?.etag||null}};
}
async function authorizeSession(env,session,row){const key=session.handle;if(authorizationChecks.has(key))return authorizationChecks.get(key);const task=authorizeSessionUncached(env,session,row).finally(()=>authorizationChecks.delete(key));authorizationChecks.set(key,task);return task;}
async function bootstrapSession(env,session,row){
 const repositoryId=Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID),authorized=authorizationFresh(row,repositoryId)?row:await authorizeSession(env,session,row),helpers=helpersFor(env);let registry;
 const organization=await enterpriseContext(env,session,authorized.authorization.capabilities.read,authorized.authorization.capabilities.write,authorized.authorization.capabilities.admin);
 session.organization_id=organization.active_organization_id;session.organization_is_seed=organization.active_organization_id==='org-code-analysis-dashboard';session.github_installation_ids=organization.active_organization?.github_installation_ids||[];
 const cacheKey=projectRegisterKey(session,authorized,organization.active_organization_id),cached=projectRegisters.get(cacheKey);
 const platformProjectOrg=organization.active_organization_id==='org-code-analysis-dashboard';
 if(!platformProjectOrg)registry={schema_version:'project-register-v1',checked_at:new Date().toISOString(),refresh_after_seconds:90,summary:{projects:0,preparing:0,analyzing:0,needs_attention:0},execution_repository:{id:Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID),full_name:env.ANALYSIS_REPOSITORY},can_launch:false,can_configure:false,capabilities:{launch:false,configure:false},projects:[]};
 else if(cached&&cached.until>Date.now()&&organization.active_organization_id)registry=cached.value;
 else if(authorized.authorization.capabilities.read&&organization.active_organization_id){const registryResponse=await applicationApi(new Request('https://worker/api/projects',{headers:{Authorization:`Bearer ${session.handle}`}}),env,{...session,capabilities:authorized.authorization.capabilities,tenant_launch_allowed:allowsRole(organization.is_platform_admin?'platform_admin':organization.role,'launch')},helpers);if(!registryResponse?.ok)throw new Failure(registryResponse?.status||503,'Configured projects could not be loaded.','target_registry_unavailable');registry=await registryResponse.json();projectRegisters.set(cacheKey,{value:registry,until:Date.now()+PROJECT_REGISTER_CACHE_MS});if(projectRegisters.size>64)projectRegisters.delete(projectRegisters.keys().next().value);}
 else registry={schema_version:'project-register-v1',checked_at:new Date().toISOString(),refresh_after_seconds:90,summary:{projects:0,preparing:0,analyzing:0,needs_attention:0},execution_repository:{id:Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID),full_name:env.ANALYSIS_REPOSITORY},can_launch:false,can_configure:false,capabilities:{launch:false,configure:false},projects:[]};
 if(registry&&!organization.is_platform_admin&&platformProjectOrg&&authorized.authorization.capabilities.read){const launchAllowed=allowsRole(organization.role,'launch');registry={...registry,can_launch:launchAllowed,capabilities:{...registry.capabilities,launch:launchAllowed}};}
 return bootstrapDocument(session.handle,{...authorized,authorization:{...authorized.authorization,role:authorized.authorization.role}}, {id:Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID),full_name:env.ANALYSIS_REPOSITORY},registry,{is_platform_admin:organization.is_platform_admin,organizations:organization.organizations,active_organization_id:organization.active_organization_id,active_organization:organization.active_organization,organization_role:organization.role});
}
export function coordinatorDispatchRequest(requestId,sourceSha,scanSlot,toolingSha){
  if(!/^[0-9a-f]{40}$/.test(toolingSha||''))throw new Failure(503,'The approved immutable tooling revision is unavailable.','tooling_revision_unavailable');
  // The coordinator owns the trusted configuration snapshot and therefore runs
  // from the protected default branch. Its claim gate independently hashes that
  // revision's executable surface against the promoted workflow definition,
  // while scanner/source/publisher checkouts remain pinned to toolingSha.
  return{ref:'main',inputs:{request_id:requestId,source_sha:sourceSha,scan_slot:scanSlot}};
}
async function wakeCoordinator(env,requestId,sourceSha,scanSlot,toolingSha){
  const token=await reportToken(env,env.ANALYSIS_REPOSITORY,{actions:'write'});
  if(!token)throw new Failure(503,'The analysis service could not start processing yet.','service_installation_unavailable');
  const response=await fetch(`https://api.github.com/repos/${env.ANALYSIS_REPOSITORY}/actions/workflows/code-analysis-coordinator.yml/dispatches`,{method:'POST',headers:{Accept:'application/vnd.github+json','Content-Type':'application/json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'code-analysis-launcher',Authorization:`Bearer ${token}`},body:JSON.stringify(coordinatorDispatchRequest(requestId,sourceSha,scanSlot,toolingSha))});
  if(response.status!==204)throw new Failure(503,'The analysis service could not start processing yet.','coordinator_wake_failed');
}
async function route(request, env, executionContext) {
  const url = new URL(request.url);

  if(url.pathname==='/api/internal/rotation-probe'){
    if(!workerApiAuthorized(request,env))throw new Failure(401,'Unauthorized rotation probe.','unauthorized');
    if(request.method!=='GET')throw new Failure(405,'Method not allowed.','method_not_allowed');
    return new Response(null,{status:204});
  }

  if(url.pathname==='/api/internal/pr-ratchet-feedback'){
    if(!workerApiAuthorized(request,env))throw new Failure(401,'Unauthorized PR feedback access.','unauthorized');
    if(request.method!=='POST')throw new Failure(405,'Method not allowed.','method_not_allowed');
    if(!(request.headers.get('Content-Type')||'').startsWith('application/json'))throw new Failure(415,'JSON required.','unsupported_media_type');
    let body;try{body=JSON.parse(new TextDecoder().decode(await readBody(request,1024*1024)));}catch(error){if(error instanceof BodyLimitError)throw new Failure(413,'PR feedback request is too large.','request_too_large');throw new Failure(400,'Invalid PR feedback request.','invalid_request');}
    const authorizeScope=async input=>{
      const permissions={contents:'read',metadata:'read',pull_requests:'read',issues:'write',checks:'write',security_events:'write'};
      if(input.admission){
        if(!(await verifyAdmission(input.admission,{active:true}))||input.admission.repository!==input.repository||input.admission.repository_id!==input.repository_id)throw new Failure(403,'PR feedback repository admission is invalid.','repository_not_authorized');
        const stored=await onboardingStoreRequest(env,admissionStoreKey(input.admission.installation_id,input.admission.repository_id),'/admission/get',{}),current=(await stored.json()).admission;
        if(!(await verifyAdmission(current,{active:true}))||current.digest!==input.admission.digest)throw new Failure(409,'Repository admission was revoked.','repository_revoked');
        return{token:await installationToken(env,current.installation_id,current.repository_id,permissions)};
      }
      if(input.repository!==env.ANALYSIS_REPOSITORY||input.repository_id!==Number(env.ANALYSIS_REPOSITORY_ID))throw new Failure(403,'Static repository feedback is restricted to the execution repository.','repository_not_authorized');
      return{token:await reportToken(env,input.repository,permissions)};
    };
    try{return json(await publishPrRatchetFeedback(body,{authorizeScope,githubApi:githubFeedbackApi,dashboardUrl:new URL(env.DASHBOARD_BASE_PATH||'/',env.DASHBOARD_ORIGIN).toString()}));}
    catch(error){if(error instanceof Failure)throw error;if(error instanceof TypeError)throw new Failure(400,error.message,'invalid_request');if(error.message==='fork_pull_request_feedback_denied')throw new Failure(403,'Untrusted fork pull requests cannot receive repository feedback.','fork_feedback_denied');if(error.message==='stale_pull_request_identity')throw new Failure(409,'Pull request identity changed before feedback publication.','stale_pr_identity');throw new Failure(503,'PR feedback could not be published.','feedback_unavailable');}
  }

  if(url.pathname.startsWith('/api/internal/ai-vault/') || url.pathname.startsWith('/api/internal/ai-budget/') || url.pathname==='/api/internal/ai-pilot/invoke'){
    if(!workerApiAuthorized(request,env))throw new Failure(401,'Unauthorized AI governance access.','unauthorized');
    if(request.method!=='POST')throw new Failure(405,'Method not allowed.','method_not_allowed');
    if(!(request.headers.get('Content-Type')||'').startsWith('application/json'))throw new Failure(415,'JSON required.','unsupported_media_type');
    let body;
    const pilot=url.pathname==='/api/internal/ai-pilot/invoke';
    try{body=JSON.parse(new TextDecoder().decode(await readBody(request,pilot?96*1024:16384)));}
    catch(error){if(error instanceof BodyLimitError)throw new Failure(413,'AI governance request is too large.','request_too_large');throw new Failure(400,'Invalid AI governance request.','invalid_request');}
    if(typeof body?.tenant_id!=='string'||body.tenant_id.length<1||body.tenant_id.length>128)throw new Failure(400,'A bounded tenant identity is required.','invalid_request');
    if(pilot)return aiGovernanceRequest(env,body.tenant_id,'/pilot/invoke',body);
    const vault=url.pathname.startsWith('/api/internal/ai-vault/');
    const action=url.pathname.slice((vault?'/api/internal/ai-vault/':'/api/internal/ai-budget/').length);
    const allowed=vault?['set','rotate','revoke','status']:['reserve','settle','release','ledger'];
    if(!allowed.includes(action))throw new Failure(404,'Not found.','not_found');
    return aiGovernanceRequest(env,body.tenant_id,`/${vault?'vault':'budget'}/${action}`,body);
  }
  
  if (url.pathname.startsWith('/api/state/') || url.pathname.startsWith('/api/report/')) {
    if (!workerApiAuthorized(request,env)) {
      throw new Failure(401, 'Unauthorized state access.', 'unauthorized');
    }
    // Keep the complete suffix so repository-qualified keys cannot collide.
    const prefix = url.pathname.startsWith('/api/state/') ? '/api/state/' : '/api/report/';
    const id = url.pathname.slice(prefix.length);
    const qualified=/^repositories\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_./-]+$/;
    const scanReport=/^repositories\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/(?:analysis-state-[1-9][0-9]*\.json|analysis-scans\/(?:[1-9][0-9]*\/index\.json|[a-f0-9]{64}\/(?:manifest\.json|analysis-[a-f0-9]{64}\.json\.gz|audit-[a-f0-9]{64}\.zip)))$/;
    if (!qualified.test(id) || id.includes('..') || (url.pathname.startsWith('/api/report/') && !scanReport.test(id))) throw new Failure(400, 'A repository-qualified canonical storage key is required.', 'invalid_request');
    
    if (url.pathname.startsWith('/api/state/')) {
      if (!env.ANALYSIS_STATE) throw new Failure(500, 'KV binding not configured.', 'storage_not_configured');
      if (request.method === 'GET') {
        const val = await env.ANALYSIS_STATE.get(id);
        return new Response(val || '{}', { headers: { 'Content-Type': 'application/json' } });
      } else if (request.method === 'POST') {
        // Guardrail: bound state writes to the KV value cap.
        const data = await readBody(request, resolveLimit(env.MAX_STATE_BYTES, DEFAULT_LIMITS.stateWrite));
        await env.ANALYSIS_STATE.put(id, new TextDecoder().decode(data));
        return new Response('OK');
      }
    }
    
    if (url.pathname.startsWith('/api/report/')) {
      if (!env.ANALYSIS_REPORTS) throw new Failure(500, 'R2 binding not configured.', 'storage_not_configured');
      if (request.method === 'GET') {
        const obj = await env.ANALYSIS_REPORTS.get(id);
        if (!obj) throw new Failure(404, 'Report not found.', 'report_not_found');
        return new Response(obj.body, { headers: { 'Content-Type': obj.httpMetadata?.contentType || 'application/octet-stream' } });
      } else if (request.method === 'POST') {
        // Guardrails: prevent R2 overuse by bounding per-object size and manifest budget.
        const contentType = request.headers.get('Content-Type') || 'application/octet-stream';
        const lengthHeader = request.headers.get('Content-Length');
        const maxAsset = resolveLimit(env.MAX_ASSET_BYTES, DEFAULT_LIMITS.reportAsset);
        const maxManifestCompressed = resolveLimit(env.MAX_MANIFEST_COMPRESSED_BYTES, 900000000);
        const maxManifestJson = resolveLimit(env.MAX_MANIFEST_JSON_BYTES, DEFAULT_LIMITS.reportManifestJson);
        // If manifest JSON: enforce the JSON read budget and compressed-bytes budget, then write validated JSON.
        if (/\.json$/.test(id) && contentType.includes('application/json')) {
          const text = new TextDecoder().decode(await readBody(request, maxManifestJson));
          try {
            const manifest = JSON.parse(text);
            const compressed = Number(manifest?.metrics?.compressed_bytes || 0);
            if (!Number.isFinite(compressed) || compressed < 0 || compressed > maxManifestCompressed) {
              throw new Failure(413, 'Manifest exceeds configured compressed-bytes budget.', 'request_too_large');
            }
          } catch (e) {
            if (e instanceof Failure) throw e; else throw new Failure(400, 'Invalid manifest JSON.', 'invalid_json');
          }
          await env.ANALYSIS_REPORTS.put(id, text, { httpMetadata: { contentType: 'application/json' } });
          return new Response('OK');
        }
        // Asset uploads: enforce per-object size (prefer Content-Length; otherwise, count stream).
        if (lengthHeader && /^\d+$/.test(lengthHeader)) {
          const n = parseInt(lengthHeader, 10);
          if (n > maxAsset) throw new Failure(413, 'Asset exceeds the configured size limit.', 'request_too_large');
          await env.ANALYSIS_REPORTS.put(id, request.body, { httpMetadata: { contentType } });
          return new Response('OK');
        }
        // No reliable length; count while streaming.
        let total = 0, exceeded = false;
        const limiter = new TransformStream({
          transform(chunk, controller) {
            total += chunk.byteLength || 0;
            if (total > maxAsset) {
              exceeded = true;
              controller.error(new BodyLimitError(maxAsset));
              return;  // stop
            }
            controller.enqueue(chunk);
          }
        });
        try {
          await env.ANALYSIS_REPORTS.put(id, request.body?.pipeThrough(limiter), { httpMetadata: { contentType } });
        } catch (e) {
          if (exceeded || e instanceof BodyLimitError) throw new Failure(413, 'Asset exceeds the configured size limit.', 'request_too_large');
          throw e;
        }
        return new Response('OK');
      }
    }
  }

  if(url.pathname==='/api/internal/source-token'){
    if(!workerApiAuthorized(request,env))throw new Failure(401,'Unauthorized source-token access.','unauthorized');
    if(request.method!=='POST')throw new Failure(405,'Method not allowed.','method_not_allowed');
    let body;try{body=await request.json();}catch{throw new Failure(400,'Invalid source-token request.','invalid_request');}
    if(!/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(body?.request_id||'')||!Number.isSafeInteger(body?.generation)||typeof body?.lease_token!=='string')throw new Failure(400,'A fenced queue lease is required.','invalid_request');
    const queued=await controlRequest(env,'control-plane','/queue/status',{request_id:body.request_id});if(!queued.ok)throw new Failure(409,'The queue lease is unavailable.','stale_lease');
    const row=await queued.json(),claim=row.claims?.[body.lease_token],admission=row.intent?.admission;
    if(row.generation!==body.generation||!claim||Number(claim.lease_expires_at)<=Date.now()||!(await verifyAdmission(admission,{active:true})))throw new Failure(409,'The queue lease or repository admission is no longer active.','stale_lease');
    const stored=await onboardingStoreRequest(env,admissionStoreKey(admission.installation_id,admission.repository_id),'/admission/get',{}),current=(await stored.json()).admission;
    if(!(await verifyAdmission(current,{active:true}))||current.digest!==admission.digest)throw new Failure(409,'Repository admission was revoked.','repository_revoked');
    const token=await installationToken(env,admission.installation_id,admission.repository_id,{contents:'read',metadata:'read'});
    return json({schema_version:'source-token-v1',token,repository:admission.repository,repository_id:admission.repository_id,head_sha:row.intent.source_sha});
  }

  if(url.pathname==='/api/internal/onboarding/reset'){
    if(!workerApiAuthorized(request,env))throw new Failure(401,'Unauthorized onboarding reset access.','unauthorized');
    if(request.method!=='POST')throw new Failure(405,'Method not allowed.','method_not_allowed');
    let body;try{body=await request.json();}catch{throw new Failure(400,'Invalid onboarding reset request.','invalid_request');}
    if(body?.confirm!=='DELETE_ALL_ONBOARDING_DATA'||!/^[0-9a-f]{64}$/i.test(body?.object_id||''))throw new Failure(400,'An exact onboarding object ID and explicit reset confirmation are required.','invalid_request');
    if(!env.ONBOARDING_STORE)throw new Failure(503,'Onboarding policy storage is unavailable.','onboarding_store_unavailable');
    const stub=env.ONBOARDING_STORE.get(env.ONBOARDING_STORE.idFromString(body.object_id));
    const response=await stub.fetch(new Request('https://onboarding/operator-reset',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({confirm:body.confirm})}));
    return response;
  }

  if(url.pathname.startsWith('/api/internal/queue/')){
    if(!workerApiAuthorized(request,env))throw new Failure(401,'Unauthorized queue access.','unauthorized');
    if(request.method!=='POST')throw new Failure(405,'Method not allowed.','method_not_allowed');
    let body={};try{body=await request.json();}catch{}
    const action=['admit','claim','heartbeat','complete','pause','reset','resume'].find(name=>url.pathname.endsWith('/'+name));
    if(!action)throw new Failure(404,'Not found.','not_found');
    const response=await controlRequest(env,'control-plane','/queue/'+action,body);
    if(action!=='complete'||!response.ok)return response;
    const completed=await response.json();
    let next_started=false;
    if(completed.needs_wake){try{await wakeCoordinator(env,completed.request_id,completed.intent.source_sha,completed.intent.scan_identity.slot_key,completed.intent.tooling_sha);next_started=true;}catch{}}
    return json({...completed,next_started});
  }
  if(url.pathname==='/api/internal/cutover/reset-reports'){
    if(!workerApiAuthorized(request,env))throw new Failure(401,'Unauthorized cutover access.','unauthorized');
    if(request.method!=='POST')throw new Failure(405,'Method not allowed.','method_not_allowed');
    const body=await request.json();if(body.confirm!=='RESET_CURRENT_REPORTS')throw new Failure(400,'Explicit reset confirmation is required.','invalid_request');
    const state=await controlRequest(env,'control-plane','/queue/public-state',{}),queueState=await state.json();
    if(queueState.admission_paused!==true)throw new Failure(409,'Pause admission before clearing current reports.','pause_required');
    if(!env.ANALYSIS_REPORTS)throw new Failure(500,'R2 binding not configured.','storage_not_configured');
    const prefix=`repositories/${env.ANALYSIS_REPOSITORY.toLowerCase()}/`;let cursor,deleted=0;
    do{const page=await env.ANALYSIS_REPORTS.list({prefix,cursor});const keys=page.objects.map(value=>value.key);if(keys.length){await env.ANALYSIS_REPORTS.delete(keys);deleted+=keys.length;}cursor=page.truncated?page.cursor:undefined;}while(cursor);
    return json({ok:true,deleted,prefix,generation:queueState.generation,warning:'GitHub Actions artifacts were not deleted and remain public until retention expiry.'});
  }

  settings(env);
  if (request.method === 'GET' && url.pathname === '/auth/login') {
    const challenge = url.searchParams.get('challenge');
    if (!/^[A-Za-z0-9_-]{43}$/.test(challenge || '')) throw new Failure(400, 'Invalid login request.', 'invalid_request');
    const state = random();
    const verifier = random();
    const oauthChallenge = b64(new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(verifier))));
    const pending = await seal({ type: 'oauth', state, challenge, verifier, exp: Date.now() + 600000 }, env.SESSION_KEY);
    const authorize = new URL('https://github.com/login/oauth/authorize');
    const parameters = { client_id: env.GITHUB_CLIENT_ID, state, redirect_uri: `${url.origin}/auth/callback`, code_challenge: oauthChallenge, code_challenge_method: 'S256' };
    // GitHub App user authorization is permissioned by the App registration, not OAuth scopes.
    authorize.search = new URLSearchParams(parameters).toString();
    return new Response(null, { status: 302, headers: { Location: authorize.toString(), 'Set-Cookie': cookie(pending, 600) } });
  }
  if (request.method === 'GET' && url.pathname === '/auth/callback') {
    const stored = (request.headers.get('Cookie') || '').split(';').map(s => s.trim()).find(s => s.startsWith('__Host-analysis-oauth='))?.split('=')[1];
    let pending;
    try { pending = await unseal(stored || '', env.SESSION_KEY, 'oauth'); }
    catch { return authRedirect(env, 'retry'); }
    if (pending.state !== url.searchParams.get('state')) return authRedirect(env, 'retry');
    if (url.searchParams.has('error')) return authRedirect(env, 'cancelled');
    if (!url.searchParams.get('code')) return authRedirect(env, 'retry');
    try {
      const response = await fetch('https://github.com/login/oauth/access_token', { method: 'POST', headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ client_id: env.GITHUB_CLIENT_ID, client_secret: env.GITHUB_CLIENT_SECRET, code: url.searchParams.get('code'), redirect_uri: `${url.origin}/auth/callback`, code_verifier: pending.verifier }) });
      const grant = await response.json();
      if (!response.ok || !grant.access_token) return authRedirect(env, 'retry');
      const user = await viewer(env, grant.access_token, { dashboard: restricted(env), reports: privateReports(env) });
      const grantExpiresAt=Date.now()+Math.min(8*3600,grant.expires_in||8*3600)*1000;
      const encryptedGrant=await seal({type:'grant',token:grant.access_token,exp:grantExpiresAt},env.SESSION_KEY);
      const handle=random();
      const stored=await controlRequest(env,'control-plane','/session/create',{handle,grant:encryptedGrant,user_id:user.id,login:user.login,grant_expires_at:grantExpiresAt});
      if(!stored.ok)return authRedirect(env,'retry');
      const code = random();
      const issued = await controlRequest(env,'control-plane','/exchange/issue',{code,verifier_hash:pending.challenge,session_handle:handle});
      if (!issued.ok) return authRedirect(env, 'retry');
      return new Response(null, { status: 302, headers: { Location: dashboardLocation(env, `analysis_auth=${code}`), 'Cache-Control': 'no-store', 'Set-Cookie': cookie('', 0) } });
    } catch (error) {
      if (error instanceof Failure && error.code === 'viewer_not_authorized') return authRedirect(env, 'not_authorized');
      return authRedirect(env, 'retry');
    }
  }
  if (request.method === 'GET' && url.pathname === '/api/public/config') {
    let queueState={admission_paused:false,reset_notice:null};try{const response=await controlRequest(env,'control-plane','/queue/public-state',{});if(response.ok)queueState=await response.json();}catch{}
    return json({mode:'repositories', require_login:restricted(env), require_report_login:privateReports(env), execution_repository:{id:Number(env.ANALYSIS_REPOSITORY_ID || EXECUTION_REPOSITORY_ID),full_name:env.ANALYSIS_REPOSITORY},...queueState});
  }
  if (env.REPORT_ACCESS === 'public') {
    const report = await publicReports(request,env);
    if (report) return report;
  }
  if (!url.pathname.startsWith('/api/')) throw new Failure(404, 'Not found.', 'not_found');
  if (request.headers.get('Origin') !== env.DASHBOARD_ORIGIN) throw new Failure(403, 'Dashboard origin required.', 'origin_required');
  if (request.method === 'OPTIONS') return new Response(null, { status: 204 });
  if (request.method === 'POST' && url.pathname === '/api/auth/redeem') {
    if (!(request.headers.get('Content-Type') || '').startsWith('application/json')) throw new Failure(415, 'JSON required.', 'unsupported_media_type');
    let body;
    try { body = JSON.parse(new TextDecoder().decode(await readBody(request, 2048))); }
    catch (error) {
      if (error instanceof BodyLimitError) throw new Failure(413, 'Exchange request is too large.', 'request_too_large');
      throw new Failure(400, 'Invalid exchange request.', 'invalid_request');
    }
    if (!/^[A-Za-z0-9_-]{43}$/.test(body.code || '') || !/^[A-Za-z0-9_-]{43}$/.test(body.verifier || '')) throw new Failure(400, 'Invalid exchange request.', 'invalid_request');
    const result = await controlRequest(env,'control-plane','/exchange/consume',{code:body.code,verifier_hash:await digest(body.verifier)});
    if (!result.ok) {
      const failure = result.status === 410 ? 'exchange_expired' : result.status === 401 || result.status === 404 ? 'exchange_invalid' : 'exchange_store_unavailable';
      throw new Failure(result.status === 410 || result.status === 401 || result.status === 404 ? 401 : 503, 'Sign-in could not be completed. Retry GitHub sign-in.', failure);
    }
    const exchanged=await result.json();
    const stored=await controlRequest(env,'control-plane','/session/get',{handle:exchanged.session_handle});
    if(!stored.ok)throw new Failure(503,'Sign-in could not be completed. Retry GitHub sign-in.','exchange_store_unavailable');
    const metadata=await stored.json(),grant=await unseal(metadata.grant,env.SESSION_KEY,'grant'),session={token:grant.token,user_id:metadata.user_id,login:metadata.login,handle:exchanged.session_handle};
    return json(await bootstrapSession(env,session,metadata),200,{'Cache-Control':'no-store'});
  }
  const handle=(request.headers.get('Authorization')||'').replace(/^Bearer /,'');
  if(!/^[A-Za-z0-9_-]{43}$/.test(handle))throw new Failure(401,'Sign in again; the session is invalid or expired.','session_invalid');
  if(request.method==='POST'&&['/api/logout','/api/auth/logout'].includes(url.pathname)){
    const current=await controlRequest(env,'control-plane','/session/get',{handle});
    await controlRequest(env,'control-plane','/session/delete',{handle});
    clearProjectRegisters(handle);
    if(current.ok){try{const stored=await current.json(),grant=await unseal(stored.grant,env.SESSION_KEY,'grant');await fetch('https://api.github.com/applications/'+env.GITHUB_CLIENT_ID+'/token',{method:'DELETE',headers:{Authorization:'Basic '+btoa(`${env.GITHUB_CLIENT_ID}:${env.GITHUB_CLIENT_SECRET}`),'Content-Type':'application/json'},body:JSON.stringify({access_token:grant.token})});}catch{}}
    await enterpriseRequest(env,'/session/delete',{session_handle:handle}).catch(()=>{});
    return json({ok:true});
  }
  const storedSession=await controlRequest(env,'control-plane','/session/get',{handle});
  if(!storedSession.ok)throw new Failure(401,'Sign in again; the session is invalid or expired.','session_invalid');
  const sessionRow=await storedSession.json(),grant=await unseal(sessionRow.grant,env.SESSION_KEY,'grant');
  const session={token:grant.token,user_id:sessionRow.user_id,login:sessionRow.login,handle,capabilities:sessionRow.authorization?.capabilities||{read:true,write:false,admin:false}};
  const platformAdmin=isPlatformAdmin(env,session.user_id);let legacyAuthorized=Boolean(sessionRow.authorization?.capabilities?.read&&authorizationFresh(sessionRow,Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID)));
  if(url.pathname==='/api/session/organizations'&&request.method==='GET'){
    const current=authorizationFresh(sessionRow,Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID))?sessionRow:await authorizeSession(env,session,sessionRow);legacyAuthorized=Boolean(current.authorization?.capabilities?.read);
    const result=await enterpriseRequest(env,'/context',{user_id:session.user_id,login:session.login,session_handle:session.handle,is_platform_admin:platformAdmin,legacy_authorized:legacyAuthorized,legacy_launch_authorized:Boolean(current.authorization?.capabilities?.write),legacy_admin_authorized:Boolean(current.authorization?.capabilities?.admin),legacy_installation_ids:legacyInstallationIds(env)});
    if(!result.ok)throw new Failure(503,'Tenant authorization could not be verified.','enterprise_store_unavailable');
    return json(await result.json(),200,{'Cache-Control':'no-store'});
  }
  if(url.pathname==='/api/session/active-organization'&&request.method==='POST'){
    let body;try{body=JSON.parse(new TextDecoder().decode(await readBody(request,4096)));}catch{throw new Failure(400,'Invalid organization selection.','invalid_request');}
    const result=await enterpriseRequest(env,'/active-organization',{...body,user_id:session.user_id,session_handle:session.handle,is_platform_admin:platformAdmin,legacy_authorized:legacyAuthorized});
    if(!result.ok){const value=await result.json().catch(()=>({}));throw new Failure(result.status,value.error==='organization_not_authorized'?'The organization is no longer available.':'Organization selection failed.',value.error||'organization_selection_failed');}
    return json(await result.json(),200,{'Cache-Control':'no-store'});
  }
  if(url.pathname.startsWith('/api/admin/')){
    const memberMatch=url.pathname.match(/^\/api\/admin\/organizations\/([^/]+)\/members(?:\/(invite|assign|role|revoke))?$/);
    if(!platformAdmin&&!memberMatch)throw new Failure(403,'Platform Admin access is required.','platform_admin_required');
    if(memberMatch&&!platformAdmin){const current=authorizationFresh(sessionRow,Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID))?sessionRow:await authorizeSession(env,session,sessionRow);legacyAuthorized=Boolean(current.authorization?.capabilities?.read);const memberTenant=await enterpriseContext(env,session,legacyAuthorized,Boolean(current.authorization?.capabilities?.write),Boolean(current.authorization?.capabilities?.admin));if(memberTenant.active_organization_id!==memberMatch[1]||memberTenant.role!=='org_admin')throw new Failure(403,'Organization administrator access is required.','org_admin_required');}
    let body={};if(request.method!=='GET'){try{body=JSON.parse(new TextDecoder().decode(await readBody(request,16384)));}catch{throw new Failure(400,'Invalid administration request.','invalid_request');}}
    const path=url.pathname==='/api/admin/organizations'&&request.method==='POST'?'/admin/organizations/create':url.pathname==='/api/admin/organizations'&&request.method==='GET'?'/admin/organizations':url.pathname==='/api/admin/audit-events'?'/admin/audit-events':url.pathname.match(/^\/api\/admin\/organizations\/([^/]+)\/status$/)&&request.method==='PATCH'?'/admin/organizations/status':memberMatch?(memberMatch[2]?`/members/${memberMatch[2]}`:'/members'):null;
    if(!path)throw new Failure(404,'Unknown administration endpoint.','not_found');
    if(path==='/admin/organizations/create'){
      const adminId=Number(body.initial_org_admin_github_user_id);if(!Number.isSafeInteger(adminId)||adminId<=0||typeof body.initial_org_admin_github_login!=='string')throw new Failure(400,'A numeric GitHub user ID and login are required.','invalid_request');
      const verified=await github(`user/${adminId}`,session.token);if(verified.id!==adminId||verified.login?.toLowerCase()!==body.initial_org_admin_github_login.trim().toLowerCase())throw new Failure(400,'The initial Org Admin GitHub ID and login do not match.','github_identity_mismatch');
    }
    if(path==='/members/invite'){
      const targetId=Number(body.github_user_id);if(!Number.isSafeInteger(targetId)||targetId<=0||typeof body.github_login!=='string')throw new Failure(400,'A numeric GitHub user ID and login are required.','invalid_request');
      const verified=await github(`user/${targetId}`,session.token);if(verified.id!==targetId||verified.login?.toLowerCase()!==body.github_login.trim().toLowerCase())throw new Failure(400,'The invited GitHub ID and login do not match.','github_identity_mismatch');
    }
    const organizationPathId=path==='/admin/organizations/status'?url.pathname.split('/')[4]:memberMatch?.[1];
    if(path==='/admin/organizations/status'&&!/^org-[a-z0-9-]+$/.test(organizationPathId||''))throw new Failure(400,'Invalid organization identifier.','invalid_request');
    const result=await enterpriseRequest(env,path,{...body,...((path==='/admin/organizations/status'||path==='/members'||path.startsWith('/members/'))?{organization_id:organizationPathId}:{}),actor_user_id:session.user_id,is_platform_admin:platformAdmin,legacy_installation_ids:legacyInstallationIds(env)});
    const value=await result.json().catch(()=>({}));if(!result.ok)throw new Failure(result.status,value.error==='platform_admin_required'?'Platform Admin access is required.':'Administration request failed.',value.error||'admin_request_failed');
    return json(value,result.status,{'Cache-Control':'no-store'});
  }
  if(request.method==='GET'&&url.pathname==='/api/bootstrap')return json(await bootstrapSession(env,session,sessionRow),200,{'Cache-Control':'no-store'});
  // Re-authorize a stale session exactly once per request; the result feeds the tenant context below.
  const effectiveSessionRow=authorizationFresh(sessionRow,Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID))?sessionRow:await authorizeSession(env,session,sessionRow);
  legacyAuthorized=Boolean(effectiveSessionRow.authorization?.capabilities?.read);
  const tenant=await enterpriseContext(env,session,legacyAuthorized,Boolean(effectiveSessionRow.authorization?.capabilities?.write),Boolean(effectiveSessionRow.authorization?.capabilities?.admin));
  session.organization_id=tenant.active_organization_id;session.organization_is_seed=tenant.active_organization_id==='org-code-analysis-dashboard';session.github_installation_ids=tenant.active_organization?.github_installation_ids||[];
  const tenantRole=tenant.is_platform_admin?'platform_admin':tenant.role;
  session.tenant_launch_allowed=allowsRole(tenantRole,'launch');session.tenant_onboard_allowed=allowsRole(tenantRole,'onboard');
  if(!tenant.is_platform_admin&&!tenant.active_organization_id)throw new Failure(403,'Select an active organization before opening the workspace.','organization_context_required');
  const seedOrganization=tenant.active_organization_id==='org-code-analysis-dashboard';
  // The reviewed project registry and its static reports belong to the seed organization. Every other organization reaches reports only through an admitted repository on its own installation.
  if(reportPath(url.pathname)&&!seedOrganization&&!/^[1-9][0-9]{0,15}$/.test(url.searchParams.get('installation_id')||''))throw new Failure(403,'This report is not bound to the active organization.','organization_project_scope_required');
  if(/^\/api\/(projects?|project-|report-export|reports?)/.test(url.pathname)&&!seedOrganization)throw new Failure(403,'This project is not bound to the active organization.','organization_project_scope_required');
  if(tenantRole==='viewer'&&request.method!=='GET')throw new Failure(403,'Viewer access is read-only.','role_forbidden');
  if(url.pathname.startsWith('/api/onboarding/')&&!allowsRole(tenantRole,'onboard'))throw new Failure(403,'Organization onboarding requires administrator access.','role_forbidden');
  if(url.pathname==='/api/project-ai-governance'&&!tenant.is_platform_admin&&!allowsRole(tenant.role,'manageMembers'))throw new Failure(403,'Organization administrator access is required for BYOK access.','role_forbidden');
  if(url.pathname.startsWith('/api/admission/')){
    if(!tenant.active_organization_id)throw new Failure(403,'Select an active organization before using repository admission.','organization_context_required');
    if(url.pathname==='/api/admission/lifecycle'&&!allowsRole(tenant.role,'onboard')&&!tenant.is_platform_admin)throw new Failure(403,'Organization administrator access is required for admission changes.','role_forbidden');
    if(['/api/admission/preview','/api/admission/launch'].includes(url.pathname)&&!allowsRole(tenant.role,'launch')&&!tenant.is_platform_admin)throw new Failure(403,'Explicit tenant launch authority is required.','role_forbidden');
  }
  if(ADMISSION_SCOPED_ROUTES.has(`${request.method} ${url.pathname}`)){
    // Bind the installation to the ACTIVE organization before the live GitHub re-authorization of mutating requests, any installation token mint, any installation-scoped GitHub access, any Durable Object admission read, or any R2 access.
    // The caller's own execution-repository authorization (resolving the tenant role) may already have run; it names no installation.
    let requestedInstallation=url.searchParams.get('installation_id');
    if(request.method==='POST'){try{requestedInstallation=JSON.parse(new TextDecoder().decode(await readBody(request.clone(),resolveLimit(env.MAX_ONBOARDING_BYTES,DEFAULT_LIMITS.onboarding))))?.installation_id;}catch{requestedInstallation=undefined;}}
    if(!installationAllowed(session,requestedInstallation))throw new Failure(403,'This installation is not bound to the active organization.','organization_installation_scope_required');
  }
  let lifecycleIndex;
  if(request.method==='POST'&&url.pathname==='/api/admission/lifecycle'){
    // Record the organization's admission request (audited, bounded) before the repository-administration check inside the facade; the stored admission stays the source of truth for what is listed.
    let input;try{input=JSON.parse(new TextDecoder().decode(await readBody(request.clone(),resolveLimit(env.MAX_ONBOARDING_BYTES,DEFAULT_LIMITS.onboarding))));}catch{input=undefined;}
    const installation_id=Number(input?.installation_id),repository_id=Number(input?.repository_id);
    if(['admit','revoke','delete'].includes(input?.operation)&&Number.isSafeInteger(installation_id)&&installation_id>0&&Number.isSafeInteger(repository_id)&&repository_id>0){
      lifecycleIndex={operation:input.operation,installation_id,repository_id};
      // Revoke and delete are safety actions: a control-plane outage must not block them, so only an admit fails closed on the index.
      const recorded=await enterpriseRequest(env,'/admission-index/record',{organization_id:tenant.active_organization_id,actor_user_id:session.user_id,...lifecycleIndex}).catch(error=>{if(lifecycleIndex.operation==='admit')throw error;return{ok:true};});
      if(!recorded.ok&&lifecycleIndex.operation==='admit'){const value=await recorded.json().catch(()=>({}));throw new Failure(recorded.status===409?409:recorded.status===403?403:503,'The organization admission could not be recorded.',value.error||'admission_index_unavailable');}
    }
  }
  if(request.method==='GET'&&url.pathname==='/api/organization-projects'){
    if(!tenant.active_organization_id)throw new Failure(403,'Select an active organization before listing projects.','organization_context_required');
    return json(await organizationProjects(env,session,tenant.active_organization_id),200,{'Cache-Control':'no-store'});
  }
  if(reportPath(url.pathname)){const requestedInstallation=Number(url.searchParams.get('installation_id'));if(Number.isSafeInteger(requestedInstallation)&&requestedInstallation>0&&!installationAllowed(session,requestedInstallation))throw new Failure(403,'This installation is not bound to the active organization.','organization_installation_scope_required');}
  if(['/api/project-launch','/api/project-launch-fast'].includes(url.pathname)&&!allowsRole(tenantRole,'launch'))throw new Failure(403,'Scan launch requires an active developer or administrator membership.','role_forbidden');
  if(request.method==='GET'&&url.pathname==='/api/report-export'){
    const authorized=authorizationFresh(effectiveSessionRow,Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID))?effectiveSessionRow:await authorizeSession(env,session,effectiveSessionRow);
    if(!authorized.authorization.capabilities.read)throw new Failure(403,'Report access is not available for this session.','report_read_required');
    const identityUrl=new URL('/api/project-identity',url);identityUrl.search=new URLSearchParams({project_id:url.searchParams.get('project_id')||''});
    const identity=await applicationApi(new Request(identityUrl,{headers:{Authorization:request.headers.get('Authorization')||''}}),env,session,helpersFor(env));
    if(!identity?.ok)return identity||json({error:'Configured project is unavailable.',code:'project_unavailable'},404);
    const limited=await controlRequest(env,'control-plane','/rate/export',{handle});
    if(limited.status===429){const body=await limited.json();throw new Failure(429,'Too many audit downloads. Wait before downloading again.','audit_export_rate_limited',body.retry_after_seconds||60);}
    if(!limited.ok)throw new Failure(503,'Audit download limits are temporarily unavailable.','audit_export_unavailable');
    return auditReportExport(request,env);
  }
  let authorizedSessionRow=effectiveSessionRow;
  if (restricted(env) || url.pathname === '/api/session' || (reportPath(url.pathname) && privateReports(env))) {
    const live=request.method!=='GET'||url.pathname==='/api/session';authorizedSessionRow=live||!authorizationFresh(effectiveSessionRow,Number(env.ANALYSIS_REPOSITORY_ID||EXECUTION_REPOSITORY_ID))?await authorizeSession(env,session,effectiveSessionRow):effectiveSessionRow;
    if (request.method === 'GET' && url.pathname === '/api/session') {const value=authorizedSessionRow.authorization;return json({login:value.login,user_id:value.user_id,role:value.role,capabilities:value.capabilities,verified_at:new Date(value.verified_at).toISOString()});}
  }
  const helpers = helpersFor(env);
  let authorizeProject;
  if (reportPath(url.pathname)) {
      const installationId=Number(url.searchParams.get('installation_id')),dynamic=Number.isSafeInteger(installationId)&&installationId>0;
      if(!dynamic){if(!authorizedSessionRow.authorization?.capabilities?.read)throw new Failure(403,'Report access is not available for this session.','report_read_required');}
      else authorizeProject=async({project})=>{
        const repositoryId=Number(project);if(!Number.isSafeInteger(repositoryId)||repositoryId<=0)return null;
        const resolved=await repositoryFor(github,session.token,installationId,repositoryId);if(!resolved)return null;
        const stored=await onboardingStoreRequest(env,admissionStoreKey(installationId,repositoryId),'/admission/get',{}),admission=(await stored.json()).admission;
        return await verifyAdmission(admission,{active:true})&&admission.repository===resolved.repository.full_name?admission:null;
      };
      if (!dynamic&&privateReports(env) && url.searchParams.has('project_id')) {
        const projectId=url.searchParams.get('project_id'),cached=projectRegisters.get(projectRegisterKey(session,authorizedSessionRow,tenant.active_organization_id));
        const cachedIdentity=cached&&cached.until>Date.now()&&cached.value?.projects?.some(project=>String(project.id)===projectId);
        if(!cachedIdentity){
          const identityUrl = new URL('/api/project-identity', url);
          identityUrl.search = new URLSearchParams({project_id:projectId||''});
          const identity = await applicationApi(new Request(identityUrl, {headers:{Authorization:request.headers.get('Authorization') || ''}}), env, session, helpers);
          if (!identity) throw new Failure(404, 'Configured project is unavailable.', 'project_unavailable');
          if (!identity.ok) return identity;
        }
      }
  }
    const report = await protectedReportResponse(request,env,{authorizeProject,admissionOnly:!seedOrganization});
    if (report) return report;
    const response = await applicationApi(request, env, session, helpers, executionContext);
    if (response) {
      if(lifecycleIndex?.operation==='delete'&&response.ok)await enterpriseRequest(env,'/admission-index/record',{organization_id:tenant.active_organization_id,actor_user_id:session.user_id,...lifecycleIndex,operation:'forget'}).catch(()=>{});
      return response;
    }
  throw new Failure(404, 'Unknown application endpoint.', 'not_found');
}
export default { async fetch(request, env, executionContext) {
  const started=Date.now();const requestId=crypto.randomUUID();
  let response; let failureCode;
  try { response = await route(request, env, executionContext); } catch (e) {
    const known = e instanceof Failure || e instanceof BodyLimitError;
    failureCode = known ? e.code : undefined;
    const message=known?e.message:'Launcher unavailable. No successful launch has been confirmed; check GitHub Actions before retrying.',status=known?e.status:503,path=new URL(request.url).pathname;
    const extra=e.retryAfter?{'Retry-After':String(e.retryAfter)}:{};
    response = authRoutePaths.has(path)||path==='/api/logout'?json({...authErrorDocument(failureCode||'launcher_unavailable',message,status,e.retryAfter),request_id:requestId},status,extra):json({error:message,...(failureCode?{code:failureCode}:{}),request_id:requestId},status,extra);
  }
  const headers = new Headers(response.headers);
  headers.set('X-Request-ID',requestId);
  emitDiagnostic(request,response.status,started,requestId,env,failureCode);
  const protectedReport = privateReports(env) && reportPath(new URL(request.url).pathname);
  if (restricted(env) || protectedReport || !new URL(request.url).pathname.startsWith('/api/public/')) headers.set('Cache-Control', restricted(env) || protectedReport ? 'private, no-store' : 'no-store'); headers.set('Referrer-Policy', 'no-referrer'); headers.set('X-Content-Type-Options', 'nosniff');
  headers.set('X-Frame-Options','DENY');headers.set('Content-Security-Policy',"frame-ancestors 'none'");headers.set('Strict-Transport-Security','max-age=31536000');
  headers.set('Permissions-Policy','accelerometer=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), microphone=(), payment=(), usb=()');
  if (request.headers.get('Origin') === env.DASHBOARD_ORIGIN) {
    headers.set('Access-Control-Allow-Origin', env.DASHBOARD_ORIGIN); headers.set('Vary', 'Origin');
    headers.set('Access-Control-Expose-Headers','X-Request-ID, Retry-After');
    headers.set('Access-Control-Allow-Methods', 'GET, POST, PATCH, OPTIONS'); headers.set('Access-Control-Allow-Headers', 'Authorization, Content-Type, Idempotency-Key');
  }
  return new Response(response.body, { status: response.status, headers });
} };
export {AuthExchangeStore,AiGovernanceStore,OnboardingStore,EnterpriseTenancyStore};
