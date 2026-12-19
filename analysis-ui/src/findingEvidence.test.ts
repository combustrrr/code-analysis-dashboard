import {describe,expect,it} from 'vitest';
import {effectiveFindingEvidenceState,findingEvidenceEvaluationTime,legacyFindingEvidence,normalizeFindingEvidence} from './findingEvidence';

const valid=()=>{const support={source_identity:{repository:'owner/repo',branch_name:'main',pr_number:null,head_sha:'a'.repeat(40),workflow_run_id:1,workflow_run_attempt:1},scanner_identity:{scanner_families:['Semgrep'],scanner_versions:['1.0'],tooling_sha:'b'.repeat(40),profile_digest:'c'.repeat(64)},policy_identity:{policy_digest:'d'.repeat(64)},supporting_evidence_refs:['obs:1']};return{schema_version:'finding-evidence-state-v1',state:'observed',source_classification:'production_source',gate_candidate:true,gate_reasons:['candidate'],current_support:structuredClone(support),transition_history:[{from_state:null,to_state:'observed',actor:'system:canonicalizer',occurred_at:'2026-12-18T00:00:00Z',reason:'Scanner observation.',expires_at:null,authorization:{kind:'system',evidence_ref:null},...support}]};};

describe('finding evidence reader',()=>{
 it('accepts a continuous strict observation',()=>expect(normalizeFindingEvidence(valid(),'id').state).toBe('observed'));
 it('fails malformed and falsely confirmed report data closed',()=>{
  expect(normalizeFindingEvidence({state:'confirmed'},'id')).toEqual(legacyFindingEvidence('id'));
  const forged=valid();forged.state='confirmed';forged.transition_history[0].to_state='confirmed';
  expect(normalizeFindingEvidence(forged,'id').state).toBe('incomplete');
 });
 it('rejects inconsistent candidate metadata',()=>{
  const forged=valid();forged.source_classification='test_source';
  expect(normalizeFindingEvidence(forged,'id').state).toBe('incomplete');
 });
 it('matches server provenance and authorization validation',()=>{
  const emptyRun=valid() as any;emptyRun.transition_history[0].source_identity.workflow_run_id='';
  expect(normalizeFindingEvidence(emptyRun,'id').state).toBe('incomplete');
  const unretained=valid();unretained.transition_history[0].authorization={kind:'authorized_reviewer',evidence_ref:null};
  expect(normalizeFindingEvidence(unretained,'id').state).toBe('incomplete');
  const longBranch=valid();longBranch.transition_history[0].source_identity.branch_name='x'.repeat(256);
  expect(normalizeFindingEvidence(longBranch,'id').state).toBe('incomplete');
  const duplicateRefs=valid();duplicateRefs.transition_history[0].supporting_evidence_refs=['scan:1','scan:1'];
  expect(normalizeFindingEvidence(duplicateRefs,'id').state).toBe('incomplete');
  const crossSupport=valid();crossSupport.current_support.source_identity.repository='evil/other';
  expect(normalizeFindingEvidence(crossSupport,'id').state).toBe('incomplete');
  const longReason=valid();longReason.transition_history[0].reason='x'.repeat(2001);
  expect(normalizeFindingEvidence(longReason,'id').state).toBe('incomplete');
  for(const value of ['', '2026-12-18T00:00:00','2026-12-18T00:00:00+0000','2026-02-30T00:00:00Z','2026-01-01T24:00:00Z','Thu, 01 Jan 2026 00:00:00 Z','2026-01-01 00:00:00Z','20260101T000000Z','2026-01-01T00:00:00.1234567Z']){
   expect(findingEvidenceEvaluationTime(value)).toBe(Number.POSITIVE_INFINITY);
   const malformed=valid();malformed.transition_history[0].occurred_at=value;
   expect(normalizeFindingEvidence(malformed,'id').state).toBe('incomplete');
  }
 });
 it('treats an expired accepted risk as its prior confirmed state',()=>{
  const value=valid() as any;
  value.state='accepted_risk';
  value.transition_history.push({...structuredClone(value.transition_history[0]),from_state:'observed',to_state:'confirmed',actor:'reviewer:1',occurred_at:'2026-12-18T01:00:00Z',reason:'Confirmed with retained impact evidence.',authorization:{kind:'authorized_reviewer',evidence_ref:'review:1'}});
  value.transition_history.push({...structuredClone(value.transition_history[1]),from_state:'confirmed',to_state:'accepted_risk',occurred_at:'2026-12-18T02:00:00Z',reason:'Temporary accepted risk.',expires_at:'2026-12-19T02:00:00Z',authorization:{kind:'authorized_reviewer',evidence_ref:'review:2'}});
  const evidence=normalizeFindingEvidence(value,'id');
  expect(effectiveFindingEvidenceState(evidence,'2026-12-18T03:00:00Z')).toBe('accepted_risk');
  expect(effectiveFindingEvidenceState(evidence,Date.parse('2026-12-19T03:00:00Z'))).toBe('confirmed');
  expect(effectiveFindingEvidenceState(evidence,undefined)).toBe('confirmed');
 });
});
