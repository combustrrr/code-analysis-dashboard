import {parseAppRoute} from './appRoutes';

// Read current repository-owned reports without bundling data into the UI build.
type ManifestAsset={sha256:string;bytes:number};
type ManifestTarget={id:string;collected_run:number;documents?:Record<string,string>;assets:Record<string,ManifestAsset>;[key:string]:unknown};
type RepositoryManifest={schema_version?:string;scan_identity?:{key?:string};targets:ManifestTarget[];current_overlay?:ManifestTarget;metrics?:unknown;[key:string]:unknown};
type ScanIndex={schema_version:'analysis-scan-index-v1';preferred_scan_key?:string;available_scans:Array<{scan_key:string;[key:string]:unknown}>;[key:string]:unknown};
type InitialAsset={document:string;target_id:string;overlay:false;name:string;sha256:string;bytes:number;body_base64:string};
type ReportBootstrap={schema_version:'report-bootstrap-v1';index:ScanIndex;selected_scan_key:string|null;manifest:RepositoryManifest|null;initial_asset:InitialAsset|null};
const manifests = new Map<string, {at:number; value:RepositoryManifest}>();
const manifestRequests = new Map<string, Promise<RepositoryManifest>>();
const indexes = new Map<string,{at:number;value:ScanIndex}>();
const indexRequests = new Map<string,Promise<ScanIndex>>();
const shards = new Map<string, Promise<Record<string, unknown>>>();
let cacheGeneration=0;
export const applicationEndpoint = import.meta.env.VITE_LAUNCH_ENDPOINT as string | undefined;
const fixtureBuild = import.meta.env.MODE === 'fixtures';
const MANIFEST_CACHE_MS=60*1000;
export function refreshRepositoryReports(){cacheGeneration++;manifests.clear();manifestRequests.clear();indexes.clear();indexRequests.clear();shards.clear();}
let reportBearer: string | undefined;
export function setReportSession(token?:string) {
 if(token!==reportBearer){refreshRepositoryReports();reportBearer=token;}
}
export async function reportFetch(path:string,init:RequestInit={}) {
 const headers=new Headers(init.headers);
 if(reportBearer && applicationEndpoint && new URL(path,location.href).origin===new URL(applicationEndpoint).origin)headers.set('Authorization','Bearer '+reportBearer);
 const response=await fetch(path,{...init,headers,cache:'no-store'});
 if(reportBearer && [401,403].includes(response.status)){
  try{const failure=await response.clone().json() as {code?:string};if(['session_invalid','viewer_not_authorized'].includes(failure.code||''))window.dispatchEvent(new CustomEvent('analysis-access-denied',{detail:{code:failure.code}}));}catch{}
 }
 return response;
}
function selection() {const route=parseAppRoute();return 'projectId' in route&&route.kind!=='settings'?{repository:import.meta.env.VITE_DEFAULT_EXECUTION_REPOSITORY||'combustrrr/code-analysis-dashboard',project:route.projectId,target:route.target||null,view:route.kind==='project'?route.view:route.kind==='project-run'?'run':'progress'}:{repository:null,project:null,target:null,view:null};}
export function hasRepositorySelection() {const s=selection();return !!(applicationEndpoint&&s.repository&&s.project);}
async function response(path:string,signal?:AbortSignal) {
 const r=await reportFetch(path,{signal});if(!r.ok){let payload:{error?:string;code?:string}={};try{payload=await r.json();}catch{}const error=new Error(payload.error||'Report unavailable.') as Error & {status?:number;code?:string};error.status=r.status;error.code=payload.code;throw error;}return r;
}
export async function repositoryJson<T>(path:string,signal?:AbortSignal):Promise<T> {
  // Only the explicitly named fixture build may read checked-in report data.
  if(!applicationEndpoint) {
   if(fixtureBuild)return (await response(path,signal)).json() as Promise<T>;
   throw new Error('Live report endpoint is not configured.');
  }
   const selectedRoute=selection(),{repository,project}=selectedRoute;
  const base=`${applicationEndpoint}/api/public/`;
   const projectQuery=new URLSearchParams({repository:repository!,project_id:project!});
   const indexKey=projectQuery.toString();let indexEntry=indexes.get(indexKey);
   if(!indexEntry||Date.now()-indexEntry.at>MANIFEST_CACHE_MS){
    signal?.throwIfAborted();
    const routed=/^[a-f0-9]{64}$/.test(selectedRoute.target||'')?selectedRoute.target!:null;
    const initialDocument=selectedRoute.view==='coverage'?'coverage.json':['overview','issues','report'].includes(selectedRoute.view||'')?'project-overview.json':null;
    const bootstrapRequestKey=`${indexKey}|${routed||''}|${initialDocument||''}`;
    let request=indexRequests.get(bootstrapRequestKey);const started=cacheGeneration;
    if(!request){request=(async()=>{
      const bootstrapQuery=new URLSearchParams(projectQuery);
      if(routed)bootstrapQuery.set('scan_key',routed);if(initialDocument)bootstrapQuery.set('initial_document',initialDocument);
      const bundle=await (await response(base+'report-bootstrap?'+bootstrapQuery,signal)).json() as ReportBootstrap;
      if(bundle.schema_version!=='report-bootstrap-v1'||bundle.index?.schema_version!=='analysis-scan-index-v1'||!Array.isArray(bundle.index.available_scans))throw new Error('Report bootstrap is incompatible.');
      if(bundle.selected_scan_key!==null&&!/^[a-f0-9]{64}$/.test(bundle.selected_scan_key))throw new Error('Report bootstrap identity is invalid.');
      if(bundle.selected_scan_key&&!bundle.index.available_scans.some(value=>value.scan_key===bundle.selected_scan_key))throw new Error('Report bootstrap identity is not present in the scan index.');
      if(routed&&bundle.selected_scan_key!==routed)throw new Error('Report bootstrap selected a different scan identity.');
      if(bundle.selected_scan_key&&(bundle.manifest?.schema_version!=='analysis-report-v1'||bundle.manifest.scan_identity?.key!==bundle.selected_scan_key||!Array.isArray(bundle.manifest.targets)))throw new Error('Report bootstrap manifest identity is invalid.');
      if(!bundle.selected_scan_key&&(bundle.manifest!==null||bundle.initial_asset!==null))throw new Error('Report bootstrap returned evidence without a scan identity.');
      if(bundle.initial_asset&&!bundle.manifest)throw new Error('Report bootstrap returned initial evidence without a manifest.');
      if(bundle.manifest&&bundle.selected_scan_key&&started===cacheGeneration){
        const manifestQuery=new URLSearchParams(projectQuery);manifestQuery.set('scan_key',bundle.selected_scan_key);const manifestKey=manifestQuery.toString();
        manifests.set(manifestKey,{at:Date.now(),value:bundle.manifest});if(manifests.size>10)manifests.delete(manifests.keys().next().value!);
        const initial=bundle.initial_asset,target=initial&&bundle.manifest.targets.find(value=>value.id===initial.target_id),metadata=initial&&target?.assets?.[initial.name];
        if(initial){
          if(!target||target.documents?.[initial.document]!==initial.name||!metadata||metadata.sha256!==initial.sha256||metadata.bytes!==initial.bytes)throw new Error('Initial report evidence identity is invalid.');
          const binary=atob(initial.body_base64),bytes=Uint8Array.from(binary,value=>value.charCodeAt(0)),hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),value=>value.toString(16).padStart(2,'0')).join('');
          if(bytes.byteLength!==initial.bytes||hash!==initial.sha256)throw new Error('Initial report evidence failed its integrity check.');
          const assetKey=manifestKey+'/'+initial.name;shards.set(assetKey,Promise.resolve(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json() as Record<string,unknown>));
        }
      }
      return bundle.index;
    })();indexRequests.set(bootstrapRequestKey,request);request.finally(()=>{if(indexRequests.get(bootstrapRequestKey)===request)indexRequests.delete(bootstrapRequestKey);}).catch(()=>{});}
    const value=await request;signal?.throwIfAborted();if(value.schema_version!=='analysis-scan-index-v1'||!Array.isArray(value.available_scans))throw new Error('Scan index is incompatible.');indexEntry={at:Date.now(),value};if(started===cacheGeneration)indexes.set(indexKey,indexEntry);
   }
   const routedScanKey=/^[a-f0-9]{64}$/.test(selectedRoute.target||'')?selectedRoute.target!:null;
   const selectedScanKey=routedScanKey||indexEntry.value.preferred_scan_key||null;
   if(!selectedScanKey){if(path==='data/index.json')return {...indexEntry.value,launch_endpoint:applicationEndpoint,publishing_repository:repository,repository_assets:true,targets:[]} as T;throw new Error('No scan report is published for this project.');}
   const query=new URLSearchParams(projectQuery);query.set('scan_key',selectedScanKey);
  const key=query.toString();
 let entry=manifests.get(key);
 if(!entry||Date.now()-entry.at>MANIFEST_CACHE_MS){
  signal?.throwIfAborted();
  let request=manifestRequests.get(key);const started=cacheGeneration;
  if(!request){
   request=(async()=>await (await response(base+'manifest?'+query)).json() as RepositoryManifest)();
   manifestRequests.set(key,request);request.finally(()=>{if(manifestRequests.get(key)===request)manifestRequests.delete(key);}).catch(()=>{});
  }
  const value=await request;signal?.throwIfAborted();entry={at:Date.now(),value};if(started===cacheGeneration)manifests.set(key,entry);if(manifests.size>10)manifests.delete(manifests.keys().next().value!);
 }
  const manifest=entry.value;
  const targetPath=(t:ManifestTarget)=>`repository-reports/${t.id}/${t.collected_run}`;
   if(path==='data/index.json')return {...manifest,...indexEntry.value,launch_endpoint:applicationEndpoint,publishing_repository:repository,repository_assets:true,
     metrics:undefined,report_storage:manifest.metrics,targets:manifest.targets.map(t=>({...t,id:selectedScanKey,export_target_id:t.id,scan_key:selectedScanKey,report:t.documents?targetPath(t):undefined}))} as T;
   const overlayPrefix='data/current-overlay/';
   const isOverlay=path.startsWith(overlayPrefix);
   const selectedTarget=isOverlay?manifest.current_overlay:manifest.targets.find(t=>path.startsWith('data/'+targetPath(t)+'/'));
   if(!selectedTarget)throw new Error('Target report is no longer current. Refresh the target.');
   const document=path.slice(isOverlay?overlayPrefix.length:('data/'+targetPath(selectedTarget)+'/').length);
  const name=selectedTarget.documents?.[document];
  if(!name)throw new Error('Requested report document is unavailable.');
  const assetKey=key+'/'+(isOverlay?'overlay/':'')+name;
 let promise=shards.get(assetKey);
 if(!promise){
   const assetQuery=new URLSearchParams(query);assetQuery.set('asset',name);if(isOverlay)assetQuery.set('overlay','current');
  promise=(async()=>{const r=await response(base+'asset?'+assetQuery);const bytes=await r.arrayBuffer();
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
    if(hash!==selectedTarget.assets[name].sha256||bytes.byteLength!==selectedTarget.assets[name].bytes)throw new Error('Report integrity check failed.');
   return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();})();
  shards.set(assetKey,promise);promise.catch(()=>shards.delete(assetKey));
  if(shards.size>4)shards.delete(shards.keys().next().value!);
 }
 const documents=await promise;
 signal?.throwIfAborted();
 if(!(document in documents))throw new Error('Report document missing from verified asset.');
 return documents[document] as T;
}
