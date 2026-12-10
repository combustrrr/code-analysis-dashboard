import {PricingUnavailableError, resolveModelPricing} from './model-pricing.mjs';

const encoder = new TextEncoder(), decoder = new TextDecoder();
const ID = /^[A-Za-z0-9][A-Za-z0-9_.:@/-]{0,127}$/;
const SCANNER = /^[a-z0-9][a-z0-9_.-]{0,127}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const SHA = /^[0-9a-f]{40}$/;
const PILOT_PROMPT_VERSION = 'read-only-reviewer-v1';
const PILOT_PROMPT = 'You are a read-only application security reviewer. Return only ai-finding-batch-v1 JSON. Do not claim deterministic proof. Use only supplied redacted context.';
const PILOT_RESPONSE_LIMIT = 512 * 1024;
const PILOT_PROVIDER_TIMEOUT_MS = 30_000;
const USD_SCALE = 1_000_000_000;
const PILOT_FINDING_SCHEMA = {
  type:'object', additionalProperties:false,
  required:['rule_id','category','severity','confidence','file_path','start_line','end_line','title','evidence','remediation','provenance'],
  properties:{
    rule_id:{type:'string',pattern:'^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$'},
    category:{type:'string',enum:['SECURITY','QUALITY','DEPENDENCY','SECRET','ARCHITECTURE','RELIABILITY','ACCESSIBILITY','PERFORMANCE']},
    severity:{type:'string',enum:['CRITICAL','HIGH','MEDIUM','LOW','INFO']},
    confidence:{type:'number',minimum:0,maximum:1},
    file_path:{type:'string',minLength:1,maxLength:1024,pattern:'^(?!/)(?![A-Za-z]:/)(?!.*(?:^|/)\\.\\.(?:/|$))(?!.*\\\\)[^\\u0000-\\u001f]+$'},
    start_line:{type:'integer',minimum:1,maximum:10000000},
    end_line:{type:'integer',minimum:1,maximum:10000000},
    title:{type:'string',minLength:1,maxLength:200},
    evidence:{type:'string',minLength:1,maxLength:4000},
    remediation:{type:'string',minLength:1,maxLength:4000},
    provenance:{const:'ai_agent'},
  },
};
const PILOT_RESPONSE_SCHEMA = {
  type:'object', additionalProperties:false, required:['schema_version','findings'],
  properties:{
    schema_version:{const:'ai-finding-batch-v1'},
    findings:{type:'array',maxItems:50,items:PILOT_FINDING_SCHEMA},
  },
};
const json = (value, status = 200) => Response.json(value, {status, headers:{'Cache-Control':'no-store'}});
const lexical = (left, right) => String(left).localeCompare(String(right));
const stable = value => Array.isArray(value)
  ? `[${value.map(stable).join(',')}]`
  : value && typeof value === 'object'
    ? `{${Object.keys(value).sort(lexical).map(key => `${JSON.stringify(key)}:${stable(value[key])}`).join(',')}}`
    : JSON.stringify(value);
const b64 = bytes => {
  let value = btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_');
  while (value.endsWith('=')) value = value.slice(0,-1);
  return value;
};
const unb64 = value => Uint8Array.from(atob(value.replaceAll('-','+').replaceAll('_','/') + '='.repeat((4-value.length%4)%4)), character => character.charCodeAt(0));
const hex = bytes => [...bytes].map(value => value.toString(16).padStart(2,'0')).join('');
const sha256 = async value => hex(new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(value))));
const exact = (value, allowed) => value && typeof value === 'object' && !Array.isArray(value)
  && Object.keys(value).every(key => allowed.includes(key));
const timestamp = () => new Date(Date.now()).toISOString();
const slot = body => `vault:${body.repo_id}:${body.scanner_id}`;

function validPilotContext(context, body) {
  if (!exact(context,['schema_version','request_id','repo_id','repository','branch_name','pr_number','head_sha','agent_id','task','findings','code_windows','logs'])
      || context.schema_version !== 'agent-context-v1' || context.repo_id !== body.repo_id
      || !ID.test(context.request_id || '') || !/^[A-Za-z0-9_.-]{1,100}\/[A-Za-z0-9_.-]{1,100}$/.test(context.repository || '')
      || typeof context.branch_name !== 'string' || context.branch_name.length < 1 || context.branch_name.length > 255
      || !Number.isSafeInteger(context.pr_number) || context.pr_number < 0 || !SHA.test(context.head_sha || '')
      || context.agent_id !== 'security-reviewer' || !['finding_review','architecture_review','remediation_review'].includes(context.task)
      || !Array.isArray(context.findings) || context.findings.length > 50
      || !Array.isArray(context.code_windows) || context.code_windows.length > 50
      || !Array.isArray(context.logs) || context.logs.length > 20) return false;
  let serialized;
  try { serialized = JSON.stringify(context); } catch { return false; }
  if (encoder.encode(serialized).byteLength > 64 * 1024) return false;
  // Defense in depth after the Python DLP gate.  The broker does not attempt to
  // redact: suspicious outbound material is rejected before a provider call.
  return !/(-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9_]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}|\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}|\bAKIA[0-9A-Z]{16}|["']?(?:authorization|cookie)["']?\s*[:=])/i.test(serialized);
}

function validatePilotRequest(body) {
  const allowed=['schema_version','tenant_id','reservation_id','repo_id','scanner_id','model','attempt','prompt_version','prompt_tokens_budget','completion_tokens_budget','retry_codes','context'];
  return exact(body,allowed) && body.schema_version === 'ai-pilot-invocation-v1'
    && ID.test(body.tenant_id || '') && UUID.test(body.reservation_id || '')
    && Number.isSafeInteger(body.repo_id) && body.repo_id > 0 && body.scanner_id === 'governed-ai-reviewer'
    && ID.test(body.model || '') && [1,2].includes(body.attempt) && body.prompt_version === PILOT_PROMPT_VERSION
    && Number.isSafeInteger(body.prompt_tokens_budget) && body.prompt_tokens_budget > 0
    && Number.isSafeInteger(body.completion_tokens_budget) && body.completion_tokens_budget > 0
    && body.completion_tokens_budget <= 4096 && Array.isArray(body.retry_codes) && body.retry_codes.length <= 20
    && body.retry_codes.every(code=>typeof code === 'string' && /^[a-z0-9_]{1,96}$/.test(code))
    && validPilotContext(body.context,body);
}

export function reviewedProviderUrl(env) {
  let url;
  try { url = new URL(env.AI_REVIEWER_PROVIDER_URL || ''); } catch { throw new Error('provider_configuration_invalid'); }
  const hosts=String(env.AI_REVIEWER_PROVIDER_HOSTS || '').split(',').map(value=>value.trim().toLowerCase()).filter(Boolean);
  if(url.protocol!=='https:'||url.username||url.password||url.search||url.hash||!hosts.includes(url.hostname.toLowerCase()))throw new Error('provider_configuration_invalid');
  return url;
}

async function boundedProviderJson(response) {
  const declared=response.headers.get('Content-Length');
  if(declared!==null){
    const length=Number(declared);
    if(!Number.isSafeInteger(length)||length<0)throw new Error('provider_response_invalid');
    if(length>PILOT_RESPONSE_LIMIT){
      try{await response.body?.cancel('provider_response_too_large');}catch{}
      throw new Error('provider_response_too_large');
    }
  }
  if(!response.body)throw new Error('provider_response_invalid');
  const reader=response.body.getReader(),chunks=[];
  let total=0;
  try{
    while(true){
      const {done,value}=await reader.read();
      if(done)break;
      total+=value.byteLength;
      if(total>PILOT_RESPONSE_LIMIT){
        try{await reader.cancel('provider_response_too_large');}catch{}
        throw new Error('provider_response_too_large');
      }
      chunks.push(value);
    }
  }finally{reader.releaseLock();}
  const raw=new Uint8Array(total);
  let offset=0;
  for(const chunk of chunks){raw.set(chunk,offset);offset+=chunk.byteLength;}
  try{return JSON.parse(decoder.decode(raw));}catch{throw new Error('provider_response_invalid');}
}
const publicVault = row => ({
  schema_version:'byok-key-metadata-v1', tenant_id:row.tenant_id, repo_id:row.repo_id,
  scanner_id:row.scanner_id, key_version:row.key_version, status:row.status,
  masked:`****${row.last4}`, last4:row.last4, fingerprint:row.fingerprint,
  created_at:row.created_at, rotated_at:row.rotated_at || null, revoked_at:row.revoked_at || null,
});
const withoutCiphertext = row => {
  const {credential_ciphertext, credential_iv, wrapped_dek, dek_iv, ...metadata} = row;
  return metadata;
};

export class VaultCryptoError extends Error {
  constructor(reason) { super(reason); this.reason = reason; }
}

function validateScope(value) {
  if (!ID.test(value?.tenant_id || '') || !Number.isSafeInteger(value?.repo_id) || value.repo_id <= 0
      || !SCANNER.test(value?.scanner_id || '') || !Number.isSafeInteger(value?.key_version)
      || value.key_version <= 0) throw new VaultCryptoError('invalid_vault_scope');
  return {tenant_id:value.tenant_id, repo_id:value.repo_id, scanner_id:value.scanner_id, key_version:value.key_version};
}

function rootBytes(secret) {
  try {
    const bytes = unb64(secret || '');
    if (bytes.byteLength !== 32) throw new Error();
    return bytes;
  } catch { throw new VaultCryptoError('vault_key_unavailable'); }
}

function aad(scope, purpose) {
  return encoder.encode(stable({schema_version:'byok-aad-v1', ...validateScope(scope), purpose}));
}

export async function encryptCredential(scope, credential, rootSecret) {
  if (typeof credential !== 'string' || credential.length < 8 || encoder.encode(credential).byteLength > 8192) {
    throw new VaultCryptoError('invalid_credential');
  }
  const root = await crypto.subtle.importKey('raw', rootBytes(rootSecret), 'AES-GCM', false, ['encrypt']);
  const dekBytes = crypto.getRandomValues(new Uint8Array(32));
  const dek = await crypto.subtle.importKey('raw', dekBytes, 'AES-GCM', false, ['encrypt']);
  const credentialIv = crypto.getRandomValues(new Uint8Array(12));
  const dekIv = crypto.getRandomValues(new Uint8Array(12));
  const credentialCiphertext = new Uint8Array(await crypto.subtle.encrypt(
    {name:'AES-GCM', iv:credentialIv, additionalData:aad(scope,'credential')}, dek, encoder.encode(credential),
  ));
  const wrappedDek = new Uint8Array(await crypto.subtle.encrypt(
    {name:'AES-GCM', iv:dekIv, additionalData:aad(scope,'dek')}, root, dekBytes,
  ));
  return {
    credential_ciphertext:b64(credentialCiphertext), credential_iv:b64(credentialIv),
    wrapped_dek:b64(wrappedDek), dek_iv:b64(dekIv), last4:[...credential].slice(-4).join(''),
    fingerprint:(await sha256(stable([b64(wrappedDek), b64(credentialCiphertext)]))).slice(0,32),
  };
}

export async function decryptCredential(scope, record, rootSecret) {
  try {
    const root = await crypto.subtle.importKey('raw', rootBytes(rootSecret), 'AES-GCM', false, ['decrypt']);
    const dekBytes = await crypto.subtle.decrypt(
      {name:'AES-GCM', iv:unb64(record.dek_iv), additionalData:aad(scope,'dek')}, root, unb64(record.wrapped_dek),
    );
    const dek = await crypto.subtle.importKey('raw', dekBytes, 'AES-GCM', false, ['decrypt']);
    const plaintext = await crypto.subtle.decrypt(
      {name:'AES-GCM', iv:unb64(record.credential_iv), additionalData:aad(scope,'credential')},
      dek, unb64(record.credential_ciphertext),
    );
    return decoder.decode(plaintext);
  } catch (error) {
    if (error instanceof VaultCryptoError && error.reason === 'vault_key_unavailable') throw error;
    throw new VaultCryptoError('credential_authentication_failed');
  }
}

function validateVaultRequest(body, operation) {
  const allowed = ['schema_version','tenant_id','repo_id','scanner_id', ...(operation === 'status' || operation === 'revoke' ? [] : ['credential'])];
  if (!exact(body, allowed) || body.schema_version !== 'byok-key-operation-v1'
      || !ID.test(body.tenant_id || '') || !Number.isSafeInteger(body.repo_id) || body.repo_id <= 0
      || !SCANNER.test(body.scanner_id || '') || ((operation === 'set' || operation === 'rotate')
        && (typeof body.credential !== 'string' || body.credential.length < 8))) return false;
  return true;
}

function parseUsd(value, name) {
  if (typeof value !== 'string' || !/^(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{1,9})?$/.test(value)) throw new Error(`${name}_invalid`);
  const [whole, fraction = ''] = value.split('.');
  const nano = Number(whole) * USD_SCALE + Number(fraction.padEnd(9,'0'));
  if (!Number.isSafeInteger(nano) || nano <= 0) throw new Error(`${name}_invalid`);
  return nano;
}

function usd(nano) {
  const whole = Math.floor(nano / USD_SCALE), fraction = String(nano % USD_SCALE).padStart(9,'0');
  return `${whole}.${fraction}`;
}

function parsePositiveInteger(value, name) {
  const parsed = Number(value);
  if (!Number.isSafeInteger(parsed) || parsed <= 0) throw new Error(`${name}_invalid`);
  return parsed;
}

export function budgetLimits(env) {
  return {
    scan:{cost:parseUsd(env.MAX_SCAN_COST_USD,'max_scan_cost'), tokens:parsePositiveInteger(env.MAX_SCAN_TOKENS,'max_scan_tokens')},
    scanner_scan:{cost:parseUsd(env.MAX_SCANNER_SCAN_COST_USD,'max_scanner_scan_cost'), tokens:parsePositiveInteger(env.MAX_SCANNER_SCAN_TOKENS,'max_scanner_scan_tokens')},
    scanner_day:{cost:parseUsd(env.MAX_SCANNER_DAILY_COST_USD,'max_scanner_daily_cost'), tokens:parsePositiveInteger(env.MAX_SCANNER_DAILY_TOKENS,'max_scanner_daily_tokens')},
    scanner_month:{cost:parseUsd(env.MAX_SCANNER_MONTHLY_COST_USD,'max_scanner_monthly_cost'), tokens:parsePositiveInteger(env.MAX_SCANNER_MONTHLY_TOKENS,'max_scanner_monthly_tokens')},
  };
}

const emptyAggregate = () => ({reserved_nano_usd:0, settled_nano_usd:0, reserved_tokens:0, settled_tokens:0});
const committedCost = row => row.reserved_nano_usd + row.settled_nano_usd;
const committedTokens = row => row.reserved_tokens + row.settled_tokens;
function validateReservation(body) {
  const allowed = ['schema_version','tenant_id','reservation_id','scan_id','repo_id','branch','pr_number','scanner_id','model','prompt_tokens','completion_tokens'];
  return exact(body, allowed) && body.schema_version === 'ai-budget-reservation-v1'
    && ID.test(body.tenant_id || '') && UUID.test(body.reservation_id || '') && ID.test(body.scan_id || '')
    && Number.isSafeInteger(body.repo_id) && body.repo_id > 0 && typeof body.branch === 'string'
    && body.branch.length > 0 && body.branch.length <= 255 && !/[\u0000-\u001f\u007f]/.test(body.branch)
    && Number.isSafeInteger(body.pr_number) && body.pr_number >= 0 && SCANNER.test(body.scanner_id || '')
    && ID.test(body.model || '') && Number.isSafeInteger(body.prompt_tokens) && body.prompt_tokens >= 0
    && Number.isSafeInteger(body.completion_tokens) && body.completion_tokens >= 0
    && body.prompt_tokens + body.completion_tokens > 0;
}

function aggregateDescriptors(body, at, limits) {
  const date = new Date(at), day = date.toISOString().slice(0,10), month = day.slice(0,7);
  return [
    {key:`budget:aggregate:scan:${body.repo_id}:${body.scan_id}`, name:'scan', limit:limits.scan},
    {key:`budget:aggregate:scan-scanner:${body.repo_id}:${body.scan_id}:${body.scanner_id}`, name:'scanner_scan', limit:limits.scanner_scan},
    {key:`budget:aggregate:day:${body.scanner_id}:${day}`, name:'scanner_day', limit:limits.scanner_day},
    {key:`budget:aggregate:month:${body.scanner_id}:${month}`, name:'scanner_month', limit:limits.scanner_month},
  ];
}

function publicReservation(row, duplicate = false) {
  return {
    schema_version:'ai-budget-result-v1', reservation_id:row.reservation_id, status:row.status,
    denial_reason:row.denial_reason || null, duplicate, scan_id:row.scan_id, repo_id:row.repo_id,
    branch:row.branch, pr_number:row.pr_number, scanner_id:row.scanner_id, model:row.model,
    prompt_tokens:row.prompt_tokens, completion_tokens:row.completion_tokens,
    estimated_usd:row.estimated_nano_usd == null ? null : usd(row.estimated_nano_usd),
    actual_usd:row.actual_nano_usd == null ? null : usd(row.actual_nano_usd),
    pricing_revision:row.pricing_revision || null, created_at:row.created_at,
    settled_at:row.settled_at || null, released_at:row.released_at || null,
  };
}

async function appendLedger(storage, event, row, extra = {}) {
  const sequence = Number(await storage.get('ledger:sequence') || 0) + 1;
  await storage.put('ledger:sequence', sequence);
  const entry = {
    schema_version:'ai-cost-ledger-v1', sequence, event, at:timestamp(), tenant_id:row.tenant_id,
    reservation_id:row.reservation_id, scan_id:row.scan_id, repo_id:row.repo_id, branch:row.branch,
    pr_number:row.pr_number, scanner_id:row.scanner_id, model:row.model,
    prompt_tokens:extra.prompt_tokens ?? row.prompt_tokens,
    completion_tokens:extra.completion_tokens ?? row.completion_tokens,
    estimated_usd:row.estimated_nano_usd == null ? null : usd(row.estimated_nano_usd),
    actual_usd:extra.actual_nano_usd == null ? null : usd(extra.actual_nano_usd),
    pricing_revision:row.pricing_revision || null, reason:extra.reason || row.denial_reason || null,
  };
  await storage.put(`ledger:${String(sequence).padStart(16,'0')}`, entry);
  return entry;
}

export class AiGovernanceStore {
  constructor(state, env) { this.state = state; this.env = env; }
  transact(fn) { return this.state.storage.transaction(storage => fn(storage)); }

  async fetch(request) {
    if (request.method !== 'POST') return json({error:'not_found'},404);
    let body; try { body = await request.json(); } catch { return json({error:'invalid_request'},400); }
    if (!ID.test(body?.tenant_id || '')) return json({error:'invalid_request'},400);
    const tenantBound = await this.transact(async storage => {
      const existing = await storage.get('tenant:identity');
      if (existing && existing !== body.tenant_id) return false;
      if (!existing) await storage.put('tenant:identity',body.tenant_id);
      return true;
    });
    if (!tenantBound) return json({error:'tenant_identity_conflict'},409);
    const path = new URL(request.url).pathname;
    if (path.startsWith('/vault/')) return this.vault(path.slice('/vault/'.length), body);
    if (path.startsWith('/budget/')) return this.budget(path.slice('/budget/'.length), body);
    if (path === '/pilot/invoke') return this.pilot(body);
    return json({error:'not_found'},404);
  }

  async pilot(body) {
    if(!validatePilotRequest(body))return json({error:'invalid_request'},400);
    const reservationKey=`budget:reservation:${body.reservation_id}`, invocationKey=`pilot:invocation:${body.reservation_id}:${body.attempt}`;
    const claim=await this.transact(async storage=>{
      const reservation=await storage.get(reservationKey);
      if(!reservation||reservation.tenant_id!==body.tenant_id)return{error:'reservation_not_found',status:404};
      if(reservation.status!=='reserved')return{error:'reservation_not_active',status:409};
      if(reservation.repo_id!==body.repo_id||reservation.scanner_id!==body.scanner_id||reservation.model!==body.model
          ||reservation.branch!==body.context.branch_name||reservation.pr_number!==body.context.pr_number)return{error:'reservation_scope_mismatch',status:409};
      const prior=await storage.get(invocationKey);
      if(prior)return{error:'provider_attempt_already_claimed',status:409};
      const attempts=await storage.list({prefix:`pilot:invocation:${body.reservation_id}:`});
      const promptBudget=[...attempts.values()].reduce((sum,row)=>sum+(row.prompt_tokens_budget||0),0)+body.prompt_tokens_budget;
      const completionBudget=[...attempts.values()].reduce((sum,row)=>sum+(row.completion_tokens_budget||0),0)+body.completion_tokens_budget;
      if(promptBudget>reservation.prompt_tokens||completionBudget>reservation.completion_tokens)return{error:'provider_attempt_exceeds_reservation',status:409};
      await storage.put(invocationKey,{status:'in_progress',attempt:body.attempt,prompt_tokens_budget:body.prompt_tokens_budget,
        completion_tokens_budget:body.completion_tokens_budget,created_at:timestamp()});
      return{reservation};
    });
    if(claim.error)return json({error:claim.error},claim.status);
    try{
      const promptHash=await sha256(PILOT_PROMPT);
      let output,usage,provider;
      if(this.env.AI_REVIEWER_PROVIDER_MODE==='fixture'){
        const window=body.context.code_windows[0],prior=body.context.findings[0],file=window?.file_path||prior?.file_path||'README.md';
        const line=window?.start_line||prior?.start_line||1;
        output={schema_version:'ai-finding-batch-v1',findings:[{rule_id:'ai.read-only-context-review',category:'ARCHITECTURE',severity:'INFO',confidence:0.75,
          file_path:file,start_line:line,end_line:window?.end_line||prior?.end_line||line,title:'Review the bounded architecture context',
          evidence:'The read-only reviewer identified this location from the supplied redacted context.',
          remediation:'Confirm the advisory against deterministic evidence and the immutable source revision before changing code.',provenance:'ai_agent'}]};
        usage={prompt_tokens:Math.min(body.prompt_tokens_budget,Math.max(1,Math.ceil(encoder.encode(JSON.stringify(body.context)).byteLength/4))),completion_tokens:Math.min(body.completion_tokens_budget,128)};
        provider='fixture';
      }else if(this.env.AI_REVIEWER_PROVIDER_MODE==='byok'){
        if(body.model.startsWith('fixture/'))throw new Error('provider_configuration_invalid');
        const record=await this.state.storage.get(`vault:${body.repo_id}:${body.scanner_id}:current`);
        if(!record||record.status!=='active'||!record.credential_ciphertext)throw new Error('credential_unavailable');
        const credential=await decryptCredential(record,record,this.env.BYOK_VAULT_KEK);
        const endpoint=reviewedProviderUrl(this.env);
        let response;
        try{response=await fetch(endpoint,{method:'POST',redirect:'error',signal:AbortSignal.timeout(PILOT_PROVIDER_TIMEOUT_MS),headers:{'Content-Type':'application/json','Accept':'application/json',Authorization:`Bearer ${credential}`},body:JSON.stringify({model:body.model,messages:[{role:'system',content:PILOT_PROMPT},{role:'user',content:JSON.stringify({context:body.context,retry_codes:body.retry_codes})}],response_format:{type:'json_schema',json_schema:{name:'ai_finding_batch_v1',strict:true,schema:PILOT_RESPONSE_SCHEMA}},max_tokens:body.completion_tokens_budget,reasoning_effort:'none',temperature:0})});}
        catch{throw new Error('provider_usage_uncertain');}
        if(response.status>=500){try{await response.body?.cancel('provider_usage_uncertain');}catch{}throw new Error('provider_usage_uncertain');}
        if(!response.ok)throw new Error('provider_rejected');
        const providerBody=await boundedProviderJson(response),content=providerBody?.choices?.[0]?.message?.content;
        try{output=typeof content==='string'?JSON.parse(content):content;}catch{output=content;}
        usage={prompt_tokens:providerBody?.usage?.prompt_tokens,completion_tokens:providerBody?.usage?.completion_tokens};
        provider='byok';
      }else throw new Error('provider_not_configured');
      if(!Number.isSafeInteger(usage?.prompt_tokens)||usage.prompt_tokens<0||!Number.isSafeInteger(usage?.completion_tokens)||usage.completion_tokens<0
          ||usage.prompt_tokens>body.prompt_tokens_budget||usage.completion_tokens>body.completion_tokens_budget)throw new Error('provider_usage_invalid');
      await this.state.storage.put(invocationKey,{status:'completed',attempt:body.attempt,prompt_tokens_budget:body.prompt_tokens_budget,
        completion_tokens_budget:body.completion_tokens_budget,prompt_tokens:usage.prompt_tokens,completion_tokens:usage.completion_tokens,
        provider,completed_at:timestamp()});
      return json({schema_version:'ai-pilot-provider-response-v1',prompt_hash:promptHash,provider,credential_state:provider==='byok'?'ready':'not_required',output,usage});
    }catch(error){
      await this.state.storage.put(invocationKey,{status:'failed',attempt:body.attempt,prompt_tokens_budget:body.prompt_tokens_budget,
        completion_tokens_budget:body.completion_tokens_budget,failed_at:timestamp()});
      const uncertain=['provider_response_too_large','provider_response_invalid','provider_usage_invalid','provider_usage_uncertain'].includes(error?.message);
      const code=uncertain?'provider_usage_uncertain':['credential_unavailable','provider_configuration_invalid','provider_rejected','provider_not_configured','credential_authentication_failed','vault_key_unavailable'].includes(error?.message)?error.message:'provider_failed';
      return json({error:code},code==='provider_not_configured'||code==='credential_unavailable'?503:502);
    }
  }

  async vault(operation, body) {
    if (!['set','rotate','revoke','status'].includes(operation) || !validateVaultRequest(body, operation)) return json({error:'invalid_request'},400);
    const base = slot(body), currentKey = `${base}:current`, versionKey = `${base}:version`;
    if (operation === 'status') {
      const row = await this.state.storage.get(currentKey);
      return row ? json(publicVault(row)) : json({error:'key_not_found'},404);
    }
    if (operation === 'revoke') return this.transact(async storage => {
      const current = await storage.get(currentKey);
      if (!current || current.status !== 'active') return json({error:'key_not_active'},409);
      const revoked = {...withoutCiphertext(current), status:'revoked', revoked_at:timestamp()};
      await storage.put(`${base}:${current.key_version}`, revoked); await storage.put(currentKey, revoked);
      return json(publicVault(revoked));
    });
    return this.transact(async storage => {
      const current = await storage.get(currentKey);
      if (operation === 'set' && current?.status === 'active') return json({error:'key_already_set'},409);
      if (operation === 'rotate' && (!current || current.status !== 'active')) return json({error:'key_not_active'},409);
      const keyVersion = Number(await storage.get(versionKey) || 0) + 1;
      let encrypted;
      try { encrypted = await encryptCredential({...body,key_version:keyVersion}, body.credential, this.env.BYOK_VAULT_KEK); }
      catch (error) { return json({error:error instanceof VaultCryptoError ? error.reason : 'vault_unavailable'},503); }
      const created = timestamp();
      if (current) {
        const rotated = {...withoutCiphertext(current), status:'rotated', rotated_at:created};
        await storage.put(`${base}:${current.key_version}`, rotated);
      }
      const row = {schema_version:'byok-key-record-v1', tenant_id:body.tenant_id, repo_id:body.repo_id,
        scanner_id:body.scanner_id, key_version:keyVersion, status:'active', created_at:created,
        rotated_at:null, revoked_at:null, ...encrypted};
      await storage.put(`${base}:${keyVersion}`, row); await storage.put(currentKey,row); await storage.put(versionKey,keyVersion);
      return json(publicVault(row), operation === 'set' ? 201 : 200);
    });
  }

  async budget(operation, body) {
    if (operation === 'reserve') return this.reserve(body);
    if (operation === 'settle') return this.settle(body);
    if (operation === 'release') return this.release(body);
    if (operation === 'ledger') return this.ledger(body);
    return json({error:'not_found'},404);
  }

  async reserve(body) {
    if (!validateReservation(body)) return json({error:'invalid_request'},400);
    let limits, policyError = null;
    try { limits = budgetLimits(this.env); } catch { policyError = 'budget_policy_unavailable'; }
    const digest = await sha256(stable(body)), key = `budget:reservation:${body.reservation_id}`, at = Date.now();
    return this.transact(async storage => {
      const prior = await storage.get(key);
      if (prior) return prior.request_digest === digest
        ? json(publicReservation(prior,true), prior.status === 'denied' ? (prior.http_status || 429) : 200)
        : json({error:'idempotency_conflict'},409);
      let pricing, estimatedNano = null, denialReason = policyError;
      try {
        if (policyError) throw new Error(policyError);
        pricing = resolveModelPricing(body.model, at);
        estimatedNano = body.prompt_tokens * pricing.prompt_nano_usd_per_token
          + body.completion_tokens * pricing.completion_nano_usd_per_token;
        if (!Number.isSafeInteger(estimatedNano)) throw new PricingUnavailableError('pricing_invalid');
      } catch (error) {
        if (!policyError) denialReason = error instanceof PricingUnavailableError ? error.reason : 'pricing_invalid';
      }
      const row = {...body, request_digest:digest, status:'denied', denial_reason:denialReason,
        estimated_nano_usd:estimatedNano, pricing_revision:pricing?.revision || null,
        prompt_nano_usd_per_token:pricing?.prompt_nano_usd_per_token || null,
        completion_nano_usd_per_token:pricing?.completion_nano_usd_per_token || null,
        created_at:timestamp(), aggregate_keys:[], http_status:denialReason === 'budget_policy_unavailable' ? 503 : 429};
      if (!denialReason) {
        const tokens = body.prompt_tokens + body.completion_tokens;
        const descriptors = aggregateDescriptors(body, at, limits), aggregates = [];
        for (const descriptor of descriptors) {
          const aggregate = (await storage.get(descriptor.key)) || emptyAggregate();
          if (committedCost(aggregate) + estimatedNano > descriptor.limit.cost) { denialReason = `${descriptor.name}_cost_cap`; break; }
          if (committedTokens(aggregate) + tokens > descriptor.limit.tokens) { denialReason = `${descriptor.name}_token_cap`; break; }
          aggregates.push({descriptor, aggregate});
        }
        if (!denialReason) {
          for (const {descriptor,aggregate} of aggregates) {
            aggregate.reserved_nano_usd += estimatedNano; aggregate.reserved_tokens += tokens;
            await storage.put(descriptor.key, aggregate); row.aggregate_keys.push(descriptor.key);
          }
          row.status = 'reserved'; row.denial_reason = null;
        } else row.denial_reason = denialReason;
      }
      await storage.put(key,row);
      await appendLedger(storage, row.status === 'reserved' ? 'reservation' : 'denial', row, {reason:row.denial_reason});
      return json(publicReservation(row), row.status === 'reserved' ? 201 : row.http_status);
    });
  }

  async settle(body) {
    const allowed = ['schema_version','tenant_id','reservation_id','prompt_tokens','completion_tokens'];
    if (!exact(body,allowed) || body.schema_version !== 'ai-budget-settlement-v1' || !ID.test(body.tenant_id || '')
        || !UUID.test(body.reservation_id || '') || !Number.isSafeInteger(body.prompt_tokens) || body.prompt_tokens < 0
        || !Number.isSafeInteger(body.completion_tokens) || body.completion_tokens < 0) return json({error:'invalid_request'},400);
    const digest = await sha256(stable(body)), key = `budget:reservation:${body.reservation_id}`;
    return this.transact(async storage => {
      const row = await storage.get(key);
      if (!row || row.tenant_id !== body.tenant_id) return json({error:'reservation_not_found'},404);
      if (row.status === 'settled') return row.settlement_digest === digest
        ? json(publicReservation(row,true)) : json({error:'idempotency_conflict'},409);
      if (row.status !== 'reserved') return json({error:'reservation_not_active'},409);
      const actualTokens = body.prompt_tokens + body.completion_tokens;
      const actualNano = body.prompt_tokens * row.prompt_nano_usd_per_token
        + body.completion_tokens * row.completion_nano_usd_per_token;
      if (!Number.isSafeInteger(actualNano) || actualTokens > row.prompt_tokens + row.completion_tokens
          || actualNano > row.estimated_nano_usd) {
        const denialKey = `budget:settlement-denial:${body.reservation_id}:${digest}`;
        if (await storage.get(denialKey)) return json({error:'settlement_exceeds_reservation',duplicate:true},409);
        await storage.put(denialKey,true);
        await appendLedger(storage,'settlement_denial',row,{prompt_tokens:body.prompt_tokens,
          completion_tokens:body.completion_tokens, actual_nano_usd:actualNano, reason:'settlement_exceeds_reservation'});
        return json({error:'settlement_exceeds_reservation'},409);
      }
      const plannedTokens = row.prompt_tokens + row.completion_tokens;
      for (const aggregateKey of row.aggregate_keys) {
        const aggregate = await storage.get(aggregateKey);
        aggregate.reserved_nano_usd -= row.estimated_nano_usd; aggregate.reserved_tokens -= plannedTokens;
        aggregate.settled_nano_usd += actualNano; aggregate.settled_tokens += actualTokens;
        await storage.put(aggregateKey,aggregate);
      }
      row.status='settled'; row.settlement_digest=digest; row.actual_prompt_tokens=body.prompt_tokens;
      row.actual_completion_tokens=body.completion_tokens; row.actual_nano_usd=actualNano; row.settled_at=timestamp();
      await storage.put(key,row); await appendLedger(storage,'settlement',row,{prompt_tokens:body.prompt_tokens,
        completion_tokens:body.completion_tokens,actual_nano_usd:actualNano});
      return json(publicReservation(row));
    });
  }

  async release(body) {
    const allowed = ['schema_version','tenant_id','reservation_id','reason'];
    if (!exact(body,allowed) || body.schema_version !== 'ai-budget-release-v1' || !ID.test(body.tenant_id || '')
        || !UUID.test(body.reservation_id || '') || typeof body.reason !== 'string' || !ID.test(body.reason)) return json({error:'invalid_request'},400);
    const digest = await sha256(stable(body)), key=`budget:reservation:${body.reservation_id}`;
    return this.transact(async storage => {
      const row=await storage.get(key);
      if (!row || row.tenant_id !== body.tenant_id) return json({error:'reservation_not_found'},404);
      if (row.status === 'released') return row.release_digest === digest
        ? json(publicReservation(row,true)) : json({error:'idempotency_conflict'},409);
      if (row.status !== 'reserved') return json({error:'reservation_not_active'},409);
      const tokens=row.prompt_tokens+row.completion_tokens;
      for(const aggregateKey of row.aggregate_keys){const aggregate=await storage.get(aggregateKey);
        aggregate.reserved_nano_usd-=row.estimated_nano_usd;aggregate.reserved_tokens-=tokens;await storage.put(aggregateKey,aggregate);}
      row.status='released';row.release_digest=digest;row.released_at=timestamp();row.release_reason=body.reason;
      await storage.put(key,row);await appendLedger(storage,'release',row,{reason:body.reason});
      return json(publicReservation(row));
    });
  }

  async ledger(body) {
    const allowed=['schema_version','tenant_id','repo_id','scanner_id','limit'];
    if(!exact(body,allowed)||body.schema_version!=='ai-cost-ledger-query-v1'||!ID.test(body.tenant_id||'')
      ||(body.repo_id!==undefined&&(!Number.isSafeInteger(body.repo_id)||body.repo_id<=0))
      ||(body.scanner_id!==undefined&&!SCANNER.test(body.scanner_id))
      ||!Number.isSafeInteger(body.limit)||body.limit<1||body.limit>200)return json({error:'invalid_request'},400);
    const entries=await this.state.storage.list({prefix:'ledger:'});
    const rows=[...entries.entries()].filter(([key])=>key!=='ledger:sequence').map(([,value])=>value)
      .filter(value=>(body.repo_id===undefined||value.repo_id===body.repo_id)
        &&(body.scanner_id===undefined||value.scanner_id===body.scanner_id))
      .sort((left,right)=>right.sequence-left.sequence).slice(0,body.limit);
    return json({schema_version:'ai-cost-ledger-page-v1',entries:rows});
  }
}
