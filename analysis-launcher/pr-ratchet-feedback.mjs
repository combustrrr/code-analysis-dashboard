const SHA=/^[a-f0-9]{40}$/i,DIGEST=/^[a-f0-9]{64}$/i,REPOSITORY=/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const FINDING=/^(?:sid-v1|ai-finding-v1|external-sarif-v1):[a-f0-9]{64}$/i,SAFE_PATH=/^(?!\/)(?!.*(?:^|\/)\.\.(?:\/|$))[A-Za-z0-9._\/@+\[\]-]+$/;
const MARKER='<!-- code-analysis-pr-diff-ratchet:v1 -->';
const LEGACY_COUNTS=new Set(['critical','high','medium','low','info']),COUNTS=new Set([...LEGACY_COUNTS,'unknown']);
const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
const exact=(value,keys)=>object(value)&&Object.keys(value).every(key=>keys.has(key))&&[...keys].every(key=>Object.hasOwn(value,key));
const boundedCount=value=>Number.isSafeInteger(value)&&value>=0&&value<=100000;
const githubObjectId=value=>Number.isSafeInteger(value)&&value>0?String(value):null;

function validateCounts(value){const keys=Object.hasOwn(value||{},'unknown')?COUNTS:LEGACY_COUNTS;return exact(value,keys)&&[...keys].every(key=>boundedCount(value[key]));}

export function validatePrRatchetFeedback(value){
 const keys=new Set(['schema_version','repository','repository_id','admission','identity','mode','evidence_state','severity_threshold','summary','sarif']),identityKeys=new Set(['repo_id','branch_name','pr_number','head_sha','base_sha','scan_key','tooling_sha','workflow_run_id','workflow_run_attempt']),summaryKeys=new Set(['net_new','fixed','existing_baseline','blocking','by_severity']),severityKeys=new Set(['net_new','fixed','existing_baseline']);
 if(!exact(value,keys)||value.schema_version!=='pr-diff-feedback-v1'||!REPOSITORY.test(value.repository||'')||!Number.isSafeInteger(value.repository_id)||value.repository_id<=0||!exact(value.identity,identityKeys)||value.identity.repo_id!==value.repository_id||typeof value.identity.branch_name!=='string'||!value.identity.branch_name||value.identity.branch_name.length>255||!Number.isSafeInteger(value.identity.pr_number)||value.identity.pr_number<=0||!SHA.test(value.identity.head_sha||'')||!SHA.test(value.identity.base_sha||'')||!DIGEST.test(value.identity.scan_key||'')||!SHA.test(value.identity.tooling_sha||'')||!Number.isSafeInteger(value.identity.workflow_run_id)||value.identity.workflow_run_id<=0||!Number.isSafeInteger(value.identity.workflow_run_attempt)||value.identity.workflow_run_attempt<=0||!['advisory','enforcing'].includes(value.mode)||!['complete','incomplete_baseline'].includes(value.evidence_state)||!['info','low','medium','high','critical'].includes(value.severity_threshold)||!exact(value.summary,summaryKeys)||!['net_new','fixed','existing_baseline','blocking'].every(key=>boundedCount(value.summary[key]))||!exact(value.summary.by_severity,severityKeys)||![...severityKeys].every(key=>validateCounts(value.summary.by_severity[key]))||!object(value.sarif)||value.sarif.version!=='2.1.0'||!Array.isArray(value.sarif.runs)||value.sarif.runs.length!==1||JSON.stringify(value.sarif).length>900000)return null;
 const run=value.sarif.runs[0],results=run?.results;if(!object(run)||!Array.isArray(results)||results.length!==value.summary.net_new||results.length>100000||run?.automationDetails?.id!==`pr/${value.identity.pr_number}/${value.identity.scan_key}`||results.some(result=>{const physical=result?.locations?.[0]?.physicalLocation,uri=physical?.artifactLocation?.uri,line=physical?.region?.startLine,fingerprint=result?.partialFingerprints?.['codeAnalysisFindingId/v1'];return!object(result)||!SAFE_PATH.test(uri||'')||line!==undefined&&(!Number.isSafeInteger(line)||line<1)||!FINDING.test(fingerprint||'');}))return null;
 return value;
}

export function ratchetComment(value,dashboardUrl){
 const count=value.summary.by_severity.net_new,link=`${dashboardUrl.replace(/\/$/,'')}/#/projects/${value.repository_id}/issues?target=${value.identity.scan_key}`;
 return `${MARKER}\n## Code Analysis PR diff ratchet\n\n**+${value.summary.net_new} new / -${value.summary.fixed} fixed / ${value.summary.existing_baseline} baseline** · ${value.mode} · threshold ${value.severity_threshold}\n\n| Severity | Critical | High | Medium | Low | Info | Unknown |\n| --- | ---: | ---: | ---: | ---: | ---: | ---: |\n| Net new | ${count.critical} | ${count.high} | ${count.medium} | ${count.low} | ${count.info} | ${count.unknown||0} |\n\nEvidence: **${value.evidence_state.replaceAll('_',' ')}**. Blocking findings: **${value.summary.blocking}**.\n\n[Open this exact PR scan in the dashboard](${link})\n`;
}

export async function publishPrRatchetFeedback(value,{authorizeScope,githubApi,dashboardUrl}){
 const input=validatePrRatchetFeedback(value);if(!input)throw new TypeError('Invalid PR diff feedback envelope');
 const {token}=await authorizeScope(input),repo=input.repository,pr=await githubApi(`repos/${repo}/pulls/${input.identity.pr_number}`,token);
 if(pr?.base?.repo?.id!==input.repository_id||pr?.head?.repo?.id!==input.repository_id)throw new Error('fork_pull_request_feedback_denied');
 if(String(pr.head?.sha||'').toLowerCase()!==input.identity.head_sha.toLowerCase()||String(pr.base?.sha||'').toLowerCase()!==input.identity.base_sha.toLowerCase())throw new Error('stale_pull_request_identity');
 const body=ratchetComment(input,dashboardUrl),comments=await githubApi(`repos/${repo}/issues/${input.identity.pr_number}/comments?per_page=100`,token),existing=Array.isArray(comments)?comments.find(row=>typeof row?.body==='string'&&row.body.includes(MARKER)):null,existingId=githubObjectId(existing?.id);
 if(existingId){if(existing.body!==body)await githubApi(`repos/${repo}/issues/comments/${existingId}`,token,{method:'PATCH',body:{body}});}
 else await githubApi(`repos/${repo}/issues/${input.identity.pr_number}/comments`,token,{method:'POST',body:{body}});
 const checkName='Code Analysis PR diff ratchet',checks=await githubApi(`repos/${repo}/commits/${input.identity.head_sha}/check-runs?check_name=${encodeURIComponent(checkName)}&per_page=100`,token,{accept:'application/vnd.github+json'}),check=(checks?.check_runs||[]).find(row=>row?.external_id===input.identity.scan_key),checkId=githubObjectId(check?.id),conclusion=input.evidence_state!=='complete'?(input.mode==='enforcing'?'failure':'neutral'):input.mode==='enforcing'&&input.summary.blocking?'failure':input.summary.blocking?'neutral':'success',checkBody={name:checkName,head_sha:input.identity.head_sha,status:'completed',conclusion,external_id:input.identity.scan_key,details_url:`${dashboardUrl.replace(/\/$/,'')}/#/projects/${input.repository_id}/issues?target=${input.identity.scan_key}`,output:{title:`+${input.summary.net_new} new / -${input.summary.fixed} fixed / ${input.summary.existing_baseline} baseline`,summary:`${input.summary.blocking} finding(s) at or above ${input.severity_threshold}; mode ${input.mode}; evidence ${input.evidence_state}.`}};
 if(checkId){const update={...checkBody};delete update.head_sha;await githubApi(`repos/${repo}/check-runs/${checkId}`,token,{method:'PATCH',body:update});}else await githubApi(`repos/${repo}/check-runs`,token,{method:'POST',body:checkBody});
 await githubApi(`repos/${repo}/code-scanning/sarifs`,token,{method:'POST',body:{commit_sha:input.identity.head_sha,ref:`refs/pull/${input.identity.pr_number}/head`,sarif:input.sarif,checkout_uri:`https://github.com/${repo}`}});
 return{schema_version:'pr-diff-feedback-result-v1',comment:existingId?'updated':'created',check_conclusion:conclusion,sarif_results:input.sarif.runs[0].results?.length||0};
}

export const PR_RATCHET_COMMENT_MARKER=MARKER;
