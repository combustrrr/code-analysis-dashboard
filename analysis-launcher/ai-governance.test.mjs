import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import worker from './worker.mjs';
import {AiGovernanceStore, VaultCryptoError, decryptCredential, encryptCredential} from './ai-governance.mjs';
import {resolveModelPricing, PricingUnavailableError} from './model-pricing.mjs';

const ROOT_KEY = Buffer.alloc(32, 29).toString('base64url');
const limits = {
  BYOK_VAULT_KEK:ROOT_KEY,
  MAX_SCAN_COST_USD:'0.000500000', MAX_SCAN_TOKENS:'1000',
  MAX_SCANNER_SCAN_COST_USD:'0.000500000', MAX_SCANNER_SCAN_TOKENS:'1000',
  MAX_SCANNER_DAILY_COST_USD:'1.000000000', MAX_SCANNER_DAILY_TOKENS:'100000',
  MAX_SCANNER_MONTHLY_COST_USD:'10.000000000', MAX_SCANNER_MONTHLY_TOKENS:'1000000',
};

class MemoryStorage {
  constructor(){this.values=new Map();this.tail=Promise.resolve();}
  async get(key){return structuredClone(this.values.get(key));}
  async put(key,value){this.values.set(key,structuredClone(value));}
  async delete(key){this.values.delete(key);}
  async list({prefix='' }={}){return new Map([...this.values.entries()].filter(([key])=>key.startsWith(prefix)).map(([key,value])=>[key,structuredClone(value)]));}
  transaction(callback){
    const previous=this.tail;let release;this.tail=new Promise(resolve=>{release=resolve;});
    return previous.then(()=>callback(this)).finally(()=>release());
  }
}

const createStore=(env=limits)=>{const storage=new MemoryStorage();return{storage,store:new AiGovernanceStore({storage},env)};};
const post=(store,path,body)=>store.fetch(new Request(`https://governance${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}));
const vault=(overrides={})=>({schema_version:'byok-key-operation-v1',tenant_id:'tenant-1',repo_id:1360051890,scanner_id:'security-reviewer',...overrides});
const reservation=(id,overrides={})=>({schema_version:'ai-budget-reservation-v1',tenant_id:'tenant-1',reservation_id:id,
  scan_id:'scan-123',repo_id:1360051890,branch:'feature/governance',pr_number:410,scanner_id:'security-reviewer',
  model:'fixture/read-only-reviewer-v1',prompt_tokens:100,completion_tokens:100,...overrides});
const pilot=(id,overrides={})=>({schema_version:'ai-pilot-invocation-v1',tenant_id:'tenant-1',reservation_id:id,
  repo_id:1360051890,scanner_id:'governed-ai-reviewer',model:'fixture/read-only-reviewer-v1',attempt:1,
  prompt_version:'read-only-reviewer-v1',prompt_tokens_budget:50,completion_tokens_budget:50,retry_codes:[],
  context:{schema_version:'agent-context-v1',request_id:'scan-123',repo_id:1360051890,repository:'owner/source',
    branch_name:'feature/governance',pr_number:410,head_sha:'a'.repeat(40),agent_id:'security-reviewer',task:'architecture_review',
    findings:[],code_windows:[{file_path:'src/app.py',start_line:1,end_line:2,content:'def app():\n  return True'}],logs:[]},...overrides});

test('envelope encryption authenticates tenant, repository, scanner, and key version',async()=>{
  const scope={tenant_id:'tenant-1',repo_id:7,scanner_id:'agent-one',key_version:1}, credential='provider-key-fixture-1234';
  const record=await encryptCredential(scope,credential,ROOT_KEY);
  assert.equal(await decryptCredential(scope,record,ROOT_KEY),credential);
  for(const changed of [{...scope,tenant_id:'tenant-2'},{...scope,repo_id:8},{...scope,scanner_id:'agent-two'},{...scope,key_version:2}]){
    await assert.rejects(()=>decryptCredential(changed,record,ROOT_KEY),error=>error instanceof VaultCryptoError&&error.reason==='credential_authentication_failed');
  }
  const tampered={...record,credential_ciphertext:(record.credential_ciphertext.startsWith('A')?'B':'A')+record.credential_ciphertext.slice(1)};
  await assert.rejects(()=>decryptCredential(scope,tampered,ROOT_KEY),error=>error instanceof VaultCryptoError&&error.reason==='credential_authentication_failed');
});

test('vault set, rotate, and revoke never return or retain revocable plaintext',async()=>{
  const {store,storage}=createStore(),first='provider-key-fixture-1111',second='provider-key-fixture-2222';
  const set=await post(store,'/vault/set',vault({credential:first})),setBody=await set.json();
  assert.equal(set.status,201);assert.equal(setBody.key_version,1);assert.equal(setBody.last4,'1111');assert.equal(setBody.masked,'****1111');
  assert.ok(!JSON.stringify(setBody).includes(first));assert.deepEqual(Object.keys(setBody).sort(),['created_at','fingerprint','key_version','last4','masked','repo_id','revoked_at','rotated_at','scanner_id','schema_version','status','tenant_id'].sort());
  const stored=await storage.get('vault:1360051890:security-reviewer:1');
  assert.ok(stored.credential_ciphertext);assert.ok(!JSON.stringify(stored).includes(first));

  const rotate=await post(store,'/vault/rotate',vault({credential:second})),rotated=await rotate.json();
  assert.equal(rotated.key_version,2);assert.equal(rotated.last4,'2222');assert.ok(!JSON.stringify(rotated).includes(second));
  const active=await storage.get('vault:1360051890:security-reviewer:2');
  assert.notEqual(active.credential_iv,stored.credential_iv);assert.notEqual(active.dek_iv,stored.dek_iv);
  const retired=await storage.get('vault:1360051890:security-reviewer:1');
  assert.equal(retired.status,'rotated');assert.equal(retired.credential_ciphertext,undefined);assert.equal(retired.wrapped_dek,undefined);

  const revoke=await post(store,'/vault/revoke',vault()),revoked=await revoke.json();
  assert.equal(revoked.status,'revoked');assert.equal((await storage.get('vault:1360051890:security-reviewer:current')).credential_ciphertext,undefined);
  assert.equal((await post(store,'/vault/rotate',vault({credential:first}))).status,409);
  const reset=await post(store,'/vault/set',vault({credential:first}));assert.equal(reset.status,201);assert.equal((await reset.json()).key_version,3);
});

test('a governance object cannot be confused into serving another tenant',async()=>{
  const {store}=createStore();
  assert.equal((await post(store,'/vault/status',vault())).status,404);
  const conflict=await post(store,'/vault/status',vault({tenant_id:'tenant-2'}));
  assert.equal(conflict.status,409);assert.equal((await conflict.json()).error,'tenant_identity_conflict');
});

test('internal vault API is authenticated, bounded, and leaks no raw credential',async t=>{
  const logs=t.mock.method(console,'log',()=>{});t.mock.method(Math,'random',()=>0);
  const instances=new Map(),env={...limits,WORKER_API_TOKEN:'worker-token',AI_GOVERNANCE:{idFromName:value=>value,get:id=>{
    if(!instances.has(id)){const storage=new MemoryStorage();instances.set(id,new AiGovernanceStore({storage},env));}return instances.get(id);
  }},SAFE_API_LOGS:'true'};
  const raw='provider-key-fixture-9999',make=(headers,body)=>new Request('https://worker/api/internal/ai-vault/set',{method:'POST',headers,body});
  assert.equal((await worker.fetch(make({'Content-Type':'application/json'},JSON.stringify(vault({credential:raw}))),env)).status,401);
  const headers={'Content-Type':'application/json',Authorization:'Bearer worker-token'};
  const response=await worker.fetch(make(headers,JSON.stringify(vault({credential:raw}))),env),text=await response.text();
  assert.equal(response.status,201);assert.ok(!text.includes(raw));assert.equal(JSON.parse(text).last4,'9999');
  assert.equal((await worker.fetch(make(headers,JSON.stringify({...vault({credential:raw}),padding:'x'.repeat(17000)})),env)).status,413);
  const budget=await worker.fetch(new Request('https://worker/api/internal/ai-budget/reserve',{method:'POST',headers,
    body:JSON.stringify(reservation('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'))}),env);
  assert.equal(budget.status,201);assert.equal((await budget.json()).status,'reserved');
  assert.ok(!JSON.stringify(logs.mock.calls).includes(raw));
});

test('authenticated Worker pilot route binds the invocation to its governance object',async()=>{
  const instances=new Map(),env={...limits,AI_REVIEWER_PROVIDER_MODE:'fixture',WORKER_API_TOKEN:'worker-token',AI_GOVERNANCE:{idFromName:value=>value,get:id=>{
    if(!instances.has(id)){const storage=new MemoryStorage();instances.set(id,new AiGovernanceStore({storage},env));}return instances.get(id);
  }}};
  const headers={'Content-Type':'application/json',Authorization:'Bearer worker-token'};
  const id='30303030-3030-4030-8030-303030303030';
  const reserve=await worker.fetch(new Request('https://worker/api/internal/ai-budget/reserve',{method:'POST',headers,
    body:JSON.stringify(reservation(id,{scanner_id:'governed-ai-reviewer'}))}),env);
  assert.equal(reserve.status,201);
  const invoke=await worker.fetch(new Request('https://worker/api/internal/ai-pilot/invoke',{method:'POST',headers,
    body:JSON.stringify(pilot(id))}),env);
  assert.equal(invoke.status,200);assert.equal((await invoke.json()).provider,'fixture');
  const unauthorized=await worker.fetch(new Request('https://worker/api/internal/ai-pilot/invoke',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(pilot('40404040-4040-4040-8040-404040404040'))}),env);
  assert.equal(unauthorized.status,401);
});

test('atomic reservations prevent concurrent denial-of-wallet races and retries do not double charge',async()=>{
  const {store}=createStore(),first='11111111-1111-4111-8111-111111111111',second='22222222-2222-4222-8222-222222222222';
  const [left,right]=await Promise.all([post(store,'/budget/reserve',reservation(first)),post(store,'/budget/reserve',reservation(second))]);
  assert.deepEqual([left.status,right.status].sort(),[201,429]);
  const accepted=left.status===201?first:second, denied=left.status===429?first:second;
  const duplicate=await post(store,'/budget/reserve',reservation(accepted));assert.equal(duplicate.status,200);assert.equal((await duplicate.json()).duplicate,true);
  const deniedAgain=await post(store,'/budget/reserve',reservation(denied));assert.equal(deniedAgain.status,429);assert.equal((await deniedAgain.json()).duplicate,true);

  const settleBody={schema_version:'ai-budget-settlement-v1',tenant_id:'tenant-1',reservation_id:accepted,prompt_tokens:80,completion_tokens:80};
  assert.equal((await post(store,'/budget/settle',settleBody)).status,200);
  const settledAgain=await post(store,'/budget/settle',settleBody);assert.equal(settledAgain.status,200);assert.equal((await settledAgain.json()).duplicate,true);
  const ledger=await(await post(store,'/budget/ledger',{schema_version:'ai-cost-ledger-query-v1',tenant_id:'tenant-1',repo_id:1360051890,scanner_id:'security-reviewer',limit:20})).json();
  assert.equal(ledger.entries.filter(entry=>entry.event==='reservation').length,1);
  assert.equal(ledger.entries.filter(entry=>entry.event==='denial').length,1);
  assert.equal(ledger.entries.filter(entry=>entry.event==='settlement').length,1);
  for(const entry of ledger.entries)for(const field of ['scan_id','repo_id','branch','pr_number','scanner_id','model','prompt_tokens','completion_tokens','estimated_usd'])assert.ok(Object.hasOwn(entry,field),field);
});

test('settlement overages fail closed and repeated denial is ledger-idempotent',async()=>{
  const {store}=createStore(),id='33333333-3333-4333-8333-333333333333';
  assert.equal((await post(store,'/budget/reserve',reservation(id))).status,201);
  const over={schema_version:'ai-budget-settlement-v1',tenant_id:'tenant-1',reservation_id:id,prompt_tokens:101,completion_tokens:100};
  assert.equal((await post(store,'/budget/settle',over)).status,409);assert.equal((await post(store,'/budget/settle',over)).status,409);
  const ledger=await(await post(store,'/budget/ledger',{schema_version:'ai-cost-ledger-query-v1',tenant_id:'tenant-1',limit:20})).json();
  assert.equal(ledger.entries.filter(entry=>entry.event==='settlement_denial').length,1);
});

test('release restores capacity and is idempotent',async()=>{
  const {store}=createStore(),first='44444444-4444-4444-8444-444444444444',second='55555555-5555-4555-8555-555555555555';
  assert.equal((await post(store,'/budget/reserve',reservation(first))).status,201);
  const release={schema_version:'ai-budget-release-v1',tenant_id:'tenant-1',reservation_id:first,reason:'scan_cancelled'};
  assert.equal((await post(store,'/budget/release',release)).status,200);
  assert.equal((await post(store,'/budget/release',release)).status,200);
  assert.equal((await post(store,'/budget/reserve',reservation(second))).status,201);
});

test('daily scanner cap spans repositories inside one tenant',async()=>{
  const env={...limits,MAX_SCAN_COST_USD:'1.000000000',MAX_SCANNER_SCAN_COST_USD:'1.000000000',MAX_SCANNER_DAILY_COST_USD:'0.000500000'};
  const {store}=createStore(env),first='77777777-7777-4777-8777-777777777777',second='88888888-8888-4888-8888-888888888888';
  assert.equal((await post(store,'/budget/reserve',reservation(first,{scan_id:'scan-one',repo_id:1}))).status,201);
  const denied=await post(store,'/budget/reserve',reservation(second,{scan_id:'scan-two',repo_id:2}));
  assert.equal(denied.status,429);assert.equal((await denied.json()).denial_reason,'scanner_day_cost_cap');
});

test('missing budget policy is an idempotent fail-closed ledger denial',async()=>{
  const {store}=createStore({BYOK_VAULT_KEK:ROOT_KEY}),id='99999999-9999-4999-8999-999999999999',request=reservation(id);
  const first=await post(store,'/budget/reserve',request);assert.equal(first.status,503);assert.equal((await first.json()).denial_reason,'budget_policy_unavailable');
  const retry=await post(store,'/budget/reserve',request);assert.equal(retry.status,503);assert.equal((await retry.json()).duplicate,true);
  const ledger=await(await post(store,'/budget/ledger',{schema_version:'ai-cost-ledger-query-v1',tenant_id:'tenant-1',limit:20})).json();
  assert.equal(ledger.entries.length,1);assert.equal(ledger.entries[0].reason,'budget_policy_unavailable');
});

test('missing and stale pricing fail closed with explicit ledger denial',async t=>{
  assert.throws(()=>resolveModelPricing('missing/model'),error=>error instanceof PricingUnavailableError&&error.reason==='pricing_missing');
  assert.deepEqual(resolveModelPricing('gpt-6-luna',Date.parse('2026-12-09T00:00:00.000Z')),{
    revision:'2026-12-09.1',prompt_nano_usd_per_token:100,completion_nano_usd_per_token:500,
  });
  t.mock.method(Date,'now',()=>Date.parse('2027-03-02T00:00:00.000Z'));
  const {store}=createStore(),id='66666666-6666-4666-8666-666666666666';
  const response=await post(store,'/budget/reserve',reservation(id));assert.equal(response.status,429);assert.equal((await response.json()).denial_reason,'pricing_stale');
  const ledger=await(await post(store,'/budget/ledger',{schema_version:'ai-cost-ledger-query-v1',tenant_id:'tenant-1',limit:20})).json();
  assert.equal(ledger.entries[0].event,'denial');assert.equal(ledger.entries[0].reason,'pricing_stale');assert.equal(ledger.entries[0].estimated_usd,null);
});

test('fixture pilot requires an active scoped reservation and claims each attempt once',async()=>{
  const env={...limits,AI_REVIEWER_PROVIDER_MODE:'fixture'}, {store}=createStore(env);
  const id='10101010-1010-4010-8010-101010101010';
  assert.equal((await post(store,'/budget/reserve',reservation(id,{scanner_id:'governed-ai-reviewer'}))).status,201);
  const response=await post(store,'/pilot/invoke',pilot(id)),body=await response.json();
  assert.equal(response.status,200);assert.equal(body.schema_version,'ai-pilot-provider-response-v1');
  assert.equal(body.provider,'fixture');assert.equal(body.credential_state,'not_required');
  assert.equal(body.output.findings[0].provenance,'ai_agent');assert.ok(/^[0-9a-f]{64}$/.test(body.prompt_hash));
  const duplicate=await post(store,'/pilot/invoke',pilot(id));
  assert.equal(duplicate.status,409);assert.equal((await duplicate.json()).error,'provider_attempt_already_claimed');
});

test('BYOK pilot decrypts only inside the broker and returns no credential material',async t=>{
  const raw='provider-key-fixture-7777',env={...limits,AI_REVIEWER_PROVIDER_MODE:'byok',
    AI_REVIEWER_PROVIDER_URL:'https://provider.example/v1/chat/completions',AI_REVIEWER_PROVIDER_HOSTS:'provider.example'};
  const {store}=createStore(env);
  assert.equal((await post(store,'/vault/set',vault({scanner_id:'governed-ai-reviewer',credential:raw}))).status,201);
  const id='20202020-2020-4020-8020-202020202020',model='gpt-6-luna';
  assert.equal((await post(store,'/budget/reserve',reservation(id,{scanner_id:'governed-ai-reviewer',model}))).status,201);
  let authorization='',providerRequest;
  t.mock.method(globalThis,'fetch',async(_url,init)=>{authorization=init.headers.Authorization;providerRequest=JSON.parse(init.body);return new Response(JSON.stringify({
    choices:[{message:{content:JSON.stringify({schema_version:'ai-finding-batch-v1',findings:[{rule_id:'ai.test',category:'SECURITY',severity:'INFO',confidence:0.7,file_path:'src/app.py',start_line:1,end_line:1,title:'Review this code',evidence:'Bounded evidence',remediation:'Validate manually',provenance:'ai_agent'}]})}}],
    usage:{prompt_tokens:20,completion_tokens:10}}),{status:200,headers:{'Content-Type':'application/json'}});});
  const response=await post(store,'/pilot/invoke',pilot(id,{model})),text=await response.text();
  assert.equal(response.status,200);assert.equal(authorization,`Bearer ${raw}`);assert.ok(!text.includes(raw));
  assert.equal(providerRequest.response_format.type,'json_schema');
  assert.equal(providerRequest.response_format.json_schema.strict,true);
  assert.equal(providerRequest.reasoning_effort,'none');assert.equal(providerRequest.temperature,0);
  const schema=providerRequest.response_format.json_schema.schema;
  assert.deepEqual(schema.required,['schema_version','findings']);assert.equal(schema.additionalProperties,false);
  assert.deepEqual(schema.properties.findings.items.required,['rule_id','category','severity','confidence','file_path','start_line','end_line','title','evidence','remediation','provenance']);
  assert.equal(schema.properties.findings.items.additionalProperties,false);assert.equal(schema.properties.findings.items.properties.provenance.const,'ai_agent');
  const {$schema,$id,title,description,...contract}=JSON.parse(await readFile(new URL('../config/code-analysis/ai-finding-v1.schema.json',import.meta.url),'utf8'));
  assert.ok($schema&&$id&&title&&description);assert.deepEqual(schema.properties.findings.items,contract);
  const body=JSON.parse(text);assert.equal(body.provider,'byok');assert.equal(body.credential_state,'ready');
});

test('BYOK mode rejects the CI fixture model before any provider call',async t=>{
  const raw='provider-key-fixture-5555',env={...limits,AI_REVIEWER_PROVIDER_MODE:'byok',
    AI_REVIEWER_PROVIDER_URL:'https://provider.example/v1/chat/completions',AI_REVIEWER_PROVIDER_HOSTS:'provider.example'};
  const {store}=createStore(env);
  assert.equal((await post(store,'/vault/set',vault({scanner_id:'governed-ai-reviewer',credential:raw}))).status,201);
  const id='24242424-2424-4424-8424-242424242424';
  assert.equal((await post(store,'/budget/reserve',reservation(id,{scanner_id:'governed-ai-reviewer'}))).status,201);
  const provider=t.mock.method(globalThis,'fetch',async()=>{throw new Error('must not be called');});
  const response=await post(store,'/pilot/invoke',pilot(id)),body=await response.json();
  assert.equal(response.status,502);assert.equal(body.error,'provider_configuration_invalid');assert.equal(provider.mock.callCount(),0);
});

test('provider 5xx is usage-uncertain and cannot refund a possibly billable attempt',async t=>{
  const raw='provider-key-fixture-6666',env={...limits,AI_REVIEWER_PROVIDER_MODE:'byok',
    AI_REVIEWER_PROVIDER_URL:'https://provider.example/v1/chat/completions',AI_REVIEWER_PROVIDER_HOSTS:'provider.example'};
  const {store}=createStore(env);
  assert.equal((await post(store,'/vault/set',vault({scanner_id:'governed-ai-reviewer',credential:raw}))).status,201);
  const id='23232323-2323-4323-8323-232323232323',model='gpt-6-luna';
  assert.equal((await post(store,'/budget/reserve',reservation(id,{scanner_id:'governed-ai-reviewer',model}))).status,201);
  let cancelled=false;
  t.mock.method(globalThis,'fetch',async()=>new Response(new ReadableStream({cancel(){cancelled=true;}}),{status:503}));
  const response=await post(store,'/pilot/invoke',pilot(id,{model})),body=await response.json();
  assert.equal(response.status,502);assert.equal(body.error,'provider_usage_uncertain');assert.equal(cancelled,true);
});

test('BYOK pilot cancels an unbounded provider stream before buffering beyond its cap',async t=>{
  const raw='provider-key-fixture-8888',env={...limits,AI_REVIEWER_PROVIDER_MODE:'byok',
    AI_REVIEWER_PROVIDER_URL:'https://provider.example/v1/chat/completions',AI_REVIEWER_PROVIDER_HOSTS:'provider.example'};
  const {store}=createStore(env);
  assert.equal((await post(store,'/vault/set',vault({scanner_id:'governed-ai-reviewer',credential:raw}))).status,201);
  const id='21212121-2121-4121-8121-212121212121',model='gpt-6-luna';
  assert.equal((await post(store,'/budget/reserve',reservation(id,{scanner_id:'governed-ai-reviewer',model}))).status,201);
  let cancelled=false;
  t.mock.method(globalThis,'fetch',async()=>new Response(new ReadableStream({
    start(controller){controller.enqueue(new Uint8Array(300*1024));controller.enqueue(new Uint8Array(300*1024));},
    cancel(){cancelled=true;},
  }),{status:200,headers:{'Content-Type':'application/json'}}));
  const response=await post(store,'/pilot/invoke',pilot(id,{model})),body=await response.json();
  assert.equal(response.status,502);assert.equal(body.error,'provider_usage_uncertain');assert.equal(cancelled,true);
});
