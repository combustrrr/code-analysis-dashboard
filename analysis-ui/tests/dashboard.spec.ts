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

 test('authenticated evidence spine remains bounded and icons stay compact',async({page})=>{
  await page.goto('/#/projects');
  await expect(page.getByRole('heading',{name:'Projects',level:1})).toBeVisible();
  const geometry=await page.evaluate(()=>({
   width:document.querySelector('.shell-header')?.getBoundingClientRect().width||0,
   height:document.querySelector('.shell-header')?.getBoundingClientRect().height||0,
   icons:[...document.querySelectorAll('.shell-header .ui-icon')].map(icon=>icon.getBoundingClientRect().width),
  }));
  expect(geometry.width).toBe(248);
  expect(geometry.height).toBeGreaterThanOrEqual(700);
  expect(geometry.icons.length).toBeGreaterThan(0);
  expect(Math.max(...geometry.icons)).toBeLessThanOrEqual(20);
  const darkBrand=await page.locator('.shell-brand').evaluate(element=>({
   opacity:getComputedStyle(element).opacity,
   imageHeights:[...element.querySelectorAll('img')].map(image=>image.getBoundingClientRect().height),
   blendModes:[...element.querySelectorAll('img')].map(image=>getComputedStyle(image).mixBlendMode),
  }));
  expect(darkBrand).toEqual({opacity:'1',imageHeights:[27,31],blendModes:['screen','screen']});
  await expect(page.locator('.shell-brand')).toHaveScreenshot('authenticated-institutional-lockup-dark.png',{animations:'disabled',maxDiffPixelRatio:.001});
  await page.evaluate(()=>document.documentElement.dataset.theme='light');
  await expect(page.locator('.shell-brand')).toHaveScreenshot('authenticated-institutional-lockup-light.png',{animations:'disabled',maxDiffPixelRatio:.001});
  await expect(page.locator('.shell-brand img').first()).toHaveCSS('mix-blend-mode','multiply');
 });

 test('collapsed evidence spine remains understandable and scrollable on short screens',async({page})=>{
  await page.setViewportSize({width:844,height:390});
  await page.goto(PROJECT);
  const shell=page.locator('.shell-header');
  await expect(shell).toBeVisible();
  await expect(shell).toHaveCSS('overflow-y','auto');
  const navigation=page.locator('.shell-links');
  for(const label of ['Projects','Overview','Observations','Coverage','Exports','Run analysis','Settings']){
   await expect(navigation.getByRole('link',{name:label})).toHaveAttribute('title',label);
  }
  const settings=navigation.getByRole('link',{name:'Settings'});
  await settings.scrollIntoViewIfNeeded();
  const bounds=await settings.boundingBox();
  expect(bounds).not.toBeNull();
  expect(bounds!.y).toBeGreaterThanOrEqual(0);
  expect(bounds!.y+bounds!.height).toBeLessThanOrEqual(390);
  expect(await shell.evaluate(element=>element.scrollHeight>element.clientHeight)).toBe(true);
 });

 test('a report page opened directly keeps the fixed spine and revision text inside its cells',async({page})=>{
  for(const width of [1440,1280,960,390]){
   await page.setViewportSize({width,height:800});
   await page.goto(PROJECT+'/issues');await page.reload();
   await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
   if(width>=768)await expect(page.locator('.shell-header')).toHaveCSS('position','fixed');
   else await expect(page.locator('.shell-header')).toBeHidden();
   const spilled=await page.locator('.revision-ribbon > *').evaluateAll(cells=>cells.flatMap(cell=>{const edge=cell.getBoundingClientRect().right+1;return[...cell.querySelectorAll('*')].filter(node=>{if(!node.textContent?.trim()||getComputedStyle(node).overflow==='hidden')return false;const range=document.createRange();range.selectNodeContents(node);return range.getBoundingClientRect().right>edge;}).map(node=>node.textContent);}));
   expect(spilled,`revision text at ${width}px`).toEqual([]);
  }
 });

 test('medium shell keeps its compact target header on short-content pages',async({page})=>{
  await page.setViewportSize({width:1024,height:900});
  await page.goto('/#/projects');
  await expect(page.getByRole('heading',{name:'Projects',level:1})).toBeVisible();
  const geometry=await page.evaluate(()=>{
   const shell=document.querySelector<HTMLElement>('.application-shell')!;
   const header=shell.querySelector<HTMLElement>('.shell-mobile-target')!;
   for(const child of shell.children)if(child!==header&&!child.classList.contains('shell-header'))(child as HTMLElement).style.display='none';
   const headerStyle=getComputedStyle(header);const shellStyle=getComputedStyle(shell);
   return{height:header.getBoundingClientRect().height,minHeight:headerStyle.minHeight,display:headerStyle.display,alignContent:shellStyle.alignContent,viewport:innerWidth};
  });
  expect(geometry).toMatchObject({minHeight:'52px',display:'grid',alignContent:'start',viewport:1024});
  expect(geometry.height).toBeGreaterThanOrEqual(52);
  expect(geometry.height).toBeLessThanOrEqual(54);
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

 test('project default opens findings with one run action and immutable revision context',async({page})=>{
  await page.addInitScript(()=>localStorage.setItem('analysis-issue-grouping','rule'));
  await page.goto(PROJECT);
  await expect(page.getByLabel('Selected analysis revision')).toContainText('Agentic-Kibana');
  await expect(page.getByLabel('Selected analysis revision')).toContainText(/Revision/);
  await expect(page.getByLabel('Target revision')).toHaveCount(0);
  await expect(page.getByRole('link',{name:'Run analysis'})).toHaveCount(1);
  await expect(page.locator('.shell-links').getByRole('link',{name:'Observations'})).toHaveAttribute('aria-current','page');
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await expect(page).not.toHaveURL(/target=/);
  await expect(page.locator('.overview-chart')).toHaveCount(0);
  const revisionRows=await page.locator('.revision-ribbon > *').evaluateAll(items=>new Set(items.map(item=>Math.round(item.getBoundingClientRect().top))).size);
  expect(revisionRows).toBe(1);
 });

 test('canonical index identity mismatches fail closed instead of loading forever',async({page})=>{
  await page.route('**/data/index.json',route=>route.fulfill({json:{schema_version:'dashboard-index-v1',checked_at:'2026-12-18T00:00:00Z',preferred_branch:'main',analysis_repository:'combustrrr/code-analysis-dashboard',source_repository:'combustrrr/Agentic-Kibana',preferred_scan_key:'a'.repeat(64),scan_identity:{key:'b'.repeat(64)},targets:[]}}));
  await page.goto(PROJECT+'/issues');
  await expect(page.getByText('Report needs attention')).toBeVisible();
  await page.getByText('Technical details').click();
  await expect(page.getByText('The published report identity does not match the preferred canonical scan identity.')).toBeVisible();
  await expect(page.getByText('Establishing the evidence context')).toHaveCount(0);
 });

 test('issues support search, grouping, advanced filters, and evidence',async({page})=>{
  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await page.getByRole('button',{name:'Load complete catalog'}).click();
  await expect(page.getByLabel('Search loaded findings')).toBeVisible();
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
  await page.getByLabel('Search loaded findings').fill('CVE-2026-42561');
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
  await expect(page.getByRole('button',{name:'Back to observations'})).toBeVisible();
  await expect.poll(async()=>page.locator('.evidence-panel').evaluate(element=>element.getBoundingClientRect().width/(window.innerWidth-248))).toBeGreaterThan(.5);
  await expect(page.getByText('Reported by',{exact:true})).toBeVisible();
  await expect(page.getByText('Rules applied',{exact:true})).toBeVisible();
  await expect(page.getByRole('link',{name:'Open code on GitHub'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Code at the reported location'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Why this was reported'})).toBeVisible();
 });

 test('background catalog completion does not refetch open finding evidence',async({page})=>{
  let releasePage!:()=>void;
  let pageStartedResolve!:()=>void;
  const pageStarted=new Promise<void>(resolve=>{pageStartedResolve=resolve;});
  const pageGate=new Promise<void>(resolve=>{releasePage=resolve;});
  let detailRequests=0;
  await page.route('**/*',async route=>{
   const url=decodeURIComponent(route.request().url());
   if(url.includes('/findings-pages/1.json')){pageStartedResolve();await pageGate;return route.continue();}
   if(url.includes('/details/'))detailRequests+=1;
   return route.continue();
  });
  await page.goto(PROJECT+'/issues');
  await page.getByRole('button',{name:'Load complete catalog'}).click();
  await pageStarted;
  await page.locator('.issue-link').first().click();
  await expect(page.getByRole('button',{name:'Back to observations'})).toBeVisible();
  releasePage();
  await expect.poll(()=>detailRequests).toBe(1);
  await page.waitForTimeout(250);
  expect(detailRequests).toBe(1);
 });

 test('multi-word finding search retains spaces while synchronizing the URL',async({page})=>{
  await page.goto(PROJECT+'/issues');
  const search=page.getByLabel('Search loaded findings');
  await expect(search).toBeVisible();
  await search.pressSequentially('sql injection',{delay:75});
  await expect(search).toHaveValue('sql injection');
  await expect(page).toHaveURL(/q=sql(?:\+|%20)injection/);
 });

 test('deep-linked issue filters survive the initial report selection',async({page})=>{
  await page.goto(`${PROJECT}/issues?severity=CRITICAL`);
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await expect.poll(()=>new URL(page.url()).hash).toContain('severity=CRITICAL');
  await expect(page).toHaveURL(/target=fixture-target/);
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
  await expect(page.getByLabel('Search loaded findings')).toBeVisible();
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
  await expect(page.getByLabel('Search loaded findings')).toBeVisible();
 });

 test('project summary failure is explicit instead of leaving Findings on a permanent skeleton',async({page})=>{
  await page.route('**/data/reports/retained/project-overview.json',route=>route.fulfill({status:503,contentType:'application/json',body:'{"error":"temporary"}'}));
  await page.goto(PROJECT+'/issues');
  await expect(page.getByText('Evidence summary unavailable')).toBeVisible();
  await expect(page.getByText('No report available yet. Run analysis to publish the first report.')).toHaveCount(0);
  await page.getByRole('button',{name:'Refresh results'}).click();
  await expect(page.getByText('Evidence summary unavailable')).toBeVisible();
  await expect(page.locator('.journey-state-loading')).toHaveCount(0);
  await page.locator('.shell-links').getByRole('link',{name:'Overview'}).click();
  await expect(page.getByRole('heading',{name:'The selected summary could not be opened'})).toBeVisible();
  await expect(page.getByText('Source located')).toHaveCount(0);
  await expect(page.getByText('No repeated high-priority clusters found')).toHaveCount(0);
  await page.locator('.shell-links').getByRole('link',{name:'Coverage'}).click();
  await expect(page.getByRole('heading',{name:'Analysis channels'})).toBeVisible();
  await expect(page.getByText('Evidence summary unavailable')).toHaveCount(0);
 });

 test('coverage failure retries instead of returning to a permanent loading state',async({page})=>{
   let attempts=0,indexRequests=0;
   await page.route('**/data/index.json',async route=>{
    indexRequests++;
    if(indexRequests===2)await new Promise(resolve=>setTimeout(resolve,150));
    return route.fallback();
   });
  await page.route('**/data/reports/retained/coverage.json',async route=>{
   attempts++;
    if(attempts<=2)return route.fulfill({status:503,contentType:'application/json',body:'{"error":"temporary coverage failure"}'});
   return route.fallback();
  });
  await page.goto(PROJECT+'/coverage');
   await expect(page.getByText('Coverage unavailable')).toBeVisible();
  await page.getByRole('button',{name:'Refresh results'}).click();
   await expect(page.getByRole('button',{name:'Refresh results'})).toBeVisible();
   await expect(page.getByText('Coverage unavailable')).toBeVisible();
   await expect(page.locator('.journey-state-loading')).toHaveCount(0);
   await page.getByRole('button',{name:'Refresh results'}).click();
  await expect(page.getByRole('heading',{name:'Analysis channels'})).toBeVisible();
   await expect(page.getByText('Coverage unavailable')).toHaveCount(0);
  await expect(page.locator('.journey-state-loading')).toHaveCount(0);
   expect(attempts).toBeGreaterThanOrEqual(3);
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
  await expect(page.getByText('Loading the first page of immutable observations')).toBeVisible();
  await expect(page.getByRole('button',{name:'Load complete catalog'})).toHaveCount(0);
  releasePageZero();await navigation;
  await expect(page.getByRole('button',{name:'Retry remaining pages'})).toBeVisible();
  await page.getByRole('button',{name:'Retry remaining pages'}).click();
  await retryPageZeroStarted;
  releaseRetryPageOne();
  await expect(page.getByText(/remaining 2 bounded pages/)).toBeVisible();
  await expect(page.getByText('No findings match these filters.')).toHaveCount(0);
  await expect(page.getByText('Loading the first page of immutable observations')).toBeVisible();
  await page.locator('.shell-links').getByRole('link',{name:'Coverage'}).click();
  await page.locator('.shell-links').getByRole('link',{name:'Observations'}).click();
  await expect(page.getByText('Loading the first page of immutable observations')).toBeVisible();
  releaseRetryRemainder();
  await expect(page.getByLabel('Search loaded findings')).toBeVisible();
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
  await page.getByLabel('Search loaded findings').fill('Report');
  await expect(page).toHaveURL(/q=Report/);
  await page.getByLabel('Target revision').fill('feature/state');
  await expect(page).toHaveURL(/target=b/);
  await expect(page).not.toHaveURL(/q=Report/);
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
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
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
    availableWidth:window.innerWidth-248,
   };
  });
  expect(geometry.position).not.toBe('sticky');
  expect(geometry.bannerBottom).toBeLessThanOrEqual(geometry.followingTop);
  expect(geometry.workspaceWidth/geometry.availableWidth).toBeGreaterThan(.9);
 });

 test('mobile issues use bounded evidence cards instead of compressed table columns',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  const revision=page.getByRole('region',{name:'Selected analysis revision'});
  await expect(revision).toContainText('combustrrr/Agentic-Kibana');
  await expect(revision).toContainText('Target freshness unavailable');
  await expect(revision).toContainText('Partial');
  await expect(revision.locator('.revision-repository strong')).toHaveCSS('white-space','normal');
  await expect(page.locator('.shell-mobile-target strong')).toHaveCSS('overflow-wrap','anywhere');
  await expect(page.locator('.issues-table .ant-table-thead')).toHaveCSS('position','absolute');
  await expect(page.locator('.issues-table .ant-table-row')).toHaveCount(20);
  const geometry=await page.evaluate(()=>({
   documentWidth:document.documentElement.scrollWidth,
   viewportWidth:window.innerWidth,
   tabs:[...document.querySelectorAll('.project-navigation .ant-tabs-tab')].map(item=>item.getBoundingClientRect()),
   bottomNav:document.querySelector('.shell-mobile-nav')?.getBoundingClientRect(),
	   shellTargets:[...document.querySelectorAll('.shell-mobile-nav a,.shell-mobile-nav button')].map(item=>item.getBoundingClientRect()),
   firstRow:document.querySelector('.issues-table .ant-table-row')?.getBoundingClientRect(),
  }));
  expect(geometry.documentWidth).toBe(geometry.viewportWidth);
  expect(geometry.tabs).toHaveLength(4);
  expect(geometry.tabs.every(tab=>tab.width===0&&tab.height===0)).toBe(true);
  expect(geometry.bottomNav?.right).toBeLessThanOrEqual(geometry.viewportWidth);
	  expect(geometry.shellTargets.every(target=>target.width>=44&&target.height>=44)).toBe(true);
  expect(geometry.firstRow?.width).toBeLessThanOrEqual(370);
 });

 test('mobile finding detail opens as a bounded dedicated screen',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await expect(page.locator('.issues-table .ant-table-row')).toHaveCount(20);
  await page.locator('.issue-link').first().click();
  const screen=page.locator('.issue-detail-screen');
  await expect(screen).toBeVisible();
  await expect(page.locator('.workspace-tab-issues')).toBeHidden();
  await expect(page.locator('.findings-list')).toBeHidden();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(screen.getByRole('heading',{name:'Evidence detail'})).toBeVisible();
  await expect(screen.getByRole('button',{name:'Back to observations'})).toHaveCSS('min-height','44px');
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
  await expect(page.locator('.workspace-tab-issues')).toBeHidden();
  await expect(page.locator('.findings-list')).toBeHidden();
  await expect(page.locator('.findings-workspace.split')).toHaveCount(0);
  await expect(page.locator('.evidence-panel')).toHaveCount(0);
  await expect(page.getByRole('dialog')).toHaveCount(0);
 });

 test('finding detail distinguishes a missing record from a failed evidence request',async({page})=>{
  await page.setViewportSize({width:1024,height:900});
  await page.route('**/data/reports/retained/finding-locators/*.json',route=>route.fulfill({json:[]}));
  await page.goto(PROJECT+'/issues');
  await page.locator('.issue-link').first().click();
  await expect(page.getByRole('heading',{name:'This observation is not in the selected report'})).toBeVisible();
  await expect(page.locator('.journey-state-empty')).toBeVisible();
  await page.unroute('**/data/reports/retained/finding-locators/*.json');
  await page.route('**/data/reports/retained/finding-locators/*.json',route=>route.fulfill({status:503,body:'unavailable'}));
  await page.getByRole('button',{name:'Back to observations'}).click();
  await page.locator('.issue-link').first().click();
  await expect(page.getByRole('heading',{name:'The observation could not be retrieved'})).toBeVisible();
  await expect(page.locator('.journey-state-error')).toBeVisible();
  await expect(page.getByRole('button',{name:'Retry observation'})).toBeVisible();
 });

 test('finding source preview failure remains explicit and retryable',async({page})=>{
  await page.setViewportSize({width:1024,height:900});
  let attempts=0,signalSource!:()=>void,releaseSource!:()=>void;
  const sourceStarted=new Promise<void>(resolve=>{signalSource=resolve;}),sourceGate=new Promise<void>(resolve=>{releaseSource=resolve;});
  await page.route('**/data/reports/retained/sources/fixture.json',async route=>{
   attempts++;
   if(attempts===1){signalSource();await sourceGate;return route.fulfill({status:503,body:'source temporarily unavailable'});}
   return route.fallback();
  });
  await page.goto(PROJECT+'/issues');
  await page.locator('.issue-link').first().click();
  await sourceStarted;
  await expect(page.getByRole('heading',{name:'Retrieving the retained source preview'})).toBeVisible();
  await expect(page.getByText('Source preview was not retained for this finding.')).toHaveCount(0);
  releaseSource();
  await expect(page.getByText('Source preview could not be retrieved')).toBeVisible();
  await page.getByRole('button',{name:'Retry source preview'}).click();
  await expect(page.getByRole('heading',{name:'Code at the reported location'})).toBeFocused();
  await expect(page.getByRole('heading',{name:'Loading the selected finding'})).toHaveCount(0);
  await expect(page.getByLabel(/Read-only source context/)).toBeVisible();
  await expect(page.getByText('Source preview could not be retrieved')).toHaveCount(0);
  expect(attempts).toBe(2);
 });

 test('findings default remains bounded from large canvas to small screen',async({page})=>{
  const reportRequests:string[]=[];
  page.on('request',request=>{if(request.url().includes('/data/reports/retained/'))reportRequests.push(request.url());});
  await page.setViewportSize({width:1440,height:900});
  await page.goto(PROJECT);
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await expect(page.locator('.overview-chart')).toHaveCount(0);
  await expect.poll(()=>page.locator('.revision-ribbon').evaluate(element=>element.scrollWidth<=element.clientWidth&&[...element.children].every(child=>child.getBoundingClientRect().right<=element.getBoundingClientRect().right+1))).toBe(true);
  await page.setViewportSize({width:1024,height:900});
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await expect.poll(()=>page.locator('.revision-ribbon').evaluate(element=>element.scrollWidth<=element.clientWidth&&[...element.children].every(child=>child.getBoundingClientRect().right<=element.getBoundingClientRect().right+1))).toBe(true);
  await page.setViewportSize({width:390,height:844});
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  const before=reportRequests.length;
  expect(reportRequests).toHaveLength(before);
  const geometry=await page.evaluate(()=>({documentWidth:document.documentElement.scrollWidth,viewportWidth:innerWidth}));
  expect(geometry.documentWidth).toBe(geometry.viewportWidth);
  expect(reportRequests.some(url=>url.includes('findings-catalog')||url.includes('findings-pages'))).toBe(true);
 });

 test('distinct workspace screens reset to a readable route start',async({page})=>{
  await page.goto(PROJECT);
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await page.evaluate(()=>window.scrollTo(0,900));
  const before=await page.evaluate(()=>window.scrollY);
  await page.locator('.shell-links').getByRole('link',{name:'Coverage'}).evaluate((element:HTMLElement)=>element.click());
  await expect(page.getByRole('heading',{name:'Analysis channels'})).toBeVisible();
  await page.waitForTimeout(100);
  const after=await page.evaluate(()=>window.scrollY);
  expect(before).toBeGreaterThan(0);
  expect(after).toBeLessThanOrEqual(200);
 });

 test('project screens have canonical URLs and remain coherent through browser history',async({page})=>{
  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/issues$/);

  await page.locator('.shell-links').getByRole('link',{name:'Overview'}).click();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/overview$/);
  await expect(page.getByRole('heading',{name:'Where should the review focus?'})).toBeVisible();

  await page.locator('.shell-links').getByRole('link',{name:'Coverage'}).click();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/coverage$/);
  await expect(page.getByRole('heading',{name:'Analysis channels'})).toBeVisible();

  await page.goBack();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/overview$/);
  await expect(page.getByRole('heading',{name:'Where should the review focus?'})).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/issues$/);
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await page.goForward();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/overview$/);
 });

 test('settings sections preserve their canonical URL through back and forward',async({page})=>{
  await page.goto(PROJECT+'/overview');
  await page.locator('.shell-links').getByRole('link',{name:'Settings'}).click();
  await expect(page).toHaveURL(/#\/settings\/overview\?project=1278177697$/);
  await expect(page.getByRole('heading',{name:'Account and preferences'})).toBeVisible();

  await page.locator('.settings-rail').getByRole('link',{name:/Integrations/}).click();
  await expect(page).toHaveURL(/#\/settings\/integrations\?project=1278177697$/);
  await expect(page.getByRole('heading',{name:'Integrations'})).toBeVisible();

  await page.goBack();
  await expect(page).toHaveURL(/#\/settings\/overview\?project=1278177697$/);
  await expect(page.getByRole('heading',{name:'Account and preferences'})).toBeVisible();
  await page.goForward();
  await expect(page).toHaveURL(/#\/settings\/integrations\?project=1278177697$/);
 });

 test('finding close returns through history without creating a back-button loop',async({page})=>{
  await page.setViewportSize({width:1024,height:900});
  await page.goto(PROJECT+'/issues');
  await page.locator('.issue-link').first().click();
  await expect(page).toHaveURL(/\bissue=/);
  await expect(page.getByRole('heading',{name:'Evidence detail'})).toBeVisible();

  await page.getByRole('button',{name:'Back to observations'}).click();
  await expect(page).not.toHaveURL(/\bissue=/);
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();

  await page.goForward();
  await expect(page).toHaveURL(/\bissue=/);
  await expect(page.getByRole('heading',{name:'Evidence detail'})).toBeVisible();
 });

 test('repeated close input cannot traverse past the findings origin',async({page})=>{
  await page.setViewportSize({width:1440,height:900});
  await page.goto(PROJECT+'/overview');
  await page.locator('.shell-links').getByRole('link',{name:'Observations'}).click();
  await page.locator('.issue-link').first().click();
  await expect(page.getByRole('heading',{name:'Evidence detail'})).toBeVisible();
  await page.evaluate(()=>{window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));});
  await expect(page).not.toHaveURL(/\bissue=/);
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/overview$/);
 });

 test('finding close preserves filters changed while the detail is open',async({page})=>{
  await page.setViewportSize({width:1440,height:900});
  await page.goto(PROJECT+'/issues');
  await page.locator('.issue-link').first().click();
  await expect(page.getByRole('heading',{name:'Evidence detail'})).toBeVisible();
  await page.evaluate(()=>{
    const [path,query='']=location.hash.split('?');
    const params=new URLSearchParams(query);
    params.set('q','Fixture');
    history.replaceState(history.state,'',`${path}?${params.toString()}`);
    window.dispatchEvent(new HashChangeEvent('hashchange'));
  });
  await expect(page).toHaveURL(/q=Fixture/);

  await page.getByRole('button',{name:'Back to observations'}).click();
  await expect(page).not.toHaveURL(/\bissue=/);
  await expect(page).toHaveURL(/q=Fixture/);
  await expect(page.getByRole('textbox',{name:'Search loaded findings'})).toHaveValue('Fixture');
 });

 test('opening and closing a finding retains the filtered list context',async({page})=>{
  await page.goto(PROJECT+'/issues');
  const search=page.getByLabel('Search loaded findings');
  await search.fill('CVE-2026-42561');
  await expect(page).toHaveURL(/q=CVE-2026-42561/);
  await page.locator('.issue-link').first().click();
  await expect(page).toHaveURL(/q=CVE-2026-42561/);
  await expect(page).toHaveURL(/\bissue=/);
  await page.getByRole('button',{name:'Back to observations'}).click();
  await expect(page).not.toHaveURL(/\bissue=/);
  await expect(search).toHaveValue('CVE-2026-42561');
 });

 test('related finding navigation replaces the open detail instead of stacking history',async({page})=>{
  await page.setViewportSize({width:1440,height:900});
  await page.goto(PROJECT+'/overview');
  await page.locator('.shell-links').getByRole('link',{name:'Observations'}).click();
  await page.locator('.issue-link').first().click();
  await expect(page.getByRole('heading',{name:'Evidence detail'})).toBeVisible();
  const related=page.locator('.related-finding').first();
  await expect(related).toBeVisible();
  await related.click();
  await page.getByRole('button',{name:'Back to observations'}).click();
  await expect(page).not.toHaveURL(/\bissue=/);
  await page.goBack();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/overview/);
 });

 test('route feedback uses a dismissible accessible notification state',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto(PROJECT+'/overview');
  await page.getByRole('button',{name:'Refresh results'}).click();
  const notice=page.locator('#ui-message');
  await expect(notice).toHaveAttribute('role','status');
  await expect(notice).toHaveAttribute('aria-live','polite');
  await expect(notice).toContainText('Checking for a new report');
  const [noticeBox,navigationBox]=await Promise.all([notice.boundingBox(),page.locator('.shell-mobile-nav').boundingBox()]);
  expect(noticeBox).not.toBeNull();expect(navigationBox).not.toBeNull();expect(noticeBox!.y+noticeBox!.height).toBeLessThanOrEqual(navigationBox!.y);
  await notice.getByRole('button',{name:'Dismiss notification'}).click();
  await expect(notice).toHaveCount(0);
  await page.getByRole('button',{name:'Refresh results'}).click();
  await expect(notice).toBeVisible();
  await page.getByRole('button',{name:'More workspace destinations'}).click();
  await expect(notice).toHaveCount(0);
 });

 test('coverage keeps scanner outcomes separate from downloadable reports',async({page})=>{
  await page.goto(PROJECT+'/coverage');
  await expect(page.getByRole('heading',{level:1,name:/Code Analysis workspace/})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Scanner catalog'})).toBeVisible();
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
  await page.getByRole('button',{name:'Open setup guide'}).first().click();
  const setupDialog=page.getByRole('dialog',{name:/repository setup guide/});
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
  await expect(page.getByRole('heading',{name:'Download reports'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Complete scanner evidence report'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Download complete PDF'})).toBeVisible();
  await expect(page.getByText('Create a filtered observations report',{exact:true})).toBeVisible();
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
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await expectAxeClean(page);

  await page.goto(PROJECT+'/issues');
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await page.getByRole('button',{name:'Load complete catalog'}).click();
  await expect(page.getByLabel('Search loaded findings')).toBeVisible();
  await expectAxeClean(page);

  await page.goto(PROJECT+'/coverage');
  await expect(page.getByRole('heading',{name:'Analysis channels'})).toBeVisible();
  await expectAxeClean(page);

  await page.goto(PROJECT+'/report');
  await expect(page.getByRole('heading',{name:'Download reports'})).toBeVisible();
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
  await expect(page.getByLabel('Search loaded findings')).toBeVisible();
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
  await detail.getByRole('button',{name:'Back to observations'}).click();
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
  await page.getByRole('combobox',{name:'Revision'}).focus();
  await page.keyboard.press('Escape');
  await expect(page).toHaveURL(/#\/projects\/1278177697\/run$/);
  await page.evaluate(()=>{if(document.activeElement instanceof HTMLElement)document.activeElement.blur();});
  await page.keyboard.press('Escape');
  await expect(page).toHaveURL(/#\/projects\/1278177697\/issues$/);
  await page.goto(`${PROJECT}/issues?target=fixture-target`);
  await page.getByRole('link',{name:'Run analysis'}).click();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/run\?target=fixture-target$/);
  await expect(page.locator('.analysis-configurator-screen')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page).toHaveURL(/#\/projects\/1278177697\/issues\?target=fixture-target$/);
  await page.goto(`${PROJECT}/overview`);
  await page.getByRole('link',{name:'Run analysis'}).click();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/run$/);
  await page.keyboard.press('Escape');
  await expect(page).toHaveURL(/#\/projects\/1278177697\/overview$/);
 });

 test('theme persists and mobile navigation remains bounded',async({page},testInfo)=>{
  await page.goto(`${PROJECT}/issues?target=fixture-target`);
  await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
  await page.screenshot({path:testInfo.outputPath('desktop-dark.png'),fullPage:true});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await expect(page.locator('.shell-header').getByText('Light',{exact:true})).toHaveCount(0);
  await expect(page.getByLabel('Open navigation')).toHaveCount(0);
  await page.locator('.shell-header').getByRole('link',{name:'Settings'}).click();
  await expect(page).toHaveURL(/#\/settings\/overview\?project=1278177697&target=fixture-target$/);
  await page.locator('.shell-header').getByRole('link',{name:'Observations'}).click();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/issues\?target=fixture-target$/);
  await page.locator('.shell-header').getByRole('link',{name:'Settings'}).click();
   await expect(page.getByRole('group',{name:'Institutional contributors'})).toBeVisible();
   await expect(page.getByAltText('IIT Bombay Trust Lab')).toBeVisible();
   await expect(page.getByAltText('Mphasis')).toBeVisible();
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
  await expect(page.locator('html')).toHaveCSS('scroll-padding-top','48px');
  await expect(page.locator('html')).toHaveCSS('scroll-padding-bottom','72px');
  await expect(page.locator('.shell-header')).toBeHidden();
  await expect(page.getByLabel('Settings section',{exact:true})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:testInfo.outputPath('mobile-light.png'),fullPage:true});
  await page.locator('.settings-preference-list').getByText('Dark',{exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
  await page.screenshot({path:testInfo.outputPath('mobile-dark.png'),fullPage:true});
  await page.goto(PROJECT);
  await expect(page.locator('.shell-mobile-nav')).toBeVisible();
  await page.getByRole('button',{name:'More workspace destinations'}).click();
  const mobileProjects=page.locator('.shell-mobile-more').getByRole('link',{name:'Projects'});
  await expect(mobileProjects).toBeVisible();
  await expect(page.locator('.shell-mobile-more').getByRole('link',{name:'Run analysis'})).toBeVisible();
  await expect(page.locator('.shell-mobile-more').getByRole('link',{name:'Settings'})).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(mobileProjects).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.locator('.shell-mobile-more')).toHaveCount(0);
  await expect(page.getByRole('button',{name:'More workspace destinations'})).toBeFocused();
  await page.getByRole('button',{name:'More workspace destinations'}).click();
  await page.locator('.shell-mobile-target').click();
  await expect(page.locator('.shell-mobile-more')).toHaveCount(0);
 });

 test('mobile More identifies Exports as the current destination',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.goto(PROJECT+'/report');
  const more=page.getByRole('button',{name:'More workspace destinations, Exports selected'});
  await expect(more).toHaveClass(/active/);
  await more.click();
  await expect(page.locator('.shell-mobile-more').getByRole('link',{name:'Exports'})).toHaveAttribute('aria-current','page');
 });
});
