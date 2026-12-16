import assert from 'node:assert/strict';
import test from 'node:test';
import {resolveOperatorPolicy} from './operator-policy.mjs';

const rows=()=>[
  {id:'ext-basedpyright',layer:'extended',status:'READY',selectable:true,default_selected:true,blocker:null,required_capabilities:['language:python']},
  {id:'ext-pytype',layer:'extended',status:'READY',selectable:true,default_selected:true,blocker:null,required_capabilities:['language:python']},
  {id:'ext-governed-ai-reviewer',layer:'extended',status:'READY',selectable:true,default_selected:true,blocker:null,required_capabilities:['repository']},
  {id:'github-secret-protection-posture',layer:'baseline',status:'READY',selectable:true,default_selected:true,blocker:null,required_capabilities:[]},
  {id:'gitleaks',layer:'baseline',status:'READY',selectable:true,default_selected:true,blocker:null,required_capabilities:[]},
  {id:'coderabbit-ai-advisory',layer:'extended',status:'NOT_APPLICABLE',selectable:false,default_selected:false,blocker:'target_context',required_capabilities:['target:pull-request']},
];

test('operator uses repository suppressions and opt-in defaults from the shared policy engine',async()=>{
  const result=await resolveOperatorPolicy({
    policy_present:true,
    policy_text:`schema_version: repo-policy-v1
disabled_scanners:
  - scanner_id: ext-basedpyright
    reason: Core Pyright is authoritative for this repository.
  - scanner_id: pytype
    reason: Pytype is disabled after a bounded runtime failure.
enabled_scanners: []
scanner_options: {}
`,
    channels:rows(),
    mandatory_channels:[],
    repository_private:false,
  });
  const byId=Object.fromEntries(result.channels.map(row=>[row.id,row]));
  assert.equal(byId['ext-basedpyright'].status,'POLICY_DISABLED');
  assert.equal(byId['ext-pytype'].status,'POLICY_DISABLED');
  assert.equal(byId['ext-governed-ai-reviewer'].default_selected,false);
  assert.equal(byId['github-secret-protection-posture'].default_selected,false);
  assert.equal(byId.gitleaks.default_selected,true);
  assert.equal(result.policy.source.state,'valid');
});

test('repository policy cannot force a pull-request-only lane into a branch run',async()=>{
  const result=await resolveOperatorPolicy({
    policy_present:true,
    policy_text:`schema_version: repo-policy-v1
disabled_scanners: []
enabled_scanners: [coderabbit-ai-advisory]
scanner_options: {}
`,
    channels:rows(),
    mandatory_channels:[],
    repository_private:false,
  });
  const channel=result.channels.find(row=>row.id==='coderabbit-ai-advisory');
  assert.equal(channel.selectable,false);
  assert.equal(channel.default_selected,false);
  assert.equal(channel.policy_decision,'guardrail_blocked');
});

test('operator preserves the launcher atomicity rule for shared producer lanes',async()=>{
  const channels=[
    {id:'eslint',layer:'essential',status:'READY',selectable:true,default_selected:true,blocker:null,required_capabilities:['language:javascript-typescript']},
    {id:'typescript',layer:'essential',status:'SETUP_REQUIRED',selectable:false,default_selected:false,blocker:'deferred',required_capabilities:['language:javascript-typescript']},
  ];
  const result=await resolveOperatorPolicy({policy_present:false,channels,mandatory_channels:[],repository_private:false});
  assert.deepEqual(result.channels.map(row=>row.selectable),[false,false]);
  assert.deepEqual(result.channels.map(row=>row.default_selected),[false,false]);
});
