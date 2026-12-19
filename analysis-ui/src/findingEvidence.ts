export type FindingEvidenceState='observed'|'reproduced'|'confirmed'|'disputed'|'false_positive'|'accepted_risk'|'incomplete'|'fixed'|'regressed';
export type FindingSourceClassification='production_source'|'generated_source'|'test_source'|'benchmark_fixture'|'security_canary'|'third_party_artifact'|'unknown';
type SourceIdentity={repository:string;branch_name:string;pr_number:number|null;head_sha:string;workflow_run_id:number|string|null;workflow_run_attempt:number|null};
type ScannerIdentity={scanner_families:string[];scanner_versions:string[];tooling_sha:string|null;profile_digest:string|null};
type PolicyIdentity={policy_digest:string|null};
type Authorization={kind:'system'|'authorized_reviewer';evidence_ref:string|null};
type EvidenceSupport={source_identity:SourceIdentity;scanner_identity:ScannerIdentity;policy_identity:PolicyIdentity;supporting_evidence_refs:string[]};
export type FindingEvidence={schema_version:'finding-evidence-state-v1';state:FindingEvidenceState;source_classification:FindingSourceClassification;gate_candidate:boolean;gate_reasons:string[];current_support:EvidenceSupport;transition_history:{from_state:FindingEvidenceState|null;to_state:FindingEvidenceState;actor:string;occurred_at:string;reason:string;expires_at:string|null;authorization:Authorization;source_identity:SourceIdentity;scanner_identity:ScannerIdentity;policy_identity:PolicyIdentity;supporting_evidence_refs:string[]}[]};

const states=new Set<FindingEvidenceState>(['observed','reproduced','confirmed','disputed','false_positive','accepted_risk','incomplete','fixed','regressed']);
const classifications=new Set<FindingSourceClassification>(['production_source','generated_source','test_source','benchmark_fixture','security_canary','third_party_artifact','unknown']);
const reviewStates=new Set<FindingEvidenceState>(['confirmed','disputed','false_positive','accepted_risk']);
const gateReasons=new Set(['candidate','ai_advisory','external_evidence','non_production_source','unknown_source_classification','missing_stable_identity','incomplete_evidence']);
const transitions:Record<FindingEvidenceState,Set<FindingEvidenceState>>={
 observed:new Set(['reproduced','confirmed','disputed','false_positive','incomplete','fixed']),
 reproduced:new Set(['confirmed','disputed','false_positive','incomplete','fixed']),
 confirmed:new Set(['accepted_risk','disputed','false_positive','fixed','incomplete']),
 disputed:new Set(['observed','reproduced','confirmed','false_positive','incomplete']),
 false_positive:new Set(['observed','regressed','incomplete']),
 accepted_risk:new Set(['confirmed','fixed','regressed','incomplete']),
 incomplete:new Set(['observed','reproduced']),
 fixed:new Set(['regressed']),
 regressed:new Set(['reproduced','confirmed','accepted_risk','fixed','incomplete']),
};
const record=(value:unknown):value is Record<string,unknown>=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const exact=(value:Record<string,unknown>,keys:string[])=>Object.keys(value).length===keys.length&&keys.every(key=>Object.hasOwn(value,key));
const strings=(value:unknown):value is string[]=>Array.isArray(value)&&value.every(item=>typeof item==='string'&&item.length>0);
const boundedUniqueStrings=(value:unknown,min:number,max:number,itemMax:number):value is string[]=>strings(value)&&value.length>=min&&value.length<=max&&new Set(value).size===value.length&&value.every(item=>item.length<=itemMax);
const rfc3339=/^([0-9]{4})-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])$/;
const timestamp=(value:unknown)=>{
 if(typeof value!=='string')return false;
 const match=rfc3339.exec(value);if(!match)return false;
 const year=Number(match[1]),month=Number(match[2]),day=Number(match[3]);
 if(year<1)return false;
 const leap=year%4===0&&(year%100!==0||year%400===0);
 const days=[31,leap?29:28,31,30,31,30,31,31,30,31,30,31];
 return day<=days[month-1]&&Number.isFinite(Date.parse(value));
};
const digest=(value:unknown,length:number)=>value===null||typeof value==='string'&&new RegExp(`^[0-9a-f]{${length}}$`).test(value);

function validSource(value:unknown):value is SourceIdentity{
 if(!record(value)||!exact(value,['repository','branch_name','pr_number','head_sha','workflow_run_id','workflow_run_attempt']))return false;
 return typeof value.repository==='string'&&/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(value.repository)&&typeof value.branch_name==='string'&&value.branch_name.length>0&&value.branch_name.length<=255&&typeof value.head_sha==='string'&&value.head_sha.length>0&&value.head_sha.length<=40&&(value.pr_number===null||Number.isInteger(value.pr_number)&&Number(value.pr_number)>0)&&(value.workflow_run_id===null||typeof value.workflow_run_id==='string'&&/^[1-9][0-9]*$/.test(value.workflow_run_id)&&value.workflow_run_id.length<=100||Number.isInteger(value.workflow_run_id)&&Number(value.workflow_run_id)>0)&&(value.workflow_run_attempt===null||Number.isInteger(value.workflow_run_attempt)&&Number(value.workflow_run_attempt)>0);
}
function validScanner(value:unknown):value is ScannerIdentity{
 if(!record(value)||!exact(value,['scanner_families','scanner_versions','tooling_sha','profile_digest']))return false;
 return boundedUniqueStrings(value.scanner_families,1,Number.MAX_SAFE_INTEGER,200)&&boundedUniqueStrings(value.scanner_versions,0,Number.MAX_SAFE_INTEGER,200)&&digest(value.tooling_sha,40)&&digest(value.profile_digest,64);
}
function validPolicy(value:unknown):value is PolicyIdentity{return record(value)&&exact(value,['policy_digest'])&&digest(value.policy_digest,64)}
function validAuthorization(value:unknown):value is Authorization{return record(value)&&exact(value,['kind','evidence_ref'])&&(value.kind==='system'||value.kind==='authorized_reviewer')&&(value.evidence_ref===null||typeof value.evidence_ref==='string'&&value.evidence_ref.length>0&&value.evidence_ref.length<=500)}
function validSupport(value:unknown):value is EvidenceSupport{return record(value)&&exact(value,['source_identity','scanner_identity','policy_identity','supporting_evidence_refs'])&&validSource(value.source_identity)&&validScanner(value.scanner_identity)&&validPolicy(value.policy_identity)&&boundedUniqueStrings(value.supporting_evidence_refs,1,100,500)}
function exactProvenance(source:SourceIdentity,scanner:ScannerIdentity,policy:PolicyIdentity){return /^[0-9a-f]{40}$/.test(source.head_sha)&&(typeof source.workflow_run_id==='number'?source.workflow_run_id>0:/^[1-9][0-9]*$/.test(source.workflow_run_id||''))&&source.workflow_run_attempt!==null&&/^[0-9a-f]{40}$/.test(scanner.tooling_sha||'')&&/^[0-9a-f]{64}$/.test(scanner.profile_digest||'')&&/^[0-9a-f]{64}$/.test(policy.policy_digest||'')}

export function legacyFindingEvidence(findingId:string):FindingEvidence{
 const source_identity={repository:'unknown/unknown',branch_name:'unknown',pr_number:null,head_sha:'unknown',workflow_run_id:null,workflow_run_attempt:null};
 const scanner_identity={scanner_families:['Unknown'],scanner_versions:[],tooling_sha:null,profile_digest:null};
 const policy_identity={policy_digest:null};
 const supporting_evidence_refs=[findingId||'historical-row'];
 return{schema_version:'finding-evidence-state-v1',state:'incomplete',source_classification:'unknown',gate_candidate:false,gate_reasons:['incomplete_evidence','unknown_source_classification'],current_support:{source_identity,scanner_identity,policy_identity,supporting_evidence_refs},transition_history:[{from_state:null,to_state:'incomplete',actor:'system:historical-reader',occurred_at:'1970-01-01T00:00:00Z',reason:'This historical report has no valid finding evidence-state metadata. No confirmed state is inferred.',expires_at:null,authorization:{kind:'system',evidence_ref:null},source_identity,scanner_identity,policy_identity,supporting_evidence_refs} ]};
}

export function normalizeFindingEvidence(value:unknown,findingId:string):FindingEvidence{
 if(!record(value)||!exact(value,['schema_version','state','source_classification','gate_candidate','gate_reasons','current_support','transition_history'])||value.schema_version!=='finding-evidence-state-v1'||!states.has(value.state as FindingEvidenceState)||!classifications.has(value.source_classification as FindingSourceClassification)||typeof value.gate_candidate!=='boolean'||!strings(value.gate_reasons)||value.gate_reasons.length>16||new Set(value.gate_reasons).size!==value.gate_reasons.length||!value.gate_reasons.every(reason=>gateReasons.has(reason))||!validSupport(value.current_support)||!Array.isArray(value.transition_history)||value.transition_history.length===0||value.transition_history.length>100)return legacyFindingEvidence(findingId);
 const currentSupport=value.current_support as EvidenceSupport;
 let prior:FindingEvidenceState|null=null,priorTime=-Infinity,repository='';
 for(const raw of value.transition_history){
  const keys=['from_state','to_state','actor','occurred_at','reason','expires_at','authorization','source_identity','scanner_identity','policy_identity','supporting_evidence_refs'];
  if(!record(raw)||!exact(raw,keys)||raw.from_state!==prior||!states.has(raw.to_state as FindingEvidenceState)||typeof raw.actor!=='string'||!raw.actor||raw.actor.length>200||typeof raw.reason!=='string'||!raw.reason||raw.reason.length>2000||!timestamp(raw.occurred_at)||!validAuthorization(raw.authorization)||!validSource(raw.source_identity)||!validScanner(raw.scanner_identity)||!validPolicy(raw.policy_identity)||!boundedUniqueStrings(raw.supporting_evidence_refs,1,100,500))return legacyFindingEvidence(findingId);
  const next=raw.to_state as FindingEvidenceState,time=Date.parse(raw.occurred_at as string);
  if(time<priorTime||(prior===null?!['observed','incomplete'].includes(next):!transitions[prior].has(next)))return legacyFindingEvidence(findingId);
  if(repository&&raw.source_identity.repository!==repository)return legacyFindingEvidence(findingId);
  repository=raw.source_identity.repository;priorTime=time;
  if(raw.authorization.kind==='authorized_reviewer'&&!raw.authorization.evidence_ref)return legacyFindingEvidence(findingId);
  if(reviewStates.has(next)&&(raw.authorization.kind!=='authorized_reviewer'||!raw.authorization.evidence_ref||!exactProvenance(raw.source_identity,raw.scanner_identity,raw.policy_identity)))return legacyFindingEvidence(findingId);
  if(['reproduced','fixed','regressed'].includes(next)&&!exactProvenance(raw.source_identity,raw.scanner_identity,raw.policy_identity))return legacyFindingEvidence(findingId);
  if(next==='reproduced'&&!raw.supporting_evidence_refs.some(ref=>ref.startsWith('reproduction:')||ref.startsWith('scan:')||ref.startsWith('artifact:')))return legacyFindingEvidence(findingId);
  if(['fixed','regressed'].includes(next)&&!raw.supporting_evidence_refs.some(ref=>ref.startsWith('scan:')))return legacyFindingEvidence(findingId);
  if(prior!==null&&['fixed','regressed'].includes(next)){const previous=value.transition_history[value.transition_history.indexOf(raw)-1];if(!record(previous)||!validSource(previous.source_identity)||previous.source_identity.head_sha===raw.source_identity.head_sha)return legacyFindingEvidence(findingId)}
  if(next==='accepted_risk'){if(!timestamp(raw.expires_at)||Date.parse(raw.expires_at as string)<=time)return legacyFindingEvidence(findingId)}else if(raw.expires_at!==null)return legacyFindingEvidence(findingId);
  prior=next;
 }
 if(prior!==value.state)return legacyFindingEvidence(findingId);
 const reasons=value.gate_reasons as string[],classification=value.source_classification as FindingSourceClassification;
 const latest=value.transition_history.at(-1)!;
 if(['repository','branch_name','pr_number','head_sha'].some(key=>currentSupport.source_identity[key as keyof SourceIdentity]!==latest.source_identity[key as keyof SourceIdentity]))return legacyFindingEvidence(findingId);
 if(value.gate_candidate&&(classification!=='production_source'||reasons.length!==1||reasons[0]!=='candidate'||!exactProvenance(latest.source_identity,latest.scanner_identity,latest.policy_identity)||!exactProvenance(currentSupport.source_identity,currentSupport.scanner_identity,currentSupport.policy_identity))||!value.gate_candidate&&reasons.includes('candidate'))return legacyFindingEvidence(findingId);
 if(classification==='unknown'&&!reasons.includes('unknown_source_classification')||!['production_source','unknown'].includes(classification)&&!reasons.includes('non_production_source'))return legacyFindingEvidence(findingId);
 return value as FindingEvidence;
}

export function findingEvidenceEvaluationTime(value:string|number|undefined):number{
 const parsed=typeof value==='number'?value:typeof value==='string'&&timestamp(value)?Date.parse(value):Number.NaN;
 return Number.isFinite(parsed)?parsed:Number.POSITIVE_INFINITY;
}

export function effectiveFindingEvidenceState(evidence:FindingEvidence,evaluatedAt:string|number|undefined):FindingEvidenceState{
 if(evidence.state!=='accepted_risk')return evidence.state;
 const latest=evidence.transition_history.at(-1);
 if(!latest?.expires_at||Date.parse(latest.expires_at)>findingEvidenceEvaluationTime(evaluatedAt))return evidence.state;
 return latest.from_state||'confirmed';
}
