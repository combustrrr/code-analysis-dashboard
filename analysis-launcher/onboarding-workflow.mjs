const MARKER='# Managed by Code Analysis Dashboard setup-pr-v1';
const WORKFLOW_PATH='.github/workflows/code-analysis-dashboard.yml';
const SHA=/^[a-f0-9]{40}$/;
const DIGEST=/^[a-f0-9]{64}$/;

const quote=value=>`'${String(value).replaceAll("'","''")}'`;

export function setupBranch(repositoryId){
  if(!Number.isSafeInteger(repositoryId)||repositoryId<=0)throw new TypeError('Invalid repository id');
  return `code-analysis/setup-${repositoryId}`;
}

export function workflowDocument({repositoryId,toolingSha,profileDigest,channels,defaultBranch,prDiffRatchetMode='off'}){
  if(!Number.isSafeInteger(repositoryId)||repositoryId<=0||!SHA.test(toolingSha||'')||!DIGEST.test(profileDigest||'')||!Array.isArray(channels)||!channels.length||channels.length>256||!channels.every(value=>/^[a-z0-9][a-z0-9.-]{0,127}$/.test(value))||typeof defaultBranch!=='string'||!defaultBranch||/[\r\n]/.test(defaultBranch)||!['off','advisory','enforcing'].includes(prDiffRatchetMode))throw new TypeError('Invalid setup workflow inputs');
  const channelJson=JSON.stringify([...new Set(channels)].sort((left,right)=>left.localeCompare(right,'en')));
  return `${MARKER}\nname: Code Analysis Dashboard profile\n\non:\n  workflow_dispatch:\n  pull_request:\n  push:\n    branches:\n      - ${quote(defaultBranch)}\n\npermissions:\n  contents: read\n\njobs:\n  repository-profile:\n    uses: combustrrr/code-analysis-dashboard/.github/workflows/reusable-onboarding.yml@${toolingSha}\n    with:\n      repository_id: ${quote(repositoryId)}\n      tooling_sha: ${quote(toolingSha)}\n      baseline_profile_digest: ${quote(profileDigest)}\n      enabled_channels_json: ${quote(channelJson)}\n      pr_diff_ratchet_mode: ${quote(prDiffRatchetMode)}\n`;
}

export function workflowPath(){return WORKFLOW_PATH;}
export function isManagedWorkflow(value){return typeof value==='string'&&value.startsWith(MARKER+'\n');}

export function unifiedWorkflowDiff(before,after,path=WORKFLOW_PATH){
  if(typeof after!=='string'||after.length>65536||typeof before!=='string'||before.length>65536)throw new TypeError('Invalid bounded workflow diff');
  const oldLines=before?before.replace(/\n$/,'').split('\n'):[],newLines=after.replace(/\n$/,'').split('\n');
  const header=`--- ${before?`a/${path}`:'/dev/null'}\n+++ b/${path}\n@@ -${before?'1,'+oldLines.length:'0,0'} +1,${newLines.length} @@\n`;
  return header+oldLines.map(line=>'-'+line).join('\n')+(oldLines.length?'\n':'')+newLines.map(line=>'+'+line).join('\n')+'\n';
}
