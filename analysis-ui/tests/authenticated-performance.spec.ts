import {expect,test} from '@playwright/test';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';

const baseline=process.env.PERF_BASELINE==='1';
const wait=(milliseconds:number)=>new Promise(resolve=>setTimeout(resolve,milliseconds));
const cors={
  'Access-Control-Allow-Origin':'http://127.0.0.1:4178',
  'Access-Control-Allow-Headers':'Authorization, Content-Type',
  'Access-Control-Allow-Methods':'GET, POST, OPTIONS',
};
const handle='p'.repeat(43);
const project='1278177697';
const execution='combustrrr/code-analysis-dashboard';
const source='combustrrr/Agentic-Kibana';
const sha='d'.repeat(40);
const scanKey=createHash('sha256').update(JSON.stringify([Number(project),'Testing',0,sha])).digest('hex');
const registry={schema_version:'project-register-v1',checked_at:new Date().toISOString(),refresh_after_seconds:90,summary:{projects:1,preparing:0,analyzing:0,needs_attention:0},execution_repository:{id:1360051890,full_name:execution},can_launch:false,can_configure:false,capabilities:{launch:false,configure:false},projects:[{id:project,source_repository:source,source_repository_id:Number(project),relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false,lifecycle:'Ready',current_report:{status:'complete',analyzed_sha:sha}}]};
const bootstrap={schema_version:'auth-bootstrap-v1',session:{handle,login:'performance-user',user_id:73,role:'read',capabilities:{read:true,write:false,admin:false},verified_at:new Date().toISOString()},registry};

test('authenticated boot overlaps the application chunk and bootstrap request',async({page,context})=>{
  test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
  await context.addInitScript(value=>sessionStorage.setItem('analysis-auth-session',value),handle);
  let mainRequestedAt=0,bootstrapRequestedAt=0;
  await page.route(/\/assets\/main-[^/]+\.js$/,async route=>{mainRequestedAt=Date.now();await wait(350);await route.continue();});
  await context.route('https://launcher.example/**',async route=>{
    const url=new URL(route.request().url());
    if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers:cors});
    if(url.pathname==='/api/bootstrap'){bootstrapRequestedAt=Date.now();await wait(350);return route.fulfill({headers:cors,json:bootstrap});}
    if(url.pathname==='/api/public/config')return route.fulfill({headers:cors,json:{require_login:true,require_report_login:true}});
    throw new Error(`Unexpected performance request ${url.pathname}`);
  });
  const startedAt=Date.now();
  await page.goto('/#/projects');
  await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
  const applicationTiming=await page.evaluate(()=>{const start=performance.getEntriesByName('analysis-auth-app-import-start').at(-1)?.startTime??0,ready=performance.getEntriesByName('analysis-auth-boot-ready').at(-1)?.startTime??0;return{start,ready};});
  const metrics={boot_spinner_ms:Math.round(applicationTiming.ready-applicationTiming.start),navigation_to_ready_ms:Date.now()-startedAt,bootstrap_start_delta_ms:bootstrapRequestedAt-mainRequestedAt,main_requested_at:mainRequestedAt,bootstrap_requested_at:bootstrapRequestedAt};
  console.log('AUTHENTICATED_BOOT_METRICS '+JSON.stringify(metrics));
  expect(mainRequestedAt).toBeGreaterThan(0);expect(bootstrapRequestedAt).toBeGreaterThan(0);expect(applicationTiming.ready).toBeGreaterThan(applicationTiming.start);
  if(!baseline){expect(metrics.bootstrap_start_delta_ms).toBeLessThan(150);expect(metrics.boot_spinner_ms).toBeLessThan(800);}
});

test('first report open batches scan index, manifest, and initial evidence',async({page,context})=>{
  test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
  await context.addInitScript(value=>sessionStorage.setItem('analysis-auth-session',value),handle);
  const firstFinding={id:'performance-fixture-finding',severity:'HIGH',category:'security_sast',message:'Performance fixture finding',file:'src/performance.ts',line:7,scanners:['fixture-scanner'],rules:['fixture-rule'],page:0};
  const projectOverview={schema_version:'project-overview-v1',analyzed_sha:sha,generated_at:new Date().toISOString(),findings:{total:1,observations:1,critical:0,high:1,located:1},coverage:{completed:1,total:1,publication_gate_satisfied:true,incomplete_channels:[]},distributions:{severity:[{label:'HIGH',count:1}],category:[{label:'security_sast',count:1}],scanner:[{label:'fixture-scanner',count:1}],rule:[{label:'fixture-rule',count:1}],directory:[{label:'src',count:1}],scanner_overlap:[]},priority_findings:[firstFinding],investigation_clusters:[]};
  const findingsCatalog={schema_version:'findings-catalog-v1',total:1,page_size:500,pages:1};
  const assetName='analysis-'+createHash('sha256').update('performance-fixture').digest('hex')+'.json.gz';
  const compressed=gzipSync(Buffer.from(JSON.stringify({'project-overview.json':projectOverview,'findings-catalog.json':findingsCatalog,'findings-pages/0.json':[firstFinding]})));
  const asset={sha256:createHash('sha256').update(compressed).digest('hex'),bytes:compressed.byteLength};
  const index={schema_version:'analysis-scan-index-v1',analysis_repository:execution,project_id:project,preferred_branch:'Testing',preferred_scan_key:scanKey,available_scans:[{scan_key:scanKey,repo_id:Number(project),branch_name:'Testing',pr_number:0,head_sha:sha}]};
  const manifest={schema_version:'analysis-report-v1',analysis_repository:execution,project_id:project,checked_at:new Date().toISOString(),scan_identity:{schema_version:'scan-identity-v1',repo_id:Number(project),branch_name:'Testing',pr_number:0,head_sha:sha,key:scanKey,slot_key:createHash('sha256').update(JSON.stringify([Number(project),'Testing',0])).digest('hex')},storage_scope:`analysis-scans/${scanKey}`,preferred_branch:'Testing',current_target_id:'published-target',targets:[{id:'published-target',label:'Testing',repository:source,source_repository:source,head_sha:sha,kind:'branch',branch:'Testing',checked_at:new Date().toISOString(),status:'complete',collected_run:43,documents:{'project-overview.json':assetName,'findings-catalog.json':assetName,'findings-pages/0.json':assetName},assets:{[assetName]:asset}}]};
  const reportPaths:string[]=[];
  await context.route('https://launcher.example/**',async route=>{
    const url=new URL(route.request().url());
    if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers:cors});
    if(url.pathname==='/api/bootstrap')return route.fulfill({headers:cors,json:bootstrap});
    if(url.pathname==='/api/public/config')return route.fulfill({headers:cors,json:{require_login:true,require_report_login:true}});
    if(url.pathname.startsWith('/api/public/')){reportPaths.push(url.pathname);await wait(180);}
    if(url.pathname==='/api/public/report-bootstrap')return route.fulfill({headers:cors,json:{schema_version:'report-bootstrap-v1',index,manifest,selected_scan_key:scanKey,initial_asset:{document:'project-overview.json',target_id:'published-target',overlay:false,name:assetName,sha256:asset.sha256,bytes:asset.bytes,body_base64:compressed.toString('base64')}}});
    if(url.pathname==='/api/public/scans')return route.fulfill({headers:cors,json:index});
    if(url.pathname==='/api/public/manifest')return route.fulfill({headers:cors,json:manifest});
    if(url.pathname==='/api/public/asset')return route.fulfill({headers:cors,body:compressed});
    throw new Error(`Unexpected performance request ${url.pathname}`);
  });
  const startedAt=Date.now();
  await page.goto(`/#/projects/${project}`);
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await expect(page.getByText('Performance fixture finding')).toBeVisible();
  const metrics={report_ready_ms:Date.now()-startedAt,serial_report_request_count:reportPaths.length,report_paths:reportPaths};
  console.log('AUTHENTICATED_REPORT_METRICS '+JSON.stringify(metrics));
  if(!baseline){expect(reportPaths).toEqual(['/api/public/report-bootstrap']);expect(metrics.report_ready_ms).toBeLessThan(2000);}
});
