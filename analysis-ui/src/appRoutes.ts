export type ProjectView='overview'|'issues'|'coverage'|'report';
type MultiFilter=string|string[];
export type IssueRouteFilters={query?:string;severity?:MultiFilter;evidenceState?:MultiFilter;category?:MultiFilter;scanner?:MultiFilter;rule?:MultiFilter;files?:string[];directory?:MultiFilter;location?:string;overlap?:string;group?:string;annotationSource?:MultiFilter;workflow?:MultiFilter;job?:MultiFilter;annotationLevel?:MultiFilter;correlatedScanner?:MultiFilter};
export type CoverageRouteFilters={domain?:string;engine?:'deterministic'|'ai'};
export type SettingsSection='overview'|'integrations'|'provenance';
export type AppRoute=
 |{kind:'landing'}
 |{kind:'projects'}
 |{kind:'organization-selector'}
 |{kind:'admin-organizations'}
 |{kind:'organization-members'}
 |{kind:'project';projectId:string;view:ProjectView;target?:string;issue?:string;filters?:IssueRouteFilters|CoverageRouteFilters}
 |{kind:'project-run';projectId:string;target?:string}
 |{kind:'project-progress';projectId:string;requestId?:string;target?:string}
 |{kind:'settings';section:SettingsSection;projectId?:string;target?:string};

const settingsSections=new Set<SettingsSection>(['overview','integrations','provenance']);
const legacySettings:Record<string,SettingsSection>={general:'overview',connections:'integrations',provenance:'provenance'};
const clean=(value:string|null)=>value?.trim()||undefined;
const retainedText=(value:string|null)=>value&&value.trim()?value:undefined;
const safeProject=(value:string|undefined)=>value&&/^[1-9][0-9]*$/.test(value)?value:undefined;
export const safeOpaqueId=(value:string|undefined,max=160)=>value&&value.length<=max&&!/[\u0000-\u001f\u007f\\/]/.test(value)&&!value.includes('..')&&!/%2e|%2f|%5c/i.test(value)?value:undefined;
export const retainTargetForProject=(currentProject:string|undefined,target:string|undefined,destinationProject:string|undefined)=>currentProject===destinationProject?target:undefined;

export function parseAppRoute(hash=location.hash):AppRoute{
 const raw=hash.replace(/^#/,'');
 if(!raw)return{kind:'landing'};
 if(!raw.startsWith('/'))return{kind:'projects'};
 const [pathname,query='']=raw.split('?',2);const parts=pathname.split('/').filter(Boolean).map(decodeURIComponent);const params=new URLSearchParams(query);
 if(parts[0]==='projects'&&parts.length===1)return{kind:'projects'};
 if(parts[0]==='organization-selector')return{kind:'organization-selector'};
 if(parts[0]==='admin'&&parts[1]==='organizations')return{kind:'admin-organizations'};
 if(parts[0]==='organizations'&&parts[1]&&parts[2]==='members')return{kind:'organization-members'};
 if(parts[0]==='settings'&&parts.length<=2){const pathSection=parts[1],legacy=clean(params.get('section'));if(pathSection==='projects'||legacy==='projects')return{kind:'projects'};const candidate=pathSection&&settingsSections.has(pathSection as SettingsSection)?pathSection as SettingsSection:legacy&&legacySettings[legacy];return{kind:'settings',section:candidate||'overview',projectId:safeProject(clean(params.get('project'))),target:safeOpaqueId(clean(params.get('target')))};}
 const projectId=parts[0]==='projects'?safeProject(parts[1]):undefined;
 if(projectId){
  if(parts[2]==='run')return{kind:'project-run',projectId,target:safeOpaqueId(clean(params.get('target')))};
  if(parts[2]==='progress')return{kind:'project-progress',projectId,requestId:safeOpaqueId(clean(params.get('request')),96),target:safeOpaqueId(clean(params.get('target')))};
  const view:ProjectView=parts[2]==='overview'?'overview':parts[2]==='coverage'?'coverage':parts[2]==='report'?'report':'issues';
  const many=(name:string)=>{const values=params.getAll(name).map(value=>value.trim()).filter(Boolean);return values.length>1?values:values[0];};
  const files=params.getAll('file').map(value=>value.trim()).filter(Boolean);
  const coverageDomain=clean(params.get('domain')),coverageEngine=['deterministic','ai'].includes(params.get('engine')||'')?params.get('engine') as 'deterministic'|'ai':undefined;
  const filters=view==='issues'?{query:retainedText(params.get('q')),severity:many('severity'),evidenceState:many('evidenceState'),category:many('category'),scanner:many('scanner'),rule:many('rule'),files:files.length?files:undefined,directory:many('directory'),location:clean(params.get('location')),overlap:clean(params.get('overlap')),group:clean(params.get('group')),annotationSource:many('annotationSource'),workflow:many('workflow'),job:many('job'),annotationLevel:many('annotationLevel'),correlatedScanner:many('correlatedScanner')}:view==='coverage'&&(coverageDomain||coverageEngine)?{domain:coverageDomain,engine:coverageEngine}:undefined;
  return{kind:'project',projectId,view,target:safeOpaqueId(clean(params.get('target'))),issue:view==='issues'?safeOpaqueId(clean(params.get('issue'))):undefined,filters};
 }
 return{kind:'projects'};
}

export function routeHash(route:AppRoute){
 if(route.kind==='landing')return'#';if(route.kind==='projects')return'#/projects';if(route.kind==='organization-selector')return'#/organization-selector';if(route.kind==='admin-organizations')return'#/admin/organizations';if(route.kind==='organization-members')return'#/organizations/current/members';
 if(route.kind==='settings'){const params=new URLSearchParams();if(route.projectId)params.set('project',route.projectId);if(route.target)params.set('target',route.target);return`#/settings/${route.section}${params.size?'?'+params:''}`;}
 if(route.kind==='project-run'){const params=new URLSearchParams();if(route.target)params.set('target',route.target);return`#/projects/${encodeURIComponent(route.projectId)}/run${params.size?'?'+params:''}`;}
 if(route.kind==='project-progress'){const params=new URLSearchParams();if(route.requestId)params.set('request',route.requestId);if(route.target)params.set('target',route.target);return`#/projects/${encodeURIComponent(route.projectId)}/progress${params.size?'?'+params:''}`;}
 const suffix=`/${route.view}`;const params=new URLSearchParams();if(route.target)params.set('target',route.target);if(route.issue)params.set('issue',route.issue);if(route.filters&&['issues','coverage'].includes(route.view)){const names:Record<string,string>={query:'q',severity:'severity',category:'category',scanner:'scanner',rule:'rule',files:'file',directory:'directory',location:'location',overlap:'overlap',group:'group'};Object.entries(route.filters).forEach(([key,value])=>{const name=names[key]||key;if(Array.isArray(value))value.forEach(item=>params.append(name,item));else if(value)params.set(name,String(value));});}
 return`#/projects/${encodeURIComponent(route.projectId)}${suffix}${params.size?'?'+params:''}`;
}

const appRouteStateKey='analysisAppRoute';
type AppRouteHistoryState={current:string;previous?:string};
function routeHistoryState(value:unknown):AppRouteHistoryState|undefined{
 if(!value||typeof value!=='object')return undefined;
 const candidate=(value as Record<string,unknown>)[appRouteStateKey];
 if(!candidate||typeof candidate!=='object')return undefined;
 const current=(candidate as Record<string,unknown>).current,previous=(candidate as Record<string,unknown>).previous;
 return typeof current==='string'&&(!previous||typeof previous==='string')?{current,previous:previous as string|undefined}:undefined;
}
function nextHistoryState(nextHash:string,replace:boolean){
 const existing=history.state&&typeof history.state==='object'?history.state:{};
 const tracked=routeHistoryState(existing);
 return{...existing,[appRouteStateKey]:{current:nextHash,previous:replace&&tracked?.current===location.hash?tracked.previous:location.hash||'#'}};
}

export function navigateAppHash(nextHash:string,{preserveScroll=false,replace=false}:{preserveScroll?:boolean;replace?:boolean}={}){
 const x=window.scrollX,y=window.scrollY;
 if(location.hash===nextHash)return;
 history[replace?'replaceState':'pushState'](nextHistoryState(nextHash,replace),'',nextHash);
 window.dispatchEvent(new Event('hashchange'));
 if(preserveScroll){
  const restore=()=>window.scrollTo(x,y);
  restore();requestAnimationFrame(()=>{restore();requestAnimationFrame(restore);});
 }else window.scrollTo(0,0);
}

export function syncAppHash(nextHash:string){
 if(location.hash===nextHash)return;
 const x=window.scrollX,y=window.scrollY,restore=()=>window.scrollTo(x,y);
 history.replaceState(nextHistoryState(nextHash,true),'',nextHash);
 restore();requestAnimationFrame(()=>{restore();requestAnimationFrame(restore);});
}

let backNavigationPending=false;

export function navigateBackOr(fallbackHash:string,{preserveScroll=false,previousMatches}:{preserveScroll?:boolean;previousMatches?:(previousHash:string)=>boolean}={}){
 if(backNavigationPending)return true;
 const tracked=routeHistoryState(history.state);
 if(tracked?.current===location.hash&&tracked.previous&&(tracked.previous===fallbackHash||previousMatches?.(tracked.previous))){
  if(!preserveScroll){
   window.addEventListener('hashchange',()=>{const reset=()=>window.scrollTo(0,0);reset();requestAnimationFrame(()=>{reset();requestAnimationFrame(reset);});},{once:true});
  }
  backNavigationPending=true;
  const timeout=window.setTimeout(()=>{backNavigationPending=false;},1000);
  window.addEventListener('hashchange',()=>{window.clearTimeout(timeout);backNavigationPending=false;},{once:true});
  history.back();return true;
 }
 navigateAppHash(fallbackHash,{preserveScroll,replace:true});
 return false;
}

export function isWorkspaceRoute(hash=location.hash){return parseAppRoute(hash).kind!=='landing';}

export function isProjectRunOrigin(previousHash:string,projectId:string){
 const previous=parseAppRoute(previousHash);
 return previous.kind==='projects'||(previous.kind==='settings'&&(!previous.projectId||previous.projectId===projectId))||((previous.kind==='project'||previous.kind==='project-progress')&&previous.projectId===projectId);
}
