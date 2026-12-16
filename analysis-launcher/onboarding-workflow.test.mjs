import test from 'node:test';
import assert from 'node:assert/strict';
import {isManagedWorkflow,setupBranch,unifiedWorkflowDiff,workflowDocument} from './onboarding-workflow.mjs';

test('managed workflow is pinned, read only, and deterministic',()=>{
 const input={repositoryId:77,toolingSha:'a'.repeat(40),profileDigest:'b'.repeat(64),channels:['semgrep','gitleaks'],defaultBranch:'main',prDiffRatchetMode:'advisory'},left=workflowDocument(input),right=workflowDocument({...input,channels:['gitleaks','semgrep']});
 assert.equal(left,right);assert.ok(isManagedWorkflow(left));assert.match(left,/permissions:\n  contents: read/);assert.doesNotMatch(left,/contents: write|pull-requests: write/);assert.match(left,/reusable-onboarding\.yml@a{40}/);assert.match(left,/pr_diff_ratchet_mode: 'advisory'/);assert.equal(setupBranch(77),'code-analysis/setup-77');
});

test('workflow diff preserves an exact complete before and after image',()=>{
 const diff=unifiedWorkflowDiff('old\n','new\n','.github/workflows/code-analysis-dashboard.yml');assert.equal(diff,'--- a/.github/workflows/code-analysis-dashboard.yml\n+++ b/.github/workflows/code-analysis-dashboard.yml\n@@ -1,1 +1,1 @@\n-old\n+new\n');
});

test('workflow generation rejects unbounded or movable inputs',()=>{
 assert.throws(()=>workflowDocument({repositoryId:77,toolingSha:'main',profileDigest:'b'.repeat(64),channels:['semgrep'],defaultBranch:'main'}));
 assert.throws(()=>workflowDocument({repositoryId:77,toolingSha:'a'.repeat(40),profileDigest:'b'.repeat(64),channels:[],defaultBranch:'main'}));
 assert.throws(()=>workflowDocument({repositoryId:77,toolingSha:'a'.repeat(40),profileDigest:'b'.repeat(64),channels:['semgrep'],defaultBranch:'main',prDiffRatchetMode:'shell'}));
 assert.throws(()=>setupBranch(0));
});
