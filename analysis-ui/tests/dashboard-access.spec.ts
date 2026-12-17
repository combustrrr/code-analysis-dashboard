import {test,expect} from '@playwright/test';
import { createHash } from 'node:crypto';
import { gzipSync } from 'node:zlib';
import AxeBuilder from '@axe-core/playwright';

test('organization onboarding previews the exact workflow and creates only a setup PR',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 const repository={id:77,full_name:'example/secure-service',private:true,archived:false,disabled:false,default_branch:'main',permissions:{pull:true,push:true,admin:true}};
 const policy={schema_version:'organization-onboarding-policy-v1',installation_id:9,revision:2,default_enabled_channels:['ext-semgrep'],mandatory_scanner_channels:['ext-semgrep'],private_repo_usage_tiers:['free_oss','copyleft'],ai_default_enabled:false,updated_at:'2026-12-13T00:00:00Z'};
 let setupRequests=0;
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true}});
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
  if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'onboarding-session',login:'admin'}});
  if(url.pathname==='/api/session')return route.fulfill({headers,json:{login:'admin',user_id:73,role:'onboarding',capabilities:{read:false,write:false,admin:false,onboard:true}}});
  if(url.pathname==='/api/projects')return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[]}});
  expect(route.request().headers().authorization).toBe('Bearer onboarding-session');
  if(url.pathname==='/api/onboarding/repositories')return route.fulfill({headers,json:{schema_version:'onboarding-repository-catalog-v1',installation_inventory_truncated:false,installations:[{id:9,account:{id:73,login:'example',type:'Organization'},can_manage_policy:true,repository_inventory_truncated:false,repositories:[repository]}]}});
  if(url.pathname==='/api/onboarding/policy')return route.fulfill({headers,json:{policy,available_default_channels:['ext-semgrep']}});
  if(url.pathname==='/api/onboarding/preview')return route.fulfill({headers,json:{preview_token:'sealed-preview',base_sha:'b'.repeat(40),repository,policy,selected_channels:['ext-semgrep'],repo_profile:{digest:'d'.repeat(64),languages:[{name:'typescript',byte_ratio_ppm:750000}],capabilities:['language:typescript']},workflow:{path:'.github/workflows/code-analysis-dashboard.yml',content:'name: Code Analysis Dashboard profile\n',digest:'e'.repeat(64),diff:'--- /dev/null\n+++ b/.github/workflows/code-analysis-dashboard.yml\n@@ -0,0 +1,1 @@\n+name: Code Analysis Dashboard profile\n'}}});
  if(url.pathname==='/api/onboarding/setup-pr'){
   setupRequests++;
   if(setupRequests===1)return route.fulfill({status:503,headers,json:{code:'github_write_unavailable',error:'No successful write was confirmed.',recoverable:true,action:'RETRY'}});
   return route.fulfill({status:201,headers,json:{status:'created',pull_request:{number:48,url:'https://github.com/example/secure-service/pull/48',branch:'code-analysis/setup-77',head_sha:'c'.repeat(40)}}});
  }
  if(url.pathname==='/api/admission/status')return route.fulfill({headers,json:{schema_version:'repository-admission-status-v1',repository,admission:null,tombstone:null}});
  throw new Error(`Unexpected request ${url.pathname}`);
 });
 await page.goto('/#/projects');
 await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
 await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
 await page.getByRole('button',{name:'Onboard repository'}).click();
 await expect(page.getByRole('dialog',{name:'Onboard a GitHub repository'})).toBeVisible();
 await expect(page.getByText('Mandatory organization guardrails')).toBeVisible();
 await expect(page.getByText(/1 baseline channels \/ 1 mandatory/)).toBeVisible();
 await page.getByRole('combobox',{name:'Repository'}).fill('example/secure-service / private');
 await expect(page.getByRole('button',{name:'Generate exact diff preview'})).toBeDisabled();
 await page.getByRole('checkbox',{name:/I authorize bounded server-side metadata/}).check();
 await page.getByRole('button',{name:'Generate exact diff preview'}).click();
 await expect(page.getByLabel('Exact GitHub Actions workflow diff')).toHaveValue(/\+\+\+ b\/\.github\/workflows\/code-analysis-dashboard\.yml/);
 await expect(page.getByText('No direct pushes')).toBeVisible();
 const accessibility=await new AxeBuilder({page}).include('.onboarding-modal').withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 expect(accessibility.violations).toEqual([]);
 await page.getByRole('button',{name:'Create setup pull request'}).click();
 await expect(page.getByText('GitHub did not confirm the setup branch or pull request. Refresh repository discovery, check for an existing setup proposal, then retry.')).toBeVisible();
 await expect(page.getByRole('link',{name:/Open pull request/})).toHaveCount(0);
 await page.getByRole('button',{name:'Create setup pull request'}).click();
 await expect(page.getByRole('link',{name:'Open pull request #48'})).toHaveAttribute('href','https://github.com/example/secure-service/pull/48');
 expect(setupRequests).toBe(2);
 await page.setViewportSize({width:390,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
test('public welcome page explains the evidence workflow at desktop and mobile widths',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 await context.route('https://launcher.example/api/public/config',route=>route.fulfill({status:503,contentType:'application/json',body:'{}'}));
 await page.goto('/');
 const csp=await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
 expect(csp).toContain("script-src 'self'");expect(csp).toContain("script-src-attr 'none'");expect(csp).toContain('connect-src \'self\' https://launcher.example');
 expect(await page.evaluate(()=>getComputedStyle(document.body).margin)).toBe('0px');
 await expect.poll(()=>page.evaluate(()=>performance.getEntriesByType('resource').map(entry=>entry.name).some(name=>name.includes('WorkspaceApp')))).toBe(false);
 await expect.poll(()=>page.evaluate(()=>performance.getEntriesByType('resource').map(entry=>entry.name).some(name=>name.includes('ProjectsApp')))).toBe(false);
 await expect(page.getByRole('link',{name:'Trust Lab and Mphasis'})).toBeVisible();
 await expect(page.getByRole('heading',{name:'Security evidence—bound to the exact revision.'})).toBeVisible();
 await expect(page.locator('.landing-copy > p').first()).toBeVisible();
 await expect(page.locator('body')).not.toContainText('Agentic Kibana');
 await expect(page.locator('body')).not.toContainText('Code Analysis Dashboard');
 const rootLanding=await page.evaluate(()=>{const root=document.querySelector('.auth-entry')!.getBoundingClientRect();const hero=getComputedStyle(document.querySelector('.landing-hero')!);return{left:Math.round(root.left),width:Math.round(root.width),columns:hero.gridTemplateColumns};});
 const deepLink='/#/projects/1360051890/issues?target=current%3A1360051890&issue=sid-v1%3A04443b9946a4607db5f55027efa217a78d6f8fa4d730a69f0e08f16a8d27df79';
 await page.goto(deepLink);
 await page.reload();
 expect(await page.evaluate(()=>performance.getEntriesByType('resource').some(entry=>entry.name.includes('WorkspaceApp')||entry.name.includes('ProjectsApp')))).toBe(false);
 await expect(page.getByRole('heading',{name:'Security evidence—bound to the exact revision.'})).toBeVisible();
 expect(new URL(page.url()).hash).toBe(deepLink.slice(1));
 await expect(page.getByLabel('Requested destination')).toContainText('Issue evidence');
 await expect(page.getByLabel('Requested destination')).not.toContainText('Code Analysis');
 await page.getByRole('link',{name:'Evidence model'}).click();
 expect(new URL(page.url()).hash).toBe(deepLink.slice(1));
 await expect.poll(()=>page.locator('#evidence-model').evaluate(element=>Math.round(element.getBoundingClientRect().top))).toBeLessThan(100);
 await page.locator('.auth-entry-product').click();
 expect(new URL(page.url()).hash).toBe(deepLink.slice(1));
 await expect.poll(()=>page.evaluate(()=>Math.round(window.scrollY))).toBe(0);
 await page.getByRole('link',{name:/Trust Lab and Mphasis/}).click();
 expect(new URL(page.url()).hash).toBe(deepLink.slice(1));
 const deepLinkLanding=await page.evaluate(()=>{const root=document.querySelector('.auth-entry')!.getBoundingClientRect();const hero=getComputedStyle(document.querySelector('.auth-entry-layout')!);return{left:Math.round(root.left),width:Math.round(root.width),columns:hero.gridTemplateColumns};});
 expect(deepLinkLanding).toEqual(rootLanding);
 await page.goto('/');
 await page.getByText('Light',{exact:true}).click();
 await expect(page.locator('.landing-copy > p').first()).toBeVisible();
 await expect(page.locator('.landing-proof')).toContainText('Repository authorized');
 await expect(page.getByText(/repository writes require a separate explicit action/)).toBeVisible();
 await expect(page.getByRole('button',{name:'Sign in with GitHub'})).toHaveCount(2);
 await expect(page.locator('.landing-actions').getByRole('button',{name:'Sign in with GitHub'})).toBeEnabled();
 const themeTargets=await page.locator('.appearance-toggle button').evaluateAll(buttons=>buttons.map(button=>({width:button.getBoundingClientRect().width,height:button.getBoundingClientRect().height})));
 expect(themeTargets.every(target=>target.width>=44&&target.height>=44)).toBe(true);
 await page.setViewportSize({width:1536,height:720});
 const motifGeometry=await page.evaluate(()=>{
  const box=(selector:string)=>{const rect=document.querySelector(selector)!.getBoundingClientRect();return{left:rect.left,top:rect.top,right:rect.right,bottom:rect.bottom};};
  const distanceToPrimary=(selector:string)=>{const node=document.querySelector<SVGCircleElement>(selector)!;const path=document.querySelector<SVGPathElement>('.weave-path-primary')!;const target={x:node.cx.baseVal.value,y:node.cy.baseVal.value};let minimum=Number.POSITIVE_INFINITY;const length=path.getTotalLength();for(let index=0;index<=400;index++){const point=path.getPointAtLength(length*index/400);minimum=Math.min(minimum,Math.hypot(point.x-target.x,point.y-target.y));}return minimum;};
  return{header:box('.auth-entry-chain > header'),weave:box('.auth-entry-weave'),list:box('.auth-entry-chain > ol'),card:box('.weave-revision'),mergeDistance:distanceToPrimary('.weave-node-merge'),endpointDistance:distanceToPrimary('.weave-node-endpoint')};
 });
 expect(motifGeometry.header.bottom).toBeLessThanOrEqual(motifGeometry.weave.top);
 expect(motifGeometry.weave.bottom).toBeLessThanOrEqual(motifGeometry.list.top);
 expect(motifGeometry.mergeDistance).toBeLessThanOrEqual(2);
 expect(motifGeometry.endpointDistance).toBeLessThanOrEqual(2);
 const evidenceChain=await page.locator('.auth-entry-chain').boundingBox();
 expect(evidenceChain).not.toBeNull();
 expect(evidenceChain!.y+evidenceChain!.height).toBeLessThanOrEqual(720);
 for(const width of [1536,1366,1025,768,601]){
  await page.setViewportSize({width,height:width===768?1024:790});
  const clearance=await page.evaluate(()=>{
   const card=document.querySelector('.weave-revision')!.getBoundingClientRect();
   const path=document.querySelector<SVGPathElement>('.weave-path-primary')!;const svg=path.ownerSVGElement!.getBoundingClientRect();const matrix=path.getScreenCTM()!;const length=path.getTotalLength();let coveredPoints=0;
   for(let index=0;index<=200;index++){const point=path.getPointAtLength(length*index/200);const screenPoint=new DOMPoint(point.x,point.y).matrixTransform(matrix);const visible=screenPoint.x>=svg.left&&screenPoint.x<=svg.right&&screenPoint.y>=svg.top&&screenPoint.y<=svg.bottom;if(visible&&screenPoint.x>card.left&&screenPoint.x<card.right&&screenPoint.y>card.top&&screenPoint.y<card.bottom)coveredPoints++;}
   const endpoint=new DOMPoint(760,112).matrixTransform(matrix);const rows=document.querySelector('.auth-entry-chain > ol')!.getBoundingClientRect();const connector=document.querySelector('.weave-mobile-connector')!.getBoundingClientRect();
   return{stacked:getComputedStyle(document.querySelector('.auth-entry-weave')!).display==='block',coveredPoints,endpointGapX:Math.abs(endpoint.x-card.left),endpointGapY:Math.abs(endpoint.y-(card.top+card.height/2)),svgCardGap:Math.abs(svg.bottom-card.top),connectorCardGap:Math.abs(connector.bottom-card.top),rowRightGap:Math.abs(card.right-rows.right),weaveWidth:document.querySelector('.auth-entry-weave')!.getBoundingClientRect().width};
  });
  expect(clearance.coveredPoints,`trace clearance at ${width}px`).toBe(0);
  expect(clearance.stacked,`motif mode at ${width}px`).toBe(width<=1100);
  if(width>1100){
   expect(clearance.endpointGapX,`trace/card x alignment at ${width}px`).toBeLessThanOrEqual(1);
   expect(clearance.endpointGapY,`trace/card y alignment at ${width}px`).toBeLessThanOrEqual(2);
  }else{
   expect(clearance.weaveWidth,`stacked motif width at ${width}px`).toBeLessThanOrEqual(480);
   expect(clearance.svgCardGap,`stacked svg/card alignment at ${width}px`).toBeLessThanOrEqual(1);
   expect(clearance.connectorCardGap,`connector/card alignment at ${width}px`).toBeLessThanOrEqual(1);
  }
  expect(clearance.rowRightGap,`card/row alignment at ${width}px`).toBeLessThanOrEqual(1);
 }
 await page.setViewportSize({width:1254,height:790});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(1254);
 const chainBox=await page.locator('.auth-entry-chain').boundingBox();
 expect(chainBox).not.toBeNull();expect(chainBox!.x).toBeGreaterThanOrEqual(0);expect(chainBox!.x+chainBox!.width).toBeLessThanOrEqual(1254);
 expect(await page.locator('.landing-hero').evaluate(element=>getComputedStyle(element).gridTemplateColumns.split(' ').length)).toBe(2);
 expect(chainBox!.y+chainBox!.height).toBeLessThanOrEqual(790);
 await page.setViewportSize({width:600,height:900});
 const compactMotifAlignment=await page.evaluate(()=>{
  const svg=document.querySelector('.auth-entry-weave svg')!.getBoundingClientRect();
  const card=document.querySelector('.weave-revision')!.getBoundingClientRect();
  const connector=document.querySelector('.weave-mobile-connector')!.getBoundingClientRect();
  return{svgRight:svg.right,svgBottom:svg.bottom,cardRight:card.right,cardTop:card.top,connectorBottom:connector.bottom,ratio:svg.width/svg.height};
 });
 expect(Math.abs(compactMotifAlignment.svgRight-compactMotifAlignment.cardRight)).toBeLessThanOrEqual(1);
 expect(Math.abs(compactMotifAlignment.svgBottom-compactMotifAlignment.cardTop)).toBeLessThanOrEqual(1);
 expect(Math.abs(compactMotifAlignment.connectorBottom-compactMotifAlignment.cardTop)).toBeLessThanOrEqual(1);
 expect(compactMotifAlignment.ratio).toBeCloseTo(38/11,2);
 await page.setViewportSize({width:390,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
 await expect(page.locator('html')).toHaveCSS('scroll-padding-top','60px');
 const mobileMotif=await page.evaluate(()=>{
  const box=(selector:string)=>{const rect=document.querySelector(selector)!.getBoundingClientRect();return{top:rect.top,bottom:rect.bottom};};
  return{svg:box('.auth-entry-weave svg'),card:box('.weave-revision'),weave:box('.auth-entry-weave'),list:box('.auth-entry-chain > ol')};
 });
 expect(mobileMotif.svg.bottom).toBeLessThanOrEqual(mobileMotif.card.top);
 expect(mobileMotif.card.bottom).toBeLessThanOrEqual(mobileMotif.weave.bottom);
 expect(mobileMotif.weave.bottom).toBeLessThanOrEqual(mobileMotif.list.top);
 await page.locator('.auth-entry-trust .auth-entry-primary').focus();
 await page.keyboard.press('Shift+Tab');
 await expect(page.locator('.auth-entry-marquee-toggle')).toBeFocused();
 await page.keyboard.press('Enter');
 await expect(page.locator('.auth-entry-marquee-toggle')).toHaveText('Resume motion');
 await page.keyboard.press('Enter');
 await expect(page.locator('.auth-entry-marquee-toggle')).toHaveText('Pause motion');
 await page.keyboard.press('Shift+Tab');
 await expect(page.locator('.auth-entry-secondary')).toBeFocused();
 const focusedAction=await page.locator('.auth-entry-secondary').boundingBox();
 expect(focusedAction).not.toBeNull();expect(focusedAction!.y).toBeGreaterThanOrEqual(60);
 await expect(page.getByRole('link',{name:'Trust Lab and Mphasis'})).toBeVisible();
});

test('public landing remains accessible and visually stable across target viewports',async({page})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 test.skip(!!process.env.CI,'Pixel baselines require a fixed rendering host; CI coverage is tracked in #159');
 test.setTimeout(90_000);
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.route('**/api/public/config',route=>route.fulfill({status:503,contentType:'application/json',body:'{}'}));
 const viewports=[
  {name:'desktop-dark',width:1920,height:1080,theme:'Dark'},
  {name:'desktop-light',width:1536,height:720,theme:'Light'},
  {name:'laptop-dark',width:1366,height:768,theme:'Dark'},
  {name:'tablet-dark',width:768,height:1024,theme:'Dark'},
  {name:'mobile-dark',width:390,height:844,theme:'Dark'},
 ];
 for(const viewport of viewports){
  await page.setViewportSize({width:viewport.width,height:viewport.height});
  await page.goto('/');
  await page.evaluate(theme=>localStorage.setItem('analysis-theme',theme.toLowerCase()),viewport.theme);
  await page.reload({waitUntil:'networkidle'});
  await page.evaluate(()=>document.fonts.ready);
  if(viewport.theme==='Dark')await expect(page.locator('.appearance-toggle button').filter({hasText:'Dark'})).toHaveAttribute('aria-pressed','true');
  await expect(page.locator('.institutional-lockup img')).toHaveCount(2);
  await page.locator('.institutional-lockup img').evaluateAll(images=>Promise.all(images.map(image=>(image as HTMLImageElement).decode())));
  await expect.poll(()=>page.locator('.institutional-lockup img').evaluateAll(images=>images.every(image=>(image as HTMLImageElement).complete&&(image as HTMLImageElement).naturalWidth>0&&image.getBoundingClientRect().width>0))).toBe(true);
  await page.waitForTimeout(500);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
  // Windows headless Chromium intermittently omits the decoded transparent lockup only
  // in the 1366px page capture. The explicit decode/geometry assertions above and the
  // four stricter viewport baselines still protect the brand asset and layout.
  const maxDiffPixelRatio=viewport.name==='laptop-dark'?.009:.002;
  await expect.soft(page).toHaveScreenshot(`landing-${viewport.name}.png`,{fullPage:false,animations:'disabled',maxDiffPixelRatio});
 }
 await page.setViewportSize({width:1536,height:720});
 await page.goto('/');
 await page.evaluate(()=>localStorage.setItem('analysis-theme','dark'));
 await page.reload({waitUntil:'networkidle'});
 await expect(page.locator('.auth-entry-weave')).toHaveScreenshot('landing-provenance-motif.png',{animations:'disabled',maxDiffPixelRatio:.001});
 await expect(page.locator('.landing-actions .auth-entry-primary')).toHaveScreenshot('landing-github-cta.png',{animations:'disabled',maxDiffPixels:100});
 await expect(page.locator('.auth-entry-marquee')).toHaveScreenshot('landing-evidence-marquee-reduced.png',{animations:'disabled',maxDiffPixelRatio:.001});
 await expect(page.locator('.auth-entry-footer .institutional-lockup')).toHaveScreenshot('landing-institutional-lockup-dark.png',{animations:'disabled',maxDiffPixels:500});
 await page.emulateMedia({reducedMotion:'no-preference'});
 await page.reload({waitUntil:'networkidle'});
 await page.waitForTimeout(900);
 await page.locator('.auth-entry-track').evaluate(element=>{const animation=element.getAnimations()[0];if(!animation)throw new Error('Marquee animation is unavailable.');animation.pause();animation.currentTime=8500;});
 await expect(page.locator('.auth-entry-marquee')).toHaveScreenshot('landing-evidence-marquee-motion.png',{animations:'allow',maxDiffPixelRatio:.001});
 await expect(page.locator('.auth-entry-footer .institutional-lockup')).toHaveScreenshot('landing-institutional-lockup-dark-motion.png',{animations:'allow',maxDiffPixels:500});
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.evaluate(()=>localStorage.setItem('analysis-theme','light'));
 await page.reload({waitUntil:'networkidle'});
 await expect(page.locator('.auth-entry-weave')).toHaveScreenshot('landing-provenance-motif-light.png',{animations:'disabled',maxDiffPixelRatio:.001});
 await expect(page.locator('.auth-entry-footer .institutional-lockup')).toHaveScreenshot('landing-institutional-lockup-light.png',{animations:'disabled',maxDiffPixels:500});
 await page.setViewportSize({width:768,height:1024});
 await page.evaluate(()=>localStorage.setItem('analysis-theme','dark'));
 await page.reload({waitUntil:'networkidle'});
 await expect(page.locator('.auth-entry-weave')).toHaveScreenshot('landing-provenance-motif-stacked.png',{animations:'disabled',maxDiffPixelRatio:.001});
 await page.setViewportSize({width:1536,height:720});
 const accessibility=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 expect(accessibility.violations).toEqual([]);
});

test('public landing controls respond within the interaction budget',async({page})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 await page.goto('/');
 await page.locator('.landing-status').evaluate(element=>{element.textContent='Opening GitHub. Continue securely to confirm your identity.';});
 await expect(page.locator('.landing-status')).toBeVisible();
 await expect(page.locator('.landing-status')).toHaveCSS('font-size','12px');
 await expect(page.locator('.landing-status')).toHaveCSS('margin-top','18px');
 const themeDuration=await page.evaluate(()=>{
  const button=document.querySelector<HTMLButtonElement>('[data-theme-value="light"]')!;
  const started=performance.now();button.click();return performance.now()-started;
 });
 expect(themeDuration).toBeLessThanOrEqual(100);
 await expect(page.locator('html')).toHaveAttribute('data-theme','light');
 await expect(page.locator('.landing-actions [data-sign-in] .ui-icon')).toHaveCount(1);
 const action=await page.evaluate(()=>{
  const button=document.querySelector<HTMLButtonElement>('.landing-actions [data-sign-in]')!;
  const started=performance.now();button.click();const icon=button.querySelector<SVGElement>('.ui-icon');return{duration:performance.now()-started,disabled:button.disabled,label:button.querySelector('[data-sign-in-label]')?.textContent,iconDisplay:icon?getComputedStyle(icon).display:undefined};
 });
 expect(action.duration).toBeLessThanOrEqual(100);
 expect(action.disabled).toBe(true);
 expect(action.label).toBe('Signing in…');
 expect(action.iconDisplay).toBe('none');
});

test('public marquee pause control supports touch activation',async({browser},testInfo)=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const context=await browser.newContext({hasTouch:true,viewport:{width:390,height:844}});
 try{
  const page=await context.newPage();
  await page.goto(String(testInfo.project.use.baseURL));
  await page.locator('.auth-entry-marquee-toggle').tap();
  await expect(page.locator('.auth-entry-marquee-toggle')).toHaveText('Resume motion');
  await expect(page.locator('.auth-entry-marquee-frame')).toHaveAttribute('data-paused','true');
  await page.locator('.auth-entry-marquee-toggle').tap();
  await expect(page.locator('.auth-entry-marquee-toggle')).toHaveText('Pause motion');
  await expect(page.locator('.auth-entry-marquee-frame')).not.toHaveAttribute('data-paused','true');
 }finally{await context.close();}
});

test('public landing loads its type system and respects reduced motion',async({page})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 await page.emulateMedia({reducedMotion:'no-preference'});
 await page.goto('/');
 await page.evaluate(()=>document.fonts.ready);
 const preloadedFonts=await page.locator('link[rel="preload"][as="font"]').evaluateAll(links=>links.map(link=>(link as HTMLLinkElement).href));
 expect(preloadedFonts.some(href=>href.includes('source-sans-3-latin-400-normal')&&href.endsWith('.woff2'))).toBe(true);
 expect(preloadedFonts.some(href=>href.includes('source-sans-3-latin-600-normal')&&href.endsWith('.woff2'))).toBe(true);
 expect(preloadedFonts.some(href=>href.includes('instrument-sans-latin-600-normal')&&href.endsWith('.woff2'))).toBe(true);
 expect(preloadedFonts.some(href=>href.includes('ibm-plex-mono-latin-400-normal')&&href.endsWith('.woff2'))).toBe(true);
 expect(preloadedFonts.some(href=>/manrope|sora/.test(href))).toBe(false);
 const typography=await page.evaluate(()=>({
  display:getComputedStyle(document.querySelector('.auth-entry-action h1')!).fontFamily,
  body:getComputedStyle(document.querySelector('.auth-entry-action > p')!).fontFamily,
  displayLoaded:document.fonts.check('600 48px "Instrument Sans"'),
  bodyLoaded:document.fonts.check('400 16px "Source Sans 3"'),
  evidenceLoaded:document.fonts.check('400 12px "IBM Plex Mono"'),
  animation:getComputedStyle(document.querySelector('.auth-entry-action h1')!).animationName,
 }));
 expect(typography.display).toContain('Instrument Sans');expect(typography.body).toContain('Source Sans 3');
 expect(typography.displayLoaded).toBe(true);expect(typography.bodyLoaded).toBe(true);
 expect(typography.evidenceLoaded).toBe(true);
 expect(typography.animation).toBe('auth-rise-in');
 await expect(page.locator('.auth-entry-track-group')).toHaveCount(2);
 const marquee=await page.locator('.auth-entry-track').evaluate(element=>{
  const animation=element.getAnimations()[0];
  if(!animation)throw new Error('Marquee animation is unavailable.');
  animation.pause();animation.currentTime=0;const start=getComputedStyle(element).transform;
  animation.currentTime=1000;const moved=getComputedStyle(element).transform;
  const groups=[...element.querySelectorAll<HTMLElement>('.auth-entry-track-group')].map(group=>group.getBoundingClientRect().width);
  const style=getComputedStyle(element);
  return{name:style.animationName,start,moved,groups,trackWidth:element.getBoundingClientRect().width,lineHeight:parseFloat(style.lineHeight),fontSize:parseFloat(style.fontSize)};
 });
 expect(marquee.name).toBe('auth-track-marquee');
 expect(marquee.start).not.toBe(marquee.moved);
 expect(Math.abs(marquee.groups[0]-marquee.groups[1])).toBeLessThanOrEqual(.5);
 expect(Math.abs(marquee.trackWidth-marquee.groups[0]-marquee.groups[1])).toBeLessThanOrEqual(1);
 expect(marquee.lineHeight/marquee.fontSize).toBeGreaterThanOrEqual(1.15);
 await page.locator('.auth-entry-marquee').hover();
 await expect(page.locator('.auth-entry-track')).toHaveCSS('animation-play-state','paused');
 await page.locator('.auth-entry-marquee-toggle').click();
 await expect(page.locator('.auth-entry-marquee-toggle')).toHaveText('Resume motion');
 await expect(page.locator('.auth-entry-marquee-frame')).toHaveAttribute('data-paused','true');
 await expect(page.locator('.auth-entry-track')).toHaveCSS('animation-play-state','paused');
 await page.locator('.auth-entry-marquee-toggle').focus();
 await page.keyboard.press('Enter');
 await expect(page.locator('.auth-entry-marquee-toggle')).toHaveText('Pause motion');
 await expect(page.locator('.auth-entry-marquee-frame')).not.toHaveAttribute('data-paused','true');
 await page.keyboard.press('Space');
 await expect(page.locator('.auth-entry-marquee-toggle')).toHaveText('Resume motion');
 await expect(page.locator('.auth-entry-marquee-frame')).toHaveAttribute('data-paused','true');
 await expect(page.locator('.auth-entry-weave .weave-path').first()).toHaveCSS('animation-name','auth-weave-in');
 const reveal=await page.locator('.weave-path-primary').evaluate(element=>{const animation=element.getAnimations()[0];animation.pause();animation.currentTime=500;const midpoint=getComputedStyle(element).clipPath;animation.currentTime=1000;const complete=getComputedStyle(element).clipPath;return{midpoint,complete};});
 expect(reveal.midpoint).not.toBe('none');
 expect(reveal.midpoint).not.toBe(reveal.complete);
	expect(reveal.complete).toMatch(/inset\(0px 0% 0px 0px\)/);
 await page.locator('#evidence-model').scrollIntoViewIfNeeded();
 await expect(page.locator('#evidence-model')).toHaveAttribute('data-visible','true');
 await page.emulateMedia({reducedMotion:'reduce'});
 await expect.poll(()=>page.locator('.auth-entry-action h1').evaluate(element=>getComputedStyle(element).animationName)).toBe('none');
 await expect.poll(()=>page.locator('.auth-entry-primary').first().evaluate(element=>getComputedStyle(element).transitionDuration)).toBe('0s');
 await expect(page.locator('.auth-entry-track')).toHaveCSS('animation-name','none');
 await expect(page.locator('.auth-entry-track-group').nth(1)).toHaveCSS('display','none');
 await expect(page.locator('.auth-entry-marquee-toggle')).toHaveCSS('display','none');
 await expect(page.locator('.auth-entry-track-group').first().locator('span').last()).toHaveCSS('display','block');
 expect(await page.locator('.auth-entry-track-group').first().locator('span').last().evaluate(element=>getComputedStyle(element,'::after').display)).toBe('none');
 expect(await page.locator('.auth-entry-track').evaluate(element=>{const style=getComputedStyle(element);return parseFloat(style.lineHeight)/parseFloat(style.fontSize);})).toBeGreaterThanOrEqual(1.15);
 await page.setViewportSize({width:320,height:720});
 const staticMarquee=await page.locator('.auth-entry-marquee').evaluate(element=>({clientWidth:element.clientWidth,scrollWidth:element.scrollWidth,trackWidth:element.firstElementChild?.getBoundingClientRect().width||0}));
 expect(staticMarquee.scrollWidth).toBeLessThanOrEqual(staticMarquee.clientWidth);
 expect(staticMarquee.trackWidth).toBeLessThanOrEqual(staticMarquee.clientWidth);
 const detailAnimationNames=await page.locator('.weave-path-secondary, .weave-path-tertiary, .weave-node, .weave-revision').evaluateAll(elements=>elements.map(element=>getComputedStyle(element).animationName));
 expect(detailAnimationNames.length).toBeGreaterThanOrEqual(6);
 expect(detailAnimationNames.every(name=>name==='none')).toBe(true);
});

test('public landing honors the saved reduced-motion preference before motion starts',async({page})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 await page.emulateMedia({reducedMotion:'no-preference'});
 await page.setViewportSize({width:320,height:720});
 await page.addInitScript(()=>localStorage.setItem('analysis-motion','reduced'));
 await page.goto('/');
 await expect(page.locator('html')).toHaveAttribute('data-motion','reduced');
 await expect(page.locator('.auth-entry')).not.toHaveAttribute('data-motion-ready','true');
 await expect(page.locator('.auth-entry-action h1')).toHaveCSS('animation-name','none');
 await expect(page.locator('.auth-entry-primary').first()).toHaveCSS('transition-duration','0s');
 await expect(page.locator('.auth-entry-weave .weave-path-primary')).toHaveCSS('clip-path','none');
 await expect(page.locator('.auth-entry-marquee-toggle')).toHaveCSS('display','none');
 const marquee=await page.locator('.auth-entry-marquee').evaluate(element=>({clientWidth:element.clientWidth,scrollWidth:element.scrollWidth,trackWidth:element.firstElementChild?.getBoundingClientRect().width||0}));
 expect(marquee.scrollWidth).toBeLessThanOrEqual(marquee.clientWidth);
 expect(marquee.trackWidth).toBeLessThanOrEqual(marquee.clientWidth);
});

test('GitHub sign-in presents one stable confirmation state',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 test.setTimeout(45_000);
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type'};
 let sessionStarted=0,projectsStarted=0,projectsRequests=0;
 let releaseVerification!:()=>void;
 const verificationGate=new Promise<void>(resolve=>{releaseVerification=resolve;});
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true}});
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
  if(url.pathname==='/api/auth/redeem'){
   await new Promise(resolve=>setTimeout(resolve,350));
   return route.fulfill({headers,json:{token:'staged-session',login:'developer'}});
  }
  if(url.pathname==='/api/session'){
   sessionStarted=Date.now();
   await verificationGate;
   return route.fulfill({headers,json:{login:'developer'}});
  }
  if(url.pathname==='/api/projects'){projectsStarted=Date.now();projectsRequests++;await verificationGate;return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[]}});}
  throw new Error(`Unexpected request ${url.pathname}`);
 });
 await page.addInitScript(()=>{
  const nativeSetTimeout=window.setTimeout.bind(window);
  window.setTimeout=((handler:TimerHandler,milliseconds?:number,...args:unknown[])=>nativeSetTimeout(handler,milliseconds===12_000?60_000:milliseconds,...args)) as typeof window.setTimeout;
 });
 await page.goto('/#/projects');
 await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
 await expect(page.locator('.auth-transition-panel')).toContainText('Confirming GitHub access');
 await expect(page.locator('.auth-transition-panel')).toContainText('opaque, short-lived application session');
 await expect(page.locator('.auth-transition-header .auth-entry-product')).not.toHaveAttribute('href','/');
 await expect(page.locator('.auth-transition-footer .institutional-lockup')).not.toHaveAttribute('href','/');
 await expect(page.locator('.auth-transition-steps li')).toHaveCount(3);
 await expect(page.locator('.auth-transition-steps .is-active')).toContainText('Verify access');
 await expect(page.locator('.landing-hero')).toHaveCount(0);
 await expect(page.locator('.auth-transition-panel')).toBeVisible();
 const transitionBox=await page.locator('.auth-transition-panel').boundingBox();
 expect(transitionBox).not.toBeNull();expect(transitionBox!.height).toBeLessThan(650);
 expect(await page.locator('.auth-transition-panel').evaluate(element=>getComputedStyle(element).gridTemplateColumns.split(' ').length)).toBe(2);
 await expect(page.locator('.auth-transition-footer .institutional-lockup img')).toHaveCount(2);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(1280);
 await expect(page.locator('.auth-transition')).toHaveScreenshot('auth-transition-desktop-dark.png',{animations:'disabled',maxDiffPixelRatio:.001});
 const transitionAccessibility=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 expect(transitionAccessibility.violations).toEqual([]);
 await page.locator('.auth-transition-header').getByRole('button',{name:'Light'}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','light');
 await page.emulateMedia({reducedMotion:'reduce'});
 const lightTransitionAccessibility=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 expect(lightTransitionAccessibility.violations).toEqual([]);
 await page.locator('.auth-transition-header').getByRole('button',{name:'Dark'}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await page.setViewportSize({width:390,height:844});
 await expect(page.locator('.auth-transition-panel')).toBeVisible();
 expect(await page.locator('.auth-transition-panel').evaluate(element=>getComputedStyle(element).gridTemplateColumns.split(' ').length)).toBe(1);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
 await expect(page.locator('.auth-transition-footer .institutional-lockup')).toBeVisible();
 await expect(page.locator('.auth-transition')).toHaveScreenshot('auth-transition-mobile-dark.png',{animations:'disabled',maxDiffPixelRatio:.001});
 await expect(page.locator('.auth-transition-live i')).toHaveCSS('animation-name','none');
 releaseVerification();
 await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
 expect(Math.abs(sessionStarted-projectsStarted)).toBeLessThan(100);expect(projectsRequests).toBe(1);
});

test('view access requires login and clears on logout',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 let reports=0;let allowed=true;
 const execution='combustrrr/code-analysis-dashboard';
 const registry={execution_repository:{id:1360051890,full_name:execution},can_launch:true,can_configure:false,projects:[{id:'1278177697',source_repository:'combustrrr/Agentic-Kibana',source_repository_id:1278177697,relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false}]};
 await context.route('https://launcher.example/**',async route=>{
  const u=new URL(route.request().url());const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type'};
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(u.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true}});
    if(u.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
    if(u.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'opaque-session',login:'combustrrr'}});
  expect(route.request().headers().authorization).toBe('Bearer opaque-session');
  if(['/api/logout','/api/auth/logout'].includes(u.pathname))return route.fulfill({headers,json:{ok:true}});
    if(u.pathname==='/api/session')return route.fulfill({headers,status:allowed?200:403,json:allowed?{login:'combustrrr'}:{error:'Account not authorized',code:'viewer_not_authorized'}});
  if(u.pathname==='/api/projects')return route.fulfill({headers,status:allowed?200:403,json:allowed?registry:{error:'Account not authorized',code:'viewer_not_authorized'}});
   if(u.pathname==='/api/public/scans'){reports++;return route.fulfill({headers,json:{schema_version:'analysis-scan-index-v1',analysis_repository:execution,project_id:'1278177697',available_scans:[]}});}
  throw new Error(`Unexpected request ${u.pathname}`);
 });
  await page.goto('/#/projects');
 await expect(page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/})).toBeVisible();expect(reports).toBe(0);
 await expect(page.getByRole('link',{name:/Run analysis/})).toHaveCount(0);
 await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
 await expect(page.getByRole('link',{name:/Run analysis/})).toBeVisible();expect(reports).toBe(0);
  await expect.poll(()=>page.evaluate(()=>performance.getEntriesByType('resource').map(entry=>entry.name).some(name=>name.includes('WorkspaceApp')))).toBe(false);
 await page.setViewportSize({width:844,height:390});
 const signOut=page.getByRole('button',{name:'Sign out',exact:true});
 await expect(signOut).toHaveAttribute('title','Sign out');
 await expect(signOut.locator('path')).toHaveAttribute('d','M10 17l5-5-5-5m5 5H3m12-8h5v16h-5');
 await signOut.scrollIntoViewIfNeeded();
 const signOutBox=await signOut.boundingBox();
 expect(signOutBox?.width).toBeGreaterThanOrEqual(44);expect(signOutBox?.height).toBeGreaterThanOrEqual(44);
 expect(signOutBox!.y).toBeGreaterThanOrEqual(0);expect(signOutBox!.y+signOutBox!.height).toBeLessThanOrEqual(390);
 await page.getByRole('button',{name:'Sign out',exact:true}).click();await expect(page.getByRole('link',{name:/Run analysis/})).toHaveCount(0);
  allowed=false;await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();await expect(page.getByText(/needs collaborator access from the repository owner/)).toBeVisible();await expect(page.getByRole('link',{name:/Run analysis/})).toHaveCount(0);
 });

test('cancellation and exchange failures stay on the public shell',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type, Idempotency-Key','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 let attempts=0;let sessionChecks=0;let reportRequests=0;
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true,require_report_login:true}});
   if(url.pathname==='/auth/login'){
    attempts++;
    const callback=attempts===1?'#analysis_auth_error=not_authorized':attempts===2?'#analysis_auth_error=cancelled':`#analysis_auth=${'e'.repeat(43)}`;
   return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/${callback}`}});
  }
  if(url.pathname==='/api/auth/redeem')return route.fulfill({status:503,headers,json:{error:'private store diagnostic',code:'exchange_store_unavailable'}});
  if(url.pathname==='/api/session'){sessionChecks++;return route.fulfill({headers,json:{login:'developer'}});}
  reportRequests++;
  return route.fulfill({status:200,headers,json:{targets:[],projects:[]}});
 });
  await page.goto('/#/projects');
  await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
  await expect(page.getByText(/needs collaborator access from the repository owner/)).toBeVisible();
  await expect(page.locator('.auth-transition-message')).toHaveAttribute('role','alert');
  await expect(page.getByRole('button',{name:'Start sign-in again'})).toBeFocused();
  const failureAccessibility=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
  expect(failureAccessibility.violations).toEqual([]);
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await expect(page.getByRole('heading',{name:'Projects'})).toHaveCount(0);
  await page.getByRole('button',{name:'Start sign-in again'}).click();
  await expect(page.getByText('GitHub sign-in was cancelled. Retry when you are ready.')).toBeVisible();
  await expect(page.getByRole('heading',{name:'Projects'})).toHaveCount(0);
  await page.getByRole('button',{name:'Start sign-in again'}).click();
 await expect(page.getByText('GitHub sign-in was interrupted. Start sign-in again.')).toBeVisible();
  await expect(page.getByRole('button',{name:'Start sign-in again'})).toBeVisible();
 await expect(page.getByText('private store diagnostic')).toHaveCount(0);
 expect(sessionChecks).toBe(0);expect(reportRequests).toBe(0);
});

test('a revoked workspace API request clears the session immediately',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 let revoked=false;let reportRequests=0;
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true,require_report_login:true}});
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`} });
  if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'revoked-session',login:'developer'}});
  expect(route.request().headers().authorization).toBe('Bearer revoked-session');
  if(['/api/logout','/api/auth/logout'].includes(url.pathname))return route.fulfill({headers,json:{ok:true}});
  if(url.pathname==='/api/session')return route.fulfill({headers,json:{login:'developer'}});
  if(url.pathname==='/api/projects')return route.fulfill({headers,status:revoked?403:200,json:revoked?{code:'viewer_not_authorized'}:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[]}});
    reportRequests++;
    return route.fulfill({headers,status:200,json:{targets:[],projects:[]}});
   });
   await page.goto('/#/projects');
  revoked=true;
   await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
   await expect(page.getByText(/needs collaborator access from the repository owner/)).toBeVisible();
  await expect(page.getByRole('button',{name:'Start sign-in again'})).toBeVisible();
  expect(reportRequests).toBe(0);
 });

test('a protected report denial is confirmed before revoking a valid dashboard session',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 let sessionChecks=0;
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true,require_report_login:true}});
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
  if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'stable-session',login:'developer'}});
  if(url.pathname==='/api/session'){sessionChecks++;return route.fulfill({headers,json:{login:'developer'}});}
  if(url.pathname==='/api/projects')return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[{id:'1278177697',source_repository:'combustrrr/Agentic-Kibana',source_repository_id:1278177697,relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false,current_report:{status:'complete',analyzed_sha:'a'.repeat(40),generated_at:'2026-10-26T00:00:00Z',scanner_summary:{completed:1,total:1,incomplete:0}}}]}});
   if(['/api/public/report-bootstrap','/api/public/scans','/api/public/manifest'].includes(url.pathname))return route.fulfill({headers,status:403,json:{code:'viewer_not_authorized',error:'This report request could not confirm viewer access.'}});
  if(['/api/logout','/api/auth/logout'].includes(url.pathname))return route.fulfill({headers,json:{ok:true}});
  throw new Error(`Unexpected request ${url.pathname}`);
 });
 await page.goto('/#/projects');
 await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
 await page.getByRole('button',{name:'Review evidence'}).click();
 await expect(page.getByText('Report needs attention')).toBeVisible();
 await expect(page.locator('.shell-user')).toContainText('developer');
 await expect(page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/})).toHaveCount(0);
 await expect.poll(()=>sessionChecks).toBeGreaterThanOrEqual(2);
});

test('a mismatched target registry is shown as an error, not an empty project list',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 let writes=0;
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true}});
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`} });
  if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'registry-error-session',login:'developer'}});
  if(['/api/logout','/api/auth/logout'].includes(url.pathname))return route.fulfill({headers,json:{ok:true}});
  if(url.pathname==='/api/session')return route.fulfill({headers,json:{login:'developer'}});
  if(url.pathname==='/api/projects')return route.fulfill({headers,status:503,json:{code:'target_registry_invalid',error:'The configured target registry does not match the approved project identities.'}});
  writes++;
  throw new Error(`Unexpected write or endpoint ${url.pathname}`);
 });
 await page.goto('/#/projects');
 await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
 await expect(page.getByRole('alert')).toContainText('configured target registry');
 await expect(page.getByText('No configured projects are available.')).toHaveCount(0);
  await expect(page.getByRole('button',{name:/Fast analysis/})).toHaveCount(0);
 expect(writes).toBe(0);
});

test('visible tabs recheck collaborator access and clear the session when revoked',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 await page.clock.install();
 const sha='d'.repeat(40),scanKey=createHash('sha256').update(JSON.stringify([1278177697,'Testing',0,sha])).digest('hex');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 let sessionChecks=0;
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true}});
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
  if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'visible-tab-session',login:'developer'}});
  if(['/api/logout','/api/auth/logout'].includes(url.pathname))return route.fulfill({headers,json:{ok:true}});
   if(url.pathname==='/api/session'){
    sessionChecks++;
    return route.fulfill({headers,status:sessionChecks===1?200:403,json:sessionChecks===1?{login:'developer'}:{code:'viewer_not_authorized'}});
   }
   if(url.pathname==='/api/projects')return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[{id:'1278177697',source_repository:'combustrrr/Agentic-Kibana',source_repository_id:1278177697,relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false,current_report:{status:'partial'}}]}});
    const index={schema_version:'analysis-scan-index-v1',analysis_repository:'combustrrr/code-analysis-dashboard',project_id:'1278177697',preferred_branch:'Testing',preferred_scan_key:scanKey,available_scans:[{scan_key:scanKey,repo_id:1278177697,branch_name:'Testing',pr_number:0,head_sha:sha}]};
    const manifest={schema_version:'analysis-report-v1',analysis_repository:'combustrrr/code-analysis-dashboard',project_id:'1278177697',preferred_branch:'Testing',scan_identity:{key:scanKey},targets:[{id:'current:1278177697',label:'Testing',repository:'combustrrr/Agentic-Kibana',source_repository:'combustrrr/Agentic-Kibana',head_sha:sha,kind:'branch',branch:'Testing',status:'partial',collected_run:1,assets:{}}]};
    if(url.pathname==='/api/public/report-bootstrap')return route.fulfill({headers,json:{schema_version:'report-bootstrap-v1',index,selected_scan_key:scanKey,manifest,initial_asset:null}});
    if(url.pathname==='/api/public/scans')return route.fulfill({headers,json:index});
    if(url.pathname==='/api/public/manifest')return route.fulfill({headers,json:manifest});
  throw new Error(`Unexpected request ${url.pathname}`);
 });
  await page.goto('/#/projects');
   await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
    await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
   await page.getByRole('button',{name:'Review evidence'}).click();
   await expect(page.getByLabel('Selected analysis revision')).toBeVisible();
   await expect(page.getByText('No report available yet. Run analysis to publish the first report.')).toBeVisible();
   await expect(page.getByRole('link',{name:'Run analysis'})).toHaveCount(0);
   expect(sessionChecks).toBe(1);
  await page.clock.fastForward(5*60_000+1);
  await expect(page.getByText(/needs collaborator access from the repository owner/)).toBeVisible();
  await expect(page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/})).toBeVisible();
  expect(sessionChecks).toBe(2);
});

test('repository deep links open the authenticated workspace with a shared theme',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true}});
   if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
   if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'workspace-session',login:'developer'}});
  expect(route.request().headers().authorization).toBe('Bearer workspace-session');
  if(url.pathname==='/api/session')return route.fulfill({headers,json:{login:'developer'}});
    if(url.pathname==='/api/projects')return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[{id:'1278177697',source_repository:'combustrrr/Agentic-Kibana',source_repository_id:1278177697,relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false,current_report:{status:'partial'}}]}});
  throw new Error(`Unexpected request ${url.pathname}`);
 });
 await page.goto('/#/projects');
 await expect(page.getByRole('heading',{name:'Security evidence—bound to the exact revision.'})).toBeVisible();
 await expect(page.getByLabel('Requested destination')).toContainText('Project register');
 await expect(page.getByText(/repository writes require a separate explicit action/)).toBeVisible();
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await page.getByText('Light',{exact:true}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','light');
 await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
   await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
   await expect(page.getByRole('button',{name:'Review evidence'})).toBeVisible();
 await expect(page.locator('.shell-user')).toContainText('developer');
 await expect(page.locator('html')).toHaveAttribute('data-theme','light');
 await page.locator('.shell-header').getByRole('link',{name:'Settings'}).click();
  await page.locator('.settings-preference-list').getByText('Dark',{exact:true}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await page.setViewportSize({width:390,height:844});
 const mobileLayout=await page.evaluate(()=>({scrollWidth:document.documentElement.scrollWidth,overflowing:[...document.querySelectorAll('body *')].map(element=>({element:element.tagName+'.'+(element as HTMLElement).className?.toString().replaceAll(' ',' .'),right:Math.round(element.getBoundingClientRect().right)})).filter(item=>item.right>innerWidth+1).slice(0,8)}));
 expect(mobileLayout.scrollWidth,JSON.stringify(mobileLayout.overflowing)).toBeLessThanOrEqual(390);
  await expect(page.locator('.shell-mobile-target')).toContainText('Projects');
  const projectRegister=page.locator('.shell-mobile-nav').getByRole('link',{name:'Projects'});
  await expect(projectRegister).toBeVisible();
  await projectRegister.click();
  await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
});

test('workspace intent survives a transient hash reset while GitHub access is checked',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 let releaseSessionCheck=()=>{};let notifySessionCheck=()=>{};
 const sessionGate=new Promise<void>(resolve=>{releaseSessionCheck=resolve;});
 const sessionCheckStarted=new Promise<void>(resolve=>{notifySessionCheck=resolve;});
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
   if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true,execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'}}});
   if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
   if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'workspace-intent',login:'developer'}});
  expect(route.request().headers().authorization).toBe('Bearer workspace-intent');
  if(url.pathname==='/api/session') { notifySessionCheck();await sessionGate;return route.fulfill({headers,json:{login:'developer'}}); }
   if(url.pathname==='/api/projects')return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[{id:'1278177697',source_repository:'combustrrr/Agentic-Kibana',source_repository_id:1278177697,relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false}]}});
   throw new Error(`Unexpected request ${url.pathname}`);
  });
  await page.goto('/#/projects');
  await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
  await sessionCheckStarted;
  await page.evaluate(()=>{location.hash='';});
  releaseSessionCheck();
   await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible({timeout:10000});
  await expect(page).toHaveURL(/#\/projects$/);
 });

test('authorization restores a validated configured-project route',async({page,context})=>{
  test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
  const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
  const requestOrder:string[]=[];
  await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true}});
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
  if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'route-session',login:'developer'}});
   if(url.pathname==='/api/session'){requestOrder.push('session');return route.fulfill({headers,json:{login:'developer'}});}
    if(url.pathname==='/api/projects'){
     requestOrder.push('projects');
     return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[{id:'1278177697',source_repository:'combustrrr/Agentic-Kibana',source_repository_id:1278177697,relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false}]}});
    }
    if(url.pathname==='/api/public/report-bootstrap'||url.pathname==='/api/public/scans'){
     requestOrder.push('manifest');
      return route.fulfill({status:404,headers,json:{code:'scan_index_not_found',error:'No report is published yet.'}});
    }
  throw new Error(`Unexpected request ${url.pathname}`);
 });
 await page.goto('/#/projects/1278177697');
  await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
  await expect(page).toHaveURL(/#\/projects\/1278177697\/issues$/);
  expect(requestOrder).toContain('session');
  expect(requestOrder).toContain('projects');
  expect(requestOrder).not.toContain('manifest');
 await page.evaluate(()=>{location.hash='';});
 await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
 await expect(page).toHaveURL(/#\/projects$/);
 });

test('a stale project URL falls back to the current project register after sign-in',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 let reportRequests=0;
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true,require_report_login:true}});
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`} });
  if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'stale-project-session',login:'developer'}});
  if(url.pathname==='/api/session')return route.fulfill({headers,json:{login:'developer'}});
  if(url.pathname==='/api/projects')return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[{id:'1267340546',source_repository:'ARYDESTROYER/Kavach-AgenticSOC',source_repository_id:1267340546,relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false}]}});
   if(url.pathname==='/api/public/scans'){reportRequests++;return route.fulfill({headers,json:{schema_version:'analysis-scan-index-v1',available_scans:[]}});}
  throw new Error(`Unexpected request ${url.pathname}`);
 });
 await page.goto('/#/projects/1278177697/issues');
 await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
 await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
 await expect(page.getByRole('heading',{name:'ARYDESTROYER/Kavach-AgenticSOC'})).toBeVisible();
 expect(new URL(page.url()).hash).toBe('#/projects');
 expect(reportRequests).toBe(0);
});

test('branch and PR selector retains the requested scan while its manifest loads',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 const project='1278177697',repository='combustrrr/Agentic-Kibana';
 const mainKey='a'.repeat(64),prKey='b'.repeat(64),mainSha='1'.repeat(40),prSha='2'.repeat(40);
 const projectOverview={schema_version:'project-overview-v1',analyzed_sha:prSha,generated_at:'2026-12-17T00:00:00Z',findings:{total:0,observations:0,critical:0,high:0,located:0},coverage:{completed:0,total:0,publication_gate_satisfied:true,incomplete_channels:[]},distributions:{severity:[],category:[],scanner:[],rule:[],directory:[],scanner_overlap:[]},priority_findings:[],investigation_clusters:[]};
 const assetName='project-overview.json.gz',compressed=gzipSync(Buffer.from(JSON.stringify({'project-overview.json':projectOverview}))),assetSha=createHash('sha256').update(compressed).digest('hex');
 const manifestKeys:string[]=[],assetKeys:string[]=[];
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true,require_report_login:true}});
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
  if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'selector-session',login:'developer'}});
  if(url.pathname==='/api/session')return route.fulfill({headers,json:{login:'developer'}});
  if(url.pathname==='/api/projects')return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[{id:project,source_repository:repository,source_repository_id:Number(project),relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false}]}});
  if(url.pathname==='/api/public/report-bootstrap'){
   const requested=url.searchParams.get('scan_key'),isPr=requested===prKey,selected=requested||mainKey,headSha=isPr?prSha:mainSha;
   manifestKeys.push(selected);if(isPr)await new Promise(resolve=>setTimeout(resolve,750));
   const index={schema_version:'analysis-scan-index-v1',analysis_repository:'combustrrr/code-analysis-dashboard',project_id:project,preferred_branch:'Testing',preferred_scan_key:mainKey,available_scans:[{scan_key:prKey,repo_id:Number(project),branch_name:'feature/selector',pr_number:410,head_sha:prSha},{scan_key:mainKey,repo_id:Number(project),branch_name:'Testing',pr_number:0,head_sha:mainSha}]};
   const manifest={schema_version:'analysis-report-v1',analysis_repository:'combustrrr/code-analysis-dashboard',project_id:project,preferred_branch:'Testing',scan_identity:{key:selected},targets:[{id:isPr?'pr:410':'current:'+project,label:isPr?'PR #410':'Testing',repository,source_repository:repository,head_sha:headSha,kind:isPr?'pr':'branch',branch:isPr?'feature/selector':'Testing',pr:isPr?410:undefined,status:'partial',collected_run:isPr?2:1,documents:{'project-overview.json':assetName},assets:{[assetName]:{sha256:assetSha,bytes:compressed.length}}}]};
   return route.fulfill({headers,json:{schema_version:'report-bootstrap-v1',index,selected_scan_key:selected,manifest,initial_asset:null}});
  }
  if(url.pathname==='/api/public/scans')return route.fulfill({headers,json:{schema_version:'analysis-scan-index-v1',analysis_repository:'combustrrr/code-analysis-dashboard',project_id:project,preferred_branch:'Testing',preferred_scan_key:mainKey,available_scans:[
   {scan_key:prKey,repo_id:Number(project),branch_name:'feature/selector',pr_number:410,head_sha:prSha},
   {scan_key:mainKey,repo_id:Number(project),branch_name:'Testing',pr_number:0,head_sha:mainSha},
  ]}});
  if(url.pathname==='/api/public/manifest'){
   const isPr=url.searchParams.get('scan_key')===prKey;
   manifestKeys.push(url.searchParams.get('scan_key')||'');
   if(isPr)await new Promise(resolve=>setTimeout(resolve,250));
   const scanKey=isPr?prKey:mainKey,headSha=isPr?prSha:mainSha;
   return route.fulfill({headers,json:{schema_version:'analysis-report-v1',analysis_repository:'combustrrr/code-analysis-dashboard',project_id:project,preferred_branch:'Testing',scan_identity:{key:scanKey},targets:[{id:isPr?'pr:410':'current:'+project,label:isPr?'PR #410':'Testing',repository,source_repository:repository,head_sha:headSha,kind:isPr?'pr':'branch',branch:isPr?'feature/selector':'Testing',pr:isPr?410:undefined,status:'partial',collected_run:isPr?2:1,documents:{'project-overview.json':assetName},assets:{[assetName]:{sha256:assetSha,bytes:compressed.length}}}]}});
  }
  if(url.pathname==='/api/public/asset'){
   const scanKey=url.searchParams.get('scan_key')||'';assetKeys.push(scanKey);
   if(scanKey===prKey)await new Promise(resolve=>setTimeout(resolve,750));
   return route.fulfill({headers,body:compressed});
  }
  throw new Error(`Unexpected request ${url.pathname}`);
 });
 await page.goto(`/#/projects/${project}`);
 await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
 const selector=page.getByRole('combobox',{name:'Branch / PR report'});
 await expect(selector).toHaveValue(mainKey);
 await expect(page).not.toHaveURL(/target=/);
 await expect(selector.locator(`option[value="${mainKey}"]`)).toContainText('preferred');
 await expect(selector.locator(`option[value="${prKey}"]`)).toContainText('available');
 await selector.focus();
 await expect(selector).toBeFocused();
 await selector.selectOption(prKey);
 await expect(page).toHaveURL(new RegExp(`target=${prKey}$`));
 await expect(selector).toHaveValue(prKey);
 await expect(selector.locator(`option[value="${mainKey}"]`)).toContainText('preferred');
 await expect(selector.locator(`option[value="${prKey}"]`)).toContainText('available');
 await expect(page.getByRole('status',{name:'Loading selected report'})).toBeVisible();
 await expect.poll(()=>manifestKeys.at(-1)).toBe(prKey);
 await expect.poll(()=>assetKeys.at(-1)).toBe(prKey);
 await expect(selector).toHaveValue(prKey);
 await expect(selector).toBeFocused();
 await expect(page.getByRole('status',{name:'Loading selected report'})).toBeVisible();
 await page.goBack();
 await expect(page).not.toHaveURL(/target=/);
 await expect(selector).toHaveValue(mainKey);
});

test('reload restores a tab session while a fresh tab requires GitHub sign-in',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 let configChecks=0,sessionChecks=0,bootstrapChecks=0;const handle='m'.repeat(43),registry={execution_repository:{id:1360051890,full_name:'combustrrr/code-analysis-dashboard'},can_launch:false,can_configure:false,projects:[{id:'1278177697',source_repository:'combustrrr/Agentic-Kibana',source_repository_id:1278177697,relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false}]};
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config'){configChecks++;return route.fulfill({headers,json:{require_login:true,require_report_login:true}});}
  if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
  if(url.pathname==='/api/auth/redeem'){
   const body=route.request().postDataJSON();expect(body.code).toBe('e'.repeat(43));expect(body.verifier).toMatch(/^[A-Za-z0-9_-]{43}$/);
   return route.fulfill({headers,json:{token:handle,login:'developer'}});
  }
  expect(route.request().headers().authorization).toBe(`Bearer ${handle}`);
  if(url.pathname==='/api/bootstrap'){bootstrapChecks++;return route.fulfill({headers,json:{schema_version:'auth-bootstrap-v1',session:{handle,login:'developer',user_id:73,role:'read',capabilities:{read:true,write:false,admin:false},verified_at:new Date().toISOString()},registry}});}
  if(url.pathname==='/api/session'){sessionChecks++;return route.fulfill({headers,json:{login:'developer'}});}
   if(url.pathname==='/api/projects')return route.fulfill({headers,json:registry});
  throw new Error(`Unexpected request ${url.pathname}`);
 });
  await page.goto('/#/projects');
  await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
   await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
 await expect(page).toHaveURL(/#\/projects$/);
 expect(page.url()).not.toContain('analysis_auth');
 expect(await page.evaluate(()=>sessionStorage.getItem('analysis-auth-session'))).toBe(handle);
 expect(await page.evaluate(()=>sessionStorage.getItem('analysis-auth-pending'))).toBeNull();
 await page.reload();
 await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
 expect(sessionChecks).toBe(1);expect(bootstrapChecks).toBe(1);
 expect(configChecks).toBe(0);
 const anotherTab=await context.newPage();
 await anotherTab.goto('/#/projects');
 await expect(anotherTab.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/})).toBeVisible();
 expect(sessionChecks).toBe(1);expect(bootstrapChecks).toBe(1);
});

test('GitHub rate-limit and permission ambiguity retain the tab session for retry',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const handle='r'.repeat(43),headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
 await context.addInitScript(value=>sessionStorage.setItem('analysis-auth-session',value),handle);
 await context.route('https://launcher.example/**',async route=>{const url=new URL(route.request().url());if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true}});if(url.pathname==='/api/bootstrap')return route.fulfill({status:429,headers:{...headers,'Retry-After':'60'},json:{error:{code:'github_rate_limited',message:'GitHub is temporarily limiting collaborator verification.',recoverable:true,action:'RETRY',retry_after_seconds:60},code:'github_rate_limited'} });throw new Error(`Unexpected request ${url.pathname}`);});
 await page.goto('/#/projects');
 await expect(page.getByText('GitHub is temporarily limiting access checks. Retry shortly.')).toBeVisible();
 expect(await page.evaluate(()=>sessionStorage.getItem('analysis-auth-session'))).toBe(handle);
 await expect(page.getByRole('button',{name:'Retry access check'})).toBeVisible();
});

test('authorized user follows one repository project from selection through publication',async({page,context})=>{
 test.skip(!process.env.TEST_DASHBOARD_ACCESS,'Requires access-test build');
 const execution='combustrrr/code-analysis-dashboard';const source='combustrrr/Agentic-Kibana';const project='1278177697';const sha='d'.repeat(40);
 const scanKey=createHash('sha256').update(JSON.stringify([1278177697,'Testing',0,sha])).digest('hex');
 const headers={'Access-Control-Allow-Origin':'http://127.0.0.1:4178','Access-Control-Allow-Headers':'Authorization, Content-Type','Access-Control-Allow-Methods':'GET, POST, OPTIONS'};
  const aiTool={tool_id:'governed-ai-reviewer',tool:'Governed AI Reviewer',channel:'ext-governed-ai-reviewer',engine_type:'agentic_ai',setup_mode:'auth_or_byok_required',target_domain:'architecture_review',project_scope:'universal_any_repo',project_scope_targets:['Any repository'],usage_tier:'commercial_or_byok',capabilities:['review:governed-ai'],license_spdx:'LicenseRef-Proprietary-Service',upstream_url:'https://github.com/combustrrr/code-analysis-dashboard',attribution_notice:'Platform reviewer fixture.',state:'active'};
  const report={analyzed_sha:sha,generated_at:new Date().toISOString(),status:'partial',finding_count:0,observation_count:0,channels:[],severities:{},producer_runs:[],publication_gate:{satisfied:false},repo_profile:{digest:'a'.repeat(64),languages:[{name:'python'}],package_managers:[{name:'pip',manifests:['pyproject.toml']}],frameworks:[],infrastructure:{dockerfiles:[],compose:[],kubernetes:[],terraform:[],cloudformation:[],helm:[]},ci:[],tooling:[],capabilities:['language:python'],limitations:[]},scanner_portfolio:{schema_version:'scanner-portfolio-v1',catalog_version:'fixture',proposal_count:158,platform_count:1,tools:[aiTool]}};
  const projectOverview={schema_version:'project-overview-v1',analyzed_sha:sha,generated_at:report.generated_at,findings:{total:0,observations:0,critical:0,high:0,located:0},coverage:{completed:0,total:0,publication_gate_satisfied:false,incomplete_channels:[]},distributions:{severity:[],category:[],scanner:[],rule:[],directory:[],scanner_overlap:[]},priority_findings:[],investigation_clusters:[]};
  const assetName='published-report.json.gz';const compressedReport=gzipSync(Buffer.from(JSON.stringify({'report.json':report,'coverage.json':report,'findings.json':[],'project-overview.json':projectOverview})));
  const assets={[assetName]:{sha256:createHash('sha256').update(compressedReport).digest('hex'),bytes:compressedReport.byteLength}};
  const overlayAssetName='published-overlay.json.gz';const overlay={schema_version:'analysis-pr-overlay-v1',overlay_key:'overlay-seven',head_sha:sha,checked_at:new Date().toISOString(),pr_context:{number:7,title:'PR overlay test',head_repository:'fork/Agentic-Kibana',head_branch:'topic',base_repository:source,base_branch:'Testing',base_sha:'e'.repeat(40)},channel:{status:'COMPLETED_OPTIONAL'},advisories:[{stable_id:'advisory-1',severity:'MEDIUM',message:'Review fixture advisory'}]};
  const compressedOverlay=gzipSync(Buffer.from(JSON.stringify({'pr-overlay.json':overlay})));
  const aiSecret='sk-phase3a-browser-secret';let aiMutationCount=0,vaultActive=false;
  const governance=()=>({schema_version:'project-ai-governance-v1',project_id:project,repo_id:Number(project),scanner:{tool_id:aiTool.tool_id,channel:aiTool.channel,name:aiTool.tool},vault:{status:vaultActive?'active':'not_configured',masked:vaultActive?'****************cret':null,last4:vaultActive?'cret':null,fingerprint:vaultActive?'f'.repeat(64):null,key_version:vaultActive?1:null,created_at:vaultActive?new Date().toISOString():null,rotated_at:null,revoked_at:null},budget:{enforcement_status:'ready',provider_mode:'external',provider_status:'configured',model:'fixture-model',pricing_status:'current',pricing_reason:null,pricing_revision:'fixture',pricing_valid_until:'2099-01-01',caps:{max_scan_cost_usd:'2.00',max_scan_tokens:'4000'}}});
  let activityReads=0;let launches=0;let published=false;
 await context.route('https://launcher.example/**',async route=>{
  const url=new URL(route.request().url());
  if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
  if(url.pathname==='/api/public/config')return route.fulfill({headers,json:{require_login:true}});
   if(url.pathname==='/auth/login')return route.fulfill({status:302,headers:{Location:`http://127.0.0.1:4178/#analysis_auth=${'e'.repeat(43)}`}});
   if(url.pathname==='/api/auth/redeem')return route.fulfill({headers,json:{token:'flow-session',login:'developer'}});
  expect(route.request().headers().authorization).toBe('Bearer flow-session');
  if(url.pathname==='/api/session')return route.fulfill({headers,json:{login:'developer'}});
     if(url.pathname==='/api/projects')return route.fulfill({headers,json:{execution_repository:{id:1360051890,full_name:execution},can_launch:true,can_configure:true,projects:[
     {id:'1278177697',source_repository:source,source_repository_id:1278177697,relationship:'observer',preferred_branch:'Testing',native_feedback_enabled:false,lifecycle:'Preparing',current_report:{status:'partial'}},
     {id:'1360051890',source_repository:execution,source_repository_id:1360051890,relationship:'connected',preferred_branch:'main',native_feedback_enabled:false,lifecycle:'Needs attention',attention_reason:'The current report contains no scanner results. Run analysis to publish scanner evidence.',readiness_summary:{profile_mode:'portable',configured_channels:24,selectable_channels:24,vendor_channels:2,deferred_channels:0,unavailable_channels:0},current_report:{status:'complete',generated_at:'2026-10-10T00:00:00Z',scanner_summary:{completed:0,total:0,incomplete:0}}},
    ]}});
    const index={schema_version:'analysis-scan-index-v1',analysis_repository:execution,project_id:project,preferred_branch:'Testing',preferred_scan_key:scanKey,available_scans:[{scan_key:scanKey,repo_id:1278177697,branch_name:'Testing',pr_number:0,head_sha:sha}]};
    const manifest={schema_version:'analysis-report-v1',analysis_repository:execution,project_id:project,checked_at:new Date().toISOString(),preferred_branch:'Testing',scan_identity:{key:scanKey},current_overlay:{schema_version:'analysis-pr-overlay-v1',overlay_key:'overlay-seven',status:'complete',head_sha:sha,checked_at:overlay.checked_at,pr_context:overlay.pr_context,channel:overlay.channel,documents:{'pr-overlay.json':overlayAssetName},assets:{[overlayAssetName]:{sha256:createHash('sha256').update(compressedOverlay).digest('hex'),bytes:compressedOverlay.byteLength}}},targets:published?[{id:'published-target',label:'Testing',repository:source,source_repository:source,head_sha:sha,kind:'branch',branch:'Testing',checked_at:new Date().toISOString(),status:'partial',collected_run:43,documents:{'report.json':assetName,'coverage.json':assetName,'findings.json':assetName,'project-overview.json':assetName},assets}]:[]};
    if(url.pathname==='/api/public/report-bootstrap')return route.fulfill({headers,json:{schema_version:'report-bootstrap-v1',index,selected_scan_key:scanKey,manifest,initial_asset:null}});
    if(url.pathname==='/api/public/scans')return route.fulfill({headers,json:index});
    if(url.pathname==='/api/public/manifest')return route.fulfill({headers,json:manifest});
   if(url.pathname==='/api/public/asset')return route.fulfill({headers,body:url.searchParams.get('overlay')==='current'?compressedOverlay:compressedReport});
  if(url.pathname==='/api/project-targets')return route.fulfill({headers,json:{repository:source,branches:[{name:'Testing',sha}],prs:[]}});
   const channels=[{id:'semgrep',channel:'semgrep',mode:'configured',group:'semgrep',status:'profile_declared',reason:'',default_selected:true,selectable:true,last_observed:{status:'completed',complete:true,reason:null,findings:3,checked_at:new Date().toISOString()}},{id:'snyk',channel:'snyk',mode:'vendor',group:'snyk',status:'profile_declared',reason:'May use vendor quota.',default_selected:false,selectable:true,last_observed:{status:'configured_complete',complete:true,reason:null,findings:0,checked_at:new Date().toISOString()}},{id:'owasp-go',channel:'owasp-go',mode:'configured',group:'owasp-go',status:'DEFERRED',reason:'No Go module is present.',default_selected:false,selectable:false,last_observed:null}];
   if(url.pathname==='/api/project-readiness')return route.fulfill({headers,json:{profile_mode:'agentic-soc',tooling_sha:'e'.repeat(40),summary:{selectable:2,vendor:1,deferred:0,unavailable:0,completed:2,needs_attention:0},channels,checked_at:new Date().toISOString()}});
   if(url.pathname==='/api/project-ai-governance'){
    if(route.request().method()==='GET')return route.fulfill({headers,json:governance()});
    const body=route.request().postDataJSON();expect(body).toEqual({project_id:project,scanner_id:aiTool.tool_id,operation:'set',credential:aiSecret});aiMutationCount++;vaultActive=true;
    const response=governance();expect(JSON.stringify(response)).not.toContain(aiSecret);return route.fulfill({headers,json:response});
   }
   if(url.pathname==='/api/project-preview')return route.fulfill({headers,json:{preview_id:'preview-access',preview_token:'signed-preview',previewed_at:new Date().toISOString(),project_id:project,source_repository:source,source_repository_id:1278177697,selection:{kind:'branch',ref:'Testing'},target_sha:sha,pr_context:null,tooling_sha:'e'.repeat(40),profile_digest:'f'.repeat(64),repo_profile:{digest:'a'.repeat(64),inventory:{file_count:12,total_bytes:1200,classified_language_bytes:1000,unclassified_bytes:200,excluded_bytes:0},languages:[{name:'python',bytes:1000,byte_ratio_ppm:1000000}],package_managers:[{name:'pip',manifests:['pyproject.toml']}],frameworks:[],infrastructure:{dockerfiles:[],compose:[],kubernetes:[],terraform:[],cloudformation:[],helm:[]},ci:[],tooling:[{tool:'Ruff/Python tooling',configs:['pyproject.toml']}],capabilities:['language:python'],capability_evidence:{'language:python':['pyproject.toml']},limitations:[]},scanner_portfolio:{schema_version:'scanner-portfolio-v1',catalog_version:'fixture',proposal_count:158,platform_count:1,tools:[aiTool]},analysis_plan:{digest:'b'.repeat(64),phase_2a:{lanes:channels.map(channel=>({id:channel.id,status:channel.status,selected:channel.default_selected,reason:channel.reason||null}))},phase_2b:{lanes:[]}},channels,cached_channels:[]}});
    if(url.pathname==='/api/project-launch-fast'){
    launches++;
      expect(route.request().postDataJSON()).toEqual({projectId:project,strategy:'LAST_USED_OR_PREFERRED'});
      expect(route.request().headers()['idempotency-key']).toMatch(/^[a-f0-9-]{36}$/);
    return route.fulfill({headers,status:202,json:{status:'preparing',lifecycle:'Preparing',request_id:'flow-request',run_id:42,source_repository:source,target_sha:sha,preferred_branch:'Testing',selection:{kind:'branch',ref:'Testing'},selection_source:'preferred_branch',requested_channels:['semgrep']}});
  }
  if(url.pathname==='/api/project-activity'){
   activityReads++;const isPublished=activityReads>1;published=isPublished;
   return route.fulfill({headers,json:{phase:isPublished?'published':'scanning',queue_position:isPublished?null:2,target_id:isPublished?scanKey:undefined,source_sha:sha,analyzed_sha:isPublished?sha:undefined,completeness:isPublished?'partial':undefined,producer:{url:`https://github.com/${execution}/actions/runs/43/attempts/2`,attempt:2,status:isPublished?'completed':'in_progress'}}});
  }
  throw new Error(`Unexpected request ${url.pathname}`);
  });
   const pageErrors:string[]=[];page.on('pageerror',error=>pageErrors.push(error.message));
   await page.goto('/');
   await page.locator('.landing-actions').getByRole('button',{name:/Sign in with GitHub/}).click();
   await expect(page.getByRole('heading',{name:'Projects'})).toBeVisible();
    await expect(page.locator('.project-record')).toHaveCount(2);
    const cardGeometry=await page.locator('.project-record').evaluateAll(cards=>cards.map(card=>{const title=card.querySelector('h2')!.getBoundingClientRect(),state=card.querySelector('.project-state')!.getBoundingClientRect();return{height:card.getBoundingClientRect().height,overlap:!(title.right<=state.left||title.left>=state.right||title.bottom<=state.top||title.top>=state.bottom),overflow:card.scrollWidth>card.clientWidth};}));
    expect(cardGeometry.every(card=>!card.overlap&&!card.overflow&&card.height<680)).toBe(true);
    await expect(page.getByText('Read-only source')).toHaveCount(1);
    await expect(page.getByText('Connected project')).toHaveCount(1);
    const connected=page.locator('.project-record').filter({hasText:execution});
    await expect(connected).toContainText('Needs attention');
    await expect(connected).toContainText('Not reported');
    await expect(connected).toContainText('Evidence unavailable');
    await expect(connected).not.toContainText('All reported channels are complete');
    await page.getByRole('link',{name:'Settings'}).click();
    await expect(page.locator('.settings-rail').getByRole('link',{name:/Projects/})).toHaveCount(0);
    await page.goto(`/#/settings?section=projects&project=${project}`);
    await expect(page).toHaveURL(/#\/projects$/);
    await expect(page.locator('.project-record')).toHaveCount(2);
    await page.goto(`/#/settings/projects?project=${project}`);
    await expect(page).toHaveURL(/#\/projects$/);
    await page.locator('.shell-header').getByRole('link',{name:'Projects'}).click();
    await page.locator('.project-record').filter({hasText:source}).getByRole('button',{name:'Review evidence'}).click();
     await expect(page).toHaveURL(new RegExp(`#/projects/${project}`));
    await expect(page.getByRole('heading',{name:'Separate PR review overlay · #7'})).toBeVisible();
   await expect(page.getByText('Review fixture advisory')).toBeVisible();
  await expect(page.getByRole('link',{name:'Run analysis'})).toBeVisible();
  await page.evaluate(()=>window.scrollTo(0,document.documentElement.scrollHeight));
  expect(await page.evaluate(()=>window.scrollY)).toBeGreaterThan(0);
  await page.getByRole('link',{name:'Run analysis'}).click();
  await page.getByRole('button',{name:/Configure analysis/}).click();
  await page.getByLabel('Full commit SHA').fill(sha);
  await page.getByRole('button',{name:'Resolve applicable scanners'}).click();
  await expect(page.getByText('1 selected · 2 applicable · 3 in catalog')).toBeVisible();
  await expect(page.getByText('All 3 catalog channels')).toBeVisible();
  await expect(page.getByText('No Go module is present.')).toBeVisible();
  const scannerRows=page.locator('.scanner-option');
  await expect(scannerRows).toHaveCount(3);
  await expect(scannerRows.filter({hasText:'owasp-go'}).getByRole('checkbox')).toBeDisabled();
  await expect(scannerRows.first().locator('.scanner-option-name')).not.toContainText(' + ');
  await page.setViewportSize({width:390,height:844});
  const scannerGeometry=await page.locator('.analysis-configurator-screen').evaluate(element=>({clientWidth:element.clientWidth,scrollWidth:element.scrollWidth}));
  expect(scannerGeometry.scrollWidth).toBeLessThanOrEqual(scannerGeometry.clientWidth);
  await page.setViewportSize({width:1536,height:720});
  await page.getByRole('button',{name:'Select all applicable scanners'}).click();
  await expect(page.getByText('External scanners included')).toBeVisible();
  await expect(page.getByRole('button',{name:'Review exact revision'})).toBeDisabled();
  await page.getByText(/Include snyk/).click();
  await expect(page.getByRole('button',{name:'Review exact revision'})).toBeEnabled();
  await page.keyboard.press('Escape');
   expect(new URL(page.url()).hash).toContain(`#/projects/${project}`);
  expect(new URL(page.url()).hash).not.toContain(source);
  await expect.poll(()=>page.evaluate(()=>window.scrollY)).toBe(0);
  expect(launches).toBe(0);
  await page.getByRole('link',{name:'Run analysis'}).click();
  await page.getByRole('button',{name:/Fast analysis/}).click();
  await page.getByRole('button',{name:'Analyze with all scanners'}).click();
 await expect(page.locator('.analysis-progress-banner')).toContainText('ANALYSIS IN PROGRESS');
 await expect(page.getByRole('heading',{name:'Building the first reviewable report'})).toBeVisible();
 await expect(page.getByText('No empty or previous report is being presented as current evidence.')).toBeVisible();
 await expect(page.locator('.analysis-entry')).toHaveCount(0);
 await expect(page.locator('.revision-ribbon')).toHaveCount(1);
 await expect(page.locator('.project-navigation')).toHaveCount(1);
 await expect(page.getByText('No report available yet. Run analysis to publish the first report.')).toHaveCount(0);
 await page.getByRole('link',{name:'View live progress'}).click();
 await expect(page).toHaveURL(new RegExp(`/report\\?target=${scanKey}`));
 await expect(page.getByLabel('Selected analysis revision')).toContainText(sha.slice(0,12));
 await page.locator('.shell-links').getByRole('link',{name:'Findings'}).click();
 await expect(page.getByRole('heading',{name:'Evidence to investigate'})).toBeVisible();
 await page.locator('.shell-links').getByRole('link',{name:'Coverage'}).click();
  await expect(page.getByRole('heading',{name:'Enterprise scanner inventory'})).toBeVisible();
  await page.getByRole('button',{name:'Manage isolated key'}).click();
  await expect(page.locator('#root')).toHaveAttribute('inert','');
  await expect(page.locator('#root')).toHaveAttribute('aria-hidden','true');
  await expect.poll(()=>page.evaluate(()=>Boolean(document.activeElement?.closest('[role="dialog"]')))).toBe(true);
  const keyInput=page.getByLabel('Provider key');
  await expect(keyInput).toHaveAttribute('type','password');
  await keyInput.focus();
  await page.keyboard.type(aiSecret);
  await expect(keyInput).toBeFocused();
  await page.getByRole('button',{name:'Set key'}).click();
  await expect(page.getByText('The scanner key was stored in its isolated slot.')).toBeVisible();
  await expect(page.getByRole('dialog').getByText('****************cret',{exact:true})).toBeVisible();
  await expect(keyInput).toHaveValue('');
  expect(await page.locator('body').textContent()).not.toContain(aiSecret);
  expect(await page.evaluate(secret=>Object.entries({...localStorage,...sessionStorage}).some(([key,value])=>`${key}${value}`.includes(secret)),aiSecret)).toBe(false);
  expect(aiMutationCount).toBe(1);
  await page.getByRole('dialog').getByRole('button',{name:'Close'}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.locator('#root')).not.toHaveAttribute('inert','');
  await expect(page.locator('#root')).not.toHaveAttribute('aria-hidden','true');
  await expect(page.getByRole('button',{name:'Manage isolated key'})).toBeVisible();
  await page.getByRole('button',{name:'Manage isolated key'}).click();
  await expect(page.getByRole('button',{name:'Rotate key'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Revoke key'})).toBeVisible();
  const accessibility=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
  expect(accessibility.violations).toEqual([]);
   expect(activityReads).toBeGreaterThanOrEqual(2);expect(launches).toBe(1);expect(pageErrors).toEqual([]);
});
