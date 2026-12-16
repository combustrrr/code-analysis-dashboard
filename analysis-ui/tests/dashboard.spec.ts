import {expect,test,type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const PROJECT='/#/projects/1278177697';
async function expectAxeClean(page:Page){
 const result=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 expect(result.violations,JSON.stringify(result.violations,null,2)).toEqual([]);
}

test.describe('production shell',()=>{
 test('serves the configured favicon and modern routes only',async({page})=>{
  const favicon=await page.request.get('/favicon.svg');expect(favicon.ok()).toBe(true);
  await page.goto('/#/projects');
  await expect(page.getByRole('heading',{name:'Projects',level:1})).toBeVisible();
  await page.goto('/#/not-a-route');
  await expect(page.getByRole('heading',{name:'Projects',level:1})).toBeVisible();
  await expect(page).toHaveURL(/#\/not-a-route$/);
 });

 test('authenticated header icons remain compact and cannot expand the shell',async({page})=>{
  await page.goto('/#/projects');
  await expect(page.getByRole('heading',{name:'Projects',level:1})).toBeVisible();
  const geometry=await page.evaluate(()=>({
   header:document.querySelector('.shell-header')?.getBoundingClientRect().height||0,
   icons:[...document.querySelectorAll('.shell-header .ui-icon')].map(icon=>icon.getBoundingClientRect().width),
  }));
  expect(geometry.header).toBeLessThanOrEqual(100);
  expect(geometry.icons.length).toBeGreaterThan(0);
  expect(Math.max(...geometry.icons)).toBeLessThanOrEqual(20);
 });

 test('project register primary actions keep accessible text in the light theme',async({page})=>{
  await page.goto('/#/projects');
  await expect(page.getByRole('heading',{name:'Projects',level:1})).toBeVisible();
  await page.evaluate(()=>document.documentElement.dataset.theme='light');
  await page.evaluate(()=>{
   const shell=document.createElement('div');
   shell.className='projects-shell';
   const actions=document.createElement('div');
   actions.className='project-record-actions';
   const link=document.createElement('a');
   link.className='project-action project-action-primary';
   link.href='#/projects/test/run';
   link.textContent='Run analysis';
   actions.append(link);
   shell.append(actions);
   document.body.append(shell);
  });
  const primaryAction=page.locator('.project-record-actions .project-action-primary').first();
  await expect(primaryAction).toBeVisible();
  await expect(primaryAction).toHaveCSS('color','rgb(255, 255, 255)');
  await primaryAction.hover();
  await expect(primaryAction).toHaveCSS('color','rgb(255, 255, 255)');
 });

 test('project overview keeps one explicit run action and immutable revision context',async({page})=>{
  await page.goto(PROJECT);
  await expect(page.getByLabel('Selected analysis revision')).toContainText('Agentic-Kibana');
  await expect(page.getByLabel('Selected analysis revision')).toContainText(/Revision/);
  await expect(page.getByLabel('Target revision')).toHaveCount(0);
  await expect(page.getByRole('link',{name:'Run analysis'})).toHaveCount(1);
  await expect(page.getByRole('tab',{name:/Overview/})).toHaveAttribute('aria-selected','true');
  await expect(page.getByText('CURRENT REVIEW OBJECTIVE',{exact:true})).toBeVisible();
  await expect(page.getByRole('heading',{name:/Validate critical findings|Triage high-severity findings|Close the scanner coverage gaps|Review the leading evidence clusters/})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Where should the review focus?'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Investigation plan'})).toBeVisible();
  await expect(page.getByRole('button',{name:/Review critical findings|Review high findings|Review all issues/})).toBeVisible();
  await expect(page.locator('.overview-chart')).toHaveCount(5);
  await expect(page.getByLabel('Finding counts by severity')).toBeVisible();
  await expect(page.getByLabel('Finding counts by scanner')).toBeVisible();
  await expect(page.getByLabel('Finding counts by rule')).toBeVisible();
 });

 test('issues support search, grouping, advanced filters, and evidence',async({page})=>{
  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Findings to investigate'})).toBeVisible();
  await page.getByRole('button',{name:'Load complete catalog'}).click();
  await expect(page.getByLabel('Search issues')).toBeVisible();
  await expect(page.getByText('How to read this evidence')).toBeVisible();
  await expect(page.getByText(/scanner.*support.*finding/i).first()).toBeVisible();
  await page.locator('.path-multi-picker summary').first().click();
  const severityOptions=page.getByLabel('Severities options').getByRole('option');
  await severityOptions.first().click();
  await severityOptions.first().click();
  await expect.poll(async()=>new URL(page.url()).hash.match(/severity=/g)?.length||0).toBe(2);
  await page.locator('.path-multi-picker summary').first().click();
  await expect(page.getByLabel('Location',{exact:true})).toBeVisible();
  await page.getByLabel('Location',{exact:true}).fill('Any file and line');
  await expect(page).toHaveURL(/location=located/);
  await page.getByLabel('Search issues').fill('CVE-2026-42561');
  await expect(page).toHaveURL(/q=CVE-2026-42561/);
  await expect(page.locator('.ant-table-tbody > tr.ant-table-row').first()).toBeVisible();
  await page.getByLabel('Group issues').selectOption('rule');
  await expect(page).toHaveURL(/group=rule/);
  await expect(page.getByText(/finding/).first()).toBeVisible();
  await page.getByRole('button',{name:'More filters'}).click();
  for(const label of ['Annotation sources','Workflows','Jobs','Annotation levels','Correlated scanners'])await expect(page.locator('.path-multi-picker summary').filter({hasText:new RegExp(label,'i')})).toBeVisible();
  await page.locator('.path-multi-picker summary').filter({hasText:/Choose files/i}).click();
  const pathOptions=page.getByLabel('Files options').getByRole('option');
  await expect(pathOptions.first()).toBeVisible();
  await pathOptions.first().click();
  await pathOptions.first().click();
  await expect(page.getByLabel('Files selected values')).toContainText('Clear files');
  await expect.poll(async()=>new URL(page.url()).hash.match(/file=/g)?.length||0).toBe(2);
  await page.locator('.path-multi-picker summary').filter({hasText:/files selected/i}).click();
  await page.getByRole('button',{name:'Clear filters',exact:true}).click();
  await page.getByLabel('Group issues').selectOption('none');
  await page.locator('.issue-link').first().click();
  await expect(page.locator('.filters')).toBeHidden();
  await expect(page.getByRole('button',{name:'Back to findings'})).toBeVisible();
  await expect.poll(async()=>page.locator('.evidence-panel').evaluate(element=>element.getBoundingClientRect().width/window.innerWidth)).toBeGreaterThan(.9);
  await expect(page.getByText('Reported by',{exact:true})).toBeVisible();
  await expect(page.getByText('Rules applied',{exact:true})).toBeVisible();
  await expect(page.getByRole('link',{name:'Open code on GitHub'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Code at the reported location'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Why this was reported'})).toBeVisible();
 });

 test('complete catalog loading is bounded and retries only missing pages',async({page})=>{
  const requests=new Map<number,number>();let active=0,peak=0,failPageFive=true;
  await page.route('**/data/reports/retained/findings-catalog.json',route=>route.fulfill({json:{schema_version:'findings-catalog-v1',total:13,page_size:1,pages:13}}));
  await page.route('**/data/reports/retained/findings-pages/*.json',async route=>{
   const match=route.request().url().match(/findings-pages\/(\d+)\.json/),pageNumber=Number(match?.[1]??-1);
   requests.set(pageNumber,(requests.get(pageNumber)||0)+1);active+=1;peak=Math.max(peak,active);
   if(pageNumber===5&&failPageFive){failPageFive=false;active-=1;await route.fulfill({status:503,contentType:'application/json',body:'{"error":"temporary"}'});return;}
   await new Promise(resolve=>setTimeout(resolve,20));active-=1;
   await route.fulfill({json:[{id:`bounded-page-${pageNumber}`,severity:'LOW',category:'QUALITY',message:`Finding page ${pageNumber}`,file:`src/page-${pageNumber}.ts`,line:1,scanners:['Fixture scanner'],rules:['fixture-rule'],observation_count:1,scanner_family_count:1,page:pageNumber}]});
  });
  await page.goto(PROJECT+'/issues');
  await page.getByRole('button',{name:'Load complete catalog'}).click();
  await expect(page.getByRole('button',{name:'Retry remaining pages'})).toBeVisible();
  expect(peak).toBeLessThanOrEqual(4);
  const retainedPages=[...requests.keys()].filter(pageNumber=>pageNumber!==5);
  expect(retainedPages.length).toBeGreaterThan(0);
  for(const pageNumber of retainedPages)expect(requests.get(pageNumber)).toBe(1);
  await page.getByRole('button',{name:'Retry remaining pages'}).click();
  await expect(page.getByLabel('Search issues')).toBeVisible();
  expect(requests.get(5)).toBe(2);
  for(const pageNumber of retainedPages)expect(requests.get(pageNumber)).toBe(1);
  expect(peak).toBeLessThanOrEqual(4);
 });

 test('initial findings catalog failure stays explicit and retryable',async({page})=>{
  let failCatalog=true;
  await page.route('**/data/reports/retained/findings-catalog.json',async route=>{
   if(failCatalog){failCatalog=false;await route.fulfill({status:503,contentType:'application/json',body:'{"error":"temporary"}'});return;}
   await route.fulfill({json:{schema_version:'findings-catalog-v1',total:1,page_size:500,pages:1}});
  });
  await page.goto(PROJECT+'/issues');
  await expect(page.getByText('The findings catalog is temporarily unavailable')).toBeVisible();
  await page.getByRole('button',{name:'Retry catalog'}).click();
  await expect(page.getByLabel('Search issues')).toBeVisible();
 });

 test('page-zero retry survives a tab round trip without publishing a partial catalog',async({page})=>{
  let failPageZero=true,firstFailureDelivered=false,signalPageZero!:()=>void,releasePageZero!:()=>void,signalRetryPageZero!:()=>void,releaseRetryPageOne!:()=>void,releaseRetryRemainder!:()=>void;const requests=new Map<number,number>(),pageZeroStarted=new Promise<void>(resolve=>{signalPageZero=resolve;}),pageZeroReleased=new Promise<void>(resolve=>{releasePageZero=resolve;}),retryPageZeroStarted=new Promise<void>(resolve=>{signalRetryPageZero=resolve;}),retryPageOneReleased=new Promise<void>(resolve=>{releaseRetryPageOne=resolve;}),retryRemainderReleased=new Promise<void>(resolve=>{releaseRetryRemainder=resolve;});
  await page.route('**/data/reports/retained/findings-catalog.json',route=>route.fulfill({json:{schema_version:'findings-catalog-v1',total:3,page_size:1,pages:3}}));
  await page.route('**/data/reports/retained/findings-pages/*.json',async route=>{
   const pageNumber=Number(route.request().url().match(/findings-pages\/(\d+)\.json/)?.[1]??-1);requests.set(pageNumber,(requests.get(pageNumber)||0)+1);
   if(pageNumber===0&&failPageZero){failPageZero=false;signalPageZero();await pageZeroReleased;firstFailureDelivered=true;await route.fulfill({status:503,contentType:'application/json',body:'{"error":"temporary"}'});return;}
   if(firstFailureDelivered){if(pageNumber===0)signalRetryPageZero();await (pageNumber===1?retryPageOneReleased:retryRemainderReleased);}
   await route.fulfill({json:[{id:`round-trip-${pageNumber}`,severity:'LOW',category:'QUALITY',message:`Round trip page ${pageNumber}`,file:`src/round-${pageNumber}.ts`,line:1,scanners:['Fixture scanner'],rules:['fixture-rule'],observation_count:1,scanner_family_count:1,page:pageNumber}]});
  });
  const navigation=page.goto(PROJECT+'/issues');
  await pageZeroStarted;
  await expect(page.getByText('Loading the first page of immutable findings…')).toBeVisible();
  await expect(page.getByRole('button',{name:'Load complete catalog'})).toHaveCount(0);
  releasePageZero();await navigation;
  await expect(page.getByRole('button',{name:'Retry remaining pages'})).toBeVisible();
  await page.getByRole('button',{name:'Retry remaining pages'}).click();
  await retryPageZeroStarted;
  releaseRetryPageOne();
  await expect(page.getByText(/remaining 2 bounded pages/)).toBeVisible();
  await expect(page.getByText('No findings match these filters.')).toHaveCount(0);
  await expect(page.getByText('Loading the first page of immutable findings…')).toBeVisible();
  await page.getByRole('tab',{name:'Overview'}).click();
  await page.getByRole('tab',{name:/Issues/}).click();
  await expect(page.getByText('Loading the first page of immutable findings…')).toBeVisible();
  releaseRetryRemainder();
  await expect(page.getByLabel('Search issues')).toBeVisible();
  for(const pageNumber of [0,1,2])await expect(page.getByText(`Round trip page ${pageNumber}`)).toBeVisible();
  expect(requests.get(0)).toBe(2);expect(requests.get(1)).toBe(1);expect(requests.get(2)).toBe(1);
 });

 test('switching reports on Issues loads the selected report instead of reusing prior catalog state',async({page})=>{
  const shaA='a'.repeat(40),shaB='b'.repeat(40);
  const finding=(label:string)=>({id:`report-${label}`,severity:'LOW',category:'QUALITY',message:`Report ${label} finding`,file:`src/${label}.ts`,line:1,scanners:['Fixture scanner'],rules:['fixture-rule'],observation_count:1,scanner_family_count:1,page:0});
  await page.route('**/*',route=>{const url=decodeURIComponent(route.request().url()),isB=url.includes('/reports/b/');
   if(url.includes('data/index.json'))return route.fulfill({json:{schema_version:'dashboard-index-v1',checked_at:'2026-01-01T00:00:00Z',preferred_branch:'main',analysis_repository:'combustrrr/code-analysis-dashboard',source_repository:'combustrrr/Agentic-Kibana',targets:[
    {id:'a',label:'main',repository:'combustrrr/Agentic-Kibana',source_repository:'combustrrr/Agentic-Kibana',head_sha:shaA,kind:'branch',branch:'main',checked_at:'2026-01-01T00:00:00Z',status:'current',report:'reports/a'},
    {id:'b',label:'feature/state',repository:'combustrrr/Agentic-Kibana',source_repository:'combustrrr/Agentic-Kibana',head_sha:shaB,kind:'branch',branch:'feature/state',checked_at:'2026-01-01T00:00:00Z',status:'partial',report:'reports/b'},
   ]}});
   if(url.includes('project-overview.json')){const row=finding(isB?'B':'A');return route.fulfill({json:{schema_version:'project-overview-v1',analyzed_sha:isB?shaB:shaA,generated_at:'2026-01-01T00:00:00Z',findings:{total:1,observations:1,critical:0,high:0,located:1},coverage:{completed:1,total:1,publication_gate_satisfied:true,incomplete_channels:[]},distributions:{severity:[{label:'LOW',count:1}],category:[{label:'QUALITY',count:1}],scanner:[{label:'Fixture scanner',count:1}],rule:[{label:'fixture-rule',count:1}],directory:[{label:'src',count:1}],scanner_overlap:[{label:'1 scanner',count:1}]},priority_findings:[row],investigation_clusters:[]}});}
   if(url.includes('findings-catalog.json'))return route.fulfill({json:{schema_version:'findings-catalog-v1',total:1,page_size:500,pages:1}});
   if(url.includes('findings-pages/0.json'))return route.fulfill({json:[finding(isB?'B':'A')]});
   return route.continue();
  });
  await page.goto(PROJECT+'/issues');
  await expect(page.getByText('Report A finding')).toBeVisible();
  await page.getByLabel('Target revision').fill('feature/state');
  await expect(page).toHaveURL(/target=b/);
  await expect(page.getByText('Report B finding')).toBeVisible();
  await expect(page.getByText('Report A finding')).toHaveCount(0);
 });

 test('workflow annotations filter safely and expose exact run provenance',async({page})=>{
  const annotation={id:'workflow-annotation:1',severity:'MEDIUM',category:'WORKFLOW_UPDATE',message:'Node.js 20 actions are deprecated <script>alert(1)</script>',file:'src/example.ts',line:12,scanners:['Workflow annotations'],rules:['deprecated-runtime'],observation_count:1,scanner_family_count:1,page:0,annotation:{source:'check-run',level:'warning',workflow:'.github/workflows/ci.yml',run_id:123,run_attempt:2,job:'build',step:null,check_run_id:456,policy:'actionable',policy_provenance:{rule_id:'annotation-level-policy-v1',basis:'annotation_level'},kind:'workflow_update',contributes_to_needs_attention:true,run_url:'https://github.com/combustrrr/code-analysis-dashboard/actions/runs/123/attempts/2',check_url:'https://github.com/combustrrr/code-analysis-dashboard/runs/456',file_url:'https://github.com/combustrrr/Agentic-Kibana/blob/'+'a'.repeat(40)+'/src/example.ts#L12',correlation:{status:'unmatched',finding_id:null,scanner:null}}};
  await page.route('**/*',route=>{const url=decodeURIComponent(route.request().url());if(url.includes('data/index.json'))return route.fulfill({json:{schema_version:'dashboard-index-v1',checked_at:'2026-01-01T00:00:00Z',preferred_branch:'main',analysis_repository:'combustrrr/code-analysis-dashboard',source_repository:'combustrrr/Agentic-Kibana',targets:[{id:'current',label:'main',repository:'combustrrr/Agentic-Kibana',source_repository:'combustrrr/Agentic-Kibana',head_sha:'a'.repeat(40),kind:'branch',branch:'main',checked_at:'2026-01-01T00:00:00Z',status:'current',report:'reports/fixture'}]}});if(url.includes('project-overview.json'))return route.fulfill({json:{schema_version:'project-overview-v1',analyzed_sha:'a'.repeat(40),generated_at:'2026-01-01T00:00:00Z',findings:{total:1,observations:1,critical:0,high:0,located:1},coverage:{completed:1,total:1,publication_gate_satisfied:true,incomplete_channels:[]},distributions:{severity:[{label:'MEDIUM',count:1}],category:[{label:'WORKFLOW_UPDATE',count:1}],scanner:[{label:'Workflow annotations',count:1}],rule:[{label:'deprecated-runtime',count:1}],directory:[{label:'src',count:1}],scanner_overlap:[{label:'1 scanner',count:1}]},priority_findings:[annotation],investigation_clusters:[]}});if(url.includes('findings-catalog.json'))return route.fulfill({json:{schema_version:'findings-catalog-v1',total:1,page_size:500,pages:1}});if(url.includes('findings-pages/0.json'))return route.fulfill({json:[annotation]});if(url.includes('finding-locators/1.json'))return route.fulfill({json:[{id:annotation.id,detail_page:0}]});if(url.includes('details/0.json'))return route.fulfill({json:[{...annotation,origins:[{scanner_family:'Workflow annotations',rule:'deprecated-runtime',file:'src/example.ts',start_line:12,raw_artifact:'workflow-annotations.json',observation_id:annotation.id}],source:null,source_start:null,source_url:null}]});return route.continue();});
  await page.goto(PROJECT+'/issues');
  await expect(page.getByText('Node.js 20 actions are deprecated <script>alert(1)</script>')).toBeVisible();
  await expect(page.locator('.issue-link').first()).toContainText('<script>alert(1)</script>');
  await page.getByRole('button',{name:'More filters'}).click();
  await page.locator('.path-multi-picker summary').filter({hasText:/Choose annotation sources/i}).click();
  await page.getByLabel('Annotation sources options').getByRole('option',{name:'check-run'}).click();
  await expect(page).toHaveURL(/annotationSource=check-run/);
  await page.getByRole('button',{name:'Node.js 20 actions are deprecated <script>alert(1)</script>'}).click();
  await expect(page.getByRole('heading',{name:'Workflow update required'})).toBeVisible();
  await expect(page.getByText('Update the affected workflow or action')).toBeVisible();
  await expect(page.getByText(/via annotation level/)).toBeVisible();
  await expect(page.getByText(/run 123 attempt 2/)).toBeVisible();
  for(const name of ['Open trusted run','Open trusted check','Open immutable file']){
   const link=page.getByRole('link',{name});await expect(link).toHaveAttribute('target','_blank');await expect(link).toHaveAttribute('rel',/noopener noreferrer/);
  }
  await page.getByRole('link',{name:'Open trusted run'}).focus();
  await expect(page.getByRole('link',{name:'Open trusted run'})).toBeFocused();
 });

 test('external SARIF findings and coverage retain customer-CI provenance',async({page})=>{
  const id='external-sarif-v1:'+'e'.repeat(64);
  const finding={id,severity:'HIGH',category:'SECURITY',message:'Validate the request before use.',file:'src/app.py',line:7,scanners:['Vendor Scanner'],rules:['VENDOR-1'],observation_count:1,scanner_family_count:1,page:0,provenance:'external_sarif'};
  const index={schema_version:'dashboard-index-v1',checked_at:'2026-12-15T00:00:00Z',preferred_branch:'main',analysis_repository:'combustrrr/code-analysis-dashboard',source_repository:'owner/repo',targets:[{id:'current',label:'main',repository:'owner/repo',source_repository:'owner/repo',head_sha:'a'.repeat(40),kind:'branch',branch:'main',checked_at:'2026-12-15T00:00:00Z',status:'current',report:'reports/external'}]};
  const channel={channel:'ext-external-sarif',name:'External SARIF',class:'security',status:'COMPLETED',evidence_source:'EXTERNAL_SARIF',external_tools:[{name:'Vendor Scanner',version:'4.2.1'}],findings:1,observation_count:1,reason:'Strict identity-bound SARIF 2.1.0 evidence was validated from customer-controlled CI.',workflow:'customer-controlled-ci'};
  const overview={schema_version:'project-overview-v1',analyzed_sha:'a'.repeat(40),generated_at:'2026-12-15T00:00:00Z',findings:{total:1,observations:1,critical:0,high:1,located:1},coverage:{completed:1,total:1,publication_gate_satisfied:true,incomplete_channels:[]},distributions:{severity:[{label:'HIGH',count:1}],category:[{label:'SECURITY',count:1}],scanner:[{label:'Vendor Scanner',count:1}],rule:[{label:'VENDOR-1',count:1}],directory:[{label:'src',count:1}],scanner_overlap:[{label:'1 scanner',count:1}]},priority_findings:[finding],investigation_clusters:[]};
  await page.route('**/*',route=>{const url=decodeURIComponent(route.request().url());if(url.includes('data/index.json'))return route.fulfill({json:index});if(url.includes('project-overview.json'))return route.fulfill({json:overview});if(url.includes('findings-catalog.json'))return route.fulfill({json:{schema_version:'findings-catalog-v1',total:1,page_size:500,pages:1}});if(url.includes('findings-pages/0.json'))return route.fulfill({json:[finding]});if(url.includes('finding-locators/e.json'))return route.fulfill({json:[{id,detail_page:0}]});if(url.includes('details/0.json'))return route.fulfill({json:[{...finding,origins:[{scanner_family:'Vendor Scanner',rule:'VENDOR-1',file:'src/app.py',start_line:7,raw_artifact:'vendor.sarif.json',observation_id:'obs-v1:fixture',tool_version:'4.2.1',evidence_source:'EXTERNAL_SARIF'}],source:null,source_start:null,source_url:null,external_sarif:{engine_type:'external_sarif',tools:[['Vendor Scanner','4.2.1']],producer_runs:[['owner/repo','vendor-scan.yml',987,2]]}}]});if(url.includes('coverage.json'))return route.fulfill({json:{schema_version:'project-coverage-v1',analyzed_sha:'a'.repeat(40),generated_at:'2026-12-15T00:00:00Z',status:'current',finding_count:1,observation_count:1,severities:{HIGH:1},publication_gate:{satisfied:true},channels:[channel]}});return route.continue();});
  await page.goto(PROJECT+'/issues');
  await expect(page.getByText(finding.message,{exact:true})).toBeVisible();
  await page.getByRole('button',{name:finding.message}).click();
  await expect(page.getByText('External SARIF',{exact:true})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Customer-controlled external SARIF'})).toBeVisible();
  await expect(page.getByText(/Vendor Scanner 4\.2\.1/)).toBeVisible();
  await expect(page.getByText(/run 987 attempt 2/)).toBeVisible();
  await expectAxeClean(page);
  await page.goto(PROJECT+'/coverage');
  await expect(page.getByRole('heading',{name:'Analysis channels'})).toBeVisible();
  await expect(page.locator('.channel-evidence-inventory .coverage-card')).toHaveCount(0);
  await page.getByRole('button',{name:/Completed \(1\)/}).click();
  await expect(page.getByText('Customer-CI tools: Vendor Scanner 4.2.1')).toBeVisible();
  await expect(page.getByText('External SARIF',{exact:true})).toHaveCount(2);
  await expect(page.getByText('External SARIF',{exact:true}).first()).toBeVisible();
  await expectAxeClean(page);
 });

 test('project status and issue content remain in intrinsic document flow',async({page})=>{
  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Findings to investigate'})).toBeVisible();
  const geometry=await page.locator('.project-workspace').evaluate(workspace=>{
   const banner=document.createElement('section');
   banner.className='analysis-progress-banner';
   banner.innerHTML='<div><strong>Dynamic analysis status</strong><small>Evidence remains available while scanners run.</small></div><a class="ant-btn">View progress</a>';
   const following=workspace.firstElementChild as HTMLElement|null;
   workspace.insertBefore(banner,following);
   const bannerRect=banner.getBoundingClientRect();
   const followingRect=following?.getBoundingClientRect();
   return{
    position:getComputedStyle(banner).position,
    bannerBottom:bannerRect.bottom,
    followingTop:followingRect?.top||0,
    workspaceWidth:workspace.getBoundingClientRect().width,
    viewportWidth:window.innerWidth,
   };
  });
  expect(geometry.position).not.toBe('sticky');
  expect(geometry.bannerBottom).toBeLessThanOrEqual(geometry.followingTop);
  expect(geometry.workspaceWidth/geometry.viewportWidth).toBeGreaterThan(.9);
 });

 test('mobile issues use bounded evidence cards instead of compressed table columns',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Findings to investigate'})).toBeVisible();
  await expect(page.locator('.issues-table .ant-table-thead')).toHaveCSS('position','absolute');
  await expect(page.locator('.issues-table .ant-table-row')).toHaveCount(20);
  const geometry=await page.evaluate(()=>({
   documentWidth:document.documentElement.scrollWidth,
   viewportWidth:window.innerWidth,
   tabs:[...document.querySelectorAll('.project-navigation .ant-tabs-tab')].map(item=>item.getBoundingClientRect()),
	   tabStrip:(()=>{const item=document.querySelector('.project-navigation .ant-tabs-nav') as HTMLElement|null;return item?{client:item.clientWidth,scroll:item.scrollWidth,right:item.getBoundingClientRect().right}:null;})(),
	   shellTargets:[...document.querySelectorAll('.shell-links a')].map(item=>item.getBoundingClientRect()),
   firstRow:document.querySelector('.issues-table .ant-table-row')?.getBoundingClientRect(),
  }));
  expect(geometry.documentWidth).toBe(geometry.viewportWidth);
  expect(geometry.tabs).toHaveLength(4);
  expect(new Set(geometry.tabs.map(tab=>Math.round(tab.top))).size).toBe(1);
	  expect(geometry.tabStrip?.scroll).toBeLessThanOrEqual(geometry.tabStrip?.client||0);
	  expect(geometry.tabStrip?.right).toBeLessThanOrEqual(geometry.viewportWidth);
	  expect(geometry.shellTargets.every(target=>target.width>=44&&target.height>=44)).toBe(true);
  expect(geometry.firstRow?.width).toBeLessThanOrEqual(370);
 });

 test('mobile finding detail opens as a bounded dedicated screen',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Findings to investigate'})).toBeVisible();
  await expect(page.locator('.issues-table .ant-table-row')).toHaveCount(20);
  await page.locator('.issue-link').first().click();
  const screen=page.locator('.issue-detail-screen');
  await expect(screen).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(screen.getByRole('heading',{name:'Issue detail'})).toBeVisible();
  await expect(screen.getByRole('button',{name:'Back to findings'})).toHaveCSS('min-height','44px');
  const geometry=await screen.evaluate(element=>{
   const rect=element.getBoundingClientRect(),source=element.querySelector('.source') as HTMLElement|null;
   return{left:rect.left,right:rect.right,width:rect.width,viewport:window.innerWidth,documentWidth:document.documentElement.scrollWidth,sourceWidth:source?.clientWidth||0};
  });
  expect(geometry.left).toBeGreaterThanOrEqual(0);
  expect(geometry.right).toBeLessThanOrEqual(geometry.viewport);
  expect(geometry.documentWidth).toBe(geometry.viewport);
  expect(geometry.sourceWidth).toBeLessThanOrEqual(geometry.width);
 });

 test('medium finding detail uses the dedicated route screen rather than a split desktop pane',async({page})=>{
  await page.setViewportSize({width:1024,height:900});
  await page.goto(PROJECT+'/issues');
  await expect(page.locator('.issue-link').first()).toBeVisible();
  await page.locator('.issue-link').first().click();
  await expect(page.locator('.issue-detail-screen')).toBeVisible();
  await expect(page.locator('.findings-workspace.split')).toHaveCount(0);
  await expect(page.locator('.evidence-panel')).toHaveCount(0);
  await expect(page.getByRole('dialog')).toHaveCount(0);
 });

 test('overview density adapts from large canvas to focused small screen without extra evidence requests',async({page})=>{
  const reportRequests:string[]=[];
  page.on('request',request=>{if(request.url().includes('/data/reports/retained/'))reportRequests.push(request.url());});
  await page.setViewportSize({width:1440,height:900});
  await page.goto(PROJECT);
  await expect(page.getByRole('heading',{name:'Where should the review focus?'})).toBeVisible();
  await expect(page.locator('.overview-chart')).toHaveCount(5);
  await expect.poll(()=>page.locator('.revision-ribbon').evaluate(element=>element.scrollWidth<=element.clientWidth&&[...element.children].every(child=>child.getBoundingClientRect().right<=element.getBoundingClientRect().right+1))).toBe(true);
  await page.setViewportSize({width:1024,height:900});
  await expect(page.locator('.overview-chart')).toHaveCount(5);
  await expect.poll(()=>page.locator('.revision-ribbon').evaluate(element=>element.scrollWidth<=element.clientWidth&&[...element.children].every(child=>child.getBoundingClientRect().right<=element.getBoundingClientRect().right+1))).toBe(true);
  await page.setViewportSize({width:390,height:844});
  await expect(page.locator('.overview-chart')).toHaveCount(1);
  await expect(page.getByRole('button',{name:'Explore full evidence map'})).toBeVisible();
  const before=reportRequests.length;
  await page.getByRole('button',{name:'Explore full evidence map'}).click();
  await expect(page.locator('.overview-chart')).toHaveCount(5);
  expect(reportRequests).toHaveLength(before);
  const geometry=await page.evaluate(()=>({documentWidth:document.documentElement.scrollWidth,viewportWidth:innerWidth}));
  expect(geometry.documentWidth).toBe(geometry.viewportWidth);
  expect(reportRequests.some(url=>url.includes('findings-catalog')||url.includes('findings-pages'))).toBe(false);
  expect(reportRequests.some(url=>url.endsWith('/project-overview.json'))).toBe(true);
 });

 test('in-workspace route changes preserve the reading position',async({page})=>{
  await page.goto(PROJECT);
  await expect(page.getByRole('heading',{name:'Investigation plan'})).toBeVisible();
  await page.evaluate(()=>window.scrollTo(0,900));
  const before=await page.evaluate(()=>window.scrollY);
  await page.getByRole('tab',{name:/Issues/}).evaluate((element:HTMLElement)=>element.click());
  await expect(page.getByRole('heading',{name:'Findings to investigate'})).toBeVisible();
  await page.waitForTimeout(100);
  const {after,maximum}=await page.evaluate(()=>({after:window.scrollY,maximum:document.documentElement.scrollHeight-window.innerHeight}));
  expect(after).toBeGreaterThanOrEqual(Math.min(before-100,maximum));
 });

 test('coverage keeps scanner outcomes separate from downloadable reports',async({page})=>{
  await page.goto(PROJECT+'/coverage');
  await expect(page.getByRole('heading',{level:1,name:/Code Analysis workspace/})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Enterprise scanner inventory'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Analysis channels'})).toBeVisible();
  await expect(page.locator('.channel-evidence-inventory .coverage-card')).toHaveCount(0);
  await page.getByRole('button',{name:/Unavailable \(2\)/}).click();
  await expect(page.getByText('Atheris',{exact:true})).toBeVisible();
  await expect(page.getByText('Schemathesis',{exact:true})).toBeVisible();
  await expect(page.getByText('Coverage does not guarantee that the code is secure')).toBeVisible();
  await expect(page.getByRole('heading',{name:'Repository overrides and organization guardrails'})).toBeVisible();
  await expect(page.getByLabel('Scanner policy overrides')).toContainText('.code-analysis.yml was evaluated on 2026-12-15');
  await expect(page.getByText('Org locked',{exact:true}).first()).toBeVisible();
  await expectAxeClean(page);
 });

 test('coverage inventory exposes four exclusive buckets with URL-backed filters and responsive layout',async({page})=>{
  await page.goto(PROJECT+'/coverage');
  const buckets=page.locator('.scanner-bucket');
  await expect(buckets).toHaveCount(4);
  await expect(buckets.nth(0)).toContainText('Active & Enabled');
  await expect(buckets.nth(1)).toContainText('Ready to Unlock');
  await expect(buckets.nth(2)).toContainText('Not Applicable');
  await expect(buckets.nth(3)).toContainText('Platform Roadmap');
  expect(await buckets.evaluateAll(rows=>rows.map(row=>(row as HTMLDetailsElement).open))).toEqual([true,true,false,false]);
  const toolIds=await page.locator('.scanner-tool-card code').allTextContents();
  expect(new Set(toolIds).size).toBe(toolIds.length);
  expect(toolIds.length).toBeLessThanOrEqual(24);
  await expect(page.locator('.scanner-bucket-not_applicable .scanner-tool-card')).toHaveCount(0);
  await expect(page.locator('.scanner-bucket-roadmap .scanner-tool-card')).toHaveCount(0);
  const roadmapSummary=buckets.nth(3).locator('summary');
  await roadmapSummary.focus();
  await page.keyboard.press('Enter');
  await expect(buckets.nth(3)).toHaveJSProperty('open',true);
  await page.getByRole('button',{name:'Open setup helper'}).first().click();
  const setupDialog=page.getByRole('dialog',{name:/repository setup helper/});
  await expect(setupDialog.getByText('http://127.0.0.1:4173/',{exact:true})).toBeVisible();
  await expect(setupDialog.getByText(/--host 127\.0\.0\.1 --port 4173/)).toBeVisible();
  await setupDialog.locator('.ant-modal-footer').getByRole('button',{name:'Close'}).click();

  await page.getByLabel('Target domain').selectOption({label:'AI Advisory'});
  await expect(page).toHaveURL(/domain=AI\+Advisory/);
  await expect(page.locator('.scanner-tool-card').first()).toBeVisible();
  await expect(page.getByText('Governed AI Reviewer',{exact:true})).toBeVisible();
  await page.getByLabel('Engine type').selectOption('ai');
  await expect(page).toHaveURL(/engine=ai/);
  await page.reload();
  await expect(page.getByLabel('Target domain')).toHaveValue('AI Advisory');
  await expect(page.getByLabel('Engine type')).toHaveValue('ai');

  await page.setViewportSize({width:390,height:844});
  const geometry=await page.locator('.scanner-inventory').evaluate(element=>({clientWidth:element.clientWidth,scrollWidth:element.scrollWidth,bodyWidth:document.body.clientWidth,bodyScrollWidth:document.body.scrollWidth}));
  expect(geometry.scrollWidth).toBeLessThanOrEqual(geometry.clientWidth);
  expect(geometry.bodyScrollWidth).toBeLessThanOrEqual(geometry.bodyWidth);
  await expectAxeClean(page);
 });

 test('workflow annotation evidence states remain distinct',async({page})=>{
  const states=[['complete','Complete','COMPLETED_OPTIONAL'],['measured_zero','Measured zero','COMPLETED_OPTIONAL'],['partial','Partial read','PARTIAL'],['truncated','Truncated','PARTIAL'],['permission_denied','Permission denied','NOT_AVAILABLE'],['rate_limited','Rate limited','NOT_AVAILABLE'],['unavailable','Unavailable','NOT_AVAILABLE'],['invalid','Invalid evidence','NOT_AVAILABLE'],['operational_failure','Operational failure','NOT_AVAILABLE'],['unknown','Unknown','NOT_AVAILABLE']] as const;
  await page.route('**/*',route=>{const url=decodeURIComponent(route.request().url());if(url.includes('data/index.json'))return route.fulfill({json:{schema_version:'dashboard-index-v1',checked_at:'2026-01-01T00:00:00Z',preferred_branch:'main',analysis_repository:'combustrrr/code-analysis-dashboard',source_repository:'combustrrr/Agentic-Kibana',targets:[{id:'current',label:'main',repository:'combustrrr/Agentic-Kibana',source_repository:'combustrrr/Agentic-Kibana',head_sha:'a'.repeat(40),kind:'branch',branch:'main',checked_at:'2026-01-01T00:00:00Z',status:'partial',report:'reports/states'}]}});if(url.includes('coverage.json'))return route.fulfill({json:{schema_version:'project-coverage-v1',analyzed_sha:'a'.repeat(40),generated_at:'2026-01-01T00:00:00Z',status:'partial',finding_count:0,observation_count:0,severities:{},publication_gate:{satisfied:false},channels:states.map(([state,label,status])=>({channel:`workflow-annotations-${state}`,name:`Workflow annotations: ${label}`,class:'reliability',status,evidence_state:state,findings:state==='measured_zero'?0:null,observation_count:0,reason:`${label} evidence`,workflow:'ci.yml'}))}});return route.continue();});
  await page.goto(PROJECT+'/coverage');
  await expect(page.getByRole('heading',{name:'Analysis channels'})).toBeVisible();
  for(const [group,labels] of [
   ['Completed',['Complete','Measured zero']],
   ['Needs attention',['Partial read','Truncated']],
   ['Unavailable',['Permission denied','Rate limited','Unavailable','Invalid evidence','Operational failure','Unknown']],
  ] as const){
   await page.getByRole('button',{name:new RegExp(`^${group} \\(`)}).click();
   for(const label of labels)await expect(page.locator('.evidence-state',{hasText:label})).toHaveCount(1);
  }
 });

 test('reports provides a direct issues PDF export without duplicating issue content',async({page})=>{
  await page.route('**/data/reports/retained/threat-report.json',route=>route.fulfill({json:{schema_version:'threat-report-v1',report_id:'report-fixture',analysis_id:'analysis-fixture',immutable:true,source_repository:'combustrrr/Agentic-Kibana',ref:'Testing',target_sha:'2c38720d0b6814383779b701345b0c286b7c5f77',generated_at:'2026-09-07T00:00:00Z',guidance_catalog_version:'fixture',generator_version:'fixture',status:'partial',limitations:['Fixture limitation'],coverage:{status:'partial',expected_channels:['semgrep','atheris'],available_channels:['semgrep'],incomplete_channels:['atheris'],positioning_statement:'Fixture evidence.',channel_matrix:[]},metrics:{findings_total:1,findings_by_category:{security:1},findings_by_severity:{HIGH:1},advisories_total:0,guidance_matched:1,guidance_fallback:0},findings:[{finding_id:'finding-1',category:'security',severity:'HIGH',evidence_sources:['semgrep'],guidance_source:'catalog',guidance_match:'fixture',title:'Fixture issue',explanation:'Fixture explanation',impact:'Fixture impact',remediation_steps:['Fixture remediation'],references:[],message:'Fixture scanner message',file:'src/example.ts',line:12,rule:'fixture-rule',scanners:['semgrep']}]}}));
  await page.route('**/data/reports/retained/threat-report.md',route=>route.fulfill({body:'# Fixture report',contentType:'text/markdown'}));
  await page.goto(PROJECT+'/report');
  await expect(page.getByRole('heading',{name:'Downloadable reports'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Complete issues report'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Download complete PDF'})).toBeVisible();
  await expect(page.getByText('Build a filtered issues report',{exact:true})).toBeVisible();
  await expectAxeClean(page);
  await page.locator('.report-export-filters .path-multi-picker summary').first().click();
  await page.getByLabel('Report severities options').getByRole('option',{name:'HIGH'}).click();
  await expect(page.getByRole('button',{name:'Download filtered PDF'})).toBeEnabled();
  const filteredDownload=page.waitForEvent('download');
  await page.getByRole('button',{name:'Download filtered PDF'}).click();
  expect((await filteredDownload).suggestedFilename()).toMatch(/Agentic-Kibana-2c38720d0b68-filtered\.pdf$/);
  await expect(page.getByRole('heading',{name:'Highest-severity findings'})).toHaveCount(0);
  await expect(page.getByText('Channel coverage',{exact:true})).toHaveCount(0);
  const download=page.waitForEvent('download');
  await page.getByRole('button',{name:'Download complete PDF'}).click();
  expect((await download).suggestedFilename()).toMatch(/Agentic-Kibana-2c38720d0b68-complete\.pdf$/);
 });

 test('every evidence workspace route passes automated WCAG checks',async({page})=>{
  test.setTimeout(90_000);
  await page.goto(PROJECT);
  await expect(page.getByRole('heading',{name:'Where should the review focus?'})).toBeVisible();
  await expectAxeClean(page);

  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Findings to investigate'})).toBeVisible();
  await page.getByRole('button',{name:'Load complete catalog'}).click();
  await expect(page.getByLabel('Search issues')).toBeVisible();
  await expectAxeClean(page);

  await page.goto(PROJECT+'/coverage');
  await expect(page.getByRole('heading',{name:'Analysis channels'})).toBeVisible();
  await expectAxeClean(page);

  await page.goto(PROJECT+'/report');
  await expect(page.getByRole('heading',{name:'Downloadable reports'})).toBeVisible();
  await expectAxeClean(page);

  await page.setViewportSize({width:390,height:844});
  await page.goto(PROJECT+'/issues');
  await expect(page.locator('.issue-link').first()).toBeVisible();
  await page.locator('.issue-link').first().click();
  await expect(page.locator('.issue-detail-screen')).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expectAxeClean(page);
  await page.goto(PROJECT);
  await page.evaluate(()=>{
   document.documentElement.dataset.motion='reduced';
   document.documentElement.dataset.theme='light';
  });
  await page.waitForTimeout(50);
  await expectAxeClean(page);
 });

 test('issue detail navigation uses stable scroll and focus anchors',async({page})=>{
  await page.setViewportSize({width:1366,height:768});
  await page.goto(PROJECT+'/issues');
  const loadAll=page.getByRole('button',{name:'Load complete catalog'});
  await expect(loadAll).toBeVisible();
  await loadAll.click();
  await expect(page.getByLabel('Search issues')).toBeVisible();
  const issue=page.locator('.issue-link').nth(10);
  await issue.scrollIntoViewIfNeeded();
  const label=(await issue.textContent())?.trim();
  expect(label).toBeTruthy();
  await issue.click();
  const deepLink=page.url();
  const detail=page.locator('.evidence-panel');
  await expect(detail).toBeVisible();
  await expect(detail.getByRole('heading',{name:label!})).toBeVisible();
  await expect(detail).toBeFocused();
  const focusIndicator=await detail.evaluate(element=>{const style=getComputedStyle(element);return{style:style.outlineStyle,width:Number.parseFloat(style.outlineWidth),color:style.outlineColor};});
  expect(focusIndicator.style).not.toBe('none');
  expect(focusIndicator.width).toBeGreaterThanOrEqual(3);
  expect(focusIndicator.color).not.toBe('rgba(0, 0, 0, 0)');
  const detailPosition=await detail.evaluate(element=>({top:element.getBoundingClientRect().top,bottom:element.getBoundingClientRect().bottom,viewport:innerHeight,clientHeight:element.clientHeight,scrollHeight:element.scrollHeight,overflowY:getComputedStyle(element).overflowY,overscrollY:getComputedStyle(element).overscrollBehaviorY}));
  expect(detailPosition.top).toBeGreaterThanOrEqual(0);
  expect(detailPosition.top).toBeLessThan(detailPosition.viewport);
  expect(detailPosition.bottom).toBeLessThanOrEqual(detailPosition.viewport+1);
  expect(detailPosition.overflowY).toBe('auto');
  expect(detailPosition.overscrollY).toBe('contain');
  expect(detailPosition.scrollHeight).toBeGreaterThan(detailPosition.clientHeight);
  const pageScrollBefore=await page.evaluate(()=>window.scrollY);
  await detail.evaluate(element=>{element.scrollTop=element.scrollHeight;});
  await expect.poll(()=>detail.evaluate(element=>element.scrollTop)).toBeGreaterThan(0);
  expect(await page.evaluate(()=>window.scrollY)).toBe(pageScrollBefore);
  await detail.getByRole('button',{name:'Back to findings'}).click();
  await expect(page.getByRole('button',{name:'Load complete catalog'})).toHaveCount(0);
  const restored=page.locator('.issue-link').filter({hasText:label!}).first();
  await expect(restored).toBeFocused();
  const restoredPosition=await restored.evaluate(element=>({top:element.getBoundingClientRect().top,bottom:element.getBoundingClientRect().bottom,viewport:innerHeight}));
  expect(restoredPosition.bottom).toBeGreaterThan(0);
  expect(restoredPosition.top).toBeLessThan(restoredPosition.viewport);
  await page.goto(deepLink);
  await expect(detail.getByRole('heading',{name:label!})).toBeVisible();
  await expect.poll(()=>detail.evaluate(element=>element.scrollTop)).toBe(0);
  const deepLinkPosition=await detail.evaluate(element=>({top:element.getBoundingClientRect().top,bottom:element.getBoundingClientRect().bottom,viewport:innerHeight}));
  expect(deepLinkPosition.top).toBeGreaterThanOrEqual(0);
  expect(deepLinkPosition.bottom).toBeLessThanOrEqual(deepLinkPosition.viewport+1);
 });

 test('legacy activity URLs fall through to Projects and settings remains reachable',async({page})=>{
  await page.goto('/#/activity');
  await expect(page.getByRole('heading',{name:'Projects',level:1})).toBeVisible();
  await expect(page.locator('.project-run-tracker')).toHaveCount(0);
  await expect(page.getByRole('link',{name:'Activity'})).toHaveCount(0);
  await page.getByRole('link',{name:'Settings'}).click();
  await expect(page).toHaveURL(/#\/settings\/overview$/);
  await expect(page.locator('.project-run-tracker')).toHaveCount(0);
  await expect(page.getByRole('heading',{name:'Account and preferences'})).toBeVisible();
  await expect(page.getByRole('link',{name:/Integrations/})).toBeVisible();
  await expect(page.getByRole('link',{name:/Security & provenance/})).toBeVisible();
  await page.goto('/#/settings?section=connections');
  await expect(page.getByRole('heading',{name:'Integrations'})).toBeVisible();
  await page.goto('/#/settings?section=provenance');
  await expect(page.getByRole('heading',{name:'Security & provenance'})).toBeVisible();
 });

 test('run route opens confirmation without starting from navigation',async({page})=>{
  await page.goto(PROJECT);
  await page.getByRole('link',{name:'Run analysis'}).click();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/run$/);
  await expect(page.locator('.analysis-configurator-screen')).toBeVisible();
  await expect(page.getByRole('heading',{name:'Run analysis',level:1})).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.locator('.revision-ribbon')).toHaveCount(1);
  await expect(page.locator('.revision-ribbon')).toContainText('2c38720d0b68');
  await expect(page.locator('.revision-ribbon')).toContainText('2 of 4');
  await expect(page.locator('.analysis-screen-heading')).toContainText('combustrrr/Agentic-Kibana');
  await expect(page.locator('.analysis-screen-heading')).not.toContainText('combustrrr/code-analysis-dashboard');
  await expect(page.locator('main h1')).toHaveCount(1);
  await expect(page.getByRole('button',{name:/Fast analysis/})).toBeVisible();
  await page.getByRole('button',{name:/Configure analysis/}).click();
  await expect(page.getByLabel('Full commit SHA')).toBeVisible();
  await expect(page.getByRole('button',{name:'Choose a branch or pull request instead'})).toBeVisible();
  await page.getByRole('button',{name:'Choose a branch or pull request instead'}).click();
  await expect(page.getByRole('radiogroup',{name:'Revision type'})).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page).toHaveURL(/#\/projects\/1278177697$/);
 });

 test('theme persists and mobile navigation remains bounded',async({page},testInfo)=>{
  await page.goto(PROJECT);
  await expect(page.getByText('CURRENT REVIEW OBJECTIVE',{exact:true})).toBeVisible();
  await page.screenshot({path:testInfo.outputPath('desktop-dark.png'),fullPage:true});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await expect(page.locator('.shell-header').getByText('Light',{exact:true})).toHaveCount(0);
  await expect(page.getByLabel('Open navigation')).toHaveCount(0);
  await page.locator('.shell-header').getByRole('link',{name:'Settings'}).click();
  await expect(page).toHaveURL(/#\/settings\/overview$/);
  await expect(page.getByRole('link',{name:'Trust Lab and Mphasis code analysis workspace'})).toBeVisible();
  await page.locator('.settings-preference-list').getByText('Light',{exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
  await page.getByRole('group',{name:'Information density'}).getByText('Compact',{exact:true}).click();
  await page.getByRole('group',{name:'Interface motion'}).getByText('Reduced',{exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-density','compact');
  await expect(page.locator('html')).toHaveAttribute('data-motion','reduced');
  await page.screenshot({path:testInfo.outputPath('desktop-light.png'),fullPage:true});
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
  await expect(page.locator('html')).toHaveAttribute('data-density','compact');
  await expect(page.locator('html')).toHaveAttribute('data-motion','reduced');
  await page.setViewportSize({width:390,height:844});
  await expect(page.locator('.shell-header').getByRole('link',{name:'Project register'})).toBeVisible();
  await expect(page.locator('.shell-header').getByRole('link',{name:'Settings'})).toBeVisible();
  await expect(page.getByLabel('Open navigation')).toHaveCount(0);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:testInfo.outputPath('mobile-light.png'),fullPage:true});
  await page.locator('.settings-preference-list').getByText('Dark',{exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
  await page.screenshot({path:testInfo.outputPath('mobile-dark.png'),fullPage:true});
 });
});
