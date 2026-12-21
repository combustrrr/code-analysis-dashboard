import {reportToken, invalidateReportToken} from './github-app.mjs';
import {resolveLimit} from './request-limits.mjs';
import {MAX_GITHUB_READ_RETRIES, sleep, retryAfterMs, secondaryRateLimit, transientReadStatus} from './github-retry.mjs';
import {EXECUTION_REPOSITORY, EXECUTION_REPOSITORY_ID, validateTargetRegistry} from './target-registry.mjs';
const apiCache=new Map();
const projectConfigCache=new Map();
const GITHUB_METADATA_CACHE_MS=5*60*1000;
const MAX_REPORT_BOOTSTRAP_ASSET_BYTES=4*1024*1024;
const HEX64=/^[a-f0-9]{64}$/;
const sha256=async value=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value))))].map(byte=>byte.toString(16).padStart(2,'0')).join('');
const sha256Bytes=async value=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',value))].map(byte=>byte.toString(16).padStart(2,'0')).join('');
const base64Bytes=value=>{let encoded='';for(let offset=0;offset<value.length;offset+=0x8000)encoded+=String.fromCharCode(...value.subarray(offset,offset+0x8000));return btoa(encoded);};
async function validScanIdentity(value,key){
 if(!value||value.schema_version!=='scan-identity-v1'||!Number.isSafeInteger(value.repo_id)||value.repo_id<=0||typeof value.branch_name!=='string'||!value.branch_name||value.branch_name.length>255||/[\u0000-\u001f\u007f]/.test(value.branch_name)||!Number.isSafeInteger(value.pr_number)||value.pr_number<0||!/^[a-f0-9]{40}$/.test(value.head_sha||'')||value.key!==key||!HEX64.test(value.slot_key||''))return false;
 const components=[value.repo_id,value.branch_name,value.pr_number,value.head_sha];return await sha256(components)===value.key&&await sha256(components.slice(0,3))===value.slot_key;
}
async function validScanIndexRow(value){
 if(!value||!HEX64.test(value.scan_key||'')||!Number.isSafeInteger(value.repo_id)||value.repo_id<=0||typeof value.branch_name!=='string'||!value.branch_name||!Number.isSafeInteger(value.pr_number)||value.pr_number<0||!/^[a-f0-9]{40}$/.test(value.head_sha||''))return false;
 return await sha256([value.repo_id,value.branch_name,value.pr_number,value.head_sha])===value.scan_key;
}
// Public reports are resolved through verified public repositories and managed releases.
const REPO = /^[\w.-]+\/[\w.-]+$/;
export function repositoryStoragePrefix(repository) {
  if (!REPO.test(repository || '')) throw new Error('Invalid repository');
  return `repositories/${repository.toLowerCase()}`;
}
export function reportStorageKey(repository, scanKey, asset) {
  if(!/^[a-f0-9]{64}$/.test(scanKey||''))throw new Error('Invalid scan identity');
  const base=`${repositoryStoragePrefix(repository)}/analysis-scans/${scanKey}`;
  return asset?`${base}/${asset}`:`${base}/manifest.json`;
}
export function reportIndexStorageKey(repository,project){
 if(!/^[1-9][0-9]*$/.test(project||''))throw new Error('Invalid project identity');
 return `${repositoryStoragePrefix(repository)}/analysis-scans/${project}/index.json`;
}// Report age is review guidance, not a validity boundary. Immutable evidence
// remains reviewable until a validated replacement is published.
const DEFAULT_REPORT_STALE_AFTER_MS = 24 * 60 * 60 * 1000;
class ReportFailure extends Error {
  constructor(message, status = 502, code = 'report_unavailable') { super(message); this.status = status; this.code = code; }
}
function publicationTime(manifest) {
  const stamp = manifest.checked_at || manifest.report_storage_history?.slice(-1)[0]?.at;
  const time = typeof stamp === 'string' ? Date.parse(stamp) : NaN;
  return Number.isFinite(time) ? time : null;
}
function reportFreshness(manifest, staleAfterMs) {
  const published=publicationTime(manifest);
  const age=published===null?null:Math.max(0,Date.now()-published);
  return {status:published===null?'unknown':age>staleAfterMs?'older':'current',published_at:published===null?null:new Date(published).toISOString(),age_ms:age,stale_after_ms:staleAfterMs};
}
export function canonicalReportTarget(manifest) {
  if (!manifest || !Array.isArray(manifest.targets)) return null;
  const id = manifest.current_target_id;
  return (id && manifest.targets.find(target => target.id === id)) ||
    (id && manifest.targets.find(target => target.canonical_target_id === id)) ||
    (manifest.targets.length === 1 ? manifest.targets[0] : null);
}
export async function publicReports(request,env,{authorizeProject,admissionOnly=false}={}) {
  const url = new URL(request.url);
  if (request.method !== 'GET' || !['/api/public/scans','/api/public/manifest','/api/public/asset','/api/public/threat-report','/api/public/report-bootstrap'].includes(url.pathname)) return null;
  const repository = url.searchParams.get('repository');
  const project = url.searchParams.get('project_id');
  const requestedScanKey=url.searchParams.get('scan_key');
  if (!REPO.test(repository || '') || (env.APPLICATION_MODE === 'repositories' && (repository.toLowerCase() !== EXECUTION_REPOSITORY.toLowerCase() || env.ANALYSIS_REPOSITORY?.toLowerCase() !== EXECUTION_REPOSITORY.toLowerCase() || Number(env.ANALYSIS_REPOSITORY_ID) !== EXECUTION_REPOSITORY_ID)) || !/^[1-9][0-9]*$/.test(project || '')) return Response.json({error:'Invalid repository or project.'},{status:400});
  if(url.pathname.endsWith('/scans')?requestedScanKey!==null:url.pathname.endsWith('/report-bootstrap')?requestedScanKey!==null&&!HEX64.test(requestedScanKey):!HEX64.test(requestedScanKey||''))return Response.json({error:'A canonical scan identity is required.'},{status:400});
  if(url.pathname.endsWith('/report-bootstrap')){
    const document=url.searchParams.get('initial_document');
    if(document!==null&&!['project-overview.json','coverage.json','findings-catalog.json','report.json'].includes(document))return Response.json({error:'Invalid initial report document.'},{status:400});
    let admission,admissionChecked=false;
    const authorizeOnce=authorizeProject?async value=>{if(!admissionChecked){admission=await authorizeProject(value);admissionChecked=true;}return admission;}:undefined;
    const options={authorizeProject:authorizeOnce,admissionOnly};
    const nested=pathname=>{const nestedUrl=new URL(url);nestedUrl.pathname=pathname;nestedUrl.searchParams.delete('initial_document');return new Request(nestedUrl);};
    const scansUrl=nested('/api/public/scans');
    const scansResponse=await publicReports(scansUrl,env,options);if(!scansResponse?.ok)return scansResponse;
    const index=await scansResponse.json(),selected=requestedScanKey||index.preferred_scan_key||null;
    if(!selected)return Response.json({schema_version:'report-bootstrap-v1',index,selected_scan_key:null,manifest:null,initial_asset:null},{headers:{'Cache-Control':'public, max-age=300'}});
    if(!index.available_scans?.some(row=>row.scan_key===selected))return Response.json({error:'Selected scan is not present in the canonical index.',code:'scan_index_identity'},{status:404});
    const manifestUrl=nested('/api/public/manifest');const manifestTarget=new URL(manifestUrl.url);manifestTarget.searchParams.set('scan_key',selected);
    const manifestResponse=await publicReports(new Request(manifestTarget),env,options);if(!manifestResponse?.ok)return manifestResponse;
    const manifest=await manifestResponse.json();let initial_asset=null;
    if(document){
      const target=canonicalReportTarget(manifest),name=target?.documents?.[document],metadata=name&&target?.assets?.[name],limit=Math.min(resolveLimit(env.REPORT_BOOTSTRAP_ASSET_BYTES,MAX_REPORT_BOOTSTRAP_ASSET_BYTES),MAX_REPORT_BOOTSTRAP_ASSET_BYTES);
      if(target&&/^analysis-[a-f0-9]{64}\.json\.gz$/.test(name||'')&&metadata&&Number(metadata.bytes)<=limit){
        const assetUrl=nested('/api/public/asset'),assetTarget=new URL(assetUrl.url);assetTarget.searchParams.set('scan_key',selected);assetTarget.searchParams.set('asset',name);
        const assetResponse=await publicReports(new Request(assetTarget),env,options);if(!assetResponse?.ok)return assetResponse;
        const bytes=new Uint8Array(await assetResponse.arrayBuffer()),hash=await sha256Bytes(bytes);
        if(bytes.byteLength!==Number(metadata.bytes)||hash!==metadata.sha256)return Response.json({error:'Initial report evidence failed its integrity check.',code:'report_asset_integrity'},{status:502});
        initial_asset={document,target_id:target.id,overlay:false,name,sha256:metadata.sha256,bytes:metadata.bytes,body_base64:base64Bytes(bytes)};
      }
    }
    return Response.json({schema_version:'report-bootstrap-v1',index,selected_scan_key:selected,manifest,initial_asset},{headers:{'Cache-Control':'public, max-age=300'}});
  }
  const headers = {Accept:'application/vnd.github+json','User-Agent':'code-analysis-reports'};
  async function mintToken() {
  try { return await reportToken(env, repository); }
    catch { throw new ReportFailure('GitHub App installation lookup failed; install the App on the execution repository and verify its private key.', 502, 'installation_lookup_failed'); }
  }
  async function github(path, retry = true) {
    const key=(env?.GITHUB_APP_ID||'public')+':'+path;
    const cached=apiCache.get(key);if(cached&&cached.until>Date.now())return cached.value;
    for (let attempt = 0; ; attempt++) {
      const response = await fetch('https://api.github.com/'+path,{headers});
      const secondary = await secondaryRateLimit(response);
      if (response.ok) {
        const value=await response.json();
        if(JSON.stringify(value).length<100000){apiCache.set(key,{value,until:Date.now()+GITHUB_METADATA_CACHE_MS});if(apiCache.size>32)apiCache.delete(apiCache.keys().next().value);}
        return value;
      }
      if (secondary || transientReadStatus(response.status)) {
        if (attempt < MAX_GITHUB_READ_RETRIES) { await sleep(retryAfterMs(response)); continue; }
      }
      if(retry && headers.Authorization && (response.status===401 || (response.status===403 && !secondary))) {
        // The cached installation token was rejected (revoked or re-scoped).
        // Drop it, mint a fresh token, and retry exactly once.
        invalidateReportToken(env, repository);
        const fresh = await mintToken();
        if(fresh)headers.Authorization=`Bearer ${fresh}`;
        return github(path, false);
      }
      if(response.status===401) throw new ReportFailure('Report access was rejected by GitHub; review the GitHub App installation.',502,'report_access_rejected');
      if(response.status===403) throw new ReportFailure('Report access is forbidden; check the GitHub App installation, repository access, and API rate limits.',502,'report_access_forbidden');
      throw new ReportFailure('Current report is unavailable; GitHub may be rate limited.',502,'report_unavailable');
    }
  }
  async function projectConfig(repo) {
    const cacheKey=`${repository.toLowerCase()}:${repo.default_branch}`;
    const cached=projectConfigCache.get(cacheKey);
    if(cached&&cached.until>Date.now()) return cached.value;
    const file = await github(`repos/${repository}/contents/.github/code-analysis/projects.json?ref=${encodeURIComponent(repo.default_branch)}`);
    const config = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(file.content.replace(/\s/g,'')),c=>c.charCodeAt(0))));
    if(config.execution_repository?.id!==repo.id || !Array.isArray(config.projects) || (env.APPLICATION_MODE === 'repositories' && !validateTargetRegistry(config,repo))) throw new Error('Project configuration identity mismatch.');
    projectConfigCache.set(cacheKey,{value:config,until:Date.now()+GITHUB_METADATA_CACHE_MS});
    return config;
  }
  try {
    const token=await mintToken();if(token)headers.Authorization=`Bearer ${token}`;
    const repo = await github('repos/'+repository);
    if(repo.private) return Response.json({error:'Private reports are not supported.'},{status:403});
    const config=await projectConfig(repo),configured=!admissionOnly&&config.projects.some(p=>String(p.id)===project),admission=configured?null:await authorizeProject?.({project,repository:repo.full_name});
    if(!configured&&!admission) return Response.json({error:'Report project is unavailable.'},{status:404,headers:{'Cache-Control':'no-store'}});
    
    if (!env.ANALYSIS_REPORTS) throw new ReportFailure('Storage binding not configured.', 500, 'storage_not_configured');
    if(url.pathname.endsWith('/scans')){
      const indexObj=await env.ANALYSIS_REPORTS.get(reportIndexStorageKey(repo.full_name,project));
      if(!indexObj||typeof indexObj.json!=='function')throw new ReportFailure('Scan index not found in storage.',404,'scan_index_not_found');
      const index=await indexObj.json();
      if(index.schema_version!=='analysis-scan-index-v1'||index.project_id!==project||index.analysis_repository?.toLowerCase()!==repo.full_name.toLowerCase()||admission&&index.admission?.digest!==admission.digest||!Array.isArray(index.available_scans)||!(await Promise.all(index.available_scans.map(validScanIndexRow))).every(Boolean)||index.preferred_scan_key!==undefined&&!index.available_scans.some(row=>row.scan_key===index.preferred_scan_key))throw new ReportFailure('Scan index identity could not be verified.',502,'scan_index_identity');
      return Response.json(index,{headers:{'Cache-Control':'public, max-age=300'}});
    }
    const requestedScope=`analysis-scans/${requestedScanKey}`;
    const manifestObj = await env.ANALYSIS_REPORTS.get(reportStorageKey(repo.full_name,requestedScanKey));
    if (!manifestObj) throw new ReportFailure('Report not found in storage.', 502, 'report_not_found');
    const manifest = await manifestObj.json();
    if(manifest.schema_version !== 'analysis-report-v1' || manifest.project_id !== project || manifest.analysis_repository?.toLowerCase() !== repo.full_name.toLowerCase() || admission&&manifest.admission?.digest!==admission.digest || !await validScanIdentity(manifest.scan_identity,requestedScanKey) || manifest.storage_scope!==requestedScope) throw new ReportFailure('Report identity could not be verified.', 502, 'report_identity');
    const staleAfter = resolveLimit(env.REPORT_STALE_AFTER_MS || env.MAX_REPORT_AGE_MS, DEFAULT_REPORT_STALE_AFTER_MS);
    const freshness=reportFreshness(manifest,staleAfter);
    if(url.pathname.endsWith('/manifest')) return Response.json({...manifest,report_freshness:freshness},{headers:{'Cache-Control':'public, max-age=300'}});

    if(url.pathname.endsWith('/threat-report')) {
      const targetId=url.searchParams.get('target_id');
      const target=canonicalReportTarget(manifest);
      if(!target || (targetId !== target.id && targetId !== target.original_target_id)) return Response.json({error:'Selected report target is unavailable.'},{status:404});
      if(target.documents?.['threat-report.json']) return Response.json({error:'Stored threat report must be fetched as a verified asset.'},{status:409});
      return Response.json({error:'Threat Report unavailable; an immutable stored report asset has not been published. Rerun analysis.'},{status:404,headers:{'Cache-Control':'no-store'}});
    }
    
    const name = url.searchParams.get('asset');
    const overlay=url.searchParams.get('overlay')==='current';
    const target=overlay ? manifest.current_overlay : canonicalReportTarget(manifest);
    if(!target || (overlay && target.status!=='complete') || !/^analysis-[a-f0-9]{64}\.json\.gz$/.test(name || '') || !target.assets?.[name]) return Response.json({error:'Asset is not part of the current report.'},{status:404});
    
    const assetObj = await env.ANALYSIS_REPORTS.get(reportStorageKey(repo.full_name,requestedScanKey,name));
    if(!assetObj) throw new ReportFailure('Report asset missing or exceeds the delivery limit.', 502, 'report_asset_missing');
    return new Response(assetObj.body,{headers:{'Content-Type':'application/gzip','Cache-Control':'public, max-age=300','X-Content-Type-Options':'nosniff'}});
  } catch(error) {
    // Raw upstream or storage error text is never echoed; classify instead.
    const failure=error instanceof ReportFailure ? error : new ReportFailure('Report is temporarily unavailable; rerun analysis if the problem persists.', 502, 'report_unavailable');
    return Response.json({error:failure.message, code:failure.code}, {status:failure.status, headers:{'Cache-Control':'no-store'}});
  }
}

const RANGE=/^bytes=(\d*)-(\d*)$/;
export async function auditReportExport(request,env){
 const url=new URL(request.url),project=url.searchParams.get('project_id'),targetId=url.searchParams.get('target_id'),scanKey=url.searchParams.get('scan_key');
 if(request.method!=='GET'||url.searchParams.get('format')!=='audit-zip'||!/^[1-9][0-9]*$/.test(project||'')||!targetId||targetId.length>160||/[\u0000-\u001f\u007f\\/]/.test(targetId)||targetId.includes('..')||/%2e|%2f|%5c/i.test(targetId))return Response.json({error:'Invalid audit export request.',code:'invalid_export_request'},{status:400});
 if(!env.ANALYSIS_REPORTS)return Response.json({error:'Evidence storage is unavailable.',code:'storage_not_configured'},{status:503});
 if(!/^[a-f0-9]{64}$/.test(scanKey||''))return Response.json({error:'Invalid audit export request.',code:'invalid_export_request'},{status:400});
 const requestedScope=`analysis-scans/${scanKey}`;
 const manifestObject=await env.ANALYSIS_REPORTS.get(reportStorageKey(env.ANALYSIS_REPOSITORY,scanKey));
 if(!manifestObject)return Response.json({error:'Current report is unavailable.',code:'report_not_found'},{status:404});
 const manifest=await manifestObject.json(),target=canonicalReportTarget(manifest);
 if(manifest.schema_version!=='analysis-report-v1'||manifest.project_id!==project||!await validScanIdentity(manifest.scan_identity,scanKey)||manifest.storage_scope!==requestedScope||!target||![target.id,target.original_target_id].includes(targetId)||!target.audit_bundle?.asset)return Response.json({error:'Selected audit bundle is unavailable.',code:'audit_bundle_not_found'},{status:404});
 const asset=target.audit_bundle.asset;
 if(!/^audit-[a-f0-9]{64}\.zip$/.test(asset)||target.audit_bundle.sha256!==asset.slice(6,-4))return Response.json({error:'Audit bundle identity could not be verified.',code:'audit_bundle_identity'},{status:502});
 const key=reportStorageKey(env.ANALYSIS_REPOSITORY,scanKey,asset),head=typeof env.ANALYSIS_REPORTS.head==='function'?await env.ANALYSIS_REPORTS.head(key):null;
 const size=Number(head?.size||target.audit_bundle.bytes),etag=head?.httpEtag||`"${target.audit_bundle.sha256}"`;
 if(request.headers.get('If-None-Match')===etag)return new Response(null,{status:304,headers:{ETag:etag,'Cache-Control':'private, no-store'}});
 let range,rangeHeader=request.headers.get('Range');
 if(rangeHeader){const match=RANGE.exec(rangeHeader);if(!match||(!match[1]&&!match[2]))return new Response(null,{status:416,headers:{'Content-Range':`bytes */${size}`}});const suffix=!match[1],requested=suffix?Number(match[2]):0,start=suffix?Math.max(0,size-requested):Number(match[1]),end=suffix?size-1:match[2]?Number(match[2]):size-1;if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<0||end<start||end>=size||suffix&&requested<=0)return new Response(null,{status:416,headers:{'Content-Range':`bytes */${size}`}});range={offset:start,length:end-start+1};}
 const object=await env.ANALYSIS_REPORTS.get(key,range?{range}:undefined);
 if(!object)return Response.json({error:'Audit bundle is temporarily unavailable.',code:'audit_bundle_missing'},{status:502});
 const headers=new Headers({'Content-Type':'application/zip','Content-Disposition':`attachment; filename="audit-${project}-${String(target.analyzed_sha||'current').slice(0,12)}.zip"`,'Cache-Control':'private, no-store','Accept-Ranges':'bytes','ETag':etag,'X-Content-Type-Options':'nosniff'});
 if(range)headers.set('Content-Range',`bytes ${range.offset}-${range.offset+range.length-1}/${size}`);headers.set('Content-Length',String(range?.length||size));
 return new Response(object.body,{status:range?206:200,headers});
}
