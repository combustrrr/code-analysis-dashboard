import {parseDocument} from 'yaml';

export const REPO_POLICY_PATH='.code-analysis.yml';
export const REPO_POLICY_SCHEMA='repo-policy-v1';
export const RESOLVED_POLICY_SCHEMA='scanner-policy-resolution-v1';
export const MAX_REPO_POLICY_BYTES=32768;

const ID=/^[a-z0-9][a-z0-9_.-]{0,127}$/;
const DATE=/^(\d{4})-(\d{2})-(\d{2})$/;
const SAFE_PATH=/^(?!\/)(?!.*(?:^|\/)\.\.(?:\/|$))[A-Za-z0-9._/*?-]+$/;
const SEVERITIES=new Set(['info','low','medium','high','critical']);
const POLICY_KEYS=new Set(['schema_version','disabled_scanners','enabled_scanners','scanner_options','pr_diff_ratchet']);
const DISABLED_KEYS=new Set(['scanner_id','reason','expires_at']);
const OPTION_KEYS=new Set(['paths','exclude_paths','severity_threshold']);
const RATCHET_KEYS=new Set(['enabled','mode','severity_threshold','exclude_paths','reason']);
const lexical=(left,right)=>String(left).localeCompare(String(right),'en');
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const exact=(value,keys)=>object(value)&&Object.keys(value).every(key=>keys.has(key));

function validDate(value){
  const match=DATE.exec(value||'');
  if(!match)return false;
  const date=new Date(`${value}T00:00:00.000Z`);
  return !Number.isNaN(date.valueOf())&&date.toISOString().slice(0,10)===value;
}

function pathList(value){
  return Array.isArray(value)&&value.length<=100&&new Set(value).size===value.length&&value.every(path=>typeof path==='string'&&path.length<=512&&SAFE_PATH.test(path)&&!/[;&|$`<>()[\]{}!\\\u0000-\u001f\u007f]/.test(path));
}

function normalizeOptions(value){
  if(!exact(value,OPTION_KEYS)||Object.keys(value).length===0)throw new TypeError('Scanner options must use only reviewed path and severity fields.');
  if(value.paths!==undefined&&!pathList(value.paths))throw new TypeError('Scanner paths must be unique, bounded repository-relative patterns.');
  if(value.exclude_paths!==undefined&&!pathList(value.exclude_paths))throw new TypeError('Scanner exclude_paths must be unique, bounded repository-relative patterns.');
  if(value.severity_threshold!==undefined&&!SEVERITIES.has(value.severity_threshold))throw new TypeError('Scanner severity_threshold is invalid.');
  return Object.fromEntries(Object.entries(value).map(([key,item])=>[key,Array.isArray(item)?[...item].sort(lexical):item]).sort(([left],[right])=>lexical(left,right)));
}

function normalizeRatchet(value){
  const fallback={enabled:false,mode:'advisory',severity_threshold:'high',exclude_paths:[],reason:null};
  if(value===undefined)return fallback;
  if(!exact(value,RATCHET_KEYS)||Object.keys(value).length!==RATCHET_KEYS.size||typeof value.enabled!=='boolean'||!['advisory','enforcing'].includes(value.mode)||!SEVERITIES.has(value.severity_threshold)||!pathList(value.exclude_paths))throw new TypeError('PR diff ratchet must use the strict reviewed policy fields.');
  if(value.enabled&&(typeof value.reason!=='string'||value.reason.trim()!==value.reason||value.reason.length<8||value.reason.length>500)||!value.enabled&&value.reason!==undefined&&value.reason!==null)throw new TypeError('An enabled PR diff ratchet needs a bounded audit reason.');
  return{enabled:value.enabled,mode:value.mode,severity_threshold:value.severity_threshold,exclude_paths:[...value.exclude_paths].sort(lexical),reason:value.enabled?value.reason:null};
}

export function parseRepoPolicy(text,{present=text!==undefined}={}){
  if(!present)return{schema_version:REPO_POLICY_SCHEMA,disabled_scanners:[],enabled_scanners:[],scanner_options:{},pr_diff_ratchet:normalizeRatchet()};
  if(typeof text!=='string'||new TextEncoder().encode(text).byteLength>MAX_REPO_POLICY_BYTES)throw new TypeError(`${REPO_POLICY_PATH} must be UTF-8 text no larger than ${MAX_REPO_POLICY_BYTES} bytes.`);
  const document=parseDocument(text,{schema:'core',uniqueKeys:true,customTags:[]});
  if(document.errors.length)throw new TypeError(`${REPO_POLICY_PATH} is invalid YAML: ${document.errors[0].message}`);
  let value;try{value=document.toJS({maxAliasCount:0,mapAsMap:false});}catch(error){throw new TypeError(`${REPO_POLICY_PATH} cannot contain aliases: ${error.message}`);}
  if(!exact(value,POLICY_KEYS)||value.schema_version!==REPO_POLICY_SCHEMA)throw new TypeError(`${REPO_POLICY_PATH} must be a strict ${REPO_POLICY_SCHEMA} document.`);
  const disabled=value.disabled_scanners??[],enabled=value.enabled_scanners??[],options=value.scanner_options??{};
  if(!Array.isArray(disabled)||disabled.length>158||!Array.isArray(enabled)||enabled.length>158||!object(options)||Object.keys(options).length>158)throw new TypeError('Repository scanner policy collections are invalid or oversized.');
  const seenDisabled=new Set(),normalizedDisabled=disabled.map(row=>{
    if(!exact(row,DISABLED_KEYS)||!ID.test(row.scanner_id||'')||typeof row.reason!=='string'||row.reason.trim().length<8||row.reason.length>500||row.reason!==row.reason.trim()||row.expires_at!==undefined&&!validDate(row.expires_at)||seenDisabled.has(row.scanner_id))throw new TypeError('Every disabled scanner needs a unique scanner_id, an audit reason, and an optional valid ISO date.');
    seenDisabled.add(row.scanner_id);return{scanner_id:row.scanner_id,reason:row.reason,...(row.expires_at?{expires_at:row.expires_at}:{})};
  }).sort((left,right)=>lexical(left.scanner_id,right.scanner_id));
  if(new Set(enabled).size!==enabled.length||enabled.some(id=>!ID.test(id))||enabled.some(id=>seenDisabled.has(id)))throw new TypeError('Enabled scanner IDs must be unique and cannot also be disabled.');
  const scannerOptions={};for(const [id,row] of Object.entries(options).sort(([left],[right])=>lexical(left,right))){if(!ID.test(id))throw new TypeError('Scanner option IDs are invalid.');scannerOptions[id]=normalizeOptions(row);}
  return{schema_version:REPO_POLICY_SCHEMA,disabled_scanners:normalizedDisabled,enabled_scanners:[...enabled].sort(lexical),scanner_options:scannerOptions,pr_diff_ratchet:normalizeRatchet(value.pr_diff_ratchet)};
}

function toolMap(portfolio,channels){
  const channelIds=new Set(channels.map(row=>row.id)),result=new Map();
  for(const tool of portfolio.tools||[]){const channel=tool.channel||(channelIds.has(`ext-${tool.tool_id}`)?`ext-${tool.tool_id}`:null);if(channel&&channelIds.has(channel))result.set(tool.tool_id,{...tool,channel});}
  const mappedChannels=new Set([...result.values()].map(tool=>tool.channel));
  for(const channel of channelIds)if(!mappedChannels.has(channel))result.set(channel,{tool_id:channel,channel,engine_type:'deterministic'});
  return result;
}

function allowedOptions(tool){
  if(tool.engine_type&&tool.engine_type!=='deterministic')return new Set();
  const allowed=new Set(['paths','exclude_paths']);
  if(['security_sast','security_secrets','security_iac','code_quality'].includes(tool.target_domain))allowed.add('severity_threshold');
  return allowed;
}

export async function resolveScannerPolicy({text,present,channels,portfolio,mandatory_channels=[],groups=[],organization={},repository_private=false,evaluation_date=new Date().toISOString().slice(0,10),sha256}){
  if(!validDate(evaluation_date)||typeof sha256!=='function')throw new TypeError('Scanner policy resolution needs a valid UTC date and digest function.');
  const policy=parseRepoPolicy(text,{present}),tools=toolMap(portfolio,channels),referenced=new Set([...policy.enabled_scanners,...policy.disabled_scanners.map(row=>row.scanner_id),...Object.keys(policy.scanner_options)]);
  for(const id of referenced)if(!tools.has(id))throw new TypeError(`Repository policy references unknown or non-executable scanner ${id}.`);
  for(const [id,value] of Object.entries(policy.scanner_options)){
    const allowed=allowedOptions(tools.get(id)),rejected=Object.keys(value).filter(key=>!allowed.has(key));
    if(rejected.length)throw new TypeError(`Repository policy option ${rejected[0]} is not allowlisted for scanner ${id}.`);
  }
  const mandatory=new Set(mandatory_channels),disabled=new Map(policy.disabled_scanners.map(row=>[tools.get(row.scanner_id).channel,row])),enabled=new Map(policy.enabled_scanners.map(id=>[tools.get(id).channel,id])),options=new Map(Object.entries(policy.scanner_options).map(([id,value])=>[tools.get(id).channel,value]));
  const decisions=[];
  const resolvedChannels=channels.map(row=>{
    const tool=[...tools.values()].find(value=>value.channel===row.id),suppression=disabled.get(row.id),expired=Boolean(suppression?.expires_at&&suppression.expires_at<evaluation_date),orgLocked=mandatory.has(row.id),quarantined=row.blocker==='quarantine',forced=enabled.has(row.id),option=options.get(row.id),next={...row,org_locked:orgLocked,policy_options:option||null};
    let decision='auto_detected',reason=row.reason||'Selected by repository profiling and catalog applicability.';
    if(quarantined){decision='guardrail_quarantined';reason=row.reason;next.selectable=false;next.default_selected=false;}
    else if(suppression&&expired){decision='suppression_expired';reason=`Suppression expired on ${suppression.expires_at}; scanner failed open to its detected state.`;}
    else if(suppression&&orgLocked){decision='org_locked';reason='Organization guardrail requires this scanner; the repository suppression was ignored.';if(next.selectable)next.default_selected=true;}
    else if(suppression){decision='repo_disabled';reason=suppression.reason;next.status='POLICY_DISABLED';next.selectable=false;next.default_selected=false;}
    else if(forced&&row.blocker==='capability'){decision='repo_force_enabled';reason='Repository policy force-enabled this scanner for a non-standard layout.';next.status='READY';next.selectable=true;next.default_selected=true;}
    else if(forced&&!row.selectable){decision='guardrail_blocked';reason=`Repository force-enable could not bypass ${row.blocker||'a platform guardrail'}.`;}
    else if(forced){decision='repo_force_enabled';reason='Repository policy explicitly enabled this applicable scanner.';next.default_selected=true;}
    else if(orgLocked){decision='org_locked';reason='Organization mandatory baseline scanner.';if(next.selectable)next.default_selected=true;}
    if(option)reason=`${reason} Reviewed scanner options are attached to the immutable plan.`;
    next.policy_decision=decision;next.policy_reason=reason;next.policy_scanner_id=tool?.tool_id||null;next.policy_expires_at=suppression?.expires_at||null;next.reason=reason;
    decisions.push({scanner_id:tool?.tool_id||row.id,channel:row.id,decision,reason,org_locked:orgLocked,expires_at:suppression?.expires_at||null,options:option||null});
    return next;
  });
  for(const group of groups){
    const members=resolvedChannels.filter(row=>group.includes(row.id));
    if(members.some(row=>row.selectable)&&!members.every(row=>row.selectable))throw new TypeError(`Repository policy would create an incomplete shared producer lane: ${group.join(', ')}.`);
  }
  const source={path:REPO_POLICY_PATH,state:present?'valid':'absent',digest:present?await sha256(text):null,schema_version:present?REPO_POLICY_SCHEMA:null};
  return{channels:resolvedChannels,policy:{schema_version:RESOLVED_POLICY_SCHEMA,evaluation_date,source,repository_private,organization:{revision:Number(organization.revision||0),mandatory_channels:[...mandatory].sort(lexical),private_repo_usage_tiers:[...(organization.private_repo_usage_tiers||[])].sort(lexical),ai_default_enabled:organization.ai_default_enabled===true},overrides:policy,decisions:decisions.sort((left,right)=>lexical(left.channel,right.channel))}};
}

export function validateRequestedPolicyChannels(channels,requested){
  const selected=new Set(requested),missing=channels.filter(row=>row.org_locked&&row.selectable&&!selected.has(row.id));
  if(missing.length)throw new TypeError(`Organization-locked scanners cannot be disabled: ${missing.map(row=>row.id).join(', ')}`);
}
