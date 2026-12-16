import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import test from 'node:test';
import {parseRepoPolicy,resolveScannerPolicy,validateRequestedPolicyChannels} from './scanner-policy.mjs';

const sha256=async value=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))].map(byte=>byte.toString(16).padStart(2,'0')).join('');
const portfolio={tools:[
  {tool_id:'gitleaks',tool:'Gitleaks',channel:'gitleaks',engine_type:'deterministic',target_domain:'security_secrets',usage_tier:'free_oss'},
  {tool_id:'gosec',tool:'gosec',channel:'ext-gosec',engine_type:'deterministic',target_domain:'security_sast',usage_tier:'free_oss'},
  {tool_id:'quarantined',tool:'Unsafe scanner',channel:'ext-quarantined',engine_type:'deterministic',target_domain:'security_sast',usage_tier:'free_oss'},
]};
const channels=()=>[
  {id:'gitleaks',status:'READY',selectable:true,default_selected:true,blocker:null,reason:''},
  {id:'ext-gosec',status:'NOT_APPLICABLE',selectable:false,default_selected:false,blocker:'capability',reason:'No Go source.'},
  {id:'ext-quarantined',status:'NOT_AVAILABLE',selectable:false,default_selected:false,blocker:'quarantine',reason:'Security quarantine (fail closed).'},
];

test('strict repository policy rejects unknown fields, duplicates, and shell injection',()=>{
  for(const text of [
    'schema_version: repo-policy-v1\ncommand: whoami\n',
    'schema_version: repo-policy-v1\nenabled_scanners: [gosec, gosec]\n',
    'schema_version: repo-policy-v1\nscanner_options:\n  gosec:\n    paths: ["src; curl evil"]\n',
    'schema_version: repo-policy-v1\nscanner_options:\n  gosec:\n    flags: ["--exec"]\n',
    'schema_version: repo-policy-v1\ndisabled_scanners:\n  - scanner_id: gosec\n    reason: short\n',
  ])assert.throws(()=>parseRepoPolicy(text));
});

test('checked-in repository policy example stays parseable',async()=>{
  const text=await readFile(new URL('../config/code-analysis/repo-policy-v1.example.yml',import.meta.url),'utf8');
  assert.equal(parseRepoPolicy(text).schema_version,'repo-policy-v1');
  assert.equal(parseRepoPolicy(text).pr_diff_ratchet.mode,'advisory');
});

test('dashboard root policy keeps security scanners active and scopes duplicate type lanes',async()=>{
  const text=await readFile(new URL('../.code-analysis.yml',import.meta.url),'utf8'),policy=parseRepoPolicy(text);
  assert.equal(policy.pr_diff_ratchet.enabled,true);
  assert.equal(policy.pr_diff_ratchet.mode,'advisory');
  assert.equal(policy.pr_diff_ratchet.severity_threshold,'high');
  assert.ok(policy.pr_diff_ratchet.exclude_paths.includes('tests/scanner_benchmark/seeded/**'));
  assert.ok(policy.pr_diff_ratchet.exclude_paths.includes('tests/scanner_fixtures/**'));
  assert.deepEqual(policy.disabled_scanners.map(row=>row.scanner_id),
    ['ext-basedpyright','pytype','type-coverage']);
  assert.equal(policy.enabled_scanners.length,0);
});

test('PR ratchet policy is strict and rejects command-like or incomplete input',()=>{
  const valid='schema_version: repo-policy-v1\npr_diff_ratchet:\n  enabled: true\n  mode: enforcing\n  severity_threshold: high\n  exclude_paths: [tests/scanner_fixtures/**]\n  reason: Reviewed baseline exception\n';
  assert.deepEqual(parseRepoPolicy(valid).pr_diff_ratchet,{enabled:true,mode:'enforcing',severity_threshold:'high',exclude_paths:['tests/scanner_fixtures/**'],reason:'Reviewed baseline exception'});
  for(const text of [
    'schema_version: repo-policy-v1\npr_diff_ratchet:\n  enabled: true\n  mode: advisory\n  severity_threshold: high\n  exclude_paths: ["src; curl evil"]\n  reason: Reviewed exception\n',
    'schema_version: repo-policy-v1\npr_diff_ratchet:\n  enabled: true\n  mode: advisory\n  severity_threshold: high\n  exclude_paths: []\n',
  ])assert.throws(()=>parseRepoPolicy(text));
});

test('expired suppressions fail open and retain an auditable decision',async()=>{
  const text='schema_version: repo-policy-v1\ndisabled_scanners:\n  - scanner_id: gitleaks\n    reason: Temporary migration exception\n    expires_at: 2026-12-14\n';
  const result=await resolveScannerPolicy({text,present:true,channels:channels(),portfolio,evaluation_date:'2026-12-15',sha256});
  assert.equal(result.channels[0].selectable,true);
  assert.equal(result.channels[0].policy_decision,'suppression_expired');
  assert.match(result.channels[0].reason,/failed open/i);
});

test('organization locks and quarantine remain non-overridable',async()=>{
  const text='schema_version: repo-policy-v1\ndisabled_scanners:\n  - scanner_id: gitleaks\n    reason: Repository owner requested suppression\nenabled_scanners: [quarantined]\n';
  const result=await resolveScannerPolicy({text,present:true,channels:channels(),portfolio,mandatory_channels:['gitleaks'],evaluation_date:'2026-12-15',sha256});
  assert.equal(result.channels[0].policy_decision,'org_locked');
  assert.equal(result.channels[0].selectable,true);
  assert.equal(result.channels[2].policy_decision,'guardrail_quarantined');
  assert.equal(result.channels[2].selectable,false);
  assert.throws(()=>validateRequestedPolicyChannels(result.channels,['ext-gosec']),/cannot be disabled/);
});

test('a repository cannot suppress a quarantined scanner into an apparently safe state',async()=>{
  const text='schema_version: repo-policy-v1\ndisabled_scanners:\n  - scanner_id: quarantined\n    reason: Repository wants to hide unavailable scanner\n';
  const result=await resolveScannerPolicy({text,present:true,channels:channels(),portfolio,evaluation_date:'2026-12-15',sha256});
  assert.equal(result.channels[2].policy_decision,'guardrail_quarantined');
  assert.equal(result.channels[2].status,'NOT_AVAILABLE');
  assert.match(result.channels[2].reason,/quarantine/i);
});

test('force enable only restores capability applicability and preserves safe options',async()=>{
  const text='schema_version: repo-policy-v1\nenabled_scanners: [gosec]\nscanner_options:\n  gosec:\n    paths: [cmd/api, internal/**]\n    exclude_paths: [vendor/**]\n    severity_threshold: high\n';
  const result=await resolveScannerPolicy({text,present:true,channels:channels(),portfolio,evaluation_date:'2026-12-15',sha256});
  const gosec=result.channels[1];
  assert.equal(gosec.selectable,true);
  assert.equal(gosec.policy_decision,'repo_force_enabled');
  assert.deepEqual(gosec.policy_options,{exclude_paths:['vendor/**'],paths:['cmd/api','internal/**'],severity_threshold:'high'});
  assert.match(result.policy.source.digest,/^[a-f0-9]{64}$/);
});

test('unknown and non-executable scanner IDs fail closed',async()=>{
  await assert.rejects(resolveScannerPolicy({text:'schema_version: repo-policy-v1\nenabled_scanners: [missing]\n',present:true,channels:channels(),portfolio,evaluation_date:'2026-12-15',sha256}),/unknown or non-executable/);
});

test('policy cannot partially enable a shared producer lane',async()=>{
  const text='schema_version: repo-policy-v1\nenabled_scanners: [gosec]\n';
  await assert.rejects(resolveScannerPolicy({text,present:true,channels:channels(),portfolio,groups:[['ext-gosec','ext-quarantined']],evaluation_date:'2026-12-15',sha256}),/incomplete shared producer lane/);
});
