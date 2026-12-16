import test from 'node:test';
import assert from 'node:assert/strict';
import {admissionScopeKey,createAdmission,createTombstone,revokeAdmission,validateTargetSelection,verifyAdmission} from './repository-admission.mjs';

const fixture=()=>({
 installation:{id:17,account:{id:91,login:'Acme'}},
 repository:{id:42,full_name:'Acme/outside-registry',private:true,default_branch:'main'},
 actor:{id:7,login:'admin'},policy:{revision:3},profile:{digest:'a'.repeat(64)},
 setup:{schema_version:'setup-pr-receipt-v1',repository_id:42,pr_diff_ratchet_mode:'advisory'},
});

test('admission binds the installation and repository tuple cryptographically',async()=>{
 const admission=await createAdmission(fixture());
 assert.equal(admission.scope_key,await admissionScopeKey(17,42));
 assert.equal(admission.tenant_id,'ghapp-17-42');
 assert.equal(admission.pr_diff_ratchet_mode,'advisory');
 assert.equal(await verifyAdmission(admission,{active:true}),true);
 for(const mutation of [
  value=>{value.installation_id=18;},value=>{value.repository_id=43;},
  value=>{value.repository='Acme/lookalike';},value=>{value.generation=2;},
  value=>{value.pr_diff_ratchet_mode='enforcing';},
 ]){
  const tampered=structuredClone(admission);mutation(tampered);
  assert.equal(await verifyAdmission(tampered,{active:true}),false);
 }
});

test('revocation and deletion advance the generation and fail closed',async()=>{
 const active=await createAdmission(fixture());
 const revoked=await revokeAdmission(active,fixture().actor,'installation removed');
 assert.equal(await verifyAdmission(revoked),true);
 assert.equal(await verifyAdmission(revoked,{active:true}),false);
 assert.equal(revoked.generation,2);
 const tombstone=await createTombstone(revoked,fixture().actor);
 assert.equal(tombstone.generation,3);
 assert.equal(tombstone.repository,undefined);
});

test('target selection rejects lookalikes and non-canonical revisions',()=>{
 assert.deepEqual(validateTargetSelection({kind:'default'}),{kind:'default',ref:''});
 assert.deepEqual(validateTargetSelection({kind:'branch',ref:'feature/a'}),{kind:'branch',ref:'feature/a'});
 assert.deepEqual(validateTargetSelection({kind:'pr',ref:'410'}),{kind:'pr',ref:'410'});
 assert.deepEqual(validateTargetSelection({kind:'commit',ref:'A'.repeat(40)}),{kind:'commit',ref:'a'.repeat(40)});
 for(const value of [
  {kind:'default',ref:'main'},{kind:'pr',ref:'0'},{kind:'pr',ref:'1e2'},
  {kind:'commit',ref:'a'.repeat(39)},{kind:'branch',ref:'bad\u0000ref'},
  {kind:'branch',ref:'main',repository:'other/repo'},
 ])assert.equal(validateTargetSelection(value),null);
});
