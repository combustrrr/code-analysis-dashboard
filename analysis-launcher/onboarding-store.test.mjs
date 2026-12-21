import test from 'node:test';
import assert from 'node:assert/strict';
import {OnboardingStore} from './onboarding-store.mjs';

function store(){
 const values=new Map();
 const storage={get:key=>values.get(key),put:(key,value)=>values.set(key,value),deleteAll:()=>values.clear(),deleteAlarm:()=>{},transaction:fn=>fn(storage)};
 return new OnboardingStore({storage});
}
const post=(instance,path,body)=>instance.fetch(new Request(`https://store${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}));

test('organization policy and setup receipt remain separately addressable',async()=>{
 const instance=store(),policy={schema_version:'organization-onboarding-policy-v1',installation_id:9},setup={schema_version:'setup-pr-receipt-v1',repository_id:77};
 assert.equal((await post(instance,'/policy/set',{policy})).status,201);
 assert.equal((await post(instance,'/setup/put',{setup})).status,201);
 assert.deepEqual((await (await post(instance,'/policy/get',{})).json()).policy,policy);
 assert.deepEqual((await (await post(instance,'/setup/get',{})).json()).setup,setup);
});

test('store rejects unknown schemas and non-POST access',async()=>{
 const instance=store();
 assert.equal((await post(instance,'/policy/set',{policy:{schema_version:'legacy'}})).status,400);
 assert.equal((await instance.fetch(new Request('https://store/policy/get'))).status,404);
});

test('repository lifecycle replaces active state with a minimal tombstone',async()=>{
 const instance=store(),active={schema_version:'repository-admission-v1',status:'active',generation:1},revoked={...active,status:'revoked',generation:2},tombstone={schema_version:'repository-tombstone-v1',status:'deleted',generation:3};
 assert.equal((await post(instance,'/admission/put',{admission:active})).status,201);
 assert.deepEqual((await (await post(instance,'/admission/get',{})).json()).admission,active);
 assert.equal((await post(instance,'/admission/revoke',{admission:revoked})).status,200);
 assert.equal((await post(instance,'/admission/delete',{tombstone})).status,200);
 assert.deepEqual(await (await post(instance,'/admission/get',{})).json(),{admission:null,tombstone});
});

test('repository setup receipt can be purged independently during offboarding',async()=>{
 const instance=store(),setup={schema_version:'setup-pr-receipt-v1',repository_id:77};
 await post(instance,'/setup/put',{setup});
 assert.equal((await post(instance,'/setup/delete',{})).status,200);
 assert.deepEqual(await (await post(instance,'/setup/get',{})).json(),{setup:null});
});

test('owner reset deletes every onboarding field and requires explicit confirmation',async()=>{
 const instance=store(),policy={schema_version:'organization-onboarding-policy-v1',installation_id:9},setup={schema_version:'setup-pr-receipt-v1',repository_id:77};
 await post(instance,'/policy/set',{policy});await post(instance,'/setup/put',{setup});
 assert.equal((await post(instance,'/operator-reset',{confirm:'wrong'})).status,400);
 assert.deepEqual(await (await post(instance,'/operator-reset',{confirm:'DELETE_ALL_ONBOARDING_DATA'})).json(),{ok:true,deleted:true});
 assert.deepEqual(await (await post(instance,'/policy/get',{})).json(),{policy:null});
 assert.deepEqual(await (await post(instance,'/setup/get',{})).json(),{setup:null});
 assert.deepEqual(await (await post(instance,'/admission/get',{})).json(),{admission:null,tombstone:null});
});
