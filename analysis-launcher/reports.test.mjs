import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {reportToken} from './github-app.mjs';
import {auditReportExport,canonicalReportTarget,publicReports,reportIndexStorageKey,reportStorageKey} from './reports.mjs';

const digest=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
const identity=(repoId,branchName,prNumber,headSha)=>({schema_version:'scan-identity-v1',repo_id:repoId,branch_name:branchName,pr_number:prNumber,head_sha:headSha,key:digest([repoId,branchName,prNumber,headSha]),slot_key:digest([repoId,branchName,prNumber])});
const mainIdentity=identity(88,'main',0,'a'.repeat(40));
const otherIdentity=identity(88,'feature/pr-isolation',17,'b'.repeat(40));
const scanKey=mainIdentity.key;
const otherScanKey=otherIdentity.key;
const reportProjectConfig={schema_version:'analysis-projects-v1',execution_repository:{id:88},tooling_sha:'a'.repeat(40),workflow_definition:{schema_version:'workflow-definition-v1',sha:'d'.repeat(40),digest:'e'.repeat(64),workflows:{'.github/workflows/code-analysis-coordinator.yml':'f'.repeat(64),'.github/workflows/reusable-source.yml':'1'.repeat(64),'.github/workflows/reusable-source-full.yml':'2'.repeat(64),'.github/workflows/reusable-vendor.yml':'3'.repeat(64)}},projects:[{id:'1',source_repository:{id:1267340546,full_name:'owner/source'},profile:{mode:'portable'},preferred_branch:'main',enabled_scanners:['semgrep'],deferred_channels:{},report_budget_bytes:900000000}]};
const reportConfigFile=()=>Response.json({encoding:'base64',content:Buffer.from(JSON.stringify(reportProjectConfig)).toString('base64')});
const manifest=(repository,scanIdentity=mainIdentity,extra={})=>({schema_version:'analysis-report-v1',project_id:'1',analysis_repository:repository,checked_at:new Date().toISOString(),scan_identity:scanIdentity,storage_scope:`analysis-scans/${scanIdentity.key}`,targets:[],...extra});
const reportUrl=(repository,key=scanKey,path='manifest')=>`https://worker.example/api/public/${path}?repository=${repository}&project_id=1&scan_key=${key}`;
const githubFor=repository=>async url=>{if(String(url).endsWith(`/repos/${repository}`))return Response.json({id:88,full_name:repository,private:false,default_branch:'main'});if(String(url).includes('/contents/.github/code-analysis/projects.json'))return reportConfigFile();throw new Error(`Unexpected request: ${url}`);};

test('public report tokens are limited to one repository and read-only contents',async()=>{
 const pair=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
 const pem=Buffer.from(await crypto.subtle.exportKey('pkcs8',pair.privateKey)).toString('base64'),original=globalThis.fetch,calls=[];
 globalThis.fetch=async(url,options={})=>{calls.push({url,options});if(url.endsWith('/installation'))return Response.json({id:77});if(url.endsWith('/repos/owner/public'))return Response.json({id:88,private:false});if(url.endsWith('/access_tokens'))return Response.json({token:'test-read-only'});throw new Error('Unexpected request');};
 try{assert.equal(await reportToken({GITHUB_APP_ID:'123',GITHUB_APP_PRIVATE_KEY:pem},'owner/public'),'test-read-only');const request=calls.find(call=>call.url.endsWith('/access_tokens'));assert.deepEqual(JSON.parse(request.options.body),{repositories:['public'],permissions:{contents:'read'}});}finally{globalThis.fetch=original;}
});

test('strict report storage keys require a canonical scan identity',()=>{
 assert.equal(reportStorageKey('Owner/Repo',scanKey),`repositories/owner/repo/analysis-scans/${scanKey}/manifest.json`);
 assert.equal(reportStorageKey('Owner/Repo',scanKey,'asset.gz'),`repositories/owner/repo/analysis-scans/${scanKey}/asset.gz`);
 assert.equal(reportIndexStorageKey('Owner/Repo','1'),'repositories/owner/repo/analysis-scans/1/index.json');
 assert.throws(()=>reportStorageKey('Owner/Repo','1'),/scan identity/i);
});

test('manifest and export routes reject missing scan identity',async()=>{
 const manifestResponse=await publicReports(new Request('https://worker.example/api/public/manifest?repository=owner/repo&project_id=1'),{ANALYSIS_REPORTS:{}});
 assert.equal(manifestResponse.status,400);
 const exportResponse=await auditReportExport(new Request('https://worker/api/report-export?project_id=1&target_id=current%3A1&format=audit-zip'),{ANALYSIS_REPORTS:{}});
 assert.equal(exportResponse.status,400);
});

test('scan index is a separate strict contract and rejects report identities',async()=>{
 const original=globalThis.fetch,index={schema_version:'analysis-scan-index-v1',project_id:'1',analysis_repository:'owner/indexed',preferred_scan_key:scanKey,latest_scan_key:scanKey,available_scans:[{scan_key:scanKey,repo_id:mainIdentity.repo_id,branch_name:mainIdentity.branch_name,pr_number:mainIdentity.pr_number,head_sha:mainIdentity.head_sha}]};
 globalThis.fetch=githubFor('owner/indexed');
 const reports={get:async key=>key===reportIndexStorageKey('owner/indexed','1')?{json:async()=>index}:null};
 try{const response=await publicReports(new Request('https://worker.example/api/public/scans?repository=owner/indexed&project_id=1'),{ANALYSIS_REPORTS:reports});assert.equal(response.status,200);assert.deepEqual(await response.json(),index);assert.equal((await publicReports(new Request(`https://worker.example/api/public/scans?repository=owner/indexed&project_id=1&scan_key=${scanKey}`),{ANALYSIS_REPORTS:reports})).status,400);}finally{globalThis.fetch=original;}
});

test('branch and pull-request scan manifests remain independently addressable',async()=>{
 const original=globalThis.fetch;globalThis.fetch=githubFor('owner/isolated');
 const reports={get:async key=>key===reportStorageKey('owner/isolated',scanKey)?{json:async()=>manifest('owner/isolated',mainIdentity)}:key===reportStorageKey('owner/isolated',otherScanKey)?{json:async()=>manifest('owner/isolated',otherIdentity)}:null};
 try{for(const key of [scanKey,otherScanKey]){const response=await publicReports(new Request(reportUrl('owner/isolated',key)),{ANALYSIS_REPORTS:reports});assert.equal(response.status,200);assert.equal((await response.json()).scan_identity.key,key);}}finally{globalThis.fetch=original;}
});

test('report bootstrap batches the canonical index, manifest, and bounded initial evidence',async()=>{
 const original=globalThis.fetch;globalThis.fetch=githubFor('owner/batched');
 const bytes=new Uint8Array([31,139,8,0,1,2,3]),name='analysis-'+'c'.repeat(64)+'.json.gz',target={id:'current:1',documents:{'project-overview.json':name},assets:{[name]:{bytes:bytes.byteLength,sha256:createHash('sha256').update(bytes).digest('hex')}}};
 const index={schema_version:'analysis-scan-index-v1',project_id:'1',analysis_repository:'owner/batched',preferred_scan_key:scanKey,available_scans:[{scan_key:scanKey,repo_id:mainIdentity.repo_id,branch_name:mainIdentity.branch_name,pr_number:mainIdentity.pr_number,head_sha:mainIdentity.head_sha}]};
 const document=manifest('owner/batched',mainIdentity,{current_target_id:target.id,targets:[target]});
 const reports={get:async key=>key===reportIndexStorageKey('owner/batched','1')?{json:async()=>index}:key===reportStorageKey('owner/batched',scanKey)?{json:async()=>document}:key===reportStorageKey('owner/batched',scanKey,name)?{body:bytes}:null};
 try{
  const response=await publicReports(new Request('https://worker.example/api/public/report-bootstrap?repository=owner/batched&project_id=1&initial_document=project-overview.json'),{ANALYSIS_REPORTS:reports});
  assert.equal(response.status,200,await response.clone().text());const payload=await response.json();assert.equal(payload.schema_version,'report-bootstrap-v1');assert.equal(payload.selected_scan_key,scanKey);assert.equal(payload.manifest.scan_identity.key,scanKey);assert.equal(payload.initial_asset.name,name);assert.equal(payload.initial_asset.body_base64,Buffer.from(bytes).toString('base64'));
  const capped=await publicReports(new Request('https://worker.example/api/public/report-bootstrap?repository=owner/batched&project_id=1&initial_document=project-overview.json'),{ANALYSIS_REPORTS:reports,REPORT_BOOTSTRAP_ASSET_BYTES:'1'});assert.equal(capped.status,200);assert.equal((await capped.json()).initial_asset,null);
  assert.equal((await publicReports(new Request('https://worker.example/api/public/report-bootstrap?repository=owner/batched&project_id=1&initial_document=../../secret'),{ANALYSIS_REPORTS:reports})).status,400);
 }finally{globalThis.fetch=original;}
});

test('report identity mismatch fails closed without trying another path',async()=>{
 const original=globalThis.fetch;globalThis.fetch=githubFor('owner/mismatch');let reads=0;
 const reports={get:async key=>{reads++;return key===reportStorageKey('owner/mismatch',scanKey)?{json:async()=>manifest('owner/mismatch',otherIdentity)}:null;}};
 try{const response=await publicReports(new Request(reportUrl('owner/mismatch')),{ANALYSIS_REPORTS:reports});assert.equal(response.status,502);assert.equal((await response.json()).code,'report_identity');assert.equal(reads,1);}finally{globalThis.fetch=original;}
});

test('older immutable scan manifests remain reviewable with explicit freshness',async()=>{
 const original=globalThis.fetch;globalThis.fetch=githubFor('owner/freshness');let current=manifest('owner/freshness',mainIdentity,{checked_at:new Date(Date.now()-25*60*60*1000).toISOString()});
 const reports={get:async key=>key===reportStorageKey('owner/freshness',scanKey)?{json:async()=>current}:null};
 try{let response=await publicReports(new Request(reportUrl('owner/freshness')),{ANALYSIS_REPORTS:reports});assert.equal(response.status,200);assert.equal((await response.json()).report_freshness.status,'older');current=manifest('owner/freshness',mainIdentity,{checked_at:new Date(Date.now()-60*60*1000).toISOString()});response=await publicReports(new Request(reportUrl('owner/freshness')),{ANALYSIS_REPORTS:reports,REPORT_STALE_AFTER_MS:'7200000'});assert.equal((await response.json()).report_freshness.status,'current');}finally{globalThis.fetch=original;}
});

test('scan-qualified assets are served only from their manifest scope',async()=>{
 const original=globalThis.fetch;globalThis.fetch=githubFor('owner/assets');const name='analysis-'+'a'.repeat(64)+'.json.gz',bytes=new Uint8Array([31,139,8,0,1,2,3]);
 const target={id:'current:1',assets:{[name]:{bytes:bytes.byteLength,sha256:'a'.repeat(64)}}},document=manifest('owner/assets',mainIdentity,{current_target_id:'current:1',targets:[target]});
 const reports={get:async key=>key===reportStorageKey('owner/assets',scanKey)?{json:async()=>document}:key===reportStorageKey('owner/assets',scanKey,name)?{body:new Blob([bytes]).stream()}:null};
 try{const response=await publicReports(new Request(`${reportUrl('owner/assets',scanKey,'asset')}&asset=${name}`),{ANALYSIS_REPORTS:reports});assert.equal(response.status,200);assert.deepEqual(new Uint8Array(await response.arrayBuffer()),bytes);}finally{globalThis.fetch=original;}
});

test('audit export validates exact scan membership and streams valid ranges',async()=>{
 const bytes=Buffer.from('0123456789'),sha='a'.repeat(64),asset=`audit-${sha}.zip`,target={id:'current:1',original_target_id:'branch-main',analyzed_sha:'b'.repeat(40),audit_bundle:{asset,sha256:sha,bytes:bytes.length}},document=manifest('owner/repo',mainIdentity,{current_target_id:'current:1',targets:[target]});
 const manifestKey=reportStorageKey('owner/repo',scanKey),assetKey=reportStorageKey('owner/repo',scanKey,asset),bucket={head:async key=>key===assetKey?{size:bytes.length,httpEtag:'"etag"'}:null,get:async(key,options)=>key===manifestKey?{json:async()=>document}:key===assetKey?{body:options?.range?bytes.subarray(options.range.offset,options.range.offset+options.range.length):bytes}:null};
 const env={ANALYSIS_REPOSITORY:'owner/repo',ANALYSIS_REPORTS:bucket},base=`https://worker/api/report-export?project_id=1&target_id=current%3A1&format=audit-zip&scan_key=${scanKey}`;
 const response=await auditReportExport(new Request(base,{headers:{Range:'bytes=2-5'}}),env);assert.equal(response.status,206);assert.equal(await response.text(),'2345');const suffix=await auditReportExport(new Request(base,{headers:{Range:'bytes=-3'}}),env);assert.equal(await suffix.text(),'789');assert.equal((await auditReportExport(new Request(base.replace('current%3A1','missing')),env)).status,404);
});

test('canonical report target rejects ambiguous manifests',()=>{
 const canonical={id:'current:1',original_target_id:'branch-main'};assert.equal(canonicalReportTarget({current_target_id:'current:1',targets:[canonical,{id:'old'}]}),canonical);assert.equal(canonicalReportTarget({current_target_id:'missing',targets:[{id:'one'},{id:'two'}]}),null);
});

test('report project IDs must exist in the execution configuration',async()=>{
 const original=globalThis.fetch;let reads=0;globalThis.fetch=githubFor('owner/configured');
 try{const response=await publicReports(new Request(`https://worker.example/api/public/manifest?repository=owner/configured&project_id=2&scan_key=${scanKey}`),{ANALYSIS_REPORTS:{get:async()=>{reads++;return null;}}});assert.equal(response.status,404);assert.equal(reads,0);}finally{globalThis.fetch=original;}
});

test('an admission-only caller can never read a configured registry project through the dynamic report path',async()=>{
 const original=globalThis.fetch;globalThis.fetch=githubFor('owner/configured');
 try{
  for(const admissionOnly of [false,true]){
   let reads=0,authorized=0;const response=await publicReports(new Request(`https://worker.example/api/public/manifest?repository=owner/configured&project_id=1&scan_key=${scanKey}`),{ANALYSIS_REPORTS:{get:async()=>{reads++;return null;}}},{authorizeProject:async()=>{authorized++;return null;},admissionOnly});
   if(admissionOnly){assert.equal(response.status,404);assert.equal(authorized,1,'a configured project id is authorized as an admission, never as registry');assert.equal(reads,0);}
   else assert.equal(authorized,0,'the seed registry path is unchanged');
  }
 }finally{globalThis.fetch=original;}
});
