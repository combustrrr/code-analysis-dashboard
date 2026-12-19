import assert from 'node:assert/strict';
import test from 'node:test';
import {PR_RATCHET_COMMENT_MARKER,publishPrRatchetFeedback,ratchetComment,validatePrRatchetFeedback} from './pr-ratchet-feedback.mjs';

const counts=(overrides={})=>({critical:0,high:0,medium:0,low:0,info:0,...overrides});
const input=(overrides={})=>({schema_version:'pr-diff-feedback-v1',repository:'owner/repo',repository_id:77,admission:null,identity:{repo_id:77,branch_name:'feature',pr_number:9,head_sha:'a'.repeat(40),base_sha:'b'.repeat(40),scan_key:'c'.repeat(64),tooling_sha:'d'.repeat(40),profile_digest:'e'.repeat(64),policy_digest:'f'.repeat(64),workflow_run_id:5,workflow_run_attempt:1},mode:'advisory',evidence_state:'complete',severity_threshold:'high',summary:{net_new:2,fixed:1,existing_baseline:7,blocking:1,by_severity:{net_new:counts({high:1,medium:1}),fixed:counts({low:1}),existing_baseline:counts({high:2,medium:3,low:2})}},sarif:{version:'2.1.0',runs:[{automationDetails:{id:`pr/9/${'c'.repeat(64)}`},results:['1','2'].map((value,index)=>({ruleId:'R1',locations:[{physicalLocation:{artifactLocation:{uri:`src/${value}.js`},region:{startLine:1}}}],partialFingerprints:{'codeAnalysisFindingId/v1':`sid-v1:${value.repeat(64)}`},properties:{classification:'net_new',canonicalSeverity:index?'MEDIUM':'HIGH',evidenceState:'observed',sourceClassification:'production_source',gateEligible:!index,gateReasons:index?['below_threshold']:[]}}))}]},...overrides});

function apiFixture({fork=false,comment=true,commentId=12,checkId=13}={}){
 const writes=[];
 const githubApi=async(path,_token,init={})=>{
  if(path==='repos/owner/repo/pulls/9')return{base:{sha:'b'.repeat(40),repo:{id:77}},head:{sha:'a'.repeat(40),repo:{id:fork?88:77}}};
  if(path.includes('/issues/9/comments?'))return comment?[{id:commentId,body:`${PR_RATCHET_COMMENT_MARKER}\nold`}]:[];
  if(path.includes('/commits/')&&path.includes('/check-runs?'))return{check_runs:[{id:checkId,external_id:'c'.repeat(64)}]};
  writes.push({path,init});return{};
 };
 return{writes,githubApi};
}

test('feedback envelope is strict and generated comment contains exact deep link',()=>{
 assert.ok(validatePrRatchetFeedback(input()));
 assert.equal(validatePrRatchetFeedback({...input(),command:'echo unsafe'}),null);
 const traversal=structuredClone(input());traversal.sarif.runs[0].results[0].locations[0].physicalLocation.artifactLocation.uri='../secret';assert.equal(validatePrRatchetFeedback(traversal),null);
 const mismatch=structuredClone(input());mismatch.summary.by_severity.net_new.high=0;assert.equal(validatePrRatchetFeedback(mismatch),null);
 const nonGateableUnknown=structuredClone(input());nonGateableUnknown.sarif.runs[0].results[0].properties={...nonGateableUnknown.sarif.runs[0].results[0].properties,canonicalSeverity:'UNKNOWN',gateEligible:false,gateReasons:['valid_waiver']};nonGateableUnknown.sarif.runs[0].results[1].properties={...nonGateableUnknown.sarif.runs[0].results[1].properties,canonicalSeverity:'HIGH',gateEligible:true,gateReasons:[]};nonGateableUnknown.summary.by_severity.net_new.medium=0;assert.ok(validatePrRatchetFeedback(nonGateableUnknown));
 const waived=structuredClone(input({mode:'enforcing'}));waived.summary.blocking=0;waived.sarif.runs[0].results.forEach(result=>{result.properties.gateEligible=false;result.properties.gateReasons=[...result.properties.gateReasons,'valid_waiver'];});assert.ok(validatePrRatchetFeedback(waived));
 const understated=structuredClone(input({mode:'enforcing'}));understated.summary.blocking=0;understated.sarif.runs[0].results[0].properties.gateEligible=false;assert.equal(validatePrRatchetFeedback(understated),null);
 const mixedEligibility=structuredClone(input());mixedEligibility.sarif.runs[0].results[0].properties={canonicalSeverity:'HIGH',gateEligible:true};assert.equal(validatePrRatchetFeedback(mixedEligibility),null);
 const understatedLegacy=structuredClone(input());understatedLegacy.summary.blocking=0;assert.equal(validatePrRatchetFeedback(understatedLegacy),null);
 const impossibleBlocking=structuredClone(input());impossibleBlocking.summary.blocking=3;assert.equal(validatePrRatchetFeedback(impossibleBlocking),null);
 const body=ratchetComment(input(),'https://dashboard.example/base/');
 assert.match(body,/\+2 new \/ -1 fixed \/ 7 baseline/);
 assert.match(body,/Unknown \|/);
 assert.match(body,/projects\/77\/issues\?target=c{64}/);
});

test('feedback updates one marker comment and check instead of spamming retries',async()=>{
 const fixture=apiFixture(),result=await publishPrRatchetFeedback(input(),{authorizeScope:async()=>({token:'scoped'}),githubApi:fixture.githubApi,dashboardUrl:'https://dashboard.example/base'});
 assert.equal(result.comment,'updated');
 assert.deepEqual(fixture.writes.map(row=>[row.path,row.init.method]),[
  ['repos/owner/repo/issues/comments/12','PATCH'],['repos/owner/repo/check-runs/13','PATCH'],['repos/owner/repo/code-scanning/sarifs','POST'],
 ]);
 assert.ok(fixture.writes.every(row=>!JSON.stringify(row).includes('scoped')));
});

test('unknown severity is derived from validated SARIF without changing the v1 count schema',async()=>{
 const value=input();value.sarif.runs[0].results[0].properties={...value.sarif.runs[0].results[0].properties,canonicalSeverity:'UNKNOWN',gateEligible:false,gateReasons:['valid_waiver']};value.summary.by_severity.net_new.high=0;value.summary.blocking=0;
 const body=ratchetComment(value,'https://dashboard.example/base');
 assert.match(body,/\| Net new observations \| 0 \| 0 \| 1 \| 0 \| 0 \| 1 \|/);
 const fixture=apiFixture();
 await publishPrRatchetFeedback(value,{authorizeScope:async()=>({token:'scoped'}),githubApi:fixture.githubApi,dashboardUrl:'https://dashboard.example/base'});
 const check=fixture.writes.find(row=>row.path==='repos/owner/repo/check-runs/13');
 assert.match(check.init.body.output.summary,/unknown severity/);
});

test('provider-controlled object IDs cannot become API traversal paths',async()=>{
 const fixture=apiFixture({commentId:'12/../../repos/other',checkId:'13?owner=other'}),result=await publishPrRatchetFeedback(input(),{authorizeScope:async()=>({token:'scoped'}),githubApi:fixture.githubApi,dashboardUrl:'https://dashboard.example/base'});
 assert.equal(result.comment,'created');
 assert.deepEqual(fixture.writes.map(row=>[row.path,row.init.method]),[
  ['repos/owner/repo/issues/9/comments','POST'],['repos/owner/repo/check-runs','POST'],['repos/owner/repo/code-scanning/sarifs','POST'],
 ]);
});

test('fork pull requests fail before any comment, check, or SARIF write',async()=>{
 const fixture=apiFixture({fork:true});
 await assert.rejects(()=>publishPrRatchetFeedback(input(),{authorizeScope:async()=>({token:'scoped'}),githubApi:fixture.githubApi,dashboardUrl:'https://dashboard.example'}),/fork_pull_request_feedback_denied/);
 assert.deepEqual(fixture.writes,[]);
});

test('enforcement fails closed when baseline evidence is incomplete',async()=>{
 const fixture=apiFixture(),value=input({mode:'enforcing',evidence_state:'incomplete_baseline'});value.summary.blocking=0;value.sarif.runs[0].results.forEach(result=>{result.properties.gateEligible=false;result.properties.gateReasons=[...result.properties.gateReasons,'report_incomplete'];});const result=await publishPrRatchetFeedback(value,{authorizeScope:async()=>({token:'scoped'}),githubApi:fixture.githubApi,dashboardUrl:'https://dashboard.example'});
 assert.equal(result.check_conclusion,'failure');
});

test('enforcement honors a validated zero-blocker eligibility result',async()=>{
 const fixture=apiFixture(),value=input({mode:'enforcing'});value.summary.blocking=0;value.sarif.runs[0].results.forEach(result=>{result.properties.gateEligible=false;result.properties.gateReasons=[...result.properties.gateReasons,'valid_waiver'];});
 const result=await publishPrRatchetFeedback(value,{authorizeScope:async()=>({token:'scoped'}),githubApi:fixture.githubApi,dashboardUrl:'https://dashboard.example'});
 assert.equal(result.check_conclusion,'success');
});
