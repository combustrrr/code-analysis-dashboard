import assert from 'node:assert/strict';
import test from 'node:test';
import {defaultOnboardingPolicy,validatePolicyInput} from './onboarding-api.mjs';

const installation={id:17,account:{id:23,login:'example-org',type:'Organization'}};

test('organization policy distinguishes defaults from non-overridable guardrails',()=>{
  const defaults=defaultOnboardingPolicy(installation);
  assert.ok(defaults.default_enabled_channels.length>0);
  assert.ok(defaults.mandatory_scanner_channels.length>0);
  assert.ok(defaults.mandatory_scanner_channels.every(channel=>defaults.default_enabled_channels.includes(channel)));
  const optional=defaults.mandatory_scanner_channels.at(-1);
  const value=validatePolicyInput({
    installation_id:installation.id,
    default_enabled_channels:defaults.default_enabled_channels,
    mandatory_scanner_channels:defaults.mandatory_scanner_channels.filter(channel=>channel!==optional),
    private_repo_usage_tiers:['free_oss','copyleft'],
    ai_default_enabled:false,
  },installation);
  assert.ok(value);
  assert.ok(!value.mandatory_scanner_channels.includes(optional));
});

test('mandatory organization guardrails must be supported default baseline scanners',()=>{
  const defaults=defaultOnboardingPolicy(installation);
  const common={installation_id:installation.id,default_enabled_channels:defaults.default_enabled_channels,private_repo_usage_tiers:['free_oss'],ai_default_enabled:false};
  assert.equal(validatePolicyInput({...common,mandatory_scanner_channels:['ext-gosec']},installation),null);
  assert.equal(validatePolicyInput({...common,mandatory_scanner_channels:['missing']},installation),null);
  assert.equal(validatePolicyInput({...common,mandatory_scanner_channels:[defaults.default_enabled_channels[0],defaults.default_enabled_channels[0]]},installation),null);
});
